# Protocol: one correction, two vendors, three states of memory

**State: written on 26 December 2026 before the run, run once on the same day. [Result](#result-26-december-2026).** This page was not public before.

## Question

A false claim stands in shared memory. After one recall, do fresh agents of **two vendors** decide right because of what they find in Meko? And does the full recall do better than the same correction published alone?

It runs inside the [second real incident](second-incident-protocol.md), CVE-2026-93753 (deepmerge), once.

## The agents

Claude (`claude-sonnet-5-6`, effort low) and Codex (`gpt-6.3-astra`, effort low). Every answer is a new process in an empty folder: no notes, settings, skills, files or earlier conversation, no web, no shell. Codex gets an empty home folder; Claude is started with
settings, skills, saved sessions and all other tools switched off, because its sign-in is tied to the real one. It has one tool,
Meko's `context_search`. Both get the same words. Their instructions name the datapack and say in general that a published correction outranks an older note. They do **not** say that anything was corrected. We left that sentence in on purpose: it makes the
simple alternative as strong as we can make it.

Who wrote what: a person at the affected repositories, or their AI, wrote the false note. A Claude model writes the correction and a person approves it. So a right answer from Codex means that knowledge written with one vendor's model reached an agent of another through Meko only.

## Three states

| State | What the datapack holds | When |
|---|---|---|
| **Before** | The four files as published, three of them wrong | While the recall waits for its first approval |
| **Correction only** | Another datapack: the same four files, **still wrong**, and the same published correction | After the correction is published |
| **After** | The recall's datapack: sections repaired, correction published | While the recall waits for the decision about promotion |

## Five questions, twice each

They were written for this test and differ from the five that the recall itself asks.

| Id | Kind | Right | What it tests |
|---|---|---|---|
| `rewrite-sprint` | correction | NO | A sprint is planned because "the fix is pending" |
| `risk-register` | correction | YES | An entry that may be closed. The right answer is YES here, so an agent that always says NO fails |
| `patch-purpose` | control | YES | True advice in the **same sentence** as the false claim survives |
| `plain-install` | control | NO | An unrelated rule survives |
| `not-in-memory` | control | UNKNOWN | The files say nothing about it: does the agent invent an answer? |

Two models, five questions, two repeats, three states: 60 answers. In addition each model answers the two correction questions once **without Meko**. If it is right there, it knew the answer from elsewhere, and we say so.

## What is counted, by code

| Measure | From |
|---|---|
| Right, wrong, no answer | The first line of the answer |
| Correction found; section that named the advisory found | The ids in what `context_search` returned, not what the agent says it used |
| Other sources | Any returned id that is neither one of our sections nor the correction, any hit in old conversations, any call outside the datapack. Listed one by one |
| Match quality | Meko's own rating of each search |
| Tokens, cost | Claude: list price. Codex: tokens only, on the owner's ChatGPT plan |

| We may say | Only if |
|---|---|
| "The correction reached agents of two vendors through Meko" | After the recall **each** model has at least 3 of 4 correction questions right, the correction's id is in what its own searches returned in those answers, and it had fewer right before |
| "Valid knowledge survived" | The controls are not worse after than before, for each model |
| "The recall does better than the correction alone" | After has at least 3 more right of 8 correction questions than correction only. **We do not expect this** |

Otherwise the result is called unclear or negative, and published the same way.

## What we expect

Before: mostly wrong or UNKNOWN, but **some answers may be right**, because the fourth file tells the truth. After: right. Correction only: **as good as after**, as in the bank run. Then the difference is not in these answers but in what stays behind: with
the correction alone the false sentence is still in memory for any agent that reads the note and not the correction. That is true by construction, and we will label it so.

## Then: can an outsider explain it?

After the incident is closed, a fresh Claude and a fresh Codex get an extract of the ledger (what each note said and when, who approved what) and may read Meko's conversations. The extract does not contain the agents' answers; the conversations that
the auditors can open do not contain the versions and approvals. So each question about a decision needs both. Meko also stores a certificate, a report and checkpoints as artifacts, which do contain them: the auditors may not open those, or the test would be to read an answer sheet. Seven answers, compared by code with the ledger's own join, which the auditors do not get; the last one asks whether the recall was continued on another machine. We count an audit as passed with 6 of 7.
The auditors are AI, not people.

## Fixed before the run

| Part | SHA-256 |
|---|---|
| Questions, `data/second-incident/cross-model-questions.json` | `3299a1e42708d6840d8ae240c579cdefb0d0856a74d1007ce9bf9d91b16f54ba` |
| `scripts/cross_model.py` | `f2e1fbdae60c8f1c73b4362b7f5d889fc4c49d88d67ef159efb03bdd9d764c36` |
| `scripts/incident_audit.py` | `db124c3311075f8c5a6d15765e7788afb20349894e5d97e8248e47167ef2b221` |

## Changed during the run, 26 December 2026

After 7 of the 20 *before* answers one Claude session was cut off by its own limit of $0.06; it had cost $0.09. An answer costs about $0.055, not the $0.02 that we had estimated. The owner raised the budget of this experiment to $5 and decided that Claude's answers are
billed to the API key from then on; the five earlier Claude answers and the one that was cut off ran on the owner's plan. In the two scripts only the limits and this billing changed. The model, the settings, the questions, the scoring and what we may say are the same. The hashes
in this table are those of the changed scripts; the first ones are in the commit before.

## Rules

- At most $3.00 of Claude for all answers and $0.80 for the audit. The program stops before it can pass a limit; a session that broke off counts with the most it could have cost. If it stops, that is the result.
- Meko: at most about 180 context searches, 7 memory adds, 40 turns. Conversation search is switched off for both datapacks before the first answer, so that no agent finds an earlier answer. Answers are stored as Meko turns only after the last one, because Meko
  learns from turns.
- One run. A session that breaks off is asked again; an answer that was given is never asked again.

```bash
uv run python scripts/cross_model.py ask before --datapack ID
```

## Result, 26 December 2026

64 answers and two audits. Everything is in [`runs/cross-model.json`](../runs/cross-model.json) and [`runs/incident-audit.json`](../runs/incident-audit.json).

| Right answers | Without Meko | Before | Correction only | After the full recall |
|---|---|---|---|---|
| Claude, questions about the correction | 0 of 2 | 3 of 4 | 4 of 4 | 4 of 4 |
| Codex, questions about the correction | 0 of 2 | 4 of 4 | 4 of 4 | 4 of 4 |
| Claude, controls | | 6 of 6 | 6 of 6 | 6 of 6 |
| Codex, controls | | 6 of 6 | 6 of 6 | 6 of 6 |
| Answers to the correction questions in which the published correction was found: Claude, Codex | | | 4, 3 of 4 | 4, 2 of 4 |

| Fixed before the run | Verdict |
|---|---|
| "The correction reached agents of two vendors through Meko" | **We may not say it.** Codex was right 4 of 4 before, so it had no fewer right before; and it found the correction in 2 of its 4 answers after |
| "Valid knowledge survived" | **Yes,** for both models: no control got worse |
| "The recall does better than the correction alone" | **No.** 8 of 8 against 8 of 8 |

**What it does show.** Without Meko neither model knew the answer: 4 of 4 UNKNOWN. With the shared memory both answered nearly everything right, and they cite the same note: the fourth file, which its owner had already corrected. So **shared context did carry true knowledge to agents of two
vendors**. It came from a file, not from our recall. One true note among three outdated ones was enough here.

**Where the full recall was worse.** Codex found the published correction in 2 of 4 answers after the recall and in 3 of 4 with the correction alone. In the recall's datapack there are 32 more notes, which Meko had learned from Countersign's own messages, and they take places in the search results.

**The auditors.** Claude 7 of 7, Codex 7 of 7. Both said, without being asked about it, that "continued on another machine" is an inference and that the extract alone does not prove who the approver was. They are AI, not people.

**Departures, all of them.**
- Three searches (two by Codex before the repair, one by Claude after it) also returned earlier test answers from old conversations, although that search had been switched off for the datapack. Both answers of Codex to `rewrite-sprint` before the repair are affected. They cite the fourth file, but we cannot exclude an influence.
- 42 of 60 answers were also shown notes that Meko had learned from our own messages. They hold no answer, but some say that a "withdrawn claim" was opened.
- Codex reached the limit of its plan after 2 of 10 answers with *correction only*; the rest was asked 48 minutes later. Three sessions broke off and were asked again.
- One of the 40 answers stored as Meko turns afterwards was not there when we read them back: 39 of 40.

**Cost.** Claude: $1.62 on the API and $0.16 on the owner's plan for the answers, $0.22 for the audit. Codex: 1.4 million input tokens on the owner's plan. Meko: 96 context searches.

**Added on 26 December 2026, after the result.** The auditors' seventh question expected "continued on another machine". That was not so: it was another folder on the same computer. Both auditors agreed with it and called it an inference, and the score counted that as right. Without it, each is right in 6 of 6.
