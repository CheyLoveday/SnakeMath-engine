# Claim revisions

A replacement keeps the claim ID and lane and uses the SHA-256 of the
exact UTF-8 statement as its new revision. The operation appends
to the existing journal and preserves prior checkpoints. Preview a
replacement with `reassess --revisions FIXTURE.json`. The preview fixture
contains `campaign_sha256` and a `revisions` object mapping exact claim IDs
to proposed revision digests.

A durable `revise` proposal uses this shape.

```json
{
  "schema": "snakemath/claim-revision-v1",
  "campaign_sha256": "<campaign SHA-256>",
  "checkpoint_sha256": "<current checkpoint SHA-256>",
  "replacements": [
    {
      "claim": "example/parity",
      "previous_revision": "<active revision SHA-256>",
      "scope": "finite",
      "statement": "Exactly three integers in [0, 4] are even."
    }
  ],
  "cards": []
}
```

Append the proposal using the original authority. Each replacement selects
the current checkpoint and revision. An exact retry is idempotent. Each
claim revision is used once in the durable history. Add work in `cards` using
ordinary card fields, the new facts, and a new round ID.

Proof and refutation evidence stays attached to its original revision.
Dependent routes reopen when a premise is superseded. Routes with independently
grounded premises can survive. An already reserved attempt can finish under
its original revision. A new reservation on a stale card is rejected.

## Try the parity revision

With the installed CLI active, run this from the public source root.

```sh
trial=$(mktemp -d)
python examples/parity/governed.py "$trial/parity-revision"
cd "$trial/parity-revision"

snakemath packet export earlier.zip --checkpoint before.json
snakemath --authority authority revise --proposal proposal.json
snakemath --authority authority status --checkpoint-out after.json
snakemath assess --checkpoint after.json
snakemath packet verify earlier.zip --checkpoint before.json
```

The revision extends the interval from `[0, 3]` to `[0, 4]`. The new claim is
open pending an appropriate review and admission. Repeating verification
with `after.json` rejects the earlier ZIP.
