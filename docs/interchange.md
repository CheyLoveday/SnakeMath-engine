# Versioned interchange

The [v1 structural catalogue](../src/snakemath/schemas/interchange-v1.json)
ships in the wheel and source distribution. Use Draft 2020-12 JSON Schema
and choose a contract in its `$defs`. The catalogue version describes the
documentation and schema set. Each wire envelope retains its own version.

| Contract | Definition |
| --- | --- |
| Mathfile | `mathfile-v1`, `mathfile-v2` |
| Claim declaration and exact mathematical fact | `claim`, `fact` |
| Attack card | `card` |
| Research return and review | `return`, `review` |
| Work map and the independent work verdict | `work-map`, `work-verdict` |
| Admissions | `admissions` |
| Checkpoint | `checkpoint` |
| Claim addition and revision | `extension`, `revision` |
| ZIP inventory | `manifest` |

From an environment with the installed SnakeMath package and `jsonschema`, this
validation example accepts the published parity Mathfile and rejects a modified
copy that uses an unknown schema ID. The example file is JSON, a supported subset
of Mathfile YAML.

```python
import json
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft202012Validator

catalogue = json.loads(
    files("snakemath").joinpath("schemas/interchange-v1.json").read_bytes()
)
schema = {**catalogue, "anyOf": [{"$ref": "#/$defs/mathfile-v1"}]}
read = Draft202012Validator(schema)
example = json.loads(Path("examples/parity/Mathfile.yaml").read_bytes())
read.validate(example)
assert not read.is_valid({**example, "schema": "snakemath/campaign-v99"})
```

Preflight a real Mathfile with `snakemath validate`. For return and review files,
use the selected governed round's `--dry-run`. The engine checks exact UTF-8
wire bytes, duplicate keys, lexical integers, revisions, authority, source and
artifact hashes, review selections and journal state. The schemas describe
structural constraints. They can accept a structurally valid value whose
claim, deadline or digest fails the engine's contextual check.
