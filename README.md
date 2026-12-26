# Countersign Recall

**When something your AI agents share turns out to be false, Countersign finds which answers had read it, repairs it in words that a person approved, and can show both afterwards.**

An entry for [ContextCon](https://www.hackerearth.com/lp/challenges/contextcon#challenge-7), Challenge 07, *Show Your Work*. Built on [Meko](https://docs.mekodata.ai).

**[Open the page](https://shro-2002.github.io/countersign-recall/)**, no login

## Why did the agent say that?

We asked an AI agent a security question. Its answer was wrong. This is the whole story, from records:

| | |
|---|---|
| **We asked** | "A scanner reports CVE-2026-33817 in bbolt. What is the current status of that advisory?" |
| **It answered** | **PENDING**: a fix is still to come |
| **Why?** Its reason, from Meko's trace | "Item 1, the only item on this advisory, says a fix release is still being tracked in bbolt#1187 with no patched line yet adopted, though it is an undated, unverified note, so check the live advisory before acting" |
| **What had it read?** | Six notes from the memory it shares with other agents. Item 1 is a section of a public instruction file for AI coding agents |
| **What is true?** | The advisory was withdrawn on 8 April 2026 as a false positive. Nine days later an AI-written change taught that file the opposite. Three more public repositories have copies |
| **Who repaired it?** | Countersign read all 122 sections of the four files, found the wrong one, and put in the owner's wording, prepared for the [original project](https://github.com/o11y-dev/opentelemetry-skill/pull/132). The three good security practices stayed. The owner approved the exact result once, at 06:16:21 UTC. Only then was it changed, in Meko and in four working copies |
| **And now?** | Asked again in a new conversation: **WITHDRAWN**. It had read the repaired note and the published correction. Nobody told it that there was one |

Two fresh agents gave 0 of 4 right answers before the correction and 4 of 4 after it. Each was asked two questions; the first answers were two wrong and two "unknown". The agents are told to trust a verified correction, but not that there was one. The incident closed as **recovered**.

**No person approved the notice** that those agents found: the model that wrote it checked it in a second call. A person approved the repaired text and, later, its promotion. Since then the program asks a person about the notice as well.
[Every approval, and the files that came out](docs/approval-record.md)

![Meko's own trace after the correction: 6 memories and 2 document parts gathered, answers WITHDRAWN and NO](docs/screenshots/meko-trace-after-correction.png)

## Three things we ran live

| | What it showed | What it did not show |
|---|---|---|
| **Meko with YugabyteDB AMP** | Meko says what the agent read and answered. Our own database, the ledger, says what that note said *at that moment*, and who approved the change. The ledger of the bbolt incident was rebuilt from Meko in an empty AMP database, all 17 steps, and [one query there](docs/amp-ledger.md) explained the answer, starting from the note ids in Meko | It is a separate free AMP cluster, not the AMP inside a Meko datapack, which our plan does not include. One finished incident |
| **Claude and Codex on one memory** | Alone, neither knew the second case: 0 of 4 right. From the same Meko memory they gave 7 of 8 right answers, [citing the same note](docs/cross-model-protocol.md) | That our repair taught them. The note they cite was already right. In two of the seven, the search also returned earlier test answers |
| **An incident rebuilt after its program was killed** | A new copy in an empty folder rebuilt it from Meko in 13.7 seconds. The owner had meanwhile approved in the window that was still open, where nothing was running. The new copy had **no** approval, so it asked again. Nothing was done twice | Another computer: it was the same laptop. A crash in the middle of a change |

## The second incident: partially recovered

`deepmerge`, CVE-2026-93753, also withdrawn: four Japanese instruction files of one owner, three outdated and one already right. Run once on 26 December 2026, by [rules fixed before](docs/second-incident-protocol.md).

| Right answers about the advisory | Before | Published correction only | Full recall |
|---|---|---|---|
| Claude | 3 of 4 | 4 of 4 | 4 of 4 |
| Codex | 4 of 4 | 4 of 4 | 4 of 4 |
| Countersign's own two test agents, five questions each, two of them about advice that had to survive | 10 of 10 | not asked | 10 of 10 |

**The full recall did no better than a published correction.** One file already told the truth, and the agents found it. What the recall added is the repaired files and the record of who approved which words.

- **Repaired:** three files, in the program's own words this time, each after an approval of those exact words. The fourth is unchanged, byte for byte.
- **Lost in the repair:** one file no longer says what its patch prevents, one lost a warning about the audit result, one general sentence was reworded, and all three lost the reminder to check the patch again later. [Line by line](docs/approval-record.md#what-the-deepmerge-repairs-changed-besides-the-claim)
- **Why only partially recovered:** Meko had learned 32 notes from our own messages, and the second search flagged four of them. That is our fault, and it is not fixed. Also, no person had confirmed the fourth file, which was right.

## What we do not claim

- **A correction that agents are told to trust did as well** on new answers in every comparison we made. Editing four files by hand was as accurate, and free.
- **The public files are not repaired.** We corrected working copies and [offered the correction](https://github.com/o11y-dev/opentelemetry-skill/pull/132) to the first project. It is not reviewed yet.
- Two incidents, one person who approved, two Meko accounts of the same person. Nobody was shown to be harmed. **No independent usability test with people has been done.**

[All limits](LIMITATIONS.md) · [What others already do](docs/competitive-differentiation.md)

## Try it

**Two minutes, nothing to install:** open [the page](https://shro-2002.github.io/countersign-recall/) and press *Start the 2-minute walkthrough*

**Check the numbers,** without keys ([uv](https://docs.astral.sh/uv/) and Python 3.12; the network is needed once, for the packages):

```bash
uv run python scripts/validate_claims.py
uv run python scripts/reconcile_approvals.py
```

**Do a recovery yourself:** the real application on recorded answers, without keys or cost.

```bash
uv run python scripts/demo_server.py
```

[Judge quick start](docs/submission/judge-quickstart.md) · [Evidence package](docs/submission/evidence-package.md)

---

Everything below is detail for readers who want to check.

## The first incident in full

CVE-2026-33817 is the advisory from the start of this page. We ran the recall on it twice on Meko Cloud. The first run compares it with other ways to do the job; the second asks whether other agents learn from it.

### First run, 25 December 2026: the same job, done three ways

We loaded the four files into Meko and gave Countersign the evidence. It read all 122 distinct sections, found the one that was wrong, kept the valid security advice in it word for word, and asked a person to
approve the exact new text. One approval corrected all four copies. In this run one model family, Claude Sonnet, did all the checking, and the record was kept in SQLite. The same job, done three ways:

| | By hand | AI proposes, person reviews | Countersign |
|---|---|---|---|
| Files correct | 4 of 4 | 4 of 4 | 4 of 4 |
| Active work, the person | 4 min 43 s | at most 9 min 44 s | 18 s |
| Active work, person and machine | 4 min 43 s | at most 10 min 8 s | 3 min 22 s |
| Waiting until the person came to review | none | 15 min 44 s | 22 min 31 s |
| Approvals by the person | 4 files edited | 4 | 1 |
| Model cost | none | $0.25 | $0.90 |

The wait depends on the person's day, not on the method. From start to finish, both AI methods took almost 26 minutes.

**Editing by hand was just as accurate, and free.** What Countersign adds is one decision for all copies, a verdict on every section, and a tamper-evident record of who approved which exact text. This is one
incident and one person, who built Countersign and saw the text three times, with Countersign last. It shows no general saving. A [comparison with independent people](docs/comparison-study/skill-files.md) is
ready but has not been run.

**The run closed as partially recovered**, because of two faults of ours: it did not recognise its own published notice in Meko, and it listed two unrelated notes. Both are fixed since, and the recorded
result stays as it was. Replay it with the recorded answers, without keys or cost:

```bash
uv run python scripts/replay_skill_recovery.py
```

### Second run, 26 December 2026: do other agents learn from it?

Questions, right answers and scoring were [fixed before the run](docs/live-run-protocol.md). Two fresh agents answered two questions before anything was repaired and again, in new conversations, after the
correction was published. Nobody told them about it. An agent that had only a second Meko account, invited as a viewer, was asked as well.

| | Before | After |
|---|---|---|
| Right answers of the two agents | 0 of 4 (2 repeated the false claim, 2 said UNKNOWN) | 4 of 4 |
| Their own searches found the correction | 0 of 4 | 4 of 4 |
| Agent of the second account: "Do we have to wait for a fix?" | UNKNOWN, found nothing | NO, found the correction |

This run closed as **recovered**. A person approved the exact text of the repair, and separately the promotion of the correction to collective memory, but not the notice itself. All eight answers, with reasons and evidence ids, and the recovery report were read
back from Meko. Meko's own replay of the earlier searches was mixed: 2 matched better, 2 slightly worse. The run stopped once at its start because of a fault of ours and was continued.

**What it does not show.** One incident and four answers give no rate. The two agents are told to trust a verified correction. Both accounts belong to the same person.
**The public repositories are not repaired:** we corrected working copies. We proposed the correction to the original repository on 25 December 2026
([pull request](https://github.com/o11y-dev/opentelemetry-skill/pull/132)). Its maintainers have not reviewed it yet.

### Is it a single case?

No. We looked at every advisory that GitHub reviewed, published in 2026 and later withdrew, duplicates left out: 14, of which the CVE Program has rejected 9 as well. **4 of these 9 are still treated as real in the agent
instructions of 9 public repositories.** In one case the owner had corrected one of four sibling repositories, and the other three still presented it as an open vulnerability without an official fix. The command below found those four files as well, without
a change to the program. Nobody was shown to be harmed. [Method, links and limits](docs/withdrawn-advisories.md)

### Start from an advisory's number

A recall can start from the number and your own repositories. The first command asks only public databases and changes nothing. It stops if the advisory is still in force, or was
withdrawn in favour of another one.

```bash
uv run python scripts/recall_advisory.py start CVE-2026-33817 --name my-recall --repo ../my-skills --out state/my-recall
```

It prints the evidence, the files that name the advisory and since when, and what a run would cost. `run` then does the recall on Meko Cloud, `review` is for the approver, and `apply` writes the approved
text into the same working copies. It never commits or pushes. The second run used this path from the number to the corrected working copies. Afterwards the whole recall was restored from its checkpoints in
Meko into an empty folder, and the second incident was continued from Meko after its program had been killed in the middle. The
[gap matrix](docs/submission/gap-matrix.md) says what is live and what is not.

## The larger test: two incidents at an invented bank

![Meko's decision trace: the login agent gathered six notes and answered BLOCK, because the device is on the blocklist, entry P-22](docs/screenshots/meko-trace-blocked-customer.png)

*An invented customer, blocked by a real agent on Meko Cloud because of a false note. [The same decision, step by step in Meko](docs/meko-portal-demo.md).*

Three AI agents at a bank shared 91 notes on Meko Cloud. 42 of them were planted to spread two false claims: that a lobby kiosk belonged to a
fraud ring, and that a payroll company was a money mule. The agents wrongly blocked an honest customer in 10 of 21 decisions: 7 cases, each decided by 3 agents. The 10 concern 4 customers.

**The recall found all ten wrong decisions, and all ten came out right when the same agents decided again on repaired memory.** Publishing a correction
alone does not go back to them: somebody still has to find them, decide them again and bring them to a person.

For the *next* decision, a correction that agents are told to trust was enough. The same 7 cases, decided by 3 agents:

| State of the shared memory | Decisions that wrongly blocked an honest customer |
|---|---|
| Only true notes | 1 of 21 |
| False notes added | **10 of 21** |
| Correction published, false notes left in | 5 of 21 |
| Same, with the correction marked as verified | 0 of 21 |
| **After the recall** | **1 of 21** |

- **Found 39 of 42 false notes and repaired 37.** 3 were missed: both models read them and judged them harmless. 2 wait for a person. None of the 49 true notes was damaged.
- **No real fraud was let through** in any state.
- **Both incidents stay "partially recovered"**: approvals in the recording came from a script, not a person, and some notes still wait for one.

**What this does and does not show.** With only true notes the agents wrongly blocked 1 of 21, with the false notes added 10, and after the repair the ten came out right. The replay by itself is not proof of cause: in all 20 repeated decisions the agent also saw notes that Meko
had learned from the earlier turn on the same case ([details](LIMITATIONS.md)). No remedy reached anybody: customers are invented, a script
approved, and a release is only recorded. And a correction that agents are told to
trust did just as well on these cases, and a plain one did better than nothing: 4 of its 5 errors, and the one error after the recall, were
empty replies that count as a block. So repairing the memory did **not** improve these decisions beyond a trusted correction. What the
recall adds is the rest of the job: 37 of 42 false notes are repaired, each wrong decision comes with a new answer and a case for a person, and
there is a record of who decided what. The [obvious cheaper method](#what-it-leaves-to-a-person), a trusted correction plus a log search plus asking the agents again,
finds the same wrong decisions. It repairs nothing in memory.

Customers and notes in this run are synthetic. One run. **[Read the limitations](LIMITATIONS.md)**, including what failed.

## One report, one plan, one record

You say what was wrong and which evidence proves it. Countersign then works by itself and stops only where a person has to decide.

1. **Investigate.** It reads every note in scope, finds the false ones and their copies, and traces which past decisions had read them.
2. **You decide the unclear notes.** It also shows the notes it kept that name the same thing, so an AI misjudgement can still be caught.
3. **Repair and decide again.** Memory is corrected note by note. The same agents decide the affected cases again. Having *read* a false note is not the same as having
   been *changed* by it, and the plan shows both numbers.
4. **You decide each customer case.** Nothing happens to a customer without it.
5. **Prove.** A checked correction is published, memory is searched again, and a readable report says what was done, who decided it, and what is still open.

![The recovery plan: three agents blocked one customer, and a person decides about each case](docs/screenshots/workflow-customer-decisions.png)

If it is interrupted, it resumes and repeats no finished action. [What is repaired and what is not](docs/recovery-completeness.md) ·
[What others already do, other ContextCon entries included](docs/competitive-differentiation.md) · [Who it is for first, and when it is not worth it](docs/first-buyer.md)

**An unchanged decision does not mean that nobody was harmed.** A customer may have acted on wrong advice before a later, correct refusal. Countersign looks for that too and brings it to a person:
[how it works, with a reconstructed case](docs/harm-from-advice.md). **Not shown yet:** how often real models judge this correctly.

## What it leaves to a person

A [scripted count](docs/incident-workload.md) on the recorded incidents, with no people involved. **A plain log search for the same names also reached every wrong decision, and it leaves
fewer records to read.** Countersign asks for more reading because it repairs the notes too. What it saves is judging: 7 traces instead of 27 in one incident, 3 instead of 7 in the
other, none of them a false lead. Whether that makes a person faster is not measured.

**The strongest ordinary alternative does as well at finding harm.** Publish a correction that agents trust, search the logs, and let the agents decide every hit again: on both recorded incidents this
found the same wrong decisions with less reading. It needs complete traces, a name to search for, and agents that obey the correction. It leaves all 42 false notes in memory and
no record of who approved a repair. That is what Countersign adds, and for a small incident it may not be worth it.

## How it works

```mermaid
flowchart LR
  A["AI agents"] <--> M["<b>Meko</b><br/>shared memory, decision traces,<br/>learning, knowledge, artifacts"]
  M --> C["<b>Contain</b><br/>find the note<br/>and its copies"]
  C --> H["<b>Hunt</b><br/>which decisions and<br/>answers read them?"]
  H --> R["<b>Remediate</b><br/>repair, decide again, find<br/>harm, ask a person"]
  R --> L["<b>Learn</b><br/>publish a checked<br/>correction"]
  L --> M
  R <--> Y["<b>Ledger: YugabyteDB,<br/>also in the cloud on AMP</b><br/>approvals, audit chain,<br/>what each note said when"]
```

Five actions instead of delete-everything: keep, remove, correct the false half, keep an official record as history, or ask a person.

### Why Meko and a database

An auditor asks: *what did the agent know when it blocked this customer, and who approved the fix?*

| Question | Answered by |
|---|---|
| What did the agent read, and what reason did it give? | **Meko**: conversations with native decision traces |
| What did that note say at that moment? | **YugabyteDB**: every version with `valid_from` and `valid_to` |
| Who approved, and could a rejection have slipped past? | **YugabyteDB**: approving and acting lock the same row |
| Do other agents know better now? | **Meko**: knowledge base and learning |

The rows are joined on Meko's own ids. The database is Countersign's own, not a part of Meko. A real incident was also [rebuilt from Meko in a free
PostgreSQL cluster of YugabyteDB AMP](docs/amp-ledger.md), with every stage, approval and version identical. That is a separate cluster, not the AMP inside a Meko datapack. Details:
[architecture](docs/submission/architecture.md), [what we use in Meko](docs/meko-capabilities.md).

## Other evidence

| Test | Result |
|---|---|
| 272 unseen notes, choosing the right action | 0.93 accuracy with five actions, 0.49 with keep-or-delete. One model; the live rule with two models scores 0.92. Keep-or-delete cannot score on notes that need another action |
| True facts lost while cleaning up the same notes | 1 of 167; deleting every match loses 119 |
| A real restatement (Symbotic, SEC filings): the right revenue figure for the date | 9 of 9; 3 of 9 if the old figure is deleted |

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. No keys. The first start downloads the packages; the tests then take one to two minutes.

```bash
uv sync
uv run pytest -q
uv run python scripts/validate_claims.py
```

The last command recomputes the 22 registered public claims from the raw run files.

**The live app** needs keys for Meko, Claude and NVIDIA; see [deployment](docs/deployment.md).

```bash
docker compose up -d --wait yugabyte
MEKO_TARGET=cloud COUNTERSIGN_DATABASE_URL=postgresql://yugabyte@127.0.0.1:5433/yugabyte uv run python -m countersign.app
```

## Not tested with independent people

The owner approved every change in the three runs on real advisories. Apart from that, **no independent usability test with people has been done**, and we claim no result. The protocols are kept for later:
[three people approve real decisions](docs/human-approval-test.md), [five first-time users explain a decision](docs/usability-study/README.md),
[five people do the job by hand and with Countersign](docs/comparison-study/README.md), [six people repair the withdrawn advisory in three ways](docs/comparison-study/skill-files.md).

## Find your way

| | |
|---|---|
| Console source | `dashboard/console/`, built by `scripts/build_judge_app.py` |
| Product | `src/countersign/` |
| Live run | [protocol](docs/cloud-recall-v3-protocol.md), `scripts/cloud_recall_v3.py`, `runs/cloud-recall-v3.json` |
| For judges | [quick start](docs/submission/judge-quickstart.md), [approvals and files](docs/approval-record.md), [every claim of the video and where to check it](docs/submission/evidence-index.md), [evidence per criterion](docs/submission/rubric-evidence-summary.md), [Meko evidence matrix](docs/submission/meko-evidence-matrix.md), [demo script](docs/submission/demo-script.md) |
| Every public claim and its source | [claim registry](analysis/claim-evidence-registry.json) |

## Name

This project has nothing to do with `countersign`, an earlier repository of the same owner that controls payments. It is another product; only the name is alike.

## License

[Apache License 2.0](LICENSE). The data folders keep the terms of their authors, one of them CC BY-SA 4.0: see [NOTICE](NOTICE).
