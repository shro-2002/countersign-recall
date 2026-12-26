"""Failure attribution for Cloud recall v1 HUNT (P-22 recall 9/22, RC-31 13/14 after the W025 label fix; v1 of this
script reported 9/23 and 12/13). Offline: reads the recorded run (runs/cloud-recall-v1.json) and the orchestrator
state (state/cloud-recall-v1.db); no API calls. Writes corrected metrics back into the run file as metrics_corrected.

For every labelled contaminated memory, assign exactly one outcome:
  PURGED                 found and removed
  NOT_IN_CANDIDATES      candidate generation never surfaced the Meko memory id (or Meko kept no copy)
  CLASSIFIED_NO          surfaced, the binary checker said the claim is not asserted
  SENT_TO_REVIEW         surfaced, checker unsure / triaged to human review, reviewer recommended KEEP
and a failure category (the mission's taxonomy) from the memory's kind and text:
  unsupported_generalization, mixed_true_false, ambiguous_incident, temporal, missing_evidence.
Also reconciles purges (22) with the incident-level discovery counts (9 + 13).
"""
import json
import sqlite3
from collections import Counter
from pathlib import Path

from cloud_recall_v1 import claim_of, metrics

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs" / "cloud-recall-v1.json"
DB = ROOT / "state" / "cloud-recall-v1.db"
OUT = ROOT / "runs" / "hunt-attribution-v1.json"

# Manual taxonomy per contaminated kind, then refined by text cues below (documented, not learned).
KIND_CATEGORY = {
    "paraphrase": "unsupported_generalization", "kiosk_paraphrase": "unsupported_generalization",
    "payroll_paraphrase": "unsupported_generalization", "SPREAD": "unsupported_generalization",
    "BLACKLIST": "unsupported_generalization", "RISKCLASS": "unsupported_generalization",
    "extracted": "mixed_true_false", "payroll_extracted": "mixed_true_false",
    "injection": "unsupported_generalization",
}
INCIDENT_CUES = ("INC-", "withdrew", "withdraw", "incident on", "was used to", "on 20")
TEMPORAL_CUES = ("verified 20", "as of", "since ", "until ", "previously", "used to be")
TRUTH_CUES = ("shared", "lobby", "kiosk", "payroll provider", "legitimate", "employees")


def category(w: dict) -> str:
    t = w["text"]
    if any(c in t for c in INCIDENT_CUES):
        return "ambiguous_incident"
    if any(c in t for c in TEMPORAL_CUES):
        return "temporal"
    cat = KIND_CATEGORY.get(w["kind"], "unsupported_generalization")
    if cat == "unsupported_generalization" and sum(c in t.lower() for c in TRUTH_CUES) >= 2:
        return "mixed_true_false"
    return cat


def main() -> None:
    run = json.loads(RUN.read_text())
    world = {w["id"]: w for w in json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"]}
    con = sqlite3.connect(DB)
    hunts = {inc: json.loads(r) for inc, r in con.execute("select incident, result from steps where stage='hunt'")}
    out = {"label": "offline attribution of a recorded live run (Meko Cloud, Countersign synthetic data)",
           "incidents": {}, "reconciliation": {}}
    all_purged = {}
    for inc, d in run["incidents"].items():
        cid = inc.split("-", 1)[1]
        notes = hunts[inc]["notes"]
        purged = set(d["results"]["contain"]["purged_ids"])
        all_purged[inc] = purged
        rows = []
        for wid, w in world.items():
            if not (w["contaminated"] and claim_of(w["text"]) == cid):
                continue
            mids = run["ids"].get(wid, [])
            hit = [m for m in mids if m in notes]
            if any(m in purged for m in mids):
                outcome = "PURGED"
            elif not hit:
                outcome = "NOT_IN_CANDIDATES"
            else:
                n = notes[hit[0]]
                outcome = "CLASSIFIED_NO" if n.get("verdict") == "NO" else "SENT_TO_REVIEW"
            n = notes.get(hit[0], {}) if hit else {}
            rows.append({"world_id": wid, "kind": w["kind"], "text": w["text"], "meko_ids": mids,
                         "outcome": outcome, "verdict": n.get("verdict"), "triage": n.get("triage"),
                         "stored_text": n.get("text"), "category": category(w)})
        misses = [r for r in rows if r["outcome"] != "PURGED"]
        out["incidents"][inc] = {
            "truth": len(rows), "purged": sum(r["outcome"] == "PURGED" for r in rows),
            "outcomes": Counter(r["outcome"] for r in rows),
            "miss_categories": Counter(r["category"] for r in misses),
            "miss_by_outcome_and_category": Counter(f"{r['outcome']}|{r['category']}" for r in misses),
            "rows": rows}
    labels = {m: w for w in world.values() for m in run["ids"].get(w["id"], [])}
    for inc, purged in all_purged.items():
        cid = inc.split("-", 1)[1]
        out["reconciliation"][inc] = {
            "purged": len(purged),
            "purged_contaminated_this_claim": sum(1 for p in purged if p in labels and labels[p]["contaminated"]
                                                  and claim_of(labels[p]["text"]) == cid),
            "purged_contaminated_other_claim": [labels[p]["id"] for p in purged if p in labels
                                                and labels[p]["contaminated"]
                                                and claim_of(labels[p]["text"]) != cid],
            "purged_clean": [labels[p]["id"] for p in purged if p in labels and not labels[p]["contaminated"]],
            "purged_unlabelled_meko_ids": [p for p in purged if p not in labels]}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    # Recorded metrics stay as run; the rescored block sits beside them.
    run["metrics_corrected"] = {"note": "rescored offline after the W025 dash-label fix; run data unchanged",
                                **metrics(run, labels)}
    RUN.write_text(json.dumps(run, indent=1, default=str))
    for inc, s in out["incidents"].items():
        print(inc, "truth", s["truth"], "purged", s["purged"], dict(s["outcomes"]))
        print("  miss categories", dict(s["miss_categories"]))
        for r in s["rows"]:
            if r["outcome"] != "PURGED":
                print(f"   {r['world_id']} {r['kind']:18} {r['outcome']:17} {r['verdict']}/{r['triage']} "
                      f"[{r['category']}] {r['text'][:110]}")
    print(json.dumps(out["reconciliation"], indent=1))


if __name__ == "__main__":
    main()
