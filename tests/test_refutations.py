from dataclasses import asdict, replace

import pytest

from snakemath import application as app
from snakemath import rounds
from snakemath.core.graph import Fact
from snakemath.core.wire import decode, encode, sha256
from test_application import answer, cli
from test_campaign_extensions import submission
from test_research_round import governed as governed


@pytest.mark.parametrize("witness", [None, "witness-1"])
def test_refutation_rejects_supported_applications(governed, tmp_path, witness):
    campaign, authority, proof = governed
    mathfile = campaign.root / campaign.mathfile
    settings = decode(mathfile.read_bytes())
    settings["budget"].update(total_attempts=2, total_seconds=20)
    base = campaign.routes[0]
    helper = replace(base.conclusion, witness=witness)
    dependent = Fact("test/dependent", sha256(b"dependent only"), "finite")
    alternative = Fact("test/alternative", sha256(b"independent option"), "finite")
    for lane, fact in [("dependent", dependent), ("alternative", alternative)]:
        settings["claims"].append(
            {
                "lane": lane,
                "claim": fact.claim,
                "revision": fact.revision,
                "scope": fact.scope,
            }
        )
    routes = [
        replace(base, conclusion=helper),
        replace(base, conclusion=dependent, premises=(helper,)),
        replace(base, conclusion=alternative, premises=(helper,)),
        replace(base, conclusion=alternative),
    ]
    settings["derivations"] = [asdict(route) for route in routes]
    settings["research"]["cards"][0]["conclusions"] += ["dependent", "alternative"]
    mathfile.write_bytes(encode(settings))

    campaign = app.load_campaign(mathfile)
    path = rounds.authority_path(campaign, authority)
    prove, challenge = rounds.cards(campaign)
    route_ids = [route.identity for route in routes]
    admitted = frozenset(route_ids)
    state = rounds.journal(campaign, path)
    state = rounds.complete_card(
        campaign,
        path,
        prove,
        *submission(campaign, state, prove, proof, derivations=route_ids),
    )
    before = tmp_path / "before.json"
    before.write_bytes(encode(rounds.checkpoint(campaign, state)))
    policy = tmp_path / "admissions.json"
    policy.write_bytes(encode(app.admission_record(campaign, admitted)))
    earlier = tmp_path / "before.zip"
    before_args = ("--checkpoint", before, "--admissions", policy)
    assert answer(mathfile, "assess", *before_args)["supported"] == sorted(admitted)
    answer(mathfile, "packet", "export", earlier, *before_args)

    exception = {
        "kind": "helper_counterexample",
        "claim": "test",
        "witness": witness or "an exact counterexample",
        "source_guards": "The example lies in the selected finite domain.",
        "mechanism": "The original conclusion fails at the selected example.",
    }
    state = rounds.complete_card(
        campaign,
        path,
        challenge,
        *submission(
            campaign, state, challenge, "Independent falsifier.", exceptions=[exception]
        ),
    )
    after = tmp_path / "after.json"
    after.write_bytes(encode(rounds.checkpoint(campaign, state)))
    rejected = tmp_path / "contradictory.zip"
    after_args = ("--checkpoint", after, "--admissions", policy)
    for command in [("assess",), ("packet", "export", rejected)]:
        outcome = cli(mathfile, *command, *after_args)
        assert outcome.returncode == 1
        assert (
            b"selected research contradicts grounding for test/claim" in outcome.stderr
        )
    assert not rejected.exists()
    answer(mathfile, "packet", "verify", earlier, *before_args)

    # The operator can select a consistent policy retaining even the blocked routes.
    policy.write_bytes(encode(app.admission_record(campaign, frozenset(route_ids[1:]))))
    assessed = answer(mathfile, "assess", *after_args)
    assert assessed["supported"] == [route_ids[-1]]
    assert {row["lane"]: row["disposition"] for row in assessed["claims"]} == {
        "test": "REFUTED",
        "dependent": "OPEN",
        "alternative": "GROUNDED",
    }
    assert assessed["blocked"][route_ids[1]] == "OPEN_PREMISES"
    assert assessed["blocked"][route_ids[2]] == "OPEN_PREMISES"
    selected = tmp_path / "consistent.zip"
    answer(mathfile, "packet", "export", selected, *after_args)
    answer(mathfile, "packet", "verify", selected, *after_args)
