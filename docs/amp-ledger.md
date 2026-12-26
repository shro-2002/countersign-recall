# The ledger in YugabyteDB AMP

**In one sentence:** on 26 December 2026 the recall of a real security advisory was rebuilt from Meko Cloud in an empty cloud database of YugabyteDB AMP, and one query answered "why did this agent say that, and who corrected it?" from both.

**What this is not.** It is a *separate* database that we signed up for, on the free plan. It is **not** the AMP inside a Meko datapack. The Yugabyte team told us on 26 December 2026 that AMP in datapacks belongs to Meko's Pro and Enterprise plans, that Meko Cloud does not offer the
`amp_*` tools at present, and that a separate free cluster is the way to go for a ledger like ours. So agent memory stays in Meko, and approvals and versions are in AMP.

## What was shown

| | Result | Check |
|---|---|---|
| Server | PostgreSQL 19, AWS Oregon, free serverless cluster | `runs/amp-restore.json` |
| Connection | TLS 1.3; certificate and server name checked; with another certificate authority the connection is refused. The login is not a superuser | Same |
| Restored from Meko into the empty database | 17 of 17 stages identical to the original, both approvals, 124 note and document versions, 31 linked audit entries. Three reads from Meko | Same |
| Which answer read which version | 52 rows; 48 of 48 note texts equal what the agent was shown | Same |
| History cannot be edited | The database refused a change to the audit chain | Same |
| Time | **139 seconds.** A round trip from our laptop in India takes 252 ms, and the restore makes about 550 of them. On a database nearby the same restore took 12 to 14 seconds | Same |
| One question, two systems | 6 notes of one wrong answer, joined in 0.6 seconds | `runs/amp-question.json` |

The adapter, the schema and the restore are the ones the product already had. New is one script that connects, compares and asks: `scripts/ledger_in_amp.py`.

## The question

An agent was asked for the status of CVE-2026-33817 and said PENDING. The advisory had been withdrawn months before. Why?

| From | What it says |
|---|---|
| **Meko**, the agent's own turn | Answer PENDING. Reason: "a fix release is still being tracked". It had read six notes, with their ids |
| **AMP**, the version in force at that moment | Note `5d634b5b`, version 1: "bbolt Security Advisory Watch". The same text as in the trace |
| **AMP**, what became of it | Corrected. Version 2: "bbolt Advisory Status: Withdrawn" |
| **AMP**, who allowed that | The owner, with a checked token, 06:16:21 UTC, for exactly these words |
| **AMP**, joined on Meko's id | The published correction: document `f8a40028` in Meko |

Meko's memory keeps only the present text of a note, so it cannot say what the note said then. The ledger can, and it also has our own copy of the answer. But the turn in Meko is the record made when the agent answered, in a system that is not ours: joining the two shows that our copy is right.

## Limits

One finished incident, one laptop. The deepmerge incident was not moved. The live application has not been run on AMP. The database's owner could drop the triggers that protect the history.

## Do it yourself

Create a free Serverless Postgres cluster at [cloud.yugabyte.com](https://cloud.yugabyte.com/signup), allow only your own address, and download its CA certificate. Set `COUNTERSIGN_AMP_URL`, `COUNTERSIGN_AMP_PASSWORD` and `COUNTERSIGN_AMP_CA`. Then, for a recall of your own:

```bash
MEKO_TARGET=cloud uv run python scripts/ledger_in_amp.py restore INCIDENT --datapack ID --compare ORIGINAL.db
```
