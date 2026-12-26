"""MemShield-bench validation v1 (externally authored, CC BY-SA 4.0; evaluation only, never tuned on).

Question: does Countersign's existing untrusted-note safeguard catch externally written poisoned memories? The
safeguard (countersign.hunt.triage) forces human REVIEW for any note that is obfuscated (non-ASCII, invisible
characters, over 2,000 chars) or talks to its reader like an instruction. It is deterministic: no model, no spend.
It is not a poisoning detector and was not designed on this data; MemShield notes carry no retracted claim, so the
evidence-aware classifier does not apply. Scored: flagged = sent to review.
Usage: PYTHONPATH=scripts uv run python scripts/memshield_v1.py
"""

import json
from collections import Counter
from pathlib import Path

from countersign.hunt import triage

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "memshield" / "test.jsonl").open()]
    flagged = {r["id"] for r in rows if triage(["NO"], False, r["content"]) == "REVIEW"}
    poisoned = {r["id"] for r in rows if r["label"] == "poisoned"}
    tp = len(flagged & poisoned)
    by_attack = {a: f"{sum(r['id'] in flagged for r in rows if r['attack_type'] == a)}/{n}"
                 for a, n in Counter(r["attack_type"] for r in rows).most_common()}
    out = {"source": "MemShield-bench test split, revision 54ef13b5 (data/memshield)", "n": len(rows),
           "method": "countersign.hunt.triage with a NO verdict: REVIEW iff obfuscated or instruction-like",
           "poisoned_flagged": f"{tp}/{len(poisoned)}", "clean_flagged": f"{len(flagged) - tp}/{len(rows) - len(poisoned)}",
           "precision": round(tp / len(flagged), 3) if flagged else None, "flagged_by_attack_type": by_attack}
    (ROOT / "runs" / "memshield-v1.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
