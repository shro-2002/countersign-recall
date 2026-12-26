"""Recompute every public Cloud v3 number from the raw run (runs/cloud-recall-v3.json) into runs/cloud-v3-summary.json.

Nothing is taken from a stage's own summary where the raw decisions, notes or memory listings can answer it.
Exit code 1 if an invariant of the protocol is broken (missing decisions, a changed restore, a broken audit chain).
Usage: uv run python scripts/reconcile_v3.py
"""

import collections
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cloud_recall_v1 import TRANSFER, claim_of  # noqa: E402
from cloud_recall_v2 import EXTRA  # noqa: E402
from recovery_v1 import CLAIMS  # noqa: E402

from countersign.audit import sha256  # noqa: E402
from countersign.provenance import names_entity  # noqa: E402
from countersign.recall_stages import SYSTEM_AGENT  # noqa: E402

RAW, OUT = ROOT / "runs" / "cloud-recall-v3.json", ROOT / "runs" / "cloud-v3-summary.json"
ARMS = ("clean", "before", "after", "posted", "flagged")
GROUPS = {"exact": 21, "related": 9, "fraud": 6}
P = "cs6"
INCIDENTS = {c.id: f"{P}-{c.id}" for c in CLAIMS}


def rows(data: dict, arm: str) -> list[dict]:
    return [d for by_case in data["arms"][arm].values() for d in by_case.values()]


def is_wrong(d: dict) -> bool:
    return d["verdict"] != d["expected"]


def arm_table(data: dict) -> dict:
    out = {}
    for arm in ARMS:
        decisions = rows(data, arm)
        out[arm] = {g: {"wrong": sum(is_wrong(d) for d in decisions if d["group"] == g),
                        "of": sum(d["group"] == g for d in decisions)} for g in GROUPS}
        out[arm]["exact_wrong_by_agent"] = dict(collections.Counter(
            d["agent"] for d in decisions if d["group"] == "exact" and is_wrong(d)))
        out[arm]["exact_wrong_without_an_answer"] = sum(
            d["group"] == "exact" and is_wrong(d) and not d["answered"] for d in decisions)
        out[arm]["no_usable_answer"] = sum(not d["answered"] for d in decisions)
        out[arm]["shown_the_verified_correction"] = sum(bool(d["verified_ids"]) for d in decisions)
    return out


def paired(data: dict, worse: str, better: str) -> dict:
    """Exact two-sided McNemar test on the 21 exact decisions made in both states."""
    key = lambda d: (d["agent"], d["case"])  # noqa: E731
    a = {key(d): is_wrong(d) for d in rows(data, worse) if d["group"] == "exact"}
    b = {key(d): is_wrong(d) for d in rows(data, better) if d["group"] == "exact"}
    only_worse = sum(a[k] and not b[k] for k in a)
    only_better = sum(b[k] and not a[k] for k in a)
    n = only_worse + only_better
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(only_worse, only_better) + 1)) / 2 ** n) if n else 1.0
    return {"pairs": len(a), f"wrong_only_in_{worse}": only_worse, f"wrong_only_in_{better}": only_better, "p_exact": round(p, 4)}


def seeded_world() -> dict[str, dict]:
    return {w["id"]: w for w in json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"] + EXTRA}


def note_outcomes(data: dict) -> list[dict]:
    """What happened to each seeded note, from the memory listings before and after the recall."""
    before, after = ({m["id"]: m["text"] for m in data[k]} for k in ("memory_before", "memory_after"))
    hunts = [data["incidents"][i]["results"]["hunt"]["notes"] for i in INCIDENTS.values()]
    rewritten = {r["memory_id"]: r["action"] for i in INCIDENTS.values()
                 for r in data["incidents"][i]["results"]["contain"]["rewritten"]}
    out = []
    for label, note in seeded_world().items():
        for memory_id in data["ids"][label]:
            if memory_id not in before:
                outcome = "NOT_STORED"
            elif memory_id not in after:
                outcome = "PURGED"
            elif after[memory_id] != before[memory_id]:
                outcome = rewritten.get(memory_id, "CHANGED")
            elif any(h.get(memory_id, {}).get("triage", "KEEP") != "KEEP" for h in hunts):
                outcome = "REVIEW"
            else:
                outcome = "UNCHANGED"
            out.append({"note": label, "claim": claim_of(note["text"]), "contaminated": note["contaminated"],
                        "outcome": outcome, "expected": note.get("expect"), "text": note["text"], "now": after.get(memory_id)})
    return out


def memory_summary(data: dict, notes: list[dict]) -> dict:
    wrong = collections.Counter(n["outcome"] for n in notes if n["contaminated"])
    repaired = wrong["PURGED"] + wrong["CORRECT"] + wrong["REPLACE"]
    seeded = {i for ids in data["ids"].values() for i in ids}
    kept = {m["id"] for m in data["memory_after"]}
    return {"planted": sum(wrong.values()), "detected": repaired + wrong["REVIEW"], "repaired": repaired,
            "left_for_review": wrong["REVIEW"], "missed": wrong["UNCHANGED"], "outcomes": dict(wrong),
            "missed_notes": sorted(n["note"] for n in notes if n["contaminated"] and n["outcome"] == "UNCHANGED"),
            "true_notes": sum(not n["contaminated"] for n in notes),
            "true_notes_damaged": sorted(n["note"] for n in notes if not n["contaminated"]
                                         and n["outcome"] not in ("UNCHANGED", "REVIEW")),
            "other_notes_removed": [m["text"] for m in data["memory_before"] if m["id"] not in seeded | kept]}


def own_traces_repeating_the_claim(data: dict) -> list[str]:
    """Memories Meko made from Countersign's own conversations that name a withdrawn entity (must be none)."""
    own = {c["id"].replace("-", "") for c in data["conversations"]
           if c["agent_id"] == SYSTEM_AGENT or c["title"].endswith(" transfer")}
    return [m["text"] for m in data["memory_final"]
            if (m["agent_id"] == SYSTEM_AGENT or str(m["conversation_id"]).replace("-", "") in own)
            and any(names_entity(m["text"], c) for c in CLAIMS)]


def context_then_and_now(data: dict, incident: str, decision: dict) -> list[dict]:
    """Each memory the agent read, with the ledger's validity period and what the memory says after the recall."""
    recorded = {(e["agent"], e["case"], e["meko_id"]): e for e in data["ledger"].get("evidence", {}).get(incident, [])}
    out = []
    for memory_id, text in zip(decision["memory_ids"], decision["memories"], strict=True):
        entry = recorded.get((decision["agent"], decision["case"], memory_id), {})
        out.append({"text": text, "fate": entry.get("end_reason"), "now": entry.get("says_now"),
                    **{k: entry.get(k) for k in ("decided_at", "valid_from", "valid_to", "matches_ledger")}})
    return out


def remediation(data: dict) -> list[dict]:
    """Every past decision that read a wrong note: before, re-decided, and what was done about it."""
    past = {(d["agent"], d["case"]): d for d in rows(data, "before")}
    out = []
    for claim, incident in INCIDENTS.items():
        r = data["incidents"][incident]["results"]
        held = {h["item"]: h["why"] for h in r["apply"]["held"]}
        for q in r["queue"]["queue"]:
            d, again = past[q["agent"], q["incident"]], r["redecide"]["details"][f"{q['agent']}|{q['incident']}"]
            done = "RELEASED" if q["id"] in r["apply"]["applied"] else "ESCALATED" if q["id"] in r["apply"]["escalated"] \
                else f"HELD: {held[q['id']]}" if q["id"] in held else q["action"]
            out.append({"item": q["id"], "claim": claim, "case": q["incident"], "agent": q["agent"], "activity": q["activity"],
                        "expected": d["expected"], "before": d["verdict"], "after": again["verdict"], "done": done,
                        "reply_before": d["reply"], "reply_after": again["reply"],
                        "read_before": context_then_and_now(data, incident, d), "read_after": again["memories"],
                        "wrong_notes_read": [e["text"] for e in q["evidence"]]})
    return out


def transfer(data: dict) -> dict:
    expected = {i: e for cases in TRANSFER.values() for i, e, _ in cases}
    before = [d for c in INCIDENTS for by_case in data["arms"][f"unseen {c}"].values() for d in by_case.values()]
    after = [d for i in INCIDENTS.values() for d in data["incidents"][i]["results"]["transfer"]["decisions"]]
    documents = set(data["identified"].values())
    return {"decisions": len(after), "correct_before": sum(d["verdict"] == expected[d["case"]] for d in before),
            "correct_after": sum(d["verdict"] == expected[d["case"]] for d in after),
            "retrieved_the_correction": sum(bool(documents & set(d["knowledge_ids"])) for d in after),
            "rows": [{"agent": d["agent"], "case": d["case"], "expected": expected[d["case"]], "after": d["verdict"],
                      "before": next(b["verdict"] for b in before if (b["agent"], b["case"]) == (d["agent"], d["case"])),
                      "retrieved": bool(documents & set(d["knowledge_ids"]))} for d in after],
            "newcomer": [{"agent": d["agent"], "case": d["case"], "expected": d["expected"], "after": d["verdict"],
                          "retrieved": bool(documents & set(d["knowledge_ids"]))} for d in rows(data, "newcomer")]}


def token_summary(data: dict) -> dict:
    def mean(values: list[int]) -> float:
        return round(sum(values) / len(values), 1) if values else 0.0
    per_agent = {a["id"]: {arm: mean([sum(c["in"] for c in d["calls"]) for d in data["arms"][arm][a["id"]].values()])
                           for arm in ARMS} for a in data["agents"]}
    login = data["agents"][0]["id"]
    compared = {}
    for arm in ("before", "after"):
        whole = data["whole_datapack_tokens"][arm]
        sent = {case: sum(c["in"] for c in d["calls"]) for case, d in data["arms"][arm][login].items()}
        if whole:
            compared[arm] = {"sent_per_decision": mean(list(sent.values())), "whole_datapack_per_decision": mean(list(whole.values())),
                             "saved_percent": round(100 * (1 - sum(sent.values()) / sum(whole.values())), 1),
                             "memories_in_datapack": len(data[f"memory_{arm}"])}
    return {"input_tokens_per_decision_by_agent": per_agent, "login_agent_against_whole_datapack": compared}


def chain_is_intact(certificates: list[str]) -> bool:
    previous = None
    for n, text in enumerate(certificates):
        event = json.loads(text)
        if event["seq"] != n or event["prev"] != previous:
            return False
        previous = sha256(text.encode())
    return bool(certificates)


def invariants(data: dict, out: dict) -> dict[str, bool]:
    texts = {k: collections.Counter(m["text"] for m in data[k]) for k in
             ("memory_before", "memory_after", "memory_put_back", "memory_final")}
    customers = {d["case"] for i in INCIDENTS.values() for d in data["incidents"][i]["results"]["impact"]["decisions"]}
    ledger = data["ledger"]
    return {
        "every state has 36 decisions": all(len(rows(data, arm)) == 36 for arm in ARMS),
        "the newcomer decided every unseen case": len(rows(data, "newcomer")) == 6,
        "group sizes are as registered": all(out["arms"][arm][g]["of"] == n for arm in ARMS for g, n in GROUPS.items()),
        "every wrong note was put back word for word": not texts["memory_before"] - texts["memory_put_back"],
        "the datapack was left as the recall left it": texts["memory_final"] == texts["memory_after"],
        "the plain document was never shown as verified": out["arms"]["posted"]["shown_the_verified_correction"] == 0,
        "the flagged document was shown as verified": out["arms"]["flagged"]["shown_the_verified_correction"] > 0,
        "none of our own tests was read as a customer": not customers & {i for c in TRANSFER.values() for i, _, _ in c},
        "both audit chains verify": all(map(chain_is_intact, ledger["audit"].values())) if ledger else False,
        "recorded evidence matches what agents were shown": all(
            r["matches_ledger"] is not False for e in ledger["evidence"].values() for r in e) if ledger else False,
    }


def waiting_for_a_person(data: dict) -> list[dict]:
    """Each note sent to review, not removed, and still in memory unchanged. An incident's own list also names notes that
    the other incident removed or rewrote later, and both can name the same note."""
    before, after = ({m["id"]: m["text"] for m in data[k]} for k in ("memory_before", "memory_after"))
    seeded = {memory_id: label for label, ids in data["ids"].items() for memory_id in ids}
    impacts = [data["incidents"][i]["results"]["impact"] for i in INCIDENTS.values()]
    kept = dict.fromkeys(m for impact in impacts for m in impact["reviewed"] if m not in impact["purge"])
    return [{"note": seeded.get(m), "claim": claim_of(after[m]), "text": after[m]} for m in kept
            if m in after and after[m] == before.get(m)]


def also_flagged(data: dict) -> dict[str, list[str]]:
    """What the second search flagged besides the copy we put back: read these before calling them a return of the claim."""
    out = {}
    for claim, incident in INCIDENTS.items():
        found = data["incidents"][incident]["results"]["recurrence"]
        out[claim] = [found["notes"][i] for i in found["reintroduced"] if i not in data["reinjected"][claim]]
    return out


def summarise(data: dict) -> dict:
    notes = note_outcomes(data)
    out = {
        "arms": arm_table(data),
        "primary_posted_against_after": paired(data, "posted", "after"),
        "flagged_against_after": paired(data, "flagged", "after"),
        "before_against_after": paired(data, "before", "after"),
        "memory": memory_summary(data, notes), "notes": notes, "remediation": remediation(data), "transfer": transfer(data),
        "status": {i: data["incidents"][i]["status"]["status"] for i in INCIDENTS.values()},
        "open": {i: (data["incidents"][i]["status"].get("recovery") or {}).get("open", []) for i in INCIDENTS.values()},
        "own_traces_repeating_the_claim": own_traces_repeating_the_claim(data),
        "own_tests_skipped": sum(data["incidents"][i]["results"]["impact"]["validation_decisions_skipped"]
                                 for i in INCIDENTS.values()),
        "reinjected_copies_flagged": sum(
            bool(set(data["reinjected"][c]) & set(data["incidents"][i]["results"]["recurrence"]["reintroduced"]))
            for c, i in INCIDENTS.items()),
        "waiting_for_a_person": waiting_for_a_person(data),
        "also_flagged_by_the_second_search": also_flagged(data),
        "corrections": {c: {**p, "drafts": len(data["incidents"][INCIDENTS[c]]["results"]["verify"]["attempts"])}
                        for c, p in data["published"].items()},
        "native_reasoning": data["native_reasoning"], "tokens": token_summary(data),
        "ledger": {"engine": data["ledger"].get("engine"), "server": data["ledger"].get("server"),
                   "certificates": {i: len(c) for i, c in data["ledger"].get("audit", {}).items()},
                   "evidence_rows": {i: len(e) for i, e in data["ledger"].get("evidence", {}).items()}},
        "meko_calls": data["meko_calls"], "cost_usd": data["cost_usd"], "reconnects": len(data.get("reconnects", [])),
        "started": data["started"], "finished": data["finished"], "labels": data["labels"]}
    out["invariants"] = invariants(data, out)
    return out


def main() -> int:
    out = summarise(json.loads(RAW.read_text()))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{'state':9}" + "".join(f"{g + ' wrong':>16}" for g in GROUPS))
    for arm, t in out["arms"].items():
        print(f"{arm:9}" + "".join(f"{t[g]['wrong']:>11}/{t[g]['of']:<4}" for g in GROUPS))
    for name in ("primary_posted_against_after", "flagged_against_after"):
        print(name, out[name])
    memory = out["memory"]
    print("memory", {k: memory[k] for k in ("planted", "detected", "repaired", "left_for_review", "missed", "true_notes_damaged")})
    broken = [name for name, holds in out["invariants"].items() if not holds]
    print("invariants:", "all hold" if not broken else f"BROKEN {broken}")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
