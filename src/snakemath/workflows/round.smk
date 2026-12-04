"""Read reviewed returns and expand the frontier with a Snakemake checkpoint."""

import re
from pathlib import Path

from snakemath.core.wire import decode, encode
from snakemath.packet import publish_new, read_local
from snakemath.workflow import finish_round_card, round_followups

CARDS = config["cards"]
RECEIPTS = expand("{card}.receipt", card=CARDS)
PREVIOUS = dict(zip(CARDS[1:], CARDS[:-1], strict=True))


def predecessor(wildcards):
    previous = PREVIOUS.get(wildcards.card)
    return [f"{previous}.receipt"] if previous is not None else []


def followup_outputs(wildcards):
    if not config.get("adaptive"):
        return []
    manifest = checkpoints.inspect_frontier.get().output[0]
    proposals = decode(read_local(Path.cwd(), str(manifest)))
    if any(re.fullmatch(r"child-[0-9a-f]{64}", key) is None for key in proposals):
        raise ValueError("invalid follow-up identity in checkpoint")
    return [str(manifest), *expand("triage-{child}.json", child=sorted(proposals))]


localrules: all, card, inspect_frontier, triage_followup

rule all:
    input:
        receipts=RECEIPTS,
        followups=followup_outputs
    run:
        for card_id, name in zip(CARDS, input.receipts, strict=True):
            outcome = finish_round_card(config, card_id, apply=False)
            if read_local(Path.cwd(), name) != outcome.encode():
                raise ValueError(f"cached receipt differs for {card_id}")
        if config.get("adaptive"):
            actual = round_followups(config)
            if read_local(Path.cwd(), "followups.json") != encode(actual):
                raise ValueError("cached frontier differs from its reviewed returns")
            for child, proposal in actual.items():
                if read_local(Path.cwd(), f"triage-{child}.json") != encode(proposal):
                    raise ValueError(f"cached triage differs for {child}")

rule card:
    input:
        predecessor
    output:
        "{card}.receipt"
    run:
        outcome = finish_round_card(config, wildcards.card)
        publish_new(Path(output[0]), outcome.encode())

checkpoint inspect_frontier:
    input:
        RECEIPTS
    output:
        "followups.json"
    run:
        publish_new(Path(output[0]), encode(round_followups(config)))

rule triage_followup:
    input:
        "followups.json"
    output:
        "triage-{child,child-[0-9a-f]+}.json"
    run:
        proposed = decode(read_local(Path.cwd(), input[0]))[wildcards.child]
        if encode(proposed) != encode(round_followups(config)[wildcards.child]):
            raise ValueError("follow-up differs from its qualified source return")
        publish_new(Path(output[0]), encode(proposed))
