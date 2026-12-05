# Known-answer campaigns

Install SnakeMath with the workflow extra and activate the environment.
Execute from the public source root using a fresh destination.

```sh
run_dir=$(mktemp -d)
python examples/benchmarks/run.py "$run_dir/controls"
python examples/research/run.py "$run_dir/research"
```

Start with [parity](quickstart.md) for the basic installed-workflow and
packet check. The [benchmark runner](../examples/benchmarks/run.py) uses
standard arithmetic examples. The [governed runner](../examples/research/run.py)
works through bounded counterexamples and mathematical dependencies.

| Case | Known result or expected behavior |
| --- | --- |
| Parity on `[0, 3]` | The even entries are `0, 2` |
| Prime count | There are `78,498` primes at most `1,000,000` |
| Integer partitions | `p(100) = 190,569,292` |
| Pell equation | The fundamental positive solution for `D = 61` is `(1766319049, 226153980)` |
| Valuations | Exact bounded witnesses are checked against the stated domain |
| Dependent lemmas | Superseding a premise invalidates its uses |
| Conflicting evidence | A contradictory admission is rejected |
| Batched results | Each independently reviewed derivation keeps its identity |

The benchmark runner stores the three independent results and their checks
in one Mathfile. It selects distinct derivation identities and verifies the
combined `joint.zip` against that policy.

In the valuation example, the observations at `n = 3` and `n = 5` suggest
that the exponent of 2 in `n² − 1` is always 3 for odd `n ≥ 3`. That
general proof candidate fails review. A checked follow-up uses `n = 7`
and `48 = 16 × 3` to refute the exact-value claim. The uniform lower bound
remains open in the campaign. Superseding the finite sample claim reopens
its dependent route. The independently checked derivation at `n = 3`
survives. The before and after packets select different frozen checkpoints.

## Design a comparative run

Select the cohort and known answers independently of the methods under test.
Freeze the exact problem statement, finite range, producer return contract,
allocation, cost measure and grading rules before execution. Compare methods
with the same probe or time envelope and held-out inputs. Retain incorrect
results, missed cases, incomplete runs, and unchanged outcomes alongside
successful ones. Report coverage and observed operating costs with the chosen
environment and release.

These campaigns exercise evidence handling and replay under known controls.
Discovery effectiveness requires a separate prospective comparison with a
defined cohort and matched effort.
