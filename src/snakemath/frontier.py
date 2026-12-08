"""Inspection of the existing grounded graph and governed attempt allocation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from typing import Any

from . import application as app
from . import rounds
from .core.graph import Derivation, Fact
from .core.wire import encode, sha256


def _custom_findings(
    campaign: app.Campaign,
    snapshot: rounds.Snapshot,
    attempt_states: dict[str, str],
) -> list[dict[str, Any]]:
    reservations = {e.attempt: e.lane for e in snapshot.events if e.action == "reserve"}
    active = dict(snapshot.active_targets)
    findings = []
    for attempt, returned in sorted(snapshot.returned.items()):
        if "custom_findings" not in returned:
            continue
        binding = snapshot.card_bindings.get(reservations[attempt])
        frozen = dict(campaign.targets if binding is None else binding.targets)
        findings.append(
            {
                "attempt": attempt,
                "state": attempt_states[attempt],
                "return_sha256": sha256(encode(returned)),
                "findings": [
                    {
                        **finding,
                        "revision": frozen[finding["claim"]].revision,
                        "active": frozen[finding["claim"]] == active[finding["claim"]],
                    }
                    for finding in returned["custom_findings"]
                ],
            }
        )
    return findings


def proof_frontier(
    target: Fact,
    derivations: tuple[Derivation, ...],
    assessed: dict[str, Any],
    refuted: frozenset[str],
) -> dict[str, Any]:
    supported = set(assessed["supported"])
    blocked = assessed["blocked"]
    active_routes = {route.identity: route for route in derivations}
    closed = {active_routes[key].conclusion for key in supported}
    by_conclusion: dict[Fact, list[tuple[str, Derivation]]] = defaultdict(list)
    for key, route in sorted(active_routes.items()):
        by_conclusion[route.conclusion].append((key, route))

    pending = [target]
    visited: set[Fact] = set()
    routes = {}
    open_leaves = []
    while pending:
        fact = pending.pop()
        if fact in visited:
            continue
        visited.add(fact)
        needs_premises = False
        for key, route in by_conclusion[fact]:
            reason = blocked.get(key)
            eligible = reason not in {
                "STALE_OR_UNKNOWN_CLAIM",
                "INCOMPATIBLE_WITNESSES",
                "FINITE_COVERAGE_ONLY",
            }
            unresolved = [
                p
                for p in route.premises
                if eligible and p not in closed and p.claim not in refuted
            ]
            routes[key] = {
                "derivation": asdict(route),
                "status": reason or "GROUNDED",
                "open_premises": [asdict(p) for p in unresolved],
                "refuted_premises": [
                    asdict(p) for p in route.premises if eligible and p.claim in refuted
                ],
                "evidence": assessed["evidence"].get(key),
            }
            if eligible:
                pending.extend(route.premises)
                needs_premises |= bool(unresolved)
        if fact not in closed and not needs_premises and fact.claim not in refuted:
            open_leaves.append(asdict(fact))

    relevant_claims = {fact.claim for fact in visited}
    return {
        "target": asdict(target),
        "routes": routes,
        "stale_routes": {
            key: asdict(route)
            for key, route in sorted(active_routes.items())
            if blocked.get(key) == "STALE_OR_UNKNOWN_CLAIM"
            and route.conclusion.claim in relevant_claims
        },
        "open_leaves": open_leaves,
    }


def report(
    campaign: app.Campaign,
    snapshot: rounds.Snapshot,
    admissions: frozenset[str],
    target: str,
    *,
    allow_missing: bool = False,
    include_grounded: bool = False,
) -> dict[str, Any]:
    active = snapshot.with_reviewed_routes(campaign)
    claims = {fact.claim: fact for _, fact in active.targets}
    if target not in claims and not allow_missing:
        raise ValueError(f"unknown closure target: {target}")
    assessed = app.assessment(active, admissions, reviewed=snapshot.reviewed)
    app.research_dispositions(
        active,
        assessed,
        rounds.qualified_returns(snapshot),
        rounds.refutation_revisions(campaign, snapshot),
    )
    claim_status = {row["lane"]: row["disposition"] for row in assessed["claims"]}
    refuted = frozenset(
        fact.claim for lane, fact in active.targets if claim_status[lane] == "REFUTED"
    )
    lanes = {fact.claim: lane for lane, fact in active.targets}
    proof = (
        proof_frontier(claims[target], active.routes, assessed, refuted)
        if target in claims
        else {"target": None, "routes": {}, "stale_routes": {}, "open_leaves": []}
    )
    if include_grounded:
        grounded = set(assessed["supported"])
        proof["grounded_facts"] = [
            asdict(route.conclusion)
            for route in active.routes
            if route.identity in grounded
        ]
    plan = rounds.planned(campaign, snapshot)
    attempt_states = {row["identity"]: row["state"] for row in plan["attempts"]}
    return {
        "schema": "snakemath/frontier-v1",
        "campaign_sha256": campaign.identity,
        "checkpoint_sha256": plan["checkpoint_sha256"],
        "admission_policy_sha256": assessed["admission_policy_sha256"],
        **proof,
        "disposition": claim_status[lanes[target]] if target in lanes else None,
        "claims": [
            dict(row, **asdict(fact))
            for row, (_, fact) in zip(assessed["claims"], active.targets, strict=True)
        ],
        "remaining_budget": {
            "attempts": campaign.budget.total_attempts - len(plan["attempts"]),
            "seconds": campaign.budget.total_seconds
            - sum(a["reserved"] for a in plan["attempts"]),
        },
        "cards": plan["cards"],
        "followups": plan.get("followups", []),
        "custom_findings": _custom_findings(campaign, snapshot, attempt_states),
        "owner_acceptance": assessed["owner_acceptance"],
    }
