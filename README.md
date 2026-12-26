<h1 align="center"><img src="docs/images/banner.svg" alt="Countersign Recall: incident recovery for AI memory" width="100%"></h1>

<h3 align="center">Faulty parts get recalled. False beliefs should be too.</h3>

<p align="center">When a note that AI agents share turns out to be false, Countersign finds it,<br>repairs it in words a person approved, and keeps the record.</p>

<p align="center">
<a href="https://shro-2002.github.io/countersign-recall/"><b>Interactive demo</b></a> ·
<a href="https://shro-2002.github.io/countersign-recall/#/overview?story=decision&step=1"><b>2-minute walkthrough</b></a> ·
<a href="https://youtu.be/v3hfkzR-OqY"><b>Demo film, 4:49</b></a> ·
<a href="docs/submission/Countersign_Recall_Pitch_Deck.pdf"><b>Pitch deck</b></a> ·
<a href="docs/submission/evidence-package.md"><b>Evidence</b></a>
</p>

<a href="https://shro-2002.github.io/countersign-recall/"><img src="docs/images/dashboard.png" alt="The dashboard. An agent answered PENDING although the advisory was withdrawn. A map shows the false note in Meko's shared memory that the agent had read." width="100%"></a>

<p align="center"><sub>Recorded runs, no sign-in. Not a production service.</sub></p>

## The problem

AI agents share memory. When a shared note is false, every agent that finds it can repeat it. A correction helps the next answer. But the false note stays, and the correction alone does not show who had read it or who approved the change.

**A real case:** we asked an agent about CVE-2026-33817, a public security warning. It said **PENDING**, a fix is still to come. The warning had been **withdrawn** months before, as a false positive. The agents share their memory in [Meko](https://docs.mekodata.ai), and the trace there named the agent's reason: a note from a public instruction file for AI coding agents.

## Four results, each with its limits

<table>
<tr>
<td width="50%" valign="top">
<h3>0 of 4 → 4 of 4</h3>
<b>Right answers after the first incident was repaired.</b><br>
Two test agents, two questions each. Before: two wrong, two "unknown". They had read both the repaired note and the published correction, so the run cannot say which one helped. They are told to trust a verified correction, but not that there is one.
</td>
<td width="50%" valign="top">
<h3>7 of 8</h3>
<b>Right answers by Claude and Codex from one Meko memory.</b> Without it: 0 of 4.<br>
Second incident, before any repair, from a note that was already right: shared context, not learning. Two of the searches also returned earlier test answers.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<h3>13.7 seconds</h3>
<b>To rebuild a killed recall from Meko.</b><br>
Second incident. Killed while it waited for a person; same laptop, empty folder. It found no approval, so it asked again. Nothing was done twice.
</td>
<td width="50%" valign="top">
<h3>17 of 17 steps</h3>
<b>Of the first incident restored from Meko into YugabyteDB AMP,</b> with both approvals.<br>
After the run, in a standalone cluster. Not the AMP inside a Meko datapack.
</td>
</tr>
</table>

**What went against us:** a trusted correction alone gave right next answers just as often, in every comparison we made. Countersign adds the repair and the record.

## How it works

<img src="docs/images/architecture.svg" alt="Architecture. Meko is in the middle: shared memory, decision traces, knowledge base and artifacts. Public instruction files are loaded into it; test agents, Claude and Codex read from it. Countersign works in four phases: contain, remediate, learn, prove. A person approves the exact new text. A ledger outside Meko keeps note versions, approvals and an audit chain. After the run the first incident's ledger was rebuilt from Meko in a standalone YugabyteDB AMP cluster." width="100%">

[The parts in detail](docs/submission/architecture.md)

## Two real incidents

| | bbolt, CVE-2026-33817 | deepmerge, CVE-2026-93753 |
|---|---|---|
| **Repaired** | 4 stale working copies | 3 stale working copies; a fourth was already right |
| **New text by** | The owner, with AI assistance | The program |
| **Approved by** | The owner, word for word. **No person approved the notice** published with it; the model checked it | The owner, word for word: the Japanese texts with a machine translation, and the notice |
| **Right answers of our test agents** | 0 of 4, then 4 of 4 | 10 of 10 before and after: no gain |
| **Closed as** | Recovered, in the second run | **Partially recovered** |

**Why only partially:** four notes that Meko had learned from our own messages were still flagged, and no person had confirmed the file that was already right. Separately, the repairs [lost some useful security advice](docs/approval-record.md#what-the-deepmerge-repairs-changed-besides-the-claim).

The public files are unchanged. [Our correction for the first](https://github.com/o11y-dev/opentelemetry-skill/pull/132) was open and not reviewed on 27 December 2026.

## More than observability or a correction

| Can you say… | Countersign | Observability | Correction notice |
|---|---|---|---|
| the next answer is right? | Yes | Not its job | Yes |
| the false note is repaired? | Yes, where found | No | No, it stays |
| what the note said when it was read? | Yes, by version | If it was logged | With a log search |
| which past decisions had read it? | Yes, on invented bank data | If reads are traced | With a log search |
| who approved which words? | Yes | No | No |

Our own reading; we ran no other product. [What others do, and where they are stronger](docs/competitive-differentiation.md).

## Built on Meko

What agents read, the reasons they gave, the published corrections and the signed checkpoints all live in Meko. [One query](docs/amp-ledger.md) joins them with our ledger, a database of note versions and approvals: what did the note say when the agent read it, and who approved its change?

[Every part of Meko, and how strong the proof is](docs/submission/meko-evidence-matrix.md)

## Challenge 07: Show Your Work

| Asked | Where |
|---|---|
| Explain a decision within two minutes | [The walkthrough](https://shro-2002.github.io/countersign-recall/#/overview?story=decision&step=1): six steps. Not timed with readers |
| Traces for ten or more decisions | 36 for each incident at an [invented bank](docs/results-in-full.md#the-larger-test-two-incidents-at-an-invented-bank) |
| An audit report from trace data | [A real one](docs/live-run-report.md), stored in Meko and read back |
| Resume a failed run | The killed recall above |

## Check it yourself

With [uv](https://docs.astral.sh/uv/) and Python 3.12. No keys, no cost.

```bash
uv run python scripts/validate_claims.py      # 22 claims, recomputed
uv run python scripts/reconcile_approvals.py  # approved words = repaired files
uv run python scripts/demo_server.py          # do a recovery, on recorded answers
```

**For judges:** [quick start](docs/submission/judge-quickstart.md) · [every claim of the film](docs/submission/evidence-index.md) · [evidence per criterion](docs/submission/rubric-evidence-summary.md) · [approvals and files](docs/approval-record.md) · [results in full](docs/results-in-full.md)

## What we do not claim

Two incidents show that it can work, not how often. The one person who approved also built it. Nobody was shown to be harmed, and **no independent usability test with people has been done**. [All limits](LIMITATIONS.md)

---

<sub>An entry for [ContextCon](https://www.hackerearth.com/lp/challenges/contextcon#challenge-7), Challenge 07. Not related to `countersign`, an earlier payments project of the same owner. [Apache License 2.0](LICENSE); data folders keep their authors' terms, see [NOTICE](NOTICE).</sub>
