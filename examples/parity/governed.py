"""Prepare a governed variant of the finite parity example in a new directory."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(destination: Path) -> None:
    destination.mkdir()
    authority = destination / "authority"
    authority.mkdir()
    source = destination / "source"
    source.mkdir()
    statement = b"Exactly two integers in [0, 3] are even."
    (source / "statement.txt").write_bytes(statement)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=source, text=True).strip()

    git("init", "--quiet")
    git("add", "statement.txt")
    git(
        "-c",
        "user.name=SnakeMath Example",
        "-c",
        "user.email=example@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "-m",
        "Select the parity question",
    )
    example = Path(__file__).resolve().parent
    campaign = json.loads((example / "Mathfile.yaml").read_bytes())
    (destination / "evidence.json").write_bytes(
        (example / "evidence.json").read_bytes()
    )
    campaign["schema"] = "snakemath/campaign-v2"
    campaign["members"]["source/statement.txt"] = {
        "bytes": len(statement),
        "sha256": digest(statement),
    }
    campaign["research"] = {
        "source": {
            "owner": "example/parity",
            "commit": git("rev-parse", "HEAD"),
            "path": "statement.txt",
            "member": "source/statement.txt",
            "sha256": digest(statement),
        },
        "allocation": {
            "id": "parity",
            "authority_sha256": digest(str(authority).encode()),
        },
        "cards": [
            {
                "id": "enumerate",
                "round": "first",
                "obligation": "parity",
                "gap": "coverage",
                "route": "finite enumeration",
                "representation": "integer interval",
                "preservation": "exact endpoints",
                "method": "test divisibility by two",
                "inputs": [digest(statement)],
                "conclusions": ["parity"],
                "adverse": "change an endpoint",
                "stop": "every index classified",
                "reentry": "a revised interval",
                "return_contract": "the even integers",
                "seconds": 10,
                "parent": None,
            }
        ],
    }
    (destination / "Mathfile.yaml").write_text(json.dumps(campaign, indent=2) + "\n")
    subprocess.run(
        [
            "snakemath",
            "--authority",
            "authority",
            "status",
            "--checkpoint-out",
            "before.json",
        ],
        cwd=destination,
        stdout=subprocess.DEVNULL,
        check=True,
    )
    checkpoint = (destination / "before.json").read_bytes()
    proposal = {
        "schema": "snakemath/claim-revision-v1",
        "campaign_sha256": json.loads(checkpoint)["campaign_sha256"],
        "checkpoint_sha256": digest(checkpoint),
        "replacements": [
            {
                "claim": "example/parity",
                "previous_revision": digest(statement),
                "scope": "finite",
                "statement": "Exactly three integers in [0, 4] are even.",
            }
        ],
        "cards": [],
    }
    (destination / "proposal.json").write_text(json.dumps(proposal, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    prepare(parser.parse_args().new_directory.resolve())
