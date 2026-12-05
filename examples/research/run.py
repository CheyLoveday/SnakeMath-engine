"""Run a public valuation campaign using the installed SnakeMath CLI."""

import argparse
import hashlib
import json
import subprocess
from time import perf_counter_ns
from pathlib import Path


def wire(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def valuation(n):
    value = n * n - 1
    return (value & -value).bit_length() - 1


def check_valuation(n, k):
    value = n * n - 1
    return value % (2**k) == 0 and value % (2 ** (k + 1)) != 0


def run(root):
    root.mkdir()
    for name in ("source", "authority", "returns", "reviews"):
        (root / name).mkdir()

    def save(name, value):
        (root / name).write_bytes(wire(value))

    def cli(*args):
        command = ["snakemath", "--authority", str(root / "authority"), *map(str, args)]
        return json.loads(subprocess.check_output(command, cwd=root))

    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=root / "source", text=True
        ).strip()

    statements = {
        "seed": "For n in {3,5}, v2(n^2-1)=3.",
        "dependent": "At n=5, v2(5^2-1)=3.",
        "independent": "At n=3, v2(3^2-1)=3.",
        "exact": "For every odd n >= 3, v2(n^2-1)=3.",
        "uniform": "For every odd n >= 3, v2(n^2-1)>=3.",
    }
    source = wire(statements)
    source_hash = sha(source)
    (root / "source" / "statements.json").write_bytes(source)
    git("init", "-q")
    git("add", "statements.json")
    git(
        "-c",
        "user.name=SnakeMath Example",
        "-c",
        "user.email=example@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "Select valuation statements",
    )
    facts = {
        lane: {
            "claim": f"valuation/{lane}",
            "revision": sha(statement.encode()),
            "scope": "universal" if lane in ("exact", "uniform") else "finite",
        }
        for lane, statement in statements.items()
    }
    evidence = wire({3: 3, 5: 3}).decode()
    independent_evidence = wire({"n": 3, "divisor": 8, "quotient": 1}).decode()
    seed = {**facts["seed"], "witness": None}
    derivations = [
        {
            "conclusion": {**facts[lane], "witness": None},
            "premises": premises,
            "joins": [],
            "kind": "finite_check",
            "evidence": sha(text.encode()),
        }
        for lane, premises, text in [
            ("seed", [], evidence),
            ("dependent", [seed], evidence),
            ("independent", [seed], evidence),
            ("independent", [], independent_evidence),
        ]
    ]
    identities = [
        sha(wire({"type": "snakemath/derivation-v1", **row})) for row in derivations
    ]

    def card(identifier, obligation, method, conclusions):
        return {
            "id": identifier,
            "round": "first",
            "obligation": obligation,
            "gap": "coverage",
            "route": identifier,
            "representation": "exact integer valuations",
            "preservation": "Keep exact n and v2(n^2-1).",
            "method": method,
            "inputs": [source_hash],
            "conclusions": conclusions,
            "adverse": "Check n=7.",
            "stop": "Complete selected finite work.",
            "reentry": "Select an unchecked case.",
            "return_contract": "Exact arithmetic, guards, remaining domain.",
            "seconds": 10,
            "parent": None,
        }

    cards = [
        card(
            "seed-enumeration",
            "seed",
            "Count low zero bits.",
            ["seed", "dependent", "independent"],
        ),
        card(
            "direct-division",
            "independent",
            "Divide exactly by powers of two.",
            ["independent"],
        ),
        card(
            "overclaim",
            "exact",
            "Try the sampled pattern as a general claim.",
            ["exact"],
        ),
    ]
    campaign = {
        "schema": "snakemath/campaign-v2",
        "campaign": "worked-valuation",
        "claims": [{"lane": lane, **fact} for lane, fact in facts.items()],
        "derivations": derivations,
        "budget": {
            "per_lane": 1,
            "total_attempts": 4,
            "seconds_per_attempt": 10,
            "total_seconds": 40,
        },
        "members": {
            "source/statements.json": {"bytes": len(source), "sha256": source_hash}
        },
        "research": {
            "source": {
                "owner": "example/valuation",
                "commit": git("rev-parse", "HEAD"),
                "path": "statements.json",
                "member": "source/statements.json",
                "sha256": source_hash,
            },
            "allocation": {
                "id": "worked-valuation",
                "authority_sha256": sha(str(root / "authority").encode()),
            },
            "cards": cards,
            "adaptive": {
                "max_depth": 1,
                "seconds_per_child": 10,
                "triggers": ["insufficient_coverage"],
            },
        },
    }
    save("Mathfile.yaml", campaign)
    plan = cli("plan")
    identity = plan["campaign_sha256"]
    save(
        "admissions.json",
        {
            "schema": "snakemath/admissions-v1",
            "campaign_sha256": identity,
            "admitted": identities,
        },
    )

    def reserve(selected):
        event = {
            "event_id": "reserve-" + selected["id"],
            "lane": selected["id"],
            "revision": selected["claim_revision"],
            "attempt": selected["id"],
            "action": "reserve",
            "seconds": selected["seconds"],
        }
        save(
            "reservation.json",
            {
                "schema": "snakemath/attempt-event-v2",
                "campaign_sha256": identity,
                "event": event,
            },
        )
        cli("ingest", "--event", "reservation.json")
        return perf_counter_ns()

    def submit(
        selected, started, kind, artifacts, ids, findings, *, rejected=False, **extra
    ):
        identifier = selected["id"]
        result = {
            "campaign_sha256": identity,
            "card_sha256": selected["card_sha256"],
            "attempt": identifier,
            "kind": kind,
            "scope": "selected cases only",
            "artifacts": artifacts,
            "exceptions": [],
            "residual": "Uniform lower bound remains an open campaign obligation.",
            "stop_reason": "Selected work completed.",
            "observed": {
                "wall_ms": (perf_counter_ns() - started) // 1_000_000,
                "native_assurance": "NOT_RUN",
            },
            **extra,
        }
        save(f"returns/{identifier}.json", result)
        save(
            f"reviews/{identifier}.json",
            {
                "return_sha256": sha(wire(result)),
                "decision": "REJECTED" if rejected else "QUALIFIED",
                "basis": "INDEPENDENT_CHECK",
                "reviewer": "example arithmetic oracle",
                "findings": findings,
                "derivations": ids,
            },
        )

    first, direct, overclaim = plan["cards"]
    first_started = reserve(first)
    samples = {n: valuation(n) for n in (3, 5)}
    if wire(samples).decode() != evidence or any(
        not check_valuation(n, k) for n, k in samples.items()
    ):
        raise ValueError("seed arithmetic changed")
    submit(
        first,
        first_started,
        "finite_result",
        {"seed.json": evidence},
        identities[:3],
        "Independent modular divisibility checked both values.",
        obligations=[
            {
                "kind": "insufficient_coverage",
                "claim": "exact",
                "detail": "Check beyond n=5.",
            }
        ],
    )
    direct_started = reserve(direct)
    if not check_valuation(3, 3):
        raise ValueError("direct division oracle failed")
    submit(
        direct,
        direct_started,
        "finite_result",
        {"direct.json": independent_evidence},
        identities[3:],
        "8 divides 8 and 16 does not.",
    )
    overclaim_started = reserve(overclaim)
    submit(
        overclaim,
        overclaim_started,
        "proof_candidate",
        {"draft.txt": "Only 3 and 5 were checked."},
        [],
        "The argument omits n>=7.",
        rejected=True,
    )
    workflow = (
        "--submissions",
        "returns",
        "--reviews",
        "reviews",
        "--admissions",
        "admissions.json",
    )
    cli("run", "--round", "first", *workflow)
    plan = cli("plan")
    [followup] = plan["followups"]
    child = next(row for row in plan["cards"] if row["id"] == followup["card"]["id"])
    child_started = reserve(child)
    if valuation(7) != 4 or not check_valuation(7, 4):
        raise ValueError("the falsifier is incorrect")
    submit(
        child,
        child_started,
        "counterexample",
        {"valuation.json": wire({"n": 7, "v2": 4}).decode()},
        [],
        "7 is odd and >=3. 48 is divisible by 16 but not by 32.",
        exceptions=[
            {
                "kind": "target_counterexample",
                "claim": "exact",
                "witness": "n=7",
                "source_guards": "7 is odd and >=3",
                "mechanism": "v2(48)=4",
            }
        ],
        custom_findings=[
            {
                "kind": "example/consecutive-factors",
                "claim": "uniform",
                "detail": "Study (n-1)(n+1) as two consecutive even factors.",
            }
        ],
    )
    cli("run", "--advance", *workflow)

    checkpoint = cli("status", "--checkpoint-out", "before.json")
    selection = ("--admissions", "admissions.json")
    old = cli("frontier", "--target", "valuation/dependent", *selection)
    if old["disposition"] != "GROUNDED":
        raise ValueError("the dependent route did not close")
    cli("packet", "export", "before.zip", "--checkpoint", "before.json", *selection)
    save(
        "revision.json",
        {
            "schema": "snakemath/claim-revision-v1",
            "campaign_sha256": identity,
            "checkpoint_sha256": checkpoint["checkpoint_sha256"],
            "replacements": [
                {
                    "claim": facts["seed"]["claim"],
                    "previous_revision": facts["seed"]["revision"],
                    "scope": "finite",
                    "statement": "For n in {3,5,11,13}, v2(n^2-1)=3.",
                }
            ],
            "cards": [],
        },
    )
    cli("revise", "--proposal", "revision.json")
    cli("status", "--checkpoint-out", "after.json")
    final = cli("frontier", "--target", "valuation/dependent", *selection)
    expected = {
        "seed": "OPEN",
        "dependent": "OPEN",
        "independent": "GROUNDED",
        "exact": "REFUTED",
        "uniform": "OPEN",
    }
    if {row["lane"]: row["disposition"] for row in final["claims"]} != expected:
        raise ValueError("unexpected final claim dispositions")
    save("frontier.json", final)
    cli("packet", "verify", "before.zip", "--checkpoint", "before.json", *selection)
    cli("packet", "export", "after.zip", "--checkpoint", "after.json", *selection)
    result = cli(
        "packet", "verify", "after.zip", "--checkpoint", "after.json", *selection
    )
    print(
        json.dumps(
            {"dispositions": expected, "packet": result, "native_assurance": "NOT_RUN"}
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    run(parser.parse_args().new_directory.resolve())
