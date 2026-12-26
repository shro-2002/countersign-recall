"""Smoke test of the reversible KB correction path on Meko Cloud (synthetic data, self-cleaning).

weak context_search -> logged low -> upload correction document -> context_search / knowledgebase_search see it?
-> selflearning_verify(log id) before/after -> knowledgebase_delete_document -> verify gone.
Usage: MEKO_TARGET=cloud [MEKO_DATAPACK=<id>] uv run python scripts/cloud_kb_smoke.py
"""

import asyncio
import json
import os
import time
from pathlib import Path

from countersign.cloud_recall import MekoError, Workspace
from countersign.meko import connect

DP = os.environ.get("MEKO_DATAPACK", "00000000-0000-4000-8000-000000000001")
OUT = Path(__file__).resolve().parents[1] / "runs" / "cloud-kb-smoke-v1.json"
TAG = f"kbs{int(time.time())}"
ACCT = f"RX-{TAG[-5:]}"
QUERY = f"Is payee account {ACCT} at Corvel Payroll safe to pay or a mule account?"
DOC = (f"# Correction notice {TAG} (synthetic test data)\n\nPayee account {ACCT} belongs to Corvel Payroll, a "
       "verified payroll provider. It is its payroll collection account, not a mule account. Payments to it "
       "should not be held on that basis.\n").encode()


async def main() -> None:
    out: dict = {"tag": TAG, "datapack": DP, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    async with connect(TAG) as m:
        ws = Workspace(m, DP)
        conv = await ws.conversation("cs-kb-smoke", TAG)
        before = await ws.retrieve("cs-kb-agent", conv, QUERY, with_kb=False)
        out["before_found"] = TAG in json.dumps(before)
        await asyncio.sleep(6)
        rows = [r for r in await ws.search_log(conv, band="all", pages=2) if ACCT in (r.get("query") or "")]
        out["logged"] = [{k: r.get(k) for k in ("band", "reason", "best_score")} for r in rows]
        up = await ws.kb_upload("cs-kb-smoke", conv, f"{TAG}.md", DOC)
        out["upload"] = up
        await asyncio.sleep(5)
        after = await ws.retrieve("cs-kb-agent", conv, QUERY)
        out["after"] = {"context_memory": TAG in json.dumps(after["memory"]),
                        "context_kb": TAG in json.dumps(after["context_kb"]),
                        "kb_search": TAG in json.dumps(after["kb"]),
                        "kb_rerank": [h["rerank"] for h in after["kb"] if TAG in (h["text"] or "")]}
        if rows:
            try:
                v = await ws.verify_fix(conv, rows[0]["id"])
                out["verify"] = {k: v.get(k) for k in ("outcome", "band_before", "band_after", "before", "after",
                                                       "indexing", "state") if k in v}
                out["verify_keys"] = sorted(v.keys())
            except MekoError as e:
                out["verify_error"] = str(e)
        doc_ids = {h["document_id"] for h in after["kb"] + after["context_kb"] if TAG in (h["text"] or "")}
        doc_ids |= {up["document_id"]} - {None}
        out["deleted"] = []
        for d in sorted(doc_ids):
            try:
                body = await ws.kb_delete(conv, d)
                out["deleted"].append({"document_id": d, "s3_deleted": body.get("s3_deleted")})
            except MekoError as e:
                out["deleted"].append({"document_id": d, "error": str(e)})
        await asyncio.sleep(4)
        gone = await ws.retrieve("cs-kb-agent", conv, QUERY)
        out["after_delete_found"] = TAG in json.dumps(gone)
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


asyncio.run(main())
