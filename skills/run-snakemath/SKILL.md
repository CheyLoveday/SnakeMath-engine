---
name: run-snakemath
description: Run, review or recover a bounded mathematical research campaign with the installed SnakeMath CLI. Use for a selected Mathfile, governed rounds, claim revisions, exact research frontiers, early capture in the work loop or portable packet verification.
---

# Run a SnakeMath campaign

Check the actual shell and executable in the current host. Run
`snakemath --version` and `snakemath workflows`. For native START or RESUME,
probe `snakemath workflows --help` and run `workflows --check` when available
before reserving an attempt. If the runtime check fails, preserve the
journal and complete supported preparation or frozen replay only. On older
versions check the Snakemake CLI in the same interpreter before reserving.
Probe `snakemath work --help`
and check `work export --help`, `work verify --help` or `work import --help`
before relying on those operations. Use the [installation guide](../../docs/installation.md)
and the source documentation for the observed engine revision.

- **Work loop available.** Retain an early observation with `work capture`.
  Use `prepare`, `review` and `next` with the exact target and independent
  evidence. If the packet commands are available, review the export inventory,
  retain its digest separately and verify before importing into a fresh store.
  With v0.1.0a5, a reviewed counterexample or partial result can select an
  empty derivation list in a governed handoff. Follow the outstanding premises
  for the selected target. See the [work-loop guide](../../docs/work.md).
- **Earlier executable.** Use the governed or v1 commands below. Retain a
  loose observation and its exact source in ordinary files until a campaign
  can consume it.
- **Shell or executable unavailable.** Prepare an ordinary-file handoff with
  the exact claim, source, evidence, witness, review scope and unresolved
  question. Record native evidence as `NOT_RUN`.

Place `--mathfile PATH` and `--authority DIR` before the command when selecting
a campaign. Use `snakemath init` in an empty directory when asked to start one.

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
   When supported, use `work review-request` to provide the exact card,
   template, selected routes and capture bytes before obtaining that verdict.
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
