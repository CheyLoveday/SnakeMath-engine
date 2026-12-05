# Architecture

SnakeMath records bounded mathematical work in a project-owned Mathfile, a local
allocation, and portable packets. Start with the [quickstart](quickstart.md)
and use the [campaign format](campaign-format.md) when authoring a project.

| Boundary | Records | Responsibility |
| --- | --- | --- |
| Mathematical dependencies | Claims, exact revisions, scopes, witnesses and derivations | Compute which selected derivations can support the active claims |
| Operational dependencies | Attack cards, reservations, attempts and Snakemake jobs | Schedule local evaluation of selected returns and enforce journal accounting |
| Evidence provenance | Source lock, artifacts, reviews, admission policy, checkpoint and packet | Reproduce exactly what the assessment selected |

The core computes a least fixed point from jointly satisfied premises. It also
replays append-only events against one budget. The application layer reads the
project, verifies content, and builds deterministic outputs. The CLI and
installed Snakemake workflows call these same operations.

Independent producers or researchers design and execute mathematical methods.
They hand over bounded [returns](return-contract.md). Reviewers evaluate those
returns against their exact source, method and scope. The operator separately
selects the [admissions](admissions.md) used for synthesis. The source owner
determines mathematical acceptance.

A project can work without an agent framework or a remote service. Use the
[agent integration guide](agent-integration.md) for a host boundary and
[journal recovery](recovery.md) for an interruption. The library modules may
change during the alpha. Integrate through the CLI and versioned records.
