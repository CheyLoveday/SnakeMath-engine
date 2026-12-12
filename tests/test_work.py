import pytest

from snakemath import application as app
from snakemath.core.wire import decode, encode, sha256
from snakemath.work import Store
from test_application import answer, cli
from test_research_round import governed as governed


def write(path, data):
    path.write_bytes(encode(data))
    return path


def claim(name, statement, scope="universal"):
    return {
        "lane": name,
        "claim": f"test/{name}",
        "statement": statement,
        "scope": scope,
    }


def route(capture, target, *needs, kind="reviewed_argument"):
    return {
        "conclusion": {"claim": target, "witness": None},
        "premises": [{"claim": name, "witness": None} for name in needs],
        "joins": [],
        "kind": kind,
        "capture": capture,
        "root_reason": None
        if needs
        else "Direct calculation from the pinned definition.",
    }


def verdict(ids, decision="QUALIFIED"):
    return {
        "decision": decision,
        "basis": "INDEPENDENT_CHECK",
        "reviewer": "synthetic reviewer",
        "method": "Compare with hand-enumerated cases.",
        "prior_visibility": "Saw proposed inference and source.",
        "findings": "Checked the selected cases and dependency order.",
        "limits": "Exact fixture only.",
        "derivations": list(ids),
    }


def test_standalone_withdrawal_revision_and_rejected_capture(tmp_path):
    path = tmp_path / "no-mathfile.yaml"
    note = tmp_path / "note.txt"
    note.write_text("source-bound calculation")

    def run(*args):
        return answer(path, "work", *args)

    capture = run("capture", note, "--source", "local exact notes")
    assert capture == run("capture", note, "--source", "local exact notes")
    draft = run("capture", note, "--source", "external duplicate")
    assert draft["id"] != capture["id"]
    assert draft["artifact_sha256"] == capture["artifact_sha256"]
    claims = [
        claim("supplier", "Even square."),
        claim("other", "Prime parity."),
        claim("target", "The exact target."),
    ]
    plans = [
        route(capture["id"], "test/supplier"),
        route(capture["id"], "test/other"),
        route(capture["id"], "test/target", "test/supplier"),
        route(capture["id"], "test/target", "test/other"),
    ]
    raw = {"schema": "snakemath/work-map-v1", "claims": claims, "routes": plans}
    prepared = run("prepare", write(tmp_path / "map.json", raw))
    ids = prepared["derivations"]
    supplier = next(
        key
        for key, item in ids.items()
        if item["conclusion"]["claim"] == "test/supplier"
    )
    direct = next(
        key
        for key, item in ids.items()
        if [fact["claim"] for fact in item["premises"]] == ["test/supplier"]
    )
    alternative = next(
        key
        for key, item in ids.items()
        if [fact["claim"] for fact in item["premises"]] == ["test/other"]
    )
    review_path = write(tmp_path / "verdict.json", verdict(ids))
    review = run("review", prepared["id"], "--verdict", review_path)
    rejected = run(
        "review",
        prepared["id"],
        "--verdict",
        write(tmp_path / "reject.json", verdict([], "REJECTED")),
    )
    base = ("next", "--prepared", prepared["id"], "--target", "test/target")
    a = run(*base, "--review", rejected["id"], "--hypothesis", draft["id"])
    assert a["frontier"]["disposition"] == "OPEN"
    assert a["draft_hypotheses"][draft["id"]]["source"] == "external duplicate"
    select = [option for key in ids for option in ("--admit", key)]
    first = run(*base, "--review", review["id"], *select)
    assert first["frontier"]["disposition"] == "GROUNDED"
    decision = run(
        *base,
        "--review",
        review["id"],
        "--admit",
        direct,
        "--choose",
        "test/supplier",
        "--reason",
        "Check the missing input directly.",
    )
    assert decision["decision"]["selection"]["admitted"] == [direct]
    assert decision["frontier"]["disposition"] == "OPEN"

    claims[0]["statement"] = "Even square, with the corrected source guard."
    revised = run("prepare", write(tmp_path / "revised.json", raw))
    second = run(
        "next",
        "--prepared",
        revised["id"],
        "--target",
        "test/target",
        "--review",
        review["id"],
        "--before",
        prepared["id"],
        *[option for key in ids for option in ("--before-admit", key)],
        *[
            option
            for key in ids
            if key not in (supplier, direct)
            for option in ("--admit", key)
        ],
    )
    assert second["frontier"]["disposition"] == "GROUNDED"
    assert second["frontier"]["routes"][alternative]["status"] == "GROUNDED"
    assert second["changes"]["routes"][direct] == {"before": "GROUNDED", "after": None}
    assert "test/supplier" in second["changes"]["claims"]
    assert run(*base, "--review", review["id"], *select) == first

    # Identical evidence bytes from another source do not transfer the review.
    plans[3]["capture"] = draft["id"]
    changed_origin = run("prepare", write(tmp_path / "other.json", raw))
    failure = cli(
        path,
        "work",
        "next",
        "--prepared",
        changed_origin["id"],
        "--target",
        "test/target",
        "--review",
        review["id"],
        "--admit",
        alternative,
    )
    assert (
        failure.returncode == 1 and b"currently declared and reviewed" in failure.stderr
    )


def test_next_only_suggests_work_that_can_advance_the_selected_target(tmp_path):
    path = tmp_path / "unused.yaml"
    note = tmp_path / "enumeration.txt"
    note.write_text("The even integers in [0, 3] are 0 and 2.")
    capture = answer(path, "work", "capture", note, "--source", "enumeration")["id"]
    claims = [
        claim("target", "There are exactly two even integers in [0, 3].", "finite"),
        claim("list", "The list of even integers in [0, 3] is 0 and 2.", "finite"),
        claim("count", "The list has length two.", "finite"),
        claim(
            "alternative", "Pairing adjacent integers gives the same list.", "finite"
        ),
    ]
    routes = [
        route(capture, "test/target"),
        route(capture, "test/target", "test/list", "test/count"),
        route(capture, "test/list"),
        route(capture, "test/list", "test/alternative"),
    ]
    mapping = {"schema": "snakemath/work-map-v1", "claims": claims, "routes": routes}
    prepared = answer(path, "work", "prepare", write(tmp_path / "map", mapping))
    roots = {
        r["conclusion"]["claim"]: key
        for key, r in prepared["derivations"].items()
        if not r["premises"]
    }
    reviewed = answer(
        path,
        "work",
        "review",
        prepared["id"],
        "--verdict",
        write(tmp_path / "verdict", verdict(roots.values())),
    )
    base = (
        "work",
        "next",
        "--target",
        "test/target",
        "--prepared",
        prepared["id"],
        "--review",
        reviewed["id"],
    )
    open_result = answer(path, *base, "--admit", roots["test/list"])
    assert {o["claim"] for o in open_result["obligations"]} == {
        "test/count",
        "test/target",
    }
    assert "test/alternative" in {
        o["claim"] for o in open_result["frontier"]["open_leaves"]
    }
    closed = answer(path, *base, "--admit", roots["test/target"])
    assert closed["frontier"]["disposition"] == "GROUNDED"
    assert closed["obligations"] == [] and closed["suggested_cards"] == []
    denied = cli(
        path,
        *base,
        "--admit",
        roots["test/target"],
        "--choose",
        "test/count",
        "--reason",
        "Continue counting.",
    )
    assert denied.returncode == 1
    assert "test/alternative" in {
        o["claim"] for o in answer(path, *base)["obligations"]
    }


@pytest.fixture
def parity_outcome_campaign(governed, tmp_path):
    campaign, authority, _ = governed
    path = campaign.root / campaign.mathfile
    cfg = decode(path.read_bytes())
    statement = "Every integer from 0 through 3 is even."
    revision = sha256(statement.encode())
    primary = {"claim": "test/claim", "scope": "finite", "revision": revision}
    helper = {
        "claim": "test/helper",
        "scope": "finite",
        "revision": sha256(b"Every remainder modulo two on [0, 3] is zero."),
    }
    extra = {
        **helper,
        "claim": "test/extra",
        "revision": sha256(b"There are four integers in [0, 3]."),
    }
    combined = {
        **helper,
        "claim": "test/combined",
        "revision": sha256(b"There are no odd integers in [0, 3]."),
    }
    cfg["claims"] = [
        dict(primary, lane="test"),
        dict(helper, lane="helper"),
        dict(extra, lane="extra"),
        dict(combined, lane="combined"),
    ]
    route_record = cfg["derivations"][0]
    route_record.update(
        conclusion=dict(primary, witness=None),
        premises=[dict(helper, witness=None)],
        kind="reviewed_argument",
    )
    for needs in ((primary, extra, helper), (helper,)):
        cfg["derivations"].append(
            {
                **route_record,
                "conclusion": dict(combined, witness=None),
                "premises": [dict(p, witness=None) for p in needs],
            }
        )
    cfg["members"]["source.txt"] = {
        "bytes": len(statement.encode()),
        "sha256": revision,
    }
    cfg["research"]["source"]["sha256"] = revision
    cfg["research"]["cards"][1]["round"] = "alternative"
    cfg["budget"].update(total_attempts=2, total_seconds=20)
    for card in cfg["research"]["cards"]:
        card["inputs"] = [revision]
    (tmp_path / "source.txt").write_text(statement)
    write(path, cfg)
    return path, authority, statement


@pytest.mark.parametrize("kind", ["counterexample", "residual"])
def test_governed_handoff_can_review_an_outcome_without_a_proof_route(
    parity_outcome_campaign, tmp_path, kind
):
    path, authority, statement = parity_outcome_campaign
    base = ("--authority", authority)
    plan = answer(path, *base, "plan")
    mapping = {
        "schema": "snakemath/work-map-v1",
        "claims": [claim("claim", statement, "finite")],
        "routes": [],
    }
    prepared = answer(path, "work", "prepare", write(tmp_path / "map", mapping))["id"]
    exception = {
        "kind": "target_counterexample",
        "claim": "test",
        "witness": "1",
        "source_guards": "0 <= 1 <= 3",
        "mechanism": "1 has remainder 1 modulo 2.",
    }
    template = {
        "attempt": "first-check",
        "kind": kind,
        "scope": "Integers in [0, 3].",
        "artifacts": {
            "check.txt": "1 mod 2 = 1" if kind == "counterexample" else "0 mod 2 = 0"
        },
        "exceptions": [exception] if kind == "counterexample" else [],
        "residual": "One falsifier suffices."
        if kind == "counterexample"
        else "Indices 1 through 3 remain.",
        "stop_reason": "Selected check finished.",
        "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
    }
    template_path = write(tmp_path / "template", template)
    review_request = answer(
        path,
        *base,
        "work",
        "review-request",
        prepared,
        "--card",
        "left",
        "--return-template",
        template_path,
    )
    assert review_request["return_template"] == template
    assert review_request["derivations"] == review_request["captures"] == {}
    assert review_request["claims"] == mapping["claims"]
    assert answer(path, *base, "status")["recorded_events"] == 0
    review = verdict([]) | {"handoff": review_request["handoff"]}
    assert review["handoff"]["campaign_sha256"] == plan["campaign_sha256"]
    assert review["handoff"]["return_template_sha256"] == sha256(encode(template))
    verdict_path = write(tmp_path / "verdict", review)
    handoff = tmp_path / "handoff"
    options = (
        "--card",
        "left",
        "--return-template",
        template_path,
        "--handoff",
        handoff,
    )
    request = ("work", "review", prepared, "--verdict", verdict_path)
    detached = cli(path, *request)
    assert (
        detached.returncode == 1 and b"requires a governed handoff" in detached.stderr
    )
    write(verdict_path, {**review, "basis": "SELF_REVIEW"})
    self_review = cli(path, *base, *request, *options)
    assert self_review.returncode == 1 and b"independent review" in self_review.stderr
    write(verdict_path, review)
    write(template_path, {**template, "stop_reason": "Different outcome."})
    changed = cli(path, *base, *request, *options)
    assert changed.returncode == 1 and b"must bind the exact campaign" in changed.stderr
    write(template_path, template)
    different = {
        **mapping,
        "claims": [claim("claim", "Every integer from 0 through 4 is even.", "finite")],
    }
    other = answer(path, "work", "prepare", write(tmp_path / "alternative", different))[
        "id"
    ]
    mismatch = cli(
        path, *base, "work", "review", other, "--verdict", verdict_path, *options
    )
    assert mismatch.returncode == 1 and b"exact obligation" in mismatch.stderr
    assert not list((tmp_path / ".snakemath-work").glob("review-*"))
    assert (
        not handoff.exists() and answer(path, *base, "status")["recorded_events"] == 0
    )
    receipt = answer(path, *base, *request, *options)
    assert answer(path, *base, *request, *options) == receipt
    stored_return = decode((handoff / "returns/left.json").read_bytes())
    assert stored_return["artifacts"]["check.txt"] == template["artifacts"]["check.txt"]
    assert stored_return["derivations"] == []
    pair = (
        "run",
        "--round",
        "test",
        "--submissions",
        handoff / "returns",
        "--reviews",
        handoff / "reviews",
    )
    answer(path, *base, *pair, "--dry-run")
    assert answer(path, *base, "status")["recorded_events"] == 0
    answer(path, *base, *pair)
    seen = answer(path, *base, "work", "next", "--target", "test/claim")
    assert seen["frontier"]["disposition"] == (
        "REFUTED" if kind == "counterexample" else "OPEN"
    )
    assert seen["frontier"]["claims"][0]["grounded"] is False
    assert {o["claim"] for o in seen["obligations"]} == (
        set() if kind == "counterexample" else {"test/claim", "test/helper"}
    )
    assert bool(seen["suggested_cards"]) == (kind == "residual")
    downstream = answer(path, *base, "work", "next", "--target", "test/combined")
    expected = {"test/combined", "test/helper"}
    if kind == "residual":
        expected.add("test/extra")
    assert {o["claim"] for o in downstream["obligations"]} == expected
    assert "test/extra" in {p["claim"] for p in downstream["frontier"]["open_leaves"]}
    alone = answer(
        path,
        "work",
        "next",
        "--target",
        "test/claim",
        "--prepared",
        prepared,
        "--review",
        receipt["id"],
    )
    assert (
        alone["frontier"]["disposition"] == "OPEN"
        and alone["selection"]["admitted"] == []
    )


@pytest.mark.parametrize("control", ["join", "finite", "missing-root-reason"])
def test_review_rejects_detectably_invalid_inference(tmp_path, control):
    note = tmp_path / "proof.txt"
    note.write_text("a bounded computation")
    path = tmp_path / "not-needed.yaml"
    captured = answer(path, "work", "capture", note, "--source", "bounded check")
    proposed = route(captured["id"], "test/target", kind="finite_check")
    blocked = "FINITE_COVERAGE_ONLY"
    if control == "join":
        proposed.update(
            kind="reviewed_argument",
            root_reason=None,
            premises=[{"claim": "test/premise", "witness": "w-1"}],
            joins=[[0, 1]],
        )
        proposed["conclusion"]["witness"] = "w-2"
        blocked = "INCOMPATIBLE_WITNESSES"
    if control == "missing-root-reason":
        proposed["root_reason"] = None
    mapping = write(
        tmp_path / "map.json",
        {
            "schema": "snakemath/work-map-v1",
            "claims": [
                claim("target", "Every value."),
                claim("premise", "One value.", "finite"),
            ],
            "routes": [proposed],
        },
    )
    if control == "missing-root-reason":
        assert cli(path, "work", "prepare", mapping).returncode == 1
        return
    prepared = answer(path, "work", "prepare", mapping)
    key = next(iter(prepared["derivations"]))
    assert prepared["blocked"][key] == blocked
    result = cli(
        path,
        "work",
        "review",
        prepared["id"],
        "--verdict",
        write(tmp_path / "verdict.json", verdict([key])),
    )
    assert result.returncode == 1 and blocked.encode() in result.stderr


def test_capture_interruption_and_corruption(tmp_path, monkeypatch):
    store = Store(tmp_path / "store")
    raw = b"before regeneration\x00\xff"
    note = tmp_path / "binary"
    note.write_bytes(raw)

    def interrupted(kind, row):
        raise OSError("interrupted before receipt publication")

    with monkeypatch.context() as patch:
        patch.setattr(Store, "save", lambda self, kind, row: interrupted(kind, row))
        with pytest.raises(OSError, match="interrupted"):
            store.capture(note, "archive")
    assert not list(store.root.glob("capture-*"))
    capture = store.capture(note, "archive")
    assert store.captured(capture["id"])[1] == raw
    frozen = store.root / f"blob-{sha256(raw)}"
    frozen.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="changed"):
        store.captured(capture["id"])
    with pytest.raises(ValueError, match="different content"):
        store.capture(note, "archive")
    assert frozen.read_bytes() == b"corrupted" and note.read_bytes() == raw


def test_governed_handoff_review_and_native_adaptive_followup(governed, tmp_path):
    c, authority, proof = governed
    path = c.root / c.mathfile
    cfg = decode(path.read_bytes())
    cfg["budget"].update(total_attempts=3, total_seconds=30)
    cfg["research"]["cards"][1]["round"] = "alternative"

    cfg["research"]["adaptive"] = {
        "max_depth": 1,
        "seconds_per_child": 5,
        "triggers": ["insufficient_coverage"],
    }
    path.write_bytes(encode(cfg))
    c = app.load_campaign(path)

    def run(*args):
        return answer(path, "--authority", authority, *args)

    note = tmp_path / "proof.txt"
    note.write_text(proof)
    captured = run("work", "capture", note, "--source", "standalone finite calculation")
    mapping = write(
        tmp_path / "map.json",
        {
            "schema": "snakemath/work-map-v1",
            "claims": [
                claim("claim", "two plus two equals four", "finite") | {"lane": "test"}
            ],
            "routes": [route(captured["id"], "test/claim", kind="finite_check")],
        },
    )
    prepared = run("work", "prepare", mapping)
    route_id = c.routes[0].identity
    assert route_id in prepared["derivations"]
    template = write(
        tmp_path / "return.json",
        {
            "attempt": "left",
            "kind": "finite_result",
            "scope": "finite",
            "exceptions": [],
            "residual": "Coverage remains open elsewhere.",
            "stop_reason": "Selected case finished.",
            "observed": {"wall_ms": 0, "native_assurance": "NOT_RUN"},
            "obligations": [
                {
                    "kind": "insufficient_coverage",
                    "claim": "test",
                    "detail": "Check remaining coverage.",
                }
            ],
        },
    )
    checkpoint = tmp_path / "before.json"
    run("status", "--checkpoint-out", checkpoint)
    handoff = tmp_path / "handoff"
    selected = decode(template.read_bytes())
    generated = run(
        "work",
        "review-request",
        prepared["id"],
        "--card",
        "left",
        "--return-template",
        template,
        "--derivation",
        route_id,
    )
    assert (
        generated["derivations"][route_id]["derivation"]
        == prepared["derivations"][route_id]
    )
    assert generated["captures"][captured["id"]]["text"] == proof
    assert "decision" not in generated
    bad_id = cli(
        path,
        "--authority",
        authority,
        "work",
        "review-request",
        prepared["id"],
        "--card",
        "left",
        "--return-template",
        template,
        "--derivation",
        "0" * 64,
    )
    assert bad_id.returncode == 1 and b"from the prepared map" in bad_id.stderr
    card_sha = next(
        row["card_sha256"] for row in run("plan")["cards"] if row["id"] == "left"
    )
    review_path = write(tmp_path / "verdict.json", verdict([route_id]))

    def bind(raw):
        write(
            review_path,
            verdict([route_id])
            | {
                "handoff": {
                    "campaign_sha256": c.identity,
                    "card_sha256": card_sha,
                    "return_template_sha256": sha256(encode(raw)),
                }
            },
        )

    request = (
        "work",
        "review",
        prepared["id"],
        "--verdict",
        review_path,
        "--handoff",
        handoff,
        "--card",
        "left",
        "--return-template",
        template,
    )
    failure = cli(path, "--authority", authority, *request)
    assert failure.returncode == 1 and b"must bind the exact campaign" in failure.stderr
    bind(selected)
    altered = {
        **selected,
        "obligations": [
            {**selected["obligations"][0], "detail": "An unseen adaptive instruction."}
        ],
    }
    write(template, altered)
    failure = cli(path, "--authority", authority, *request)
    assert failure.returncode == 1 and b"must bind the exact campaign" in failure.stderr

    write(
        template,
        {
            **selected,
            "exceptions": [
                {
                    "kind": "target_counterexample",
                    "claim": "test",
                    "witness": "unreviewed",
                    "source_guards": "Unreviewed guard.",
                    "mechanism": "Unreviewed mechanism.",
                }
            ],
        },
    )
    failure = cli(path, "--authority", authority, *request)
    assert failure.returncode == 1 and b"must bind the exact campaign" in failure.stderr

    over_budget = {
        **selected,
        "observed": {"wall_ms": 10001, "native_assurance": "NOT_RUN"},
    }
    write(template, over_budget)
    bind(over_budget)
    failure = cli(path, "--authority", authority, *request)
    assert failure.returncode == 1 and b"exceeds its reservation" in failure.stderr
    assert not handoff.exists()
    assert run("status")["recorded_events"] == 0
    write(template, selected)
    bind(selected)
    assert decode(review_path.read_bytes())["handoff"] == generated["handoff"]
    response = run(*request)
    assert run(*request) == response
    certificate = decode((handoff / "left.handoff.json").read_bytes())
    assert certificate["review_sha256"] == sha256(
        (handoff / "reviews/left.json").read_bytes()
    )
    assert run("status")["recorded_events"] == 0
    # The ordinary engine ingests the portable outputs; work review never reserves.
    run(
        "run",
        "--round",
        "test",
        "--submissions",
        handoff / "returns",
        "--reviews",
        handoff / "reviews",
    )
    result = run("work", "next", "--target", "test/claim", "--before", checkpoint)
    assert result["changes"] is not None
    child = result["frontier"]["followups"][0]["card"]["id"]
    assert child in {card["id"] for card in result["suggested_cards"]}
    decision = run(
        "work",
        "next",
        "--target",
        "test/claim",
        "--choose",
        "right",
        "--reason",
        "Use the original right route instead of the adaptive child.",
    )
    assert decision["decision"]["choice"] == "right"
    admissions = write(
        tmp_path / "admissions.json", app.admission_record(c, frozenset({route_id}))
    )
    actual = run("work", "next", "--target", "test/claim", "--admissions", admissions)
    assert actual["frontier"]["disposition"] == "GROUNDED"
    standalone = answer(
        path,
        "work",
        "next",
        "--target",
        "test/claim",
        "--prepared",
        prepared["id"],
        "--review",
        response["id"],
        "--admit",
        route_id,
    )
    assert standalone["frontier"]["disposition"] == actual["frontier"]["disposition"]


def test_exact_obligations_and_introduced_standalone_target(tmp_path):
    mathfile = tmp_path / "unused.yaml"
    note = tmp_path / "note.txt"
    note.write_text("Two distinct instances of the same premise.")
    captured = answer(mathfile, "work", "capture", note, "--source", "fixture")["id"]
    claims = [claim("premise", "The exact premise.")]
    raw = {"schema": "snakemath/work-map-v1", "claims": claims, "routes": []}
    before = answer(mathfile, "work", "prepare", write(tmp_path / "before", raw))
    joint = route(captured, "test/target", "test/premise", "test/premise")
    a, b = joint["premises"]
    a["witness"], b["witness"] = "A", "B"
    support = route(captured, "test/premise")
    support["conclusion"]["witness"] = "A"
    raw["routes"] = [joint, support]
    claims.append(claim("target", "Both instances are needed."))
    after = answer(mathfile, "work", "prepare", write(tmp_path / "after", raw))
    base = ("work", "next", "--prepared", after["id"], "--target", "test/target")
    result = answer(mathfile, *base, "--before", before["id"])
    assert result["changes"]["introduced"]
    assert result["changes"]["disposition"] == {"before": None, "after": "OPEN"}
    assert result["before_selection"]["prepared"] == before["id"]
    choices = {
        row["witness"]: row
        for row in result["obligations"]
        if row["claim"] == "test/premise"
    }
    assert set(choices) == {"A", "B"}
    for choice in choices.values():
        result = answer(
            mathfile, *base, "--choose", choice["selector"], "--reason", "Verify."
        )
        assert result["decision"]["obligation"] == choice
    ambiguous = cli(mathfile, *base, "--choose", "test/premise", "--reason", "Verify.")
    assert ambiguous.returncode and all(
        o["selector"].encode() in ambiguous.stderr for o in choices.values()
    )
    old = Store(tmp_path / ".snakemath-work").save(
        "decision",
        {
            "schema": "snakemath/work-decision-v1",
            "choice": "test/premise",
            "selection": {},
            "target": "test/target",
            "reason": "Verify.",
            "hypotheses": [],
        },
    )
    assert answer(mathfile, "work", "decision", old["id"]) == old
    review = answer(
        mathfile,
        "work",
        "review",
        after["id"],
        "--verdict",
        write(tmp_path / "review", verdict(after["derivations"])),
    )
    ids = [arg for key in after["derivations"] for arg in ("--admit", key)]
    resolved = answer(mathfile, *base, "--review", review["id"], *ids)
    assert [
        o["witness"] for o in resolved["obligations"] if o["claim"] == "test/premise"
    ] == ["B"]
    joint["premises"].reverse()
    reordered = answer(mathfile, "work", "prepare", write(tmp_path / "reordered", raw))
    again = answer(
        mathfile,
        "work",
        "next",
        "--target",
        "test/target",
        "--prepared",
        reordered["id"],
    )
    assert {
        o["selector"] for o in again["obligations"] if o["claim"] == "test/premise"
    } == {o["selector"] for o in choices.values()}


def test_portable_finding_is_self_contained_and_preserves_review_scope(tmp_path):
    from zipfile import ZipFile

    from snakemath.packet import zip_bytes

    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    first, second = here / "unused.yaml", there / "unused.yaml"

    def capture(name, data):
        path = here / name
        path.write_bytes(data)
        return answer(first, "work", "capture", path, "--source", "fixture")["id"]

    binary = capture("binary", b"\x00\xff")
    support = capture("proof", b"two competing routes")
    sentinel = capture("sentinel", b"private unrelated")
    raw = {
        "schema": "snakemath/work-map-v1",
        "claims": [
            claim("target", "Compare two routes."),
            claim("A", "First premise."),
            claim("B", "Second premise."),
            claim("extra", "Unrelated claim."),
        ],
        "routes": [
            route(support, "test/target", "test/A"),
            route(support, "test/target", "test/B"),
            route(sentinel, "test/extra"),
        ],
    }
    broad = answer(first, "work", "prepare", write(here / "broad", raw))
    broad_review = answer(
        first,
        "work",
        "review",
        broad["id"],
        "--verdict",
        write(here / "broad-review", verdict(broad["derivations"])),
    )
    selected = [
        key
        for key, row in broad["derivations"].items()
        if row["conclusion"]["claim"] == "test/target"
    ]
    args = (
        "--target",
        "test/target",
        "--capture",
        binary,
        *[arg for key in selected for arg in ("--derivation", key)],
    )
    draft_zip = here / "draft.zip"
    preview = answer(
        first,
        "work",
        "export",
        "--preview",
        "--prepared",
        broad["id"],
        "--review",
        broad_review["id"],
        *args,
    )
    assert preview["reviews"] == [] and preview["historical_reviews"] == [
        {"map": broad["id"], "review": broad_review["id"]}
    ]
    assert (
        answer(
            first,
            "work",
            "export",
            draft_zip,
            "--prepared",
            broad["id"],
            "--review",
            broad_review["id"],
            *args,
        )
        == preview
    )
    answer(first, "work", "import", draft_zip, "--sha256", preview["sha256"])
    reviewed = answer(
        first,
        "work",
        "review",
        preview["prepared"],
        "--verdict",
        write(here / "review", verdict(selected[:1])),
    )
    rejected = answer(
        first,
        "work",
        "review",
        preview["prepared"],
        "--verdict",
        write(here / "rejected", verdict([], "REJECTED")),
    )
    archive = there / "finding.zip"
    published = answer(
        first,
        "work",
        "export",
        archive,
        "--prepared",
        preview["prepared"],
        "--review",
        reviewed["id"],
        "--review",
        rejected["id"],
        *args,
    )
    assert set(published["reviews"]) == {reviewed["id"], rejected["id"]}
    options = ("--sha256", published["sha256"])
    assert answer(second, "work", "verify", archive, *options) == published
    assert not (there / ".snakemath-work").exists()
    assert answer(second, "work", "import", archive, *options) == published
    assert answer(second, "work", "import", archive, *options) == published
    selection = (
        "work",
        "next",
        "--target",
        "test/target",
        "--prepared",
        published["prepared"],
        "--review",
        reviewed["id"],
        "--admit",
        selected[0],
    )
    assert answer(first, *selection) == answer(second, *selection)
    assert not list((there / ".snakemath-work").glob(f"*{sentinel}*"))
    with ZipFile(archive) as bundle:
        members = {name: bundle.read(name) for name in bundle.namelist()}
    assert b"private unrelated" not in members.values()
    assert b"\x00\xff" in members.values()
    blob = f"blob-{sha256(b'two competing routes')}"
    for change in (
        {key: value for key, value in members.items() if key != blob},
        members | {blob: b"tampered"},
        members | {f"blob-{sha256(b'added')}": b"added"},
    ):
        bad = there / "bad.zip"
        payload = zip_bytes(change)
        bad.write_bytes(payload)
        failure = cli(second, "work", "import", bad, "--sha256", sha256(payload))
        assert failure.returncode


def test_governed_witness_card_and_introduced_target(governed, tmp_path):
    from dataclasses import asdict, replace

    from snakemath import rounds
    from test_campaign_extensions import submission

    original, authority, proof = governed
    path = original.root / original.mathfile
    cfg = decode(path.read_bytes())
    cfg["budget"].update(total_attempts=3, total_seconds=30)
    source = {key: value for key, value in cfg["claims"][0].items() if key != "lane"}
    target = {"claim": "test/combined", "scope": "finite", "revision": sha256(b"Both.")}
    cfg["claims"].append({"lane": "combined", **target})
    cfg["derivations"].append(
        {
            "conclusion": {**target, "witness": None},
            "premises": [{**source, "witness": witness} for witness in ("A", "B")],
            "joins": [],
            "kind": "reviewed_argument",
            "evidence": sha256(b"Both."),
        }
    )
    write(path, cfg)
    campaign = app.load_campaign(path)
    base = ("--authority", authority)
    choices = answer(path, *base, "work", "next", "--target", "test/combined")
    card = next(card for card in choices["suggested_cards"] if card["id"] == "right")
    assert {row["witness"] for row in card["addresses"]} == {"A", "B"}
    selected = card["addresses"][1]
    saved = answer(
        path,
        *base,
        "work",
        "next",
        "--target",
        "test/combined",
        "--choose",
        "right",
        "--obligation",
        selected["selector"],
        "--reason",
        "Verify.",
    )
    assert saved["decision"]["obligation"] == selected

    journal = rounds.authority_path(campaign, authority)
    state = rounds.journal(campaign, journal)
    left, right = rounds.cards(campaign)
    raw, review = submission(campaign, state, left, proof)
    parent = rounds.complete_card(campaign, journal, left, raw, review)
    checkpoint = rounds.checkpoint(campaign, parent)
    earlier = write(tmp_path / "checkpoint", checkpoint)
    card = replace(
        right,
        id="extra",
        round="extended",
        obligation="extra",
        conclusions=("extra",),
        inputs=(sha256(raw),),
    )
    proposal = write(
        tmp_path / "extended",
        {
            "schema": "snakemath/campaign-extension-v1",
            "campaign_sha256": campaign.identity,
            "checkpoint_sha256": sha256(encode(checkpoint)),
            "claims": [claim("extra", "New finite declaration.", "finite")],
            "cards": [asdict(card)],
        },
    )
    answer(path, *base, "extend", "--proposal", proposal)
    result = answer(
        path, *base, "work", "next", "--target", "test/extra", "--before", earlier
    )
    assert result["changes"]["introduced"] and result["before_selection"][
        "checkpoint"
    ] == sha256(encode(checkpoint))
    assert result["changes"]["disposition"] == {"before": None, "after": "OPEN"}
    assert cli(
        path, *base, "work", "next", "--target", "test/absent", "--before", earlier
    ).returncode
    foreign = write(tmp_path / "foreign", {**checkpoint, "campaign_sha256": "0" * 64})
    assert cli(
        path, *base, "work", "next", "--target", "test/extra", "--before", foreign
    ).returncode


def test_packet_retry_after_interruption(tmp_path, monkeypatch):
    from snakemath.work_packet import export, receive

    sender = Store(tmp_path / "sender")
    receiver = Store(tmp_path / "recipient")
    binary = tmp_path / "binary"
    binary.write_bytes(b"\x00")
    captured = sender.capture(binary, "fixture")
    prepared = sender.save(
        "map",
        {
            "schema": "snakemath/work-map-v1",
            "claims": [claim("open", "Draft claim.")],
            "routes": [],
        },
    )
    archive = tmp_path / "packet"
    packet = export(
        sender, archive, prepared["id"], "test/open", [], [captured["id"]], []
    )
    put = Store.put

    def interrupted(store, kind, data):
        if store == receiver and kind == "map":
            raise OSError("interrupted before map publication")
        return put(store, kind, data)

    with monkeypatch.context() as patch:
        patch.setattr(Store, "put", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            receive(archive, packet["sha256"], receiver)
    assert not list(receiver.root.glob("map-*"))
    assert receiver.captured(captured["id"])[1] == b"\x00"
    assert receive(archive, packet["sha256"], receiver) == packet
    assert receiver.get("map", prepared["id"]) == sender.get("map", prepared["id"])
