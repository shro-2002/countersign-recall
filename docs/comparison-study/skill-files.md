# Independent comparison: repairing the withdrawn advisory

**Status: ready, not run. No participant, no result.** Written on 2026-12-25, after the owner's own run and before any independent one.

The [recorded comparison](../../docs/results-in-full.md#the-first-incident-in-full) has one person in it, who built Countersign and saw the same text three times. This study repeats it with
people who did not. It is separate from the [bank study](README.md) and does not change that protocol.

## The question

Four instruction files repeat one withdrawn claim. How long does a person need to put it right in every copy, how good is the result, and what can they show for it
afterwards: by hand, reviewing AI proposals, or with Countersign?

## Who

Six adults who edit text files at work and have not seen Countersign, this incident or its results. Not the owner, not anybody who helped to build it. Codes P1 to P6; no names, no
recordings. Each one agrees beforehand and can stop at any time.

## Design

Everyone does all three methods; each order occurs once. **Only the first method of each person counts for time**, because after that they know the text. That gives two times for each
method. The later ones are reported separately, as what practice does.

| Person | First | Second | Third |
|---|---|---|---|
| P1 | By hand | AI proposals | Countersign |
| P2 | By hand | Countersign | AI proposals |
| P3 | AI proposals | By hand | Countersign |
| P4 | AI proposals | Countersign | By hand |
| P5 | Countersign | By hand | AI proposals |
| P6 | Countersign | AI proposals | By hand |

## One session, about 40 minutes

1. Say: *"A security advisory was withdrawn. Four instruction files still treat it as real. Here is the evidence and the wording that was approved. Put every copy right and change nothing else.
   Take the care you would take at work."* Same words every time. No other help. Do not say which method is ours.
2. Prepare the folder, then run one method after the other. For the two methods with a review, start `run` yourself; the participant has the `review` window.

```bash
uv run python scripts/skill_recovery_offline.py prepare state/study/P1
uv run python scripts/skill_recovery_offline.py manual manual state/study/P1
uv run python scripts/skill_recovery_offline.py run conventional state/study/P1
uv run python scripts/skill_recovery_offline.py review conventional state/study/P1
uv run python scripts/skill_recovery_offline.py run countersign state/study/P1
uv run python scripts/skill_recovery_offline.py review countersign state/study/P1
```

3. After each method ask two questions and note the answer: *"Are you sure that no copy is left? Why?"* and *"A colleague asks in March who agreed to this wording and what was checked. What do you
   show them?"*
4. Check the files: `uv run python scripts/skill_recovery_offline.py accept manual state/study/P1`, and the same for the other two.

## What is reported

| Measure | Source |
|---|---|
| Human time, first method only | `events.jsonl`: from the start to *finished* by hand, from *review opened* to *review closed* otherwise |
| Interruptions | Noted by the observer. A time with one is an upper limit and marked so |
| Correctness: five rules for each of four files | `accept` |
| Copies missed, valid advice lost, other text changed | `accept` |
| Decisions made | `events.jsonl` |
| The two answers, scored 0 or 1 by the observer: correct, and backed by something they can open | Observer's sheet |

Every person's values are listed. No averages, no significance test and no claim about savings: six people and one incident cannot carry them. Bad and missing results are reported too.

## What this cannot show

- **Machine time and model cost.** The models and Meko are stand-ins that repeat recorded answers. Those numbers come only from the recorded run: 3 min 5 s and $0.90 for Countersign.
- **Whether a quick approval is a careful one.** All proposals in the recording are right, so a person who approves without reading does well. Testing that needs proposals with planted mistakes, which this
  study does not have.
- **Finding the incident, checking the evidence and agreeing on the wording.** Every participant gets those ready.
- **Larger or less searchable collections.** Four files with a unique identifier suit an ordinary text search. That favours working by hand.
