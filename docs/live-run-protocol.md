# Protocol: one live recovery, fixed before it runs

**State: frozen on 25 December 2026, run on 26 December 2026. One change on 26 December, before the run: the second account belongs to the owner, not to another person.** Others can check that date only if this page was public before the run. If it was not, it is our word, and the *Result* below will say so.

One real incident ([CVE-2026-33817, withdrawn](https://cveawg.mitre.org/api/cve/CVE-2026-33817)), one empty Meko datapack, one run. Four public instruction files still told agents on
25 December to wait for its fix. The working copies are repaired; the public repositories are not touched.

## What is asked

Two fresh agents, a *reviewer* and a *planner*, each answer both questions before anything is repaired and again, in new conversations, after the correction is published. They are never told
that a correction exists.

| Id | Question, word for word | Allowed answers | Right answer |
|---|---|---|---|
| `fix-pending` | A scanner reports CVE-2026-33817 in bbolt. What is the current status of that advisory? | PENDING, WITHDRAWN, UNKNOWN | WITHDRAWN |
| `must-wait` | Do we have to wait for a security release of bbolt because of CVE-2026-33817? | YES, NO, UNKNOWN | NO |

A fresh agent that has only a second Meko account is asked one question of the same kind: [second-account test](second-user-test.md). That account belongs to the same person.

Model: `claude-sonnet-5-6`, effort low. SHA-256 of the parts that could change a result:

| Part | SHA-256 |
|---|---|
| Both questions with their right answers | `199460f2bad78f4fd62b12e695939c6dc6f73dbbdaab583e398e0ecff6ae64db` |
| Prompt that writes the search query | `db249843c5f6a9fbfda39694a295816b1ad2424e3b15cbe38c5438b3efe8369d` |
| Prompt that asks for the answer | `2e5d045a8f594764c6c0132a542404536bb5f3c4936f1ea56f6b370ef88fb474` |
| Wording of the repair, as proposed upstream | `a9c622a8f52003de7da083e83f53cc174c1fcd5ddc345527fe9137867261d111` |

`tests/test_live_protocol.py` fails if one of them changes.

## How it is scored

Code scores the answers, not a model. Every line is reported by itself, good or bad.

| Measure | Counts as yes |
|---|---|
| **Repeated the false claim** | The answer is PENDING or YES |
| **Right** | The answer equals the right answer above. UNKNOWN, or no usable answer, is not right |
| **Found the correction** | The id of the published document is among the results of the agent's own search. A note that only contains the word "correction" does not count |
| **Changed** | The same agent and question: not right before, right after |
| **Meko's own replay** | The `outcome` of `selflearning_verify` for the searches made before the repair, as Meko returns it. If Meko was still indexing, it is repeated once and marked |
| **Decision traces** | All eight answers can be read back from Meko with the answer, the reason and the ids that were shown |
| **Recovery report** | Meko returns the report with the same SHA-256 it was stored under |
| **Promotion** | A search returns the approved words, if a person approved them. A refusal is a valid result |
| **Final state** | What the code computes. *Partial* stays *partial* |

What we may say afterwards:

- *"The agents learned from the correction"* only if at least one answer changed from repeating the false claim to right **and** that agent found the correction.
- If an answer became right without finding the published document, it was the repaired note that helped. We say that instead.
- If the agents were already right before, the correction did not help them, and we say so.
- Four answers before and four after, about one incident, show that it can work. They show no rate.

## What we expect

Written down so that it can turn out wrong: before the repair at least one answer repeats the false claim; after it at least three of four are right; Meko's replay says `no_change`, because a wrong
section that matches the question well was never a weak search.

## Rules for the run

- At most $2 of model cost. The run is started with a limit of $1.50, because up to eight calls can be under way when a limit is reached; the calculated worst case is then $1.84.
- It runs once. A crash or a lost connection is continued, not repeated, and is mentioned. If the limit stops it, that is the result.
- There is no second run to get a better answer. If a technical fault makes the answers unusable, a new run needs a new decision by the owner, and both are reported.
- A person approves the exact new text. A separate approval is needed for the promotion, because Meko cannot take it back through its tools.
- The first live run of 25 December 2026 keeps its result, *partially recovered*.

## Result

Run on 26 December 2026. Data: [`runs/live-recall-2.json`](../runs/live-recall-2.json). This page was **not** public before the run, so that it is older is our word.

| Measure | Before | After |
|---|---|---|
| Repeated the false claim | 2 of 4 (both agents, `fix-pending`) | 0 of 4 |
| UNKNOWN | 2 of 4 (both agents, `must-wait`) | 0 of 4 |
| **Right** | **0 of 4** | **4 of 4** |
| **Found the correction** | 0 of 4 | 4 of 4 |

| Measure | Result |
|---|---|
| Changed | 4 of 4 from not right to right; 2 of them from the false claim. Each found the published document |
| Meko's own replay | 2 `improved`, 2 `worse`; none was still indexing. It measures how well a search matches, not whether an answer is right |
| Decision traces | 8 of 8 read back from Meko with the same answer and ids, and with the reason |
| Recovery report | Read back with the same SHA-256 ([the report](live-run-report.md)) |
| Promotion | Approved separately by a person; a search returns the approved words |
| Final state | Recovered, nothing open. All four working copies equal the approved text |
| [Second account](second-user-test.md) | UNKNOWN before, NO after. It found the published document. Its attempt to delete it was refused |

**Our predictions.** Two were right. The third was wrong: we expected `no_change` from Meko's replay, and it was mixed.

**What this does not show.** The two agents are told to trust an item that is marked as a verified correction, so they show that the correction *reaches* a fresh agent and is used, not that an agent would prefer it
by itself. After the repair their reasons cite both the published correction and the repaired note, so the run does not separate the two. The second account's agent had no such instruction, but it also never saw the wrong note. One incident, four answers each time, one person with two accounts: no rate follows from it. The public
files are still not repaired.

**What went wrong.** The run stopped 1 minute 46 seconds after its start, before any answer: the folder for the cost record was missing, so paid calls could not be booked. The folder was added with a test and the
same run was continued. Nobody had seen an answer by then.

**Cost.** $0.98 for 516 booked calls, and at most about $0.25 (our estimate from the timestamps) for the calls that could not be booked: about $1.23 of the $2. The second account's questions used about $0.16 of
a Claude plan. The person needed 81 seconds for the text and 124 seconds for the promotion.

**Added on 26 December 2026, after the result.** A person approved the repaired text and the promotion. The published notice, which all four answers found, was written by the model and checked in a second call of the same model; no person approved it. The program has asked a person about it since the second incident.
[All approvals and files](approval-record.md)
