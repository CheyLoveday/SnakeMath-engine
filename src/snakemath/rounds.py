"""Governed manual rounds and portable checkpoints for local campaign allocations."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from . import adaptive, application as app
from .core.attempts import Event, replay, stop_reason
from .core.graph import Derivation, Fact, affected_revisions
from .core.wire import array, decode, digest, encode, natural, record, sha256, token
from .packet import checked_member, portable, read_local


@dataclass(frozen=True, slots=True)
class Card:
    id: str
    round: str
    obligation: str
    gap: str
    route: str
    representation: str
    preservation: str
    method: str
    inputs: tuple[str, ...]
    conclusions: tuple[str, ...]
    adverse: str
    stop: str
    reentry: str
    return_contract: str
    seconds: int
    parent: str | None


def cards(c: app.Campaign) -> tuple[Card, ...]:
    assert c.research is not None
    adaptive_policy(c)
    source = record(c.research["source"], "owner", "commit", "path", "member", "sha256")
    for key in ("owner", "commit", "path"):
        token(source[key])
    if len(source["commit"]) != 40 or any(
        ch not in "0123456789abcdef" for ch in source["commit"]
    ):
        raise ValueError("source commit must be a full Git identity")
    expected_source = digest(source["sha256"])
    if source["member"] == c.mathfile or not any(
        p == source["member"] and h == expected_source for p, _, h in c.members
    ):
        raise ValueError("source lock must select a campaign member")
    return _parse_cards(
        c.research["cards"], c, {expected for _, _, expected in c.members}, {}
    )


def _parse_cards(
    rows: object, c: app.Campaign, inputs: set[str], existing: dict[str, Card]
) -> tuple[Card, ...]:
    out = []
    for raw in array(rows):
        row = record(raw, *Card.__dataclass_fields__)
        card = Card(
            **{
                name: token(value)
                for name, value in row.items()
                if name not in ("inputs", "conclusions", "seconds", "parent")
            },
            inputs=tuple(digest(item) for item in array(row["inputs"])),
            conclusions=tuple(token(item) for item in array(row["conclusions"])),
            seconds=natural(row["seconds"], minimum=1),
            parent=None if row["parent"] is None else token(row["parent"]),
        )
        if "/" in portable(card.id):
            raise ValueError("card id must be a single portable name")
        if card.gap not in (
            "open_premise",
            "representation_adequacy",
            "witness_compatibility",
            "coverage",
            "uniform_bound",
        ):
            raise ValueError("unknown obligation gap")
        if (
            card.obligation not in c.revisions
            or not set(card.conclusions) <= c.revisions.keys()
            or card.seconds > c.budget.seconds_per_attempt
            or not set(card.inputs) <= inputs
        ):
            raise ValueError(
                "card has an unknown claim or input, or exceeds its attempt ceiling"
            )
        out.append(card)
    by_id = {card.id: card for card in out}
    if not out or len(by_id) != len(out) or by_id.keys() & existing.keys():
        raise ValueError("require distinct research cards")
    by_id.update(existing)
    for card in out:
        parents = {card.id}
        parent = card.parent
        while parent is not None:
            if parent in parents or parent not in by_id:
                raise ValueError("card ancestry is cyclic or unknown")
            parents.add(parent)
            parent = by_id[parent].parent
    return tuple(out)


def adaptive_policy(c: app.Campaign) -> adaptive.Policy | None:
    if c.research is None or "adaptive" not in c.research:
        return None
    return adaptive.parse_policy(c.research["adaptive"], c.budget.seconds_per_attempt)


def authority_path(c: app.Campaign, root: Path | None) -> Path:
    if c.research is None:
        return c.root / "attempts.sqlite"
    if root is None:
        raise ValueError(
            "select the campaign's local allocation directory with --authority"
        )
    selected = root.absolute()
    resolved = selected.resolve(strict=True)
    if selected != resolved or not resolved.is_dir():
        raise ValueError("allocation directory must be a canonical local directory")
    allocation = record(c.research["allocation"], "id", "authority_sha256")
    if sha256(str(resolved).encode("utf-8")) != digest(allocation["authority_sha256"]):
        raise ValueError("allocation authority differs from campaign selection")
    return resolved / (sha256(encode(token(allocation["id"]))) + ".sqlite")


def _event_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {name: row[name] for name in Event.__dataclass_fields__}


def _card_sha256(card: Card, introduction: str | None) -> str:
    payload = asdict(card)
    if introduction is not None:
        payload = {"card": payload, "introduction": introduction}
    return sha256(encode(payload))


def _return(
    row: object, event: Event, card: Card, c: app.Campaign, introduction: str | None
) -> dict[str, Any]:
    extra = []
    if isinstance(row, dict):
        if "derivations" in row:
            extra.append("derivations")
        if "obligations" in row and adaptive_policy(c) is not None:
            extra.append("obligations")
        if "custom_findings" in row:
            extra.append("custom_findings")
    value = record(
        row,
        "campaign_sha256",
        "card_sha256",
        "attempt",
        "kind",
        "scope",
        "artifacts",
        "exceptions",
        "residual",
        "stop_reason",
        "observed",
        *extra,
    )
    if (
        value["campaign_sha256"] != c.identity
        or value["card_sha256"] != _card_sha256(card, introduction)
        or value["attempt"] != event.attempt
    ):
        raise ValueError("return belongs to a different campaign, card or attempt")
    if value["kind"] not in (
        "proof_candidate",
        "counterexample",
        "finite_result",
        "obstruction",
        "residual",
    ):
        raise ValueError("unknown research return kind")
    for name in ("scope", "residual", "stop_reason"):
        token(value[name])
    artifacts = value["artifacts"]
    if not isinstance(artifacts, dict):
        raise ValueError("expected named UTF-8 research artifacts")
    for name, artifact in artifacts.items():
        token(name)
        if not isinstance(artifact, str):
            raise ValueError("research artifact must be UTF-8 text")
    for exception in array(value["exceptions"]):
        exception = record(
            exception, "kind", "claim", "witness", "source_guards", "mechanism"
        )
        if exception["kind"] not in (
            "target_counterexample",
            "helper_counterexample",
            "representation_collision",
            "unliftable",
            "incomplete",
            "implementation_defect",
        ):
            raise ValueError("unknown exception kind")
        if exception["claim"] not in c.revisions:
            raise ValueError("exception must name an exact campaign claim")
        if (exception["kind"] == "target_counterexample") and exception[
            "claim"
        ] != card.obligation:
            raise ValueError(
                "a target counterexample must refer to the card obligation"
            )
        for field in ("witness", "source_guards", "mechanism"):
            token(exception[field])
    observed = record(value["observed"], "wall_ms", "native_assurance")
    if (
        natural(observed["wall_ms"]) > card.seconds * 1000
        or observed["native_assurance"] != "NOT_RUN"
    ):
        raise ValueError(
            "observed return exceeds its reservation or reports unsupported assurance"
        )
    if "obligations" in extra:
        adaptive.findings(value, c.revisions)
    if "custom_findings" in extra:
        adaptive.custom_findings(value["custom_findings"], c.revisions)
    _returned_derivations(value, card, c)
    return value


def _returned_derivations(
    returned: dict[str, Any], card: Card, c: app.Campaign
) -> tuple[Derivation, ...]:
    """New evidence can support an exact claim already assigned to this card."""
    routes = tuple(
        app.parse_derivation(row) for row in array(returned.get("derivations", []))
    )
    active = {fact.claim: (fact.revision, fact.scope) for _, fact in c.targets}
    allowed = {fact.claim for lane, fact in c.targets if lane in card.conclusions}
    evidence = {sha256(text.encode()) for text in returned["artifacts"].values()}
    kind = {
        "finite_result": "finite_check",
        "proof_candidate": "reviewed_argument",
    }.get(returned["kind"])
    for route in routes:
        if (
            route.conclusion.claim not in allowed
            or route.evidence not in evidence
            or route.kind != kind
            or any(
                active.get(fact.claim) != (fact.revision, fact.scope)
                for fact in (route.conclusion, *route.premises)
            )
        ):
            raise ValueError(
                "returned derivation differs from its assigned claims, evidence or return kind"
            )
    return routes


def _review(
    raw: object, returned: dict[str, Any], card: Card, c: app.Campaign
) -> dict[str, Derivation]:
    row = record(
        raw, "return_sha256", "decision", "basis", "reviewer", "findings", "derivations"
    )
    if row["return_sha256"] != sha256(encode(returned)):
        raise ValueError("review selects different return bytes")
    if row["decision"] not in ("QUALIFIED", "REJECTED"):
        raise ValueError("unknown review decision")
    if row["basis"] not in ("INDEPENDENT_REVIEW", "INDEPENDENT_CHECK", "SELF_REVIEW"):
        raise ValueError("unknown review basis")
    for name in ("reviewer", "findings"):
        token(row[name])
    ids = [digest(item) for item in array(row["derivations"])]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate reviewed derivation")
    if row["decision"] == "REJECTED":
        if ids:
            raise ValueError("a rejected return cannot establish a derivation")
        return {}
    if row["basis"] == "SELF_REVIEW":
        raise ValueError("qualified returns require an independent check or review")
    evidence = {sha256(text.encode("utf-8")) for text in returned["artifacts"].values()}
    claims = {label: fact.claim for label, fact in c.targets}
    allowed = {claims[label] for label in card.conclusions}
    active = {fact.claim: (fact.revision, fact.scope) for _, fact in c.targets}
    kinds = {
        "proof_candidate": "reviewed_argument",
        "finite_result": "finite_check",
    }
    available = {
        route.identity: route
        for route in (*c.routes, *_returned_derivations(returned, card, c))
        if route.evidence in evidence
        and route.conclusion.claim in allowed
        and route.kind == kinds.get(returned["kind"])
        and all(
            active.get(fact.claim) == (fact.revision, fact.scope)
            for fact in (route.conclusion, *route.premises)
        )
    }
    if any(key not in available for key in ids):
        raise ValueError("reviewed derivations must cite this return's exact evidence")
    return {key: available[key] for key in ids}


@dataclass(frozen=True, slots=True)
class AddedClaim:
    lane: str
    fact: Fact
    statement: str


@dataclass(frozen=True, slots=True)
class ClaimReplacement:
    lane: str
    previous: Fact
    replacement: Fact
    statement: str


@dataclass(frozen=True, slots=True)
class CardBinding:
    introduction: str
    targets: tuple[tuple[str, Fact], ...]


def extension_event(raw: object) -> dict[str, Any]:
    return _change_event(raw, "extension", "campaign-extension", "claims")


def revision_event(raw: object) -> dict[str, Any]:
    return _change_event(raw, "claim_revision", "claim-revision", "replacements")


def _change_event(raw: object, key: str, schema: str, field: str) -> dict[str, Any]:
    proposal = record(
        raw, "schema", "campaign_sha256", "checkpoint_sha256", field, "cards"
    )
    if proposal["schema"] != f"snakemath/{schema}-v1":
        raise ValueError(f"unsupported {schema} schema")
    return {
        "event_id": f"{key}/" + sha256(encode(proposal)),
        key: proposal,
    }


def _verify_change(
    c: app.Campaign,
    row: dict[str, Any],
    proposal: dict[str, Any],
    expected_row: dict[str, Any],
    preceding: Sequence[dict[str, Any]],
) -> None:
    if row != expected_row or proposal["campaign_sha256"] != c.identity:
        raise ValueError(
            "change belongs to a different campaign or has a changed identity"
        )
    expected = sha256(encode(app.frozen_checkpoint(c, preceding)))
    if digest(proposal["checkpoint_sha256"]) != expected:
        raise ValueError("change requires the exact preceding checkpoint")


def _new_round_cards(
    rows: object, c: app.Campaign, specs: dict[str, Card], qualified: set[str]
) -> tuple[Card, ...]:
    inputs = {expected for _, _, expected in c.members} | qualified
    cards = _parse_cards(rows, c, inputs, specs)
    earlier_rounds = {card.round for card in specs.values()}
    if any(card.round in earlier_rounds for card in cards):
        raise ValueError("change cards must use a new round")
    return cards


def _extend(
    c: app.Campaign,
    row: dict[str, Any],
    preceding: list[dict[str, Any]],
    specs: dict[str, Card],
    qualified: set[str],
) -> tuple[tuple[AddedClaim, ...], tuple[Card, ...]]:
    record(row, "event_id", "extension")
    proposal = row["extension"]
    _verify_change(c, row, proposal, extension_event(proposal), preceding)

    added = []
    lanes = set(c.revisions)
    claims = {fact.claim for _, fact in c.targets}
    for item in array(proposal["claims"]):
        entry = record(item, "lane", "claim", "scope", "statement")
        lane = token(entry["lane"])
        statement = token(entry["statement"])
        fact = Fact(entry["claim"], sha256(statement.encode("utf-8")), entry["scope"])
        if lane in lanes or fact.claim in claims:
            raise ValueError("extension requires new claim and lane identities")
        lanes.add(lane)
        claims.add(fact.claim)
        added.append(AddedClaim(lane, fact, statement))
    if not added:
        raise ValueError("extension must introduce a claim")

    extended = replace(c, targets=(*c.targets, *((a.lane, a.fact) for a in added)))
    new_cards = _new_round_cards(proposal["cards"], extended, specs, qualified)
    for card in new_cards:
        if not set(card.inputs) & qualified:
            raise ValueError("extension cards require a prior qualified return input")
    if not {a.lane for a in added} <= {
        lane for card in new_cards for lane in card.conclusions
    }:
        raise ValueError("extension claims must be assigned to a new card")
    return tuple(added), new_cards


def _replace_claims(
    c: app.Campaign,
    row: dict[str, Any],
    preceding: Sequence[dict[str, Any]],
    prior_revisions: set[tuple[str, str]],
) -> tuple[ClaimReplacement, ...]:
    record(row, "event_id", "claim_revision")
    proposal = row["claim_revision"]
    _verify_change(c, row, proposal, revision_event(proposal), preceding)
    active = {fact.claim: (lane, fact) for lane, fact in c.targets}
    changes: dict[str, ClaimReplacement] = {}
    for raw in array(proposal["replacements"]):
        entry = record(raw, "claim", "previous_revision", "scope", "statement")
        claim = token(entry["claim"])
        previous_revision = digest(entry["previous_revision"])
        if (
            claim in changes
            or claim not in active
            or active[claim][1].revision != previous_revision
        ):
            raise ValueError(
                "replacement must select a distinct current claim revision"
            )
        lane, previous = active[claim]
        statement = token(entry["statement"])
        revised = Fact(claim, sha256(statement.encode("utf-8")), entry["scope"])
        if (claim, revised.revision) in prior_revisions:
            raise ValueError("replacement must introduce a previously unused revision")
        changes[claim] = ClaimReplacement(lane, previous, revised, statement)
    if not changes:
        raise ValueError("select at least one claim replacement")
    return tuple(changes.values())


@dataclass(frozen=True, slots=True)
class Snapshot:
    records: tuple[dict[str, Any], ...]
    events: tuple[Event, ...]
    reviewed: dict[str, str]
    returned: dict[str, dict[str, Any]]
    proposals: tuple[adaptive.Proposal, ...]
    new_routes: tuple[Derivation, ...]
    added_claims: tuple[AddedClaim, ...]
    added_cards: tuple[Card, ...]
    card_bindings: dict[str, CardBinding]
    replacements: tuple[ClaimReplacement, ...]
    active_targets: tuple[tuple[str, Fact], ...]

    def with_reviewed_routes(self, c: app.Campaign) -> app.Campaign:
        return replace(
            c,
            targets=self.active_targets,
            routes=(*c.routes, *self.new_routes),
        )


def _card_context(
    c: app.Campaign,
    card: Card,
    bindings: dict[str, CardBinding],
) -> tuple[app.Campaign, str | None]:
    binding = bindings.get(card.id)
    if binding is None:
        return c, None
    return replace(c, targets=binding.targets), binding.introduction


def _card_is_stale(card: Card, frozen: app.Campaign, live: app.Campaign) -> bool:
    old, active = frozen.revisions, live.revisions
    return any(
        old[lane] != active[lane] for lane in (card.obligation, *card.conclusions)
    )


def validate_history(c: app.Campaign, rows: list[dict[str, Any]]) -> Snapshot:
    specs = {card.id: card for card in cards(c)}
    policy = adaptive_policy(c)
    proposals: dict[str, adaptive.Proposal] = {}
    events: list[Event] = []
    seen: set[str] = set()
    returned: dict[str, dict[str, Any]] = {}
    reviewed = {}
    new_routes: dict[str, Derivation] = {}
    declared = {route.identity for route in c.routes}
    current = c
    added_claims: list[AddedClaim] = []
    added_cards: list[Card] = []
    bindings: dict[str, CardBinding] = {}
    replacements: list[ClaimReplacement] = []
    prior_revisions = {(fact.claim, fact.revision) for _, fact in c.targets}
    qualified: set[str] = set()
    for index, row in enumerate(rows):
        identity = token(row["event_id"])
        if identity in seen:
            raise ValueError("event id already describes different content")
        seen.add(identity)
        if "extension" in row or "claim_revision" in row:
            if "extension" in row:
                claims, followups = _extend(
                    current, row, rows[:index], specs, qualified
                )
                added_claims.extend(claims)
                changed_targets = tuple((a.lane, a.fact) for a in claims)
                current = replace(current, targets=(*current.targets, *changed_targets))
            else:
                changes = _replace_claims(current, row, rows[:index], prior_revisions)
                replacements.extend(changes)
                changed_targets = tuple((a.lane, a.replacement) for a in changes)
                updated = dict(changed_targets)
                current = replace(
                    current,
                    targets=tuple(
                        (lane, updated.get(lane, fact))
                        for lane, fact in current.targets
                    ),
                )
                rows_for_cards = array(row["claim_revision"]["cards"])
                followups = (
                    _new_round_cards(rows_for_cards, current, specs, qualified)
                    if rows_for_cards
                    else ()
                )
            prior_revisions.update(
                (fact.claim, fact.revision) for _, fact in changed_targets
            )
            added_cards.extend(followups)
            specs.update((card.id, card) for card in followups)
            bindings.update(
                (card.id, CardBinding(identity, current.targets)) for card in followups
            )
            continue
        fields = _event_fields(row)
        event = Event(**fields)
        card = specs.get(event.lane)
        if card is None:
            raise ValueError("unknown research card")
        context, introduction = _card_context(c, card, bindings)
        if event.action == "reserve":
            if event.seconds != card.seconds:
                raise ValueError("reservation must use the card's selected ceiling")
            if _card_is_stale(card, context, current):
                raise ValueError(
                    "cannot reserve a card with a superseded claim revision"
                )
        if event.action == "retained":
            record(row, *fields, "return")
            returned[event.attempt] = _return(
                row["return"], event, card, context, introduction
            )
        elif event.action in ("qualified", "no_progress", "failed", "cancelled"):
            record(row, *fields, "review")
            if event.attempt not in returned:
                raise ValueError(
                    "terminal decision requires a retained research return"
                )
            verdict = row["review"]
            scope = _review(verdict, returned[event.attempt], card, context)
            if (event.action == "qualified") != (verdict["decision"] == "QUALIFIED"):
                raise ValueError("outcome differs from the review decision")
            for key, route in scope.items():
                reviewed[key] = route.evidence
                if key not in declared:
                    new_routes[key] = route
            if event.action == "qualified":
                qualified.add(verdict["return_sha256"])
            if event.action == "qualified" and policy is not None:
                depth = proposals[card.id].depth if card.id in proposals else 0
                for proposal in adaptive.propose(
                    card, depth, returned[event.attempt], policy, context.revisions
                ):
                    if proposal.card.id in specs:
                        raise ValueError(
                            "generated card identity collides with campaign history"
                        )
                    specs[proposal.card.id] = proposal.card
                    proposals[proposal.card.id] = proposal
                    if card.id in bindings:
                        bindings[proposal.card.id] = bindings[card.id]
        else:
            record(row, *fields)
            if event.action == "reported":
                raise ValueError("governed attempts require a bound research return")
        events.append(event)
    replay(
        events,
        _card_revisions(c, specs.values(), bindings),
        c.budget,
    )
    return Snapshot(
        tuple(rows),
        tuple(events),
        reviewed,
        returned,
        tuple(proposals.values()),
        tuple(new_routes.values()),
        tuple(added_claims),
        tuple(added_cards),
        bindings,
        tuple(replacements),
        current.targets,
    )


def checkpoint(c: app.Campaign, state: Snapshot) -> dict[str, Any]:
    return app.frozen_checkpoint(c, state.records)


def checkpoint_snapshot(c: app.Campaign, path: Path) -> Snapshot:
    row = record(decode(selected(path)), "schema", "campaign_sha256", "records")
    if (
        row["schema"] != "snakemath/checkpoint-v1"
        or row["campaign_sha256"] != c.identity
    ):
        raise ValueError("checkpoint belongs to a different campaign")
    return validate_history(c, array(row["records"]))


def journal(
    c: app.Campaign, path: Path, entry: dict[str, Any] | None = None
) -> Snapshot:
    if entry is not None:
        for name, size, expected in c.members:
            checked_member(c.root, name, size, expected)
    return app.journal_records(
        c,
        path,
        lambda rows: validate_history(c, rows),
        (entry,) if entry is not None else (),
    )


def retain_submissions(
    c: app.Campaign, path: Path, submissions: Iterable[bytes]
) -> Snapshot:
    """Recover producer returns for original attempts in one transaction."""
    app.selected_files(c)
    state = app.journal_records(
        c, path, lambda rows: validate_history(c, rows), require_existing=True
    )
    reservations = {e.attempt: e for e in state.events if e.action == "reserve"}
    retained = dict(state.returned)
    entries = []
    for raw in submissions:
        result = decode(raw)
        if not isinstance(result, dict):
            raise ValueError("expected a research return")
        attempt = token(result.get("attempt"))
        if attempt not in reservations:
            raise ValueError("recovery requires an original reserved attempt")
        if attempt in retained:
            if encode(retained[attempt]) != encode(result):
                raise ValueError("existing attempt retains different return bytes")
            continue
        reserve = reservations[attempt]
        event = replace(
            reserve, event_id=f"{attempt}/retained", action="retained", seconds=0
        )
        entries.append({**asdict(event), "return": result})
        retained[attempt] = result
    if not entries:
        return state
    return app.journal_records(
        c, path, lambda rows: validate_history(c, rows), entries, require_existing=True
    )


def planned(c: app.Campaign, state: Snapshot) -> dict[str, Any]:
    specs = selected_cards(c, state)
    current = state.with_reviewed_routes(c)
    revisions = _card_revisions(c, specs, state.card_bindings)
    attempts = replay(state.events, revisions, c.budget)
    assert c.research is not None
    policy = adaptive_policy(c)
    seconds_left = c.budget.total_seconds - sum(a.reserved for a in attempts)

    def card_stop(card: Card) -> str | None:
        reason = stop_reason(attempts, card.id, c.budget)
        frozen, _ = _card_context(c, card, state.card_bindings)
        if reason is None and _card_is_stale(card, frozen, current):
            return "STALE_CLAIM_REVISION"
        if reason is None and card.seconds > seconds_left:
            return "WALL_BUDGET"
        return reason

    result = {
        "schema": "snakemath/round-plan-v1",
        "campaign": c.name,
        "campaign_sha256": c.identity,
        "source": c.research["source"],
        "allocation": c.research["allocation"],
        "budget": asdict(c.budget),
        "cards": [
            {
                **asdict(card),
                "claim_revision": revisions[card.id],
                "card_sha256": _card_sha256(
                    card, _card_context(c, card, state.card_bindings)[1]
                ),
                "stop_reason": card_stop(card),
            }
            for card in specs
        ],
        "attempts": [asdict(attempt) for attempt in attempts],
        "checkpoint_sha256": sha256(encode(checkpoint(c, state))),
        "provider_budget_usd": 0,
    }
    if policy is not None:
        result["followups"] = [asdict(proposal) for proposal in state.proposals]
    if state.added_claims:
        result["added_claims"] = [asdict(claim) for claim in state.added_claims]
    if state.replacements:
        result["claim_replacements"] = [asdict(change) for change in state.replacements]
    return result


def selected_cards(c: app.Campaign, state: Snapshot) -> tuple[Card, ...]:
    return (*cards(c), *state.added_cards, *(p.card for p in state.proposals))


def _card_revisions(
    c: app.Campaign, cards: Iterable[Card], bindings: dict[str, CardBinding]
) -> dict[str, str]:
    return {
        card.id: _card_context(c, card, bindings)[0].revisions[card.obligation]
        for card in cards
    }


def outputs(
    c: app.Campaign,
    admitted: frozenset[str],
    state: Snapshot,
) -> dict[str, bytes]:
    return app.research_outputs(
        state.with_reviewed_routes(c),
        admitted,
        checkpoint=checkpoint(c, state),
        reviewed=state.reviewed,
        round_plan=planned(c, state),
        qualified_returns=qualified_returns(state),
        refutation_revisions=refutation_revisions(c, state),
    )


def qualified_returns(state: Snapshot) -> dict[str, dict[str, Any]]:
    values = (
        state.returned[event.attempt]
        for event in state.events
        if event.action == "qualified"
    )
    return {sha256(encode(value)): value for value in values}


def refutation_revisions(c: app.Campaign, state: Snapshot) -> dict[str, dict[str, str]]:
    base = c.revisions
    return {
        sha256(encode(state.returned[event.attempt])): (
            {lane: fact.revision for lane, fact in binding.targets}
            if (binding := state.card_bindings.get(event.lane)) is not None
            else base
        )
        for event in state.events
        if event.action == "qualified"
    }


def selected(path: Path) -> bytes:
    return read_local(path.parent.resolve(strict=True), path.name)


def validate_submission(
    c: app.Campaign, state: Snapshot, card: Card, submission: bytes
) -> None:
    """Check proposed return bytes without a verdict or a journal write."""
    frozen, introduction = _card_context(c, card, state.card_bindings)
    result = decode(submission)
    attempt = token(result["attempt"])
    event = Event(
        f"{attempt}/retained",
        card.id,
        frozen.revisions[card.obligation],
        attempt,
        "retained",
        0,
    )
    _return(result, event, card, frozen, introduction)


def _pending_card_events(
    c: app.Campaign,
    state: Snapshot,
    history: Sequence[dict[str, Any]],
    card: Card,
    submission: bytes,
    review: bytes,
) -> list[dict[str, Any]]:
    c, introduction = _card_context(c, card, state.card_bindings)
    result = decode(submission)
    verdict = decode(review)
    attempt = token(result["attempt"])
    revision = c.revisions[card.obligation]
    terminal = "qualified" if verdict["decision"] == "QUALIFIED" else "failed"
    events = {
        action: asdict(
            Event(f"{attempt}/{action}", card.id, revision, attempt, action, seconds)
        )
        for action, seconds in (
            ("reserve", card.seconds),
            ("retained", 0),
            (terminal, 0),
        )
    }
    _return(result, Event(**events["retained"]), card, c, introduction)
    _review(verdict, result, card, c)
    events["retained"]["return"] = result
    events[terminal]["review"] = verdict
    pending = []
    for action, entry in events.items():
        prior = next(
            (
                row
                for row in history
                if row.get("attempt") == attempt and row.get("action") == action
            ),
            None,
        )
        if prior is not None:
            if encode(prior) != encode({**entry, "event_id": prior["event_id"]}):
                raise ValueError(
                    "existing attempt phase has different selected content"
                )
        else:
            pending.append(entry)
    return pending


def preflight(
    c: app.Campaign,
    state: Snapshot,
    inputs: Iterable[tuple[Card, bytes, bytes]],
) -> None:
    """Validate the entire selected batch against a read-only journal snapshot."""
    history = list(state.records)
    for card, submission, review in inputs:
        try:
            history.extend(
                _pending_card_events(c, state, history, card, submission, review)
            )
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"round {card.round}, card {card.id}: {exc}") from exc
    # Replay catches conflicts across cards, including their combined budget.
    validate_history(c, history)


def complete_card(
    c: app.Campaign,
    path: Path,
    card: Card,
    submission: bytes,
    review: bytes,
) -> Snapshot:
    state = journal(c, path)
    for entry in _pending_card_events(
        c, state, state.records, card, submission, review
    ):
        # Each phase validates against the live journal inside its transaction.
        state = journal(c, path, entry)
    return state


def check_card(
    c: app.Campaign,
    path: Path,
    card: Card,
    result: dict[str, Any],
    review: dict[str, Any],
) -> None:
    state = journal(c, path)
    attempt = result["attempt"]
    expected = "qualified" if review["decision"] == "QUALIFIED" else "failed"
    if encode(state.returned.get(attempt)) != encode(result) or not any(
        event.get("lane") == card.id
        and event["attempt"] == attempt
        and event["action"] == expected
        and encode(event["review"]) == encode(review)
        for event in state.records
    ):
        raise ValueError("cached card does not match the selected journal")


def verify_source(c: app.Campaign) -> None:
    assert c.research is not None
    source = c.research["source"]
    for path, length, expected in c.members:
        if path == source["member"]:
            checked_member(c.root, path, length, expected)
            return
    raise ValueError("source lock has no selected member")


def reassess(
    c: app.Campaign, state: Snapshot, admitted: frozenset[str], proposal: object
) -> dict[str, Any]:
    """Assess consequences of replacing hypotheses in a fixture without altering history."""
    qualified = qualified_returns(state)
    return_revisions = refutation_revisions(c, state)
    c = state.with_reviewed_routes(c)
    change = record(proposal, "campaign_sha256", "revisions")
    if change["campaign_sha256"] != c.identity or not isinstance(
        change["revisions"], dict
    ):
        raise ValueError("select a revision fixture for this campaign")
    revisions = {
        token(key): digest(value) for key, value in change["revisions"].items()
    }
    if not revisions or not revisions.keys() <= {fact.claim for _, fact in c.targets}:
        raise ValueError("fixture must replace exact claims in the campaign")
    targets = tuple(
        (lane, replace(fact, revision=revisions.get(fact.claim, fact.revision)))
        for lane, fact in c.targets
    )
    before = {fact.claim: (fact.revision, fact.scope) for _, fact in c.targets}
    after = {fact.claim: (fact.revision, fact.scope) for _, fact in targets}
    affected = {fact.claim for fact in affected_revisions(before, after, c.routes)}
    original = app.assessment(c, admitted, reviewed=state.reviewed)
    app.research_dispositions(c, original, qualified, return_revisions)
    revised_campaign = replace(c, targets=targets)
    revised = app.assessment(revised_campaign, admitted, reviewed=state.reviewed)
    app.research_dispositions(revised_campaign, revised, qualified, return_revisions)
    return {
        "schema": "snakemath/reassessment-v1",
        "campaign_sha256": c.identity,
        "revisions": revisions,
        "affected": sorted(affected | revisions.keys()),
        "reopened": [
            old["lane"]
            for old, new in zip(original["claims"], revised["claims"], strict=True)
            if old["grounded"] and not new["grounded"]
        ],
        "removed_derivations": sorted(
            set(original["supported"]) - set(revised["supported"])
        ),
        "surviving_derivations": revised["supported"],
    }
