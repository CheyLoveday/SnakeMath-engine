# Evidence and packets

Save the original Mathfile and members, the selected admissions file, and the
checkpoint used for a governed assessment. The checkpoint contains the
validated event log, retained text artifacts, reviews and claim changes. The
local journal remains the allocation's live authority. See
[journal recovery](recovery.md) for taking a consistent backup.

`research.zip` is deterministic. Its v2 manifest `packet.json` lists the
name, size and SHA-256 of every other file. `research.json` contains the
selected facts and derivations, policy, checkpoint, synthesis and residual
frontier. `plan.json` records operational choices, and `assessment.json`
records support and blocking reasons. Packet verification compares with
independently reconstructed bytes. The bytes preserve the evidence and its
selected scope. Mathematical review and source-owner acceptance have their
own decisions.

## Verify a held packet

```sh
snakemath --authority authority status --checkpoint-out selected.json
snakemath packet export selected.zip --checkpoint selected.json \
  --admissions admissions.json
snakemath packet verify selected.zip --checkpoint selected.json \
  --admissions admissions.json
```

Use the original Mathfile, members and independently chosen policy from the
packet's intended campaign, including the original checkpoint for a governed
selection. A later checkpoint can reconstruct a different packet even when
some selected derivations are unchanged. Treat any packet from an external
party as evidence to inspect. Run computations or scripts only from sources
you have separately selected.

For a historical input-only archive from a v1 Mathfile, select the same
original members and run `snakemath packet verify ARCHIVE --legacy-v1`.

## Wire conventions

SnakeMath identifies record values by SHA-256 of canonical JSON. Use UTF-8
text, sorted object keys, ASCII escapes, compact separators and one final LF.
JSON permits strings, integers, booleans, null and containers here.
Duplicate keys, floats and non-finite numbers are invalid. In Python, after
validating the shape, the hash preimage can be written as follows.

```python
from hashlib import sha256
from json import dumps

def record_sha256(record):
    canonical = dumps(
        record, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    )
    return sha256((canonical + "\n").encode("ascii")).hexdigest()
```

A derivation ID binds the entire derivation record plus its `type` field set
to `snakemath/derivation-v1`. Artifact hashes bind the unmodified file bytes,
or the UTF-8 text in a governed return. A campaign digest binds the canonical
Mathfile value. The packet separately binds the raw Mathfile bytes.
