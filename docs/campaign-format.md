# Campaign format

A project selects `Mathfile.yaml` in its working directory. To choose another
file, place `--mathfile PATH` before the command. The file accepts YAML with
unique string keys and no aliases. JSON is also valid.

| Field | Contract |
| --- | --- |
| `schema` | `snakemath/campaign-v1` or `snakemath/campaign-v2` |
| `campaign` | Nonempty identity of this selection |
| `claims` | Nonempty array of entries with unique `lane` and `claim`, `revision` and `scope` |
| `derivations` | Array of routes with `conclusion`, `premises`, `joins`, `kind` and `evidence` |
| `budget` | Positive integer `per_lane`, `total_attempts`, `seconds_per_attempt` and `total_seconds` |
| `members` | Relative file paths mapped to exact `bytes` and `sha256` |
| `research` | Required in v2, with `source`, `allocation`, `cards` and optional `adaptive` |

The Mathfile is selected automatically. Keep its original bytes for packet
replay. Members are local regular files and use portable relative paths. A
fact in a derivation has `claim`, `revision`, `scope` and `witness`. See
[mathematical semantics](mathematical-semantics.md) for exact dependencies.

## Source and allocation

The v2 `source` lock contains `owner`, a 40-hex Git `commit`, owner-relative
`path`, local `member` and `sha256`. Copy the source bytes from the pinned
commit and add that local file to `members`. Independently check the Git
selection when preparing the source lock. The engine checks the declared
identity, selected local bytes, and campaign binding.

Create a canonical local directory for the allocation. `allocation` contains
`id` and `authority_sha256`, the lowercase SHA-256 of the UTF-8 absolute
resolved directory path without a trailing line feed. Pass the original
directory as the global `--authority` option. The journal binds that
allocation to one campaign identity. Multiple copies of the campaign with
the same authority share their budget. Preserve the directory identity for
[journal recovery](recovery.md).

The source lock and [cards](attack-cards.md) bind every governed attempt to a
frozen mathematical selection. Use [extension](adaptive-research.md#extend-a-campaign)
or [revision](claim-revisions.md) to change active claims or add work after
the first reservation.

The [parity Mathfile](../examples/parity/Mathfile.yaml) is a complete v1
example. Its [governed preparation script](../examples/parity/governed.py)
creates v2 inputs under a fresh directory using the installed CLI.
See the [versioned interchange contract](interchange.md) for machine-readable
shapes and examples.
