from random import Random

import pytest

from snakemath.core.attempts import Budget, Event, replay, stop_reason
from snakemath.core.graph import Derivation, Fact, affected, affected_revisions, assess
from snakemath.core.wire import decode, encode, sha256


def event(identity, lane, attempt, action, seconds=0):
    return Event(identity, lane, sha256(lane.encode()), attempt, action, seconds)


def fact(name, witness=None, scope="universal"):
    return Fact(name, sha256(name.encode()), scope, witness)


def step(head, *premises, joins=(), kind="reviewed_argument"):
    return Derivation(head, premises, joins, kind, sha256(b"source argument"))


def active(facts):
    return {f.claim: (f.revision, f.scope) for f in facts}


def receipts(steps):
    return frozenset(s.identity for s in steps)


def test_join_coverage_admission_and_revision():
    a, b, x = fact("a", "red"), fact("b", "blue"), fact("x")
    proofs = [step(a), step(b)]
    wrong = step(x, a, b, joins=((1, 2),))
    finite = step(x, kind="finite_check")
    copied = step(x, a)
    routes = [*proofs, wrong, finite, copied]
    outcome = assess(active([a, b, x]), routes, receipts(routes[:-1]))
    assert outcome.closed == {a, b}
    assert dict(outcome.blocked) == {
        wrong.identity: "INCOMPATIBLE_WITNESSES",
        finite.identity: "FINITE_COVERAGE_ONLY",
        copied.identity: "ADMISSION_MISSING",
    }
    same = fact("b", "red")
    compatible = [step(a), step(same), step(x, a, same, joins=((1, 2),))]
    assert x in assess(active([a, same, x]), compatible, receipts(compatible)).closed
    assert (
        x
        not in assess(
            active([fact("a", scope="finite"), same, x]),
            compatible,
            receipts(compatible),
        ).closed
    )
    assert (
        x not in assess(active([a, b, x]), [step(a), copied], receipts(proofs)).closed
    )


def test_ungrounded_cycles_alternatives_and_changed_revision():
    a, b, x, other = map(fact, ("a", "b", "x", "other"))
    routes = [step(a, b), step(b, a), step(x, a, b), step(x, other), step(other)]
    policy = receipts(routes)
    assert assess(active([a, b, x, other]), routes, policy).closed == {x, other}
    assert affected([a], routes) == {a, b, x}
    rooted = [*routes, step(a)]
    assert assess(active([a, b, x, other]), rooted, receipts(rooted)).closed == {
        a,
        b,
        x,
        other,
    }
    changed = active([a, b, x, other])
    changed["a"] = (sha256(b"new a"), "universal")
    assert assess(changed, rooted, receipts(rooted)).closed == {x, other}


def test_random_hypergraphs_against_slow_fixed_point():
    rng = Random(48102)
    for _ in range(160):
        nodes = [fact(str(i)) for i in range(rng.randint(2, 8))]
        routes = [
            step(
                rng.choice(nodes),
                *rng.sample(nodes, rng.randint(0, min(3, len(nodes)))),
            )
            for _ in range(18)
        ]
        authorised = [s for s in routes if rng.randrange(4)]
        expected = set()
        while True:
            nxt = expected | {
                s.conclusion
                for s in authorised
                if all(f in expected for f in s.premises)
            }
            if nxt == expected:
                break
            expected = nxt
        assert (
            assess(active(nodes), reversed(routes), receipts(authorised)).closed
            == expected
        )


def test_deep_route_chain_is_iterative():
    nodes = [fact(str(i)) for i in range(3001)]
    chain = [step(nodes[0]), *(step(b, a) for a, b in zip(nodes, nodes[1:]))]
    assert len(assess(active(nodes), reversed(chain), receipts(chain)).closed) == 3001
    assert affected([nodes[0]], chain) == set(nodes)


def test_event_idempotency_recovery_and_parent_caps():
    lanes = {name: sha256(name.encode()) for name in ("one", "two")}
    budget = Budget(3, 3, 10, 12)
    reserve = event("1", "one", "q", "reserve", 8)
    unknown = event("2", "one", "q", "unknown")
    assert (
        replay([reserve, reserve, unknown, unknown], lanes, budget)[0].state
        == "unknown"
    )
    with pytest.raises(ValueError, match="RECOVER"):
        replay(
            [reserve, unknown, event("3", "one", "new", "reserve", 2)], lanes, budget
        )
    with pytest.raises(ValueError, match="WALL_BUDGET"):
        replay([reserve, event("4", "two", "other", "reserve", 5)], lanes, budget)
    with pytest.raises(ValueError, match="different content"):
        replay([reserve, event("1", "two", "other", "reserve", 1)], lanes, budget)
    completed = [reserve, unknown, event("3", "one", "q", "qualified")]
    assert (
        stop_reason(replay(completed, lanes, budget), "one", budget)
        == "QUALIFIED_RETURN"
    )
    assert (
        len(
            replay(
                [*completed, event("4", "two", "other", "reserve", 4)], lanes, budget
            )
        )
        == 2
    )


def test_no_progress_stops_after_two_and_bad_type_fails():
    lanes = {"p": sha256(b"p")}
    budget = Budget(3, 3, 2, 6)
    events = [
        event("a", "p", "1", "reserve", 1),
        event("b", "p", "1", "no_progress"),
        event("c", "p", "2", "reserve", 1),
        event("d", "p", "2", "no_progress"),
    ]
    with pytest.raises(ValueError, match="TWO_NO_PROGRESS"):
        replay([*events, event("e", "p", "3", "reserve", 1)], lanes, budget)
    with pytest.raises(ValueError):
        event("a", "p", "1", "reserve", True)
    for text in (b'{"x":0,"x":1}', b'{"x":0.1}', b'{"x":NaN}', b'{"x":Infinity}'):
        with pytest.raises(ValueError):
            decode(text)
    for value in ({"z": 2, "a": [0, 1]}, {"s": "π"}):
        assert decode(encode(value)) == value


def test_revision_invalidation_across_witnesses_and_events():
    a, b = fact("seed", "red"), fact("seed", "blue")
    red, blue = fact("red result"), fact("blue result")
    rules = [step(red, a), step(blue, b)]
    before = active([a, b, red, blue])
    after = {**before, "seed": (sha256(b"new statement"), "universal")}
    assert affected_revisions(before, after, rules) == {a, b, red, blue}
    with pytest.raises(ValueError, match="revision"):
        replay(
            [event("e", "p", "a", "reserve", 1)],
            {"p": sha256(b"another statement")},
            Budget(1, 1, 1, 1),
        )


def test_canonical_identifiers_and_key_types():
    for value in (
        {1: "identity"},
        {"key": chr(0xD83D) + chr(0xDE00)},
        {chr(0xD800): True},
    ):
        with pytest.raises(ValueError):
            encode(value)
    with pytest.raises(ValueError):
        decode(b'"\\ud800"')
    assert decode(encode({"key": "😀"})) == {"key": "😀"}
