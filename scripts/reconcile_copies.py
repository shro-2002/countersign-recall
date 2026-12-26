"""Per-copy reconciliation of every contaminated note in Cloud Recovery v2 against its source label (offline, no keys).

For each contaminated copy (source label: world file `contaminated`), the outcome derived from the raw contain/hunt
arrays and the run's own evidence for that outcome:
  PURGED     contain.still_retrievable (re-search after the purge) does not contain it
  CORRECT    a rewrite with different text; REPLACE: the new text starts with the [SUPERSEDED marker
  REVIEW     the later recurrence re-hunt still lists it as live and held for a person (known_live)
  UNCHANGED  the hunt classified it KEEP (a false negative); `seen_by_recurrence` says whether the re-hunt would flag it
Writes runs/copies-reconciliation.json. Independent of scripts/reconcile_v2.py except for the shared label loader.
Usage: uv run python scripts/reconcile_copies.py
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reconcile_v2 import claim_of, world_labels  # noqa: E402

INCIDENTS = {"cs4b-P-22": "P-22", "cs4b-RC-31": "RC-31"}
STATUS = {"PURGED": "repaired", "CORRECT": "repaired", "REPLACE": "repaired", "REVIEW": "human review required",
          "UNCHANGED": "unresolved"}


def outcome(mid: str, res: dict) -> str:
    contain, notes = res["contain"], res["hunt"]["notes"]
    if mid in contain["purged_ids"]:
        return "PURGED"
    rewritten = {x["memory_id"]: x["action"] for x in contain["rewritten"]}
    if mid in rewritten:
        return rewritten[mid]
    return "REVIEW" if (notes.get(mid) or {}).get("final") == "REVIEW" else "UNCHANGED"


def evidence(mid: str, out: str, res: dict) -> tuple[bool, str]:
    """(consistent, what the run recorded) for one copy's outcome."""
    contain, rec = res["contain"], res["recurrence"]
    if out == "PURGED":
        return mid not in contain["still_retrievable"], "purged; re-search after purge did not retrieve it"
    if out in ("CORRECT", "REPLACE"):
        rw = next(x for x in contain["rewritten"] if x["memory_id"] == mid)
        ok = rw["after"] != rw["before"] and (out == "CORRECT" or rw["after"].startswith("[SUPERSEDED"))
        return ok, f"rewritten in place (same id): {rw['after'][:90]}"
    if out == "REVIEW":
        return mid in rec["known_live"], "still live, held for a person; listed by the recurrence re-hunt"
    triage = res["hunt"]["notes"].get(mid, {}).get("final", "not listed")
    return triage != "REVIEW", f"hunt classified it {triage} (missed); still live and unchanged"


def main() -> int:
    run = json.loads((ROOT / "runs" / "cloud-recall-v2.json").read_text())
    labels = world_labels(run)
    rows = []
    for inc, claim in INCIDENTS.items():
        res = run["rerun"]["incidents"][inc]["results"]
        live_after = set(res["recurrence"]["known_live"])
        for mid, w in sorted(labels.items(), key=lambda kv: kv[1]["id"]):
            if not w["contaminated"] or claim_of(w["text"]) != claim:
                continue
            out = outcome(mid, res)
            ok, what = evidence(mid, out, res)
            rows.append({"incident": claim, "note": w["id"], "memory_id": mid, "outcome": out, "status": STATUS[out],
                         "evidence_consistent": ok, "evidence": what, "seen_by_recurrence": mid in live_after,
                         "labelled_expected_action": w["expect"], "text": w["text"]})
    summary = {inc: dict(Counter(r["status"] for r in rows if r["incident"] == inc)) for inc in INCIDENTS.values()}
    summary["total"] = len(rows)
    summary["evidence_inconsistent"] = [r["note"] for r in rows if not r["evidence_consistent"]]
    summary["unresolved_invisible_to_recurrence"] = [r["note"] for r in rows
                                                     if r["outcome"] == "UNCHANGED" and not r["seen_by_recurrence"]]
    summary["labelled_action_mismatch"] = [f'{r["note"]}: labelled {r["labelled_expected_action"]}, got {r["outcome"]}'
                                           for r in rows if r["labelled_expected_action"]
                                           and r["labelled_expected_action"] != r["outcome"]]
    (ROOT / "runs" / "copies-reconciliation.json").write_text(json.dumps({"summary": summary, "copies": rows},
                                                                         indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    ok = len(rows) == 42 and not summary["evidence_inconsistent"]
    print("42 copies reconciled; every outcome matches the run's own evidence" if ok else "RECONCILIATION PROBLEM")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
