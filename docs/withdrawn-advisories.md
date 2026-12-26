# Is our real incident a single case? A look at 14 withdrawn advisories

26 December 2026. Public data, read only. No model was asked, nothing was sent to Meko, no repository was changed and nobody was contacted.

**No, it is not.** Of 9 advisories from 2026 that both authorities have withdrawn, 4 are still treated as real in the agent instructions of 9 public repositories. In one case the owner had corrected
one of four sibling repositories; the other three still present it as an open vulnerability without an official fix.

## What we did

The rule was written down before we searched for any number except our own case. It was not published before.

1. **Which advisories:** every advisory that GitHub reviewed, published in 2026 and later withdrew, that has a CVE number and is not a notice about a duplicate. These are 14. The CVE Program has rejected 9 of
   them too. The other 5 are still valid there, so we do not count them.
2. **Where:** GitHub code search for the number in Markdown files, the first 100 hits for each.
3. **Which files:** those that agents read by convention, by their path: `SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, Copilot and Cursor instructions, and folders named `skills`, `agents` or `prompts`.
4. **What they say:** each file was read and labelled: *treated as real*, *corrected*, or *only named*.

## What we found

| Advisory | Software | Rejected by the CVE Program | Repositories whose agent files treat it as real |
|---|---|---|---|
| CVE-2026-33817 (our case) | bbolt, Go | 8 April | 3, copies of one file. The original is a fourth; the path rule does not catch it |
| CVE-2026-93753 | deepmerge, npm | 2 November | 4. Three belong to one owner, whose fourth repository is corrected |
| CVE-2026-93687 | braces, npm | 24 December, at GitHub on 23 October | 1, at least: a file counted in the next row names it too |
| CVE-2026-97058 | sprintf-js, npm | 12 October | 1 |
| The other 5 | | | 0 found |

Every file with its link, commit and label: [`runs/withdrawn-advisories.json`](../runs/withdrawn-advisories.json).

## A second real case, run the same day

The deepmerge case has the shape of our first one. The CVE Program rejected the number on 2 November. On 3 November the claim was written into the documents of four sibling repositories. On 23 December one of them was
corrected. On 26 December the other three still told their readers that an official fix had not been published. Word for word that is true: there is no fixed version. False is what it implies, that an open vulnerability waits for one.

We gave the four repositories to the existing command, without changing the program:

```bash
uv run python scripts/recall_advisory.py start CVE-2026-93753 --name deepmerge --repo A --repo B --repo C --repo D --out state/deepmerge
```

It confirmed the withdrawal with both authorities, read 526 files, named the four instruction files and estimated a run at 40 model calls, about $0.07. The files are in Japanese; the first case was in English.
**The recall was then run once, on 26 December 2026:** three outdated files corrected in working copies, the correct one left alone, one of the three with a flaw. [Result](second-incident-protocol.md#result-26-december-2026).

## What this does not show

- **No harm.** We do not know whether an agent read these files or acted on them. A protective patch can be sensible even when the advisory behind it was withdrawn.
- **No rate.** Code search does not see every repository, and for 6 of the 14 numbers there were more than 100 hits. The counts are a lower limit of what is public.
- **One reader.** An AI model labelled the files, and nobody checked it a second time.
- **Not only copies.** Several of these files were right when they were written, and became wrong later.
- **No demand.** That the mistake is common does not show that somebody would pay to have it repaired.
