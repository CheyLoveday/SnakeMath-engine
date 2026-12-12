"""Command-line entry point for offline campaign work."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Sequence

import yaml

from . import application as app
from . import frontier
from . import journal
from . import rounds
from . import work, workflow
from .core.wire import decode, encode, record, sha256
from .packet import publish_new, read_local


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="snakemath",
        description="Plan and assess bounded Snakemake research campaigns.",
    )
    try:
        release = version("snakemath")
    except PackageNotFoundError:
        release = "source checkout"
    parser.add_argument("--version", action="version", version=f"%(prog)s {release}")
    parser.add_argument(
        "--mathfile",
        "-m",
        type=Path,
        default=Path("Mathfile.yaml"),
        help="campaign selection (default Mathfile.yaml)",
    )
    parser.add_argument(
        "--authority", type=Path, help="selected local allocation directory"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    work.configure(
        commands.add_parser(
            "work", help="capture, prepare and review research findings"
        )
    )
    commands.add_parser(
        "workflows", help="list installed Snakemake workflows, commands and outputs"
    ).add_argument(
        "--check",
        action="store_true",
        help="check that the selected interpreter can start Snakemake before execution",
    )
    run_cmd = commands.add_parser(
        "run", help="run the installed Snakemake workflow for this project"
    )
    run_cmd.add_argument(
        "--directory",
        type=Path,
        help="results root (default work/snakemath beside the Mathfile)",
    )
    run_cmd.add_argument(
        "--admissions", type=Path, help="explicit owner-scoped route selection"
    )
    run_cmd.add_argument(
        "--dry-run", action="store_true", help="show the jobs Snakemake would run"
    )
    run_cmd.add_argument("--round", help="apply a selected manual research round")
    run_cmd.add_argument(
        "--submissions", type=Path, help="directory of per-card research returns"
    )
    run_cmd.add_argument(
        "--reviews", type=Path, help="separately selected per-card reviews"
    )
    run_cmd.add_argument(
        "--advance",
        action="store_true",
        help="run available reviewed follow-ups until the campaign must stop or wait",
    )
    commands.add_parser(
        "init", help="write a minimal offline Mathfile to the selected path"
    )
    commands.add_parser(
        "validate", help="verify campaign selection and all packet member bytes"
    )
    for cmd in ("plan", "status"):
        p = commands.add_parser(
            cmd, help="show bounded lanes and recorded operational attempts"
        )
        p.add_argument(
            "--journal", type=Path, help="read an existing local attempt journal"
        )
        p.add_argument(
            "--checkpoint-out", type=Path, help="freeze the selected journal checkpoint"
        )
    journals = commands.add_parser(
        "journal", help="snapshot or recover a governed local allocation"
    ).add_subparsers(dest="operation", required=True)
    journals.add_parser(
        "snapshot", help="publish a consistent journal snapshot"
    ).add_argument("archive", type=Path)
    for name in ("verify", "restore"):
        action = journals.add_parser(name)
        action.add_argument("archive", type=Path)
        action.add_argument(
            "--sha256", required=True, help="independently retained snapshot SHA-256"
        )
    journals.add_parser(
        "recover", help="inspect or retain original attempt returns"
    ).add_argument(
        "--submission",
        type=Path,
        action="append",
        default=[],
        help="existing producer return, repeatable",
    )
    ingest = commands.add_parser(
        "ingest",
        help="record a local attempt event under its exact campaign and revision",
    )
    ingest.add_argument("--event", type=Path, required=True)
    ingest.add_argument(
        "--journal", type=Path, help="explicit historical replay journal"
    )
    extend = commands.add_parser(
        "extend", help="append claims and cards to an exact governed checkpoint"
    )
    extend.add_argument("--proposal", type=Path, required=True)
    revise = commands.add_parser(
        "revise", help="replace claims at an exact governed checkpoint"
    )
    revise.add_argument("--proposal", type=Path, required=True)
    assess = commands.add_parser(
        "assess",
        help="evaluate grounded derivations under an independently selected policy",
    )
    assess.add_argument(
        "--admissions", type=Path, help="explicit owner-scoped route selection"
    )
    assess.add_argument("--checkpoint", type=Path)
    inspect = commands.add_parser(
        "frontier", help="inspect routes to an exact closure target"
    )
    inspect.add_argument("--target", required=True, help="owner-scoped claim ID")
    inspect.add_argument("--admissions", type=Path)
    inspect.add_argument("--checkpoint", type=Path)
    reassess = commands.add_parser(
        "reassess", help="check a proposed revision against frozen reviewed derivations"
    )
    reassess.add_argument("--revisions", required=True, type=Path)
    reassess.add_argument("--admissions", type=Path)
    reassess.add_argument("--checkpoint", type=Path)
    packet = commands.add_parser(
        "packet", help="export and verify a deterministic local research ZIP"
    ).add_subparsers(dest="operation", required=True)
    for name in ("export", "verify"):
        p = packet.add_parser(name)
        p.add_argument("archive", type=Path)
        p.add_argument("--admissions", type=Path)
        p.add_argument(
            "--checkpoint", type=Path, help="independently selected frozen checkpoint"
        )
        if name == "verify":
            p.add_argument(
                "--legacy-v1",
                action="store_true",
                help="verify a historical input-only ZIP",
            )
    return parser


def _selected_history(c: app.Campaign, args: argparse.Namespace) -> Any:
    frozen = getattr(args, "checkpoint", None)
    if c.research is not None:
        if getattr(args, "journal", None) is not None:
            raise ValueError(
                "governed campaigns use the selected authority, without a journal override"
            )
        if frozen is not None:
            return rounds.checkpoint_snapshot(c, frozen)
        return rounds.journal(c, rounds.authority_path(c, args.authority))
    if frozen is not None:
        selected = record(
            decode(rounds.selected(frozen)), "schema", "campaign_sha256", "records"
        )
        if (
            selected["schema"] != "snakemath/checkpoint-v1"
            or selected["campaign_sha256"] != c.identity
        ):
            raise ValueError("checkpoint belongs to a different campaign")
        return tuple(app.parse_event(row) for row in selected["records"])
    return app.journal(
        c, getattr(args, "journal", None) or rounds.authority_path(c, args.authority)
    )


def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "work":
        return work.run(args)
    if args.command == "workflows":
        return workflow.readiness() if args.check else workflow.catalogue()
    if args.command == "run":
        return workflow.campaign_run(
            args.mathfile,
            args.directory,
            args.admissions,
            args.dry_run,
            authority=args.authority,
            round_id=args.round,
            submissions=args.submissions,
            reviews=args.reviews,
            advance=args.advance,
        )
    if args.command == "init":
        app.init(args.mathfile)
    c = app.load_campaign(args.mathfile)
    if args.command == "journal":
        if args.operation == "snapshot":
            return journal.snapshot(c, args.authority, args.archive)
        if args.operation == "verify":
            return journal.verify(c, args.archive, args.sha256)
        if args.operation == "restore":
            return journal.restore(c, args.authority, args.archive, args.sha256)
        return journal.recover(c, args.authority, args.submission)
    if args.command in ("init", "validate"):
        members = app.selected_files(c)
        if c.research is not None:
            rounds.cards(c)
            if args.authority is not None:
                rounds.authority_path(c, args.authority)
        return {
            "schema": "snakemath/validation-v1",
            "campaign": c.name,
            "campaign_sha256": c.identity,
            "claims": len(c.targets),
            "verified_packet_members": len(members),
            "git_source": "NOT_RUN",
        }
    if args.command == "assess":
        if c.research is not None:
            rounds.verify_source(c)
        history = _selected_history(c, args)
        active = history.with_reviewed_routes(c) if c.research is not None else c
        result = app.assessment(
            active,
            app.policy(c, args.admissions),
            reviewed=history.reviewed if c.research is not None else None,
        )
        if c.research is not None:
            app.research_dispositions(
                active,
                result,
                rounds.qualified_returns(history),
                rounds.refutation_revisions(c, history),
            )
        return result
    if args.command == "frontier":
        if c.research is None:
            raise ValueError("frontier requires a governed campaign")
        rounds.verify_source(c)
        return frontier.report(
            c, _selected_history(c, args), app.policy(c, args.admissions), args.target
        )
    if args.command == "reassess":
        if c.research is None:
            raise ValueError("revision reassessment requires a governed campaign")
        return rounds.reassess(
            c,
            _selected_history(c, args),
            app.policy(c, args.admissions),
            decode(rounds.selected(args.revisions)),
        )
    if args.command == "packet":
        selection = {}
        if getattr(args, "legacy_v1", False):
            if args.admissions or args.checkpoint or c.research is not None:
                raise ValueError(
                    "historical v1 verification accepts only the original campaign"
                )
            payload = app.legacy_packet_bytes(c)
        else:
            history = _selected_history(c, args)
            admitted = app.policy(c, args.admissions)
            if c.research is not None:
                outputs = rounds.outputs(c, admitted, history)
                frozen = rounds.checkpoint(c, history)
                active = history.with_reviewed_routes(c)
            else:
                outputs = app.research_outputs(c, admitted, history)
                frozen = app.frozen_checkpoint(c, [asdict(event) for event in history])
                active = c
            payload = outputs["research.zip"]
            selection = app.packet_receipt(
                active,
                outputs["assessment.json"],
                args.archive,
                admitted,
                frozen,
                checkpoint_path=args.checkpoint,
                admissions_path=args.admissions,
            )
        if args.operation == "export":
            publish_new(args.archive, payload)
        elif (
            read_local(args.archive.parent.resolve(strict=True), args.archive.name)
            != payload
        ):
            raise ValueError(
                "archive differs from the independently selected campaign bytes"
            )
        return {
            "schema": "snakemath/packet-result-v1",
            "operation": args.operation,
            "campaign_sha256": c.identity,
            "archive_sha256": sha256(payload),
            "bytes": len(payload),
            "release": "NOT_REQUESTED",
            **({"selection": selection} if selection else {}),
        }
    if args.command in ("extend", "revise"):
        if c.research is None:
            raise ValueError("campaign changes require a governed campaign")
        load = (
            rounds.extension_event
            if args.command == "extend"
            else rounds.revision_event
        )
        entry = load(decode(rounds.selected(args.proposal)))
        history = rounds.journal(c, rounds.authority_path(c, args.authority), entry)
    elif args.command == "ingest":
        item = decode(rounds.selected(args.event))
        row = record(item, "schema", "campaign_sha256", "event")
        version = 1 if c.research is None else 2
        if (
            row["schema"] != f"snakemath/attempt-event-v{version}"
            or row["campaign_sha256"] != c.identity
        ):
            raise ValueError("event belongs to another campaign selection")
        path = rounds.authority_path(c, args.authority)
        if args.journal is not None and (
            c.research is not None or args.journal.absolute() != path
        ):
            raise ValueError("alternate journals cannot reserve campaign allocations")
        elif c.research is not None:
            if (
                not isinstance(row["event"], dict)
                or {"extension", "claim_revision"} & row["event"].keys()
            ):
                raise ValueError("use extend or revise to append a campaign change")
            rounds.verify_source(c)
            history = rounds.journal(c, path, row["event"])
        else:
            history = app.journal(c, path, app.parse_event(row["event"]))
    else:
        history = _selected_history(c, args)
    if c.research is not None:
        result = rounds.planned(c, history)
        frozen_checkpoint = rounds.checkpoint(c, history)
        event_count = len(history.records)
    else:
        result = app.plan(c, history)
        frozen_checkpoint = app.frozen_checkpoint(
            c, [asdict(event) for event in history]
        )
        event_count = len(history)
    if getattr(args, "checkpoint_out", None) is not None:
        publish_new(args.checkpoint_out, encode(frozen_checkpoint))
    if args.command in ("status", "ingest", "extend", "revise"):
        result["schema"] = f"snakemath/status-v{1 if c.research is None else 2}"
        result["recorded_events"] = event_count
        result["owner_acceptance"] = "NOT_REQUESTED"
    return result


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = run(args)
        sys.stdout.buffer.write(encode(result))
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        sqlite3.Error,
        yaml.YAMLError,
        RecursionError,
    ) as exc:
        print(f"snakemath: {exc}", file=sys.stderr)
        return 1
    return int(args.command == "workflows" and args.check and not result["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
