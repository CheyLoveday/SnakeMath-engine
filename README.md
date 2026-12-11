# SnakeMath

SnakeMath is an experimental, offline Python CLI for bounded mathematical research. A project-owned Mathfile binds claims, admissible derivations, evidence and attempt budgets. The installed local Snakemake workflows build plans, assessments and deterministic research packets. Source owners decide what mathematical conclusions they accept.

## Start here

- [Install](docs/installation.md) and run the [parity quickstart](docs/quickstart.md).
- [Run the benchmarks and two-round research example](docs/benchmarks.md).
- [Prepare a research kickoff](docs/research-kickoff.md) or [connect an external agent](docs/agent-integration.md) with the [public skill](skills/run-snakemath/SKILL.md).
- [Read the architecture](docs/architecture.md), [mathematical semantics](docs/mathematical-semantics.md), and [interchange contracts](docs/interchange.md).
- [Recover an interrupted campaign](docs/recovery.md) or [verify a retained packet](docs/evidence-and-packets.md).

## Install the published alpha

Use Python 3.12 or 3.13 and an isolated environment. Install the experimental [v0.1.0a5 release](https://github.com/CheyLoveday/SnakeMath-engine/releases/tag/v0.1.0a5) with its local workflow dependencies. The public source is distributed under the [MIT License](LICENSE).

```sh
python -m pip install 'snakemath[workflow] @ https://github.com/CheyLoveday/SnakeMath-engine/releases/download/v0.1.0a5/snakemath-0.1.0a5-py3-none-any.whl'
snakemath --version
snakemath workflows
```

## Try the finite example

The example enumerates the even integers in the interval from 0 through 3. Its evidence lists 0 and 2. Its admissions file selects the single finite derivation. Run these commands from the source checkout with the installed environment active.

```sh
cd examples/parity
snakemath plan
snakemath assess --admissions admissions.json
snakemath run --admissions admissions.json
```

The run prints its result directory and the digests of its plan, assessment and packet. From the same directory, replace the path below with the reported ZIP path.

```sh
snakemath packet verify /path/to/research.zip --admissions admissions.json
```

Use `snakemath init` in an empty directory to start another campaign. Version 1 Mathfiles describe claims, finite budgets, derivations and selected files. Version 2 adds governed rounds, explicit local allocations, review-bound returns, checkpoints and append-only extensions. A successful workflow records its selected evidence and remaining obligations. Use `snakemath --help` and the synthetic tests for the exact command contracts.

## Revise a governed claim

In a checkout of this release, the following fixture creates a new directory, commits the original parity statement to a local Git repository, and prepares a v2 campaign, an empty starting checkpoint and a revision proposal. Run it from the repository root with the installed CLI and Git on your path.

```sh
python examples/parity/governed.py parity-revision
cd parity-revision
snakemath --authority authority revise --proposal proposal.json
snakemath --authority authority status --checkpoint-out after.json
snakemath assess --checkpoint after.json
```

The generated proposal has this complete shape. The helper fills the three digests from the selected campaign, exact checkpoint bytes and original statement. The replacement extends the original interval from [0, 3] to [0, 4].

```json
{
  "schema": "snakemath/claim-revision-v1",
  "campaign_sha256": "<campaign digest>",
  "checkpoint_sha256": "<current checkpoint digest>",
  "replacements": [
    {
      "claim": "example/parity",
      "previous_revision": "<original statement digest>",
      "scope": "finite",
      "statement": "Exactly three integers in [0, 4] are even."
    }
  ],
  "cards": []
}
```

The live journal records the replacement and preserves the earlier checkpoint. The new statement begins open and requires evidence for the extended interval. A subsequent change must select the latest checkpoint and active statement revision.


For early capture and portable findings, use the [opt-in research workflow](docs/work.md).

## Engine development and release checks

This repository is the maintained source for the generic engine, the public
packet format, and the test suite. Research projects can install a pinned engine
release and supply their own data and integrations. See the [changelog](CHANGELOG.md)
for changes in `0.1.0a5` and the earlier alphas.

[Public engine qualification](.github/workflows/python-qa.yml) covers Python
3.12 and 3.13. It builds the wheel and source distribution, runs the full suite
against the wheel outside the checkout, and tests fresh consumer installs of
both artifacts. Each passing job retains its qualified distributions, checksums,
source and lock provenance, and JUnit results for seven days.
[Local release checks](docs/release-checks.md) give the
corresponding commands and publication requirements.
