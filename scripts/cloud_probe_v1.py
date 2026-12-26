"""Meko Cloud capability probe before any experiment data is written (mission v2, Phase 2 step 2).

Checks, with synthetic data only and at most MAX_WRITES mutating calls:
  P1 datapack_create works (isolated datapack) -- else fall back to the default datapack
  P2 memory written in conversation A is found with memory_search(run_id=A) and NOT with run_id=B
  P3 another agent in the same datapack can retrieve it (shared memory across agents)
  P4 memory_delete_all(agent, run_id=A) removes it, verified by retrieval
  P5 context_search is logged by the self-learning loop (selflearning_status / query_log)
Usage: MEKO_TARGET=cloud uv run python scripts/cloud_probe_v1.py
"""

import asyncio
import json
import time
from pathlib import Path

from countersign.meko import connect

OUT = Path(__file__).resolve().parents[1] / "runs" / "cloud-probe-v1.json"
MAX_WRITES = 16
DEFAULT_DP = "00000000-0000-4000-8000-000000000001"  # meko_default_datapack
LEFTOVER = ["2734bc91-de68-494b-858f-c139348d39c1"]  # first probe run: delete_all failed (needs conversation_id)
TAG = f"csprobe{int(time.time())}"
FACT = f"Countersign probe {TAG}: synthetic kiosk device DFP-PROBE-{TAG[-4:]} belongs to the Acme HQ lobby."
writes: list[str] = []


async def w(m, tool: str, **a) -> dict:
    if len(writes) >= MAX_WRITES:
        raise SystemExit(f"write budget exhausted before {tool}")
    writes.append(tool)
    return await m.call(tool, **a)


def ids(r: dict) -> list[str]:
    b = r["body"] if isinstance(r["body"], dict) else {}
    return [h.get("id") for h in b.get("results", []) if TAG in (h.get("memory") or "")
            or "DFP-PROBE" in (h.get("memory") or "")]


def keep(body: object, fields: tuple[str, ...] = ("message", "deleted_count", "complete", "error", "detail")) -> dict:
    """Persist only allowlisted response fields (no user ids, emails or example queries)."""
    return {k: body[k] for k in fields if isinstance(body, dict) and k in body}


async def find(m, dp: str, agent: str, conv: str, run_id: str | None, tries: int = 8) -> list[str]:
    for _ in range(tries):  # memory writes are queued; poll briefly
        a = {"query": FACT, "agent_id": agent, "datapack_id": dp, "conversation_id": conv, "limit": 5}
        if run_id:
            a["run_id"] = run_id
        r = await m.call("memory_search", **a)
        if not r["ok"] or not isinstance(r["body"], dict):
            raise RuntimeError(f"memory_search failed; an error is not an empty result: {keep(r['body'])}")
        hit = ids(r)
        if hit:
            return hit
        await asyncio.sleep(3)
    return []


async def main() -> None:
    out: dict = {"tag": TAG, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    async with connect(TAG) as m:
        dp = DEFAULT_DP
        ca = (await w(m, "conversation_create", agent_id="cs-probe-a", datapack_id=dp, title=f"{TAG}-A"))["body"]["id"]
        r = await w(m, "datapack_create", name=f"countersign-{TAG}", description="Countersign Cloud probe (synthetic)",
                    conversation_id=ca)
        out["P1_datapack_create"] = {"ok": r["ok"], "body": keep(r["body"])}
        body = r["body"] if isinstance(r["body"], dict) else {}
        new_dp = body.get("datapack_id") or body.get("id")
        if r["ok"] and new_dp:
            d = await w(m, "datapack_delete", datapack_id=new_dp, conversation_id=ca)
            out["P1_datapack_delete"] = {"ok": d["ok"], "body": keep(d["body"])}
        for mid in LEFTOVER:
            d = await w(m, "memory_delete_by_id", memory_id=mid, agent_id="cs-probe-a", datapack_id=dp, conversation_id=ca)
            out.setdefault("leftover_cleanup", []).append({"id": mid, "ok": d["ok"], "body": keep(d["body"])})
        out["datapack_id"] = dp
        cb = (await w(m, "conversation_create", agent_id="cs-probe-a", datapack_id=dp, title=f"{TAG}-B"))["body"]["id"]
        r = await w(m, "memory_add", text=FACT, agent_id="cs-probe-a", conversation_id=ca, datapack_id=dp,
                    metadata=json.dumps({"run": TAG, "synthetic": True}))
        out["memory_add_ok"] = r["ok"]
        out["P2_found_run_A"] = await find(m, dp, "cs-probe-a", ca, ca)
        out["P2_found_run_B"] = await find(m, dp, "cs-probe-a", ca, cb, tries=2)
        out["P2_found_no_run"] = await find(m, dp, "cs-probe-a", ca, None, tries=2)
        out["P3_found_other_agent"] = await find(m, dp, "cs-probe-b", cb, None, tries=2)
        out["P3_found_other_agent_run_A"] = await find(m, dp, "cs-probe-b", cb, ca, tries=2)
        r = await m.call("context_search", query=f"Which agent memory mentions probe {TAG} unrelated zebra?",
                         agent_id="cs-probe-a", datapack_id=dp, conversation_id=ca)
        out["P5_context_search_found"] = TAG in json.dumps(r["body"], default=str)
        await asyncio.sleep(5)
        s = await m.call("selflearning_status", datapack_id=dp, conversation_id=ca)
        sb = s["body"] if isinstance(s["body"], dict) else {}
        out["P5_selflearning_status"] = {"quality": sb.get("quality"),
                                         "todos": [{k: t.get(k) for k in ("id", "state", "searches")} for t in sb.get("todos", [])]}
        q = await m.call("selflearning_query_log", datapack_id=dp, band="all", conversation_id=ca)
        out["P5_query_log_mentions_probe"] = TAG in json.dumps(q["body"], default=str)
        r = await w(m, "memory_delete_all", agent_id="cs-probe-a", datapack_id=dp, run_id=ca, conversation_id=ca)
        out["P4_delete_all"] = keep(r["body"])
        if not out["P2_found_run_A"]:
            raise RuntimeError("no positive hit before delete; an empty result after delete would prove nothing")
        out["P4_found_after_delete"] = await find(m, dp, "cs-probe-a", ca, None, tries=3)
        out["P4_found_after_delete_other_agent"] = await find(m, dp, "cs-probe-b", cb, None, tries=1)
    out["writes"] = writes
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if not k.startswith("P5_selflearning")}, indent=1)[:3000])
    print("selflearning_status:", out["P5_selflearning_status"])


asyncio.run(main())
