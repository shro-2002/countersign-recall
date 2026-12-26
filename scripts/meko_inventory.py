"""Read-only inventory of Countersign data in the shared Meko Cloud default datapack (deletes nothing).

Lists every memory with memory_get_all, groups it by owner agent, marks Countersign's own run prefixes (cs2/cs4/cs5,
csp probe) versus everything else, and reads the datapack description (document and collective-memory counts).
The only write is one conversation (required by memory_get_all). Output (no memory text): the file given, or
runs/meko-inventory.json, the inventory recorded before the 2026-12-24 cleanup.
Usage: MEKO_TARGET=cloud uv run python scripts/meko_inventory.py [output file]
"""

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from countersign.cloud_recall import Workspace
from countersign.meko import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "meko-inventory.json"
DP = "00000000-0000-4000-8000-000000000001"  # meko_default_datapack (only datapack: #589)
DESCRIBE_FIELDS = ("datapack_id", "datapack_name", "grant", "memory_count", "knowledge_count", "learnings_count",
                   "collective_memory_count", "knowledge_chunk_count", "knowledge_base_file_count", "shared_knowledge_count")
OURS = ("cs-", "cs2-", "cs3-", "cs4-", "cs4b-", "cs5-", "cs6-", "csp", "countersign")  # countersign = SYSTEM_AGENT
PAGE = 100


async def list_memories(ws: Workspace, conv: str) -> list[dict]:
    rows, page = [], 1
    while True:
        listing = await ws.call("memory_get_all", conversation_id=conv, page_size=PAGE, page=page)
        batch = listing.get("results") or listing.get("memories") or []
        rows += batch
        if len(batch) < PAGE:
            return rows
        page += 1


async def main(path: Path) -> None:
    async with connect("cs-inventory") as m:
        ws = Workspace(m, DP)
        conv = await ws.conversation("cs-inventory", "read-only inventory")
        rows = await list_memories(ws, conv)
        desc = await ws.call("datapack_describe", conversation_id=conv, include_status=True)
    owners = Counter(r.get("agent_id") or "(none)" for r in rows)
    out = {"datapack": DP, "memories_total": len(rows),
           "countersign_owned": {a: n for a, n in sorted(owners.items()) if a.startswith(OURS)},
           "other_owners": {a: n for a, n in sorted(owners.items()) if not a.startswith(OURS)},
           "datapack_describe": {k: desc.get(k) for k in DESCRIBE_FIELDS},  # allowlist: no personal data or credentials
           "inventory_conversation": conv}
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "datapack_describe"}, indent=1))
    print("describe:", out["datapack_describe"])


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
