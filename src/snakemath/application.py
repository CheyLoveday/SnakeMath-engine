"""Shared application operations used by the offline CLI."""

from __future__ import annotations

import sqlite3
import stat
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import yaml

from .core.attempts import Budget, Event, replay, stop_reason
from .core.graph import Derivation, Fact, assess
from .core.wire import (
    array,
    decode,
    digest,
    encode,
    natural,
    record,
    sha256,
    token,
    unique,
)
from .packet import (
    archive,
    check_names,
    checked_member,
    member_bytes,
    portable,
    publish_new,
    read_local,
)


PACKET_RECORDS = ("packet.json", "research.json", "plan.json", "assessment.json")
JOURNAL_TIMEOUT = 15


class CampaignLoader(yaml.SafeLoader):
    """Require unique string keys and a literal YAML document without aliases."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are not part of the campaign format")
        return super().compose_node(parent, index)


def _mapping(loader: CampaignLoader, node: yaml.MappingNode) -> dict[str, Any]:
    pairs = []
    for k, v in node.value:
        name = loader.construct_object(k, deep=True)
        if type(name) is not str:
            raise ValueError("expected a string YAML mapping key")
        pairs.append((name, loader.construct_object(v, deep=True)))
    return unique(pairs)


CampaignLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


@dataclass(frozen=True)
class Campaign:
    name: str
    identity: str
    root: Path
    mathfile: str
    targets: tuple[tuple[str, Fact], ...]
    routes: tuple[Derivation, ...]
    budget: Budget
    members: tuple[tuple[str, int, str], ...]
    research: dict[str, Any] | None = None

    @property
    def revisions(self) -> dict[str, str]:
        return {lane: fact.revision for lane, fact in self.targets}


def _fact(raw: object) -> Fact:
    fields = record(raw, "claim", "revision", "scope", "witness")
    return Fact(**fields)


def parse_derivation(raw: object) -> Derivation:
    r = record(raw, "conclusion", "premises", "joins", "kind", "evidence")
    return Derivation(
        _fact(r["conclusion"]),
        tuple(_fact(f) for f in array(r["premises"])),
        tuple(tuple(natural(i) for i in array(g)) for g in array(r["joins"])),
        r["kind"],
        r["evidence"],
    )


def _members(raw: object) -> dict[str, tuple[int, str]]:
    if not isinstance(raw, dict):
        raise ValueError("expected a mapping of packet members")
    result = {}
    for k, v in raw.items():
        r = record(v, "bytes", "sha256")
        result[portable(k)] = (natural(r["bytes"]), digest(r["sha256"]))
    return result


def load_campaign(path: Path) -> Campaign:
    root = path.parent.resolve(strict=True)
    raw = read_local(root, path.name)
    cfg = yaml.load(raw, Loader=CampaignLoader)
    if not isinstance(cfg, dict):
        raise ValueError("expected a Mathfile mapping")
    identity = sha256(encode(cfg))
    research = None
    fields = ("schema", "campaign", "claims", "derivations", "budget", "members")
    if cfg.get("schema") == "snakemath/campaign-v2":
        record(cfg, *fields, "research")
        research_fields: tuple[str, ...] = ("source", "allocation", "cards")
        if isinstance(cfg["research"], dict) and "adaptive" in cfg["research"]:
            research_fields = (*research_fields, "adaptive")
        research = record(cfg["research"], *research_fields)
    elif cfg.get("schema") == "snakemath/campaign-v1":
        record(cfg, *fields)
    else:
        raise ValueError("unsupported campaign schema")
    collected = []
    for item in array(cfg["claims"]):
        c = record(item, "lane", "claim", "revision", "scope")
        collected.append(
            (token(c["lane"]), Fact(c["claim"], c["revision"], c["scope"]))
        )
    targets = tuple(collected)
    if (
        not targets
        or len({lane for lane, _ in targets}) != len(targets)
        or len({f.claim for _, f in targets}) != len(targets)
    ):
        raise ValueError("require one unique lane per active claim")
    routes = tuple(parse_derivation(d) for d in array(cfg["derivations"]))
    budget = Budget(
        **record(
            cfg["budget"],
            "per_lane",
            "total_attempts",
            "seconds_per_attempt",
            "total_seconds",
        )
    )
    members = _members(cfg["members"])
    if path.name in members:
        raise ValueError("the Mathfile is included automatically")
    members[path.name] = (len(raw), sha256(raw))
    return Campaign(
        token(cfg["campaign"]),
        identity,
        root,
        path.name,
        targets,
        routes,
        budget,
        tuple((p, n, h) for p, (n, h) in sorted(members.items())),
        research,
    )


def selected_files(c: Campaign) -> dict[str, bytes]:
    return member_bytes(c.root, {p: (n, h) for p, n, h in c.members})


def plan(
    c: Campaign, events: tuple[Event, ...] = (), *, historical: bool = False
) -> dict[str, Any]:
    attempts = replay(
        events if historical else _legacy_events(events), c.revisions, c.budget
    )
    return {
        "schema": "snakemath/plan-v1",
        "campaign": c.name,
        "campaign_sha256": c.identity,
        "budget": asdict(c.budget),
        "lanes": [
            {
                "lane": label,
                "target": asdict(fact),
                "stop": stop_reason(attempts, label, c.budget),
            }
            for label, fact in c.targets
        ],
        "attempts": [asdict(a) for a in attempts],
        "dispatch": "NOT_REQUESTED",
        "execution_engine": "Snakemake",
        "provider_budget_usd": 0,
        **({} if historical else {"allocation_scope": "PROJECT_LOCAL_LEGACY"}),
    }


def admission_record(c: Campaign, approvals: frozenset[str]) -> dict[str, Any]:
    return {
        "schema": "snakemath/admissions-v1",
        "campaign_sha256": c.identity,
        "admitted": sorted(approvals),
    }


def frozen_checkpoint(c: Campaign, records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema": "snakemath/checkpoint-v1",
        "campaign_sha256": c.identity,
        "records": records,
    }


def packet_receipt(
    c: Campaign,
    assessed: bytes,
    archive_path: Path,
    admitted: frozenset[str],
    checkpoint: dict[str, Any],
    *,
    checkpoint_path: Path | None,
    admissions_path: Path | None,
) -> dict[str, Any]:
    """Describe the selected result without changing the packet's wire bytes."""
    assessment = decode(assessed)
    claims = [
        {
            "lane": lane,
            **asdict(fact),
            "disposition": row.get(
                "disposition", "GROUNDED" if row["grounded"] else "OPEN"
            ),
        }
        for (lane, fact), row in zip(c.targets, assessment["claims"], strict=True)
    ]
    return {
        "schema": "snakemath/packet-selection-v1",
        "archive": str(archive_path.absolute()),
        "mathfile": str(c.root / c.mathfile),
        "members": {
            name: {"bytes": size, "sha256": digest} for name, size, digest in c.members
        },
        "checkpoint": {
            "sha256": sha256(encode(checkpoint)),
            "path": str(checkpoint_path.absolute())
            if checkpoint_path is not None
            else None,
        },
        "admissions": {
            "sha256": assessment["admission_policy_sha256"],
            "admitted": sorted(admitted),
            "path": str(admissions_path.absolute())
            if admissions_path is not None
            else None,
        },
        "claims": claims,
    }


def assessment(
    c: Campaign,
    approvals: frozenset[str] = frozenset(),
    *,
    contents: Mapping[str, bytes] | None = None,
    reviewed: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if c.research is not None and reviewed is None:
        reviewed = {}
    active = {f.claim: (f.revision, f.scope) for _, f in c.targets}
    members: dict[str, list[tuple[str, int]]] = {}
    check_names(p for p, _, _ in c.members)
    for name, size, expected in c.members:
        if name != c.mathfile:
            members.setdefault(expected, []).append((name, size))
    verified: set[str] = set()
    findings = {}
    for step in sorted(c.routes, key=lambda route: route.identity):
        key = step.identity
        if key not in approvals:
            continue
        candidates = members.get(step.evidence, [])
        paths, errors = [], set()
        for name, size in candidates:
            try:
                if contents is None:
                    checked_member(c.root, name, size, step.evidence)
                else:
                    raw = contents[name]
                    if len(raw) != size or sha256(raw) != step.evidence:
                        raise ValueError("evidence differs from selection")
            except (FileNotFoundError, KeyError):
                errors.add("MISSING")
            except (ValueError, OSError):
                errors.add("INVALID")
            else:
                paths.append(name)
        review_bound = reviewed is None or reviewed.get(key) == step.evidence
        if reviewed is not None and review_bound:
            paths.append("retained research return")
        if paths and review_bound:
            verified.add(key)
        findings[key] = {
            "sha256": step.evidence,
            "availability": "AVAILABLE" if paths or "INVALID" in errors else "MISSING",
            "integrity": "MATCHED"
            if paths
            else "INVALID"
            if "INVALID" in errors
            else "NOT_CHECKED",
            "qualification": (
                "REVIEW_BOUND"
                if reviewed is not None and review_bound
                else "POLICY_SELECTED"
                if reviewed is None
                else "REVIEW_MISSING"
            ),
            "scope": step.conclusion.scope,
            "members": paths,
        }
    result = assess(active, c.routes, frozenset(verified))
    blocked = dict(result.blocked)
    for key, finding in findings.items():
        if blocked.get(key) == "ADMISSION_MISSING":
            if finding["integrity"] != "MATCHED":
                blocked[key] = (
                    "EVIDENCE_INVALID"
                    if finding["integrity"] == "INVALID"
                    else "EVIDENCE_MISSING"
                )
            elif finding["qualification"] == "REVIEW_MISSING":
                blocked[key] = "REVIEW_MISSING"
    return {
        "schema": "snakemath/assessment-v2",
        "admission_policy_sha256": sha256(encode(admission_record(c, approvals))),
        "campaign_sha256": c.identity,
        "owner_acceptance": "NOT_REQUESTED",
        "claims": [
            {"lane": label, "grounded": fact in result.closed}
            for label, fact in c.targets
        ],
        "supported": sorted(result.supported),
        "blocked": blocked,
        "evidence": findings,
    }


def policy(c: Campaign, path: Path | None) -> frozenset[str]:
    if path is None:
        return frozenset()
    raw = record(decode(path.read_bytes()), "schema", "campaign_sha256", "admitted")
    if (
        raw["schema"] != "snakemath/admissions-v1"
        or raw["campaign_sha256"] != c.identity
    ):
        raise ValueError("admission selection belongs to a different campaign")
    return frozenset(digest(x) for x in array(raw["admitted"]))


def parse_event(raw: object) -> Event:
    return Event(
        **record(raw, "event_id", "lane", "revision", "attempt", "action", "seconds")
    )


def historical_status(c: Campaign, envelopes: list[dict[str, Any]]) -> dict[str, Any]:
    """Reconstruct the report produced by the old CLI solely from archived events."""
    events = []
    for envelope in envelopes:
        row = record(envelope, "schema", "campaign_sha256", "event")
        if (
            row["schema"] != "snakemath/attempt-event-v1"
            or row["campaign_sha256"] != c.identity
        ):
            raise ValueError("historical event belongs to a different campaign")
        events.append(parse_event(row["event"]))
    return {
        **plan(c, tuple(events), historical=True),
        "schema": "snakemath/status-v1",
        "recorded_events": len(events),
        "owner_acceptance": "NOT_REQUESTED",
    }


def journal(c: Campaign, path: Path, event: Event | None = None) -> tuple[Event, ...]:
    """Serialize scratch event updates; an existing journal is bound to one campaign."""
    if event is not None and event.action in ("retained", "reported"):
        raise ValueError("research returns require a governed campaign")

    def validate(rows: list[dict[str, Any]]) -> tuple[Event, ...]:
        history = tuple(parse_event(row) for row in rows)
        replay(_legacy_events(history), c.revisions, c.budget)
        return history

    return journal_records(
        c, path, validate, (asdict(event),) if event is not None else ()
    )


def _legacy_events(history: tuple[Event, ...]) -> tuple[Event, ...]:
    # Historical operator attestations carry no verifiable research return.
    return tuple(
        replace(event, action="reported") if event.action == "qualified" else event
        for event in history
    )


def journal_sidecars(path: Path) -> tuple[Path, ...]:
    return tuple(path.with_name(path.name + s) for s in ("-journal", "-wal", "-shm"))


def check_journal_files(path: Path) -> None:
    for candidate in (path, *journal_sidecars(path)):
        try:
            metadata = candidate.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("journal and SQLite sidecars must be unaliased files")
        if metadata.st_nlink != 1:
            if candidate != path:
                raise ValueError("journal and SQLite sidecars must be unaliased files")
            # A completed journal restore may leave its known staging link.
            read_local(path.parent.resolve(strict=True), path.name)


def journal_records[T](
    c: Campaign,
    path: Path,
    validate: Callable[[list[dict[str, Any]]], T],
    entries: Sequence[dict[str, Any]] = (),
    *,
    require_existing: bool = False,
) -> T:
    if (
        not path.exists()
        and not path.is_symlink()
        and not entries
        and not require_existing
    ):
        return validate([])
    check_journal_files(path)
    mode = "rw" if require_existing else "rwc" if entries else "ro"
    uri = path.absolute().as_uri() + f"?mode={mode}"
    conn = sqlite3.connect(uri, uri=True, timeout=JOURNAL_TIMEOUT)
    try:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("BEGIN IMMEDIATE" if entries else "BEGIN")
        expected_schema = {
            "campaign": "CREATE TABLE campaign (selection TEXT PRIMARY KEY)",
            "events": "CREATE TABLE events (seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, payload BLOB NOT NULL)",
        }
        objects = dict(
            conn.execute("SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL")
        )
        if not objects:
            # An interrupted or rejected first transaction is logically an empty journal.
            if not entries:
                return validate([])
            for stmt in expected_schema.values():
                conn.execute(stmt)
            conn.execute("INSERT INTO campaign VALUES (?)", (c.identity,))
        elif objects != expected_schema:
            raise ValueError("this file is not a SnakeMath scratch journal")
        if conn.execute("SELECT selection FROM campaign").fetchall() != [(c.identity,)]:
            raise ValueError("journal belongs to another campaign revision")
        history = []
        for identity, blob in conn.execute(
            "SELECT id,payload FROM events ORDER BY seq"
        ):
            parsed = decode(blob)
            if not isinstance(parsed, dict) or parsed.get("event_id") != identity:
                raise ValueError("journal event identity mismatch")
            history.append(parsed)
        # bools and ints compare equal in Python but have different wire types.
        known = {row["event_id"]: row for row in history} if entries else {}
        additions = []
        for entry in entries:
            identity = entry["event_id"]
            payload = encode(entry)
            if identity in known:
                if encode(known[identity]) != payload:
                    raise ValueError("event id already describes different content")
                continue
            known[identity] = entry
            additions.append((identity, payload))
            history.append(entry)
        result = validate(history)
        if additions:
            conn.executemany(
                "INSERT INTO events(id,payload) VALUES (?,?)",
                additions,
            )
        conn.commit()
        return result
    finally:
        conn.close()


def legacy_packet_bytes(c: Campaign) -> bytes:
    return archive(c.name, c.identity, selected_files(c))


def research_outputs(
    c: Campaign,
    approvals: frozenset[str] = frozenset(),
    events: tuple[Event, ...] = (),
    *,
    checkpoint: dict[str, Any] | None = None,
    reviewed: Mapping[str, str] | None = None,
    round_plan: dict[str, Any] | None = None,
    qualified_returns: Mapping[str, dict[str, Any]] | None = None,
    refutation_revisions: Mapping[str, Mapping[str, str]] | None = None,
) -> dict[str, bytes]:
    check_names((p for p, _, _ in c.members), PACKET_RECORDS)
    contents = selected_files(c)
    planned = plan(c, events) if round_plan is None else round_plan
    assessed = assessment(c, approvals, contents=contents, reviewed=reviewed)
    if qualified_returns is not None:
        research_dispositions(c, assessed, qualified_returns, refutation_revisions)
    if c.research is not None and (checkpoint is None or round_plan is None):
        raise ValueError("governed packets require a selected journal checkpoint")
    research = {
        "schema": "snakemath/research-v2",
        "target_lock": [asdict(fact) for _, fact in c.targets],
        "derivations": [asdict(route) for route in c.routes],
        "admissions": admission_record(c, approvals),
        "checkpoint": checkpoint
        if checkpoint is not None
        else [asdict(e) for e in events],
        "native_assurance": "NOT_RUN",
        "residual_frontier": [
            row
            for row in assessed["claims"]
            if not row["grounded"] and row.get("disposition") != "REFUTED"
        ],
        "synthesis": {
            "return_refs": sorted(qualified_returns or {}),
            "supported": assessed["supported"],
            "blocked": assessed["blocked"],
        },
    }
    records = {"plan.json": encode(planned), "assessment.json": encode(assessed)}
    return {
        **records,
        "research.zip": archive(
            c.name,
            c.identity,
            {**contents, **records, "research.json": encode(research)},
            version=2,
        ),
    }


def research_dispositions(
    c: Campaign,
    assessed: dict[str, Any],
    qualified: Mapping[str, dict[str, Any]],
    refutation_revisions: Mapping[str, Mapping[str, str]] | None = None,
) -> None:
    refs: dict[str, list[str]] = {}
    active_revisions = c.revisions
    for identity, value in sorted(qualified.items()):
        for exception in value["exceptions"]:
            if exception["kind"] in ("helper_counterexample", "target_counterexample"):
                lane = exception["claim"]
                if (
                    refutation_revisions is None
                    or refutation_revisions[identity].get(lane)
                    == active_revisions[lane]
                ):
                    refs.setdefault(lane, []).append(identity)
    # Supported derivations include witness applications that the claim summary
    # deliberately does not promote to the uninstantiated target.
    supported = set(assessed["supported"]) if refs else set()
    supported_claims = {
        route.conclusion.claim
        for route in c.routes
        if supported and route.identity in supported
    }
    for row, (_, fact) in zip(assessed["claims"], c.targets, strict=True):
        refutations = refs.get(row["lane"], [])
        if refutations and fact.claim in supported_claims:
            raise ValueError(
                f"selected research contradicts grounding for {fact.claim}"
            )
        row["disposition"] = (
            "REFUTED" if refutations else "GROUNDED" if row["grounded"] else "OPEN"
        )
        row["refutations"] = refutations


def packet_bytes(c: Campaign, approvals: frozenset[str] = frozenset()) -> bytes:
    return research_outputs(c, approvals)["research.zip"]


def init(path: Path) -> None:
    value = {
        "schema": "snakemath/campaign-v1",
        "campaign": "example",
        "claims": [
            {
                "lane": "example",
                "claim": "example/two",
                "scope": "finite",
                "revision": sha256(b"1 + 1 = 2 over the natural numbers\n"),
            }
        ],
        "budget": {
            "per_lane": 1,
            "total_attempts": 1,
            "seconds_per_attempt": 60,
            "total_seconds": 60,
        },
        "members": {},
        "derivations": [],
    }
    publish_new(path, yaml.safe_dump(value, sort_keys=False).encode())
