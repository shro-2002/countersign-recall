# Gap matrix

Updated on 2026-12-26, after the second live run; the last three rows on 2026-12-27. One row for each requirement: what the code does, what ran live, what is
tested offline, what is missing. **Offline** means a stand-in for Meko and scripted models. It is not evidence that Meko Cloud did it.

## Meko (30)

| Requirement | Code | Live evidence | Tests | Remaining |
|---|---|---|---|---|
| Conversations and incident context | `recall_stages.py` | Yes, recorded runs | `test_recall_stages.py` | None |
| Retrieval, selective repair, check afterwards | `recall_stages.py` | Yes, recorded runs | `test_documents.py`, `test_parity.py` | None |
| Correction published to the knowledge base | `publish` | Yes, recorded runs | `test_recall_stages.py` | None |
| Traces that name evidence, outcome and tool calls | `_trace`, `_steps` | Yes, 8 of 8 read back | `test_learning.py` | None |
| Report stored and read back | `certify`, `read_artifact` | Yes, same hash | `test_learning.py` | None |
| Approved promotion to collective knowledge | `promote` | Yes, approved separately and found again | `test_learning.py` | None |
| Self-learning against searches made before the repair | `baseline`, `selflearn` | Yes: 2 improved and 2 worse, then 8 of 8 improved | `test_learning.py` | It rates the search, not the answer |
| Fresh agents use the correction | `transfer` | Yes: right 0 of 4 before, 4 of 4 after; the second account's agent too | `test_learning.py` | A second person |
| Resume from Meko after a crash | `checkpoint.py` | Yes: killed while the second incident waited for a person, continued in an empty folder | `test_checkpoint.py`, `test_recall_advisory.py` | Another computer; a crash in the middle of a write |
| AMP Postgres | The ledger takes any PostgreSQL address | **Separate free cluster: live.** A real incident rebuilt from Meko, `runs/amp-restore.json`. Native AMP in a datapack: not available to our plan, as the Yugabyte team confirmed | `test_ledger.py` | The live application on AMP |

## The real incident (Impact 25, Technical 20)

| Requirement | Code | Live evidence | Tests | Remaining |
|---|---|---|---|---|
| Start from a number, check the authorities | `advisory.py`, `scripts/recall_advisory.py` | Yes, public databases asked on 2026-12-25 | `test_advisory.py` | None |
| Find copies in authorised repositories | `working_copies.py` | Yes, full clones of the four public repositories | `test_working_copies.py` | None |
| Exposure, harm and missing evidence kept apart | `report.py` | Yes: the report says that harm is unknown | `test_recall_advisory.py` | No agent traces exist: harm stays unknown |
| One approval for identical changes | `documents.py` | Yes: 1 decision, 4 copies | `test_skill_recovery_replay.py` | None |
| Approved text written to working copies | `working_copies.apply` | Yes, 4 of 4 clones | `test_working_copies.py` | None |
| Concurrent first start on YugabyteDB | `store.py` | Local server | `test_schema_setup.py`, `test_ledger.py` | None known |
| New live run, reported apart from the PARTIAL one | `recall_advisory.py run` | Yes, closed as recovered ([result](../live-run-protocol.md)) | as above | None |
| Upstream correction | none | Submitted as a pull request, open and not reviewed on 27 December 2026; not accepted; no adoption shown | none | The maintainers |

## Comparison, people, presentation

| Requirement | State | Remaining |
|---|---|---|
| Comparison with a trusted correction and log search | [Counted](../incident-workload.md) from recorded answers, no people: it finds the same wrong decisions with less reading and repairs nothing | None without people |
| Independent usability and comparison sessions | **Not done, and not required for the submission.** Protocols are kept for later | Optional |
| Default page answers the six newcomer questions, among them why a correction is not enough and why Meko, and explains one decision | Done, checked in the browser | A newcomer has to try it |
| README, demo script, architecture, evidence matrix, claims | Updated after the second live run | None |
| Clean clone | The public copy is built, installed and tested on 26 December | None |
| Security review | Every finding so far is fixed, those of the automatic checks on each commit included | None known |
| [Live-run protocol](../live-run-protocol.md): questions, scoring and what we may say | Frozen before the run, then followed; not public before it | None |
| Public repository, hosting | Done on 26 December 2026, checked without signing in | None |
| Video | [4:49 on YouTube](https://youtu.be/v3hfkzR-OqY), [every claim checked](evidence-index.md) | None |
| Pitch deck | [Ten slides](Countersign_Recall_Pitch_Deck.pdf) | None |
