"""Deterministic follow-up cards from reviewed, source-bound findings."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from .core.wire import array, encode, natural, record, sha256, token

if TYPE_CHECKING:
    from .rounds import Card


# These routes describe mathematical work. Dispatch and review retain their
# existing governed interfaces.
ROUTES = {
    "missing_lemma": ("open_premise", "Prove or refute the exact missing lemma."),
    "counterexample": (
        "open_premise",
        "Classify the source counterexample and check its scope.",
    ),
    "representation_collision": (
        "representation_adequacy",
        "Find a refinement that preserves the required query.",
    ),
    "arithmetic_obstruction": (
        "open_premise",
        "Identify the arithmetic mechanism and its guard.",
    ),
    "insufficient_coverage": (
        "coverage",
        "Check an exact extension of the covered domain.",
    ),
    "incompatible_witnesses": (
        "witness_compatibility",
        "Find or rule out a common witness.",
    ),
    "missing_formal_dependency": (
        "open_premise",
        "Inspect pinned library statements for a suitable lemma.",
    ),
    "blocked_route": ("open_premise", "Develop an alternative mathematical argument."),
    "reusable_result": (
        "open_premise",
        "Prepare the scoped source contribution for review.",
    ),
}

EXCEPTIONS = {
    "target_counterexample": "counterexample",
    "helper_counterexample": "counterexample",
    "representation_collision": "representation_collision",
    "unliftable": "representation_collision",
    "incomplete": "insufficient_coverage",
}


@dataclass(frozen=True, slots=True)
class Policy:
    max_depth: int
    seconds_per_child: int
    triggers: frozenset[str]


def parse_policy(raw: object, seconds_per_attempt: int) -> Policy:
    row = record(raw, "max_depth", "seconds_per_child", "triggers")
    kinds = [token(kind) for kind in array(row["triggers"])]
    seconds = natural(row["seconds_per_child"], minimum=1)
    if not kinds or len(kinds) != len(set(kinds)) or not set(kinds) <= ROUTES.keys():
        raise ValueError("select distinct supported adaptive triggers")
    if seconds > seconds_per_attempt:
        raise ValueError("child time exceeds the campaign's per-attempt ceiling")
    return Policy(natural(row["max_depth"], minimum=1), seconds, frozenset(kinds))


@dataclass(frozen=True, slots=True)
class Finding:
    kind: str
    claim: str
    detail: str


@dataclass(frozen=True, slots=True)
class Proposal:
    card: Card
    finding: Finding
    return_sha256: str
    depth: int


def findings(
    returned: dict[str, Any], revisions: dict[str, str]
) -> tuple[Finding, ...]:
    found = []
    for raw in array(returned.get("obligations", [])):
        row = record(raw, "kind", "claim", "detail")
        finding = Finding(**{key: token(value) for key, value in row.items()})
        if finding.kind not in ROUTES or finding.claim not in revisions:
            raise ValueError(
                "adaptive obligation must select a known trigger and exact claim"
            )
        found.append(finding)
    for exception in returned["exceptions"]:
        if kind := EXCEPTIONS.get(exception["kind"]):
            detail = f"{exception['witness']} | {exception['source_guards']} | {exception['mechanism']}"
            found.append(Finding(kind, exception["claim"], detail))
    return tuple(dict.fromkeys(found))


def custom_findings(rows: object, revisions: dict[str, str]) -> tuple[Finding, ...]:
    found = []
    for raw in array(rows):
        row = record(raw, "kind", "claim", "detail")
        finding = Finding(**{key: token(value) for key, value in row.items()})
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*", finding.kind):
            raise ValueError("custom finding kind must use an owner/name namespace")
        if finding.claim not in revisions:
            raise ValueError("custom finding must select an exact campaign lane")
        found.append(finding)
    if not found or len(set(found)) != len(found):
        raise ValueError("require at least one distinct custom finding")
    return tuple(found)


def propose(
    parent: Card,
    depth: int,
    returned: dict[str, Any],
    policy: Policy,
    revisions: dict[str, str],
) -> tuple[Proposal, ...]:
    if depth >= policy.max_depth:
        return ()
    origin = sha256(encode(returned))
    next_round = "followup-" + sha256(encode(parent.round))[:24]
    children = []
    for finding in findings(returned, revisions):
        if finding.kind not in policy.triggers:
            continue
        gap, method = ROUTES[finding.kind]
        identity = sha256(
            encode(
                {
                    "parent": parent.id,
                    "return_sha256": origin,
                    "kind": finding.kind,
                    "claim_revision": revisions[finding.claim],
                    "claim": finding.claim,
                    "detail": finding.detail,
                }
            )
        )
        card = replace(
            parent,
            id=f"child-{identity}",
            round=next_round,
            parent=parent.id,
            obligation=finding.claim,
            gap=gap,
            route=finding.kind,
            method=method,
            inputs=(*parent.inputs, origin),
            conclusions=(finding.claim,),
            adverse=finding.detail,
            seconds=min(policy.seconds_per_child, parent.seconds),
        )
        children.append(Proposal(card, finding, origin, depth + 1))
    return tuple(children)
