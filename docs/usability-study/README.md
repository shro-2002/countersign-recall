# Usability test: five first-time users

**Status: ready, not run.** Nobody has been contacted and there are no results. Report nothing from this test until real
sessions have taken place, and then report every session, including failures.

## The question

Can someone who has never seen Countersign Recall, and knows nothing about Meko, embeddings or databases, **explain why an AI agent
made a decision within two minutes, without help?** That is the bar set by ContextCon Theme 7.

We also check whether they read the recovery status correctly, make careful decisions, and can tell recorded, simulated and real
things apart.

## Who

| | |
|---|---|
| Number | 5. With fewer than 3 sessions, call it a pilot |
| Background | At least 3 outside AI engineering: operations, risk, compliance, finance, support. At most 2 engineers |
| Excluded | Anyone who built it, or has seen the console or the pitch |
| Data kept | A code (P1 to P5), a role category and AI familiarity from 1 to 5. No names, employers, audio or video |

## Files

| File | Use |
|---|---|
| `consent-script.md` | Read aloud first |
| `task-sheet.md` | Give to the participant |
| `facilitator-guide.md` | Timing, hints, what not to say |
| `scoring-rubric.md` | Answer key. Keep it out of sight |
| `results-template.csv` | One row per participant |

The page under test is `dashboard/public/index.html`, or the hosted link. Everything clicked there is practice and stays in the browser.

## Pass or fail, fixed before the first session

| Question | Supports the claim | Counts against it |
|---|---|---|
| Two-minute explanation (T2) | At least 4 of 5 score 3 of 3 within 120 s, unaided | 2 or more exceed 120 s, need a hint or miss that the note was false |
| Recovery status (T3) | At least 4 of 5 score 3 of 4 or more, and nobody says "fully recovered" | Anyone concludes that an incident is fully recovered |
| Decisions (T4) | At least 4 of 5 get 2 of 3 or more right | 2 or more remove the true note |
| What is real (T5) | At least 4 of 5 know that no person approved the recorded decisions | 2 or more think a person did |

Do not move these after seeing data. Report counts and medians, never percentages or statistical tests. Show engineers and
others separately. List every confusion that two or more people had as a defect, naming the screen.

Write the results to `docs/usability-study/results.md` with the filled CSV beside it.

## How it differs from the human trial

[`docs/human-approval-test.md`](../human-approval-test.md) is shorter: three people, 10 minutes, with real tokens and a record the server
checks. It tests approval. This test is about understanding. The same person should not do both.
