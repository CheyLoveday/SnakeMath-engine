"""Publish the plan, assessment and ZIP from one frozen application selection."""

from pathlib import Path

from snakemath.packet import publish_new, read_local
from snakemath.workflow import staged_input

localrules: all, plan, assess, packet

rule all:
    input:
        "plan.json", "assessment.json", "research.zip"
    run:
        for name in input:
            if read_local(Path.cwd(), name) != staged_input(config, name):
                raise ValueError(f"cached {name} differs from the selected campaign")

rule plan:
    output:
        "plan.json"
    run:
        publish_new(Path(output[0]), staged_input(config, output[0]))

rule assess:
    input:
        "plan.json"
    output:
        "assessment.json"
    run:
        if read_local(Path.cwd(), input[0]) != staged_input(config, input[0]):
            raise ValueError("cached plan differs from the selected campaign")
        publish_new(Path(output[0]), staged_input(config, output[0]))

rule packet:
    input:
        "plan.json", "assessment.json"
    output:
        "research.zip"
    run:
        for name in input:
            if read_local(Path.cwd(), name) != staged_input(config, name):
                raise ValueError(f"cached {name} differs from the selected campaign")
        publish_new(Path(output[0]), staged_input(config, output[0]))
