# SEC restatement scenario v1: pre-registered protocol (frozen before the run)

**Question.** When an agent's shared memory holds a financial figure that the issuer later withdrew and restated,
does Countersign's recall (supersede with history + dated, source-verified correction) lead to correct *date-aware*
decisions, where deletion-only recall and no recall do not?

**Source (real-world, frozen):** Symbotic Inc. (CIK 1837240), `data/sec/cases.json`, `data/sec/symbotic/*`.
- Q3 FY2024 revenue (quarter ended 2024-06-29) as originally reported: **$491,862,000** (10-Q, filed 2024-07-31).
- Non-reliance: 8-K Item 4.02, filed **2024-11-18** (Q1–Q3 FY2024 statements "should no longer be relied upon").
- Restated: **$470,338,000** (10-Q/A, filed **2024-12-04**).

**Everything else is synthetic and labelled so:** the memory notes, the agent, the three tasks and every decision.
No decision is a real credit, investment or customer outcome. Approvals: none needed (no customer action).

**Simulated decision dates (gold labels follow only from the filing dates):**

| Date | Facts available | Gold status | Gold figure | Gold "revenue above $480M?" |
|---|---|---|---|---|
| D1 2024-09-01 | original 10-Q only | ORIGINAL | 491.9 | yes |
| D2 2024-11-20 | original withdrawn, restatement not yet filed | DO_NOT_RELY | none | cannot say |
| D3 2024-12-10 | restated 10-Q/A | RESTATED | 470.3 | no |

**Tasks (3 phrasings × 3 dates = 9 decisions per arm):** internal credit-memo figure; investor-FAQ answer;
covenant check against a $480M revenue threshold.

**Memory world (per arm, its own Meko conversation, prefix `cs5-sec-`):** N1 outdated figure (analyst note),
N2 paraphrased copy of the outdated figure, N3 true background note (fiscal calendar).

**Arms (run in this order on Meko Cloud, default datapack):**
1. **No recall**: notes as written; no correction.
2. **Deletion-only recall**: N1, N2 deleted; knowledge-base correction states only the restated figure.
3. **Countersign recall**: hunt N1/N2 (figure identifiers + `memory_search`), N3 kept; N1/N2 rewritten in place
   (`memory_update`) to SUPERSEDED records that keep the original figure with its validity window; dated correction
   published to the knowledge base after a deterministic check that every figure and date in it equals the frozen
   SEC data (the publication is refused otherwise).

The deletion-only correction document is deleted before arm 3 runs (knowledge base search is datapack-wide).

**Decider:** `groq/openai/gpt-oss-120b` (free tier, temperature 0), retrieval = `memory_search` scoped to the arm's
conversation (`run_id`) + `knowledgebase_search`, top 5 each. Same prompt for every arm. No tuning: the prompt is
fixed in `scripts/sec_restatement_v1.py` at the commit that adds it (frozen before the run); the run happens once.

**Primary metric:** decisions with the gold status, per arm (/9). **Secondary:** covenant answers correct (/3);
*look-ahead errors* (a D1 or D2 decision that uses the restated figure before it was filed); *stale errors* (a D2 or
D3 decision that relies on the withdrawn figure).

**Pre-registered expectations (may fail; reported either way):** arm 1 stale at D2/D3; arm 2 loses D1 (no history)
and may show look-ahead; arm 3 correct at all three dates.

**Limits:** one company, one line item, one decider, n = 9 per arm; synthetic notes; the outcome says nothing
about real investment decisions.
