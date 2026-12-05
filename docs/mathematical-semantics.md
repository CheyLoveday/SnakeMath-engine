# Mathematical semantics

A fact is a claim ID, exact statement revision, scope and optional witness
identity. A derivation concludes one fact and selects an array of joint
premises. Every premise in that array must be supported. Several independent
derivations may conclude the same fact.

| Field | Meaning |
| --- | --- |
| Claim and revision | Source-owner identity and SHA-256 of the exact statement |
| Scope | `finite` for a frozen domain, or `universal` for the quantifiers in the statement |
| Witness | Explicit identity of a compatible application, or `null` |
| Evidence | SHA-256 of the selected artifact |
| Kind | `finite_check` or `reviewed_argument` |
| Joins | Groups of positions that must share one non-null witness |

The conclusion is position zero. Premises start at one. A join with unequal
witnesses blocks the route even if each premise was established separately.
Conclusions that carry a witness support uses of that exact fact. The claim
summary shows whether the uninstantiated fact was grounded.

The fixed point starts from eligible admitted routes with no premises. Cycles
without a grounded entry remain open. Each admitted independent route can
support a claim even if another route loses a premise. A finite check can only
conclude a finite fact. A reviewed argument can bridge a finite observation to
a universal fact when it explicitly accounts for all remaining cases and the
reviewer accepts the bridge.

## Plan and inspect closure

State the global target with its quantifiers. Record proposed intermediate
lemmas as separate claim IDs. Model alternatives as separate derivations and
jointly required lemmas as several premises in one derivation. Use the exact
same fact across uses of a transferable lemma, or add a reviewed bridge and its
guard conditions when the representation changes.

Use [attack cards](attack-cards.md) for the attempts that could contribute
evidence. For a governed project, inspect the target under the selected
admission policy. From the directory created by the [governed parity
walkthrough](claim-revisions.md#try-the-parity-revision), run the following.

```sh
snakemath --authority authority frontier --target example/parity
```

Add `--admissions POLICY.json` when using a policy. Supply
`--checkpoint CHECKPOINT.json` to examine a frozen selection. The report
binds the checkpoint and policy hashes. It shows the target
disposition, active facts, connected routes and their open or refuted premises,
plus remaining reservation budget, cards and findings. Keep the finite
domain, verified evidence, proof assurance, owner acceptance and open
obligations visible in the research report.

See [admissions](admissions.md) for the selection gate and
[refutations](refutations.md) for conflicting evidence.
