# Adaptive research

An adaptive policy allows qualified returns to propose bounded follow-up
cards. Pick triggers supported by the intended campaign.

```yaml
adaptive:
  max_depth: 1
  seconds_per_child: 10
  triggers: [missing_lemma, insufficient_coverage]
```

Put this record under `research`. The supported triggers are `missing_lemma`,
`counterexample`, `representation_collision`, `arithmetic_obstruction`,
`insufficient_coverage`, `incompatible_witnesses`, `missing_formal_dependency`,
`blocked_route` and `reusable_result`. A structured `obligations` item has
`kind`, `claim` (lane), and `detail`. Some typed exceptions contribute to
the same triggers.

The child identity binds the parent, qualified return digest, active claim
revision and finding. The child keeps the original inputs and adds the
qualifying return. Its ceiling is the smaller of the parent ceiling and
`seconds_per_child`. All descendants share the allocation.

## Advance after review

Check `plan` for follow-up card IDs and remaining stops. Reserve and perform
the bounded work, then obtain a separate review. Use `run --advance` with
`--submissions RETURNS --reviews REVIEWS` to record the ready pairs in
the journal. A missing return or review leaves the card available for a
later run. Use `--admissions POLICY` to select reviewed derivations during
assessment.

## Extend a campaign

A custom finding can retain an observation with a namespaced `kind` such as
`project/residue_pattern`, the relevant `claim` lane and its exact `detail`.
Each part of the kind starts with a lowercase ASCII letter or digit and
may also contain periods, underscores and hyphens. Review binds the whole
return. The frontier lists the attempt state and each finding's original
claim revision. A finding with `active: false` refers to a superseded revision.
Automatic follow-ups use the policy's known
triggers. To act on a custom finding, select its qualified return in a
governed extension and describe the proposed method in a new card.

Freeze the current state with `status --checkpoint-out BEFORE.json`.
An extension proposal has five fields. Use `schema` set to
`snakemath/campaign-extension-v1`, the `campaign_sha256` and
`checkpoint_sha256` from status, plus `claims` and `cards`.

- Add claims with a fresh `lane`, fresh owner-scoped `claim`, `scope` and exact
  UTF-8 `statement`. The statement hash is its revision.
- Use ordinary [card fields](attack-cards.md), a new round ID and at least
  one prior qualified return digest in each card's `inputs`.
- Assign each new claim to a card's `conclusions`. Select a prior card as
  `parent` when it explains the provenance.

```sh
snakemath --authority authority extend --proposal extension.json
```

The proposal selects exactly the preceding checkpoint. An exact retry is
idempotent. The added work draws from the original budget. Reuse a grounded
claim by citing its exact fact in the new derivation's premises.
