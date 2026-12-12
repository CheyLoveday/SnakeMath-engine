"""Make a draft governed Mathfile and work map from an authored research brief."""

import argparse
from pathlib import Path
from typing import Any

from snakemath.core.wire import array, decode, encode, record, sha256, token
from snakemath.packet import publish_new, read_local, relative_path


def prepare(brief: Path, authority: Path) -> tuple[Path, Path]:
    root = brief.parent.resolve(strict=True)
    draft = record(
        decode(read_local(root, brief.name)),
        "campaign",
        "claims",
        "budget",
        "source",
        "members",
        "cards",
    )
    authority = authority.resolve(strict=True)
    if not authority.is_dir():
        raise ValueError("select an existing local authority directory")
    claims = [
        record(row, "lane", "claim", "scope", "statement")
        for row in array(draft["claims"])
    ]
    members = {}
    for name in array(draft["members"]):
        name = relative_path(name)
        data = read_local(root, name)
        members[name] = {"bytes": len(data), "sha256": sha256(data)}
    source = draft["source"]
    if (
        source["member"] not in members
        or members[source["member"]]["sha256"] != source["sha256"]
    ):
        raise ValueError("source member differs from the independently pinned digest")
    cards = [
        {**card, "inputs": [members[name]["sha256"] for name in array(card["inputs"])]}
        for card in array(draft["cards"])
    ]
    mathfile = root / "Mathfile.yaml"
    proof_map = root / "work-map.draft.json"
    if mathfile.name in members or proof_map.name in members:
        raise ValueError("generated draft names cannot be source members")
    selection: dict[str, Any] = {
        "schema": "snakemath/campaign-v2",
        "campaign": draft["campaign"],
        "claims": [
            {
                "lane": claim["lane"],
                "claim": claim["claim"],
                "scope": claim["scope"],
                "revision": sha256(token(claim["statement"]).encode("utf-8")),
            }
            for claim in claims
        ],
        "derivations": [],
        "budget": draft["budget"],
        "members": members,
        "research": {
            "source": source,
            "allocation": {
                "id": draft["campaign"],
                "authority_sha256": sha256(str(authority).encode("utf-8")),
            },
            "cards": cards,
        },
    }
    publish_new(mathfile, encode(selection))
    publish_new(
        proof_map,
        encode({"schema": "snakemath/work-map-v1", "claims": claims, "routes": []}),
    )
    return mathfile, proof_map


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path)
    parser.add_argument("--authority", type=Path, required=True)
    args = parser.parse_args()
    try:
        for output in prepare(args.brief, args.authority):
            print(output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"kickoff: {error}\n")
