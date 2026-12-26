# Submission checklist

**Deadline:** 17 January 2027, 11:59 PM PT. **Challenge 07, Show Your Work (Best auditability).** Read from the
[official page](https://www.hackerearth.com/lp/challenges/contextcon#challenge-7) on 2026-12-25.

## What has to be handed in

| Item | State | Who |
|---|---|---|
| Video under 5 minutes, as a link | Finished on 27 December 2026: [4:49 on YouTube](https://youtu.be/v3hfkzR-OqY), public, [what it says](demo-script.md) | Done |
| GitHub repository, public or open source, with setup instructions | [Public](https://github.com/shro-2002/countersign-recall) since 26 December 2026. Setup and every command were tried in an anonymous clone | Done |
| Slides (optional) | [Ten slides](Countersign_Recall_Pitch_Deck.pdf), with the film's address on slide 10 | Done |
| Documentation (optional) | README, [results in full](../results-in-full.md), [architecture](architecture.md), [Meko evidence](meko-evidence-matrix.md), [limits](../../LIMITATIONS.md) | Done |

## What Theme 7 asks for

| Asked | Where it is | State |
|---|---|---|
| A multi-agent system that makes real decisions | Three bank agents, live on Meko Cloud, synthetic customers | Done |
| Traces for 10 or more decisions | 36 traced decisions for each incident | Done |
| "Explain this decision" for a non-technical reader, within 2 minutes | *Overview*, *Start the 2-minute walkthrough*, then **Next step →** five times; [Meko's portal](../meko-portal-demo.md); *Investigation*, any customer | Built. The walkthrough is about 460 words, 2 minutes at 230 words a minute. **Not tried by an independent person** |
| An audit report made from trace data | *Download the recovery report*; for the real advisory it was stored in Meko and read back | Done |
| Encouraged: replay or resume a failed workflow | Stop the demonstration and press *Resume*. A finished recall was restored from Meko alone, live | Done, and a run killed while it waited for a person was continued from Meko, live |

## Before the repository becomes public

- [x] Licence: Apache-2.0 (`LICENSE`, `NOTICE`). `data/memshield/` stays CC BY-SA 4.0 and keeps its own licence file
- [x] The published branch is `main`, so that visitors see this version
- [x] No keys in the files or in the history (searched for Anthropic, NVIDIA, Groq, AWS and GitHub key patterns; the matches are test dummies)
- [x] No private e-mail address or home directory in files or history, and no personal name in the files. Commits use a GitHub no-reply address
- [x] A new repository, without the internal notes and with placeholders for the Meko datapack ids. Published on 26 December
- [x] `uv sync`, `uv run pytest -q` and `uv run python scripts/validate_claims.py` pass in a fresh clone
- [x] Only `dashboard/public/` is the web page: [checklist](hosting-checklist.md)
- [x] The repository is called `countersign-recall`. The owner's public `countersign` is another project

## Before handing in

- [x] The film and the deck say what the records say: [every claim](evidence-index.md)
- [x] The state of the correction in the original repository was read on 27 December 2026: open, no review, no comment
- [ ] The owner has listened to the film once
- [x] The film is [on YouTube](https://youtu.be/v3hfkzR-OqY) and plays without signing in; its address is in the README, on slide 10 and in these documents
- [ ] The entry form is filled in and sent
- [ ] The correction's state is read again on the day of the entry

## Optional, not needed for the submission

- The maintainers accept the [correction](https://github.com/o11y-dev/opentelemetry-skill/pull/132), submitted on 25 December 2026, open and not reviewed on 27 December 2026.
- People outside the team explain one decision within two minutes ([trial](../human-approval-test.md), [usability test](../usability-study/README.md)). **Not done**, and said so on every page where it matters.
- The [independent comparison](../comparison-study/skill-files.md).
