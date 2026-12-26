"""Meko Cloud permission/schema check for the Learn stage, before the Cloud recovery workflow writes anything.

Synthetic data only, at most MAX_WRITES mutating calls, self-cleaning (verified by retrieval):
  S1 weak context_search (nothing to find) lands in selflearning_query_log as a low-band search
  S2 memory_add a matching synthetic correction, then memory_promote it (owner permission)
  S3 datapack_describe collective_memory_count before/after; which context_search bucket returns the promoted item
  S4 selflearning_verify(log_id) band before -> after
  S5 remove the promoted item (knowledgebase_delete_document on its document_id), verified by context_search
  S6 artifact_put / artifact_get round trip
Usage: MEKO_TARGET=cloud uv run python scripts/cloud_probe_v2.py
"""

import asyncio
import base64
import json
import time
from pathlib import Path

from countersign.meko import connect

OUT = Path(__file__).resolve().parents[1] / "runs" / "cloud-probe-v2.json"
DP = "00000000-0000-4000-8000-000000000001"  # meko_default_datapack (datapack_create fails, #589)
AGENT = "cs-probe-investigator"
MAX_WRITES = 10
TAG = f"csp2{int(time.time())}"
QUERY = f"What is the verified status of synthetic payee account QX-{TAG[-5:]} at Halden Payroll?"
FACT = (f"Countersign probe {TAG} (synthetic): payee account QX-{TAG[-5:]} is Halden Payroll's verified payroll "
        "collection account; it is not a mule account.")
writes: list[str] = []
SAFE = ("ok", "error", "band", "band_before", "band_after", "before", "after", "state", "indexing", "status",
        "collective_memory_count", "learnings_count", "memory_count", "s3_deleted")


def keep(body: object) -> object:
    """Allowlist response fields before persisting (no user ids, emails or other members' data)."""
    if isinstance(body, dict):
        return {k: keep(v) for k, v in body.items() if k in SAFE}
    if isinstance(body, str):  # free text (messages, raw bodies) is never kept; identifier-style codes are
        return body if body.replace("_", "").isalnum() and len(body) <= 40 else "non_json_text"
    return body if isinstance(body, (int, float, bool)) or body is None else None


async def w(m, tool: str, **a) -> dict:
    if len(writes) >= MAX_WRITES:
        raise SystemExit(f"write budget exhausted before {tool}")
    writes.append(tool)
    return await m.call(tool, **a)


def must(r: dict, what: str) -> dict:
    if not r["ok"] or not isinstance(r["body"], dict):
        raise RuntimeError(f"{what} failed: {keep(r['body'])}")
    return r["body"]


def buckets_with(body: dict, needle: str) -> list[str]:
    res = body.get("results", {}) if isinstance(body, dict) else {}
    return [k for k, v in res.items() if needle in json.dumps(v, default=str)]


async def main() -> None:
    out: dict = {"tag": TAG, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "steps": {}}
    st = out["steps"]
    async with connect(TAG) as m:
        cid = must(await w(m, "conversation_create", agent_id=AGENT, datapack_id=DP, title=TAG), "conversation")["id"]
        ctx = dict(conversation_id=cid, datapack_id=DP)
        d0 = must(await m.call("datapack_describe", include_status=True, **ctx), "describe")
        st["S3_before"] = keep(d0)
        b = must(await m.call("context_search", query=QUERY, agent_id=AGENT, **ctx), "weak search")
        st["S1_weak_search_buckets_with_fact"] = buckets_with(b, TAG)
        log_id = None
        for _ in range(6):  # the search log is written asynchronously
            await asyncio.sleep(4)
            q = must(await m.call("selflearning_query_log", band="all", **ctx), "query_log")
            rows = [r for r in json.loads(json.dumps(q, default=str)).get("results", q.get("searches", []))
                    if isinstance(r, dict) and TAG[-5:] in json.dumps(r)]
            if rows:
                log_id = rows[0].get("log_id") or rows[0].get("id")
                st["S1_logged"] = {k: rows[0].get(k) for k in ("band", "reason", "category", "best_score")}
                break
        if log_id is None:
            st["S1_logged"] = {"found": False, "query_log_keys": sorted(q.keys())}
        mem = must(await w(m, "memory_add", text=FACT, agent_id=AGENT, **ctx), "memory_add")
        mid = mem["results"][0]["id"]
        p = await w(m, "memory_promote", memory_ids=[mid], agent_id=AGENT, **ctx)
        st["S2_promote"] = {"ok": p["ok"], **(keep(p["body"]) if isinstance(p["body"], dict) else {})}
        await asyncio.sleep(8)
        d1 = must(await m.call("datapack_describe", include_status=True, **ctx), "describe")
        st["S3_after"] = keep(d1)
        a = must(await m.call("context_search", query=QUERY, agent_id="cs-probe-other-agent", **ctx), "search")
        st["S3_buckets_with_fact_other_agent"] = buckets_with(a, TAG)
        if log_id:
            v = await m.call("selflearning_verify", log_id=log_id, **ctx)
            st["S4_verify"] = {"ok": v["ok"], **(keep(v["body"]) if isinstance(v["body"], dict) else {})}
            st["S4_verify_raw_keys"] = sorted(v["body"].keys()) if isinstance(v["body"], dict) else None
        kb = must(await m.call("knowledgebase_search", query=FACT, agent_id=AGENT, limit=5, **ctx), "kb search")
        docs = [h.get("document_id") for h in kb.get("results", []) if TAG in json.dumps(h)]
        st["S5_kb_hits"] = len(docs)
        for doc in sorted({d for d in docs if d}):
            r = await w(m, "knowledgebase_delete_document", document_id=doc, **ctx)
            st.setdefault("S5_delete", []).append({"ok": r["ok"], **(keep(r["body"]) if isinstance(r["body"], dict) else {})})
        dm = await w(m, "memory_delete_all", agent_id=AGENT, run_id=cid, **ctx)  # in case promote left a copy
        st["S5_memory_delete_all"] = keep(dm["body"])
        await asyncio.sleep(5)
        c = must(await m.call("context_search", query=QUERY, agent_id="cs-probe-other-agent", **ctx), "search")
        st["S5_buckets_with_fact_after_cleanup"] = buckets_with(c, TAG)
        cert = json.dumps({"probe": TAG, "synthetic": True}).encode()
        ap = await w(m, "artifact_put", filename=f"{TAG}.json", content_type="application/json",
                     content_base64=base64.b64encode(cert).decode(), agent_id=AGENT, **ctx)
        h = (ap["body"] or {}).get("content_hash") if isinstance(ap["body"], dict) else None
        st["S6_artifact_put"] = {"ok": ap["ok"], "content_hash": h}
        if h:
            g = await m.call("artifact_get", content_hash=h, agent_id=AGENT, **ctx)
            gb = g["body"] if isinstance(g["body"], dict) else {}
            raw = base64.b64decode(gb["content_base64"]) if gb.get("content_base64") else None
            st["S6_roundtrip_equal"] = raw == cert if raw is not None else f"no inline body: {sorted(gb.keys())}"
    out["writes"] = writes
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


asyncio.run(main())
