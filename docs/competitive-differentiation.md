# What already exists, and what we add

Read on 2026-12-25 from public pages. "Not described" means that we did not find it on the page we read. We did not install these products, and the
search was not exhaustive. We never claim to be the first or the only one.

| | AtMem 2.9.2 | memory-blackbox | Rubrik Agent Rewind | Arize Signal, LangSmith Engine | Credo AI | LangGraph | **Countersign** |
|---|---|---|---|---|---|---|---|
| Finds a bad memory and its copies | yes | yes, by origin | not described | not described | not described | not described | yes, also reworded copies |
| Shows which agents or sessions read it | yes | yes | tracks actions | tracks runs | tracks runs | tracks runs | yes |
| Undoes or blocks it reversibly | **yes** | **yes** | yes, for app data | proposes code fixes | remediation agents | goes back to a checkpoint | partly: deletion in Meko is final |
| Corrects the false half, keeps the true half | not described | not described | not described | not described | not described | not described | yes |
| Keeps an old official record as dated history | not described | append-only ledger | version history | not described | not described | checkpoints | yes |
| Decides each affected case again | not described | reruns a demo action | not described | reruns tests | not described | replay by hand | yes |
| A remedy and an approval for each customer case | not described | not described | approval for each revert | review of a pull request | human escalation | interrupts | yes |
| Signed or chained audit record | **yes** | **yes, signed** | yes | traces | yes | not described | chained, not signed |

Sources: [AtMem](https://github.com/aetna000/atmem), [memory-blackbox](https://github.com/lavkumarv/memory-blackbox),
[Rubrik](https://www.rubrik.com/blog/company/26/11/agent-rewind-undo-agent-action-keep-everyones-work), [Arize Signal](https://arize.com/products/signal/),
[LangSmith](https://info.langchain.com/agent-governance), [Credo AI](https://www.credo.ai/product).

## The closest projects

Four public projects describe large parts of the same loop. We read their pages on 26 December 2026 and installed none of them. All are small or research work, and all are earlier than ours.

| Project | What it describes | What it has that we do not | What we show that its page does not |
|---|---|---|---|
| [MnemoIR](https://github.com/DheerajPranav/mnemo-ir) | Impact of a bad memory, targeted repair, escalation, replay without the memory, a recovery report | An explicit graph of which memory was derived from which; the effects of a repair on other systems | A real contaminated public file; a person approving exact words; the correction found by other agents |
| [Kintsugi](https://github.com/Itz-Agasta/kintsugi) | Provenance across handoffs between agents, re-running only what changed, drafted corrections for refunds and e-mails | Handoffs between agents; a comparison with a run that never saw the bad source; a hosted live demo | Half-true notes corrected instead of masked; an approval for each consequence; a real incident |
| [ithlambelle/recall](https://github.com/ithlambelle/recall) | Finds which memory caused a harmful action by leaving memories out, then replays only the affected actions | A test of cause for each single memory, repeated on three models | Shared memory in a cloud service; publication of a checked correction; an audit record |
| [Dependency-guided rollback repair](https://arxiv.org/abs/2608.10502) (preprint) | A typed graph from memory to action, selective replay, support from independent facts | A benchmark of 150 cases with baselines | Work by people: review, approval, customer cases |

**So the loop itself is not new.** We have run no comparison against any of them and claim no better accuracy. What we can point to is one inspectable case on real files, from the report to an approved text to another
agent that finds it, and a record of who approved which words. The first of the four names shares a purpose with ours and the third shares the word *recall*; neither has anything to do with this project.

## Other ContextCon entries

Nine public entries, read on 26 December 2026: their code and their stored results, without running them. The table names what each one shows that we do not. It is not a ranking, and they may have changed since.

| Entry | What it does | Stronger than ours in | What we show that we did not find there |
|---|---|---|---|
| [Recall Notice (michnnd)](https://github.com/michnnd/recall-notice) | Security agents share a fact that has expired. Follows its copies, asks each past decision again without them, withdraws them | **Cause:** the saved context is asked again with one note, or all its copies, left out, with repeats as a control, on two models. It shows that deleting only the original changed 0 of 10 decisions | Copies that no link points to; half-true notes corrected; a person approving the exact words; a real case; another account finding the correction |
| [Recall Notice (Jdsb06)](https://github.com/Jdsb06/recall-notice) | Agents record what each decision rests on. A recall gives them a list of work to redo | A tool that other agents can connect to; it refuses new decisions that rest on a recalled fact | Finding what nobody linked; live model agents; a real case |
| [Countersign (Tharun2075)](https://github.com/Tharun2075/countersign) | Purchase approvals that learn from a person's override; revoking a lesson reopens the decisions that cited it | Setup on Meko's own Postgres (AMP); the SQL that an agent read is stored in its Meko message | Copies of a false note; approval of the repair itself; a real case. **The shared name is a coincidence** |
| [Already Solved](https://github.com/ToukoUrsin/already-solved) | Recognises repeated reports in YugabyteDB's issue tracker | **Real data:** 8,957 real issues in memory, 56 duplicates decided by maintainers, two baselines; a hosted app on AMP | A different job: past decisions and repair of a false belief |
| [OneWitness](https://github.com/duolaAmengweb3/onewitness) | Shares test methods, not verdicts, for judging package releases | Real software: 6 releases of 3 packages, judged with and without Meko | Recovery on real files; approval by a person |
| [IncidentTrail](https://github.com/kartikey54/incident-trail) | Incident agents reuse approved lessons only where the evidence fits | The widest use of Meko's tools that we saw, three runs with real models, a live alert | Going back to past decisions; repair of a false note |
| [Rearview](https://github.com/faazkhn/rearview) | A new fraud pattern is applied to the last 30 days of approvals | A clear money figure, on simulated attacks | It starts from a new pattern, ours from a false belief |
| [Mem-Immune](https://github.com/r-rai/contextcon-mem-immune) | Blames and quarantines a poisoned memory | A simple story of cause, quarantine and rule | Decisions made again by the agents; a repair in Meko itself |
| [Poisoned Well](https://github.com/shAsh-cy/poisoned-well) | Pauses an order when a note contradicts a company record | **Method:** 672 runs on three models, predictions written first, and an open report that its gate added no protection | Going back to finished decisions; repair of the note |

**What is left as ours, after reading them.** We found no other entry in this group that has all three: it starts from a real false claim in public files, a person approves the exact words of the repair, and an agent with only another
account then finds the correction. (In that run the person approved the repair, not the published notice: [record](approval-record.md).) Following copies and asking decisions again is **not** ours alone; Recall Notice (michnnd) does both, and its proof of cause is stronger than ours ([limitation 7](../LIMITATIONS.md)).

## The strongest alternative is not a product

It is a careful engineer with three ordinary steps: publish a correction that agents are told to trust, search the logs, let the agents decide every hit again. We
[counted it](incident-workload.md) against Countersign on both recorded incidents.

| | Correction, log search, ask again | Countersign |
|---|---|---|
| Wrong past decisions found | 10 of 10 | 10 of 10 |
| Decisions that wrongly block an honest customer afterwards | 0 of 21 | 1 of 21 |
| Records to read | fewer | more |
| False notes still in shared memory | 42 of 42 | 5 of 42 |
| An agent that reads memory without the trusted label | still meets the false notes: 5 of 21 wrong, 4 of them empty replies | meets repaired notes |
| Who approved each repair, in which words | not recorded | recorded, and later edits show |

**So why the whole workflow, if a correction does as well on the next decision?** Because the next decision is one of four questions in an incident. The others are: is the false belief gone
from the place where it lives, was everybody it touched looked at by a person, and can we show it later? A correction answers the first question only by asking every agent to obey it, today and
after every change of model or prompt. For a small incident, or one where nobody will ask later, the three steps are the better choice.

## Where others are stronger

- **AtMem** contains a bad memory with one command, reversibly, and reports results on its own public benchmark. Ours needs a review.
- **memory-blackbox** signs each record and can anchor it outside the machine. Our chain is hashed, not signed.
- **Rubrik** changes real business systems. We only record that a release was approved.
- **Signal and Engine** find problems by themselves. Countersign starts when a person reports one.

## What we can defend

> Correcting what agents know is not the same as resolving the incident.

From one report: find the false belief in the memory that several agents share, repair it note by note, let the same agents decide the affected cases again, and
bring each customer's remedy to a named person, with a record that can be checked. The repaired memory and the checked correction are then what every other agent on Meko reads: in one
live test on a real incident, [fresh agents](live-run-protocol.md) went from 0 of 4 right answers to 4 of 4, and an agent with only a second account found the correction as well. We found no product
that describes this whole path with people deciding in it. Every step, and much of the loop, exists elsewhere.

## What we must not say

- That memory forensics, blast radius, rollback, selective replay or tamper-evident audit is new.
- That the recall improves *future* decisions beyond a correction agents are told to trust. It did not: 1 of 21 wrong after the recall, 0 of 21 with a trusted
  correction.
- That Countersign finds more wrong decisions than a trusted correction, a log search and asking the agents again. It
  [found the same ones](incident-workload.md), with more reading. What it adds is the repaired memory and the record of who approved what.
- That we tested a trusted correction and the recall together. We did not.
- That we were the first in ContextCon to follow copies of a false memory or to reopen decisions, or that our replay proves the cause.
