# Admissions

An admission policy selects derivations for the current assessment. The
default admits none. In a governed campaign an admitted route also needs a
qualified review bound to its exact return and artifact.

```json
{
  "schema": "snakemath/admissions-v1",
  "campaign_sha256": "<campaign SHA-256>",
  "admitted": ["<full derivation SHA-256>"]
}
```

Review-qualified returns, explicitly admitted derivations and supported
applications answer different questions. A derivation may be admitted
but blocked by an open premise, conflicting witnesses, superseded revision
or a missing review. The assessment records evidence findings and the
selected policy digest. A finite result remains finite.

For a governed campaign, freeze the current journal for an independently
repeatable assessment.

```sh
snakemath --authority authority status --checkpoint-out selected.json
snakemath assess --checkpoint selected.json --admissions admissions.json
```

Select a policy with exact source-owner scope. When evidence conflicts,
read the [refutation rules](refutations.md) before deciding which
derivations to admit. Keep the originals for replay.
