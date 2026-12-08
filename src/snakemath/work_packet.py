"""Select, verify and move one finding between local work stores."""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import rounds, work
from .core.graph import Derivation, Fact
from .core.wire import array, decode, digest, encode, record, sha256, token
from .packet import publish_new, zip_bytes


def _focused_map(
    raw: dict[str, Any],
    proof: work.ProofMap,
    target: str,
    selection: list[str],
) -> dict[str, Any]:
    if target not in {fact.claim for _, fact in proof.claims}:
        raise ValueError(f"unknown closure target: {target}")
    ids = set(selection)
    if ids - proof.bindings.keys():
        raise ValueError("unknown selected derivation")
    routes = [route for route in proof.routes if route.identity in ids]
    # Exact facts control the walk. Another witness of the same claim is a
    # different premise, even when their declarations share a lane.
    root = next(fact for _, fact in proof.claims if fact.claim == target)
    by_conclusion: dict[Fact, list[Derivation]] = defaultdict(list)
    for route in routes:
        by_conclusion[route.conclusion].append(route)
    needed: set[Fact] = set()
    pending = [root]
    visited = set()
    while pending:
        fact = pending.pop()
        if fact in needed:
            continue
        needed.add(fact)
        for route in by_conclusion[fact]:
            visited.add(route.identity)
            pending.extend(route.premises)
    if visited != ids:
        raise ValueError(
            "selected derivations must support the exact target or its premises"
        )
    names = {fact.claim for fact in needed}
    return {
        **raw,
        "claims": [row for row in raw["claims"] if row["claim"] in names],
        "routes": [
            row
            for route, row in zip(proof.routes, raw["routes"], strict=True)
            if route.identity in ids
        ],
    }


def _review(store: work.Store, key: str) -> dict[str, Any]:
    row = record(decode(store.get("review", key)), "schema", "map", "review")
    if row["schema"] != "snakemath/work-review-v1":
        raise ValueError("unsupported work review receipt")
    work.validate_review(work.read_map(store, digest(row["map"])), row["review"])
    return row


def _members(
    store: work.Store,
    raw: dict[str, Any],
    proof: work.ProofMap,
    captures: list[str],
    reviews: list[str],
) -> dict[str, bytes]:
    map_bytes = encode(raw)
    members = {f"map-{sha256(map_bytes)}": map_bytes}
    for key in sorted(set(captures) | proof.artifacts.keys()):
        receipt, data = store.captured(key)
        members[f"capture-{key}"] = store.get("capture", key)
        members[f"blob-{receipt['artifact_sha256']}"] = data
    for key in reviews:
        members[f"review-{key}"] = store.get("review", key)
    return members


def _summary(
    manifest: dict[str, Any],
    members: dict[str, bytes],
    payload: bytes,
    store: work.Store,
) -> dict[str, Any]:
    captures = {
        name.removeprefix("capture-"): store.captured(name.removeprefix("capture-"))[0]
        for name in sorted(members)
        if name.startswith("capture-")
    }
    return {
        **manifest,
        "sha256": sha256(payload),
        "bytes": len(payload),
        "inventory": {name: len(data) for name, data in sorted(members.items())},
        "artifacts": captures,
    }


def export(
    store: work.Store,
    destination: Path | None,
    prepared: str,
    target: str,
    derivations: list[str],
    captures: list[str],
    reviews: list[str],
) -> dict[str, Any]:
    original = decode(store.get("map", prepared))
    proof = work.proof_map(store, original)
    selected = sorted({digest(key) for key in derivations})
    raw = _focused_map(original, proof, target, selected)
    map_id = sha256(encode(raw))
    applicable = []
    historical = []
    for key in sorted({digest(key) for key in reviews}):
        review = _review(store, key)
        if review["map"] == map_id:
            applicable.append(key)
        else:
            historical.append({"review": key, "map": review["map"]})
    captured = sorted({digest(key) for key in captures})
    manifest = {
        "schema": "snakemath/work-packet-v1",
        "prepared": map_id,
        "target": target,
        "derivations": selected,
        "captures": captured,
        "reviews": applicable,
        "historical_reviews": historical,
    }
    members = _members(store, raw, work.proof_map(store, raw), captured, applicable)
    payload = zip_bytes({**members, "finding.json": encode(manifest)})
    if destination is not None:
        publish_new(destination, payload, sync_directory=True)
    return _summary(manifest, members, payload, store)


def _read_zip(payload: bytes) -> dict[str, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if (
                len({entry.filename for entry in entries}) != len(entries)
                or any(
                    entry.compress_type != zipfile.ZIP_STORED or entry.flag_bits & 1
                    for entry in entries
                )
                or sum(entry.file_size for entry in entries) > len(payload)
            ):
                raise ValueError("invalid finding ZIP inventory")
            members = {}
            for entry in entries:
                name = entry.filename
                if name != "finding.json":
                    kind, _, key = name.partition("-")
                    if kind not in {"map", "capture", "blob", "review"}:
                        raise ValueError(f"unexpected finding member: {name}")
                    digest(key)
                data = archive.read(entry)
                if name != "finding.json" and sha256(data) != key:
                    raise ValueError(f"finding member differs from digest: {name}")
                members[name] = data
    except (zipfile.BadZipFile, NotImplementedError, EOFError) as exc:
        raise ValueError("invalid finding ZIP") from exc
    if zip_bytes(members) != payload:
        raise ValueError("finding ZIP differs from canonical encoding")
    return members


def _ids(raw: object) -> list[str]:
    ids = [digest(key) for key in array(raw)]
    if ids != sorted(set(ids)):
        raise ValueError("finding identifiers must be sorted and unique")
    return ids


def receive(
    source: Path,
    expected: str,
    destination: work.Store | None = None,
) -> dict[str, Any]:
    payload = rounds.selected(source)
    if sha256(payload) != digest(expected):
        raise ValueError("finding packet differs from the selected SHA-256")
    members = _read_zip(payload)
    manifest_bytes = members.pop("finding.json")
    manifest = record(
        decode(manifest_bytes),
        "schema",
        "prepared",
        "target",
        "derivations",
        "captures",
        "reviews",
        "historical_reviews",
    )
    if (
        manifest["schema"] != "snakemath/work-packet-v1"
        or encode(manifest) != manifest_bytes
    ):
        raise ValueError("unsupported finding packet")
    map_id = digest(manifest["prepared"])
    target = token(manifest["target"])
    selection, captures, reviews = (
        _ids(manifest[field]) for field in ("derivations", "captures", "reviews")
    )
    historical = []
    for raw in array(manifest["historical_reviews"]):
        row = record(raw, "review", "map")
        if digest(row["map"]) == map_id:
            raise ValueError("historical review selects the included map")
        historical.append(digest(row["review"]))
    if historical != sorted(set(historical)) or set(historical) & set(reviews):
        raise ValueError("invalid historical review selection")

    with tempfile.TemporaryDirectory(prefix="snakemath-finding-") as temp:
        staging = work.Store(Path(temp))
        for name, data in members.items():
            (staging.root / name).write_bytes(data)
        raw = decode(staging.get("map", map_id))
        proof = work.proof_map(staging, raw)
        focused = _focused_map(raw, proof, target, selection)
        if encode(focused) != encode(raw):
            raise ValueError(
                "finding map contains unselected declarations or derivations"
            )
        for key in reviews:
            if _review(staging, key)["map"] != map_id:
                raise ValueError("finding review selects another map")
        if members != _members(staging, raw, proof, captures, reviews):
            raise ValueError("finding packet contains unselected members")
        result = _summary(manifest, members, payload, staging)

    if destination is not None:
        # Make the selected map visible after its verified dependencies.
        for name, data in sorted(members.items()):
            kind, _, key = name.partition("-")
            if kind != "map":
                destination.put(kind, data)
        destination.put("map", members[f"map-{map_id}"])
    return result
