# Recording storyboard, four minutes

One question carries the film: **why did the agent say that?** It is the question of Challenge 07. The limit is five minutes; stop at 4:00.

| | Open before you start | How |
|---|---|---|
| **A** | Meko portal: agent `otel-live-reviewer`, conversation "otel-live baseline" | [Steps](../meko-portal-demo.md#to-show-it-live-for-the-owner). Crop the address bar and the account name |
| **B** | The public page, *Audit and evidence*, *Real advisory* | [shro-2002.github.io/countersign-recall/#/audit/advisory](https://shro-2002.github.io/countersign-recall/#/audit/advisory), window 1280 pixels wide |
| **C** | The public page, *Integrity check* | [shro-2002.github.io/countersign-recall/#/audit/integrity](https://shro-2002.github.io/countersign-recall/#/audit/integrity) |

Everything on the page is a recording, and the page says so. No run is repeated for the film. If a number on the screen differs from this page, the screen is right.

| Time | Screen | Do | Say |
|---|---|---|---|
| **0:00** | A | Rest on the answer PENDING | "We asked an AI agent about a security advisory. It said: pending, a fix is still to come. That was wrong. The advisory had been withdrawn months before. So why did the agent say that?" |
| **0:16** | A | Open *Decision trace*, then *Plan* | "Meko recorded it. The agent had read six notes from the memory it shares with other agents, and it relied on the first. That note comes from a public instruction file for coding agents. An AI-written change put it there nine days after the advisory was withdrawn. Three more repositories have copies." |
| **0:42** | B, *The note, and who approved the change* | Point left, then right | "Countersign read all one hundred and twenty-two sections of those files and found this one. I had already written the correction for the original project. It put those words in and kept the three good security practices. I approved the exact result. Only then was the note changed, in Meko and in four working copies." |
| **1:08** | B, *Do other agents learn from it?* | Point at *Before*, then *After* | "Before the correction, two fresh agents gave no right answer: zero of four. After it, in new conversations, four of four. They are told to trust a verified correction, but nobody told them that there was one. And to be exact: I approved the repair, but not the notice that was published with it. The model checked that. Today the program asks me about both." |
| **1:37** | B, *One answer, explained from two systems* | Go down the rows | "Now the auditor's question. What did that note say at that moment, and who allowed the change? Meko has the answer and what the agent read. Our ledger has every version and every approval. We rebuilt it from Meko in a separate YugabyteDB AMP cluster, and one query explains the answer, starting from the ids in Meko." |
| **2:01** | B, *The second incident* | Rest on the line about the killed program | "A second real incident, in Japanese files. I killed the program while it waited for me, and then approved in the window that was still open. Nothing was running to receive that. A new copy, in an empty folder, rebuilt the case from Meko in fourteen seconds. It had no approval, so it asked me again. Nothing was done twice." |
| **2:29** | B, same box, the table | Point at Claude, Codex, then *Published correction only* | "Claude and Codex know nothing about this case on their own. From one memory in Meko they gave seven of eight right answers, and all seven cite the same note. Did our repair teach them? No. One file already told the truth, and a published correction alone did just as well." |
| **2:52** | B, same box, the list | Point at *partially recovered* | "So why repair at all? Because a correction leaves the false text where it is, and does not show who approved what. And this repair was not perfect. One file lost a useful detail, and our own messages cluttered the memory. It closed as partially recovered, and the report says so." |
| **3:17** | C | Press **Change one record and check** | "Can somebody change such a record later? This one is from our larger test, with invented customers. I change one entry. The check finds it." |
| **3:30** | B, top | Rest on both answers | "The public files are not repaired yet; I sent the correction to the first project. Nobody outside has tested this. Two incidents show that it works, not how often." |
| **3:44** | B, top | Stop | "When something your agents rely on turns out to be false, can you show what they read, what was changed, and who approved it? With Countersign Recall and Meko, you can." |

## Before recording

- [ ] The person who speaks "I" is the person who did it
- [ ] At 3:30 say what the [pull request](https://github.com/o11y-dev/opentelemetry-skill/pull/132) shows on that day, and change `upstream` in `data/skill-recovery/case.json`
- [ ] No account name, address bar or token is visible in A
- [ ] In A the question reads "Transfer check fix-pending". That is on purpose: Meko learns from questions and must not learn the withdrawn claim again. The full question is on the page
- [ ] `uv run python scripts/validate_claims.py` and `uv run python scripts/reconcile_approvals.py` pass
- [ ] Read it aloud once with a clock

**Do not say:** that a person approved everything the agents read (the first notice was checked by the model only), that the repair taught Claude or Codex, that the second recall improved answers, "native AMP" or "AMP inside Meko", "another computer" (it was another folder), "the first" or "the only", "saves time", "we fixed the public files",
"a second person" (one person with two accounts), or that agents always learn.

## If somebody asks

- **Two of the four answers before were UNKNOWN,** the other two repeated the false claim. The agent of the second account is not told to trust a correction.
- **Claude and Codex, seven of eight:** in two of the seven the search also returned earlier test answers, so an influence cannot be excluded.
- **Who wrote the new text?** In the first incident the owner, beforehand. In the second the program.
- **When was the program killed?** While the approval window was open. The approvals were typed in 53 minutes later, into the abandoned copy, and no program used them. So the film shows that a new copy does not act without an approval, not that a crash loses one. [Times and hashes](../approval-record.md)
- **A larger test?** Two false claims at an invented bank, 42 false notes, ten wrong decisions about four customers. A trusted correction did as well on new decisions there too. [README](../../README.md#the-larger-test-two-incidents-at-an-invented-bank)

## If the portal cannot be shown

Start with B, *Why did the agent say that?* It shows the same words, read back from Meko. There is a [picture of Meko's trace after the correction](../meko-portal-demo.md#3-did-another-conversation-get-the-correction).
