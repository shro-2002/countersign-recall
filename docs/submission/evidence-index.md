# Evidence index: every claim in the video, and where it can be checked

For the final film of 27 December 2026 (4:49) and the page. One line for each claim, with the judging criterion it supports. **Kind** says what sort of evidence it is, because the parts of this project have very different strength.

| Kind | Meaning |
|---|---|
| **Public** | Anybody can check it at the source, without us |
| **Live** | Ran on Meko Cloud; the raw answers are in `runs/` |
| **Synthetic** | Live, but customers, cases and notes are invented and a script approved |
| **Working copy** | A real public file, changed only in our local copy |
| **Offline** | Tests and recorded answers |

## The withdrawn advisory

| Claim | Criterion | Kind | Check it |
|---|---|---|---|
| The advisory was withdrawn on 8 April 2026 as a false positive | Impact | Public | [CVE record](https://cveawg.mitre.org/api/cve/CVE-2026-33817), [Go database](https://pkg.go.dev/vuln/GO-2026-4923) |
| An AI-written change added it nine days later | Impact | Public | [Pull request 46](https://github.com/o11y-dev/opentelemetry-skill/pull/46) |
| Three more public repositories have copies | Impact | Public | Links in `data/PROVENANCE.md` and `data/skill-recovery/case.json` |
| Of nine advisories from 2026 that both authorities withdrew, public agent files still treat four as real | Impact | Public | [Method, links and limits](../withdrawn-advisories.md), `runs/withdrawn-advisories.json`; the labels are ours |
| 122 sections read, one wrong, four copies corrected with one approval | Technical | Working copy | `uv run python scripts/replay_skill_recovery.py` |
| By hand: as accurate, and free | Impact | Working copy | `data/skill-recovery/events/` |
| Why the agent said PENDING: its own reason, and the six notes it had read | Theme 7, Meko | Live | `runs/live-recall-2.json`, `before[0]` |
| The final files hold exactly the approved words. **No person approved the first notice** | Theme 7 | Live, working copy | `uv run python scripts/reconcile_approvals.py`; [record](../approval-record.md) |
| The owner had prepared the new wording of the first incident with AI assistance and approved the exact text; the second time the program wrote it | Technical | Public, live | [Pull request 132](https://github.com/o11y-dev/opentelemetry-skill/pull/132), last paragraph; `data/skill-recovery/case.json`, `incident.wording`; `data/second-incident/incident.json` |
| One query joins the agent's answer, the note's version at that moment and the approval | Theme 7, Meko | Live | `runs/amp-question.json`; [page](../amp-ledger.md) |
| Fresh agents: 0 of 4 right before, 4 of 4 after | Meko, prize wording | Live | `runs/live-recall-2.json`, `before` and `after` |
| An agent of a second account found it and could not delete it. One person owns both accounts | Meko | Live | Same file, `second_account` |
| A person approved the promotion to collective memory separately | Meko | Live | Same file, `promotion` and `decisions` |
| Meko's self-learning: 2 searches better, 2 worse | Meko | Live | Same file, `selflearning` |
| Second incident: three outdated files corrected, the correct fourth unchanged; one repair lost the patch's reason | Technical, Impact | Working copy | `runs/second-incident.json`; [result](../second-incident-protocol.md#result-26-december-2026) |
| It closed as partially recovered: four notes learned from our own messages were flagged, and no person had confirmed the file that was already right | Technical | Live | Same file, `open` |
| Killed while it waited for a person, rebuilt from Meko in 13.7 seconds in an empty folder on the same laptop, asked for approval again | Theme 7, Meko | Live | Same file, `reconstruction` |
| Claude and Codex: 0 of 4 without Meko, 7 of 8 with it before any repair, 8 of 8 after, 8 of 8 with the correction alone. Shared retrieval, not proof of learning; two of the seven searches also returned earlier test answers | Meko | Live | `runs/cross-model.json`; [result](../cross-model-protocol.md#result-26-december-2026) |
| Two AI auditors explain the incident from Meko and the ledger: 6 of 6 each on approvals, changes and evidence. A seventh question of ours expected a wrong answer ("another machine") | Theme 7 | Live | `runs/incident-audit.json` |
| A real incident rebuilt from Meko in a standalone YugabyteDB AMP cluster in 139 seconds: 17 of 17 steps, both approvals, 48 of 48 note texts. Not the AMP inside a Meko datapack | Meko, Technical | Live | [Page](../amp-ledger.md), `runs/amp-restore.json` |
| The correction was offered to the original project | Impact | Public | [Pull request 132](https://github.com/o11y-dev/opentelemetry-skill/pull/132). Open and not reviewed on 27 December 2026 |
| 806 tests passed, 20 skipped | Technical | Offline | `uv run pytest -q`. The skipped ones need a database server or are the SQLite version of a server check |

## The larger test: the blocked customer (not in the video)

| Claim | Criterion | Kind | Check it |
|---|---|---|---|
| The login agent blocked customer SYN-342 because of entry P-22 | Theme 7, Meko | Synthetic | `runs/cloud-recall-v3.json`, `arms.before.cs6-login.E2`; [Meko's own trace](../meko-portal-demo.md) |
| Ten wrong decisions about four customers, of 21 decisions in 7 cases | Impact | Synthetic | Same file, `arms.before`; `scripts/validate_claims.py` |
| A trusted correction alone: 0 of 21 wrong. After the recall: 1 of 21 | Impact | Synthetic | `runs/cloud-v3-summary.json`, `arms`; [limits](../../LIMITATIONS.md) |
| 37 of 42 false notes repaired, no true note damaged | Technical | Synthetic | Same file, `memory` |
| All ten decisions came out right on repaired memory. **Not proof of cause** | Innovation | Synthetic | `incidents.*.results.redecide`; limitation 7 |
| The note's text at the moment it was read, and who approved the change | Theme 7, Meko | Synthetic | `runs/evidence-ledger.json`; `src/countersign/validity.py` |
| 54 of 54 reasons returned unchanged by Meko | Meko | Live | `native_reasoning` |
| A search and a script find the same ten decisions | Impact | Synthetic | [Incident workload](../incident-workload.md) |

## The product

| Claim | Criterion | Kind | Check it |
|---|---|---|---|
| The whole application can be tried without keys | Technical | Offline | `uv run python scripts/demo_server.py` |
| A stopped investigation resumes, and nothing is done twice | Theme 7 | Offline | `tests/test_orchestrator.py`, `tests/test_workflow.py` |
| A finished recall was restored from Meko alone | Theme 7 | Live | `runs/live-recall-2.json`, `after_the_run` |
| A refusal cannot slip in between approval and action | Technical | Offline | `tests/test_ledger.py`, on SQLite, PostgreSQL and YugabyteDB |
| The audit chain shows later edits | Theme 7 | Live | Public page, *Audit*, *Integrity* |
| Much of the loop exists elsewhere | Innovation | Public | [Comparison](../competitive-differentiation.md) |

## Not shown by anything here

Time or money saved in general, use by an outside person, a buyer, a repaired public file, harm to a real person, and a rate of success.
