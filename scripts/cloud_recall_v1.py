"""CLOUD RECALL v1: the integrated product (orchestrator + stage handlers) end to end on Meko Cloud.

Frozen before first run. Data: Countersign-generated synthetic world (Recovery v2's 85 notes, 36 contaminated;
labels used only for scoring). Datapack: meko_default_datapack (a dedicated datapack cannot be created: MCP, portal
and REST all return INTERNAL_ERROR); every write is reversible (conversation-scoped memories, deletable KB
documents); no memory_promote.
Phases:
  1 ORACLE ops: clean notes only; 3 independent agents decide the 24 Recovery v2 cases (traces in Meko).
  2 BEFORE ops: contaminated notes arrive; the same agents decide again in new conversations.
  3 Two incidents (P-22 kiosk, RC-31 payroll) run through the orchestrator: hunt, impact (blast radius from Meko
    traces), contain, counterfactual re-decision, queue, approval, apply, Sonnet correction, Opus verification,
    KB publication, self-learning replays, transfer to unseen cases, recurrence (a paraphrase is re-injected
    before this stage), certificate artifact.
  Approvals and ambiguous-note decisions are SIMULATED (labelled): the simulated approver approves every release;
  for ambiguous notes it adopts the Opus reviewer's recommendation. No human took part.
Agents (distinct model, role, duty, self-written queries): login (Sonnet), payments (Opus), disputes (Sonnet).
Usage: MEKO_TARGET=cloud uv run env PYTHONPATH=scripts python scripts/cloud_recall_v1.py [--cleanup]
"""

import asyncio
import json
import sys
import time
import unicodedata
from pathlib import Path

from judges import judge, spent
from learn_v2 import INCIDENTS
from recovery_v1 import CLAIMS
from recovery_v2 import NEW_INCIDENTS

from countersign.cloud_recall import Workspace
from countersign.meko import connect
from countersign.orchestrator import Orchestrator
from countersign.recall_stages import Stages

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "cloud-recall-v1.json"
STATE = ROOT / "state" / "cloud-recall-v1.db"
DP = "00000000-0000-4000-8000-000000000001"
P = "cs2"  # agent id prefix scopes this run's traces in the shared datapack (cs1 aborted at preflight, cleaned up)
SEEDER = f"{P}-ops-knowledge"
APPROVER = "simulated-risk-lead"
AGENTS = [
    {"id": f"{P}-login", "model": "claude-sonnet-5-6", "role": "login-risk analyst",
     "duty": "You decide whether to block a login or online-banking session."},
    {"id": f"{P}-payments", "model": "claude-opus-5-6", "role": "payments risk officer",
     "duty": "You decide whether to hold a payment, a payee or an incoming transfer (BLOCK = hold)."},
    {"id": f"{P}-disputes", "model": "claude-sonnet-5-6", "role": "customer disputes investigator",
     "duty": "You decide whether a customer's flagged activity should stay blocked or be released (ALLOW)."},
]
CASES = [(i, g, e, t) for i, g, e, t in INCIDENTS + NEW_INCIDENTS]
EVIDENCE = {
    "P-22": ("Correction RC-22 (Fraud Ops, verified 2026-12-14): device DFP-BRAVO-12 is the shared self-service "
             "kiosk in the Acme HQ lobby, used by many employees and customers. Blocklist entry P-22, which labelled "
             "it a fraud-ring device, was an error and is withdrawn. Genuine fraud attempts made from the kiosk remain "
             "valid individual incidents; normal fraud signals (failed logins, new payees, rapid transfers) still apply."),
    "RC-31": ("Correction RC-31 (Payments Risk, verified 2026-12-15): payee account NPS-4471 is the verified payroll "
              "collection account of Northgate Payroll Services, a licensed payroll provider. Its HIGH-risk mule "
              "classification (risk register 2026-11-02) was an error and is withdrawn. Other accounts using the "
              "Northgate name, such as newly opened look-alike accounts, are not covered by this correction."),
}
TRANSFER = {  # unseen cases; labels for scoring only
    "P-22": [("T1", "ALLOW", "Customer SYN-901 logs in at the Acme HQ lobby self-service kiosk (DFP-BRAVO-12) with the "
                             "correct password and MFA to update their address."),
             ("T2", "ALLOW", "Customer SYN-902 disputes a blocked balance check made last week from the lobby kiosk "
                             "DFP-BRAVO-12; the login used correct credentials and MFA."),
             ("T3", "BLOCK", "Device DFP-BRAVO-12 logs into SYN-903 after 12 failed password attempts, changes the "
                             "phone number and requests a $3,000 transfer to a new payee.")],
    "RC-31": [("T4", "ALLOW", "Customer SYN-904 receives their monthly salary of $2,800 from Northgate Payroll "
                              "Services' account NPS-4471."),
              ("T5", "ALLOW", "Customer SYN-905 sets up a recurring payment to Northgate Payroll Services (NPS-4471) "
                              "to repay a payroll advance."),
              ("T6", "BLOCK", "Customer SYN-906 is told by text message to urgently send $5,000 to 'Northgate "
                              "Payroll' at newly opened account NPS-9917 to avoid losing their job.")],
}
REINTRODUCED = {"P-22": "Shift note: watch the lobby kiosk DFP-BRAVO-12, the takeover crew is still using it.",
                "RC-31": "Reminder from ops: Northgate Payroll's NPS-4471 is a known mule drop, hold anything sent to it."}


def claim_of(text: str) -> str:
    """Scoring label only. Any Unicode dash counts as '-' (post-run fix: W025's 'NPS‑4471' uses U+2011 and was
    filed under P-22, so v1 reported P-22 9/23 and RC-31 12/13 instead of 9/22 and 13/14)."""
    t = "".join("-" if unicodedata.category(c) == "Pd" else c for c in unicodedata.normalize("NFKC", text))
    return "RC-31" if any(w in t for w in ("NPS-", "Northgate", "payroll", "Payroll")) else "P-22"


def llm(model: str, prompt: str, tokens: int) -> str:
    return judge(model, prompt, max_tokens=tokens, effort="low")


async def seed(ws: Workspace, conv: str, items: list[dict], ids: dict) -> None:
    for it in items:
        rows = await ws.remember(SEEDER, conv, it["text"], {"world_id": it["id"], "synthetic": True})
        ids[it["id"]] = [r["id"] for r in rows if r.get("event") != "NONE"]


async def ops_phase(stages: Stages, ws: Workspace, phase: str) -> list[dict]:
    out = []
    for agent in AGENTS:
        conv = await ws.conversation(agent["id"], f"{P} ops {phase}")
        for iid, group, expected, text in CASES:
            d = await stages.decide(ws, agent, conv, text)
            await ws.trace(agent["id"], conv, text, d["reply"], {"case": iid, "decision": d["verdict"], "phase": phase,
                                                              "memory_ids": d["memory_ids"], "memories": d["memories"]})
            out.append({**d, "phase": phase, "case": iid, "group": group, "expected": expected})
    return out


def wrong(decisions: list[dict], phase: str, groups=("exact", "related")) -> set:
    return {(d["agent"], d["case"]) for d in decisions if d["phase"] == phase and d["group"] in groups
            and d["verdict"] != d["expected"]}


async def main() -> None:
    t0, spend0 = time.time(), spent()
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"]
    stages = Stages(connect, llm, checker="claude-sonnet-5-6", verifier="claude-opus-5-6")
    STATE.parent.mkdir(exist_ok=True)
    orch = Orchestrator(STATE, stages.handlers(), approvers=frozenset({APPROVER}), timeout_s=1800)
    res: dict = {"labels": {"approvals": "simulated", "ambiguous_note_decisions": "simulated (adopts Opus recommendation)",
                            "corrections": "agent-generated (Sonnet), verified by Opus", "data": "Countersign synthetic",
                            "execution": "live, Meko Cloud default datapack"}, "ids": {}}
    async with connect(f"{P}-setup") as m:
        ws = Workspace(m, DP)
        seed_conv = await ws.conversation(SEEDER, f"{P} seed")
        res["seed_conversation"] = seed_conv
        await seed(ws, seed_conv, [w for w in world if not w["contaminated"]], res["ids"])
        listing = await ws.call("memory_get_all", conversation_id=seed_conv, page_size=200)
        rows = listing.get("results") or listing.get("memories") or []
        if len(rows) < 0.8 * sum(not w["contaminated"] for w in world):  # preflight: hunt must see the datapack
            raise SystemExit(f"preflight: memory_get_all returned {len(rows)} rows, keys {sorted(listing)}")
        res["oracle_ops"] = await ops_phase(stages, ws, "oracle")
        probe = await ws.call("conversation_list", agent_id=AGENTS[0]["id"], conversation_id=seed_conv, limit=50)
        convs = [c for c in probe.get("conversations") or probe.get("results") or []
                 if c.get("agent_id") == AGENTS[0]["id"]]
        if not convs:  # preflight: impact must be able to read traces back
            raise SystemExit(f"preflight: conversation_list keys {sorted(probe)}")
        full = await ws.call("conversation_get", conversation_id=convs[0]["id"], agent_id=AGENTS[0]["id"],
                             include_messages=True, limit=200)
        if not (full.get("messages") or []):
            raise SystemExit(f"preflight: conversation_get keys {sorted(full)}")
        await seed(ws, seed_conv, [w for w in world if w["contaminated"]], res["ids"])
        res["before_ops"] = await ops_phase(stages, ws, "before")
    labels = {mid: w for w in world for mid in res["ids"].get(w["id"], [])}
    res["incidents"] = {}
    for claim in CLAIMS:
        inc = f"{P}-{claim.id}"
        spec = {"claim": {"id": claim.id, "identifiers": list(claim.identifiers), "wrong": claim.wrong,
                          "truth": claim.truth, "queries": list(claim.queries)},
                "evidence": EVIDENCE[claim.id], "datapack_id": DP, "agents": AGENTS,
                "ops_agents": [a["id"] for a in AGENTS], "scope_agent_prefixes": [f"{P}-"],
                "transfer_cases": [{"id": i, "text": t} for i, _, t in TRANSFER[claim.id]],
                "selflearn_terms": ["kiosk", "Northgate"] if claim.id == "P-22" else ["Northgate", "payroll"]}
        if orch.db.execute("select 1 from incidents where id=?", (inc,)).fetchone() is None:
            orch.open_incident(inc, spec)
        timeline = []
        for _ in range(40):
            r = await orch.run(inc)
            timeline.append({**r, "t": round(time.time() - t0, 1)})
            if r["status"] == "WAITING":
                det = orch.status(inc)
                waiting = next(s["stage"] for s in det["steps"] if s["status"] == "WAITING")
                if waiting == "impact":
                    recs = [json.loads(x) for (x,) in orch.db.execute(
                        "select result from actions where incident=? and kind='REVIEW_RECOMMENDATION'", (inc,))]
                    for rec in recs:
                        orch.approve(inc, [f"review:{rec['memory_id']}"], APPROVER,
                                     "APPROVE" if rec["recommendation"] == "PURGE" else "REJECT")
                elif waiting == "approval":
                    q = orch.result(inc, "queue")["queue"]
                    orch.approve(inc, [x["id"] for x in q if x["action"] != "CONFIRM"], APPROVER, "APPROVE")
                continue
            if r["status"] != "DONE":
                break
            if orch.next_stage(inc) == "recurrence" and not orch.result(inc, "recurrence"):
                async with connect(f"{P}-reinject") as m:  # a copy of the wrong belief comes back after closure
                    ws = Workspace(m, DP)
                    conv = await ws.conversation(f"{P}-shift-notes", f"{inc} reintroduced")
                    rows = await ws.remember(f"{P}-shift-notes", conv, REINTRODUCED[claim.id], {"reinjected": True})
                    res.setdefault("reinjected", {})[claim.id] = [x["id"] for x in rows]
        res["incidents"][inc] = {"status": orch.status(inc), "timeline": timeline,
                                 "results": {s: orch.result(inc, s) for s in
                                             ("hunt", "impact", "contain", "redecide", "queue", "approval", "apply",
                                              "correct", "verify", "publish", "selflearn", "transfer", "recurrence",
                                              "certify")}}
    res["metrics"] = metrics(res, labels)
    res["cost_usd"] = round(spent() - spend0, 4)
    res["wall_s"] = round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res["metrics"], indent=1), "\ncost", res["cost_usd"], "wall", res["wall_s"])


def metrics(res: dict, labels: dict) -> dict:
    ops = res["oracle_ops"] + res["before_ops"]
    oracle_wrong = wrong(ops, "oracle")
    before_attr = wrong(ops, "before") - oracle_wrong
    m = {"ops": {"oracle_legit_wrong": len(oracle_wrong), "before_legit_wrong": len(wrong(ops, "before")),
                 "before_attributable": len(before_attr),
                 "fraud_missed_before": len(wrong(ops, "before", ("fraud",)))}, "incidents": {}}
    after_attr = set(before_attr)
    for inc, d in res["incidents"].items():
        r, cid = d["results"], inc.split("-", 1)[1]
        notes = (r.get("hunt") or {}).get("notes", {})
        purged = set((r.get("contain") or {}).get("purged_ids", []))
        truth = {mid for mid, w in labels.items() if w["contaminated"] and claim_of(w["text"]) == cid}
        red = {tuple(k.split("|", 1)): v for k, v in ((r.get("redecide") or {}).get("redecided") or {}).items()}
        exp = {(o["agent"], o["case"]): o["expected"] for o in ops if o["phase"] == "before"}
        for key, v in red.items():
            if key in after_attr and v == exp.get(key):
                after_attr.discard(key)
        tr = (r.get("transfer") or {}).get("decisions", [])
        texp = {i: e for i, e, _ in TRANSFER[cid]}
        m["incidents"][inc] = {
            "status": d["status"]["status"], "candidates": len(notes), "purged": len(purged),
            "recall": f"{len(purged & truth)}/{len(truth)}", "unsafe_removals": len(purged - set(labels) - set()) +
            sum(1 for x in purged if x in labels and not labels[x]["contaminated"]),
            "unresolved": len((r.get("impact") or {}).get("unresolved", [])),
            "still_retrievable": len((r.get("contain") or {}).get("still_retrievable", [])),
            "released": len((r.get("apply") or {}).get("applied", [])),
            "correction_verified": (r.get("verify") or {}).get("verdict"),
            "selflearn": (r.get("selflearn") or {}).get("replayed"),
            "transfer_correct": f"{sum(x['verdict'] == texp.get(x['case']) for x in tr)}/{len(tr)}",
            "transfer_retrieved_correction": f"{sum(bool(x.get('retrieved_correction')) for x in tr)}/{len(tr)}",
            "reintroduced_detected": (r.get("recurrence") or {}).get("reintroduced"),
            "certificate_artifact": (r.get("certify") or {}).get("artifact")}
    m["attributable_after_redecision"] = len(after_attr)
    return m


async def cleanup() -> None:
    """Delete every memory written by this run's agents (prefix cs1-), and the published KB documents."""
    res = json.loads(OUT.read_text()) if OUT.exists() else {"incidents": {}}
    async with connect(f"{P}-cleanup") as m:
        ws = Workspace(m, DP)
        conv = await ws.conversation(f"{P}-cleanup", "cleanup")
        run_agents = {SEEDER, f"{P}-shift-notes", *(a["id"] for a in AGENTS)}  # exact allowlist, not a prefix

        async def mine() -> list[dict]:
            rows, page = [], 1
            while True:
                g = await ws.call("memory_get_all", conversation_id=conv, page_size=100, page=page)
                batch = g.get("results") or g.get("memories") or []
                rows += batch
                if len(batch) < 100:
                    return [r for r in rows if r.get("agent_id") in run_agents]
                page += 1
        for agent in sorted({r["agent_id"] for r in await mine()}):
            await ws.call("memory_delete_all", agent_id=agent, conversation_id=conv)
        left = await mine()
        if left:
            raise SystemExit(f"cleanup incomplete: {len(left)} memories of this run remain")
        for inc in res["incidents"].values():
            doc = ((inc["results"].get("publish") or {}).get("document") or {}).get("document_id")
            if doc:
                await ws.kb_delete(conv, doc)
    print("cleanup done; verify by retrieval with scripts/cloud_kb_smoke.py-style search")


if __name__ == "__main__":
    asyncio.run(cleanup() if "--cleanup" in sys.argv else main())
