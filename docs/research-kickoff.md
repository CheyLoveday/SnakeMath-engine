# Start a SnakeMath research campaign

Give the preparing agent the research brief and ask it to fill the
[paste-ready kickoff prompt](research-kickoff-prompt.md). The preparing
agent gathers and checks the input package. The receiving SnakeMath
controller runs the requested research mode and keeps the evidence.

## 1. Ask the first agent to prepare the handoff

Give the first agent this instruction and make the template available in its
host. Add the actual attachments, locations and permissions beneath it.

> Read the supplied research brief and the SnakeMath research kickoff
> template. Prepare the handoff for a fresh SnakeMath controller. Extract
> the exact target, identify the first mathematical decision worth testing,
> and build the smallest source and evidence package that can support it.
> Check actual access and pin the sources you use. Return the completed
> kickoff prompt, an inventory of the files to attach or make accessible,
> and any missing input that blocks the first round. Carry optional or later
> suppliers as leads. Stay within the preparation actions I authorize.

Give the agent enough to establish these items.

| Prepare | What the receiving agent needs |
| --- | --- |
| Exact target | Owner, statement, quantifiers, domain, assumptions, boundary cases and acceptance test. Give conditional variants, finite checks and supporting lemmas distinct identities. |
| Source inventory | Exact commit and path or immutable archive and digest, with the actual primary bytes available to the receiving host. Identify the relevant statement, its scope and the receiving bridge. A moving branch or earlier report is a starting locator. |
| Evidence and frontier | The latest selected derivations, review scope, proof map, prior failed routes and first open dependencies. Include a positive and an adverse control for the first decision. List any unavailable critical member and what it blocks. |
| Execution envelope | Choose the mode, output location, shared round and attempt limits, allowed tools and effects, and whether real delegation is authorized. Include who can review and who can select admissions or make source-owner decisions. |
| Native state | For a new governed run, identify the consumer directory, selected engine pin and separate allocation directory. For a resume, give the exact existing Mathfile and members, original authority path, checkpoint, admissions and any unfinished attempt IDs. |

Keep the filled prompt concise. Put a long closure map, source register or
earlier report in attachments. For each supplier, explain what it might
establish about the target and what remains needed for the transfer. Verify
receiving-host access especially when the source is private. Use the
selected access mechanism without placing credentials in prompt text.

## 2. Send the filled prompt to the controller

Paste the filled template into the chosen SnakeMath chat or agent and attach
the actual inputs, or supply paths that its host can read. In a ChatGPT
workspace, upload the packet or expose it through a selected connector. In
a shell-enabled agent, use a shared working directory or a local copy. Load
`run-snakemath` and the needed ODskills if available. Pick one mode.

| Mode | First expected result |
| --- | --- |
| `PREPARE` | A verified starting inventory, draft closure map and first cards, or the exact missing dependencies. |
| `START` | A preflight followed by the first authorized mathematical attempt and a recorded next decision. |
| `RESUME` | Reconciled checkpoint, policy and unfinished attempts, followed by the next authorized obligation. |

For a multi-round campaign, name a substantive objective for the first
round. Later rounds can develop promising routes, combine compatible
results, address remaining coverage, and independently review the strongest
claim. Let evidence change their order and content. State the total budget
and how to stop if further progress depends on an unavailable input. To try
the process on a new topic, one small round is enough to check the setup.

## 3. Check the runtime when native execution is requested

From the selected consumer folder, use the actual executable for that host.

```sh
snakemath --version
snakemath workflows
snakemath --mathfile ./Mathfile.yaml --authority ./authority validate
snakemath --mathfile ./Mathfile.yaml --authority ./authority plan
```

The last two commands assume a prepared governed Mathfile and its selected
authority directory. `init` writes a v1 starter. For a new governed campaign,
prepare the v2 source lock, members, budget, allocation and first cards.
The small [governed parity example](../examples/parity/governed.py) shows
the inputs being constructed from pinned bytes. A planned card does not
reserve an attempt. [Installation](installation.md) · [Campaign format](campaign-format.md) · [Reservations](attack-cards.md)

Once the selected attempts have produced returns and separate reviews, check
the pairs before applying the round. Substitute the actual round identifier
and directories for the example names.

```sh
snakemath --mathfile ./Mathfile.yaml --authority ./authority run \
  --round ROUND --submissions ./returns --reviews ./reviews --dry-run
snakemath --mathfile ./Mathfile.yaml --authority ./authority run \
  --round ROUND --submissions ./returns --reviews ./reviews
snakemath --mathfile ./Mathfile.yaml --authority ./authority frontier \
  --target OWNER/CLAIM --admissions ./admissions.json
```

The frontier command above assumes an explicit admission selection. Omit
`--admissions` when assessing with no selected admissions. Review findings
before using adaptive proposals. Resume a lost result via the original
attempt identity. [Return format](return-contract.md) · [Adaptive rounds](adaptive-research.md) · [Recovery](recovery.md)

Freeze the checkpoint and verify the resulting packet against the same
selection. If the round used the empty admission selection, omit
`--admissions ./admissions.json` from both packet commands. The checkpoint
and ZIP paths below are new output paths.

```sh
snakemath --mathfile ./Mathfile.yaml --authority ./authority status \
  --checkpoint-out ./checkpoint.json
snakemath --mathfile ./Mathfile.yaml packet export ./finding.zip \
  --checkpoint ./checkpoint.json --admissions ./admissions.json
snakemath --mathfile ./Mathfile.yaml packet verify ./finding.zip \
  --checkpoint ./checkpoint.json --admissions ./admissions.json
```

Keep the original Mathfile, members, checkpoint, admissions and digest with
the verified packet. [Packet verification](evidence-and-packets.md)

SnakeMath v0.1.0a4 includes `work capture` for a finding collected before
a Mathfile exists. Run `snakemath work --help` on the receiving host to see
which operations it supports. With a3, use the governed commands above.
A host without the CLI can return ordinary-file evidence and a runnable
handoff. [Optional work loop](work.md)

## Small example to fill in

Start with the claim “Exactly two integers in the closed interval 0 through 3
are even.” Pin the statement source and state that the exact domain is finite.
The first card enumerates all four integers. A reviewer checks the list by a
different direct argument, and an adverse control extends the upper endpoint
to 4. Return the exact list, coverage, review, and the frontier after selecting
the checked result. With one authorized round, stop there. Use the
[quickstart](quickstart.md) for the complete runnable finite selection.
