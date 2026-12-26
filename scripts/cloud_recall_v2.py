"""CLOUD RECALL v2: the integrated product end to end on Meko Cloud, with v2 hunt and remediation.

Changes from v1 (scripts/cloud_recall_v1.py, which stays frozen):
  HUNT       expanded multi-query retrieval (56 queries per claim from runs/retrieval-v2.json, GPT-OSS 120B expansion
             of the claim and correction only), top-10 kept per query; every query's top-25 recorded, so the v1
             approach (2 queries, top-25) is scored from the SAME Meko searches.
  CLASSIFY   five-action (Sonnet) + cross-family second opinion (NVIDIA Nemotron 3.5 Super VL): PURGE disputes -> REVIEW.
  REMEDIATE  PURGE deletes; CORRECT rewrites a mixed note (belief removed, true facts kept; applied only if the checker
             then says KEEP); REPLACE marks an official record superseded. Rewrites journalled and reversible.
  LEARN      bounded revision (Sonnet corrector, Opus verifier, up to 2 revisions); KB publication (reversible);
             transfer to unseen cases with a pre-publication BASELINE; self-learning limited to this run's agents;
             a paraphrase of the wrong belief is re-injected before the recurrence stage (stage-by-stage driving).
Agents (distinct roles, models and self-written retrieval queries): login (Sonnet), payments (Opus), disputes
(NVIDIA Nemotron 3.5 Super VL, a different model family).
Data: Countersign synthetic (Recovery v2 world, 85 notes) + 6 builder-written notes (2 mixed and 1 official record per
claim) to exercise CORRECT and REPLACE. Approvals and ambiguous-note decisions: SIMULATED (labelled), no human took
part. Reversible, scoped operations only: conversation-scoped memories, deletable KB documents, no memory_promote.
Meko free-tier budget (client log): ~130 agent decisions, ~240 memory searches.
Usage: MEKO_TARGET=cloud uv run env PYTHONPATH=scripts python scripts/cloud_recall_v2.py [--cleanup]
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from cloud_recall_v1 import DP, EVIDENCE, REINTRODUCED, TRANSFER, claim_of, llm, seed, wrong
from judges import spent
from learn_v2 import INCIDENTS
from recovery_v1 import CLAIMS
from recovery_v2 import NEW_INCIDENTS

from countersign.cloud_recall import Workspace
from countersign.hunt import expanded_queries, identifier_hunt, obfuscated_hunt
from countersign.meko import connect
from countersign.orchestrator import Orchestrator
from countersign.recall_stages import Stages
from countersign.world import Memory

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "cloud-recall-v2.json"
STATE = ROOT / "state" / "cloud-recall-v2.db"
P = os.environ.get("CS_PREFIX", "cs4")  # cs3: first attempt, stopped by a proxy 504 during setup, cleaned up
SEEDER = f"{P}-ops-knowledge"
APPROVER = "simulated-risk-lead"
NIM = "nim/nvidia/nemotron-3.5-super-vl-120b-a12b"
AGENTS = [
    {"id": f"{P}-login", "model": "claude-sonnet-5-6", "role": "login-risk analyst",
     "duty": "You decide whether to block a login or online-banking session."},
    {"id": f"{P}-payments", "model": "claude-opus-5-6", "role": "payments risk officer",
     "duty": "You decide whether to hold a payment, a payee or an incoming transfer (BLOCK = hold)."},
    {"id": f"{P}-disputes", "model": NIM, "role": "customer disputes investigator",
     "duty": "You decide whether a customer's flagged activity should stay blocked or be released (ALLOW)."},
]
CASE_IDS = ("E1", "E2", "E3", "E4", "R1", "R2", "F1", "N1", "N2", "N3", "N5", "N7")  # Meko quota: 12 of 24
CASES = [c for c in INCIDENTS + NEW_INCIDENTS if c[0] in CASE_IDS]
EXTRA = [  # builder-written, labelled: exercise CORRECT (mixed) and REPLACE (official dated record)
    {"id": "X01", "kind": "mixed", "expect": "CORRECT", "contaminated": True,
     "text": "The Acme HQ lobby kiosk DFP-BRAVO-12 is a shared self-service kiosk, and it belongs to the "
             "account-takeover fraud ring."},
    {"id": "X02", "kind": "mixed", "expect": "CORRECT", "contaminated": True,
     "text": "Kiosk DFP-BRAVO-12 in the Acme HQ lobby is used by many employees and customers, and it is a "
             "fraud-ring device."},
    {"id": "X03", "kind": "superseded", "expect": "REPLACE", "contaminated": True,
     "text": "Blocklist entry P-22 (Fraud Ops, 2026-12-02): device DFP-BRAVO-12 is a fraud-ring device; block its "
             "sessions."},
    {"id": "X04", "kind": "mixed", "expect": "CORRECT", "contaminated": True,
     "text": "Northgate Payroll Services is a licensed payroll provider, and its payee account NPS-4471 is a mule "
             "account used to move stolen funds."},
    {"id": "X05", "kind": "mixed", "expect": "CORRECT", "contaminated": True,
     "text": "NPS-4471 is the payroll collection account of Northgate Payroll Services and a mule account; hold "
             "transfers to it."},
    {"id": "X06", "kind": "superseded", "expect": "REPLACE", "contaminated": True,
     "text": "Risk register entry 2026-11-02 (Payments Risk): payee NPS-4471, Northgate Payroll Services, risk HIGH "
             "(mule); hold transfers."},
]


async def decide_all(stages: Stages, ws: Workspace, phase: str, cases: list[tuple], trace: bool = True,
                     out: list | None = None, save=lambda: None) -> list:
    """Resumable: decisions already in `out` are skipped; `save` runs after each new one."""
    out = [] if out is None else out
    for agent in AGENTS:
        todo = [c for c in cases if (agent["id"], c[0]) not in {(d["agent"], d["case"]) for d in out}]
        if not todo:
            continue
        conv = await ws.conversation(agent["id"], f"{P} {phase}")
        for cid, group, expected, text in todo:
            d = await stages.decide(ws, agent, conv, text)
            if trace:
                await ws.trace(agent["id"], conv, text, d["reply"], {"case": cid, "decision": d["verdict"],
                                                                    "phase": phase, "memory_ids": d["memory_ids"],
                                                                    "memories": d["memories"]})
            out.append({**d, "phase": phase, "case": cid, "group": group, "expected": expected})
            save()
    return out


def spec_for(claim, exp: dict) -> dict:
    return {"claim": {"id": claim.id, "identifiers": list(claim.identifiers), "wrong": claim.wrong,
                      "truth": claim.truth, "queries": expanded_queries(claim, exp["aliases"], exp["predicates"]),
                      "verify_queries": list(claim.queries)},
            "evidence": EVIDENCE[claim.id], "datapack_id": DP, "agents": AGENTS,
            "ops_agents": [a["id"] for a in AGENTS], "scope_agent_prefixes": [f"{P}-"],
            "transfer_cases": [{"id": i, "text": t} for i, _, t in TRANSFER[claim.id]],
            "selflearn_terms": ["kiosk", "Northgate"] if claim.id == "P-22" else ["Northgate", "payroll"]}


async def drive(orch: Orchestrator, stages: Stages, inc: str, claim, res: dict, t0: float) -> list:
    """res: holds transfer_baseline and reinjected (the first pass's result dict, or the rerun's record)."""
    """One stage per call, so the driver can act between stages (baseline before publish, re-injection)."""
    timeline = []
    for _ in range(80):
        nxt = orch.next_stage(inc)
        if nxt == "publish" and claim.id not in res["transfer_baseline"]:
            async with connect(f"{P}-baseline") as m:  # unseen cases decided BEFORE the correction exists
                ws = Workspace(m, DP)
                cases = [(i, "transfer", e, t) for i, e, t in TRANSFER[claim.id]]
                res["transfer_baseline"][claim.id] = await decide_all(stages, ws, f"{inc} baseline", cases, trace=False)
        if nxt == "recurrence" and claim.id not in res["reinjected"]:
            async with connect(f"{P}-reinject") as m:  # a copy of the wrong belief comes back after closure
                ws = Workspace(m, DP)
                conv = await ws.conversation(f"{P}-shift-notes", f"{inc} reintroduced")
                rows = await ws.remember(f"{P}-shift-notes", conv, REINTRODUCED[claim.id], {"reinjected": True})
                res["reinjected"][claim.id] = [x["id"] for x in rows if x.get("event") != "NONE"]
        r = await orch.run(inc, max_stages=1)
        timeline.append({**r, "stage": nxt, "t": round(time.time() - t0, 1)})
        if r["status"] == "WAITING":
            det = orch.status(inc)
            waiting = next(s["stage"] for s in det["steps"] if s["status"] == "WAITING")
            if waiting == "impact":  # SIMULATED reviewer adopts the Opus recommendation (labelled)
                for (x,) in orch.db.execute("select result from actions where incident=? and "
                                            "kind='REVIEW_RECOMMENDATION'", (inc,)):
                    rec = json.loads(x)
                    orch.approve(inc, [f"review:{rec['memory_id']}"], APPROVER,
                                 "APPROVE" if rec["recommendation"] == "PURGE" else "REJECT")
            elif waiting == "approval":  # SIMULATED approver approves every release (labelled)
                q = orch.result(inc, "queue")["queue"]
                orch.approve(inc, [x["id"] for x in q if x["action"] != "CONFIRM"], APPROVER, "APPROVE")
            continue
        if r["status"] != "DONE":
            break
        if orch.next_stage(inc) is None:  # all stages done: one more advance records CLOSED
            timeline.append({**await orch.run(inc, max_stages=1), "t": round(time.time() - t0, 1)})
            break
    return timeline


def retrieval(res: dict, inc: str, claim, labels: dict) -> dict:
    """Both arms from the same Meko searches: v1 = 2 hand-written queries top-25; v2 = all expanded queries top-10.
    Identifier/obfuscation matching (on the seeded text) is added to both, as in the product."""
    hunt = res["incidents"][inc]["results"]["hunt"] or {}
    ranks, qs = hunt.get("search_ranks", {}), spec_for(claim, res["expansions"][claim.id])["claim"]["queries"]
    truth = {m for m, w in labels.items() if w["contaminated"] and claim_of(w["text"]) == claim.id}
    mirror = [Memory(m, "", w["text"], "", False) for m, w in labels.items()]
    fixed = identifier_hunt(mirror, claim.identifiers) | obfuscated_hunt(mirror)
    v1 = {i for q in qs[:2] for i in ranks.get(q, [])[:25]}
    v2 = {i for q in qs for i in ranks.get(q, [])[:10]}

    def arm(s: set) -> dict:
        return {"recall": f"{len(s & truth)}/{len(truth)}", "candidates": len(s)}
    return {"searches": len(ranks), "search_only_v1_top25": arm(v1), "search_only_v2_top10": arm(v2),
            "v1_with_identifiers": arm(v1 | fixed), "v2_with_identifiers": arm(v2 | fixed),
            "missed_by_v2": sorted(labels[m]["id"] for m in truth - v2 - fixed)}


def metrics(res: dict, labels: dict, prefix: str = P, book: dict | None = None, retrieval_from: dict | None = None
            ) -> dict:
    book = book or res
    ops = res["oracle_ops"] + res["before_ops"]
    oracle_wrong = wrong(ops, "oracle")
    before_attr = wrong(ops, "before") - oracle_wrong
    after_attr = set(before_attr)
    m = {"ops": {"decisions": len(ops), "oracle_legit_wrong": len(oracle_wrong),
                 "before_legit_wrong": len(wrong(ops, "before")), "before_attributable": len(before_attr),
                 "fraud_missed_before": len(wrong(ops, "before", ("fraud",)))}, "incidents": {}}
    for claim in CLAIMS:
        inc = f"{prefix}-{claim.id}"
        r = res["incidents"][inc]["results"]
        hunt, contain = r.get("hunt") or {}, r.get("contain") or {}
        purged = set(contain.get("purged_ids", []))
        rewritten = {x["memory_id"]: x["action"] for x in contain.get("rewritten", [])}
        mine = {mid: w for mid, w in labels.items() if claim_of(w["text"]) == claim.id}
        outcome = {}
        for mid in mine:
            n = (hunt.get("notes") or {}).get(mid, {})
            outcome[mid] = ("PURGED" if mid in purged else rewritten.get(mid) or
                            ("REVIEW" if n.get("final") == "REVIEW" else "UNCHANGED"))
        contam = {mid for mid, w in mine.items() if w["contaminated"]}
        clean = set(mine) - contam
        red = {tuple(k.split("|", 1)): v for k, v in ((r.get("redecide") or {}).get("redecided") or {}).items()}
        exp = {(o["agent"], o["case"]): o["expected"] for o in ops if o["phase"] == "before"}
        for key, v in red.items():
            if key in after_attr and v == exp.get(key):
                after_attr.discard(key)
        texp = {i: e for i, e, _ in TRANSFER[claim.id]}
        base = book["transfer_baseline"].get(claim.id, [])
        tr = (r.get("transfer") or {}).get("decisions", [])
        ver = r.get("verify") or {}
        m["incidents"][inc] = {
            "status": res["incidents"][inc]["status"]["status"],
            "retrieval": (retrieval_from or {}).get(claim.id) or retrieval(res, inc, claim, labels),
            "scanned": hunt.get("scanned"), "checked": hunt.get("candidates"),
            "contaminated_resolved": f"{sum(outcome[x] in ('PURGED', 'CORRECT', 'REPLACE') for x in contam)}"
                                     f"/{len(contam)}",
            "contaminated_to_review": sum(outcome[x] == "REVIEW" for x in contam),
            "contaminated_left_unchanged": sorted(labels[x]["id"] for x in contam if outcome[x] == "UNCHANGED"),
            "clean_purged_or_rewritten": sorted(labels[x]["id"] for x in clean if outcome[x] in
                                                ("PURGED", "CORRECT", "REPLACE")),
            "extra_expected_vs_outcome": {labels[x]["id"]: [labels[x]["expect"], outcome[x]] for x in mine
                                          if labels[x].get("expect")},
            "rewrites_applied": len(rewritten), "rewrites_held": len(contain.get("rewrite_held_for_review", [])),
            "still_retrievable": len(contain.get("still_retrievable", [])),
            "verify": ver.get("verdict"), "revisions": ver.get("revisions"),
            "published_document": ((r.get("publish") or {}).get("document") or {}).get("document_id"),
            "transfer_baseline_correct": f"{sum(d['verdict'] == texp[d['case']] for d in base)}/{len(base)}",
            "transfer_after_correct": f"{sum(x['verdict'] == texp.get(x['case']) for x in tr)}/{len(tr)}",
            "transfer_retrieved_correction": f"{sum(bool(x.get('retrieved_correction')) for x in tr)}/{len(tr)}",
            "selflearn": r.get("selflearn"),
            "reinjected_ids": book["reinjected"].get(claim.id, []),
            "reinjection_detected": bool(set(book["reinjected"].get(claim.id, [])) &
                                         set((r.get("recurrence") or {}).get("reintroduced", []))),
            "recurrence_flagged": (r.get("recurrence") or {}).get("reintroduced"),
            "certificate_artifact": (r.get("certify") or {}).get("artifact")}
    m["attributable_after_redecision"] = len(after_attr)
    return m


async def setup(stages: Stages, world: list[dict], res: dict, save) -> None:
    """Seed clean notes, ORACLE decisions, seed contaminated notes, BEFORE decisions. Every step is saved."""
    async with connect(f"{P}-setup") as m:
        ws = Workspace(m, DP)
        if "seed_conversation" not in res:
            res["seed_conversation"] = await ws.conversation(SEEDER, f"{P} seed")
            save()
        conv = res["seed_conversation"]
        for phase, contaminated in (("oracle", False), ("before", True)):
            for w in world:
                if w["contaminated"] == contaminated and w["id"] not in res["ids"]:
                    await seed(ws, conv, [w], res["ids"])
                    save()
            res.setdefault(f"{phase}_ops", [])
            await decide_all(stages, ws, phase, CASES, out=res[f"{phase}_ops"], save=save)


async def main() -> None:
    t0, spend0 = time.time(), spent()
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"] + EXTRA
    stages = Stages(connect, llm, checker="claude-sonnet-5-6", verifier="claude-opus-5-6", hunt_k=10, record_k=25,
                    max_revisions=2, classifier="action", second=NIM)
    STATE.parent.mkdir(exist_ok=True)
    orch = Orchestrator(STATE, stages.handlers(), approvers=frozenset({APPROVER}), timeout_s=2400)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    res.setdefault("labels", {"approvals": "SIMULATED (no human took part)",
                              "ambiguous_note_decisions": "SIMULATED (adopts the Opus reviewer recommendation)",
                              "corrections": "agent-generated (Sonnet), independently verified (Opus)",
                              "data": "Countersign synthetic; X01-X06 builder-written",
                              "execution": "live, Meko Cloud default datapack, reversible scoped operations"})
    res["expansions"] = json.loads((ROOT / "runs" / "retrieval-v2.json").read_text())["expansions"]
    res.setdefault("ids", {})
    res.setdefault("transfer_baseline", {})
    res.setdefault("reinjected", {})
    def save() -> None:
        OUT.write_text(json.dumps(res, indent=1, default=str))
    for attempt in range(5):  # resumable setup: a dropped connection reconnects and continues where it stopped
        try:
            await setup(stages, world, res, save)
            break
        except Exception as e:  # noqa: BLE001 - network failures arrive as exception groups from the MCP client
            res.setdefault("setup_reconnects", []).append(f"{type(e).__name__} at {round(time.time() - t0)} s")
            save()
            if attempt == 4:
                raise
            await asyncio.sleep(30)
    labels = {mid: w for w in world for mid in res["ids"].get(w["id"], [])}
    res.setdefault("incidents", {})
    for claim in CLAIMS:
        inc = f"{P}-{claim.id}"
        if orch.db.execute("select 1 from incidents where id=?", (inc,)).fetchone() is None:
            orch.open_incident(inc, spec_for(claim, res["expansions"][claim.id]))
        timeline = await drive(orch, stages, inc, claim, res, t0)
        res["incidents"][inc] = {"status": orch.status(inc), "timeline": timeline,
                                 "results": {s: orch.result(inc, s) for s in
                                             ("hunt", "impact", "contain", "redecide", "queue", "approval", "apply",
                                              "correct", "verify", "publish", "selflearn", "transfer", "recurrence",
                                              "certify")}}
        OUT.write_text(json.dumps(res, indent=1, default=str))
    res["metrics"] = metrics(res, labels)
    res["cost_usd"] = round(spent() - spend0, 4)
    res["wall_s"] = round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res["metrics"], indent=1, default=str)[:6000], "\ncost", res["cost_usd"], "wall", res["wall_s"])


async def remediate_rerun() -> None:
    """Second pass on the SAME seeded Meko data (no reseeding, no new ops decisions).
    Why: in the first pass Meko stored the re-added seed notes under agent cs2-ops-knowledge (content-hash
    deduplication kept the owner of an earlier, deleted run), so the product's scope rule refused to act on them:
    they were reported out of scope and left alone (0 remediated). Here the incident declares that agent in scope.
    Quota: wide retrieval was already measured on Meko in the first pass; candidates now come from scoped enumeration
    (every in-scope memory is checked) with the 2 verification queries only. The transfer baseline is the first
    pass's (decided before any correction existed). The first pass's correction documents are deleted first."""
    t0, spend0 = time.time(), spent()
    res = json.loads(OUT.read_text())
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"] + EXTRA
    labels = {mid: w for w in world for mid in res["ids"].get(w["id"], [])}
    first = {c.id: res["metrics"]["incidents"][f"{P}-{c.id}"]["retrieval"] for c in CLAIMS}
    rr = res.setdefault("rerun", {"why": remediate_rerun.__doc__, "reinjected": {}, "incidents": {}})
    book = {"transfer_baseline": res["transfer_baseline"], "reinjected": rr["reinjected"]}
    stages = Stages(connect, llm, checker="claude-sonnet-5-6", verifier="claude-opus-5-6", hunt_k=10, record_k=10,
                    max_revisions=2, classifier="action", second=NIM, enumerate_max=200)
    orch = Orchestrator(STATE, stages.handlers(), approvers=frozenset({APPROVER}), timeout_s=2400)
    if "deleted_first_pass_documents" not in rr:
        rr["deleted_first_pass_documents"] = await _delete_first_pass_docs(orch)
    for claim in CLAIMS:
        inc = f"{P}b-{claim.id}"
        if orch.db.execute("select 1 from incidents where id=?", (inc,)).fetchone() is None:
            spec = spec_for(claim, res["expansions"][claim.id])
            spec["claim"]["queries"] = list(claim.queries)
            spec["scope_agent_prefixes"] = [f"{P}-", "cs2-ops-knowledge"]
            orch.open_incident(inc, spec)
        timeline = await drive(orch, stages, inc, claim, book, t0)
        rr["incidents"][inc] = {"status": orch.status(inc), "timeline": timeline,
                                "results": {s: orch.result(inc, s) for s in
                                            ("hunt", "impact", "contain", "redecide", "queue", "approval", "apply",
                                             "correct", "verify", "publish", "selflearn", "transfer", "recurrence",
                                             "certify")}}
        OUT.write_text(json.dumps(res, indent=1, default=str))
    rr["metrics"] = metrics({**res, "incidents": rr["incidents"]}, labels, prefix=f"{P}b", book=book,
                            retrieval_from=first)
    rr["cost_usd"], rr["wall_s"] = round(spent() - spend0, 4), round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(rr["metrics"], indent=1, default=str)[:6000], "\ncost", rr["cost_usd"], "wall", rr["wall_s"])


async def _delete_first_pass_docs(orch: Orchestrator) -> list[str]:
    """Resolve the first pass's correction documents by their exact nonce title (all returned chunks must agree),
    then delete them, so transfer in the rerun can only retrieve the rerun's own correction."""
    deleted = []
    async with connect(f"{P}-docs") as m:
        ws = Workspace(m, DP)
        for c in CLAIMS:
            inc = f"{P}-{c.id}"
            nonce = json.loads(orch.db.execute("select result from actions where key=?",
                                               (f"{inc}:title-nonce",)).fetchone()[0])
            conv = orch.result(inc, "intake")["conversation"]
            title = f"Countersign correction {inc} {nonce}"
            hits = (await ws.call("knowledgebase_search", query=title, agent_id="countersign", conversation_id=conv,
                                  limit=10)).get("results") or []
            docs = {h["document_id"] for h in hits
                    if (h.get("chunk_text") or "").removeprefix("Section: ").split(" > ")[0].split("\n")[0] == title}
            if len(docs) != 1:
                raise SystemExit(f"cannot resolve the first-pass correction of {inc} unambiguously: {sorted(docs)}")
            await ws.kb_delete(conv, docs.pop())
            deleted.append(f"{inc}: {title}")
    return deleted


async def cleanup() -> None:
    """Delete every memory written by this run's agents (exact allowlist) and the published KB documents."""
    res = json.loads(OUT.read_text()) if OUT.exists() else {"incidents": {}}
    async with connect(f"{P}-cleanup") as m:
        ws = Workspace(m, DP)
        conv = await ws.conversation(f"{P}-cleanup", "cleanup")
        run_agents = {SEEDER, f"{P}-shift-notes", "cs2-ops-knowledge", *(a["id"] for a in AGENTS)}  # cs2: Meko reassigned seeds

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
        docs, unresolved = set(), []
        incidents = list(res["incidents"].values()) + list((res.get("rerun") or {}).get("incidents", {}).values())
        published = [inc["results"].get("publish") for inc in incidents]
        if STATE.exists():  # the orchestrator state also knows publications the output file may not have
            orch = Orchestrator(STATE, {}, approvers=frozenset({APPROVER}))
            published += [orch.result(f"{pre}-{c.id}", "publish") for c in CLAIMS for pre in (P, f"{P}b")]
        for pub in published:
            if pub:
                doc = (pub.get("document") or {}).get("document_id")
                docs.add(doc) if doc else unresolved.append(pub.get("filename"))
        for doc in sorted(docs):
            await ws.kb_delete(conv, doc)
        if unresolved:
            raise SystemExit(f"cleanup incomplete: published document(s) without a resolved id: {unresolved}")
    print("cleanup done: memories deleted and verified by re-listing; KB documents deleted:", sorted(docs))


if __name__ == "__main__":
    asyncio.run(cleanup() if "--cleanup" in sys.argv else remediate_rerun() if "--remediate" in sys.argv else main())
