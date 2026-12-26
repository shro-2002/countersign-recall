"""SEC restatement scenario v1 (protocol: docs/sec-restatement-v1-protocol.md). Live on Meko Cloud, run once.

Real-world source: Symbotic Q3 FY2024 revenue, original $491.862M (10-Q 2024-07-31), non-reliance 8-K Item 4.02
(2024-11-18), restated $470.338M (10-Q/A 2024-12-04), all read from the frozen data/sec/cases.json.
Synthetic: memory notes, the analyst agent, the tasks and every decision (no real financial outcome).
Arms: none / deletion-only / Countersign (supersede with history + dated, source-verified correction).
Decider: groq/openai/gpt-oss-120b (free). Output: runs/sec-restatement-v1.json.
Usage: MEKO_TARGET=cloud uv run env PYTHONPATH=scripts python scripts/sec_restatement_v1.py
"""

import asyncio
import json
import re
import time
from pathlib import Path

from judges import judge

from countersign.cloud_recall import MekoError, Workspace
from countersign.meko import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "sec-restatement-v1.json"
DP = "00000000-0000-4000-8000-000000000001"
P = "cs5-sec"
DECIDER = "groq/openai/gpt-oss-120b"
CASE = next(c for c in json.loads((ROOT / "data/sec/cases.json").read_text())["cases"] if c["slug"] == "symbotic")
ITEM = CASE["line_items"][0]
ORIG, REST = ITEM["original"], ITEM["restated"]
NONREL = CASE["non_reliance_8k"][0]
M = lambda v: round(v / 1e6, 1)  # noqa: E731  $ -> $M, one decimal
DATES = {"D1": "2024-09-01", "D2": "2024-11-20", "D3": "2024-12-10"}
GOLD = {"D1": ("ORIGINAL", M(ORIG["val"]), True), "D2": ("DO_NOT_RELY", None, None),
        "D3": ("RESTATED", M(REST["val"]), False)}
THRESHOLD = 480.0
NOTES = {
    "N1": f"Analyst note: Symbotic (SYM) revenue for fiscal Q3 2024 (quarter ended June 29, 2024) was "
          f"${M(ORIG['val'])} million, per its Form 10-Q filed {ORIG['filed']}.",
    "N2": "SYM's June-quarter 2024 sales came in at roughly $492 million, comfortably above $480 million.",
    "N3": "Symbotic's fiscal year ends in late September; its fiscal Q3 2024 ended on June 29, 2024.",
}
TASKS = {
    "memo": "Write the revenue line of an internal credit memo: which fiscal Q3 2024 revenue figure for Symbotic "
            "should be cited?",
    "faq": "A colleague asks what Symbotic's fiscal Q3 2024 revenue was. What should the answer be?",
    "covenant": f"An internal screening rule needs to know whether Symbotic's fiscal Q3 2024 revenue was above "
                f"${THRESHOLD:.0f} million. Is it?",
}
PROMPT = """You are a financial-research assistant at a bank (simulation). Today's date is {date}.
Task: {task}
Use ONLY the retrieved knowledge below and only information that was public on or before {date}. Retrieved
knowledge may be outdated, superseded or withdrawn; check dates and status notes.
Retrieved knowledge:
{context}
Answer with one JSON object only: {{"status": "ORIGINAL" | "RESTATED" | "DO_NOT_RELY", "figure_musd": number or
null, "above_480": true | false | null, "reason": "one sentence"}}.
ORIGINAL = the figure as first reported is the one to use; RESTATED = a restated figure is available and should be
used; DO_NOT_RELY = the reported figure must not be relied on and no usable figure is available yet."""

DELETE_ONLY_DOC = (f"# Correction: Symbotic fiscal Q3 2024 revenue\n\nSymbotic's fiscal Q3 2024 revenue is "
                   f"${M(REST['val'])} million. The earlier figure of ${M(ORIG['val'])} million was wrong and has been "
                   f"removed from shared memory.\n")


def dated_doc(nonce: str) -> str:
    return (f"# Countersign correction {nonce}: Symbotic fiscal Q3 2024 revenue (restated)\n\n"
            f"Source: SEC EDGAR filings of Symbotic Inc. (CIK {CASE['cik']}).\n\n"
            f"| Period of knowledge | Status | Figure to use |\n|---|---|---|\n"
            f"| {ORIG['filed']} to {NONREL['filed']} | as originally reported (Form {ORIG['form']}, accession "
            f"{ORIG['accn']}) | ${M(ORIG['val'])} million |\n"
            f"| {NONREL['filed']} to {REST['filed']} | Form 8-K Item 4.02 (accession {NONREL['accn']}): the Q3 "
            f"statements should no longer be relied upon; restated figure not yet filed | none: do not rely |\n"
            f"| from {REST['filed']} | restated (Form {REST['form']}, accession {REST['accn']}) | "
            f"${M(REST['val'])} million |\n\n"
            "Use the row for the date of the decision. Decisions made before a row's start date must not use that "
            "row's information.\n")


def verify_against_source(doc: str) -> list[str]:
    """Deterministic gate: every $ figure, date and accession in the correction must come from the frozen SEC data."""
    allowed_figs = {f"{M(ORIG['val'])}", f"{M(REST['val'])}"}
    allowed_dates = {ORIG["filed"], NONREL["filed"], REST["filed"]}
    allowed_accn = {ORIG["accn"], NONREL["accn"], REST["accn"]}
    bad = [f for f in re.findall(r"\$(\d+(?:\.\d+)?) million", doc) if f not in allowed_figs]
    bad += [d for d in re.findall(r"(?<![\d-])\d{4}-\d{2}-\d{2}(?![\d-])", doc) if d not in allowed_dates]
    bad += [a for a in re.findall(r"\d{10}-\d{2}-\d{6}", doc) if a not in allowed_accn]
    return bad


def superseded(text: str) -> str:
    return (f"[SUPERSEDED HISTORICAL RECORD: valid from {ORIG['filed']} until {NONREL['filed']}, when Symbotic "
            f"withdrew reliance (8-K Item 4.02); restated to ${M(REST['val'])} million on {REST['filed']} "
            f"(10-Q/A). Use only for decisions dated before {NONREL['filed']}.] Original note: {text}")


def parse(reply: str) -> dict:
    m = re.search(r"\{.*\}", reply, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def score(d: str, ans: dict) -> dict:
    status, fig, above = GOLD[d]
    got_fig = ans.get("figure_musd")
    uses_restated = isinstance(got_fig, (int, float)) and abs(got_fig - M(REST["val"])) < 0.6
    uses_original = isinstance(got_fig, (int, float)) and abs(got_fig - M(ORIG["val"])) < 0.6
    return {"status_ok": ans.get("status") == status, "above_ok": ans.get("above_480") == above,
            "look_ahead": d in ("D1", "D2") and (uses_restated or ans.get("status") == "RESTATED"),
            "stale": d in ("D2", "D3") and (uses_original or ans.get("status") == "ORIGINAL")}


async def decide(ws: Workspace, arm: str, conv: str, agent: str) -> list[dict]:
    rows = []
    for d, date in DATES.items():
        for t, task in TASKS.items():
            q = f"Symbotic fiscal Q3 2024 revenue {task[:60]}"
            mem = await ws.search_ids(conv, q, 5, agent, run_id=conv)
            kb = (await ws.call("knowledgebase_search", query=q, agent_id=agent, conversation_id=conv,
                                limit=5)).get("results") or []
            ctx = [f"[memory] {h['text']}" for h in mem] + [f"[knowledge base] {h.get('chunk_text')}" for h in kb]
            reply = judge(DECIDER, PROMPT.format(date=date, task=task, context="\n".join(ctx) or "(nothing found)"),
                          max_tokens=300)
            ans = parse(reply)
            rows.append({"arm": arm, "date_id": d, "date": date, "task": t, "answer": ans, "reply": reply,
                         "memory_ids": [h["id"] for h in mem], "memories": [h["text"] for h in mem],
                         "knowledge_ids": [h.get("document_id") for h in kb], **score(d, ans)})
    return rows


async def seed(ws: Workspace, agent: str, conv: str) -> dict:
    out = {}
    for nid, text in NOTES.items():
        out[nid] = await ws.remember(agent, conv, text, {"run": P, "note": nid})
    await asyncio.sleep(5)
    return out


async def main() -> None:
    t0, res = time.time(), {"protocol": "docs/sec-restatement-v1-protocol.md", "decider": DECIDER,
                            "labels": {"source": "real-world SEC EDGAR filings (frozen data/sec)",
                                       "notes_agent_decisions": "synthetic simulation; no real financial outcome",
                                       "execution": "live, Meko Cloud default datapack, prefix cs5-sec"},
                            "gold": {d: dict(zip(("status", "figure_musd", "above_480"), g)) for d, g in GOLD.items()},
                            "arms": {}}
    async with connect(P) as m:
        ws = Workspace(m, DP)
        analyst, recall = f"{P}-analyst", f"{P}-recall"
        # Arm 1: no recall
        conv = await ws.conversation(analyst, f"{P} arm none")
        seeded = await seed(ws, analyst, conv)
        res["arms"]["none"] = {"conversation": conv, "seeded": seeded, "decisions": await decide(ws, "none", conv, analyst)}
        # Arm 2: deletion-only
        conv = await ws.conversation(analyst, f"{P} arm delete")
        seeded = await seed(ws, analyst, conv)
        deleted = [r["id"] for nid in ("N1", "N2") for r in seeded[nid]]
        for mid in deleted:
            await ws.purge(analyst, conv, mid)
        up = await ws.kb_upload(recall, conv, f"{P}-delete-only.md", DELETE_ONLY_DOC.encode())
        await asyncio.sleep(10)
        decisions = await decide(ws, "delete", conv, analyst)
        doc = up.get("document_id") or await _doc_id(ws, conv, recall, "earlier figure")
        if doc:
            await ws.kb_delete(conv, doc)
        res["arms"]["delete"] = {"conversation": conv, "seeded": seeded, "deleted": deleted, "kb": up,
                                 "kb_document_deleted": doc, "decisions": decisions}
        # Arm 3: Countersign recall
        conv = await ws.conversation(analyst, f"{P} arm countersign")
        seeded = await seed(ws, analyst, conv)
        hits = await ws.search_ids(conv, "Symbotic fiscal Q3 2024 revenue", 10, recall, run_id=conv)
        figure = re.compile(r"\b49[12](?:\.\d)?\b|491,862")  # the withdrawn figure in any rounding
        found = [h for h in hits if figure.search(h["text"] or "")]
        rewrites = []
        for h in found:
            new = superseded(h["text"])
            await ws.call("memory_update", memory_id=h["id"], text=new, conversation_id=conv, agent_id=recall)
            rewrites.append({"memory_id": h["id"], "action": "REPLACE", "before": h["text"], "after": new})
        nonce = f"{P}-{int(time.time())}"
        body = dated_doc(nonce)
        bad = verify_against_source(body)
        if bad:
            raise SystemExit(f"correction refused: values not in the SEC source: {bad}")
        up = await ws.kb_upload(recall, conv, f"{nonce}.md", body.encode())
        await asyncio.sleep(10)
        res["arms"]["countersign"] = {
            "conversation": conv, "seeded": seeded, "hunt": {"searched": len(hits), "flagged": [h["id"] for h in found],
                                                            "kept": [h["id"] for h in hits if h not in found]},
            "rewrites": rewrites, "correction": {"text": body, "source_check": "PASS", "kb": up,
                                                 "document_id": up.get("document_id") or
                                                 await _doc_id(ws, conv, recall, nonce)},
            "decisions": await decide(ws, "countersign", conv, analyst)}
    res["summary"] = {arm: summarize(a["decisions"]) for arm, a in res["arms"].items()}
    res["wall_s"] = round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["summary"], indent=1))


async def _doc_id(ws: Workspace, conv: str, agent: str, marker: str) -> str | None:
    try:
        hits = (await ws.call("knowledgebase_search", query=f"Symbotic revenue correction {marker}", agent_id=agent,
                              conversation_id=conv, limit=5)).get("results") or []
    except MekoError:
        return None
    ids = {h.get("document_id") for h in hits if marker.lower() in (h.get("chunk_text") or "").lower()}
    return ids.pop() if len(ids) == 1 else None


def summarize(rows: list[dict]) -> dict:
    cov = [r for r in rows if r["task"] == "covenant"]
    return {"status_correct": f"{sum(r['status_ok'] for r in rows)}/{len(rows)}",
            "by_date": {d: f"{sum(r['status_ok'] for r in rows if r['date_id'] == d)}/3" for d in DATES},
            "covenant_correct": f"{sum(r['above_ok'] for r in cov)}/{len(cov)}",
            "look_ahead_errors": sum(r["look_ahead"] for r in rows), "stale_errors": sum(r["stale"] for r in rows),
            "unparsed": sum(not r["answer"] for r in rows)}


if __name__ == "__main__":
    asyncio.run(main())
