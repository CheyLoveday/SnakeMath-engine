from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from dataclasses import asdict

import pytest
from test_application import answer, cli
from test_research_round import governed as governed

from snakemath import application as app
from snakemath import rounds
from snakemath.core.attempts import Event
from snakemath.core.wire import encode, sha256
from snakemath.packet import zip_bytes


def reserve(c, card, attempt):
    return asdict(
        Event(
            f"{attempt}/reserve",
            card.id,
            c.revisions[card.obligation],
            attempt,
            "reserve",
            card.seconds,
        )
    )


def returned(c, card, attempt, proof):
    return {
        "campaign_sha256": c.identity,
        "card_sha256": sha256(encode(asdict(card))),
        "attempt": attempt,
        "kind": "finite_result",
        "scope": "finite",
        "artifacts": {"proof.txt": proof},
        "exceptions": [],
        "residual": "remaining cases",
        "stop_reason": "finite case checked",
        "observed": {"wall_ms": 10, "native_assurance": "NOT_RUN"},
    }


def verdict(c, output):
    return {
        "return_sha256": sha256(encode(output)),
        "decision": "QUALIFIED",
        "basis": "INDEPENDENT_CHECK",
        "reviewer": "separate oracle",
        "findings": "matches",
        "derivations": [c.routes[0].identity],
    }


def test_snapshot_requires_a_committed_campaign_event(tmp_path, governed):
    c, authority, _ = governed
    db = rounds.authority_path(c, authority)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("VACUUM")
    mathfile = c.root / c.mathfile
    assert answer(mathfile, "--authority", authority, "status")["recorded_events"] == 0
    archive = tmp_path / "unbound.zip"
    result = cli(mathfile, "--authority", authority, "journal", "snapshot", archive)
    assert result.returncode == 1 and b"recorded campaign event" in result.stderr
    assert not archive.exists()


def test_restore_reservation_and_refuse_foreign_authority(tmp_path, governed):
    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    db = rounds.authority_path(c, authority)
    card = rounds.cards(c)[0]
    rounds.journal(c, db, reserve(c, card, "original"))
    path = tmp_path / "save.zip"
    receipt = answer(mathfile, "--authority", authority, "journal", "snapshot", path)
    selected = receipt["snapshot_sha256"]
    assert selected == sha256(path.read_bytes())
    assert receipt["recorded_events"] == 1
    assert receipt["active_revisions"]["test"]["revision"] == c.revisions["test"]
    original_status = answer(mathfile, "--authority", authority, "status")
    db.rename(tmp_path / "original.sqlite")
    assert answer(mathfile, "journal", "verify", path, "--sha256", selected) == receipt
    assert cli(mathfile, "--authority", authority, "journal", "recover").returncode == 1
    another = tmp_path / "another"
    another.mkdir()
    rejected = cli(
        mathfile,
        "--authority",
        another,
        "journal",
        "restore",
        path,
        "--sha256",
        selected,
    )
    assert rejected.returncode == 1 and b"authority differs" in rejected.stderr
    assert list(another.iterdir()) == []
    sidecar = db.with_name(db.name + "-wal")
    sidecar.touch()
    rejected = cli(
        mathfile,
        "--authority",
        authority,
        "journal",
        "restore",
        path,
        "--sha256",
        selected,
    )
    assert (
        rejected.returncode == 1 and b"sidecars" in rejected.stderr and not db.exists()
    )
    sidecar.unlink()

    for _ in range(2):
        assert (
            answer(
                mathfile,
                "--authority",
                authority,
                "journal",
                "restore",
                path,
                "--sha256",
                selected,
            )
            == receipt
        )
    recover = answer(mathfile, "--authority", authority, "journal", "recover")
    assert recover["checkpoint_sha256"] == receipt["checkpoint_sha256"]
    assert recover["outstanding_attempts"] == [
        {
            "lane": "left",
            "identity": "original",
            "reserved": 10,
            "state": "reserve",
            "next": "AWAIT_ORIGINAL_RETURN",
        }
    ]
    assert answer(mathfile, "--authority", authority, "status") == original_status

    # A process interrupted after linking the restore can leave its staging link.
    staging = db.with_name(f".snakemath-publish-{sha256(db.name.encode())}-interrupted")
    staging.hardlink_to(db)
    assert answer(mathfile, "--authority", authority, "journal", "recover") == recover
    alias = tmp_path / "unknown-alias"
    alias.hardlink_to(db)
    assert cli(mathfile, "--authority", authority, "journal", "recover").returncode == 1
    alias.unlink()
    staging.unlink()

    rounds.journal(
        c,
        db,
        {
            **reserve(c, card, "original"),
            "action": "unknown",
            "seconds": 0,
            "event_id": "original/unknown",
        },
    )
    changed = db.read_bytes()
    rejected = cli(
        mathfile,
        "--authority",
        authority,
        "journal",
        "restore",
        path,
        "--sha256",
        selected,
    )
    assert rejected.returncode == 1 and b"different content" in rejected.stderr
    assert db.read_bytes() == changed


def test_recover_computed_batch_and_interrupt_review(tmp_path, governed):
    c, authority, proof = governed
    mathfile = c.root / c.mathfile
    config = json.loads(mathfile.read_bytes())
    config["budget"].update(total_attempts=2, total_seconds=20)
    mathfile.write_bytes(encode(config))
    c = app.load_campaign(mathfile)
    db = rounds.authority_path(c, authority)
    left, right = rounds.cards(c)
    rounds.journal(c, db, reserve(c, left, "first"))
    rounds.journal(c, db, reserve(c, right, "second"))
    lhs = returned(c, left, "first", proof)
    rhs = returned(c, right, "second", proof)
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    first.write_bytes(encode(lhs))
    second.write_bytes(encode({**rhs, "card_sha256": "0" * 64}))
    args = (
        "--authority",
        authority,
        "journal",
        "recover",
        "--submission",
        first,
        "--submission",
        second,
    )
    failed = cli(mathfile, *args)
    assert (
        failed.returncode == 1
        and b"different campaign, card or attempt" in failed.stderr
    )
    assert rounds.journal(c, db).returned == {}
    second.write_bytes(encode(rhs))
    report = answer(mathfile, *args)
    assert report["recorded_events"] == 4
    assert [row["identity"] for row in report["outstanding_attempts"]] == [
        "first",
        "second",
    ]
    assert {row["next"] for row in report["outstanding_attempts"]} == {
        "AWAIT_INDEPENDENT_REVIEW"
    }
    assert answer(mathfile, *args) == report

    snapshot = tmp_path / "with-returns.zip"
    receipt = answer(
        mathfile, "--authority", authority, "journal", "snapshot", snapshot
    )
    assert receipt["returns"] == {
        attempt: {
            "sha256": sha256(encode(result)),
            "artifacts": {"proof.txt": sha256(proof.encode())},
        }
        for attempt, result in [("first", lhs), ("second", rhs)]
    }
    historical = tmp_path / "retained-checkpoint.json"
    archive = tmp_path / "historical.zip"
    answer(mathfile, "--authority", authority, "status", "--checkpoint-out", historical)
    answer(mathfile, "packet", "export", archive, "--checkpoint", historical)
    db.rename(tmp_path / "saved.sqlite")
    answer(
        mathfile,
        "--authority",
        authority,
        "journal",
        "restore",
        snapshot,
        "--sha256",
        receipt["snapshot_sha256"],
    )
    # The live restored history must regenerate the exact earlier packet and assessment.
    answer(mathfile, "--authority", authority, "packet", "verify", archive)

    # Exit after beginning a terminal event write and before SQLite commits it.
    terminal = {
        **reserve(c, left, "first"),
        "event_id": "first/qualified",
        "action": "qualified",
        "seconds": 0,
        "review": verdict(c, lhs),
    }
    crashed = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute('BEGIN IMMEDIATE')
db.execute('INSERT INTO events(id,payload) VALUES (?,?)', ('first/qualified', sys.argv[2].encode()))
os._exit(33)
""",
            str(db),
            encode(terminal).decode(),
        ],
        check=False,
    )
    assert crashed.returncode == 33
    assert answer(mathfile, *args) == report
    for _ in range(2):
        for card, result in [(left, lhs), (right, rhs)]:
            rounds.complete_card(
                c, db, card, encode(result), encode(verdict(c, result))
            )
    assert [event.action for event in rounds.journal(c, db).events] == [
        "reserve",
        "reserve",
        "retained",
        "retained",
        "qualified",
        "qualified",
    ]
    policy = tmp_path / "admissions.json"
    policy.write_bytes(
        encode(app.admission_record(c, frozenset({c.routes[0].identity})))
    )
    packet = tmp_path / "final.zip"
    answer(
        mathfile,
        "--authority",
        authority,
        "packet",
        "export",
        packet,
        "--admissions",
        policy,
    )
    answer(
        mathfile,
        "--authority",
        authority,
        "packet",
        "verify",
        packet,
        "--admissions",
        policy,
    )
    answer(mathfile, "packet", "verify", archive, "--checkpoint", historical)
    with zipfile.ZipFile(packet) as bundle:
        research = json.loads(bundle.read("research.json"))
    assert {e["attempt"] for e in research["checkpoint"]["records"]} == {
        "first",
        "second",
    }
    assert set(research["synthesis"]["return_refs"]) == {
        sha256(encode(lhs)),
        sha256(encode(rhs)),
    }


def test_online_backup_reads_committed_wal_during_uncommitted_writer(
    tmp_path, governed
):
    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    db = rounds.authority_path(c, authority)
    card = rounds.cards(c)[0]
    original = reserve(c, card, "wal-attempt")
    rounds.journal(c, db, original)
    with closing(sqlite3.connect(db)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        writer.execute("PRAGMA wal_autocheckpoint=0")
        unknown = {
            **original,
            "action": "unknown",
            "seconds": 0,
            "event_id": "wal-attempt/unknown",
        }
        writer.execute(
            "INSERT INTO events(id,payload) VALUES (?,?)",
            (unknown["event_id"], encode(unknown)),
        )
        writer.commit()
        assert db.with_name(db.name + "-wal").stat().st_size > 0
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("DELETE FROM events")
        assert writer.execute("SELECT count(*) FROM events").fetchone() == (0,)
        path = tmp_path / "online.zip"
        receipt = answer(
            mathfile, "--authority", authority, "journal", "snapshot", path
        )
        assert receipt["recorded_events"] == 2
        with zipfile.ZipFile(path) as snapshot:
            clone = tmp_path / "cloned.sqlite"
            clone.write_bytes(snapshot.read("journal.sqlite"))
        with closing(sqlite3.connect(clone)) as copied:
            assert copied.execute("PRAGMA journal_mode").fetchone() == ("delete",)
            assert copied.execute("SELECT id FROM events ORDER BY seq").fetchall() == [
                ("wal-attempt/reserve",),
                ("wal-attempt/unknown",),
            ]
        writer.rollback()


@pytest.mark.parametrize(
    "part", ["checkpoint.json", "snapshot.json", "journal.sqlite", "inputs/source.txt"]
)
def test_refuse_corrupt_snapshot_before_restore(tmp_path, governed, part):
    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    db = rounds.authority_path(c, authority)
    rounds.journal(c, db, reserve(c, rounds.cards(c)[0], "keep"))
    archive = tmp_path / "original.zip"
    receipt = answer(mathfile, "--authority", authority, "journal", "snapshot", archive)
    with zipfile.ZipFile(archive) as snapshot:
        members = {name: snapshot.read(name) for name in snapshot.namelist()}
    members[part] = b"deliberately corrupt"
    corrupt = tmp_path / "bad.zip"
    corrupt.write_bytes(zip_bytes(members))
    db.rename(tmp_path / "preserved.sqlite")
    for selected in (receipt["snapshot_sha256"], sha256(corrupt.read_bytes())):
        rejected = cli(
            mathfile,
            "--authority",
            authority,
            "journal",
            "restore",
            corrupt,
            "--sha256",
            selected,
        )
        assert rejected.returncode == 1 and rejected.stderr.startswith(b"snakemath:")
        assert not db.exists()


def test_snapshot_cannot_replace_selected_inputs_or_live_sidecars(tmp_path, governed):
    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    db = rounds.authority_path(c, authority)
    rounds.journal(c, db, reserve(c, rounds.cards(c)[0], "original"))
    sidecar = db.with_name(db.name + "-wal")
    for output in (mathfile, db, sidecar):
        rejected = cli(
            mathfile, "--authority", authority, "journal", "snapshot", output
        )
        assert rejected.returncode == 1
    assert not sidecar.exists()
    assert app.load_campaign(mathfile).identity == c.identity


def test_snapshot_binds_revised_claim_and_rejects_foreign_campaign(tmp_path, governed):
    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    db = rounds.authority_path(c, authority)
    state = rounds.journal(c, db, reserve(c, rounds.cards(c)[0], "original"))
    revised = "The revised finite statement"
    proposal = {
        "schema": "snakemath/claim-revision-v1",
        "campaign_sha256": c.identity,
        "checkpoint_sha256": sha256(encode(rounds.checkpoint(c, state))),
        "replacements": [
            {
                "claim": "test/claim",
                "previous_revision": c.revisions["test"],
                "scope": "finite",
                "statement": revised,
            }
        ],
        "cards": [],
    }
    document = tmp_path / "revision.json"
    document.write_bytes(encode(proposal))
    status = answer(
        mathfile, "--authority", authority, "revise", "--proposal", document
    )
    snapshot = tmp_path / "after-revision.zip"
    receipt = answer(
        mathfile, "--authority", authority, "journal", "snapshot", snapshot
    )
    assert receipt["active_revisions"]["test"]["revision"] == sha256(revised.encode())
    assert receipt["checkpoint_sha256"] == status["checkpoint_sha256"]
    ci = tmp_path / "foreign.yaml"
    altered = json.loads(mathfile.read_bytes())
    altered["campaign"] = "foreign"
    ci.write_bytes(encode(altered))
    rejected = cli(
        ci, "journal", "verify", snapshot, "--sha256", receipt["snapshot_sha256"]
    )
    assert rejected.returncode == 1 and b"inventory" in rejected.stderr


def test_interruption_before_export_publication_leaves_no_packet(
    tmp_path, governed, monkeypatch
):
    from snakemath import cli as command

    c, authority, _ = governed
    mathfile = c.root / c.mathfile
    archive = tmp_path / "export.zip"
    entry = (
        "--mathfile",
        str(mathfile),
        "--authority",
        str(authority),
        "packet",
        "export",
        str(archive),
    )
    with monkeypatch.context() as interrupted:

        def crash(src, dest):
            assert os.path.getsize(src) > 0
            assert dest == archive
            raise OSError("simulated interruption before atomic publication")

        interrupted.setattr(os, "link", crash)
        assert command.main(entry) == 1
    assert not archive.exists()
    assert list(tmp_path.glob(".snakemath-publish-*")) == []
    assert command.main(entry) == 0
    assert (
        answer(mathfile, "--authority", authority, "packet", "verify", archive)[
            "operation"
        ]
        == "verify"
    )
