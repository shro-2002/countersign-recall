# What the film says and shows

**The film:** [Demo film, 4:49](https://youtu.be/v3hfkzR-OqY). Finished on 27 December 2026. Every claim in it is in the [evidence index](evidence-index.md).

- **What is real.** The screens are recordings of the published page, of files in this repository, of public pages and of pictures from Meko's portal. The moving map is an illustration of the recorded runs. Nothing was run again for the film, and it shows no live production system.
- **One small difference from today's page.** The page was changed once more after the film: its button says **Next step →**, in the film it still says *Next*. What the steps say is the same.
- **The voice** is synthetic, a stock voice of ElevenLabs. Nobody's voice was cloned.

| Time | Part | On the screen | Spoken |
|---|---|---|---|
| **0:00** | Hook | A stale note sends its claim outwards | What happens when AI remembers something wrong? |
| **0:05** | Real stale knowledge | The CVE record; a public instruction file and its three copies; two agents answer PENDING | This security advisory was withdrawn in April 2026: a false positive. But a public instruction file for coding agents still says a fix is coming. Three more repositories carry copies. Load files like these into shared memory, and the claim travels with them. Into what agents read. And into what they decide. We asked one about the advisory. It answered: pending. That was wrong. |
| **0:35** | Why a correction is not a recovery | A correction lands in the knowledge base; the false note stays | Publishing a correction helps the next answer. It does not remove the false text, show who relied on it, or record who approved the change. |
| **0:46** | The product | Logo | Meet Countersign Recall. Incident recovery, for AI memory. |
| **0:52** | The architecture | The architecture, part by part | At the center is Meko, the memory your agents share. It holds their notes, their decision traces, published knowledge, and artifacts. Around it, Countersign works in four phases. It hunts down the false claim. It repairs. It teaches the correction. And it tests the result. In these incidents, no note was rewritten before a person approved. And a ledger, outside Meko, keeps every version and every approval. |
| **1:26** | One decision, end to end | The page, by clicks; Meko's trace; the note and the approved text; the approval record; pull request 132 | Now, follow one recorded decision. The agent said: pending. Meko's trace shows why. It had read six notes, and named the first as its reason. Countersign checked all one hundred and twenty-two sections, and found the one that was wrong. This is the note, as the agent read it. And this is the correction: prepared by the owner with AI assistance, approved by the owner, and bound to this exact text by its fingerprint. Only then did Meko, and four working copies, change. The public files have not. That fix is offered, and still open. |
| **2:12** | Verification | The table of answers; the same question in Meko's portal; who approved what | New conversations. Same questions. Before: zero of four right. After: four of four. To be exact: a person approved the repair, but only the model checked the published notice. Today, Countersign asks a person about both. |
| **2:33** | Shared retrieval across vendors | Claude and Codex without Meko, then with it | Next: two vendors, one memory. In a second real incident, without Meko, Claude and Codex got nothing right. With Meko, and before any repair, they got seven of eight, each right answer citing the same note. That is shared retrieval. It is not proof that our recall taught them. |
| **2:56** | Incident reconstruction | The process is killed; a new one fills up from the checkpoints in Meko | And if the process dies? We killed it, while it waited for approval. Its checkpoints were already in Meko. A fresh process, in an empty folder on the same machine, rebuilt the incident in thirteen point seven seconds. It found no approval, so it asked again. Nothing was done twice. |
| **3:18** | Why did the agent say that? | The trace in Meko, joined with versions and approval in the ledger; the standalone AMP cluster | So, why did the agent say that? Meko knows what it read, and what it answered. The ledger knows what that note said at that moment, who approved the change, and what it says now. One query joins them. We rebuilt this ledger from Meko in a standalone YugabyteDB AMP cluster, in one hundred and thirty-nine seconds, and it matched. That is a separate cluster, not AMP inside a Meko datapack. |
| **3:51** | The audit report | The real recovery report; two AI auditors; the test run | Every recall ends in a report, written by code. Each step, each approval, and what is still open. |
| **4:02** | What did not work | The two recorded reasons; apart from them, the lost advice; equal bars | We publish what did not work, too. The second incident closed as partially recovered. Four notes, learned from our own status messages, were still flagged. And no person had confirmed the file that was already right. Separately, one repair lost a useful piece of advice. And for the next answer, a trusted correction alone did just as well. But it leaves the false text behind, and no record of who approved what. |
| **4:31** | Close | The whole system, then both links | When your agents get something wrong, you should be able to say why, fix it, and show your work. Countersign Recall. Built on Meko. |

## What it leaves out on purpose

It does not say: that a person approved everything the agents read (the first notice was checked by the model only), that the repair taught Claude or Codex, that the second recall improved answers, "native AMP" or "AMP inside Meko", "another computer" (it was another folder), "the first" or "the only", "saves time", "we fixed the public files",
"a second person" (one person with two accounts), or that agents always learn.

## If somebody asks

- **Two of the four answers before were UNKNOWN,** the other two repeated the false claim. The agent of the second account is not told to trust a correction.
- **Claude and Codex, seven of eight:** in two of the seven the search also returned earlier test answers, so an influence cannot be excluded.
- **Who wrote the new text?** In the first incident the owner prepared it beforehand, with AI assistance, and approved the exact text. In the second the program.
- **When was the program killed?** While the approval window was open. The approvals were typed in 53 minutes later, into the abandoned copy, and no program used them. So the film shows that a new copy does not act without an approval, not that a crash loses one. [Times and hashes](../approval-record.md)
- **A larger test?** Two false claims at an invented bank, 42 false notes, ten wrong decisions about four customers. A trusted correction did as well on new decisions there too. [Results in full](../results-in-full.md#the-larger-test-two-incidents-at-an-invented-bank)
