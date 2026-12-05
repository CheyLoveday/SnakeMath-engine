# Quickstart

Use the [installed CLI](installation.md) and a checkout of the public
release examples. From the repository root, copy the parity example to a new
consumer directory.

```sh
consumer=$(mktemp -d)
cp examples/parity/Mathfile.yaml examples/parity/evidence.json \
  examples/parity/admissions.json "$consumer/"
cd "$consumer"

snakemath validate
snakemath plan
snakemath assess --admissions admissions.json
snakemath run --dry-run --admissions admissions.json
snakemath run --admissions admissions.json
snakemath packet export parity.zip --admissions admissions.json
snakemath packet verify parity.zip --admissions admissions.json
```

The selected claim says exactly two integers in the closed interval `[0, 3]`
are even. Verify the small domain directly. The retained list is `0, 2`.
The assessment grounds the selected finite claim because the evidence matches
and the policy admits its derivation. Running `assess` with no policy selects
zero derivations and leaves the claim open. The packet verifies against the
original Mathfile and selected policy.

`run` reports a directory containing `plan.json`, `assessment.json` and
`research.zip`. Identical selections produce the same outputs. You can use
`--directory PATH` after `run` to set a different results root.

For the next step, use the [benchmarks](benchmarks.md) and the
[claim-revision walkthrough](claim-revisions.md#try-the-parity-revision).
To begin a different project in an empty directory, run `snakemath init` and
edit the starter according to the [campaign format](campaign-format.md).
