"""Qualify a SnakeMath distribution in an external consumer directory."""

import argparse
import json
import os
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "parity"


def cli(directory: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-m", "snakemath.cli", *argv],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )


def result(directory: Path, *argv: str) -> dict[str, object]:
    process = cli(directory, *argv)
    if process.returncode:
        raise RuntimeError(process.stderr)
    value = json.loads(process.stdout)
    if not isinstance(value, dict):
        raise RuntimeError("unexpected CLI output")
    return value


def smoke(target: Path) -> None:
    if target.is_relative_to(EXAMPLE.parents[1]):
        raise ValueError("choose a new directory outside the checkout")
    target.mkdir()
    parity = target / "finite"
    copytree(EXAMPLE, parity)
    options = ("--admissions", "admissions.json")
    run = result(parity, "run", *options)
    if run["state"] != "VERIFIED":
        raise RuntimeError(f"workflow did not complete: {run}")
    output = Path(str(run["directory"]))
    assessment = json.loads((output / "assessment.json").read_bytes())
    if assessment["claims"] != [{"lane": "parity", "grounded": True}]:
        raise RuntimeError(f"the selected finite claim did not ground: {assessment}")
    packet = output / "research.zip"
    result(parity, "packet", "verify", str(packet), *options)

    tampered = parity / "tampered.zip"
    with (
        ZipFile(packet) as original,
        ZipFile(tampered, "w", ZIP_DEFLATED) as modified,
    ):
        original.getinfo("evidence.json")
        for member in original.infolist():
            data = original.read(member)
            if member.filename == "evidence.json":
                data += b" "
            modified.writestr(member, data)
    rejected = cli(parity, "packet", "verify", str(tampered), *options)
    if rejected.returncode == 0 or "differ" not in rejected.stderr:
        raise RuntimeError("modified evidence was not rejected")

    governed = target / "governed"
    executable_dir = str(Path(sys.executable).parent)
    subprocess.run(
        [sys.executable, "-I", str(EXAMPLE / "governed.py"), str(governed)],
        cwd=target,
        env={**os.environ, "PATH": executable_dir + os.pathsep + os.environ["PATH"]},
        check=True,
    )
    result(governed, "packet", "export", "earlier.zip", "--checkpoint", "before.json")
    result(
        governed, "--authority", "authority", "revise", "--proposal", "proposal.json"
    )
    result(
        governed, "--authority", "authority", "status", "--checkpoint-out", "after.json"
    )
    result(governed, "packet", "verify", "earlier.zip", "--checkpoint", "before.json")
    rejected = cli(
        governed, "packet", "verify", "earlier.zip", "--checkpoint", "after.json"
    )
    if rejected.returncode == 0 or "differ" not in rejected.stderr:
        raise RuntimeError("an earlier packet verified against the revised checkpoint")
    current = result(governed, "assess", "--checkpoint", "after.json")
    if current["claims"] != [
        {"lane": "parity", "grounded": False, "disposition": "OPEN", "refutations": []}
    ]:
        raise RuntimeError(f"replacement should be open: {current}")
    result(governed, "packet", "export", "revised.zip", "--checkpoint", "after.json")
    result(governed, "packet", "verify", "revised.zip", "--checkpoint", "after.json")
    print(
        "Installed workflow, tamper rejection, and governed checkpoint replay passed."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    smoke(parser.parse_args().new_directory.resolve())
