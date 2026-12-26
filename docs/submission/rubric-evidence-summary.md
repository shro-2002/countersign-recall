# Evidence per judging criterion

Where to check each claim. We give no score of our own. Numbers come from `runs/cloud-v3-summary.json` unless another file is named, and
`uv run python scripts/validate_claims.py` recomputes them.

**Labels.** *Live*: ran on Meko Cloud, shown as a recording. *Simulated*: a script approved, not a person. *Synthetic*: made-up customers and
notes. *Real*: SEC filings and a withdrawn security advisory.

## Use of Meko (30)

| Claim | Check it |
|---|---|
| The product uses five parts of Meko: conversations, decision traces, memory, knowledge, artifacts. The first three carry it; knowledge did not raise accuracy, and artifacts store the certificate. Learning is checked for new copies, but showed no benefit of its own. 956 successful calls in this run | Audit, *Audit question*; [architecture](architecture.md) |
| The agent's reason is stored in Meko's native `reasoning` field: 54 of 54 came back unchanged | Audit, *Audit question* |
| "Why did the agent do that?" is answered from the trace: what it read, what it said, what the replay shows | Investigation, any customer |
| Agents with different models find the published correction without being told: 18 of 18 unseen decisions found it, and a newcomer from a third model family got 6 of 6 right. It did not raise accuracy (17 of 18 before and after) | Monitoring, *Do other agents learn* |
| Meko and YugabyteDB answer one audit question together, joined on Meko's ids. The database is ours, not part of Meko | Audit, *Audit question*; `src/countersign/validity.py` |
| Fresh agents were right in 0 of 4 answers before the correction and in 4 of 4 after it, and each found it by its own search. An agent with only a second account found it too. *Live, one incident; both accounts belong to one person* | [Protocol and result](../live-run-protocol.md), `runs/live-recall-2.json` |
| Promotion after a person approved the exact words, traces with the steps of each search, the report read back from Meko, a finished recall restored from Meko's checkpoints. *Live* | `runs/live-recall-2.json` |
| Meko's self-learning replayed earlier searches: 2 better and 2 slightly worse in the first incident, 8 of 8 better in the second. It rates searches, not answers. *Live* | `runs/live-recall-2.json`, `runs/second-incident.json` |
| Agents of two vendors, Claude and Codex, answer from one memory: 0 of 4 right without Meko, 7 of 8 with it before the repair, 8 of 8 after. The correction alone did as well, 8 of 8. Two of the seven searches also returned earlier test answers. *Live. Shows shared context, not a gain from the recall* | [Result](../cross-model-protocol.md#result-26-december-2026) |
| A run killed while it waited for a person was rebuilt from Meko in 13.7 seconds; it found no approval and asked again; nothing was done twice. *Live, same laptop* | `runs/second-incident.json` |
| Meko and a separate YugabyteDB AMP cluster answer one question together; the incident in it was rebuilt from Meko. *Live. Not the AMP inside a datapack* | [Page](../amp-ledger.md) |
| What each part does, and how strong the proof is: live or offline | [Meko evidence matrix](meko-evidence-matrix.md) |
| What Meko did **not** give us: better retrieval than pgvector, delete protection, creating a datapack through the tool interface | [LIMITATIONS](../../LIMITATIONS.md), [capabilities](../meko-capabilities.md) |

## Impact and usefulness (25)

| Claim | Check it |
|---|---|
| A real incident: one approval corrected the withdrawn advisory in four copies of public skill files; 122 sections checked, 1 changed. By hand it was as accurate and free, and took 4 min 43 s of human time against 18 s. One person, one run, the owner. *Live, real files, working copies only* | Audit, *Incident 1*; `scripts/replay_skill_recovery.py`; [LIMITATIONS](../../LIMITATIONS.md) |
| The problem is not a single case: 4 of 9 advisories from 2026 that both authorities withdrew are still treated as real in agent files of 9 public repositories. *Real, public files; labelled by an AI; shows no harm and no rate* | [Method and links](../withdrawn-advisories.md), `runs/withdrawn-advisories.json` |
| Agent decisions that wrongly blocked an honest customer: 10 of 21 with the false notes, 1 of 21 after the recall. The 10 concern 4 customers. *Live, simulated, synthetic* | Monitoring |
| Is a correction enough? Measured against our own claim: a trusted correction did as well (0 of 21), a plain one worse but not clearly (5 of 21). The recall also removed the false notes and found the 10 wrong past decisions | Monitoring; [protocol](../cloud-recall-v3-protocol.md) |
| 39 of 42 false notes found, 37 repaired, 0 of 49 true notes damaged | Overview; Recovery |
| Cleaning up without destroying knowledge: 1 of 167 true facts lost, against 119 when every match is deleted (272 unseen notes) | Audit, *Benchmarks* |
| A real case: 9 of 9 dated answers right after a restatement, 3 of 9 with deletion. *Real figures, simulated analyst* | Audit, *SEC case* |
| One report starts everything; a person makes the judgements and no longer runs the stages: 3 operating steps instead of 8. Counted from the design, not timed | [Recovery completeness](../recovery-completeness.md) |
| An unchanged decision is not taken as "nobody was harmed": wrong advice that a customer acted on goes to a person with quotes, dates and later decisions. *Reconstructed case, scripted answers; never run with real models* | `scripts/demo_server.py --incident BF-90`; `tests/test_harm.py`, `tests/test_reliance_case.py` |
| What it leaves to a person, counted: 7 traces to judge instead of 27, and 3 instead of 7. A plain log search reached the same cases with fewer records in total, and with the agents asked again it also had no false leads. It repairs nothing | [Incident workload](../incident-workload.md) |
| A second real incident: three outdated files corrected, the correct one untouched, one repair with a flaw. Closed as partially recovered for two other reasons: four notes learned from our own messages were flagged, and no person had confirmed the correct file. Answers did **not** improve: 10 of 10 before and after. *Live, real files, working copies only* | [Result](../second-incident-protocol.md#result-26-december-2026) |
| **Not measured:** time or money saved, adoption, use by real people. A comparison with manual investigation is [ready](../comparison-study/README.md) | [LIMITATIONS](../../LIMITATIONS.md) |

## Technical execution (20)

| Claim | Check it |
|---|---|
| Actions run once, survive a crash and resume | `tests/test_orchestrator.py` |
| A recall starts from an advisory's number and a list of repositories, and refuses an advisory that is still in force. *Live, from the number to four corrected working copies* | `scripts/recall_advisory.py`, `tests/test_advisory.py`, `tests/test_working_copies.py` |
| The whole application can be tried without keys, and resumes after a stop | `scripts/demo_server.py`, `tests/test_workflow.py` |
| A rejection is final and cannot slip in between approval and action; tested on SQLite, YugabyteDB and PostgreSQL | `tests/test_ledger.py`, `tests/test_app.py` |
| An interrupted or conflicting first start on YugabyteDB is finished by the next one, without touching existing data | `tests/test_schema_setup.py` |
| The audit chain refuses edits; your browser verifies it | Audit, *Integrity* |
| Each corrected file equals its original with exactly the approved text in place. The owner had prepared the first text with AI assistance. No person approved the first published notice | `scripts/reconcile_approvals.py`, [record](../approval-record.md) |
| The 22 registered public claims are recomputed from raw decisions | `scripts/reconcile_v3.py`, `scripts/validate_claims.py` |
| The public page cannot reach the network (pinned content policy) and holds no credentials | `tests/test_judge_app.py`, `scripts/check_console.py` |
| We found a fault in our own run, fixed it and amended the protocol before the affected comparison | [Protocol](../cloud-recall-v3-protocol.md), second amendment |

## Innovation (15)

Memory forensics, blast radius and rollback already exist elsewhere, and another ContextCon entry follows copies and asks decisions again: [comparison](../competitive-differentiation.md). What we add is the path from one report to a
remedy for each customer:

- It recalls a **belief**, not a record: copies in other words, and the decisions that relied on them.
- It separates *was read* from *probably made the difference* by asking the same agent again on repaired memory. In the recorded run this was not a clean experiment ([limitation 7](../../LIMITATIONS.md)).
- It looks for harm behind decisions that did not change: what was a customer told, and what did they do next, across agents.
- Official records are kept as dated history, so an old decision can still be judged by what was known then.
- It refuses to call an incident recovered while a person still has something to decide.

None of these is new by itself. For finding wrong decisions, a trusted correction plus asking the agents again [did as well](../incident-workload.md).

## Presentation (10)

| Claim | Check it |
|---|---|
| An audit report that a person can read, written by code from the ledger | *Download the recovery report* in the demonstration |
| The first page answers six questions about a real incident, the open ones included | Open the page |
| Six workspaces that follow the work: Overview, Incidents, Investigation, Recovery, Monitoring, Audit | Open the page |
| One real answer explained on the first screen, and a walk of six steps through its proof, moved on by **Next step →** and ending at **Inspect the evidence →** | *Overview*, *Start the 2-minute walkthrough* |
| [Demo film, 4:49](https://youtu.be/v3hfkzR-OqY), and a [ten-slide deck](Countersign_Recall_Pitch_Deck.pdf) | [What the film says](demo-script.md), [every claim in it](evidence-index.md) |
| Failures are as visible as successes | Monitoring, *What is still in memory* and *Open risks* |
| Phone to laptop, light and dark, keyboard, no serious accessibility problem found by axe | `scripts/check_console.py` |

## Not done

No independent usability test with people has been done, and nobody outside the team has approved anything. The protocols are kept for later ([trial](../human-approval-test.md), [usability test](../usability-study/README.md), [comparison](../comparison-study/README.md),
[skill files](../comparison-study/skill-files.md)). The owner approved every change in the three runs on real advisories. The bank workflow that starts from one report has not been run on Meko Cloud. The public page is a recording, not a production service.
