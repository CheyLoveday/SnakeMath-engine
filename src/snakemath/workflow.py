"""Locate installed workflows and invoke Snakemake in the tool's own environment."""

from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from dataclasses import asdict
from typing import Any

from . import application as app
from . import rounds
from .core.wire import decode, encode, sha256
from .packet import publish_new, read_local

FLOWS = {
    "campaign": (
        "Plan, assess and package a project Mathfile",
        "snakemath run",
        ("plan.json", "assessment.json", "research.zip"),
    ),
    "round": (
        "Apply reviewed cards in a governed round and triage adaptive findings",
        "snakemath --authority AUTHORITY run --round ROUND --submissions RETURNS --reviews REVIEWS",
        ("{card}.receipt",),
    ),
}
SNAKEMAKE_VERSION = "9.20.0"
ENGINE_COMMAND = (sys.executable, "-I", "-m", "snakemake")


def snakefile(name: str) -> Path:
    return Path(__file__).with_name("workflows") / (name + ".smk")


def catalogue() -> dict[str, Any]:
    return {
        "schema": "snakemath/workflows-v1",
        "workflows": [
            {
                "name": name,
                "description": description,
                "command": command,
                "snakefile": str(snakefile(name)),
                "outputs": outputs,
            }
            for name, (description, command, outputs) in FLOWS.items()
        ],
    }


def _engine_version() -> str | None:
    try:
        return version("snakemake")
    except PackageNotFoundError:
        return None


def _engine_error(installed: str | None) -> str:
    return (
        f"Snakemake {SNAKEMAKE_VERSION} is required (found {installed or 'missing'}); "
        "install SnakeMath with the workflow extra"
    )


def _require_engine() -> None:
    installed = _engine_version()
    if installed != SNAKEMAKE_VERSION:
        raise ValueError(_engine_error(installed))


def _environment() -> dict[str, str]:
    env = {
        key: os.environ[key]
        for key in ("HOME", "TMPDIR", "LANG", "LC_ALL")
        if key in os.environ
    }
    # Snakemake launches Python again for individual jobs. Exclude consumer imports.
    env.update(
        {
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.defpath,
            "PYTHONSAFEPATH": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return env


def readiness() -> dict[str, Any]:
    """Probe the selected interpreter without opening a Mathfile or journal."""
    installed = _engine_version()
    if installed != SNAKEMAKE_VERSION:
        error: str | None = _engine_error(installed)
    else:
        error = None
        try:
            process = subprocess.run(
                [*ENGINE_COMMAND, "--version"],
                env=_environment(),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if process.returncode:
                error = (
                    process.stderr.strip() or f"Snakemake exited {process.returncode}"
                )
            elif process.stdout.strip() != installed:
                error = "The Snakemake command reported a different version"
        except subprocess.TimeoutExpired:
            error = "Snakemake --version did not complete within 10 seconds"
        except (OSError, UnicodeError) as exc:
            error = str(exc)
    return {
        "schema": "snakemath/workflow-readiness-v1",
        "ready": error is None,
        "python": sys.executable,
        "snakemake_required": SNAKEMAKE_VERSION,
        "snakemake_installed": installed,
        "error": error,
    }


def _inspect_metadata(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Snakemake metadata must stay inside the selected directory")
    for entry in path.iterdir():
        metadata = entry.lstat()
        if stat.S_ISDIR(metadata.st_mode):
            _inspect_metadata(entry)
        elif not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise ValueError(f"expected unaliased local Snakemake metadata: {entry}")


def _execute(
    name: str,
    workspace: Path,
    config: dict[str, Any],
    dry_run: bool,
    payloads: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    _require_engine()
    if workspace.is_symlink():
        raise ValueError("the selected workflow directory must not be a symbolic link")
    metadata = workspace / ".snakemake"
    if metadata.exists() or metadata.is_symlink():
        _inspect_metadata(metadata)
    output_names = (
        tuple(f"{card}.receipt" for card in config["cards"])
        if name == "round"
        else FLOWS[name][2]
    )
    candidates = [workspace / output for output in output_names]
    if name == "round" and config["adaptive"] and workspace.exists():
        candidates.extend(
            entry
            for entry in workspace.iterdir()
            if entry.name == "followups.json"
            or re.fullmatch(r"triage-child-[0-9a-f]{64}\.json", entry.name)
        )
    for path in candidates:
        if path.exists() or path.is_symlink():
            entry = path.lstat()
            if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                raise ValueError(
                    "workflow outputs must stay inside the selected directory"
                )
    with tempfile.TemporaryDirectory(prefix="snakemath-flow-") as temp:
        working = workspace
        if dry_run and not workspace.exists():
            working = Path(temp)
        else:
            workspace.mkdir(parents=True, exist_ok=True)
        if payloads is not None:
            inputs = Path(temp) / "inputs"
            inputs.mkdir()
            for filename, raw in payloads.items():
                (inputs / filename).write_bytes(raw)
            config = {
                **config,
                "inputs": str(inputs),
                "hashes": output_hashes(payloads),
            }
        configfile = Path(temp) / "selection.json"
        configfile.write_bytes(encode(config))
        command = [
            *ENGINE_COMMAND,
            "--snakefile",
            str(snakefile(name)),
            "--directory",
            str(working),
            "--configfile",
            str(configfile),
            "--profile",
            "none",
            "--workflow-profile",
            "none",
            "--executor",
            "local",
            "--cores",
            "1",
            "--scheduler",
            "greedy",
            "--retries",
            "0",
            "--runtime-source-cache-path",
            str(Path(temp) / "cache"),
        ]
        if dry_run:
            command.append("--dry-run")
        result = subprocess.run(
            command, cwd=working, env=_environment(), stdout=sys.stderr
        )
    if result.returncode:
        raise ValueError(f"Snakemake exited {result.returncode} in {workspace}")
    return {
        "schema": "snakemath/workflow-run-v1",
        "workflow": name,
        "state": "DRY_RUN" if dry_run else "VERIFIED",
        "directory": str(workspace),
        "outputs": {}
        if dry_run
        else {path: sha256(read_local(workspace, path)) for path in output_names},
    }


def campaign_selection(c: app.Campaign, admitted: frozenset[str]) -> str:
    return sha256(encode(output_hashes(app.research_outputs(c, admitted))))


def output_hashes(payloads: dict[str, bytes]) -> dict[str, str]:
    return {name: sha256(raw) for name, raw in payloads.items()}


def campaign_run(
    mathfile: Path,
    directory: Path | None,
    admissions: Path | None,
    dry_run: bool,
    *,
    authority: Path | None = None,
    round_id: str | None = None,
    submissions: Path | None = None,
    reviews: Path | None = None,
    advance: bool = False,
) -> dict[str, Any]:
    c = app.load_campaign(mathfile)
    admitted = app.policy(c, admissions)
    root = directory
    if root is None:
        root = c.root / "work" / "snakemath"
        if root.parent.is_symlink() or root.is_symlink():
            raise ValueError(
                "default workflow outputs must stay inside the project; select an external results root with --directory"
            )
    _require_engine()
    path = rounds.authority_path(c, authority)
    if round_id is not None or advance:
        if c.research is None or submissions is None or reviews is None:
            raise ValueError(
                "research rounds require a governed campaign, --submissions and --reviews"
            )
        if advance and rounds.adaptive_policy(c) is None:
            raise ValueError("--advance requires an adaptive campaign policy")
        rounds.verify_source(c)
        state = rounds.journal(c, path)
        if round_id is not None:
            specs = tuple(
                card
                for card in rounds.selected_cards(c, state)
                if card.round == round_id
            )
            if not specs:
                raise ValueError("unknown research round")
            result = _apply_round(
                c, path, state, root, specs, submissions, reviews, dry_run
            )
            if dry_run:
                return result
        if advance:
            while True:
                state = rounds.journal(c, path)
                card = _next_reviewed_card(c, state, submissions, reviews)
                if card is None:
                    break
                result = _apply_round(
                    c, path, state, root, (card,), submissions, reviews, dry_run
                )
                if dry_run:
                    return result
                if len(rounds.journal(c, path).events) == len(state.events):
                    raise ValueError(
                        "adaptive round did not advance its selected journal"
                    )
    elif submissions is not None or reviews is not None:
        raise ValueError("--submissions and --reviews require --round or --advance")
    if c.research is None:
        events = app.journal(c, path)
        payloads = app.research_outputs(c, admitted, events)
        checkpoint = app.frozen_checkpoint(c, [asdict(event) for event in events])
        active = c
    else:
        state = rounds.journal(c, path)
        payloads = rounds.outputs(c, admitted, state)
        checkpoint = rounds.checkpoint(c, state)
        active = state.with_reviewed_routes(c)
    computed = output_hashes(payloads)
    workspace = root.resolve() / sha256(encode(computed))
    result = _execute("campaign", workspace, {}, dry_run, payloads)
    if not dry_run:
        checkpoint_path = workspace / "packet-checkpoint.json"
        admissions_path = workspace / "packet-admissions.json"
        publish_new(checkpoint_path, encode(checkpoint))
        publish_new(admissions_path, encode(app.admission_record(c, admitted)))
        result["selection"] = app.packet_receipt(
            active,
            payloads["assessment.json"],
            workspace / "research.zip",
            admitted,
            checkpoint,
            checkpoint_path=checkpoint_path,
            admissions_path=admissions_path,
        )
    return result


def _apply_round(
    c: app.Campaign,
    journal: Path,
    state: rounds.Snapshot,
    root: Path,
    specs: tuple[rounds.Card, ...],
    submissions: Path,
    reviews: Path,
    dry_run: bool,
) -> dict[str, Any]:
    payloads = {
        f"{card.id}.{label}.json": rounds.selected(base / f"{card.id}.json")
        for card in specs
        for label, base in (("return", submissions), ("review", reviews))
    }
    rounds.preflight(
        c,
        state,
        (
            (
                card,
                payloads[f"{card.id}.return.json"],
                payloads[f"{card.id}.review.json"],
            )
            for card in specs
        ),
    )
    stage = sha256(
        encode(
            {
                "campaign": c.identity,
                "round": specs[0].round,
                **output_hashes(payloads),
            }
        )
    )
    return _execute(
        "round",
        root.resolve() / stage,
        {
            "mathfile": str(c.root / c.mathfile),
            "authority": str(journal.parent),
            "campaign": c.identity,
            "cards": [card.id for card in specs],
            "adaptive": rounds.adaptive_policy(c) is not None,
        },
        dry_run,
        payloads,
    )


def _next_reviewed_card(
    c: app.Campaign,
    state: rounds.Snapshot,
    submissions: Path,
    reviews: Path,
) -> rounds.Card | None:
    preview = rounds.planned(c, state)
    stops = {card["id"]: card["stop_reason"] for card in preview["cards"]}
    attempts = {attempt["identity"]: attempt for attempt in preview["attempts"]}
    for proposal in state.proposals:
        card = proposal.card
        stop = stops[card.id]
        if stop not in (None, "RECOVER_OR_FINISH_EXISTING_ATTEMPT"):
            continue
        files = (submissions / f"{card.id}.json", reviews / f"{card.id}.json")
        if not all(path.exists() or path.is_symlink() for path in files):
            continue
        selected = decode(rounds.selected(files[0]))
        attempt = attempts.get(selected["attempt"])
        if attempt is None and stop is None:
            return card
        if (
            attempt is not None
            and attempt["lane"] == card.id
            and attempt["state"] in ("reserve", "unknown", "retained")
        ):
            return card
    return None


def staged_input(config: dict[str, Any], name: str) -> bytes:
    raw = read_local(Path(config["inputs"]), name)
    if sha256(raw) != config["hashes"][name]:
        raise ValueError("frozen workflow input differs from its selected hash")
    return raw


def _round_state(config: dict[str, Any]) -> tuple[app.Campaign, Path, rounds.Snapshot]:
    c = app.load_campaign(Path(config["mathfile"]))
    if c.identity != config["campaign"]:
        raise ValueError("campaign changed after round planning")
    rounds.verify_source(c)
    path = rounds.authority_path(c, Path(config["authority"]))
    return c, path, rounds.journal(c, path)


def round_followups(config: dict[str, Any]) -> dict[str, Any]:
    _, _, state = _round_state(config)
    origins = {
        label: sha256(encode(decode(staged_input(config, f"{label}.return.json"))))
        for label in config["cards"]
    }
    return {
        proposal.card.id: asdict(proposal)
        for proposal in state.proposals
        if origins.get(proposal.card.parent) == proposal.return_sha256
    }


def finish_round_card(
    config: dict[str, Any], card_id: str, *, apply: bool = True
) -> str:
    c, path, state = _round_state(config)
    card = next(card for card in rounds.selected_cards(c, state) if card.id == card_id)
    payload = staged_input(config, f"{card_id}.return.json")
    review = staged_input(config, f"{card_id}.review.json")
    result = decode(payload)
    attempt = str(result["attempt"])
    if apply:
        rounds.complete_card(c, path, card, payload, review)
    else:
        rounds.check_card(c, path, card, result, decode(review))
    return attempt
