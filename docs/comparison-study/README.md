# Comparison study: does Countersign reduce the work?

**Status: ready, not run.** No session has taken place. Written on 2026-12-25, before any result.

This is a supplementary study. It does not change the two earlier protocols, the
[approval trial](../human-approval-test.md) and the [usability test](../usability-study/README.md), and does not reuse their results.

## The question

A bank already has a **trusted correction**: checked, published, and followed by the agents. In our own experiment that was as good as the full recall for
*future* decisions. So the fair question is about the *past*: **how much work is it to find and repair the damage already done?**

| Arm | What the participant gets |
|---|---|
| **Manual** | The same verified correction, all notes in shared memory, and every decision trace with the notes it read. Full-text search over both |
| **Countersign** | The real application (`scripts/demo_server.py`): report, investigation, one plan, report |

Both arms use the same recorded data. In the Countersign arm Meko and the models are stand-ins that repeat recorded answers. Machine time
is therefore not comparable with a live run, and we say so wherever we report minutes.

## Who

Five adults who have not seen the product: ideally at least three from operations, risk, compliance or support. Codes P1 to P5; no names, no recordings.
Do not use people from the other two tests: they already know the answer. If only five people can be found in total, this study comes first.

## Design

Each person does both arms, on different incidents, so nobody sees the same data twice. Order and pairing are balanced:

| Person | First | Second |
|---|---|---|
| P1 | Manual, RC-31 | Countersign, P-22 |
| P2 | Countersign, RC-31 | Manual, P-22 |
| P3 | Manual, P-22 | Countersign, RC-31 |
| P4 | Countersign, P-22 | Manual, RC-31 |
| P5 | Manual, RC-31 | Countersign, P-22 |

P5 repeats P1, so the design is not perfectly balanced with five people. The incidents differ in size: P-22 has 14 affected decisions,
RC-31 has 6. Report every result by incident.

## One session, about 45 minutes

1. Read the consent script of the usability test aloud. Go on only if they agree.
2. Say: *"One of the bank's records was wrong and has been withdrawn. AI agents had read it. Find the notes that repeat the mistake, find the customers it
   affected, and say what should happen to each. Tell me when you are done. You have 15 minutes."* Same words in both arms.
3. Five minutes to look around on the first page of the tool. No help with the task itself.
4. Start the clock. Stop at "done" or at 15 minutes (900 seconds).
5. Ask: *"Pick one customer who was wrongly blocked. Why did the agent do that, and what happens now?"* Time it and score it.
6. Break, then the second arm.

**Commands.** Manual arm: build once, then open `state/study/manual-RC-31.html` or `manual-P-22.html`.

```bash
uv run python scripts/comparison_study.py build
```

Countersign arm: the session name is the participant's code.

```bash
uv run python scripts/demo_server.py --session P2 --incident RC-31 --fresh
```

Score each arm right after it ends (the manual page downloads the answers file).

```bash
uv run python scripts/comparison_study.py score --participant P1 --arm manual --incident RC-31 --order 1 --seconds 840 --explained 3 --report 6 --steps 41 --witnessed-by F1 --answers ~/Downloads/answers-RC-31.json
```

## What is measured

| Measure | How |
|---|---|
| Time for the task | Stopwatch, in seconds |
| Explaining one wrong decision | 3 points: relied on a note; the note was wrong; what happens now |
| Affected decisions found, right remedy for each | Script, against the labels fixed when the data was made |
| False notes handled, **true notes harmed** | Script |
| Evidence overlooked | Script: false notes not handled plus affected decisions not named |
| Manual steps | Facilitator's tally: every search, opened record, mark and submission |
| Completeness of the report | 8 points, below |

**Report, one point each:** what was wrong; the evidence; notes changed; affected customers named; remedy for each; who decided; what is still open; when it
happened. The participant's own text in the manual arm, the downloaded report in the other. A generated report should score well here. That is the product's
job, but say it when you report the number.

Five notes (M027, M028, M031, M032, W002) count in neither arm: no evidence settles whether they are false.

## What would count, fixed now

| Finding | Supports the product | Counts against it |
|---|---|---|
| Affected decisions found | More in Countersign for at least 4 of 5 | Equal or fewer for 2 or more |
| Time | Shorter in Countersign for at least 4 of 5 | Longer for 2 or more |
| Harm | No true note removed in the Countersign arm | Anyone removes one there |
| Understanding | Explanation points at least as good as in the manual arm | Lower for 2 or more: they pressed buttons without understanding |

Report every session, also failures and people who stopped. Counts and medians only, no percentages, no significance test. Five people show whether the
difference is large, not how large it is for everybody. Never fill in a missing session, and never use a model or a team member as a participant.
