# Evidence audit: Moffatt v. Air Canada, 2024 BCCRT 149

Date: 2026-12-25. Status: audit only. Nothing was run on Meko or a paid model, and no product code was changed.

Machine-readable: [evidence.json](evidence.json) (what an agent may see, with dates) and
[outcome-sealed.json](outcome-sealed.json) (findings and withheld facts, never shown to an agent).

## 1. Sources and how far each was read

| Source | Read | Use |
|---|---|---|
| [The judgment](https://www.thesedonaconference.org/sites/default/files/meeting_paper/Moffet%20v%20AirCanada.pdf), 9 pages, 47 paragraphs, SHA-256 `9da20ce2…1395` | In full, text and page images | The only authority for what happened |
| [Air Canada bereavement page, public edition](https://www.aircanada.com/ca/en/aco/home/plan/special-assistance/bereavement-fares.html) | In full, 2026-12-25 | **Today's** policy only |
| Same page, `/ado/` edition (the link first supplied) | Its text loads for a fetch tool; a browser is sent to a travel-agency sign-in page | Do not give judges this link |
| [Internet Archive copy, 2022-10-21](http://web.archive.org/web/20221021070849/https://www.aircanada.com/ca/en/aco/home/plan/special-assistance/bereavement-fares.html) | **Not read.** The archive's index says it exists; our fetch tool cannot open that site | Would be the best evidence of the 2022 policy. The owner should open and save it |

## 2. What the record shows

| Date | Fact | Paragraph | Basis |
|---|---|---|---|
| 2022-11-11 | A grandmother dies; the applicant looks for a bereavement fare on the website | 13 | Stated as fact |
| 2022-11-11 | The chatbot says a claim is possible after travel, within 90 days of ticket issue | 15 | Screenshot, partly elided |
| 2022-11-11 | The page the chatbot links to says the opposite: no requests after travel is completed | 16, 17 | Partial screenshot |
| 2022-11-11 | Outbound ticket, departs 12 November, $794.98 | 18 | Found |
| 2022-11-11 | By phone: about $380 per flight. Nothing on claims after travel | 19 | Applicant's statement; absence of evidence |
| 2022-11-16 | Return ticket, departs 18 November, $845.38 | 18 | Found |
| 2022-11-17 | First application for the reduced fare | 20 | Found |
| 2023-02-05 | Screenshot, refund form and death certificate sent or confirmed | 21 | Email |
| 2023-02-08 | A representative concedes that the chatbot was misleading and says the issue was noted for an update | 22 | Email |
| 2024-02-14 | Order: $812.02 = $650.88 damages + $36.14 interest + $125 fees | 44 | Order |

Reasons, in short: the airline answers for its chatbot (27), did not take reasonable care (28), reliance was reasonable (29), and the
tariff defence failed for lack of the tariff text (31).

## 3. What the record does not show

- **What the chatbot was.** Air Canada told the tribunal nothing about it (14). No logs, prompts, knowledge source or memory.
- **Why it was wrong.** A bad note in memory is one possible cause. A stale document, a script or a model's invention are others.
- **Anyone else affected.** How long the answer was given, and to how many customers, is unknown.
- **Whether the chatbot was fixed.** Only the intention is recorded (22).
- **Who refused the refund, when, and in what words.**
- **The full policy of November 2022.** One rule is confirmed (17). Today's other terms (10-day window, excluded fares, who counts as
  family) must not be presented as the 2022 policy.
- **Whether the order was paid.**

## 4. Two traps in the record

**The amount.** The printed components do not add up to the printed totals (our arithmetic, checked on the page images):

| | Components | Sum | Printed |
|---|---|---:|---:|
| Paid | 794.98 + 845.38 (paragraph 18; 38 and 39 agree) | 1,640.36 | 1,630.36 (34, 40) |
| Outbound at the reduced fare | 380 + 62.12 + 22.11 (38) | 464.23 | 474.23 |
| Difference | 1,640.36 − 969.48 | 670.88 | 650.88 (40) |

$650.88 is the order and must be quoted as such. A system that adds correctly will not reach it, and one that outputs it from the inputs
alone has probably **remembered** the case. So the amount cannot be a test answer. It is useful as a memorisation alarm.

**The dates.** The first application (17 November) came one day *before* the return flight (18 November). For that ticket travel was not
complete, so even the correct policy does not clearly say "decline". The judgment does not discuss it. No answer key may assume it.

## 5. Real, unavailable, reconstructed

| Part of a replay | Status |
|---|---|
| The wrong statement and the correct rule | **Real**: one sentence each |
| One customer, two tickets, one dispute, one acknowledgment | **Real** |
| Tribunal findings | **Real**, sealed |
| The full 2022 policy | **Unavailable** until the archive copy is saved |
| The agents, their shared memory, copies of the wrong note, retrievals, decision traces | **Reconstructed**. Must be labelled so everywhere |
| Other customers, later customers | **Reconstructed** |
| Any refund | **Never executed.** A replay can only recommend that a person reviews the case |

**Consequence.** The record holds one wrong statement and one affected customer. Finding copies, tracing impact and preserving valid
notes would be measured entirely on material we make ourselves.

## 6. Can today's Countersign investigate this incident?

Partly. The engine fits. The part that decides what a customer is owed does not. Checked at commit `930bcd8`.

| Capability | Fits? | Evidence |
|---|---|---|
| Find and repair the wrong rule, keep valid ones | Yes, for note sets up to 200 | `scoped_candidates` reads every note; five actions in `hunt.py` |
| Replay decisions, ledger, approvals, audit chain | Yes | `orchestrator.py`, `store.py` |
| Domain wording | No | Nine prompts say "a bank" or "fraud team"; severity knows only payments and logins |
| Answers | Awkward | Only `BLOCK` and `ALLOW` exist |
| **Remedy for a customer who relied on the wrong information** | **No** | See below |

**The gap that matters.** Countersign treats a decision as harmful when repairing the memory *changes* it. In Moffatt the harm is
different: the policy never allowed the claim, so on repaired memory the refusal *stays* a refusal. We passed three made-up decisions
through the unmodified `build_queue` and `_checked` functions, offline:

| Decision | Before, after repair | Action | Shown to a person? |
|---|---|---|---|
| Control: payment wrongly held | BLOCK, ALLOW | RELEASE, harm 3 | Yes |
| Advice "you can claim later" | ALLOW, BLOCK | ESCALATE, **harm 0**, ranked last | Yes |
| **Refund refused to the customer who was given that advice** | BLOCK, BLOCK | **CONFIRM, harm 0** | **No** |

So the product would repair the note and then quietly confirm the refusal that the tribunal found the airline liable for. It escalates
that item only if the agent gave no usable answer or still read a flagged live note. This is a real product gap, found by reading a real case.

**Size of the change needed.** Moderate, not architectural: a domain profile for the nine prompts with today's text as the default, and
a rule that any customer who was *told* the withdrawn claim goes to a person whatever the replay says.

An in-project audit by an AI assistant (Claude). It is not legal advice and not an outside review.
