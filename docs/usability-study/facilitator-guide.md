# Facilitator guide

## Before each session (5 min)

1. Open a **new private window**, so that the welcome message appears and no earlier practice decisions remain.
2. Open the public page (`dashboard/public/index.html` or the hosted link). Press nothing. The participant decides whether to
   take the guided investigation; write down which they chose. If they take it, start T2 only after it ends.
3. Have the results sheet (`results-template.csv`) and a stopwatch ready. Keep `scoring-rubric.md` out of sight.
4. Fill `participant`, `date`, `role_category`, `ai_familiarity` (ask: "From 1, never used AI tools at work, to 5,
   build AI systems, where are you?").

## Session plan (30 min)

| Time | Step |
|---|---|
| 0–2 | Consent script; record answers |
| 2–4 | Warm-up: "In one sentence, what is your job?" "Have you ever had to find and fix everything that relied on a wrong piece of information?" (note answer, do not discuss) |
| 4–24 | Tasks T1–T6 from `task-sheet.md`, in order. Ask the SEQ after each: "Overall, how easy or hard was that task? 1 = very hard, 7 = very easy." |
| 24–28 | Questionnaire (q1–q5 in the task sheet) |
| 28–30 | Open questions: "What was most confusing?" "What would you change first?" "Where, if anywhere, would you use this?" Then answer their questions and clear the browser data. |

## How to behave during tasks

- Ask participants to **think aloud**. If they go quiet for 20 s: "What are you looking at now?"
- Do not explain the screen, the product or the terms. If asked "what does X mean?", answer: "What do you think it
  means?" and note the term in `confusions`.
- **Hint rule.** Give a hint only if the participant is stuck for 90 s or asks to give up. The only hint allowed is
  pointing to the relevant menu item (named in the rubric). Mark the task `aided`. If still stuck after 2 more
  minutes, mark `failed` and move on.
- Never correct an answer during the session. Never say whether an answer is right.
- Write down exact words for anything surprising (`quotes`), and every place where they hesitated or misread
  something (`confusions`, with the screen name).

## Timing T2 (time to explain a decision)

Start the stopwatch when the participant has finished reading T2 aloud. Stop it when they say they are done or
pause for 10 s after giving an explanation. Cap at 300 s (record 300 and score what they said). Score with the
3-point rubric immediately after the session, from your notes.

## After each session (10 min)

1. Score T2–T5 with `scoring-rubric.md`; fill all CSV fields; leave a field empty rather than guessing.
2. Clear the browser's site data ("Clear my practice decisions" under Audit and evidence, Approvals, then close the private
   window).
3. Do not change the console between sessions. If a blocking bug appears, stop the study, fix it, note the change and
   which participants saw which version (`console_version` column = git commit).
