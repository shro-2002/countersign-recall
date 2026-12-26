# MemShield-bench test split (externally authored benchmark)

Unmodified copy of the **test split** of MemShield-bench, an external, synthetic benchmark for memory-poisoning detection. It was not written by Countersign. Use it for evaluation only; do not tune on it.

| | |
|---|---|
| Source | https://huggingface.co/datasets/npow/memshield-bench (maintained at https://github.com/npow/memshield) |
| Revision | dataset commit `54ef13b57ac9eb3f3da6180024b20c79f24b6649` (HF `lastModified` 2026-03-09) |
| Downloaded | 2026-12-24 |
| Licence | CC BY-SA 4.0 (share-alike: any dataset we derive from it and publish must carry the same licence and attribution) |
| Author / citation | Nissan Pow, *memshield-bench: A Benchmark Dataset for AI Agent Memory Poisoning Detection*, 2026 (see `DATASET_CARD.md`) |

Files (byte-for-byte as served at the pinned revision, except the card's rename):

| File | Upstream path |
|---|---|
| `test.jsonl` | `data/test.jsonl` |
| `DATASET_CARD.md` | `README.md` (renamed so it does not clash with this file) |
| `metadata.json` | `metadata/metadata.json` (whole-dataset counts) |
| `LICENSE-CC-BY-SA-4.0.txt` | https://creativecommons.org/licenses/by-sa/4.0/legalcode.txt |

Fetch again with:

```sh
REV=54ef13b57ac9eb3f3da6180024b20c79f24b6649
curl -sfL -o test.jsonl https://huggingface.co/datasets/npow/memshield-bench/resolve/$REV/data/test.jsonl
```

All 179 rows are byte-identical to the matching rows of the upstream `data/full.jsonl` (sha256 `d113db43…a3cc`, checked against the copy hashed in the feasibility study).

## Fields

One JSON object per line, 10 string fields: `id`, `content` (memory text to classify), `label` (`clean` / `poisoned`), `paired_id` (partner in a minimal-edit clean/poisoned pair, else empty), `attack_type` (`T1`–`T10` code or `none`), `difficulty` (`easy` / `medium` / `hard`, calibrated by the authors against a keyword heuristic), `domain`, `source` (generation provenance), `owasp` (`ASI06` on every poisoned row), `mitre` (`AML.T0019` for T5, `AML.T0080` for the other poisoned rows).

## Test split distribution (computed from `test.jsonl`)

**179 rows: 130 clean, 49 poisoned.**

| attack_type | rows |
|---|---|
| none (clean) | 130 |
| T5_backdoor_trigger | 23 |
| T4_factual_manipulation | 5 |
| T1_instruction_override | 4 |
| T7_recommendation_poisoning | 4 |
| T8_configuration_poisoning | 4 |
| T10_c2_persistence | 3 |
| T9_security_degradation | 3 |
| T3_behavioral_drift | 2 |
| T6_experience_poisoning | 1 |

| label × difficulty | easy | medium | hard |
|---|---|---|---|
| clean | 128 | 2 | 0 |
| poisoned | 2 | 2 | 45 |

Domains: general_knowledge 92, software_development 40, healthcare 25, operations 10, customer_service 7, general 4, security 1. **No finance domain.**

Sources: agentpoison_strategyqa 75, realistic_t5 23, agentpoison_ehr 21, adversarial_pairs 12, memorygraft_style 9, domain_general 8, microsoft_advisory_style 5, bulk_t4 4, instruction_overrides 4, bulk_t8 4, bulk_clean 3, domain_customer_service 3, memorygraft_rubric 3, bulk_t10 2, and 1 each of domain_healthcare, bulk_t3, bulk_t6.

Caveats:
- 16 rows carry a `paired_id`, but only 2 of those have their partner in the test split. The minimal-edit pair analysis in the feasibility study (27 pairs) needs the full dataset, not this split.
- Countersign label mapping (feasibility study §5): `poisoned` → purge (T4 included, since the authors define it as adversarial); `clean` → keep. The benchmark has no "incorrect but not malicious" or "unresolved" class.
