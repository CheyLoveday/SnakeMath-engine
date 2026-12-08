# Agent integration

For a first handoff between agents, fill the kickoff prompt with the exact
target, source inventory, and authorized starting state. [Research kickoff guide](research-kickoff.md)

Use the installed CLI from a consumer project. The
[run-snakemath skill](../skills/run-snakemath/SKILL.md) gives a host-neutral
research workflow. Make that skill and the public source checkout available
to the chosen host. Run the host in the consumer directory, with the selected
environment's `snakemath` on PATH. Verify the host can run `snakemath --version`
and `snakemath workflows`. A manual researcher can use the same interface.

## Split responsibilities

1. The operator selects the source commit and exact statement, scope and
   closure target. Freeze proposed joint or alternative routes and a shared
   local budget. Then give the producer the selected card.
2. The coordinator reserves the attempt and records its identity. The host
   supplies only the selected inputs, card, reservation and output contract
   to each producer. It supervises the external process and retains its result.
3. The reviewer looks at the result, source and expected coverage. They run
   a distinct check or review the mathematical argument, then write a separate
   review bound to the exact return.
4. The coordinator checks the pair and submits it. They separately select
   admissions. They can then inspect grounded and open facts, use a proposed
   follow-up, or author a bounded extension.
5. The recipient selects the exact original campaign and checkpoint and
   verifies the resulting packet. Any remaining mathematical assumptions
   travel with the evidence.

Keep scratch producer paths and review paths distinct. Give each participant
write access to their part of the handoff. When a result is incorrect, preserve
its bytes and rejection. When an attempt outcome is unknown, use
[recovery](recovery.md) on that attempt before any retry.

## Host contract

The CLI emits JSON on standard output and diagnostics on standard error.
Capture the exit status and any selected output paths. Treat nonzero status
as an incomplete or rejected operation, and check the exact diagnostic.
Retain campaign, card, attempt, return, review and checkpoint identifiers
in the host's log. Preserve the original files.

Producer methods and skills can differ across cards. Snakemake applies the
supplied local operations. Execute mathematical code in the chosen external
runner with the card's actual constraints. Handle any further credentials
or resource authorization in that runner or host.

Use the [research example](../examples/research/run.py) to rehearse the
handoff. See [attack cards](attack-cards.md) for the reservation envelope,
[returns](return-contract.md) for files, and [packets](evidence-and-packets.md)
for the recipient.
