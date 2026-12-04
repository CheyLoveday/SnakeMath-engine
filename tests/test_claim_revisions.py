from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

import pytest

from snakemath import application as app
from snakemath import rounds
from snakemath.core.attempts import Event
from snakemath.core.graph import Fact
from snakemath.core.wire import decode, encode, sha256
from test_application import answer, cli
from test_campaign_extensions import submission
from test_research_round import governed as governed


def proposal(path, campaign, snapshot, fact, statement):
    path.write_bytes(
        encode(
            {
                "schema": "snakemath/claim-revision-v1",
                "campaign_sha256": campaign.identity,
                "checkpoint_sha256": sha256(
                    encode(rounds.checkpoint(campaign, snapshot))
                ),
                "replacements": [
                    {
                        "claim": fact.claim,
                        "previous_revision": fact.revision,
                        "scope": fact.scope,
                        "statement": statement,
                    }
                ],
                "cards": [],
            }
        )
    )
    return path


def dispositions(response):
    return {row["lane"]: row["disposition"] for row in response["claims"]}


def test_corrected_claim_drops_old_and_inflight_refutations(governed, tmp_path):
    campaign, authority, _ = governed
    mathfile = campaign.root / campaign.mathfile
    settings = decode(mathfile.read_bytes())
    settings["claims"][0]["revision"] = sha256(b"Every prime at most seven is odd.")
    settings["derivations"] = []
    cards = settings["research"]["cards"]
    cards.append({**cards[0], "id": "untouched"})
    settings["budget"].update(total_attempts=3, total_seconds=30)
    mathfile.write_bytes(encode(settings))
    campaign = app.load_campaign(mathfile)
    path = rounds.authority_path(campaign, authority)
    first, pending, unused = rounds.cards(campaign)
    fact = campaign.targets[0][1]
    exception = {
        "kind": "target_counterexample",
        "claim": "test",
        "witness": "p = 2",
        "source_guards": "2 is prime and at most seven.",
        "mechanism": "2 is even.",
    }
    base = rounds.journal(campaign, path)
    early = submission(
        campaign, base, first, "earlier evidence", exceptions=[exception]
    )
    before = rounds.complete_card(campaign, path, first, *early)
    pending_event = Event(
        "dispatch/pending",
        pending.id,
        fact.revision,
        pending.id,
        "reserve",
        pending.seconds,
    )
    before = rounds.journal(campaign, path, asdict(pending_event))
    late = submission(campaign, before, pending, "later report", exceptions=[exception])
    prior = tmp_path / "prior.json"
    previous = answer(
        mathfile, "--authority", authority, "status", "--checkpoint-out", prior
    )
    assert dispositions(answer(mathfile, "assess", "--checkpoint", prior)) == {
        "test": "REFUTED"
    }

    order = proposal(
        tmp_path / "revision.json",
        campaign,
        before,
        fact,
        "Every prime from three through seven is odd.",
    )
    answer(mathfile, "--authority", authority, "revise", "--proposal", order)
    assert dispositions(answer(mathfile, "--authority", authority, "assess")) == {
        "test": "OPEN"
    }
    active = rounds.journal(campaign, path)
    stops = {
        card["id"]: card["stop_reason"]
        for card in rounds.planned(campaign, active)["cards"]
    }
    assert stops[pending.id] == "RECOVER_OR_FINISH_EXISTING_ATTEMPT"
    assert stops[unused.id] == "STALE_CLAIM_REVISION"
    bad = submission(campaign, before, unused, "stale report", exceptions=[exception])

    with pytest.raises(ValueError, match="superseded claim revision"):
        rounds.complete_card(campaign, path, unused, *bad)
    assert rounds.journal(campaign, path) == active

    finished = rounds.complete_card(campaign, path, pending, *late)
    assert finished.records[: len(before.records)] == before.records
    current = tmp_path / "current.json"
    result = answer(
        mathfile, "--authority", authority, "status", "--checkpoint-out", current
    )
    assert result["recorded_events"] == previous["recorded_events"] + 3
    assert sum(attempt["reserved"] for attempt in result["attempts"]) == 20
    assert dispositions(answer(mathfile, "assess", "--checkpoint", current)) == {
        "test": "OPEN"
    }
    assert dispositions(answer(mathfile, "assess", "--checkpoint", prior)) == {
        "test": "REFUTED"
    }


def test_only_used_premises_reopen_and_historical_packet_still_verifies(
    governed, tmp_path
):
    campaign, authority, proof = governed
    mathfile = campaign.root / campaign.mathfile
    settings = decode(mathfile.read_bytes())
    declared = campaign.routes[0]
    parent = declared.conclusion
    other = Fact("test/independent", sha256(b"independent claim"), "finite")
    dependent = Fact("test/dependent", sha256(b"one route"), "finite")
    either = Fact("test/either", sha256(b"two routes"), "finite")
    for lane, fact in [("other", other), ("dependent", dependent), ("either", either)]:
        settings["claims"].append(
            {
                "lane": lane,
                "claim": fact.claim,
                "scope": fact.scope,
                "revision": fact.revision,
            }
        )
    routes = (
        declared,
        replace(declared, conclusion=other),
        replace(declared, conclusion=dependent, premises=(parent,)),
        replace(declared, conclusion=either, premises=(parent,)),
        replace(declared, conclusion=either, premises=(other,)),
    )
    settings["derivations"] = [asdict(route) for route in routes]
    settings["research"]["cards"][0]["conclusions"] = [
        "test",
        "other",
        "dependent",
        "either",
    ]
    mathfile.write_bytes(encode(settings))
    campaign = app.load_campaign(mathfile)
    path = rounds.authority_path(campaign, authority)
    card = rounds.cards(campaign)[0]
    admitted = frozenset(route.identity for route in routes)
    initial = rounds.journal(campaign, path)
    bundle = submission(campaign, initial, card, proof, derivations=sorted(admitted))
    before = rounds.complete_card(campaign, path, card, *bundle)
    old = tmp_path / "old.json"
    answer(mathfile, "--authority", authority, "status", "--checkpoint-out", old)
    policy = tmp_path / "admissions.json"
    policy.write_bytes(encode(app.admission_record(campaign, admitted)))
    old_args = ("--admissions", policy, "--checkpoint", old)
    first_packet = tmp_path / "before.zip"
    old_sha = answer(mathfile, "packet", "export", first_packet, *old_args)[
        "archive_sha256"
    ]
    assert set(dispositions(answer(mathfile, "assess", *old_args)).values()) == {
        "GROUNDED"
    }

    change = proposal(
        tmp_path / "change.json", campaign, before, parent, "New premise."
    )
    answer(mathfile, "--authority", authority, "revise", "--proposal", change)
    assessment = answer(
        mathfile, "--authority", authority, "assess", "--admissions", policy
    )
    assert dispositions(assessment) == {
        "test": "OPEN",
        "dependent": "OPEN",
        "other": "GROUNDED",
        "either": "GROUNDED",
    }
    assert set(assessment["supported"]) == {routes[1].identity, routes[4].identity}
    assert assessment["owner_acceptance"] == "NOT_REQUESTED"
    assert (
        answer(mathfile, "packet", "verify", first_packet, *old_args)["archive_sha256"]
        == old_sha
    )
    current = tmp_path / "current.json"
    answer(mathfile, "--authority", authority, "status", "--checkpoint-out", current)
    assert (
        cli(
            mathfile,
            "packet",
            "verify",
            first_packet,
            "--admissions",
            policy,
            "--checkpoint",
            current,
        ).returncode
        == 1
    )


def test_concurrent_revision_retries_and_prevents_revision_recycling(
    governed, tmp_path
):
    campaign, authority, proof = governed
    mathfile = campaign.root / campaign.mathfile
    path = rounds.authority_path(campaign, authority)
    first = rounds.cards(campaign)[0]
    start = rounds.journal(campaign, path)
    before = rounds.complete_card(
        campaign, path, first, *submission(campaign, start, first, proof)
    )
    original = campaign.targets[0][1]
    choices = [
        proposal(
            tmp_path / f"change-{i}.json",
            campaign,
            before,
            original,
            f"Alternative {i}.",
        )
        for i in range(2)
    ]

    def revise(file):
        return cli(mathfile, "--authority", authority, "revise", "--proposal", file)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(revise, choices))
    assert sorted(result.returncode for result in results) == [0, 1]
    assert b"exact preceding checkpoint" in next(
        result.stderr for result in results if result.returncode == 1
    )
    winner = next(i for i, result in enumerate(results) if result.returncode == 0)
    committed = rounds.journal(campaign, path)
    assert len(committed.records) == len(before.records) + 1
    assert revise(choices[winner]).returncode == 0
    assert rounds.journal(campaign, path) == committed
    old_text = f"Alternative {winner}."
    winning = replace(original, revision=sha256(old_text.encode()))
    stale = proposal(
        tmp_path / "stale.json", campaign, committed, original, "Third statement."
    )
    stale_result = revise(stale)
    assert stale_result.returncode == 1
    assert b"current claim revision" in stale_result.stderr
    assert rounds.journal(campaign, path) == committed
    third = proposal(
        tmp_path / "third.json", campaign, committed, winning, "Third statement."
    )
    assert revise(third).returncode == 0
    latest = rounds.journal(campaign, path)
    recycled = proposal(
        tmp_path / "recycled.json",
        campaign,
        latest,
        replace(original, revision=sha256(b"Third statement.")),
        old_text,
    )
    recycled_result = revise(recycled)
    assert recycled_result.returncode == 1
    assert b"previously unused revision" in recycled_result.stderr
    assert rounds.journal(campaign, path) == latest
