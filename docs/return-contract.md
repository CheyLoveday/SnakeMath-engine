# Return contract

A governed attempt has one source-bound return and one separately selected
review. Put them in separate directories, both named `CARD.json`.
Use [the selected card](attack-cards.md) for its digest and preserve the
original reservation identity.

| Return field | Meaning |
| --- | --- |
| `campaign_sha256`, `card_sha256`, `attempt` | Exact selection from the plan and reservation |
| `kind` | `proof_candidate`, `counterexample`, `finite_result`, `obstruction` or `residual` |
| `scope` | Exact quantified or finite scope as nonempty text |
| `artifacts` | Object mapping artifact names to UTF-8 text |
| `exceptions` | Array of structured exceptions, or an empty array |
| `residual`, `stop_reason` | Outstanding complement and concrete reason for stopping |
| `observed` | Integer `wall_ms` at most the reserved seconds times 1000, with `native_assurance` set to `NOT_RUN` |
| `derivations` | Optional route records using the Mathfile's derivation shape |
| `obligations` | Optional typed findings when the campaign has an adaptive policy |
| `custom_findings` | Optional nonempty array of distinct namespaced findings for external readers |

Include reproducible evidence, the covered domain, endpoint conventions and
a meaningful adverse case in the artifacts. A produced result can end as a
rejected attempt. Retain the actual output and reviewer findings.

An exception has `kind`, `claim` (a lane), `witness`, `source_guards` and
`mechanism`. The recognized kinds are `target_counterexample`,
`helper_counterexample`, `representation_collision`, `unliftable`,
`incomplete` and `implementation_defect`. A target counterexample selects
the card's obligation. Use [refutation](refutations.md) only when the witness
actually falsifies the exact statement.

A `finite_result` can propose `finite_check` derivations. A `proof_candidate`
can propose `reviewed_argument` derivations. Each conclusion must belong to
a lane assigned to the card. All facts use the claim revision and scope
bound to the card. The route's `evidence` is the SHA-256 of the exact UTF-8
artifact text.

## Review a return

The review has these six fields.

```json
{
  "return_sha256": "<canonical return SHA-256>",
  "decision": "QUALIFIED",
  "basis": "INDEPENDENT_CHECK",
  "reviewer": "reviewer identity",
  "findings": "Exact check, observed result and remaining scope.",
  "derivations": []
}
```

Set `decision` to `QUALIFIED` or `REJECTED`. A qualified return requires an
`INDEPENDENT_CHECK` or `INDEPENDENT_REVIEW`. Use `SELF_REVIEW` when recording
a rejected self-review. Select the exact identities of checked derivations.
An empty array is appropriate for a reviewed counterexample or a scoped
observation that supplies no derivation.

A review binds canonical JSON output bytes, and the underlying file may
be formatted for readability. The [wire conventions](evidence-and-packets.md#wire-conventions)
define the preimage. Editing the meaning of a return after review invalidates
the review digest.

## Apply the reviewed round

```sh
snakemath --authority authority run --round first \
  --submissions returns --reviews reviews --dry-run
snakemath --authority authority run --round first \
  --submissions returns --reviews reviews
```

Use the actual round ID. The dry run checks all selected pairs and their
combined budget. The recorded round retains both accepted and rejected
decisions. The operator applies separate [admissions](admissions.md) for
synthesis and may choose a revised selection without rewriting earlier
reviews. For multiple results in one return, give each derivation its own
conclusion, premises and exact evidence identity.

See the [interchange contract](interchange.md) for the structural schemas.
The engine checks the actual campaign, claim and review bindings when
processing a return.
