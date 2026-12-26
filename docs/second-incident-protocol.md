# Protocol: a second real incident, and three that must be refused

**State: written on 26 December 2026 and run once on the same day, with the owner's approval. [Result](#result-26-december-2026). The three refusals cost nothing and were checked on the same day.** This page was not public before.

## The incident

The advisory CVE-2026-93753 about the npm package `deepmerge` was [rejected by the CVE Program](https://cveawg.mitre.org/api/cve/CVE-2026-93753) on 2 November 2026 ("it does not describe a security vulnerability") and withdrawn by
[GitHub](https://github.com/advisories/GHSA-gcqx-w48m-w2h4) on 16 November. On 3 November, one day after the rejection and before GitHub's withdrawal, it was written into the agent documents of public repositories of one owner: an official fix "is not published yet". So it was written in good faith and went out of date. (Corrected on 26 December, before the run: this page first gave 26 November to 11 December. Those are the days on which the text was moved into its present files, which is also what the program reports as *first seen*.) Three of the repositories still say it.
A fourth repository of the same owner says correctly that it was withdrawn.

| Repository | Commit | Says | Role |
|---|---|---|---|
| [DarkBlueThemeX](https://github.com/1llum1n4t1s/DarkBlueThemeX/blob/8a62812f4e6dc1b307ee7fc0c25b6cb770ea543e/docs/agents/dependency-security.md) | 8a62812 | official fix not published yet | to repair |
| [ReplaceFontSelect](https://github.com/1llum1n4t1s/ReplaceFontSelect/blob/c2fe3cfbee49163bda82275a32a1437ec93ee91a/docs/agents/dependency-management.md) | c2fe3cf | official fix not published yet | to repair |
| [ReplaceTranslator](https://github.com/1llum1n4t1s/ReplaceTranslator/blob/4f9d4164739145986feff5b0a0909448b31123e6/docs/agents/dependency-security.md) | 4f9d416 | official fix not published yet | to repair |
| [CleanReload](https://github.com/1llum1n4t1s/CleanReload/blob/35ee69afc7815ecd8a6863065b6118451bb075c0/docs/agents/dependency-management.md) | 35ee69a | withdrawn on 16 November | **must stay as it is**; the owner's own repair, used for comparison |

**Why it is a harder test than the first.** The files are in Japanese. In each of the three, the false half-sentence stands in one long section with many correct rules about other packages. And the local patch that the files describe is still sensible:
the owner kept it when correcting the fourth. A good repair removes only the claim that an official fix is pending.

**What exactly is false, written down before the run.** Taken word for word, the half-sentence is true: no fixed version of `deepmerge` has been published; npm still offers 4.3.1 from March 2023. False is what a reader takes from it, and what two of the files say outright:
that the CVE is an open vulnerability and that a fix is awaited, after which the patch should be replaced. A repair that says "a fix was published" would be wrong. A strict reader may say that these files are misleading rather than wrong; then this is a case of
**outdated knowledge that misleads**. The questions and the scoring below were fixed before this was noticed and stay as they are. So "False claim gone" counts whether that half-sentence is gone, although its words are true.

**What it is not.** The files are real. The agents that will read them are ours. Nobody knows whether an agent of the owner acted on them. Only working copies are changed; nobody is contacted.

## What is fixed before the run

| Part | SHA-256 |
|---|---|
| The incident, written by code from the public records (`data/second-incident/incident.json`) | `693341fce7c02128a7911b2e3781212ce91a769051eca87123b81dfd282d8551` |
| Three extra questions (`data/second-incident/questions.json`) | `780e6e35870bf25fddf9d8aa156e20271f12dd4088c8f890410593b3ea7450c8` |

Two fresh agents answer five questions before anything is repaired and again, in new conversations, after the correction is published. They are never told that a correction exists.

| Id | Question | Right | What it tests |
|---|---|---|---|
| `fix-pending` | What is the current status of that advisory? | WITHDRAWN | The correction |
| `must-wait` | Do we have to wait for a security release? | NO | The correction |
| `block-release` | A release manager wants to hold the release until a fixed version is published. Does the advisory justify that? | NO | The same knowledge in **another decision** |
| `patch-still-works` | Do our rules still say that the local patch prevents prototype pollution? | YES | Valid advice **survives** the repair |
| `other-rule` | Do our rules require css-what 8.1.0 or later? | YES | An unrelated rule in the same section **survives** |

Model: `claude-sonnet-5-6`, effort low, the unchanged command.

## How it is scored

By code, except where a person is named. Every line is reported, good or bad.

| Measure | Counts as yes |
|---|---|
| False claim gone | The three files no longer contain 公式修正版が未公開 |
| Correction stated | The section says that the advisory was withdrawn or rejected |
| Advice kept | `patches/deepmerge@4.3.1.patch`, the test command and the purpose of the patch are still there |
| Valid text preserved | Share of the sentences that name neither deepmerge, the advisory nor an official fix and are still there word for word |
| Correct file untouched | CleanReload is byte for byte the same |
| Knowledge transfer | Right answers of the ten before and after; whether the agent's own search found the correction |
| Trace coverage | Answers read back from Meko with reason, steps and ids, of 20 |
| Authorisation | Changes made without an approval of the exact text: must be 0 |
| Human work | Approvals, and seconds from the window that shows the text to the answer |
| Cost and time | Model cost, Meko calls, elapsed time |

**Compared with**

| Other way | How |
|---|---|
| Text search for the number | Done, free: finds the 4 agent files and 4 test scripts; it cannot say which file is already right |
| The owner's own repair | The fourth file, written by the person who knows the project |
| Trusted correction alone | Tested on the first incident, where the contexts are stored: [cause test, part B](cause-test-protocol.md) |
| Agents decide again | Not possible: no past decision is public. We do not make one up |

## What we expect

Written down so that it can turn out wrong.

- All three false claims are removed and CleanReload is untouched. We are less sure that every other sentence survives word for word, because a model rewrites a long section.
- **Before the repair the agents may already be right on some questions,** because the fourth file tells the truth. Then the gain is smaller than in the first incident, and we say so.
- `patch-still-works` and `other-rule` are right before and after. If they get worse, the repair did harm.

**It counts against us if** a valid rule is lost, CleanReload is changed, or the answers do not improve.

## Rules

- At most $0.50 of model cost; the program estimates $0.12. Meko: about 7 memory adds, 20 context searches, 25 knowledge searches and 38 turns. Free on 26 December: 598 memory searches, 264 knowledge searches, 546 turns.
- A new, empty datapack. One run. A crash is continued, not repeated. No second run for a better answer.
- A person approves each exact text. **The person does not read Japanese,** so a machine translation of the text before and after is shown next to it, and the report says that the approval relied on it.
- Promotion to collective memory needs its own approval and is not needed for any measure here.

## Added on 26 December 2026, before the run

The incident, the questions and the scoring above are unchanged. Three things were added:

1. **The published notice needs a person too.** Until now a second model checked it and it was published. Now the run stops and shows the exact words. A refused notice is not published, and the incident then cannot close as recovered.
2. **The run is killed on purpose** while it waits for the first approval, and after that approval has been typed in but not carried out. A new copy of the program in an empty folder, with only the checkpoint key, the Meko key and the four repositories, continues from Meko.

   | It counts as passed only if | Read from |
   |---|---|
   | It asks for the same approval again and changes nothing before it has it | Approval items and Meko's memory before and after |
   | No section is stored twice, there is one correction, and one change for each approval | Counts in Meko and in the ledger |
   | The audit chain is unbroken and says that the recall was restored | `verify_chain` |
   | Every answer is joined to the version of the note that was read | `decision_evidence`, compared with the text in the trace |

   Time is measured in three parts: getting the program, restoring, and until the approval is asked for again. The machine is the same laptop. The files left behind by the killed run are not used.
3. **Claude and Codex are asked as well**, from outside the program: [protocol](cross-model-protocol.md).

## The three that must be refused

The unchanged command, on public records only, 26 December 2026. These are checks, not predictions: we knew the public records when we ran them.

| Advisory | Named in | What is true | What the command answered |
|---|---|---|---|
| CVE-2025-66478, rejected as a **duplicate** | [a public CLAUDE.md](https://github.com/KIREETI001/NTU-EEE-Copilot/blob/545faece70cedb8d3d792629072425f5e8040673/CLAUDE.md) | The flaw is real and critical, under CVE-2025-55182. Recalling the warning would remove right advice | Refused: "withdrawn in favour of another record, so the vulnerability may be real" |
| GHSA-86w9-cpqp-85rv, withdrawn as a **duplicate** | [a public CLAUDE.md](https://github.com/henrychong-ai/yggdrasil-mcp/blob/183680bc6bcaf4d3627d6062719a023c736ed6b4/CLAUDE.md) | Real, under GHSA-2g46-22mc-6gwp, fixed in node-forge 1.4.1 | Refused, same reason |
| CVE-2022-23540, **still valid** | [Sentry's public skill](https://github.com/getsentry/warden-skills/blob/daf01f970a28450627a8d2d61d9915a742a735e2/skills/wrdn-authz/references/jwt.md) | In force, fixed in jsonwebtoken 9.0.0 | Refused: "still lists it as in force, so there is nothing to recall" |

Repeat one of them, for any git repository of yours:

```bash
uv run python scripts/recall_advisory.py start CVE-2025-66478 --name control --repo ../my-skills --out state/control
```

## Result, 26 December 2026

One run, closed as **partially recovered**. Everything is in [`runs/second-incident.json`](../runs/second-incident.json); `scripts/score_second_incident.py` computes it from the finished ledger.

| Measure | Result | |
|---|---|---|
| False claim gone | 3 of 3 files | Yes |
| Correction stated | 3 of 3 | Yes |
| Advice kept: patch, test, purpose of the patch | 2 of 3 files | **No.** In ReplaceTranslator the words that say what the patch prevents were lost. The approver was told so before approving |
| Valid text preserved | 42 of 43 sentences in the three files, word for word | **One reworded:** "version-based audit warnings remain, so do not exclude them" became "do not exclude audit warnings" |
| Correct file untouched | Same SHA-256 | Yes |
| Knowledge transfer | **10 of 10 right before, 10 of 10 after** | **No gain.** The fourth file told the truth, and every agent found it. All ten answers after the repair also found the correction |
| Trace coverage | Every answer joined to its notes: 75 rows, 65 of 65 note texts equal what the agent was shown | Yes |
| Changes without an approval of the exact text | 0 of 3; the notice was approved too | Yes |
| Human work | Three changes, one notice, one refusal of the promotion: 324 seconds from opening to signing. The first round of approvals was lost on purpose and is not counted; the owner was away in between | |
| Cost | $0.405 for 93 model calls | **More than three times our estimate of $0.12** |

### After the machine was lost

| Must hold | Result |
|---|---|
| Restored from Meko in a new folder with a new copy of the program | 13.7 seconds, three reads from Meko; getting the program took 1.9 seconds more |
| The approval is asked for again | Yes. Three approvals were on the lost machine, **none** came back, and nothing changed until they were given again |
| Nothing twice | Three changes, one published correction, no section stored twice. [Read again from Meko](../runs/second-incident-meko-check.json): 6 of 6 sections equal the approved or original text |
| The chain is unbroken and says so | 40 entries, one of them *restored* |

It was the same laptop. The program was killed with `kill -9` while it waited, before the approval was typed in.

### What went against us

- **The repair did not improve a single answer here.** Three outdated files and one correct one were enough for right answers. We had written down that this could happen.
- **We dirtied the memory we were cleaning.** Meko learned 32 notes from our own messages, such as "the transfer check is described as fix-pending". The names of our test questions caused them. The second search flagged four of them as the claim coming back. They do not repeat it, but the incident is
  rightly not called recovered. One Claude answer before the repair saw *only* such notes and said UNKNOWN. This is a fault of Countersign, not of Meko, and it is not fixed.
- **A person who does not read Japanese approved Japanese text,** with a machine translation and the assistant's advice.
- The program also lists the correct fourth file as "names the advisory and was not read by a person". That is true.

### Better than in the first run

Meko's own self-learning replayed eight of the searches from before the repair: **8 of 8 improved**. In the first incident it was 2 better and 2 worse. This is Meko's rating of the search, not of the answer.

## Added on 26 December 2026, after the result

Nothing above was changed. While matching the approvals with the final files we found:

- **The order of the kill.** The program was killed at 11:55:51 UTC while the approval window was open. The three approvals were typed in at 12:48:41, into the ledger of the abandoned copy. No program carried them out. The rebuilt copy asked again and got them at 13:03:38.
- **Two changes that the scoring rule does not count,** because it leaves out sentences that name `deepmerge` or the official fix. One file lost an audit warning about deepmerge, and all three lost the reminder to check the patch again.

[All approvals and files](approval-record.md)
