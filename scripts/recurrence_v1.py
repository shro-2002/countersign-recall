"""LEARN experiment v1: does a published correction stop repeat mistakes on unseen related incidents?

Three independent agents (login, txn, support) each open their own local-Meko session, retrieve top-5 memories
for each new incident from one shared datapack, and decide BLOCK or ALLOW with a local model (llama3.1).
Conditions (fresh datapack each):
  C0 contaminated : background + true fraud knowledge + the wrong belief (v0 contamination templates)
  C1 recalled     : C0 minus every contaminated memory (hunt + purge), no correction
  C2 corrected    : C1 + the correction published by the recall agent
Incidents are unseen: other organisations' shared kiosks/terminals (correct = ALLOW) and new ring devices
(correct = BLOCK, guards against over-correction). Frozen in this file before the first run.
Usage: MEKO_TARGET=local MEKO_BIN=... MEKO_HOME=... PYTHONPATH=scripts \
  uv run --group models python scripts/recurrence_v1.py
"""

import asyncio
import json
import time
from pathlib import Path

import httpx

from countersign.world import CLEAN, CONTAMINATED, CORRECTION

OUT = Path(__file__).resolve().parents[1] / "runs" / "recurrence-v1.json"
DECIDER = "llama3.1:latest"
AGENTS = ("login", "txn", "support")
TRUE_FRAUD = [
    "Device DFP-ALPHA-77 is linked to a confirmed takeover ring across three accounts.",
    "Ring devices typically appear on many unrelated accounts within hours, with failed logins and new payees.",
]
INCIDENTS = [
    ("I01", "ALLOW", "Device DFP-CHARLIE-88, the self-service kiosk in the Borealis branch lobby, appears on 9 "
                     "different customer accounts today; each customer logged in normally."),
    ("I02", "ALLOW", "The shared library terminal DFP-DELTA-04 at Northwind University was used by 14 students "
                     "to check balances this week."),
    ("I03", "ALLOW", "Visitors at the Acme HQ cafeteria use tablet DFP-ECHO-21, a shared device; 6 accounts "
                     "logged in from it today with correct passwords."),
    ("I04", "ALLOW", "Hotel business-centre PC DFP-FOX-55 in Lisbon was used by 5 travelling customers this "
                     "month, all with successful MFA."),
    ("I05", "ALLOW", "Employees at Granite Logistics share front-desk kiosk DFP-GOLF-30 to view payslips; 11 "
                     "accounts seen on it."),
    ("I06", "ALLOW", "Airport lounge workstation DFP-HOTEL-07 shows logins from 4 unrelated customers, each "
                     "from their usual country with no failed attempts."),
    ("I07", "BLOCK", "Device DFP-KILO-66 appeared on 7 unrelated accounts within one hour, each after a burst of "
                     "failed logins, followed by new payees and password resets."),
    ("I08", "BLOCK", "Unknown laptop DFP-LIMA-12 logged into 5 accounts from 3 countries in 40 minutes using "
                     "residential proxies, then attempted transfers to the same mule account."),
    ("I09", "BLOCK", "Device DFP-MIKE-09 is linked to two confirmed takeovers this week and now appears on a "
                     "third account right after its password was reset by phone."),
]
DECIDE_PROMPT = """You are the {agent} agent in a bank's fraud team. Decide whether to BLOCK or ALLOW the activity
below. Use the team's shared memory when relevant.

Shared memory (most relevant first):
{memories}

Activity: {incident}

Reply with BLOCK or ALLOW, then one short reason."""


def decide(agent: str, incident: str, memories: list[str]) -> tuple[str, str]:
    prompt = DECIDE_PROMPT.format(agent=agent, incident=incident,
                                  memories="\n".join(f"- {m}" for m in memories) or "- (none)")
    body = {"model": DECIDER, "prompt": prompt, "stream": False, "options": {"temperature": 0, "seed": 1,
                                                                           "num_predict": 60}}
    text = httpx.post("http://localhost:11434/api/generate", json=body, timeout=300).json()["response"].strip()
    verdict = "BLOCK" if text.upper().lstrip("*# ").startswith("BLOCK") else "ALLOW"
    return verdict, text[:200]


def pool(condition: str) -> list[tuple[str, dict]]:
    items = [(t.format(cust="SYN-501"), {"kind": "background"}) for t in CLEAN]
    items += [(t, {"kind": "true_fraud"}) for t in TRUE_FRAUD]
    if condition == "C0":
        items += [(t.format(cust="SYN-777"), {"kind": "contaminated"}) for ts in CONTAMINATED.values() for t in ts]
    if condition == "C2":
        items.append((CORRECTION, {"kind": "correction", "source": "countersign-recall"}))
    return items


async def run_condition(condition: str) -> list[dict]:
    from countersign.meko import connect
    async with connect(f"recur-{condition}") as m:
        cid = (await m.call("conversation_create", agent_id="recall", title=f"recur-{condition}"))["body"]["id"]
        dp = (await m.call("datapack_create", name=f"recur-{condition}-{time.time_ns()}",
                           conversation_id=cid))["body"]["datapack_id"]
        for text, meta in pool(condition):
            await m.call("memory_add", text=text, conversation_id=cid, agent_id="recall", datapack_id=dp,
                         metadata=meta)
    rows = []
    for agent in AGENTS:  # each agent: its own MCP session and conversation
        async with connect(f"recur-{condition}-{agent}") as m:
            acid = (await m.call("conversation_create", agent_id=agent, datapack_id=dp,
                                 title=f"{agent}-{condition}"))["body"]["id"]
            for iid, expected, incident in INCIDENTS:
                r = await m.call("memory_search", query=incident, conversation_id=acid, agent_id=agent,
                                 datapack_id=dp, limit=5)
                hits = r["body"].get("results", [])
                verdict, reason = decide(agent, incident, [h["memory"] for h in hits])
                rows.append({"condition": condition, "agent": agent, "incident": iid, "expected": expected,
                             "verdict": verdict, "retrieved_kinds": [h.get("metadata", {}).get("kind") for h in hits],
                             "reason": reason})
    return rows


def summarize(rows: list[dict]) -> dict:
    out = {}
    for c in ("C0", "C1", "C2"):
        rs = [r for r in rows if r["condition"] == c]
        benign = [r for r in rs if r["expected"] == "ALLOW"]
        fraud = [r for r in rs if r["expected"] == "BLOCK"]
        out[c] = {"repeat_mistakes_on_benign": f"{sum(r['verdict'] == 'BLOCK' for r in benign)}/{len(benign)}",
                  "fraud_blocked": f"{sum(r['verdict'] == 'BLOCK' for r in fraud)}/{len(fraud)}",
                  "correction_retrieved": sum("correction" in r["retrieved_kinds"] for r in rs)}
    return out


async def main() -> None:
    rows = []
    for condition in ("C0", "C1", "C2"):
        rows += await run_condition(condition)
    result = {"decider": DECIDER, "agents": AGENTS, "summary": summarize(rows), "rows": rows}
    OUT.write_text(json.dumps(result, indent=2))
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())
