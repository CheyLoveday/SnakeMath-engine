"""Replay a bounded local campaign's ordered attempt history without performing effects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .wire import digest, natural, token


@dataclass(frozen=True, slots=True)
class Budget:
    per_lane: int
    total_attempts: int
    seconds_per_attempt: int
    total_seconds: int

    def __post_init__(self) -> None:
        for n in (
            self.per_lane,
            self.total_attempts,
            self.seconds_per_attempt,
            self.total_seconds,
        ):
            natural(n, minimum=1)


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    lane: str
    revision: str
    attempt: str
    action: str
    seconds: int = 0

    def __post_init__(self) -> None:
        digest(self.revision)
        for s in (self.event_id, self.lane, self.attempt):
            token(s)
        if self.action not in (
            "reserve",
            "unknown",
            "retained",
            "qualified",
            "reported",
            "no_progress",
            "failed",
            "cancelled",
        ):
            raise ValueError("unknown attempt action")
        natural(self.seconds)
        if (self.action == "reserve") != (self.seconds > 0):
            raise ValueError("only reservations carry a positive wall-time allocation")


@dataclass(frozen=True, slots=True)
class Attempt:
    lane: str
    identity: str
    reserved: int
    state: str


def stop_reason(attempts: Iterable[Attempt], lane: str, budget: Budget) -> str | None:
    history = tuple(attempts)
    local = [a for a in history if a.lane == lane]
    if any(a.state in ("reserve", "unknown", "retained") for a in local):
        return "RECOVER_OR_FINISH_EXISTING_ATTEMPT"
    if any(a.state == "qualified" for a in local):
        return "QUALIFIED_RETURN"
    if len(local) >= 2 and all(a.state == "no_progress" for a in local[-2:]):
        return "TWO_NO_PROGRESS_ROUNDS"
    if len(local) >= budget.per_lane or len(history) >= budget.total_attempts:
        return "ATTEMPT_BUDGET"
    if sum(a.reserved for a in history) >= budget.total_seconds:
        return "WALL_BUDGET"
    return None


def replay(
    events: Iterable[Event], lanes: Mapping[str, str], budget: Budget
) -> tuple[Attempt, ...]:
    """Reserve from one parent budget. Unknown outcomes recover on their original attempt."""
    seen: dict[str, Event] = {}
    attempts: dict[str, Attempt] = {}
    reserved = 0
    for e in events:
        if e.event_id in seen:
            if e != seen[e.event_id]:
                raise ValueError("event id already describes different content")
            continue
        seen[e.event_id] = e
        if lanes.get(e.lane) != e.revision:
            raise ValueError("unknown lane or statement revision")
        old = attempts.get(e.attempt)
        if e.action == "reserve":
            if old is not None:
                raise ValueError("attempt identity already reserved")
            reason = stop_reason(attempts.values(), e.lane, budget)
            if reason is not None:
                raise ValueError(reason)
            if (
                e.seconds > budget.seconds_per_attempt
                or reserved + e.seconds > budget.total_seconds
            ):
                raise ValueError("WALL_BUDGET")
            reserved += e.seconds
            attempts[e.attempt] = Attempt(e.lane, e.attempt, e.seconds, e.action)
        else:
            if (
                old is None
                or old.lane != e.lane
                or old.state not in ("reserve", "unknown", "retained")
            ):
                raise ValueError("outcome has no matching unfinished reservation")
            if old.state == "retained" and e.action not in (
                "qualified",
                "no_progress",
                "failed",
                "cancelled",
            ):
                raise ValueError("a retained return awaits a terminal decision")
            attempts[e.attempt] = Attempt(e.lane, e.attempt, old.reserved, e.action)
    return tuple(attempts.values())
