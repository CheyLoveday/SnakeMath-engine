# Work from a finding to the next research decision

Run `snakemath work` in a scratch folder to capture a finding before setting up
a campaign. It stores exact local files and writes JSON to stdout. The default
store is `.snakemath-work` in the current folder. Set `work --store PATH` when
switching folders or sharing the same local receipts across entry paths.

## Capture and prepare

```sh
snakemath work capture observation.txt --source 'source file and exact revision'
snakemath work prepare map.json
```

Capture returns an `id` for the receipt and an `artifact_sha256` for the bytes.
Copy the whole store when moving receipts. The artifact is stored at
`blob-ARTIFACT_SHA256`. The receipt binds the asserted source, original name,
byte count and digest. Keep source identity and collection limits in the source
field or in an accompanying captured record. Keep private evidence in its
selected custody location.

A minimal `map.json` for an independently checkable input uses this shape.
Replace `RECEIPT_ID` with the capture's `id`.

```json
{
  "schema": "snakemath/work-map-v1",
  "claims": [
    {
      "lane": "sum",
      "claim": "example/sum",
      "scope": "finite",
      "statement": "The integer sum of 2 and 3 is 5."
    }
  ],
  "routes": [
    {
      "conclusion": {"claim": "example/sum", "witness": null},
      "premises": [],
      "joins": [],
      "kind": "finite_check",
      "capture": "RECEIPT_ID",
      "root_reason": "Direct calculation on the declared input."
    }
  ]
}
```

Use the exact statement, with its domain, guards and source identity when
these determine applicability. Its SHA-256 is the claim revision. Use
`reviewed_argument` for an ordinary proof that may itself rely on independently
grounded finite evidence. Add a route for each alternative. Each route's
premises are jointly required. A join such as `[[1, 2]]` requires the exact
same witness in the first and second premises. Position 0 is the conclusion.
Use `null` for the root reason on a route with premises. Compare the generated
dependencies against the actual argument, especially for a proposed root.

## Review and inspect

Keep the prepared map ID and exact derivation IDs from `prepare`. An independent
reviewer checks those routes, their captured bytes, and the correspondence of
the statements, premises and witnesses. Write an explicit verdict.

```json
{
  "decision": "QUALIFIED",
  "basis": "INDEPENDENT_CHECK",
  "reviewer": "reviewer identity",
  "method": "Recomputed the declared sum directly.",
  "prior_visibility": "Saw the proposed inference and input.",
  "findings": "The integer result matched.",
  "limits": "One pair of integers.",
  "derivations": ["DERIVATION_ID"]
}
```

Use `INDEPENDENT_REVIEW` for a review of an argument. Record `REJECTED` with an
empty derivation list when the evidence fails the stated check. A receipt records
the reviewer's stated basis. The selected policy and reviewer establish what
authority it carries.

```sh
snakemath work review PREPARED_ID --verdict verdict.json
snakemath work next --prepared PREPARED_ID --review REVIEW_ID \
  --admit DERIVATION_ID --target example/sum
```

Repeat `--review` and `--admit` to select multiple receipts and routes. To compare
with a prior selection, add `--before PREPARED_ID` and any `--before-admit`
arguments for the earlier state. Old review receipts can accompany a new map.
A route whose exact inference or authoring record changed needs fresh review.
Remove an admission from the current selection to see the effect of withdrawal.
Use `--hypothesis CAPTURE_ID` to carry an unreviewed observation into the next
decision. Use `--choose CLAIM --reason 'reason'` to record a standalone
obligation, or choose `stop`.

## Use the same finding in a governed campaign

Select a card with the existing campaign plan. If the finding introduces a new
claim, use `extend` with the prior qualified return and current checkpoint. Use
`revise` for a correction to an existing claim. The map's exact statements and
scopes must match the card's campaign context.

Use a native [research return](return-contract.md) as the template, leaving out
`derivations`. Supply the attempt, return kind, scope, residual, exceptions,
stop reason, and observed fields. The handoff fills the selected campaign and
card identities, derives the selected routes, and includes the exact reviewed
UTF-8 evidence and provenance. Binary captures can inform planning or supply
provenance for a separately captured UTF-8 checker result. The governed return
contract takes UTF-8 evidence.

Give the independent reviewer the exact prepared map, selected card and
complete return template, including any exceptions, findings or adaptive
obligations. Add a `handoff` object to the verdict with these three fields.

```sh
snakemath -m Mathfile.yaml --authority authority work review-request PREPARED_ID \
  --card CARD --return-template return.json --derivation ROUTE_ID > request.json
```

Repeat `--derivation` for the selected routes or omit it for a route-free
outcome. The request includes the exact statements, selected route records,
capture text, planned card, source identity and complete return template. It
provides the `handoff` object for the independent reviewer to copy into their
verdict. Share the pinned source bytes through the permitted handoff path.
The request leaves the journal and review store untouched. The reviewer
checks the actual inference, dependencies, witness joins and coverage, and
writes the verdict separately. [Work map and verdict schemas](interchange.md)

| Field | Selection |
| --- | --- |
| `campaign_sha256` | Campaign identity from `plan` |
| `card_sha256` | Selected card identity from `plan` |
| `return_template_sha256` | Canonical JSON digest of the input template before handoff adds fields |

Use the [wire conventions](evidence-and-packets.md#wire-conventions) for the
template digest. A changed template requires a review bound to its new bytes.
A standalone verdict remains usable for its prepared map.

For a reviewed counterexample, obstruction or partial result that supplies
no derivation, include the card's exact claim in the prepared map. Put the
witness or checked observations, their coverage and any residual in the
return template. Give the independent reviewer that complete template and
use `"derivations": []` in the bound verdict. Applying the reviewed round
records the outcome. A qualified counterexample can refute its claim. A
partial check leaves its uncovered cases open. When using v0.1.0a4,
submit these outcomes through the [native return and review](return-contract.md).
Use the governed checkpoint and campaign packet to replay that outcome.

```sh
snakemath -m Mathfile.yaml --authority authority work review PREPARED_ID \
  --verdict verdict.json --card CARD --return-template return.json --handoff handoff
snakemath -m Mathfile.yaml --authority authority run --round ROUND \
  --submissions handoff/returns --reviews handoff/reviews
snakemath -m Mathfile.yaml --authority authority work next \
  --target OWNER/CLAIM --admissions admissions.json
```

A handoff preflights against the current campaign and publishes a
`CARD.handoff.json` receipt after both files are written. On interruption, retry
the same inputs and directory. Use a fresh directory for different selected
bytes. Apply the existing round command with all its selected card pairs.
For adaptive children, use the existing `run --advance` path. The native
journal rechecks eligibility and budget when the round runs. The same
admission policy selects the derivations for `frontier` and `work next`.
Add `--checkpoint` for historical analysis, or `--before CHECKPOINT` and
`--before-admissions POLICY` to compare with a different baseline. Use
`--choose CARD --reason 'reason'` to record a choice among available cards.
The decision records the exact selection and does not dispatch research.

## Optional card briefs

| Brief | Prompt for the card |
| --- | --- |
| Discovery | Give the exact question, source guards, budget, intended use and stop condition. Capture unexpected lemmas and exceptions. |
| Interface | Give the exact producer and consumer statements and their source pins. Identify the bridge and its unmet prerequisites. |
| Direct | Give the reachable claim, established premises and proof endpoint. Record the residual if a load-bearing step stays open. |
| Verify | Give the frozen inference, evidence, checks and adverse examples. Record exact scope and observed failures. |
| Integrate | Give the receiving revision, accepted inputs and required owner or formal assurance. Record correspondence and replay limits. |

## Choose an exact obligation

`next` lists a stable fact selector for each claim, revision, scope and
witness. In standalone work, use the selector with `--choose`. A claim
name still works when it identifies one obligation. In a campaign, use
`--choose CARD --obligation SELECTOR` to record one exact fact among
the card's matches. Use `work decision DECISION_ID` to read a saved choice.
Comparing a target with an earlier map or checkpoint now reports when the
target was introduced and shows its first observed disposition separately.

For a grounded or refuted target, `next` returns an empty list of obligations.
For an open target, it follows outstanding premises on routes that can still help. The
frontier retains alternative routes for inspection, including those whose
premises have been refuted. To investigate a helper for its own sake, select
its claim as `--target`.

## Move one selected finding

An individual proof route can depend on two different witness observations.
For the modular example, retain the observations at residues 1 and 3 with
`capture`. A claim that needs a common witness requires an exact same-witness
join. Inspect the map and keep the joint requirement open until the bounded
check covers all four classes. Retain the two individual observations and the
result of the joint check with their original scopes.

Select the exact derivations shown by `prepare`. List each with
`--derivation`. Use `--capture` for an additional observation, including raw
binary evidence or a draft with no derivations. Select the review receipts
you intend to share.

```sh
snakemath work export --preview --prepared MAP_ID --target OWNER/CLAIM \
  --derivation ROUTE_ID --capture CAPTURE_ID --review REVIEW_ID
snakemath work export finding.zip --prepared MAP_ID --target OWNER/CLAIM \
  --derivation ROUTE_ID --capture CAPTURE_ID --review REVIEW_ID
```

Check the preview's selected records and its artifact names, sources and
sizes. Retain the exported SHA-256 separately. A review bound to the complete
exported map travels with its exact bytes. A review from a broader map is
represented by its receipt digest and original map digest. For a reviewable
export, import the focused draft, review that map, and export again with the
new receipt. The receiving side selects any admissions separately.

```sh
snakemath work verify finding.zip --sha256 DIGEST
snakemath work import finding.zip --sha256 DIGEST
snakemath work next --prepared IMPORTED_MAP_ID --target OWNER/CLAIM
```

Run these in the receiving folder or select its `--store`. Verification
checks the independent digest, exact inventory and complete replay inputs.
Import makes the prepared map selectable after verifying its dependencies.
Repeat the same import after an interruption.
