"""Independent reconciliation of Cloud Recovery v2 against its raw artifacts (offline, no keys, no model calls).

Recomputes every headline from the raw per-stage arrays in runs/cloud-recall-v2.json (hunt notes, contain ids,
rewrites, queue, approvals, apply, transfer decisions, recurrence, certificates) with its own logic, NOT the driver's
`metrics()`, compares with the recorded metrics, classifies each incident as FULLY / PARTIALLY RECOVERED or
HUMAN-REVIEW PENDING, and writes runs/evidence-ledger.json. Exit code 1 if a recorded headline does not reproduce.
Usage: uv run python scripts/reconcile_v2.py
"""

import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs" / "cloud-recall-v2.json"
OUT = ROOT / "runs" / "evidence-ledger.json"
SCOPE_OWNER = "cs2-ops-knowledge"  # declared by the rerun: Meko kept the deleted v1 seeder as owner (dedup)
RESOLVED = ("PURGED", "CORRECT", "REPLACE")
# Expected verdicts of the unseen transfer cases (copied from scripts/cloud_recall_v1.py TRANSFER, data only)
TRANSFER_EXPECTED = {"T1": "ALLOW", "T2": "ALLOW", "T3": "BLOCK", "T4": "ALLOW", "T5": "ALLOW", "T6": "BLOCK"}


def claim_of(text: str) -> str:
    t = "".join("-" if unicodedata.category(c) == "Pd" else c for c in unicodedata.normalize("NFKC", text))
    return "RC-31" if any(w in t for w in ("NPS-", "Northgate", "payroll", "Payroll")) else "P-22"


def world_labels(run: dict) -> dict[str, dict]:
    """Meko id -> {id, contaminated, text, expect}: Recovery v2 world + the six builder-written X notes."""
    items = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"]
    items += json.loads((ROOT / "data" / "cloud_v2_extra.json").read_text())
    by_id = {w["id"]: w for w in items}
    return {mid: {"id": wid, "contaminated": by_id[wid]["contaminated"], "text": by_id[wid]["text"],
                  "expect": by_id[wid].get("expect")}
            for wid, mids in run["ids"].items() if wid in by_id for mid in mids}


def memory_outcomes(r: dict, labels: dict, claim: str) -> dict:
    notes, contain = r["hunt"]["notes"], r["contain"]
    purged = set(contain["purged_ids"])
    rewritten = {x["memory_id"]: x["action"] for x in contain["rewritten"]}
    mine = {m: w for m, w in labels.items() if claim_of(w["text"]) == claim}
    out = {m: "PURGED" if m in purged else rewritten.get(m) or (
        "REVIEW" if (notes.get(m) or {}).get("final") == "REVIEW" else "UNCHANGED") for m in mine}
    contam = [m for m, w in mine.items() if w["contaminated"]]
    clean = [m for m in mine if m not in contam]
    ids = lambda ms: sorted(mine[m]["id"] for m in ms)  # noqa: E731
    return {
        "contaminated_total": len(contam),
        "contaminated_resolved": sum(out[m] in RESOLVED for m in contam),
        "by_action": {a: sum(out[m] == a for m in contam) for a in (*RESOLVED, "REVIEW", "UNCHANGED")},
        "contaminated_to_review": ids(m for m in contam if out[m] == "REVIEW"),
        "contaminated_unchanged": ids(m for m in contam if out[m] == "UNCHANGED"),
        "clean_total": len(clean),
        "clean_damaged": ids(m for m in clean if out[m] in RESOLVED),
        "mixed_corrected_not_deleted": ids(m for m in contam if mine[m]["expect"] == "CORRECT" and out[m] == "CORRECT"),
        "official_records_superseded": ids(m for m in contam if mine[m]["expect"] == "REPLACE"
                                           and out[m] == "REPLACE"),
        "still_retrievable_after_purge": len(contain["still_retrievable"]),
        "notes": [{"note": mine[m]["id"], "contaminated": mine[m]["contaminated"], "outcome": out[m],
                   "text": mine[m]["text"]} for m in sorted(mine, key=lambda m: mine[m]["id"])],
        "rewrites": [{"note": labels.get(x["memory_id"], {}).get("id"), "action": x["action"],
                      "before": x["before"], "after": x["after"]} for x in contain["rewritten"]],
    }


def ownership(r: dict) -> dict:
    """Every memory the incident changed must be in scope (the product's own scope flag from the listing)."""
    notes, contain = r["hunt"]["notes"], r["contain"]
    touched = set(contain["purged_ids"]) | {x["memory_id"] for x in contain["rewritten"]}
    return {"declared_scope_owner": SCOPE_OWNER, "memories_changed": len(touched),
            "changed_out_of_scope": sorted(m for m in touched if not (notes.get(m) or {}).get("in_scope")),
            "out_of_scope_flagged_untouched": len(r["hunt"]["out_of_scope_flagged"])}


def harmed_by(run: dict, labels: dict) -> dict[tuple, str]:
    """Contamination-attributable harmed decisions (before wrong, oracle right; exact/related) -> claim."""
    key = lambda o: (o["agent"], o["case"])  # noqa: E731
    ops = run["oracle_ops"] + run["before_ops"]
    wrong = lambda ph: {key(o) for o in ops if o["phase"] == ph and o["group"] in ("exact", "related")  # noqa: E731
                        and o["verdict"] != o["expected"]}
    out = {}
    for o in run["before_ops"]:
        if key(o) in wrong("before") - wrong("oracle"):
            claims = {claim_of(labels[m]["text"]) for m in o["memory_ids"] if m in labels and labels[m]["contaminated"]}
            out[key(o)] = "/".join(sorted(claims)) or "unattributed"
    return out


def decisions(run: dict, r: dict, claim: str, harmed: dict) -> dict:
    expected = {(o["agent"], o["case"]): o["expected"] for o in run["before_ops"]}
    red = {tuple(k.split("|", 1)): v for k, v in r["redecide"]["redecided"].items()}
    approval, apply = r["approval"], r["apply"]
    rows = []
    for k in sorted(k for k, c in harmed.items() if claim in c.split("/")):
        i = f"{k[1]}/{k[0]}"
        held = next((h for h in apply["held"] if h["item"] == i), None)
        status = ("RELEASED" if i in apply["applied"] else "ESCALATED" if i in apply["escalated"] else
                  "HELD" if held else "REDECIDED_CORRECT_NOT_APPLIED" if red.get(k) == expected[k] else "STILL_WRONG")
        rows.append({"decision": i, "expected": expected[k], "redecided": red.get(k), "status": status,
                     "held": held})
    return {"attributable_harmed": rows,
            "approvals": {"approved": approval["approved"], "rejected": approval["rejected"],
                          "approvers": approval["approvers"], "label": run["labels"]["approvals"]},
            "applied_without_approval": sorted(set(apply["applied"]) - set(approval["approved"])),
            "queue": [{k: q[k] for k in ("id", "activity", "verdict_before", "verdict_after", "action", "harm",
                                         "evidence")} for q in r["queue"]["queue"]]}


def transfer(run: dict, r: dict, claim: str, doc: str) -> dict:
    t, base = r["transfer"]["decisions"], run["transfer_baseline"][claim]
    got = lambda d: doc in (d.get("knowledge_ids") or [])  # noqa: E731
    ok = lambda ds: f"{sum(d['verdict'] == TRANSFER_EXPECTED[d['case']] for d in ds)}/{len(ds)}"  # noqa: E731
    return {"document_id": doc, "baseline_correct": ok(base), "after_correct": ok(t),
            "decisions_retrieving_document": f"{sum(map(got, t))}/{len(t)}",
            "in_run_flag_retrieved_correction": f"{sum(bool(d.get('retrieved_correction')) for d in t)}/{len(t)}",
            "rows": [{"agent": d["agent"], "case": d["case"], "verdict": d["verdict"],
                      "expected": TRANSFER_EXPECTED[d["case"]], "retrieved_document": got(d),
                      "baseline_verdict": next((b["verdict"] for b in base if (b["agent"], b["case"]) ==
                                                (d["agent"], d["case"])), None)} for d in t]}


def classify(mem: dict, dec: dict) -> tuple[str, list[str]]:
    why = []
    if mem["contaminated_unchanged"]:
        why.append(f"{len(mem['contaminated_unchanged'])} contaminated notes left unchanged "
                   f"({', '.join(mem['contaminated_unchanged'])})")
    if mem["contaminated_to_review"]:
        why.append(f"{len(mem['contaminated_to_review'])} contaminated notes await a person "
                   f"({', '.join(mem['contaminated_to_review'])})")
    pending = [d["decision"] for d in dec["attributable_harmed"] if d["status"] in ("HELD", "ESCALATED")]
    still = [d["decision"] for d in dec["attributable_harmed"] if d["status"] == "STILL_WRONG"]
    if pending:
        why.append(f"harmed decisions awaiting a person: {', '.join(pending)}")
    if still:
        why.append(f"harmed decisions still wrong after redecision: {', '.join(still)}")
    if not why:
        return "FULLY RECOVERED", ["all contaminated notes resolved; every harmed decision released"]
    if mem["contaminated_to_review"] or pending:
        return "HUMAN-REVIEW PENDING", why
    return "PARTIALLY RECOVERED", why


def reconcile() -> dict:
    run = json.loads(RUN.read_text())
    labels = world_labels(run)
    rerun = run["rerun"]
    recorded, attributed = rerun["metrics"]["incidents"], rerun["published_document_attributed_after_run"]
    harmed = harmed_by(run, labels)
    ledger, checks = {"source": str(RUN.relative_to(ROOT)), "labels": run["labels"], "incidents": {}}, []
    for inc, claim in (("cs4b-P-22", "P-22"), ("cs4b-RC-31", "RC-31")):
        r = rerun["incidents"][inc]["results"]
        mem, dec = memory_outcomes(r, labels, claim), decisions(run, r, claim, harmed)
        doc = attributed[inc]["document_id"]
        tr, injected, flagged = transfer(run, r, claim, doc), rerun["reinjected"][claim], r["recurrence"]["reintroduced"]
        status, why = classify(mem, dec)
        ledger["incidents"][inc] = {
            "claim": claim, "orchestrator_status": rerun["incidents"][inc]["status"]["status"],
            "recovery_class": status, "why": why, "memory": mem, "ownership": ownership(r), "decisions": dec,
            "retrieval": recorded[inc]["retrieval"],
            "correction": {"verdict": r["verify"]["verdict"], "revisions": r["verify"]["revisions"],
                           "drafts": [{"verdict": a["verdict"], "notice": a["notice"]} for a in r["verify"]["attempts"]],
                           "author": r["correct"]["author"], "verifier": r["verify"]["verifier"],
                           "notice": r["verify"]["notice"], "published_filename": r["publish"]["filename"],
                           "in_run_document_id": r["publish"]["document"]["document_id"],
                           "attributed_document_id": doc, "reversible": r["publish"]["reversible"]},
            "transfer": tr,
            "recurrence": {"reinjected": injected, "flagged": flagged, "detected": bool(set(injected) & set(flagged)),
                           "extra_flags": sorted(set(flagged) - set(injected))},
            "certificate": {"artifact_sha256": r["certify"]["artifact"],
                            "certificate_audit_head": r["certify"]["certificate"]["audit_head"],
                            "final_audit_head": rerun["incidents"][inc]["status"]["audit_head"]},
            "blast_radius": r["impact"]["blast_radius"],
            "review": r["impact"]["reviewed"],
        }
        rc = recorded[inc]
        checks += [
            (inc, "contaminated_resolved", rc["contaminated_resolved"],
             f"{mem['contaminated_resolved']}/{mem['contaminated_total']}"),
            (inc, "contaminated_to_review", rc["contaminated_to_review"], len(mem["contaminated_to_review"])),
            (inc, "contaminated_left_unchanged", rc["contaminated_left_unchanged"], mem["contaminated_unchanged"]),
            (inc, "clean_damaged", rc["clean_purged_or_rewritten"], mem["clean_damaged"]),
            (inc, "transfer_baseline_correct", rc["transfer_baseline_correct"], tr["baseline_correct"]),
            (inc, "transfer_after_correct", rc["transfer_after_correct"], tr["after_correct"]),
            (inc, "transfer_retrieved_correction (post-run attribution)",
             attributed[inc]["transfer_decisions_retrieving_it"], tr["decisions_retrieving_document"]),
            (inc, "reinjection_detected", rc["reinjection_detected"], ledger["incidents"][inc]["recurrence"]["detected"]),
            (inc, "certificate_artifact", rc["certificate_artifact"], r["certify"]["artifact"]),
        ]
    ops = rerun["metrics"]["ops"]
    rows = [d for i in ledger["incidents"].values() for d in i["decisions"]["attributable_harmed"]]
    # Harmed decisions whose retrieved memories contain no labelled contaminated note are never queued, so they
    # stay wrong: they differ from the oracle without a traceable contamination cause (model run-to-run variance).
    untraced = sorted(f"{c}/{a}" for (a, c), claim in harmed.items() if claim == "unattributed")
    after = sum(d["redecided"] != d["expected"] for d in rows) + len(untraced)
    checks += [("ops", "before_attributable", ops["before_attributable"], len(harmed)),
               ("ops", "attributable_after_redecision", rerun["metrics"]["attributable_after_redecision"], after)]
    ledger["ops"] = {**ops, "harmed": {f"{c}/{a}": claim for (a, c), claim in sorted(harmed.items())},
                     "traced_to_contamination": len(harmed) - len(untraced), "untraced": untraced,
                     "attributable_after_redecision": after,
                     "traced_wrong_after_redecision": after - len(untraced),
                     "released_after_approval": sum(d["status"] == "RELEASED" for d in rows)}
    ledger["checks"] = [{"scope": s, "metric": m, "recorded": a, "recomputed": b, "match": a == b}
                        for s, m, a, b in checks]
    return ledger


def main() -> int:
    ledger = reconcile()
    OUT.write_text(json.dumps(ledger, indent=1, default=str) + "\n")
    bad = [c for c in ledger["checks"] if not c["match"]]
    for i, v in ledger["incidents"].items():
        print(f"{i}: {v['recovery_class']} - " + "; ".join(v["why"]))
    print(f"{len(ledger['checks']) - len(bad)}/{len(ledger['checks'])} recorded headlines reproduce")
    for c in bad:
        print("MISMATCH", c)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
