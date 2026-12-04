from dataclasses import asdict, replace
from shutil import copyfile

import pytest

from snakemath import application as app
from snakemath import rounds
from snakemath.core.graph import Fact
from snakemath.core.wire import decode, encode, sha256
from test_research_round import governed as governed


def submission(campaign, state, card, proof, *, exceptions=(), derivations=()):
    planned = rounds.planned(campaign, state)["cards"]
    selection = next(item for item in planned if item["id"] == card.id)
    result = encode(
        {
            "campaign_sha256": campaign.identity,
            "card_sha256": selection["card_sha256"],
            "attempt": card.id,
            "kind": "counterexample" if exceptions else "finite_result",
            "scope": "finite",
            "artifacts": {"proof.txt": proof},
            "exceptions": list(exceptions),
            "residual": "Other cases remain open.",
            "stop_reason": "Checked the selected instance.",
            "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
        }
    )
    review = encode(
        {
            "return_sha256": sha256(result),
            "decision": "QUALIFIED",
            "basis": "INDEPENDENT_CHECK",
            "reviewer": "fixture reader",
            "findings": "Checked the submitted instance.",
            "derivations": list(derivations),
        }
    )
    return result, review


@pytest.mark.parametrize("invalid", ["future claim", "stale revision", "wrong scope"])
def test_review_requires_current_premises_on_a_declared_route(governed, invalid):
    campaign, authority, proof = governed
    target = campaign.targets[0][1]
    if invalid == "future claim":
        premise = Fact("test/future", sha256(b"A proposed future claim."), "finite")
    elif invalid == "stale revision":
        premise = replace(target, revision=sha256(b"A different statement."))
    else:
        premise = replace(target, scope="universal")
    declared = campaign.routes[0]
    stale = replace(declared, premises=(premise,))
    mathfile = campaign.root / campaign.mathfile
    config = decode(mathfile.read_bytes())
    config["derivations"].append(asdict(stale))
    mathfile.write_bytes(encode(config))
    campaign = app.load_campaign(mathfile)
    path = rounds.authority_path(campaign, authority)
    before = rounds.journal(campaign, path)
    card = rounds.cards(campaign)[0]

    bundle = submission(campaign, before, card, proof, derivations=[stale.identity])
    with pytest.raises(ValueError, match="reviewed derivations"):
        rounds.complete_card(campaign, path, card, *bundle)
    assert rounds.journal(campaign, path) == before

    valid = submission(campaign, before, card, proof, derivations=[declared.identity])
    after = rounds.complete_card(campaign, path, card, *valid)
    assert set(after.reviewed) == {declared.identity}


def test_counterexample_binds_the_statement_in_its_own_extension(governed, tmp_path):
    campaign, authority, proof = governed
    mathfile = campaign.root / campaign.mathfile
    config = decode(mathfile.read_bytes())
    config["budget"].update(total_attempts=3, total_seconds=30)
    mathfile.write_bytes(encode(config))
    campaign = app.load_campaign(mathfile)
    original_path = rounds.authority_path(campaign, authority)
    left, right = rounds.cards(campaign)
    empty = rounds.journal(campaign, original_path)
    first, review = submission(campaign, empty, left, proof)
    parent = rounds.complete_card(campaign, original_path, left, first, review)
    checkpoint = rounds.checkpoint(campaign, parent)
    checkpoint_id = sha256(encode(checkpoint))
    card = replace(
        right,
        id="check-primes",
        round="extended",
        obligation="small-primes",
        conclusions=("small-primes",),
        inputs=(sha256(first),),
    )

    def fork(name, statement):
        path = tmp_path / f"{name}.sqlite"
        copyfile(original_path, path)
        proposal = {
            "schema": "snakemath/campaign-extension-v1",
            "campaign_sha256": campaign.identity,
            "checkpoint_sha256": checkpoint_id,
            "claims": [
                {
                    "lane": "small-primes",
                    "claim": "test/small-primes",
                    "scope": "finite",
                    "statement": statement,
                }
            ],
            "cards": [asdict(card)],
        }
        entry = rounds.extension_event(decode(encode(proposal)))
        return path, rounds.journal(campaign, path, entry)

    odd_path, odd = fork("odd", "Every prime at most 7 is odd.")
    lower_path, lower = fork("lower", "Every prime at most 7 is at least 2.")
    exception = {
        "kind": "target_counterexample",
        "claim": "small-primes",
        "witness": "p=2",
        "source_guards": "2 is prime and lies in the selected interval.",
        "mechanism": "2 is even.",
    }
    selected = submission(campaign, odd, card, "2 is even.", exceptions=[exception])
    closed = rounds.complete_card(campaign, odd_path, card, *selected)
    assessed = decode(rounds.outputs(campaign, frozenset(), closed)["assessment.json"])
    assert assessed["claims"][-1]["disposition"] == "REFUTED"
    assert assessed["owner_acceptance"] == "NOT_REQUESTED"

    with pytest.raises(ValueError, match="different campaign, card or attempt"):
        rounds.complete_card(campaign, lower_path, card, *selected)
    assert rounds.journal(campaign, lower_path) == lower

    # A card frozen in the parent campaign cannot refer to either later statement.
    earlier = submission(
        campaign,
        lower,
        right,
        "2 is even.",
        exceptions=[{**exception, "kind": "helper_counterexample"}],
    )
    with pytest.raises(ValueError, match="exact campaign claim"):
        rounds.complete_card(campaign, lower_path, right, *earlier)
    assert rounds.journal(campaign, lower_path) == lower
    original = rounds.journal(campaign, original_path)
    assert rounds.checkpoint(campaign, original) == checkpoint
