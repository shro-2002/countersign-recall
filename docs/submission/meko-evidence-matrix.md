# Meko evidence matrix

Each row says what a part of Meko does for the product and how strong the proof is. **Live** = done on Meko Cloud and stored in `runs/`. **Offline** = the
code runs in tests and in the demonstration against recorded answers, not yet on Meko Cloud.

| Part of Meko | What it does here | What would be missing without it | Proof | Strength |
|---|---|---|---|---|
| Conversations | Every agent decision is one turn with the ids of the notes it read | No way from a false note to the customers it touched | 36 decisions traced for each incident, `runs/cloud-recall-v3.json` | Live |
| Native decision traces | Verdict, stated reason and evidence ids in the `reasoning` field | "Why did the agent do that?" has no answer | 54 of 54 read back unchanged | Live |
| Shared memory | Three agents with different models read and write one memory; the recall repairs it | No shared belief, so nothing to recall | 127 notes in scope for the kiosk incident and 120 for the payroll one (the planted notes still there, plus notes that Meko had learned from conversations), 37 repaired | Live |
| Learning | Meko turns conversations into notes by itself; the recall checks what it learned | Copies nobody wrote by hand stay hidden | Learned notes appear in the review list | Live |
| Self-learning | The log of weak searches is read; weak ones would be replayed after the correction | | No weak search was logged in this run: used, but no benefit shown | Live, no effect |
| Knowledge base | Holds the checked correction, found by agents without being told | Agents would repeat the mistake | 18 of 18 unseen decisions found it; accuracy did not change (17 of 18) | Live |
| Documents as memory | Four instruction files, 122 distinct sections: each one a memory that is searched, judged, corrected in place and read back | A withdrawn claim would be fixed file by file, with no verdict on the rest | The real advisory: 162 calls, none failed; the notice was published but not recognised then, a fault fixed since. `scripts/replay_skill_recovery.py` | Live; the fix offline |
| Artifacts | The recall certificate, stored under its SHA-256 | No evidence next to the memory it is about | One for each incident | Live |
| Artifacts | The readable recovery report, read back and compared with its hash | | Same SHA-256 when read back, `runs/live-recall-2.json` | Live |
| Collaboration | A newcomer from a third model family used the correction | | 6 of 6 found it and decided right | Live |
| Fresh agents, before and after | The same questions before the repair and after the correction, in new conversations | No sign that anything was learned | Right 0 of 4 before, 4 of 4 after; all four found the correction, `runs/live-recall-2.json` Second incident: 10 of 10 both times | Live; a gain in one of two incidents |
| Sharing between accounts | An agent that has only another account, invited as viewer, finds the correction and may not delete it | One account's memory helps only itself | UNKNOWN before, right after; Meko refused the deletion. [Both accounts belong to one person](../second-user-test.md) | Live, one question |
| Resume | An interrupted investigation goes on where it stopped, using ids of stored Meko objects | A crash could delete twice | Stop and restart in tests | Offline |
| Resume from Meko alone | After each step the ledger is stored as an artifact, and a signed turn points to it. A new copy of the program finds it and goes on | A lost machine would lose the recall | A killed run was continued in an empty folder: 13.7 seconds, three reads, no approval carried over, nothing done twice, `runs/second-incident.json`. A finished one restored: 17 of 17 steps, `runs/live-restore.json` | **Live**, while it waited for a person and at the end; same laptop |
| Self-learning, against a real earlier search | Fresh agents ask their questions before the repair, so Meko has logged those searches when they are replayed | Only weak searches after the repair could be compared | 4 of 4 searches found in Meko's log and replayed: 2 `improved`, 2 `worse` Second incident: 8 of 8 `improved`, `runs/second-incident.json` | Live: mixed, then all better |
| Decision joined to the note's version | Meko keeps an agent's answer and the ids it read; the ledger keeps what each note said at that moment. The id joins them | "What did it say when the agent read it?" has no answer once the note is corrected | The real advisory: 52 rows, 48 of 48 note texts equal what the agent was shown, `runs/live-restore.json` | Live, on a finished recall |
| Ledger beside Meko, in the cloud | The real advisory's recall was rebuilt from Meko's artifacts in an empty, **separate** PostgreSQL cluster of YugabyteDB AMP. One query joins an answer read from Meko with versions and approvals in AMP | Agent memory and proof could not be asked together outside our laptop | 17 of 17 stages, 48 of 48 note texts, `runs/amp-restore.json`, `runs/amp-question.json`, [page](../amp-ledger.md) | Live, one finished incident |
| Two vendors on one memory | Fresh Claude and Codex sessions with one tool, Meko's `context_search` | Each vendor's agents would know only their own notes | Without Meko 0 of 4 right; with it 7 of 8 before the repair, 8 of 8 after, 8 of 8 with the correction alone. In two of the seven the search also returned earlier test answers. 39 of 40 answers read back as Meko turns, `runs/cross-model.json` | Live, one incident. **Shows shared context, not a gain from the recall** |
| Promotion | The verified correction becomes collective knowledge after a person approves its exact words | It would stay a document of this incident | Approved by a person and found again by a search, `runs/live-recall-2.json` | Live |
| Decision trace in Meko's own portal | Shows a decision to somebody who does not trust our console: the case, the answer, the notes gathered, and the spans below it | Our own page would be the only witness | Looked at in the portal on 26 December 2026: a card for each decision, and 47 spans with times for the blocked customer. [Pictures and steps](../meko-portal-demo.md) | Live, seen by the owner's account only |
| Traces with tool calls | The `plan` field lists what each search returned, by id | The reason without the steps | 8 of 8 answers read back with steps, reason and ids | Live |

## Not used, and why

| Part | Reason |
|---|---|
| Postgres inside the datapack (native AMP), for our own tables | **Not available to our plan.** The Yugabyte team told us on 26 December 2026 that AMP in datapacks belongs to Meko's Pro and Enterprise plans, and that Meko Cloud does not offer the `amp_*` tools at present. Our own check had found the same: 49 tools and none for AMP (`runs/meko-tools-2026-12-25.json`). They recommended a separate free AMP cluster for the ledger. We did that: see the row *Ledger beside Meko, in the cloud* |
| `memory_promote` without asking | Cannot be undone over MCP; only the datapack's owner can delete the entry in the portal. Only an incident that asks for it gets the step, and only a person can release it |

956 calls succeeded in the bank run; the second incident, its comparison and the restore into AMP took 116 context searches, 23 knowledge searches, 11 memory searches, 12 memory adds and 82 turns (`runs/usage-2026-12-26.json`). **What learning costs.** Meko also learns from Countersign's own messages. In the second incident that made 32 notes beside 6 real ones; four were flagged as the claim coming back. **What the native traces do not cover.** Decisions made *again* after a repair are kept in our ledger and not logged as Meko turns, on purpose: a logged turn becomes evidence for later recalls. The bank agents decide side by side
and hand no work to each other. In the real case the advisory's numbers are masked in the reason, so that Meko does not learn the withdrawn claim again from our own words.

**Two different savings.** Our console says that searching first saves 87% against sending the whole memory. Meko's own *Context Efficiency* tile compares with another baseline and says 21% for the bank datapack and 80% for
the live one (26 December 2026). Neither is a claim of ours about cost.

Members of a datapack see its knowledge base and promoted facts, not each other's memories.
