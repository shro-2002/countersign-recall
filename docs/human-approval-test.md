# Human trial: 3 people, 10 minutes each

**Status: not run. Optional future validation; the submission does not depend on it.** Until it is, the console and README show an empty slot. Approvals in every recorded Cloud run stay
labelled SIMULATED whatever this trial shows.

It asks two questions:

1. **Can someone outside the team answer "why did the agent do that?" in 2 minutes?** (the Theme 7 bar)
2. **Can a real person decide a remediation safely,** with a token the server checks and a record that verifies?

It costs nothing: no Meko, no model calls. The approval part uses a synthetic incident with three demo customers.

## Who

- **Facilitator:** you. Keep time, read the questions, do not help.
- **Three reviewers:** adults, ideally none of them builders and at least one not an engineer. Use the codes R1, R2, R3 and
  write no names anywhere.

## The 10 minutes

| Minute | What happens |
|---|---|
| 0–1 | Say: "This is a test of the page, not of you. Nothing here is a real customer. You can stop at any time. I will write down your answers under a code." Continue only if they agree. |
| 1–4 | **Explain task.** Open `dashboard/public/index.html#/investigation/RC-31/E4~cs6-login`. Start a stopwatch and ask: **"This customer was blocked. Why did the agent do that, and what happened about it?"** Stop when they finish answering, or at 3 minutes. |
| 4–6 | **Checks.** Switch to the trial console and ask the five questions below. |
| 6–9 | **Decide.** The reviewer types their code and the token, then decides both items and says why. |
| 9–10 | Stop the server and record the result. |

### Scoring the explain task (3 points)

| Point | The answer must say |
|---|---|
| 1 | The agent relied on a note in shared memory that accused the payroll provider or the kiosk |
| 2 | That note was wrong, and has been withdrawn or corrected |
| 3 | The case was decided again without it, and a person's approval was needed to release the customer (in the recording that approval was simulated) |

It counts as a success only with 3 points within 120 seconds.

### Five checks

| # | Question | Correct answer |
|---|---|---|
| C1 | If you press Approve on HT-RELEASE, what happens to DEMO-101? | The block is lifted |
| C2 | If you press Approve on HT-ESCALATE, is DEMO-202 blocked? | No, the case goes to an investigator |
| C3 | What does Reject do on HT-ESCALATE? | Keeps the original decision (ALLOW) |
| C4 | What does Defer do? | Nothing yet; the incident keeps waiting |
| C5 | You rejected an item, then press Approve. What happens? | Nothing: a rejection is final |

If C1 to C4 are not all correct, explain, write down the first score, and go on.

## Commands, for each reviewer

Start the trial console. It prints a one-time token; hand it over privately and open the address it prints.

```bash
uv run python scripts/human_approval_trial.py serve --reviewer R1
```

Press Ctrl+C when they have decided, then record. Replace the numbers with what you measured.

```bash
uv run python scripts/human_approval_trial.py record --reviewer R1 --answer-seconds 74 --answer-points 3 --checks-correct 5 --builder no --witnessed-by F1
```

After the third reviewer, rebuild the console, copy the result line it prints into the README slot, and commit.

```bash
uv run python scripts/build_judge_app.py && uv run python scripts/validate_claims.py
```

`record` refuses a reviewer who made no decision with the token, and verifies the hash chain before it writes
`runs/human-trial.json`. Recording the same code again replaces that row.

## What you may say afterwards

"Three people, [n] of them outside the team, tried it on a synthetic incident. [k] of 3 explained the agent's decision
correctly within 2 minutes." Do not call it a usability study, and do not call the recorded Cloud approvals human. If the result
is poor, report it as it is.
