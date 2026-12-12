"""Authoring and provenance for the opt-in research workflow."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from . import application as app, frontier, rounds
from .core.graph import Derivation, Fact, assess
from .core.wire import array, decode, digest, encode, natural, record, sha256, token
from .packet import publish_new, read_local


@dataclass(frozen=True, slots=True)
class Store:
    root: Path

    def put(self, kind: str, data: bytes) -> str:
        key = sha256(data)
        self.root.mkdir(parents=True, exist_ok=True)
        publish_new(self.root / f"{kind}-{key}", data, sync_directory=True)
        return key

    def get(self, kind: str, key: object) -> bytes:
        name = f"{kind}-{digest(key)}"
        data = read_local(self.root.resolve(strict=True), name)
        if sha256(data) != key:
            raise ValueError(f"changed work store member: {name}")
        return data

    def save(self, kind: str, row: dict[str, Any]) -> dict[str, Any]:
        return {"id": self.put(kind, encode(row)), **row}

    def capture(self, path: Path, source: str) -> dict[str, Any]:
        origin = token(source)
        data = rounds.selected(path)
        return self.save(
            "capture",
            {
                "schema": "snakemath/work-capture-v1",
                "source": origin,
                "name": path.name,
                "artifact_sha256": self.put("blob", data),
                "bytes": len(data),
            },
        )

    def captured(self, key: object) -> tuple[dict[str, Any], bytes]:
        row = record(
            decode(self.get("capture", key)),
            "schema",
            "source",
            "name",
            "artifact_sha256",
            "bytes",
        )
        if row["schema"] != "snakemath/work-capture-v1":
            raise ValueError("unsupported capture receipt")
        token(row["source"])
        token(row["name"])
        data = self.get("blob", row["artifact_sha256"])
        if natural(row["bytes"]) != len(data):
            raise ValueError("captured artifact length differs")
        return row, data


@dataclass(frozen=True, slots=True)
class ProofMap:
    claims: tuple[tuple[str, Fact], ...]
    routes: tuple[Derivation, ...]
    artifacts: dict[str, tuple[dict[str, Any], bytes]]
    bindings: dict[str, tuple[str, str]]


def _fact(claims: dict[str, Fact], raw: object) -> Fact:
    row = record(raw, "claim", "witness")
    return replace(claims[token(row["claim"])], witness=row["witness"])


def proof_map(store: Store, raw: object) -> ProofMap:
    row = record(raw, "schema", "claims", "routes")
    if row["schema"] != "snakemath/work-map-v1":
        raise ValueError("unsupported work proof map")
    claims = []
    for entry in array(row["claims"]):
        claim = record(entry, "lane", "claim", "statement", "scope")
        revision = sha256(token(claim["statement"]).encode())
        claims.append(
            (token(claim["lane"]), Fact(claim["claim"], revision, claim["scope"]))
        )
    facts = {fact.claim: fact for _, fact in claims}
    if not claims or len(facts) != len(claims) or len(dict(claims)) != len(claims):
        raise ValueError("require distinct claim and lane identities")

    routes = {}
    captures = {}
    bindings = {}
    for entry in array(row["routes"]):
        item = record(
            entry, "conclusion", "premises", "joins", "kind", "capture", "root_reason"
        )
        capture = digest(item["capture"])
        if capture not in captures:
            captures[capture] = store.captured(capture)
        receipt, _ = captures[capture]
        premises = tuple(_fact(facts, p) for p in array(item["premises"]))
        if premises:
            if item["root_reason"] is not None:
                raise ValueError("only premise-free roots have a root reason")
        else:
            token(item["root_reason"])
        route = Derivation(
            _fact(facts, item["conclusion"]),
            premises,
            tuple(tuple(natural(i) for i in array(g)) for g in array(item["joins"])),
            item["kind"],
            receipt["artifact_sha256"],
        )
        if route.identity in routes:
            raise ValueError("duplicate proof map derivation")
        routes[route.identity] = route
        bindings[route.identity] = (sha256(encode(item)), capture)
    return ProofMap(tuple(claims), tuple(routes.values()), captures, bindings)


def prepare(store: Store, raw: dict[str, Any]) -> dict[str, Any]:
    proof = proof_map(store, raw)
    assessed = assess(
        {fact.claim: (fact.revision, fact.scope) for _, fact in proof.claims},
        proof.routes,
        frozenset(),
    )
    return {
        **store.save("map", raw),
        "derivations": {route.identity: asdict(route) for route in proof.routes},
        "blocked": dict(assessed.blocked),
    }


def validate_review(proof: ProofMap, raw: object) -> dict[str, Any]:
    binding = ("handoff",) if isinstance(raw, dict) and "handoff" in raw else ()
    row = record(
        raw,
        "decision",
        "basis",
        "reviewer",
        "method",
        "prior_visibility",
        "findings",
        "limits",
        "derivations",
        *binding,
    )
    if binding:
        selected = record(
            row["handoff"], "campaign_sha256", "card_sha256", "return_template_sha256"
        )
        for value in selected.values():
            digest(value)
    for field in ("reviewer", "method", "prior_visibility", "findings", "limits"):
        token(row[field])
    if row["basis"] not in ("INDEPENDENT_REVIEW", "INDEPENDENT_CHECK", "SELF_REVIEW"):
        raise ValueError("unknown review basis")
    ids = [digest(key) for key in array(row["derivations"])]
    if len(set(ids)) != len(ids) or set(ids) - {r.identity for r in proof.routes}:
        raise ValueError(
            "review must select distinct derivations from the prepared map"
        )
    if row["decision"] == "QUALIFIED":
        if row["basis"] == "SELF_REVIEW" or (not ids and not binding):
            raise ValueError(
                "qualification requires independent review of selected derivations or a bound governed return"
            )
        reasons = dict(
            assess(
                {fact.claim: (fact.revision, fact.scope) for _, fact in proof.claims},
                proof.routes,
                frozenset(ids),
            ).blocked
        )
        for key in ids:
            if reasons.get(key) in ("INCOMPATIBLE_WITNESSES", "FINITE_COVERAGE_ONLY"):
                raise ValueError(f"cannot qualify {key}: {reasons[key]}")
    elif row["decision"] != "REJECTED" or ids:
        raise ValueError(
            "expected a qualified review or a rejection without derivations"
        )
    return row


def read_map(store: Store, key: str) -> ProofMap:
    return proof_map(store, decode(store.get("map", key)))


def _reviewed(store: Store, keys: list[str]) -> set[tuple[str, str]]:
    supported: set[tuple[str, str]] = set()
    for key in keys:
        saved = record(decode(store.get("review", key)), "schema", "map", "review")
        if saved["schema"] != "snakemath/work-review-v1":
            raise ValueError("unsupported work review receipt")
        original = read_map(store, saved["map"])
        verdict = validate_review(original, saved["review"])
        supported.update(
            (key, original.bindings[key][0]) for key in verdict["derivations"]
        )
    return supported


def _standalone(
    proof: ProofMap,
    reviewed: set[tuple[str, str]],
    selection: list[str],
    target: str,
    *,
    allow_missing: bool = False,
) -> dict[str, Any]:
    claims = {fact.claim: fact for _, fact in proof.claims}
    if target not in claims and not allow_missing:
        raise ValueError(f"unknown closure target: {target}")
    eligible = {
        key
        for key, (identity, _) in proof.bindings.items()
        if (key, identity) in reviewed
    }
    admitted = frozenset(digest(key) for key in selection)
    if admitted - eligible:
        raise ValueError(
            "admission must select currently declared and reviewed derivations"
        )
    result = assess(
        {name: (f.revision, f.scope) for name, f in claims.items()},
        proof.routes,
        admitted,
    )
    report = (
        frontier.proof_frontier(
            claims[target],
            proof.routes,
            {
                "supported": result.supported,
                "blocked": dict(result.blocked),
                "evidence": {
                    r.identity: {
                        "sha256": r.evidence,
                        "available": True,
                        "reviewed": r.identity in eligible,
                        "admitted": r.identity in admitted,
                    }
                    for r in proof.routes
                },
            },
            frozenset(),
        )
        if target in claims
        else {"target": None, "routes": {}, "stale_routes": {}, "open_leaves": []}
    )
    return {
        **report,
        "disposition": (
            None
            if target not in claims
            else "GROUNDED"
            if claims[target] in result.closed
            else "OPEN"
        ),
        "cards": [],
        "claims": [
            {"lane": lane, **asdict(f), "grounded": f in result.closed}
            for lane, f in proof.claims
        ],
        "remaining_budget": None,
        "admitted": sorted(admitted),
        "grounded_facts": [asdict(fact) for fact in result.closed],
    }


def _delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    def states(row: dict[str, Any]) -> dict[str, str]:
        return {
            **dict.fromkeys(row["stale_routes"], "STALE_OR_UNKNOWN_CLAIM"),
            **{key: route["status"] for key, route in row["routes"].items()},
        }

    prior, current = states(before), states(after)
    old_claims = {row["claim"]: row for row in before["claims"]}
    new_claims = {row["claim"]: row for row in after["claims"]}
    fields = ("revision", "scope", "grounded", "disposition")

    def claim_state(row: dict[str, Any]) -> dict[str, Any]:
        return {field: row[field] for field in fields if field in row}

    claim_changes = {
        key: {
            "before": claim_state(old_claims.get(key, {})),
            "after": claim_state(new_claims.get(key, {})),
        }
        for key in sorted(old_claims.keys() | new_claims.keys())
        if claim_state(old_claims.get(key, {})) != claim_state(new_claims.get(key, {}))
    }
    return {
        "introduced": before["target"] is None,
        "disposition": {"before": before["disposition"], "after": after["disposition"]},
        "claims": claim_changes,
        "routes": {
            key: {"before": prior.get(key), "after": current.get(key)}
            for key in sorted(prior.keys() | current.keys())
            if prior.get(key) != current.get(key)
        },
    }


def _governed(
    args: argparse.Namespace, checkpoint: Path | None
) -> tuple[app.Campaign, rounds.Snapshot]:
    campaign = app.load_campaign(args.mathfile)
    if campaign.research is None:
        raise ValueError("select a governed campaign Mathfile")
    rounds.verify_source(campaign)
    state = (
        rounds.checkpoint_snapshot(campaign, checkpoint)
        if checkpoint is not None
        else rounds.journal(campaign, rounds.authority_path(campaign, args.authority))
    )
    return campaign, state


@dataclass(frozen=True, slots=True)
class HandoffSelection:
    campaign: app.Campaign
    state: rounds.Snapshot
    card: rounds.Card
    plan: dict[str, Any]
    planned_card: dict[str, Any]
    template: dict[str, Any]

    @property
    def binding(self) -> dict[str, str]:
        return {
            "campaign_sha256": self.campaign.identity,
            "card_sha256": self.planned_card["card_sha256"],
            "return_template_sha256": sha256(encode(self.template)),
        }

    @property
    def obligation(self) -> Fact:
        frozen = self.state.card_bindings.get(self.card.id)
        targets = self.campaign.targets if frozen is None else frozen.targets
        return dict(targets)[self.card.obligation]


def _handoff_selection(args: argparse.Namespace) -> HandoffSelection:
    if args.card is None or args.return_template is None:
        raise ValueError("governed handoff requires --card and --return-template")
    campaign, state = _governed(args, None)
    card = next(
        (c for c in rounds.selected_cards(campaign, state) if c.id == args.card), None
    )
    if card is None:
        raise ValueError(f"unknown research card: {args.card}")
    template = decode(rounds.selected(args.return_template))
    if not isinstance(template, dict) or "derivations" in template:
        raise ValueError("expected a native return template without derivations")
    plan = rounds.planned(campaign, state)
    planned_card = next(c for c in plan["cards"] if c["id"] == card.id)
    return HandoffSelection(campaign, state, card, plan, planned_card, template)


def _bound_return(
    selection: HandoffSelection,
    routes: list[Derivation],
    additions: dict[str, str],
) -> dict[str, Any]:
    template = dict(selection.template)
    binding = selection.binding
    for key in ("campaign_sha256", "card_sha256"):
        value = binding[key]
        if key in template and template[key] != value:
            raise ValueError(f"return template selects a different {key}")
        template[key] = value
    artifacts = template.get("artifacts", {})
    if not isinstance(artifacts, dict):
        raise ValueError("return template artifacts must be a mapping")
    if "work-provenance.json" in artifacts or additions.keys() & artifacts.keys():
        raise ValueError("return template uses reserved work artifact names")
    return {
        **template,
        "artifacts": {**artifacts, **additions},
        "derivations": [asdict(route) for route in routes],
    }


def _select_routes(
    proof: ProofMap,
    keys: list[str],
    obligation: Fact,
    *,
    qualified: bool,
) -> list[Derivation]:
    selected = {digest(key) for key in keys}
    routes = [route for route in proof.routes if route.identity in selected]
    if len(routes) != len(keys):
        raise ValueError("select distinct derivations from the prepared map")
    if (
        qualified
        and not routes
        and obligation not in {fact for _, fact in proof.claims}
    ):
        raise ValueError("the prepared map must include the card's exact obligation")
    return routes


def _selected_captures(
    proof: ProofMap, routes: list[Derivation]
) -> dict[str, tuple[dict[str, Any], str]]:
    captures = {}
    for key in {proof.bindings[route.identity][1] for route in routes}:
        row, data = proof.artifacts[key]
        captures[key] = (row, data.decode("utf-8"))
    return captures


def review_request(args: argparse.Namespace, store: Store) -> dict[str, Any]:
    selection = _handoff_selection(args)
    raw = decode(store.get("map", args.prepared))
    proof = proof_map(store, raw)
    routes = _select_routes(
        proof, args.derivation, selection.obligation, qualified=True
    )
    captures = _selected_captures(proof, routes)
    additions = {f"work-capture-{key}": data for key, (_, data) in captures.items()}
    returned = _bound_return(selection, routes, additions)
    rounds.validate_submission(
        selection.campaign, selection.state, selection.card, encode(returned)
    )
    selected_claims = {selection.obligation.claim}
    for route in routes:
        selected_claims.update(
            fact.claim for fact in (route.conclusion, *route.premises)
        )
    authoring = {sha256(encode(row)): row for row in raw["routes"]}
    return {
        "schema": "snakemath/work-review-request-v1",
        "prepared": args.prepared,
        "source": selection.plan["source"],
        "card": selection.planned_card,
        "checkpoint_sha256": selection.plan["checkpoint_sha256"],
        "handoff": selection.binding,
        "return_template": selection.template,
        "claims": [
            claim for claim in raw["claims"] if claim["claim"] in selected_claims
        ],
        "derivations": {
            route.identity: {
                "derivation": asdict(route),
                "authoring": authoring[proof.bindings[route.identity][0]],
            }
            for route in routes
        },
        "captures": {
            key: {"receipt": row, "text": data} for key, (row, data) in captures.items()
        },
    }


def _handoff(
    args: argparse.Namespace,
    store: Store,
    proof: ProofMap,
    review_record: dict[str, Any],
) -> dict[str, Any]:
    selection = _handoff_selection(args)
    campaign, state, card = selection.campaign, selection.state, selection.card
    verdict = review_record["review"]
    if verdict.get("handoff") != selection.binding:
        raise ValueError(
            "governed handoff review must bind the exact campaign, card and return template"
        )
    routes = _select_routes(
        proof,
        verdict["derivations"],
        selection.obligation,
        qualified=verdict["decision"] == "QUALIFIED",
    )
    captures = _selected_captures(proof, routes)
    additions = {f"work-capture-{key}": data for key, (_, data) in captures.items()}
    review_bytes = encode(review_record)
    receipt = {"id": sha256(review_bytes), **review_record}
    additions["work-provenance.json"] = encode(
        {
            "review": receipt,
            "captures": {key: row for key, (row, _) in captures.items()},
        }
    ).decode("ascii")
    returned = encode(_bound_return(selection, routes, additions))
    review = encode(
        {
            "return_sha256": sha256(returned),
            **{
                key: verdict[key]
                for key in ("decision", "basis", "reviewer", "findings", "derivations")
            },
        }
    )
    rounds.preflight(campaign, state, [(card, returned, review)])
    store.put("review", review_bytes)
    # A final receipt is the publication boundary for the two independently verified files.
    root = args.handoff
    for directory, data in (("returns", returned), ("reviews", review)):
        folder = root / directory
        folder.mkdir(parents=True, exist_ok=True)
        publish_new(folder / f"{card.id}.json", data, sync_directory=True)
    result = {
        "schema": "snakemath/work-handoff-v1",
        "campaign_sha256": campaign.identity,
        "card": card.id,
        "round": card.round,
        "return_sha256": sha256(returned),
        "review_sha256": sha256(review),
    }
    publish_new(root / f"{card.id}.handoff.json", encode(result), sync_directory=True)
    return {
        **receipt,
        "handoff": {
            **result,
            "directory": str(root.resolve()),
            "preflight_checkpoint_sha256": selection.plan["checkpoint_sha256"],
        },
    }


def _open_obligations(current: dict[str, Any], grounded: set[Fact]) -> set[Fact]:
    if current["disposition"] in ("GROUNDED", "REFUTED"):
        return set()
    target = Fact(**current["target"])
    dependencies: dict[Fact, set[Fact]] = defaultdict(set)
    for route in current["routes"].values():
        if route["open_premises"] and not route["refuted_premises"]:
            conclusion = Fact(**route["derivation"]["conclusion"])
            dependencies[conclusion].update(Fact(**p) for p in route["open_premises"])

    obligations = {target}
    visited: set[Fact] = set()
    pending = [target]
    while pending:
        fact = pending.pop()
        if fact in visited:
            continue
        visited.add(fact)
        if fact in dependencies:
            pending.extend(dependencies[fact])
        else:
            obligations.add(fact)

    # A previously used route may need its premises rechecked at the current revision.
    claims = {row["claim"]: row for row in current["claims"]}
    visited_witnesses = {(f.claim, f.witness) for f in visited}
    for stale in current["stale_routes"].values():
        end = stale["conclusion"]
        if (end["claim"], end["witness"]) not in visited_witnesses:
            continue
        if any(
            claims.get(p["claim"], {}).get("disposition") == "REFUTED"
            for p in stale["premises"]
        ):
            continue
        for premise in stale["premises"]:
            active = claims.get(premise["claim"])
            if active is not None:
                fact = Fact(
                    active["claim"],
                    active["revision"],
                    active["scope"],
                    premise["witness"],
                )
                if fact not in grounded:
                    obligations.add(fact)
    return obligations


def next_work(args: argparse.Namespace, store: Store) -> dict[str, Any]:
    before = None
    before_selection = None
    if args.prepared is not None:
        if (
            args.admissions
            or args.before_admissions
            or args.checkpoint
            or args.authority
        ):
            raise ValueError(
                "standalone selection uses --prepared, --review and --admit"
            )
        reviewed = _reviewed(store, args.review)
        current = _standalone(
            read_map(store, args.prepared), reviewed, args.admit, args.target
        )
        selection = {
            "prepared": args.prepared,
            "reviews": sorted(set(args.review)),
            "admitted": current["admitted"],
        }
        if args.before:
            before = _standalone(
                read_map(store, args.before),
                reviewed,
                args.before_admit,
                args.target,
                allow_missing=True,
            )
            before_selection = {
                **selection,
                "prepared": args.before,
                "admitted": before["admitted"],
            }
        elif args.before_admit:
            raise ValueError("--before-admit requires a before map")
    else:
        if (
            args.review
            or args.admit
            or args.before_admit
            or (args.before_admissions and not args.before)
        ):
            raise ValueError(
                "governed selection uses --admissions with an optional before checkpoint"
            )
        campaign, state = _governed(args, args.checkpoint)
        current = frontier.report(
            campaign,
            state,
            app.policy(campaign, args.admissions),
            args.target,
            include_grounded=True,
        )
        selection = {
            "checkpoint": current["checkpoint_sha256"],
            "admissions": current["admission_policy_sha256"],
        }
        if args.before:
            earlier = rounds.checkpoint_snapshot(campaign, Path(args.before))
            policy = app.policy(campaign, args.before_admissions or args.admissions)
            before = frontier.report(
                campaign, earlier, policy, args.target, allow_missing=True
            )
            before_selection = {
                "checkpoint": before["checkpoint_sha256"],
                "admissions": before["admission_policy_sha256"],
            }

    hypotheses = {key: store.captured(key)[0] for key in sorted(set(args.hypothesis))}
    grounded = {Fact(**row) for row in current.pop("grounded_facts")}
    facts = _open_obligations(current, grounded)

    obligations = {}
    by_claim: dict[str, list[dict[str, Any]]] = {}
    for fact in sorted(facts, key=lambda fact: encode(asdict(fact))):
        row = asdict(fact)
        selector = "fact:" + sha256(encode(row))
        obligation = {"selector": selector, **row}
        obligations[selector] = obligation
        by_claim.setdefault(fact.claim, []).append(obligation)
    by_lane = {
        row["lane"]: by_claim[row["claim"]]
        for row in current["claims"]
        if row["claim"] in by_claim
    }
    cards = [
        {**card, "addresses": by_lane[card["obligation"]]}
        for card in current["cards"]
        if card["obligation"] in by_lane and card["stop_reason"] is None
    ]
    decision = None
    if args.choose is not None:
        if args.reason is None:
            raise ValueError("--choose requires --reason")
        chosen = None
        card = next((card for card in cards if card["id"] == args.choose), None)
        if args.choose == "stop":
            if args.obligation is not None:
                raise ValueError("stop cannot select an obligation")
        elif card is not None:
            matches = card["addresses"]
            if args.obligation is not None:
                chosen = next(
                    (o for o in matches if o["selector"] == args.obligation), None
                )
                if chosen is None:
                    raise ValueError(
                        "--obligation must select an exact fact addressed by the card"
                    )
            elif len(matches) == 1:
                chosen = matches[0]
        elif args.prepared is not None and args.obligation is None:
            chosen = obligations.get(args.choose)
            if chosen is None:
                matches = by_claim.get(args.choose, [])
                if len(matches) > 1:
                    raise ValueError(
                        "ambiguous obligation; choose one of: "
                        + ", ".join(o["selector"] for o in matches)
                    )
                chosen = matches[0] if matches else None
            if chosen is None:
                raise ValueError("choose an available standalone obligation or stop")
        else:
            raise ValueError("choose an available card or stop")
        decision = store.save(
            "decision",
            {
                "schema": "snakemath/work-decision-v2",
                "selection": selection,
                "target": args.target,
                "choice": args.choose,
                "obligation": chosen,
                "reason": token(args.reason),
                "hypotheses": sorted(hypotheses),
            },
        )
    elif args.reason is not None or args.obligation is not None:
        raise ValueError("--reason and --obligation require --choose")
    return {
        "schema": "snakemath/work-next-v2",
        "selection": selection,
        "frontier": current,
        "before_selection": before_selection,
        "changes": None if before is None else _delta(before, current),
        "obligations": list(obligations.values()),
        "suggested_cards": cards,
        "draft_hypotheses": hypotheses,
        "decision": decision,
    }


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--store", type=Path, default=Path(".snakemath-work"))
    actions = parser.add_subparsers(dest="work_operation", required=True)
    capture = actions.add_parser("capture", help="retain exact bytes and source")
    capture.add_argument("file", type=Path)
    capture.add_argument("--source", required=True)
    actions.add_parser("prepare", help="inspect and retain a proof map").add_argument(
        "map", type=Path
    )
    review = actions.add_parser("review", help="bind a verdict to a prepared proof map")
    review.add_argument("prepared")
    review.add_argument("--verdict", required=True, type=Path)
    review.add_argument("--handoff", type=Path)
    review.add_argument("--card")
    review.add_argument("--return-template", type=Path)
    request = actions.add_parser(
        "review-request", help="show the exact evidence and bindings for a reviewer"
    )
    request.add_argument("prepared")
    request.add_argument("--card", required=True)
    request.add_argument("--return-template", required=True, type=Path)
    request.add_argument("--derivation", action="append", default=[])
    follow = actions.add_parser(
        "next", help="inspect the frontier and choose a next obligation"
    )
    follow.add_argument("--target", required=True)
    follow.add_argument("--prepared")
    follow.add_argument("--review", action="append", default=[])
    follow.add_argument("--admit", action="append", default=[])
    follow.add_argument("--admissions", type=Path)
    follow.add_argument("--checkpoint", type=Path)
    follow.add_argument("--before")
    follow.add_argument("--before-admit", action="append", default=[])
    follow.add_argument("--before-admissions", type=Path)
    follow.add_argument("--hypothesis", action="append", default=[])
    follow.add_argument("--choose")
    follow.add_argument("--obligation", help="exact fact selector for the chosen card")
    follow.add_argument("--reason")

    export = actions.add_parser("export", help="export one selected finding")
    export.add_argument("archive", type=Path, nargs="?")
    export.add_argument("--preview", action="store_true")
    export.add_argument("--prepared", required=True)
    export.add_argument("--target", required=True)
    for flag in ("--derivation", "--capture", "--review"):
        export.add_argument(flag, action="append", default=[])
    for action in ("verify", "import"):
        packet = actions.add_parser(
            action, help=f"{action} one finding against its digest"
        )
        packet.add_argument("archive", type=Path)
        packet.add_argument("--sha256", required=True)
    decision = actions.add_parser("decision", help="read a recorded next-step decision")
    decision.add_argument("id")


def run(args: argparse.Namespace) -> dict[str, Any]:
    store = Store(args.store)
    if args.work_operation in ("export", "verify", "import"):
        from . import work_packet

        if args.work_operation == "export":
            if (args.archive is None) == (not args.preview):
                raise ValueError("select an archive path or --preview")
            return work_packet.export(
                store,
                args.archive,
                args.prepared,
                args.target,
                args.derivation,
                args.capture,
                args.review,
            )
        return work_packet.receive(
            args.archive,
            args.sha256,
            store if args.work_operation == "import" else None,
        )
    if args.work_operation == "decision":
        row = decode(store.get("decision", args.id))
        if row.get("schema") not in (
            "snakemath/work-decision-v1",
            "snakemath/work-decision-v2",
        ):
            raise ValueError("unsupported work decision")
        return {"id": args.id, **row}
    if args.work_operation == "capture":
        return store.capture(args.file, args.source)
    if args.work_operation == "prepare":
        return prepare(store, decode(rounds.selected(args.map)))
    if args.work_operation == "review-request":
        return review_request(args, store)
    if args.work_operation == "review":
        if args.handoff is None and (
            args.card is not None or args.return_template is not None
        ):
            raise ValueError("governed review options require --handoff")
        proof = read_map(store, args.prepared)
        review = validate_review(proof, decode(rounds.selected(args.verdict)))
        review_record = {
            "schema": "snakemath/work-review-v1",
            "map": args.prepared,
            "review": review,
        }
        if args.handoff is not None:
            return _handoff(args, store, proof, review_record)
        if review["decision"] == "QUALIFIED" and not review["derivations"]:
            raise ValueError(
                "a qualified review without derivations requires a governed handoff"
            )
        return store.save("review", review_record)
    return next_work(args, store)
