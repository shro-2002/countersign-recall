# Approvals and files

Who approved which words, and do the final files hold exactly those words? For the two live incidents of 26 December 2026. All times are UTC.

```bash
uv run python scripts/reconcile_approvals.py
```

An approval names the SHA-256 of the text it allows. The command takes the original public files, puts the approved text in place of the old section, and compares the result with the file that the run left behind. It needs no keys and no network once the packages are there.
It also checks that every action came after its own approval, that a person with a token signed, and that the approvals lost with the killed program were never used.
**All seven corrected files match.** The record is [`runs/approvals.json`](../runs/approvals.json).

## First incident: bbolt, CVE-2026-33817

| Time | What | Who | Names the text |
|---|---|---|---|
| 06:16:21 | New text of one section, for four copies: **approved** | The owner, with a token | `57af9a2f030fe3b1` |
| 06:16:34 | The section changed in Meko | Countersign | the same |
| 06:17:58 | Correction notice published | **No person.** The model that wrote it, Claude Sonnet 5.6, checked it in a second call | not named by any approval |
| 06:24:32 | Promotion of a short correction to collective memory: **approved** | The owner, with a token | `acd47bdf55f84d17` |
| 06:25:06 | Four working copies written | Countersign | `57af9a2f030fe3b1` in each |

**What this means for the result.** The fresh agents answered between the notice and the promotion. They had read the repaired section, which a person had approved, and the notice, which no person had. The Meko traces of those answers call the notice an "approved correction"; that word meant the model's check.
The program has asked a person about the notice since the second incident.

**Where the words came from.** *Clarified on 27 December 2026:* with AI assistance (Claude), as [pull request 132](https://github.com/o11y-dev/opentelemetry-skill/pull/132) says, the owner had prepared the heading, the opening and the closing paragraph for the original project, had read and approved them, and gave them to the program beforehand. Countersign found the section, put these words in and kept the three security practices. In the second incident no wording was given, and the program wrote the texts.

**Two kinds of check in this incident.** The repaired text was approved by a person, bound to its SHA-256. The published notice was only checked by the model. The two are not the same, and the program treated them differently then.

The approved section is, word for word, the one [offered to the original project](https://github.com/o11y-dev/opentelemetry-skill/pull/132) and the one approved in the first run on 25 December. That run's record is in `data/skill-recovery/events/countersign.jsonl`.

| Copy | Original | Corrected |
|---|---|---|
| opentelemetry-skill, kwatz (identical) | `32dc2173e3f2` | `44d5837bfef4` |
| SOAR-Platform | `278c542913ee` | `2d9955b4357a` |
| ad-ave-skills | `0e657f5a31c9` | `0316fd8fc200` |

## Second incident: deepmerge, CVE-2026-93753

| Time | What | Used? |
|---|---|---|
| 11:54:08 | Three new texts wait for a person | |
| 11:55:51 | **The program is killed** with `kill -9`, while the approval window is open | |
| 12:48:41 | The owner approves all three. The window writes them into the ledger of the abandoned copy, where no program runs any more | **Never** |
| 12:55:24 | A new copy, in an empty folder, has rebuilt the incident from Meko. Its ledger holds no approval | |
| 13:03:38 | It has asked again. The owner approves the same three texts | Yes, 13:03:52 to 13:04:16 |
| 13:08:21 | The correction notice: **approved** by the owner | Yes, 13:08:35 |
| 13:20:57 | Promotion to collective memory: **rejected** by the owner, not needed | Not carried out |

So eight decisions were made and four took effect. The restored ledger could not know that three approvals had been lost; it had never seen one, and that is why it asked.

| File | Names the text | Original | Corrected |
|---|---|---|---|
| DarkBlueThemeX | `f9623cf0ffb87bc3` | `9e1ba8c1fa67` | `c624d37dbe8f` |
| ReplaceFontSelect | `b982064da7562dfb` | `11742f421d57` | `c1f600887ba3` |
| ReplaceTranslator | `847f2000fe234b5d` | `125dd4176f01` | `829951c6f42b` |
| CleanReload, already right | none needed | `55610de892d6` | the same |

Originals: `data/second-incident/files/`. Corrected: `data/second-incident/corrected/`.

### What the deepmerge repairs changed besides the claim

The scoring, fixed before the run, has two rules: the patch, its test and its purpose must still be there, and sentences that name neither `deepmerge` nor the advisory must be unchanged. Reading the files side by side for this page showed a little more:

| File | Changed or lost | Counted in the score? | Our reading |
|---|---|---|---|
| ReplaceTranslator | The words that say what the patch prevents | Yes | A loss |
| ReplaceTranslator | "Version-based `bun audit` warnings remain, so do not exclude them" became "do not exclude `bun audit` warnings" | Yes | The rule stays, its reason is gone |
| DarkBlueThemeX | "The `bun audit` warning about deepmerge remains, so do not count the audit as passed" | **No,** it names deepmerge | Probably right to go: the owner's own corrected file says that the warning no longer appears |
| DarkBlueThemeX | The patch is no longer called provisional | **No,** it belongs to the claim | Follows from the withdrawal, but it is a change |
| All three | The reminder to check or replace the patch once an official fix is out | **No,** it belongs to the claim | Half a loss. The owner's own corrected file keeps a reminder to check the patch whenever deepmerge is updated |

The person who approved these texts does not read Japanese and relied on a machine translation. An approval shows who allowed which words. It does not show that the words are the best ones.

### Why this incident closed as partially recovered

*Added on 27 December 2026, from `open` in [`runs/second-incident.json`](../runs/second-incident.json).* Two reasons are recorded, and neither is the lost advice above:

1. The second search flagged four notes that Meko had learned from our own status messages.
2. No person had confirmed the fourth file, which was already right and still names the advisory.

The lost advice is a separate flaw of the repairs. The closing rule does not look for it.

## Limits

- The record was read from our own ledgers after the fact. The command proves that approvals, texts and files fit together, not that the times are true. The audit chain of each ledger is unbroken, and the chain's hash for the first incident was stored in Meko.
- One person approved everything, and that person built Countersign.
