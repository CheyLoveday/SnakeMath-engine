"""Grounded AND/OR closure for exact statement revisions and witness identities."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from typing import Iterable, Mapping

from .wire import digest, encode, natural, sha256, token


@dataclass(frozen=True, slots=True)
class Fact:
    claim: str
    revision: str
    scope: str
    witness: str | None = None

    def __post_init__(self) -> None:
        token(self.claim)
        digest(self.revision)
        if self.scope not in ("finite", "universal"):
            raise ValueError("unknown claim scope")
        if self.witness is not None:
            token(self.witness)


@dataclass(frozen=True, slots=True)
class Derivation:
    conclusion: Fact
    premises: tuple[Fact, ...]
    # Position 0 denotes the conclusion. Premises start at 1.
    joins: tuple[tuple[int, ...], ...]
    kind: str
    evidence: str

    def __post_init__(self) -> None:
        digest(self.evidence)
        if self.kind not in ("finite_check", "reviewed_argument"):
            raise ValueError("unknown derivation kind")
        if not isinstance(self.conclusion, Fact) or not isinstance(
            self.premises, tuple
        ):
            raise ValueError("expected a conclusion and an immutable premise list")
        if not all(isinstance(p, Fact) for p in self.premises) or not isinstance(
            self.joins, tuple
        ):
            raise ValueError("invalid derivation inputs")
        for group in self.joins:
            if (
                not isinstance(group, tuple)
                or len(group) < 2
                or len(set(group)) != len(group)
            ):
                raise ValueError("a witness join requires two distinct positions")
            if any(natural(i) > len(self.premises) for i in group):
                raise ValueError("witness position outside this derivation")

    @property
    def identity(self) -> str:
        # Binding the WHOLE application prevents reuse of admission on an altered route.
        return sha256(encode({"type": "snakemath/derivation-v1", **asdict(self)}))


@dataclass(frozen=True, slots=True)
class Assessment:
    closed: frozenset[Fact]
    supported: frozenset[str]
    blocked: tuple[tuple[str, str], ...]


def _ineligible(
    step: Derivation,
    active: Mapping[str, tuple[str, str]],
    identity: str,
    admitted: frozenset[str],
) -> str | None:
    atoms = (step.conclusion, *step.premises)
    if any(active.get(f.claim) != (f.revision, f.scope) for f in atoms):
        return "STALE_OR_UNKNOWN_CLAIM"
    if step.kind == "finite_check" and step.conclusion.scope == "universal":
        return "FINITE_COVERAGE_ONLY"
    for group in step.joins:
        witnesses = {atoms[i].witness for i in group}
        if None in witnesses or len(witnesses) != 1:
            return "INCOMPATIBLE_WITNESSES"
    if identity not in admitted:
        return "ADMISSION_MISSING"
    return None


def assess(
    active: Mapping[str, tuple[str, str]],
    routes: Iterable[Derivation],
    admitted: frozenset[str],
) -> Assessment:
    """Least fixed point. Only independently admitted, grounded routes contribute."""
    steps = {s.identity: s for s in routes}
    waiting: dict[Fact, list[str]] = defaultdict(list)
    remaining: dict[str, int] = {}
    blocked: dict[str, str] = {}
    queue: deque[str] = deque()
    for key, step in steps.items():
        reason = _ineligible(step, active, key, admitted)
        if reason is not None:
            blocked[key] = reason
            continue
        prerequisites = set(step.premises)
        remaining[key] = len(prerequisites)
        if not prerequisites:
            queue.append(key)
        for p in prerequisites:
            waiting[p].append(key)
    closed: set[Fact] = set()
    supported: set[str] = set()
    while queue:
        key = queue.popleft()
        supported.add(key)
        conclusion = steps[key].conclusion
        if conclusion in closed:
            continue
        closed.add(conclusion)
        for dependent in waiting.get(conclusion, ()):
            remaining[dependent] -= 1
            if remaining[dependent] == 0:
                queue.append(dependent)
    blocked.update((key, "OPEN_PREMISES") for key, count in remaining.items() if count)
    return Assessment(
        frozenset(closed), frozenset(supported), tuple(sorted(blocked.items()))
    )


def affected(changed: Iterable[Fact], routes: Iterable[Derivation]) -> frozenset[Fact]:
    """Find downstream facts requiring reassessment. Independent routes can still close."""
    index: dict[Fact, set[Fact]] = defaultdict(set)
    for step in routes:
        for p in step.premises:
            index[p].add(step.conclusion)
    seen = set(changed)
    todo = deque(seen)
    while todo:
        for target in index.get(todo.popleft(), ()):
            if target not in seen:
                seen.add(target)
                todo.append(target)
    return frozenset(seen)


def affected_revisions(
    before: Mapping[str, tuple[str, str]],
    after: Mapping[str, tuple[str, str]],
    routes: Iterable[Derivation],
) -> frozenset[Fact]:
    """Reassess every witness application of a replaced, removed or added revision."""
    steps = tuple(routes)
    changed = {
        name
        for name in before.keys() | after.keys()
        if before.get(name) != after.get(name)
    }
    seeds = {
        f
        for step in steps
        for f in (step.conclusion, *step.premises)
        if f.claim in changed
        and (f.revision, f.scope) in (before.get(f.claim), after.get(f.claim))
    }
    return affected(seeds, steps)
