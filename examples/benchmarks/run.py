"""Qualify three exact arithmetic controls and verify their joint packet."""

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sieve(limit):
    prime = bytearray(b"\1") * (limit + 1)
    prime[:2] = b"\0\0"
    for n in range(2, math.isqrt(limit) + 1):
        if prime[n]:
            prime[n * n :: n] = b"\0" * ((limit - n * n) // n + 1)
    return sum(prime)


def linear_sieve(limit):
    composite = bytearray(limit + 1)
    primes = []
    for n in range(2, limit + 1):
        if not composite[n]:
            primes.append(n)
        for p in primes:
            if p * n > limit:
                break
            composite[p * n] = 1
            if n % p == 0:
                break
    return len(primes)


def partitions(limit):
    ways = [1] + [0] * limit
    for part in range(1, limit + 1):
        for n in range(part, limit + 1):
            ways[n] += ways[n - part]
    return ways[-1]


def pentagonal(limit):
    counts = [1]
    for n in range(1, limit + 1):
        value = 0
        for k in range(1, n + 1):
            lower = k * (3 * k - 1) // 2
            if lower > n:
                break
            upper = lower + k
            value += (-1) ** (k - 1) * (
                counts[n - lower] + (counts[n - upper] if upper <= n else 0)
            )
        counts.append(value)
    return counts[-1]


def pell(d):
    root = math.isqrt(d)
    m, denominator, term = 0, 1, root
    previous_x, x = 1, term
    previous_y, y = 0, 1
    while x * x - d * y * y != 1:
        m = denominator * term - m
        denominator = (d - m * m) // denominator
        term = (root + m) // denominator
        previous_x, x = x, term * x + previous_x
        previous_y, y = y, term * y + previous_y
    return x, y


def pell_oracle():
    # The periodic part for sqrt(61) is read from its complete quotients.
    # Any positive Pell solution is a convergent by Legendre's criterion.
    period = [1, 4, 3, 1, 2, 2, 1, 3, 4, 1, 14]
    coefficients = [7, *period, *period[:-1]]
    for end in range(1, len(coefficients) + 1):
        x, y = 1, 0
        for a in reversed(coefficients[:end]):
            x, y = a * x + y, x
        if x * x - 61 * y * y == 1:
            return x, y
    raise ValueError("continued-fraction certificate contains no solution")


def run(root):
    root.mkdir()
    controls = {
        "primes": ("pi(1000000) = 78498", sieve(10**6), linear_sieve(10**6), 78498),
        "partitions": (
            "p(100) = 190569292",
            partitions(100),
            pentagonal(100),
            190569292,
        ),
        "pell": (
            "The fundamental positive solution for D=61 is (1766319049,226153980).",
            pell(61),
            pell_oracle(),
            (1766319049, 226153980),
        ),
    }
    claims, derivations, members = [], [], {}
    for lane, (statement, result, oracle, expected) in controls.items():
        if result != oracle or result != expected:
            raise ValueError(f"independent numerical check failed for {lane}")
        raw = encode({"statement": statement, "result": result, "oracle": oracle})
        name = f"{lane}.json"
        (root / name).write_bytes(raw)
        members[name] = {"bytes": len(raw), "sha256": digest(raw)}
        claim = {
            "claim": f"benchmarks/{lane}",
            "revision": digest(statement.encode()),
            "scope": "finite",
        }
        claims.append({"lane": lane, **claim})
        derivations.append(
            {
                "conclusion": {**claim, "witness": None},
                "premises": [],
                "joins": [],
                "kind": "finite_check",
                "evidence": digest(raw),
            }
        )
    campaign = {
        "schema": "snakemath/campaign-v1",
        "campaign": "known-answers",
        "claims": claims,
        "derivations": derivations,
        "members": members,
        "budget": {
            "per_lane": 1,
            "total_attempts": 3,
            "seconds_per_attempt": 10,
            "total_seconds": 30,
        },
    }
    (root / "Mathfile.yaml").write_bytes(encode(campaign))
    selected = {
        "schema": "snakemath/admissions-v1",
        "campaign_sha256": digest(encode(campaign)),
        "admitted": [
            digest(encode({"type": "snakemath/derivation-v1", **row}))
            for row in derivations
        ],
    }
    if len(set(selected["admitted"])) != 3:
        raise ValueError("batched route identities collided")
    (root / "admissions.json").write_bytes(encode(selected))

    def cli(*args):
        return json.loads(subprocess.check_output(["snakemath", *args], cwd=root))

    args = ("--admissions", "admissions.json")
    assessment = cli("assess", *args)
    if set(assessment["supported"]) != set(selected["admitted"]):
        raise ValueError("not every independently selected route was grounded")
    cli("packet", "export", "joint.zip", *args)
    verified = cli("packet", "verify", "joint.zip", *args)
    print(
        json.dumps(
            {
                "answers": {name: row[1] for name, row in controls.items()},
                "packet": verified,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    run(parser.parse_args().new_directory.resolve())
