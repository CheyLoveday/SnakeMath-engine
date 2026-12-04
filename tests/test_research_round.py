from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

import pytest

from snakemath import application as app
from snakemath import cli, rounds
from snakemath.core.attempts import Event
from snakemath.core.wire import encode, sha256

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def governed(tmp_path):
    authority = tmp_path / "authority"
    authority.mkdir()
    proof = "independently checked finite result\n"
    revision = sha256(b"two plus two equals four")
    source = b"selected source\n"
    cards = [
        {
            "id": name,
            "round": "test",
            "obligation": "test",
            "gap": "open_premise",
            "route": name,
            "representation": name,
            "preservation": "finite result",
            "method": name,
            "inputs": [sha256(source)],
            "conclusions": ["test"],
            "adverse": "different exact result",
            "stop": "a qualified return",
            "reentry": "new evidence",
            "return_contract": "checked finite result",
            "seconds": 10,
            "parent": None,
        }
        for name in ("left", "right")
    ]
    test = {"claim": "test/claim", "scope": "finite", "revision": revision}
    cfg = {
        "schema": "snakemath/campaign-v2",
        "campaign": "test",
        "claims": [{"lane": "test", **test}],
        "derivations": [
            {
                "conclusion": {**test, "witness": None},
                "premises": [],
                "joins": [],
                "kind": "finite_check",
                "evidence": sha256(proof.encode()),
            }
        ],
        "budget": {
            "per_lane": 1,
            "total_attempts": 1,
            "seconds_per_attempt": 10,
            "total_seconds": 10,
        },
        "members": {"source.txt": {"bytes": len(source), "sha256": sha256(source)}},
        "research": {
            "source": {
                "owner": "test/source",
                "commit": "a" * 40,
                "path": "source.txt",
                "member": "source.txt",
                "sha256": sha256(source),
            },
            "allocation": {
                "id": "unit",
                "authority_sha256": sha256(str(authority).encode()),
            },
            "cards": cards,
        },
    }
    path = tmp_path / "Mathfile.yaml"
    path.write_bytes(encode(cfg))
    (tmp_path / "source.txt").write_bytes(source)
    c = app.load_campaign(path)
    return c, authority, proof


@pytest.mark.parametrize(("contenders", "slots"), [(2, 1), (24, 3)])
def test_processes_share_budget_across_project_roots(
    governed, tmp_path, contenders, slots
):
    c, authority, _ = governed
    mathfile = tmp_path / c.mathfile
    cfg = json.loads(mathfile.read_bytes())
    template = cfg["research"]["cards"][0]
    names = [f"card-{i}" for i in range(contenders)]
    cfg["research"]["cards"] = [{**template, "id": name} for name in names]
    cfg["budget"].update(total_attempts=slots, total_seconds=10 * slots)
    mathfile.write_bytes(encode(cfg))
    c = app.load_campaign(mathfile)
    selected = rounds.authority_path(c, authority)
    alternate = tmp_path / "other"
    alternate.mkdir()
    other_project = tmp_path / "consumer"
    other_project.mkdir()
    for name in ("Mathfile.yaml", "source.txt"):
        (other_project / name).write_bytes((tmp_path / name).read_bytes())

    def reserve(name: str):
        order = (
            tmp_path if names.index(name) % 2 == 0 else other_project
        ) / "Mathfile.yaml"
        request = tmp_path / f"{name}.json"
        event = Event(f"{name}/reserve", name, c.revisions["test"], name, "reserve", 10)
        request.write_bytes(
            encode(
                {
                    "schema": "snakemath/attempt-event-v2",
                    "campaign_sha256": c.identity,
                    "event": asdict(event),
                }
            )
        )
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "snakemath.cli",
                "-m",
                str(order),
                "--authority",
                str(authority),
                "ingest",
                "--event",
                str(request),
            ],
            cwd=order.parent,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
            capture_output=True,
            timeout=20,
        )

    with ThreadPoolExecutor(contenders) as pool:
        responses = list(pool.map(reserve, names))
    assert sum(r.returncode == 0 for r in responses) == slots
    assert (
        sum(r.returncode == 1 and b"ATTEMPT_BUDGET" in r.stderr for r in responses)
        == contenders - slots
    )
    state = rounds.journal(c, selected)
    assert len(state.events) == slots
    assert sum(event.seconds for event in state.events) == slots * 10
    with pytest.raises(ValueError, match="differs from campaign"):
        rounds.authority_path(c, alternate)
    assert list(alternate.iterdir()) == []


@pytest.mark.parametrize("prefix", ["left", "dispatcher-ticket"])
def test_restart_after_retention_and_verify_against_frozen_checkpoint(
    governed, tmp_path, prefix
):
    c, authority, proof = governed
    journal = rounds.authority_path(c, authority)
    card = rounds.cards(c)[0]
    policy = frozenset({c.routes[0].identity})
    result = {
        "campaign_sha256": c.identity,
        "card_sha256": sha256(encode(asdict(card))),
        "attempt": "left",
        "kind": "finite_result",
        "scope": "finite",
        "artifacts": {"proof.txt": proof},
        "exceptions": [],
        "residual": "remaining cases",
        "stop_reason": "finite case checked",
        "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
    }
    review = {
        "return_sha256": sha256(encode(result)),
        "decision": "QUALIFIED",
        "basis": "INDEPENDENT_CHECK",
        "reviewer": "separate oracle",
        "findings": "matches",
        "derivations": list(policy),
    }

    def event(action, seconds=0):
        return asdict(
            Event(
                f"{prefix}/{action}",
                "left",
                c.revisions["test"],
                "left",
                action,
                seconds,
            )
        )

    initial = rounds.journal(c, journal, event("reserve", 10))
    with pytest.raises(ValueError, match="retained research return"):
        rounds.journal(c, journal, {**event("qualified"), "review": review})
    assert rounds.journal(c, journal) == initial
    pending = rounds.journal(c, journal, {**event("retained"), "return": result})
    assert rounds.planned(c, pending)["attempts"][0]["state"] == "retained"
    frozen = tmp_path / "initial.json"
    frozen.write_bytes(encode(rounds.checkpoint(c, pending)))
    before = rounds.outputs(c, policy, pending)
    with pytest.raises(ValueError, match="different return bytes"):
        rounds.complete_card(
            c, journal, card, encode({**result, "residual": "changed"}), encode(review)
        )
    with pytest.raises(ValueError, match="independent check"):
        rounds.complete_card(
            c, journal, card, encode(result), encode({**review, "basis": "SELF_REVIEW"})
        )
    final = rounds.complete_card(c, journal, card, encode(result), encode(review))
    assert (
        rounds.complete_card(c, journal, card, encode(result), encode(review)) == final
    )
    assert [e.action for e in final.events] == ["reserve", "retained", "qualified"]
    after = rounds.outputs(c, policy, final)
    assert json.loads(after["assessment.json"])["claims"][0]["grounded"]
    assert after["research.zip"] != before["research.zip"]
    assert rounds.outputs(c, policy, rounds.checkpoint_snapshot(c, frozen)) == before


def test_checkpoint_and_controller_run_only_reviewed_followups(governed, tmp_path):
    pytest.importorskip("snakemake")
    c, authority, proof = governed
    mathfile = tmp_path / "Mathfile.yaml"
    cfg = json.loads(mathfile.read_bytes())
    cfg["research"]["cards"] = cfg["research"]["cards"][:1]
    cfg["research"]["adaptive"] = {
        "max_depth": 1,
        "seconds_per_child": 5,
        "triggers": ["missing_lemma", "representation_collision", "blocked_route"],
    }
    cfg["budget"]["total_attempts"] = 2
    cfg["budget"]["total_seconds"] = 15
    cfg["claims"].append(
        {
            "lane": "open",
            "claim": "test/open",
            "scope": "finite",
            "revision": sha256(b"the remaining bounded obligation"),
        }
    )
    mathfile.write_bytes(encode(cfg))
    c = app.load_campaign(mathfile)
    submissions, reviews = tmp_path / "submissions", tmp_path / "reviews"
    submissions.mkdir()
    reviews.mkdir()
    addressed = {
        "kind": "representation_collision",
        "claim": "open",
        "witness": "two legal histories share one projected value",
        "source_guards": "the histories meet the retained conditions",
        "mechanism": "the query needs their distinguishing coordinate",
    }

    def submit(card, *, obligations, exceptions, derivations):
        result = {
            "campaign_sha256": c.identity,
            "card_sha256": sha256(encode(asdict(card))),
            "attempt": card.id,
            "kind": "finite_result",
            "scope": "finite",
            "artifacts": {"proof.txt": proof},
            "exceptions": exceptions,
            "residual": "remaining cases",
            "stop_reason": "finite case checked",
            "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
            "obligations": obligations,
        }
        review = {
            "return_sha256": sha256(encode(result)),
            "decision": "QUALIFIED",
            "basis": "INDEPENDENT_CHECK",
            "reviewer": "separate oracle",
            "findings": "matches",
            "derivations": derivations,
        }
        (submissions / f"{card.id}.json").write_bytes(encode(result))
        (reviews / f"{card.id}.json").write_bytes(encode(review))

    parent = rounds.cards(c)[0]
    submit(
        parent,
        obligations=[
            {
                "kind": "missing_lemma",
                "claim": "open",
                "detail": "prove an exact extension",
            }
        ],
        exceptions=[addressed],
        derivations=[c.routes[0].identity],
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    results = tmp_path / "results"

    def cli(*args):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "snakemath.cli",
                "-m",
                str(mathfile),
                "--authority",
                str(authority),
                *map(str, args),
            ],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            timeout=120,
        )

    args = (
        "run",
        "--directory",
        results,
        "--submissions",
        submissions,
        "--reviews",
        reviews,
    )
    journal = rounds.authority_path(c, authority)
    assert cli(*args, "--round", "test", "--dry-run").returncode == 0
    assert not journal.exists()
    root = cli(*args, "--round", "test")
    assert root.returncode == 0, root.stderr.decode()
    assert b"checkpoint inspect_frontier" in root.stderr
    assert root.stderr.count(b"localrule triage_followup:") == 2
    state = rounds.journal(c, journal)
    assert len(state.events) == 3
    assert {p.finding.kind for p in state.proposals} == {
        "missing_lemma",
        "representation_collision",
    }
    assert all(
        p.card.parent == parent.id and p.card.seconds == 5 for p in state.proposals
    )
    assert len(list(results.glob("*/triage-*.json"))) == 2

    first, deferred = state.proposals
    submit(
        first.card,
        obligations=[
            {"kind": "blocked_route", "claim": "open", "detail": "seek a direct route"}
        ],
        exceptions=[],
        derivations=[],
    )
    child_review = reviews / f"{first.card.id}.json"
    valid_review = child_review.read_bytes()
    child_review.write_bytes(
        encode({**json.loads(valid_review), "return_sha256": "0" * 64})
    )
    rejected = cli(*args, "--advance")
    assert rejected.returncode == 1
    assert b"review selects different return bytes" in rejected.stderr
    assert b"Snakemake exited" not in rejected.stderr
    assert rounds.journal(c, journal) == state
    child_review.write_bytes(valid_review)
    second = cli(*args, "--advance")
    assert second.returncode == 0, second.stderr.decode()
    finished = rounds.journal(c, journal)
    assert [e.lane for e in finished.events if e.action == "reserve"] == [
        parent.id,
        first.card.id,
    ]
    assert finished.proposals == state.proposals
    planned = rounds.planned(c, finished)
    assert {row["id"]: row["stop_reason"] for row in planned["cards"]}[
        deferred.card.id
    ] == "ATTEMPT_BUDGET"

    submit(deferred.card, obligations=[], exceptions=[], derivations=[])
    assert cli(*args, "--advance").returncode == 0
    assert rounds.journal(c, journal) == finished


def test_changed_card_input_rejected_before_reserving(governed, tmp_path):
    c, authority, _ = governed
    filename = tmp_path / c.mathfile
    cfg = json.loads(filename.read_bytes())
    expected = b"v1"
    cfg["members"]["terms.txt"] = {"bytes": len(expected), "sha256": sha256(expected)}
    cfg["research"]["cards"][0]["inputs"].append(sha256(expected))
    filename.write_bytes(encode(cfg))
    (tmp_path / "terms.txt").write_bytes(b"v2")
    c = app.load_campaign(filename)
    row = asdict(Event("dispatch", "left", c.revisions["test"], "study", "reserve", 10))
    event = tmp_path / "event.json"
    event.write_bytes(
        encode(
            {
                "schema": "snakemath/attempt-event-v2",
                "campaign_sha256": c.identity,
                "event": row,
            }
        )
    )
    args = [
        "-m",
        str(filename),
        "--authority",
        str(authority),
        "ingest",
        "--event",
        str(event),
    ]
    assert cli.main(args) == 1
    journal = rounds.authority_path(c, authority)
    assert not journal.exists()
    (tmp_path / "terms.txt").write_bytes(expected)
    assert cli.main(args) == 0
    assert len(rounds.journal(c, journal).events) == 1


def test_idempotence_compares_wire_bytes(governed):
    c, authority, _ = governed
    path = rounds.authority_path(c, authority)
    row = asdict(Event("r", "left", c.revisions["test"], "study", "reserve", 10))
    rounds.journal(c, path, row)
    unknown = {**row, "event_id": "u", "action": "unknown", "seconds": 0}
    state = rounds.journal(c, path, unknown)
    with pytest.raises(ValueError):
        rounds.journal(c, path, {**unknown, "seconds": False})
    assert rounds.journal(c, path) == state


def test_new_argument_from_return_requires_exact_review_and_admission(
    governed, tmp_path
):
    from dataclasses import replace

    c, authority, _ = governed
    card = rounds.cards(c)[0]
    new_proof = "Computed independently after the campaign was frozen."
    route = replace(c.routes[0], evidence=sha256(new_proof.encode()))
    result = {
        "campaign_sha256": c.identity,
        "card_sha256": sha256(encode(asdict(card))),
        "attempt": "fresh",
        "kind": "finite_result",
        "scope": "finite",
        "artifacts": {"check.txt": new_proof},
        "exceptions": [],
        "residual": "general case open",
        "stop_reason": "checked",
        "observed": {"wall_ms": 1, "native_assurance": "NOT_RUN"},
        "derivations": [asdict(route)],
    }

    def decision(value, approved):
        return encode(
            {
                "return_sha256": sha256(encode(value)),
                "decision": "QUALIFIED",
                "basis": "INDEPENDENT_CHECK",
                "reviewer": "second checker",
                "findings": "checked finite case",
                "derivations": approved,
            }
        )

    journal = rounds.authority_path(c, authority)
    for wrong in (
        replace(route, evidence=sha256(b"missing")),
        replace(route, conclusion=replace(route.conclusion, revision="0" * 64)),
        replace(route, premises=(replace(route.conclusion, scope="universal"),)),
        replace(route, kind="reviewed_argument"),
    ):
        other = {**result, "derivations": [asdict(wrong)]}
        with pytest.raises(ValueError):
            rounds.complete_card(
                c, journal, card, encode(other), decision(other, [wrong.identity])
            )
    assert not journal.exists()
    state = rounds.complete_card(
        c, journal, card, encode(result), decision(result, [route.identity])
    )
    for policy, expected in ((frozenset(), False), (frozenset({route.identity}), True)):
        output = rounds.outputs(c, policy, state)
        assert (
            json.loads(output["assessment.json"])["claims"][0]["grounded"] is expected
        )
    fixture = {"campaign_sha256": c.identity, "revisions": {"test/claim": "0" * 64}}
    assert rounds.reassess(c, state, frozenset({route.identity}), fixture)[
        "reopened"
    ] == ["test"]


def test_nonadaptive_plan_matches_reservation_wall_budget(governed, tmp_path):
    c, authority, _ = governed
    mathfile = tmp_path / c.mathfile
    cfg = json.loads(mathfile.read_bytes())
    cfg["budget"].update(total_attempts=2, total_seconds=15)
    mathfile.write_bytes(encode(cfg))
    c = app.load_campaign(mathfile)
    journal = rounds.authority_path(c, authority)
    left = asdict(
        Event("left/reserve", "left", c.revisions["test"], "left", "reserve", 10)
    )
    right = {**left, "event_id": "right/reserve", "lane": "right", "attempt": "right"}
    state = rounds.journal(c, journal, left)
    cards = {card["id"]: card for card in rounds.planned(c, state)["cards"]}
    assert cards["left"]["stop_reason"] == "RECOVER_OR_FINISH_EXISTING_ATTEMPT"
    assert cards["right"]["stop_reason"] == "WALL_BUDGET"
    with pytest.raises(ValueError, match="WALL_BUDGET"):
        rounds.journal(c, journal, right)


@pytest.mark.parametrize("wall_seconds", [15, 20])
def test_round_preflights_all_pairs_and_recovers_retained_attempt(
    governed, tmp_path, wall_seconds
):
    pytest.importorskip("snakemake")
    c, authority, proof = governed
    mathfile = tmp_path / c.mathfile
    cfg = json.loads(mathfile.read_bytes())
    cfg["budget"].update(total_attempts=2, total_seconds=wall_seconds)
    mathfile.write_bytes(encode(cfg))
    c = app.load_campaign(mathfile)
    path = rounds.authority_path(c, authority)
    submissions, reviews, results = (
        tmp_path / name for name in ("returns", "reviews", "results")
    )
    submissions.mkdir()
    reviews.mkdir()

    def submit(card, **changes):
        result = {
            "campaign_sha256": c.identity,
            "card_sha256": sha256(encode(asdict(card))),
            "attempt": card.id,
            "kind": "finite_result",
            "scope": "finite",
            "artifacts": {"proof.txt": proof},
            "exceptions": [],
            "residual": "remaining cases",
            "stop_reason": "finite case checked",
            "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
            **changes,
        }
        (submissions / f"{card.id}.json").write_bytes(encode(result))
        (reviews / f"{card.id}.json").write_bytes(
            encode(
                {
                    "return_sha256": sha256(encode(result)),
                    "decision": "QUALIFIED",
                    "basis": "INDEPENDENT_CHECK",
                    "reviewer": "separate oracle",
                    "findings": "matches",
                    "derivations": [c.routes[0].identity],
                }
            )
        )
        return result

    def run(*options):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "snakemath.cli",
                "-m",
                str(mathfile),
                "--authority",
                str(authority),
                "run",
                "--round",
                "test",
                "--directory",
                str(results),
                "--submissions",
                str(submissions),
                "--reviews",
                str(reviews),
                *options,
            ],
            cwd=tmp_path,
            capture_output=True,
            timeout=120,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        )

    left, right = rounds.cards(c)
    retained = submit(left)
    submit(right)
    right_review = reviews / "right.json"
    valid_review = right_review.read_bytes()
    invalid_review = encode({**json.loads(valid_review), "return_sha256": "0" * 64})
    right_review.write_bytes(invalid_review)

    for options in (("--dry-run",), ()):
        rejected = run(*options)
        assert rejected.returncode == 1
        assert b"review selects different return bytes" in rejected.stderr
        assert b"Snakemake exited" not in rejected.stderr
        assert not path.exists()
        assert not results.exists()

    submit(right, card_sha256="0" * 64)
    wrong_card = run()
    assert wrong_card.returncode == 1
    assert b"different campaign, card or attempt" in wrong_card.stderr
    assert not path.exists()
    assert not results.exists()

    submit(right, attempt=left.id)
    duplicate = run()
    assert duplicate.returncode == 1
    assert b"existing attempt phase has different selected content" in duplicate.stderr
    assert not path.exists()
    assert not results.exists()
    submit(right)

    if wall_seconds == 15:
        over_budget = run()
        assert over_budget.returncode == 1
        assert b"WALL_BUDGET" in over_budget.stderr
        assert not path.exists()
        assert not results.exists()
        return

    for card in (left, right):
        rounds.journal(
            c,
            path,
            asdict(
                Event(
                    f"dispatcher/{card.id}",
                    card.id,
                    c.revisions["test"],
                    card.id,
                    "reserve",
                    10,
                )
            ),
        )
    held = asdict(
        Event("worker/interrupted", left.id, c.revisions["test"], left.id, "retained")
    )
    pending = rounds.journal(c, path, {**held, "return": retained})
    frozen = path.read_bytes()
    right_review.write_bytes(invalid_review)
    rejected = run()
    assert rejected.returncode == 1
    assert b"review selects different return bytes" in rejected.stderr
    assert path.read_bytes() == frozen
    assert not results.exists()

    right_review.write_bytes(valid_review)
    recovered = run()
    assert recovered.returncode == 0, recovered.stderr.decode()
    finished = rounds.journal(c, path)
    assert finished.records[:3] == pending.records
    assert [(e.lane, e.action) for e in finished.events[3:]] == [
        ("left", "qualified"),
        ("right", "retained"),
        ("right", "qualified"),
    ]
    repeated = run()
    assert repeated.returncode == 0, repeated.stderr.decode()
    assert rounds.journal(c, path) == finished
    assert json.loads(repeated.stdout) == json.loads(recovered.stdout)
