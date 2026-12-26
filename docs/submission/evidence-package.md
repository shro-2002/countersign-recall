# Evidence package

One page for judges, 26 December 2026; clarified on 27 December. Each line says what was shown and where to check it. The three experiments of 26 December were each run once, by rules written down before; interruptions and changes are listed in their protocols.

## In one sentence

A false or outdated claim in the shared memory of AI agents is found where it stands, corrected in words that a person approved, and followed by a notice through Meko; and it stays possible to show what each agent had read when it answered, even after the program that did the work was killed and its folder abandoned.

## 1. Two real incidents

| | First: CVE-2026-33817 (bbolt) | Second: CVE-2026-93753 (deepmerge) |
|---|---|---|
| Public files | 4, all wrong, in English | 4 in Japanese: 3 outdated, 1 already right |
| Corrected after a person approved the exact words | 4 working copies, 1 approval | 3 working copies, 3 approvals; the right one is byte for byte the same |
| Published notice | **No person approved it.** The model that wrote it checked it | Approved by a person |
| Other text kept word for word | 121 other sections untouched | 42 of 43 sentences in the three files; **one of the three lost the reason for its patch** |
| Fresh agents right, before and after | **0 of 4** (two wrong, two "unknown"), **then 4 of 4** | 10 of 10, then 10 of 10: **no gain** |
| Closed as | Recovered | **Partially recovered** |
| Check | [Result](../live-run-protocol.md), `runs/live-recall-2.json` | [Result](../second-incident-protocol.md#result-26-december-2026), `runs/second-incident.json` |

What changed in the second incident, in English:

| | Before | After |
|---|---|---|
| All three files | No official fix for CVE-2026-93753 is published, so we patch | The CVE was withdrawn as not a vulnerability; there is no fix to wait for; the patch stays |
| ReplaceTranslator, lost | ... *to prevent prototype pollution via `__proto__`* | The words are gone; the patch and its test are still named |

**[Every approval, and the files that came out](../approval-record.md):** `uv run python scripts/reconcile_approvals.py`. That comparison also found losses that our scoring rule does not count: a warning about the audit result in one file, and in all three the reminder to check the patch again.

In the first incident the owner had prepared the new wording beforehand, with AI assistance, and approved the exact text. In the second the program wrote it.

**Why the second is only partially recovered:** four notes that Meko had learned from our own messages were still flagged, and no person had confirmed the file that was already right. The lost advice is a separate flaw.

The public files themselves are not repaired. A [correction](https://github.com/o11y-dev/opentelemetry-skill/pull/132) was offered to the first project, open and not reviewed on 27 December 2026; nobody was contacted about the second.

## 2. Claude and Codex on one memory

| Right answers | Without Meko | Before | Correction only | Full recall |
|---|---|---|---|---|
| Claude, questions about the correction | 0 of 2 | 3 of 4 | 4 of 4 | 4 of 4 |
| Codex, questions about the correction | 0 of 2 | 4 of 4 | 4 of 4 | 4 of 4 |
| Both, controls | | 12 of 12 | 12 of 12 | 12 of 12 |

**It shows** that agents of two vendors, knowing nothing by themselves, answer from the same note in Meko. **It does not show** that our recall taught them: the fourth file already told the truth, and the correction alone did as well. Two of the seven right answers before the repair came from searches that also returned earlier test answers. By our own rule we may not claim more. [All rules, answers and departures](../cross-model-protocol.md#result-26-december-2026)

## 3. The program is killed, its folder abandoned

| | Result |
|---|---|
| Killed while it waited for a person; continued in an empty folder with a new copy of the program | 13.7 seconds, three reads from Meko |
| Approvals signed on the abandoned copy after the kill, and restored | 3, and **0**: it asked again and changed nothing before |
| Done twice | Nothing. 6 of 6 sections read from Meko equal the approved or original text |
| Audit chain | 40 entries, unbroken, one says *restored* |
| Each answer joined to the version of the note it had read | 75 rows; 65 of 65 note texts equal what the agent was shown |
| Two AI auditors who were not there, Claude and Codex | 6 of 6 right on approvals, changes and evidence, each. Our seventh question expected "continued on another machine". That was not so, it was another folder; both agreed with it but called it an inference |

Same laptop, another folder. `runs/second-incident.json`, `runs/incident-audit.json`

## 4. Meko and YugabyteDB AMP

[Full Meko matrix](meko-evidence-matrix.md). Conversations, native traces, shared memory, the knowledge base, artifacts, self-learning and promotion have all run live. Self-learning: 2 searches better and 2 worse in the first incident, 8 of 8 better in the second.

The first incident was also rebuilt from Meko in an empty PostgreSQL cluster of **YugabyteDB AMP**: 17 of 17 stages, both approvals, 48 of 48 note texts, and AMP refused an edit of the audit chain. One query then joined an agent's answer from Meko with the version of the note and its approval in AMP.
It took 139 seconds, nearly all of it the distance between India and Oregon. **This is a separate free cluster, not the AMP inside a Meko datapack.** [Page](../amp-ledger.md)

## 5. Cost

| | |
|---|---|
| Paid API since the start of the project | $15.34 |
| First real incident, second run; first run | $1.23; $0.90 |
| Second incident; Claude's answers; Claude as auditor | $0.41; $1.62; $0.22 |
| Codex | 1.4 million input tokens on a ChatGPT plan |
| Meko, YugabyteDB AMP | Free plans. Calls: `runs/usage-2026-12-26.json` |

We had estimated $0.12 for the second incident.

## 6. Against the alternatives

| | Right next answer | False note gone | Past decisions found | Who approved which words | Killed program |
|---|---|---|---|---|---|
| Publish a correction that agents are told to trust | **As good as we are,** in every comparison we made | no | no | no | nothing to resume |
| The same, plus a log search and asking the agents again | **yes** | no | **yes, the same ten** | no | |
| A person edits the files | **yes, free, as accurate** | in the files they find | no | in the commit | |
| Countersign Recall | yes | yes | yes, on invented bank data | yes | continues, and asks again |

Tools that find, follow and undo bad memory exist, and so do nine other entries: [comparison](../competitive-differentiation.md). We have run none of them against ours.

## 7. The criteria, by what was demonstrated

We give no score.

| Criterion | Strongest evidence | Weakest point |
|---|---|---|
| Use of Meko (30) | Every step of a recall lives in Meko: a killed run came back from it, two vendors answered from it, its self-learning rated 8 of 8 searches better, and AMP holds the ledger next to it | No proof that the full recall teaches agents more than a published correction. Our own messages clutter the memory |
| Impact (25) | Two withdrawn advisories in real public instruction files, one with 0 of 4 to 4 of 4 | One of two incidents showed no gain. No outside user, no known harm in the real cases |
| Technical execution (20) | Lost approvals are asked for again; nothing twice; approval bound to the exact text; three databases | One of three repairs lost good advice. Partially recovered |
| Innovation (15) | A restored copy acts only on approvals in its own ledger, and asks again; each answer joined to the version of the note it had read | Finding copies and replaying decisions is not new |
| Presentation (10) | Predictions written first; what went against us is on this page | Nobody outside the team has tried the page |

## 8. Check it yourself

Without keys. The network is needed once, for the packages.

| Command | What it proves | Time |
|---|---|---|
| `uv run python scripts/validate_claims.py` | 22 public claims, recomputed from the raw files | seconds |
| `uv run python scripts/reconcile_approvals.py` | Each corrected file is the original with exactly the approved text | seconds |
| `uv run python scripts/replay_skill_recovery.py` | The first incident again, on recorded answers | seconds |
| `uv run pytest -q` | The product, on SQLite and on every database server it finds | about two minutes |
| `uv run python scripts/demo_server.py` | The real application on recorded answers, by hand | five minutes |

| Raw record | Holds |
|---|---|
| `runs/live-recall-2.json` | First incident: all eight answers with the traces as Meko returned them, the second account, promotion |
| `runs/second-incident.json`, `runs/second-incident-meko-check.json` | Second incident, scored; the notes read again from Meko |
| `runs/approvals.json`, `data/second-incident/files/`, `data/second-incident/corrected/` | Approvals, original and corrected files |
| `runs/cross-model.json`, `runs/incident-audit.json` | Claude and Codex: 64 answers, two audits |
| `runs/amp-restore.json`, `runs/amp-question.json` | The ledger in the separate AMP cluster, and the joined answer |

**To watch and to read:** [Demo film, 4:49](https://youtu.be/v3hfkzR-OqY), [what it says and shows](demo-script.md), [every claim in it](evidence-index.md). [Pitch deck](Countersign_Recall_Pitch_Deck.pdf), ten slides.

## 9. Limits

- A published correction alone did as well as the full recall in every comparison we made.
- Two incidents, one owner, one person who approved, without reading Japanese. No independent person has tested it.
- The agents that read the public files are ours. Whether anybody's real agent acted on the claims is unknown.
- The bank data is invented.
- All others: [LIMITATIONS](../../LIMITATIONS.md).
