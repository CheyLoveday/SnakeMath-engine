from snakemath import rounds
from snakemath.core.wire import decode, encode, sha256
from test_application import answer
from test_campaign_extensions import submission
from test_research_round import governed as governed


def test_frontier_binds_custom_findings_to_original_revision(governed, tmp_path):
    c, authority, proof = governed
    mathfile = c.root / c.mathfile
    path = rounds.authority_path(c, authority)
    state = rounds.journal(c, path)
    card, _ = rounds.cards(c)
    raw, review = map(decode, submission(c, state, card, proof))
    raw["custom_findings"] = [
        {
            "kind": "test/new-method",
            "claim": "test",
            "detail": "Preserve the original bound.",
        }
    ]
    review["return_sha256"] = sha256(encode(raw))
    state = rounds.complete_card(c, path, card, encode(raw), encode(review))
    checkpoint = tmp_path / "before.json"
    checkpoint.write_bytes(encode(rounds.checkpoint(c, state)))

    def frontier(*selection):
        return answer(
            mathfile,
            *selection[:2],
            "frontier",
            "--target",
            "test/claim",
            *selection[2:],
        )

    before = frontier("--authority", authority)
    original = before["custom_findings"][0]
    assert original["state"] == "qualified" and not before["followups"]
    assert original["findings"][0]["active"]
    proposal = {
        "schema": "snakemath/claim-revision-v1",
        "campaign_sha256": c.identity,
        "checkpoint_sha256": before["checkpoint_sha256"],
        "replacements": [
            {
                "claim": "test/claim",
                "previous_revision": c.revisions["test"],
                "scope": "finite",
                "statement": "The changed precise finite statement.",
            }
        ],
        "cards": [],
    }
    rounds.journal(c, path, rounds.revision_event(proposal))
    after = frontier("--authority", authority)
    retained = after["custom_findings"][0]
    assert after["target"]["revision"] != c.revisions["test"]
    assert retained["return_sha256"] == original["return_sha256"]
    assert retained["findings"][0]["revision"] == c.revisions["test"]
    assert not retained["findings"][0]["active"]
    assert c.routes[0].identity in after["stale_routes"]
    assert frontier("--authority", authority, "--checkpoint", checkpoint) == before
