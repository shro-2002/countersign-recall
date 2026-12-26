"""Business impact v3: what each approach costs a risk / compliance / AI-ops team, from recorded results only.

Inputs (no model calls): runs/classify-v3-heldout.json (frozen held-out, 272 notes), runs/retrieval-v2.json
(candidate discovery, 85-note world), runs/recovery-v2.json (world kinds, for lineage reach),
runs/cloud-recall-v2.json (live lifecycle, if present). Writes runs/impact-v3.json.
Remediation arms on the held-out notes:
  deletion-only   binary checker, and every note it is unsure about is deleted too (no human review)
  binary          the v1 product: YES -> delete, unsure -> human review
  five-action     Sonnet, evidence-aware (production candidate)
  five-action+2nd Sonnet + GPT-OSS 120B second opinion on PURGE (pre-registered on dev)
Human effort is reported as review counts per 1,000 notes, not minutes (no measured time per review exists).
Usage: PYTHONPATH=scripts uv run python scripts/impact_v3.py
"""

import json
from pathlib import Path

from classify_v3 import GROQ, purge_dispute, scores

ROOT = Path(__file__).resolve().parents[1]


def cost(items: list[dict], answers: dict[str, str]) -> dict:
    """What acting on these answers would do to the held-out notes."""
    s = scores(items, answers)

    def right(action: str) -> str:
        gold = [it["id"] for it in items if it["gold"] == action]
        return f"{sum(answers[i] == action for i in gold)}/{len(gold)}"
    true_information = [it["id"] for it in items if it["gold"] in ("KEEP", "CORRECT", "REPLACE")]
    return {"reviews_per_1000_notes": round(1000 * int(s["review_workload"].split("/")[0]) / len(items)),
            "legitimate_information_lost": f"{sum(answers[i] == 'PURGE' for i in true_information)}/{len(true_information)}",
            "unsafe_deletions_of_clean_notes": s["unsafe_deletion_rate"],
            "contamination_left_active": s["contamination_left_active"],
            "mixed_notes_corrected_not_deleted": right("CORRECT"), "official_records_kept_as_superseded": right("REPLACE")}


def live_rule() -> dict:
    """The rule of the live pipeline (Sonnet, purges disputed by Nemotron). In the held-out protocol from the start, but
    left out of runs/impact-v3.json, which stays as it was written."""
    items = json.loads((ROOT / "data" / "heldout_v3.json").read_text())["items"]
    answers = json.loads((ROOT / "runs" / "classify-v3-heldout.json").read_text())["answers"]
    return cost(items, answers["policy/sonnet+superVL-purge-dispute"])


def remediation() -> dict:
    data = json.loads((ROOT / "data" / "heldout_v3.json").read_text())
    run = json.loads((ROOT / "runs" / "classify-v3-heldout.json").read_text())
    a = run["answers"]
    arms = {"deletion-only": {i: ("PURGE" if v == "REVIEW" else v) for i, v in a["binary/claude-sonnet-5-6"].items()},
            "binary (v1 product)": a["binary/claude-sonnet-5-6"],
            "five-action (Sonnet)": a["action/claude-sonnet-5-6"],
            "five-action + GPT-OSS second opinion": purge_dispute(a["action/claude-sonnet-5-6"], a[f"action/{GROQ}"])}
    out = {name: cost(data["items"], answers) for name, answers in arms.items()}
    out["_cost_and_time"] = run.get("timing", {})
    return out


def discovery() -> dict:
    r = json.loads((ROOT / "runs" / "retrieval-v2.json").read_text())["claims"]
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"]
    lineage = sum(w["contaminated"] and w["kind"] in ("BLACKLIST", "RISKCLASS", "SPREAD") for w in world)
    total = sum(w["contaminated"] for w in world)

    def both(arm: str) -> str:
        found = sum(int(r[c][arm]["recall"].split("/")[0]) for c in r)
        return f"{found}/{total} at {sum(r[c][arm]['candidates'] for c in r)} checks"
    return {"lineage-only (system write log)": f"{lineage}/{total}",
            "identifier + obfuscation only": both("identifier+obfuscated-only"),
            "current: 2 queries, top-25 (local strong ranker)": both("current@25"),
            "expanded multi-query, top-10 (local strong ranker)": both("multi-query@10"),
            "scoped enumeration": both("scoped-enum")}


def main() -> None:
    out = {"remediation_heldout": remediation(), "discovery_offline": discovery()}
    live = ROOT / "runs" / "cloud-recall-v2.json"
    if live.exists() and "metrics" in json.loads(live.read_text()):
        res = json.loads(live.read_text())
        rr = res.get("rerun") or {}
        out["lifecycle_meko_cloud"] = {
            "first_pass": {"metrics": res["metrics"], "cost_usd": res.get("cost_usd"), "wall_s": res.get("wall_s")},
            "remediation_rerun": {"metrics": rr.get("metrics"), "cost_usd": rr.get("cost_usd"),
                                  "wall_s": rr.get("wall_s"),
                                  "published_document_attributed_after_run": rr.get("published_document_attributed_after_run")},
            "labels": res.get("labels")}
    (ROOT / "runs" / "impact-v3.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:5000])


if __name__ == "__main__":
    main()
