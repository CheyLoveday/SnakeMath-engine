from copy import deepcopy
from dataclasses import asdict
from importlib.resources import files
from zipfile import ZipFile
from io import BytesIO

from jsonschema import Draft202012Validator
import pytest

from snakemath import application as app
from snakemath import rounds
from snakemath.adaptive import ROUTES
from snakemath.core.wire import decode, encode
from test_campaign_extensions import submission
from test_research_round import governed as governed


CATALOGUE = decode(
    files("snakemath").joinpath("schemas/interchange-v1.json").read_bytes()
)


def accepts(name, value):
    return Draft202012Validator(
        {**CATALOGUE, "anyOf": [{"$ref": f"#/$defs/{name}"}]}
    ).is_valid(decode(encode(value)))


def test_work_interchange_covers_the_author_and_reviewer_records():
    target = {"claim": "example/target", "witness": None}
    route = {
        "conclusion": target,
        "premises": [],
        "joins": [],
        "kind": "finite_check",
        "capture": "a" * 64,
        "root_reason": "The table exhausts the selected window.",
    }
    mapping = {
        "schema": "snakemath/work-map-v1",
        "claims": [
            {
                "lane": "target",
                "claim": target["claim"],
                "scope": "finite",
                "statement": "The sole eligible integer is even.",
            }
        ],
        "routes": [route],
    }
    assert accepts("work-map", mapping)
    assert not accepts("work-map", {**mapping, "routes": [{**route, "capture": "a"}]})
    verdict = {
        "decision": "QUALIFIED",
        "basis": "INDEPENDENT_CHECK",
        "reviewer": "fixture reviewer",
        "method": "Independent arithmetic",
        "findings": "The marked integer is even.",
        "prior_visibility": "Saw the exact table.",
        "limits": "One integer.",
        "derivations": [],
        "handoff": {
            "campaign_sha256": "b" * 64,
            "card_sha256": "c" * 64,
            "return_template_sha256": "d" * 64,
        },
    }
    assert accepts("work-verdict", verdict)
    assert not accepts(
        "work-verdict", {**verdict, "handoff": {"card_sha256": "c" * 64}}
    )


def test_schema_accepts_runtime_contracts_and_sees_wrong_shapes(governed):
    c, authority, proof = governed
    cfg = decode((c.root / c.mathfile).read_bytes())
    path = rounds.authority_path(c, authority)
    state = rounds.journal(c, path)
    card, _ = rounds.cards(c)
    key = c.routes[0].identity
    ret, review = submission(c, state, card, proof, derivations=[key])
    state = rounds.complete_card(c, path, card, ret, review)
    selected = frozenset({key})
    packet = rounds.outputs(c, selected, state)["research.zip"]
    with ZipFile(BytesIO(packet)) as z:
        manifest = decode(z.read("packet.json"))

    Draft202012Validator.check_schema(CATALOGUE)
    assert set(
        CATALOGUE["$defs"]["research"]["properties"]["adaptive"]["properties"][
            "triggers"
        ]["items"]["enum"]
    ) == set(ROUTES)
    selector = {
        "campaign_sha256": c.identity,
        "checkpoint_sha256": rounds.planned(c, state)["checkpoint_sha256"],
        "cards": [asdict(card)],
    }
    for contract, value in {
        "mathfile-v2": cfg,
        "mathfile-v1": {
            k: v if k != "schema" else "snakemath/campaign-v1"
            for k, v in cfg.items()
            if k != "research"
        },
        "claim": cfg["claims"][0],
        "card": asdict(card),
        "return": decode(ret),
        "review": decode(review),
        "admissions": app.admission_record(c, selected),
        "checkpoint": rounds.checkpoint(c, state),
        "extension": {
            "schema": "snakemath/campaign-extension-v1",
            **selector,
            "claims": [
                {
                    "claim": "test/next",
                    "lane": "next",
                    "scope": "finite",
                    "statement": "New claim.",
                }
            ],
        },
        "revision": {
            "schema": "snakemath/claim-revision-v1",
            **selector,
            "replacements": [
                {
                    "claim": "test/claim",
                    "previous_revision": c.targets[0][1].revision,
                    "scope": "finite",
                    "statement": "New statement.",
                }
            ],
        },
        "manifest": manifest,
    }.items():
        assert accepts(contract, value), contract
        invalid = {**value, "surprise": True}
        assert not accepts(contract, invalid), contract


def test_custom_shape_is_additive_and_semantic_checks_remain_in_engine(governed):
    c, authority, proof = governed
    path = rounds.authority_path(c, authority)
    state = rounds.journal(c, path)
    card, _ = rounds.cards(c)
    raw, review = submission(c, state, card, proof)
    returned = decode(raw)
    custom = {
        "kind": "example/new-method",
        "claim": "test",
        "detail": "New observation",
    }
    returned["custom_findings"] = [custom]
    assert accepts("return", returned)
    bad_namespace = deepcopy(returned)
    bad_namespace["custom_findings"][0]["kind"] = "missing_lemma"
    assert not accepts("return", bad_namespace)
    with pytest.raises(ValueError, match="owner/name"):
        rounds.complete_card(c, path, card, encode(bad_namespace), review)
    custom["claim"] = "missing"
    assert accepts("return", returned)
    with pytest.raises(ValueError, match="exact campaign lane"):
        rounds.complete_card(c, path, card, encode(returned), review)
    assert rounds.journal(c, path).records == ()
