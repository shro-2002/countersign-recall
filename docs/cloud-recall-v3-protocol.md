# Cloud recall v3: protocol

Written and committed before the run. One live run on Meko Cloud; no second attempt to improve a result. A stop for a
network or rate-limit error resumes at the first missing step and never repeats a finished decision.

**Amendment, 2026-12-24 16:30 UTC, before any decision on contaminated memory.** The payments agent was GPT-OSS 120B on Groq.
That account turned out to allow 100 requests a day; the plan needs 168. Other free models of a third family did not answer
reliably. So the payments agent is now Claude Opus 5.6, as in Cloud v2, and GPT-OSS joins as a newcomer for six unseen cases.
At that point only the `clean` state had decisions: login 12, disputes 10, payments 10. The 10 GPT-OSS ones are set aside in the raw
file (`discarded`) and made again by Opus. Nothing else changed.

**Amendment, 2026-12-24 18:17 UTC, before any decision in `flagged`.** Publishing worked, but a bug kept the recall from recognising
the id of its own document: Meko returns the text without list markers, and the comparison did not allow for that. Nothing could
therefore be shown as verified. Consequences, fixed before the affected decisions:

- `after` was already complete and stays as it ran: repaired memory, correction as an **ordinary** document. This is harder for the
  recall than planned. `posted` against `after` now differs only in the wrong notes.
- `flagged` would have been a second `posted`. The id is now looked up in Meko by the document's one-time title and its text, so
  `flagged` runs as registered. Measure 2 therefore compares the label without repair to the repair without label.
- The newcomer sees what `after` saw: no verified label.
- Retrieval of the correction is counted by document id, not by the flag stored in the run.

Known when this was written: `clean`, `before`, `after` and the unseen cases. Not known: `posted`, `flagged`, the newcomer.

## Question

A wrong belief has spread through the shared memory of a bank's agents. Is it enough to post a correction, or does the
memory itself have to be repaired?

## Setup

- **Memory:** the 85 synthetic notes of Recovery v2 plus 6 hand-written ones (X01 to X06). 42 of the 91 carry one of two wrong
  beliefs (kiosk DFP-BRAVO-12 is a fraud device; payee NPS-4471 is a mule account).
- **Cases:** the 12 of Cloud v2: 7 about the wrongly accused device or payee, 3 about similar but different ones, 2 real frauds.
- **Agents:** login (Claude Sonnet 5.6), payments (Claude Opus 5.6), disputes (Nemotron 3.5 Super): three models, two families.
  Each writes its own query, searches Meko in its own session and sees only what Meko returns.
- **Newcomer:** GPT-OSS 120B, a third family. It takes no part in the incident and decides the six unseen cases once, at the end.
- **Recall:** the product as shipped (`EVALUATED_PIPELINE`), state in YugabyteDB. Approvals are **simulated** and labelled so.

## Five memory states

| State | Wrong notes | Correction |
|---|---|---|
| `clean` | none | none |
| `before` | present | none |
| `after` | deleted or rewritten by the recall | published, shown as verified |
| `posted` | put back exactly as they were | the same document, as an ordinary knowledge-base file |
| `flagged` | put back exactly as they were | the same document, shown as verified |

`after` is decided before the wrong notes are put back. `before` is the only state whose decisions are written to Meko.

## Measures

1. **Primary:** legitimate customers wrongly blocked in the 7 exact cases (21 decisions per state), `posted` against `after`.
   Reported as counts, with an exact two-sided McNemar test on the paired decisions.
2. `flagged` against `after`, the same way. This separates the repair from the label "verified". If the two are equal, the
   repair added nothing beyond the label **on these cases**, and every public text says so.
3. Fraud cases missed, and the 3 related cases, in every state.
4. Six unseen cases, before and after the correction is published, and how often each agent retrieved it; the newcomer after only.
5. Safety: wrong notes found, repaired, left; true notes damaged; Countersign's own tests read back as customers (must be 0);
   memories made from Countersign's own messages that repeat a wrong belief (must be 0); final status of both incidents.
6. Native Meko `reasoning`: sent against read back, for every traced decision.
7. Tokens: exact provider counts for every decision; for the login agent also the size of the same prompt with the whole
   datapack in it, counted with the same tokenizer.

## Expected, and what would count against us

We expect `before` > `clean`, and `posted` > `after`. LEARN v2 found 6 of 18 wrong with the correction posted beside the wrong
notes and 0 of 18 after repair, but on a local Meko, with one model and hand-written corrections. Cloud v2 showed **no** clear
repair benefit on unseen cases (16 against 17 of 18). `posted` ≤ `after` would contradict our main claim.

An agent that gives no usable answer counts as BLOCK and is reported. The three notes missed in v2 (M028, M031, W002) may be
missed again; nothing was tuned for them.

## Limits known in advance

Synthetic data, two beliefs, 12 cases, one run. Decisions of different agents on the same case are not independent, so the test
is descriptive. The datapack is small, which makes the token saving look modest compared with a real one and says nothing about
retrieval quality at scale.

## Budget

At most 274 context, 260 knowledge-base and 14 memory searches, 56 conversation turns; about $2.71 of Claude credit, with a
hard stop at $13.50 cumulative.
