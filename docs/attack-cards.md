# Attack cards

An attack card describes bounded work under a governed campaign. Subdivide
the target into claims and give each attempt a precise return contract.
Several cards can compete on one obligation. Complementary cards can
establish different premises of the same derivation.

| Field | Meaning |
| --- | --- |
| `id` | Single portable filename component, distinct within the campaign |
| `round` | Identifier used to select cards together |
| `obligation` | Exact lane to investigate |
| `gap` | `open_premise`, `representation_adequacy`, `witness_compatibility`, `coverage` or `uniform_bound` |
| `route`, `representation`, `preservation`, `method` | Mathematical approach and what its representation must preserve |
| `inputs` | SHA-256 digests of selected members or eligible prior returns |
| `conclusions` | Lanes the attempt's proposed derivations can conclude |
| `adverse`, `stop`, `reentry`, `return_contract` | Discriminating adverse check, stopping condition, re-entry condition and expected return |
| `seconds` | Positive ceiling for this attempt, within the parent budget |
| `parent` | Prior card ID for provenance, or `null` |

Choose methods freely within the card. Define the exact range, precision,
coverage and any source hypotheses as part of the return contract. For
example, two independently designed finite counts can check the same lemma.
A separate card can test whether transferring that lemma to another
representation loses a necessary guard.

## Reserve before computation

Use the exact `id`, `claim_revision` and `seconds` printed by `plan` for that
card. The `card_sha256` is the selection used in the return. Choose a fresh
attempt ID and event ID for the initial reservation. In governed records the
event lane is the card ID.

```json
{
  "schema": "snakemath/attempt-event-v2",
  "campaign_sha256": "<campaign SHA-256>",
  "event": {
    "event_id": "attempt-001/reserve",
    "lane": "enumerate",
    "revision": "<planned claim revision>",
    "attempt": "attempt-001",
    "action": "reserve",
    "seconds": 10
  }
}
```

```sh
snakemath --authority authority plan
snakemath --authority authority ingest --event reservation.json
```

The allocation charges the full reservation ceiling. Every retry or descendant
uses the same budget. When a reservation already exists, continue under its
original attempt identity and select the same [return and review](return-contract.md).
The external runner enforces the actual runtime ceiling.
