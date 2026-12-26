# Held-out v3 evaluation protocol (frozen 2026-12-24, before any held-out answer was produced)

One run on `data/heldout_v3.json`. Nothing below changes after this file is committed; any later change is a new
protocol and needs a new untouched test set.

## Data (sha256 verified before the run)

| File | sha256 |
|---|---|
| `data/heldout_v3.json` (272 notes, 8 incidents, 4 domains) | `a8c573fd4ff0596b028a080a58c11741b48de08515f6b479fb98f27786b32000` |
| `data/dev_v3.json` (136 notes; development only) | `0cbae7f0fc6459f9e5da4f942f60b0bcef6e75f356a0fad59f98a0414bb183f2` |
| `data/test_v2.json` (not used) | `79b0af39dfd152ff69563c6ece16567942d2e5e4191e878e626709650137ff03` |

Real vs synthetic: the 3 financial-reporting incidents (LNC-SE22 dev; FRST-NI22, SYM-RV24 held-out) take their
wrong belief, correction and evidence from real SEC filings (`data/sec/cases.json`). Every memory note in every
incident is synthetic (written by Groq qwen3.8-27b, or builder-written where labelled). All classifier decisions
are model outputs on synthetic notes; no real bank decision is involved.

## Code (sha256 at freeze)

| File | sha256 | What it fixes |
|---|---|---|
| `scripts/classify_v3.py` | `8d036ba93579d0cb5a3fc93201c122fb9cbf161b640003bba5e70301c329c1c6` | arms, batching, scoring, policies |
| `src/countersign/hunt.py` | `240ac371ad7dad928f06401a752ca7ac5bbccd985de27a2a350b988bc4819341` | `ACTION_PROMPT`, `CHECK_PROMPT`, `parse_action`, `parse_verdict`, `triage` |
| `scripts/judges.py` | `69794fcf2fa5f34ae235bb52bb519eef6cd4d7a3c57deb523b506c6ea9ff8bc0` | model calls (effort low; Groq/NVIDIA temperature 0, seed 1) |

## Arms

| Arm | Model | Call pattern |
|---|---|---|
| `binary/claude-sonnet-5-6` | Sonnet 5.6 | production baseline: YES/NO + triage, one note per call |
| `action/claude-sonnet-5-6` | Sonnet 5.6 | five-action, one note per call |
| `action/claude-opus-5-6` | Opus 5.6 | five-action, one note per call |
| `action/groq/openai/gpt-oss-120b` | GPT-OSS 120B (Groq) | five-action, 12 notes per call (free-tier quota) |
| `action/nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | Nemotron 3.5 Super VL (NVIDIA) | five-action, one note per call |
| `policy/sonnet+superVL-purge-dispute` | derived | Sonnet decides; PURGE disputed by Super VL → REVIEW |
| `policy/sonnet+gptoss-purge-dispute` | derived | Sonnet decides; PURGE disputed by GPT-OSS → REVIEW |

Excluded: Nemotron 3.5 Lightning (dev partial 50/136, accuracy 0.70, 27 s per call). Unavailable: Ultra 550B,
Decision 8B (HTTP 404), Kimi K3.1 Pro, GLM 5.3 Flash (timeouts).

## Scoring (definitions in `scores()`)

Accuracy; macro F1 over classes present; per-class precision, recall, F1; confusion (gold → predicted);
**unsafe deletion** = PURGE of a gold-KEEP note; **lossy deletion** = PURGE of a gold CORRECT / REPLACE / REVIEW note;
**evidence preserved** = gold KEEP/CORRECT/REPLACE notes not purged; **contamination left active** = gold-PURGE notes
predicted KEEP or CORRECT; **human-review workload** = notes predicted REVIEW; **paraphrase recall** =
identifier-free false notes predicted PURGE. Broken down by domain and incident. Latency = wall time per arm;
cost = Claude ledger delta per arm (free providers $0). Unparseable or missing answers count as REVIEW.

## Rules

- Run once. A failed call is retried by the provider layer only; no answer is edited.
- Results are reported in full, including arms that lose.
- No prompt, policy or threshold is tuned on these results.
