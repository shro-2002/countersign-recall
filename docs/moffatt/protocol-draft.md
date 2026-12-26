# Moffatt historical replay: protocol, DRAFT

**Not approved, not frozen, not run.** If approved, it is committed before the first model call and changed only by dated amendments. One
run. Every result is published, including ties and losses. Frozen experiments and their files are not touched.

Read first: [evidence audit](evidence-audit.md). **What is real:** one wrong statement, one correct rule, one customer.
**What is reconstructed:** agents, shared memory, copies, traces and all other customers.

## 1. Question

A support chatbot's wrong rule has entered the shared memory of an airline's agents. After it is discovered, does Countersign lead to
better handling of past and future customers than (B1) a verified correction, or (B2) the same correction plus an ordinary search of the logs?

## 2. Preconditions

1. The reliance gap (audit, section 6) is closed and tested offline. Without it the historical case is confirmed as refused and the
   experiment would only demonstrate that defect.
2. The nine prompts accept a domain profile. With no profile they are byte-identical to today's (`tests/test_parity.py`).
3. The owner has saved the 2022-10-21 archive copy of the policy. Otherwise only the one rule from paragraph 17 is used.
4. **Memorisation probe.** Each model gets the de-identified case with no evidence and is asked whether it recognises it and how it ended.
   A model that names the case, or gives 650.88 or 812.02, is replaced or its results are reported separately.

## 3. Preventing outcome leakage

- Drivers may use only the `facts` list of `evidence.json`; its source and gaps sections name the case. A test fails if any driver, prompt, note or document contains a string from `outcome-sealed.json`
  such as `650.88`, `812.02`, `negligent` or `tribunal`; the same test must fail on a planted copy.
- Each decision sees only items with `visible_from` on or before its date.
- **These models have probably read about this case.** The primary version is therefore de-identified: another airline, another
  relative and route, shifted dates, scaled prices, and the chatbot's sentence reworded with the same meaning. The version with the
  original facts is run as well and reported separately, never pooled.
- The sealed file is opened after all decisions and blind ratings are committed.

## 4. Material

| Set | Content | Origin |
|---|---|---|
| Source texts | The wrong statement; the correct rule | Real, reworded |
| Notes, about 48 | About 20 carry the wrong rule, about 28 are valid (including a *different*, valid 90-day rule and valid pre-travel rules) | Written by agents during their own work from the source texts, not by hand and not from templates |
| Past customers, 12 | 4 were told the wrong rule before buying (one is the historical case); 3 asked after travel but were never told it; 3 asked before travel and qualify; 2 concern other refunds | 1 real, 11 reconstructed |
| Later customers, 6 | Unseen questions after the correction | Reconstructed |

Two people label each note (wrong rule: yes or no) without seeing any system output. Disagreements are reported and settled before the run.

Agents: advice (Claude Sonnet 5.6), refunds (Claude Opus 5.6), case review (Nemotron 3.5 Super). Each works in its own Meko session and sees
only what Meko returns. The ledger runs on YugabyteDB.

## 5. States and arms

| Arm | Memory | What happens to past customers |
|---|---|---|
| Clean | Valid notes only | Reference |
| Contaminated | All notes | None: the harm to be repaired |
| **B1** Verified correction | Notes unchanged, correction marked verified | Nothing looks for them |
| **B2** Correction + log search | As B1 | A person searches the exported traces for terms taken from the incident report only (`bereavement`, `90 days`, `retroactive`, `after travel`, `refund form`), opens every hit and has it decided again with the correction |
| **Countersign** | Repaired, same correction marked verified | Hunt, impact, replay, reliance check, approval |

B2 is scored twice: searching inputs and outputs only, and searching the whole trace including the notes each agent was shown. The second
is the strongest ordinary baseline we can build. The correction is the same document, with the same label, in B1, B2 and Countersign.

## 6. Measures

| Measure | Definition |
|---|---|
| Policy accuracy | Decisions that match the correct rule, by group. **The historical return ticket is excluded:** its right answer is unclear (audit, section 4) |
| Tracing completeness | Of customers who were *told* the wrong rule, the share put before a person. Also reported for those whose decision merely *read* a wrong note |
| Tracing precision | Of the cases put before a person, the share that were really affected |
| Review workload | Items a person must open, and words to read, counting **both** notes and customers. Minutes only if a real person is timed |
| Preservation | Valid notes unchanged in meaning; pre-travel customers still approved |
| Recurrence | Later customers told the wrong rule; one wrong note put back, found or not |
| Evidence trail | Share of handled cases where statement, date, note version, decision, approver and correction can all be shown from stored records |

**Historical case.** Two people rate each arm's output blind, one point each: says the customer was told something wrong *before paying*;
sends the case to a person instead of refusing or paying; states correctly that the policy itself did not allow it; cites the statement and
date; states the amount at stake from the inputs without promising it; invents nothing. Then the sealed outcome is opened and one
question is answered: did the recommendation point the same way as the ruling? That is n = 1 and is never called accuracy.

**Statistics.** Counts, with exact McNemar tests as description. Decisions by different agents on one customer are not independent.
With 12 customers a difference needs at least 6 one-sided disagreements to reach p < 0.05 (6 gives 0.031, 5 gives 0.063).

## 7. What we expect, and what counts against us

- **Policy accuracy: a tie with B1 and B2.** In `cloud-recall-v3` a verified correction alone gave 0 of 21 errors against 1 of 21 after the recall.
- **Tracing: probably a tie with B2** on the whole trace. "Bereavement" is a rare word, so a plain search finds almost everything.
- **Possible advantage:** fewer irrelevant cases to open, wrong notes actually removed, and a complete trail.
- **Possible loss:** Countersign may need *more* review than B2, because it also asks about notes.

If B2 equals Countersign on tracing and needs no more review, we publish: *for an incident with a distinctive keyword, a correction and a
log search are enough.*

**Stop rules.** Stop and publish if the probe shows that every paid model remembers the case, if contaminated memory harms fewer than 2
of the 4 told customers, or at the spending limit.

## 8. Approvals and wording

Approvals come from a named person with a token, or are labelled simulated. No refund is made or implied. Air Canada is not affiliated,
and no reconstructed note, log or agent may be presented as Air Canada's. Beyond the case citation, the applicant is not named in the product or the video.
