"""Durable snapshots and interrupted-attempt recovery for governed campaigns."""

from __future__ import annotations

import io
import sqlite3
import tempfile
import time
import zipfile
from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import application as app
from . import rounds
from .core.wire import digest, encode, sha256
from .packet import publish_new, zip_bytes


DATABASE = "journal.sqlite"
CHECKPOINT = "checkpoint.json"
MANIFEST = "snapshot.json"


def _allocation(c: app.Campaign) -> dict[str, str]:
    if c.research is None:
        raise ValueError("journal recovery requires a governed campaign")
    allocation = c.research["allocation"]
    return {"id": allocation["id"], "authority_sha256": allocation["authority_sha256"]}


def _copy_database(source: Path, target: Path) -> None:
    app.check_journal_files(source)
    deadline = time.monotonic() + app.JOURNAL_TIMEOUT

    def progress(status: int, remaining: int, total: int) -> None:
        if (
            status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
            and time.monotonic() >= deadline
        ):
            raise TimeoutError("live journal is busy; no snapshot was published")

    with (
        closing(
            sqlite3.connect(
                source.as_uri() + "?mode=ro", uri=True, timeout=app.JOURNAL_TIMEOUT
            )
        ) as live,
        closing(sqlite3.connect(target)) as backup,
    ):
        live.execute("PRAGMA trusted_schema=OFF")
        live.backup(backup, progress=progress)
        if backup.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
            raise ValueError("snapshot journal must be a standalone database")


def _database_state(c: app.Campaign, path: Path) -> rounds.Snapshot:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise ValueError("snapshot journal must be a standalone database")
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("snapshot journal failed SQLite integrity checks")
    state = rounds.journal(c, path)
    if not state.records:
        raise ValueError("journal snapshots require a recorded campaign event")
    return state


def _inputs(c: app.Campaign) -> dict[str, bytes]:
    return {f"inputs/{name}": raw for name, raw in app.selected_files(c).items()}


def _manifest(
    c: app.Campaign, state: rounds.Snapshot, members: dict[str, bytes]
) -> dict[str, Any]:
    return {
        "schema": "snakemath/journal-snapshot-v1",
        "campaign_sha256": c.identity,
        "allocation": _allocation(c),
        "checkpoint_sha256": sha256(members[CHECKPOINT]),
        "recorded_events": len(state.records),
        "active_revisions": {lane: asdict(fact) for lane, fact in state.active_targets},
        "returns": {
            attempt: {
                "sha256": sha256(encode(returned)),
                "artifacts": {
                    name: sha256(raw.encode("utf-8"))
                    for name, raw in returned["artifacts"].items()
                },
            }
            for attempt, returned in state.returned.items()
        },
        "members": {
            name: {"bytes": len(raw), "sha256": sha256(raw)}
            for name, raw in members.items()
        },
    }


def _receipt(manifest: dict[str, Any], snapshot_hash: str) -> dict[str, Any]:
    return {
        **manifest,
        "schema": "snakemath/journal-snapshot-receipt-v1",
        "snapshot_sha256": snapshot_hash,
    }


def snapshot(c: app.Campaign, authority: Path | None, output: Path) -> dict[str, Any]:
    _allocation(c)
    path = rounds.authority_path(c, authority)
    if output.parent.resolve(strict=True) / output.name in (
        path,
        *app.journal_sidecars(path),
    ):
        raise ValueError("snapshot output overlaps live journal storage")
    members = _inputs(c)
    with tempfile.TemporaryDirectory(prefix="snakemath-backup-") as temporary:
        cloned = Path(temporary) / DATABASE
        _copy_database(path, cloned)
        state = _database_state(c, cloned)
        members[DATABASE] = cloned.read_bytes()
    members[CHECKPOINT] = encode(rounds.checkpoint(c, state))
    manifest = _manifest(c, state, members)
    payload = zip_bytes({**members, MANIFEST: encode(manifest)})
    publish_new(output, payload, sync_directory=True)
    return _receipt(manifest, sha256(payload))


def _verified(
    c: app.Campaign, source: Path, expected: str
) -> tuple[dict[str, Any], bytes]:
    _allocation(c)
    payload = rounds.selected(source)
    snapshot_hash = sha256(payload)
    if snapshot_hash != digest(expected):
        raise ValueError("journal snapshot differs from the selected SHA-256")
    inputs = _inputs(c)
    names = set(inputs) | {DATABASE, CHECKPOINT, MANIFEST}
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
            items = bundle.infolist()
            if (
                {item.filename for item in items} != names
                or len(items) != len(names)
                or any(
                    item.compress_type != zipfile.ZIP_STORED or item.flag_bits & 1
                    for item in items
                )
            ):
                raise ValueError("invalid journal snapshot inventory")
            members = {name: bundle.read(name) for name in names}
    except zipfile.BadZipFile as exc:
        raise ValueError("invalid journal snapshot ZIP") from exc
    if any(members[name] != raw for name, raw in inputs.items()):
        raise ValueError("snapshot inputs differ from the selected campaign bytes")
    with tempfile.TemporaryDirectory(prefix="snakemath-verify-journal-") as temporary:
        path = Path(temporary) / DATABASE
        path.write_bytes(members[DATABASE])
        state = _database_state(c, path)
    if members[CHECKPOINT] != encode(rounds.checkpoint(c, state)):
        raise ValueError("snapshot checkpoint differs from its journal replay")
    encoded_manifest = members.pop(MANIFEST)
    manifest = _manifest(c, state, members)
    if encoded_manifest != encode(manifest):
        raise ValueError("snapshot manifest differs from its journal replay")
    return _receipt(manifest, snapshot_hash), members[DATABASE]


def verify(c: app.Campaign, source: Path, expected: str) -> dict[str, Any]:
    receipt, _ = _verified(c, source, expected)
    return receipt


def restore(
    c: app.Campaign, authority: Path | None, source: Path, expected: str
) -> dict[str, Any]:
    _allocation(c)
    destination = rounds.authority_path(c, authority)
    receipt, database = _verified(c, source, expected)
    if any(
        sidecar.exists() or sidecar.is_symlink()
        for sidecar in app.journal_sidecars(destination)
    ):
        raise ValueError("restore refuses an allocation with SQLite sidecars")
    publish_new(destination, database, sync_directory=True)
    return receipt


def recover(
    c: app.Campaign, authority: Path | None, submissions: Iterable[Path]
) -> dict[str, Any]:
    _allocation(c)
    path = rounds.authority_path(c, authority)
    if not path.exists():
        raise ValueError("journal is missing; restore it before recovering attempts")
    state = rounds.retain_submissions(c, path, map(rounds.selected, submissions))
    plan = rounds.planned(c, state)
    actions = {
        "reserve": "AWAIT_ORIGINAL_RETURN",
        "unknown": "AWAIT_ORIGINAL_RETURN",
        "retained": "AWAIT_INDEPENDENT_REVIEW",
    }
    return {
        "schema": "snakemath/journal-recovery-v1",
        "campaign_sha256": c.identity,
        "checkpoint_sha256": plan["checkpoint_sha256"],
        "recorded_events": len(state.records),
        "outstanding_attempts": [
            {**attempt, "next": actions[attempt["state"]]}
            for attempt in plan["attempts"]
            if attempt["state"] in actions
        ],
    }
