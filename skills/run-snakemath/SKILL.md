---
name: run-snakemath
description: Run, review or recover a bounded mathematical research campaign with the installed SnakeMath CLI. Use for a selected Mathfile, governed rounds, claim revisions, research frontiers or portable packet verification. Route ordinary task scheduling and standalone proof work through their respective workflows.
---

# Run a SnakeMath campaign

Work from the consumer project with the selected Mathfile. Check
`snakemath --version` and `snakemath workflows`. The public
[installation guide](../../docs/installation.md) covers the wheel and
workflow extra. If this skill was copied into a host, use the matching
[public SnakeMath-engine checkout](https://github.com/CheyLoveday/SnakeMath-engine/tree/v0.1.0a3)
for the referenced documentation.
Place `--mathfile PATH` and `--authority DIR` before the command.
Use `snakemath init` in an empty directory when asked to start a project.

For a v1 Mathfile, use `validate`, `plan`, and `assess` with the selected
admissions. Use `run` for an authorized local workflow or `packet verify`
for a held archive. The [quickstart](../../docs/quickstart.md) shows this
path. Use the following procedure for a governed v2 Mathfile.

1. **Freeze the mathematical question.** Pin the owner, full Git commit,
   source path and bytes. Record the quantified target and its exact revision.
   Split it into independently scoped helper claims where useful. Model
   alternative sufficient routes separately, joint premises together, and
   witness requirements explicitly. Use the [campaign format](../../docs/campaign-format.md)
   and [mathematical semantics](../../docs/mathematical-semantics.md).
2. **Choose and reserve a bounded attempt.** Select the method or mathematical
   skill appropriate to each obligation. Under the original authority, use
   `snakemath plan` to get the exact card, revision and limits. Reserve with
   `snakemath ingest --event RESERVATION.json` before computing. Give each
   researcher a bounded domain, expected evidence, relevant adverse check and
   stopping condition. See [attack cards](../../docs/attack-cards.md).
3. **Retain and review exact work.** Use the same attempt identity in the return.
   Keep the actual artifacts, scope, residual and observed runtime. A reviewer
   checks the selected source and result with an independent method or argument
   review, and writes a separate review bound to the canonical return hash.
   Keep rejected evidence and the review findings. Do not turn a failed
   computation into a mathematical counterexample. See the
   [return contract](../../docs/return-contract.md).
4. **Apply the reviewed round.** Put `CARD.json` in each of the selected return
   and review directories. Preflight with `snakemath run --round ROUND
   --submissions RETURNS --reviews REVIEWS --dry-run`, then run the same
   selection without `--dry-run`. Select reviewed derivation IDs separately
   in `--admissions POLICY.json`. Preserve reservations on interruption and
   use the original IDs when following [recovery](../../docs/recovery.md).
5. **Select the next research move.** Inspect `plan` and
   `frontier --target OWNER/CLAIM --admissions POLICY.json`. Work on an open
   premise or competing route. Use `run --advance --submissions RETURNS
   --reviews REVIEWS` on reviewed automatic follow-ups. For a bespoke
   method, record a namespaced finding and use
   `extend --proposal FILE` at a frozen checkpoint to add a fresh claim and
   its next card.
   Use `revise --proposal FILE` when the statement itself changes.
   [Adaptive rounds](../../docs/adaptive-research.md) and
   [revisions](../../docs/claim-revisions.md) give the exact selections.
6. **Freeze and replay.** Use `status --checkpoint-out CHECKPOINT.json` and
   assess under that checkpoint and the selected admissions. If an exact
   revision is refuted, choose a consistent policy and verify which routes
   still survive. Use `packet export ARCHIVE --checkpoint CHECKPOINT.json
   --admissions POLICY.json`, then `packet verify` with the same selection
   and the original Mathfile and members. Preserve a supplied archive on
   mismatch. See [refutations](../../docs/refutations.md) and
   [evidence and packets](../../docs/evidence-and-packets.md).

Report the exact scope covered, failed controls, finite observations, any
separately established ordinary or formal proof and what remains open.
Engine verification and mathematical owner acceptance have separate evidence.
