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
    request = (
        "work",
        "review",
        prepared["id"],
        "--verdict",
        write(tmp_path / "verdict.json", verdict([route_id])),
        "--handoff",
        handoff,
        "--card",
        "left",
        "--return-template",
        template,
    )
    selected = decode(template.read_bytes())
    write(
        template,
        {**selected, "observed": {"wall_ms": 10001, "native_assurance": "NOT_RUN"}},
    )
    failure = cli(path, "--authority", authority, *request)
    assert failure.returncode == 1 and b"exceeds its reservation" in failure.stderr
    assert not handoff.exists()
    assert run("status")["recorded_events"] == 0
    write(template, selected)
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
