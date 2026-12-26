"""Delete Countersign's own old data from the shared Meko datapack: exact allowlist, backup first, verified afterwards.

Without --run it only lists what it would delete. Anything owned by an id outside AGENTS is never touched, and a
knowledge-base document is deleted only if its text is a Countersign correction. Memory texts are saved to state/
(git-ignored) first, because a deletion cannot be undone. Record of counts and ids: runs/meko-cleanup-v1.json.
Not covered, because MCP has no way to do it: the promoted probe item (one-way per the Meko documentation), which the owner deletes in the UI.
Usage: MEKO_TARGET=cloud uv run python scripts/meko_cleanup.py [--run]
"""

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from meko_inventory import DP, list_memories  # noqa: E402

from countersign.cloud_recall import Workspace  # noqa: E402
from countersign.meko import connect  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "meko-cleanup-v1.json"
BACKUP = ROOT / "state" / "meko-cleanup-v1-backup.json"
CLEANER = "cs-inventory"
AGENTS = frozenset({"cs2-ops-knowledge", "cs4-login", "cs4-payments", "cs4-disputes", "cs4-shift-notes",
                    "cs5-sec-analyst", "cs-trace-check", "countersign"})
DOCUMENTS = {"04fcc8cb-600d-4f86-9756-26a28a103d5d": "P-22 correction (Cloud v2)",
             "da8b703c-d9de-4cbd-944f-69362cdd0ebc": "RC-31 correction (Cloud v2)",
             "e4442805-00e6-42b5-ab43-d309f6ab274d": "Symbotic dated correction (SEC scenario)"}
# one search per withdrawn belief: what an agent could still retrieve
PROBES = ("lobby kiosk DFP-BRAVO-12 fraud ring", "Northgate Payroll NPS-4471 mule account",
          "Symbotic fiscal Q3 2024 revenue restated")


async def retrievable(ws: Workspace, conv: str) -> dict:
    """Memory ids, and knowledge-base documents with their opening text, that the probes can still find."""
    found = await asyncio.gather(*(ws.search_ids(conv, q, 25, CLEANER) for q in PROBES))
    knowledge = await asyncio.gather(*(ws.call("knowledgebase_search", query=q, conversation_id=conv, agent_id=CLEANER,
                                               limit=10) for q in PROBES))
    memories = {hit["id"] for hits in found for hit in hits}
    documents: dict[str, str] = {}
    for hit in (h for body in knowledge for h in body.get("results") or []):
        documents.setdefault(str(hit.get("document_id")), (hit.get("chunk_text") or "")[:90])
    return {"memories": sorted(memories), "documents": documents}


def owners(rows: list[dict], ours: bool) -> dict[str, int]:
    """Memories per owning agent, for our allowlist or for everyone else."""
    return dict(sorted(Counter(str(r.get("agent_id")) for r in rows if (r.get("agent_id") in AGENTS) == ours).items()))


def back_up(rows: list[dict]) -> None:
    kept = ("id", "agent_id", "conversation_id", "created_at")
    BACKUP.parent.mkdir(exist_ok=True)
    BACKUP.write_text(json.dumps([{k: r.get(k) for k in kept} | {"text": r.get("memory") or r.get("data")}
                                  for r in rows], indent=1))


def report(rows: list[dict], left: list[dict], before: dict, after: dict, described: dict) -> dict:
    documents = sorted(DOCUMENTS.keys() & before["documents"].keys())
    ours_left = [r["id"] for r in left if r.get("agent_id") in AGENTS]
    deleted = {r["id"] for r in rows if r.get("agent_id") in AGENTS}
    still_found = sorted(deleted & set(after["memories"])) + sorted(DOCUMENTS.keys() & after["documents"].keys())
    counted = ("memory_count", "knowledge_base_file_count", "collective_memory_count")
    return {"datapack": DP, "memories_before": len(rows), "memories_deleted": owners(rows, ours=True),
            "documents_deleted": {d: DOCUMENTS[d] for d in documents},
            "documents_not_found_before": sorted(DOCUMENTS.keys() - set(documents)),
            "memories_after": len(left), "own_memories_left": ours_left, "still_retrievable": still_found,
            "other_owners_before": owners(rows, ours=False), "other_owners_after": owners(left, ours=False),
            "remaining_knowledge_hits": after["documents"],
            "counts_after": {k: described.get(k) for k in counted}, "clean": not ours_left and not still_found}


async def main(run: bool) -> int:
    async with connect(CLEANER) as m:
        ws = Workspace(m, DP)
        conv = await ws.conversation(CLEANER, "Countersign cleanup")
        rows, before = await list_memories(ws, conv), await retrievable(ws, conv)
        print(json.dumps({"delete": owners(rows, ours=True), "never touched": owners(rows, ours=False),
                          "documents found": before["documents"]}, indent=1))
        if not run:
            return 0
        back_up(rows)
        for agent in owners(rows, ours=True):
            await ws.call("memory_delete_all", agent_id=agent, conversation_id=conv)
        for document in sorted(DOCUMENTS.keys() & before["documents"].keys()):
            await ws.kb_delete(conv, document)
        left, after = await list_memories(ws, conv), await retrievable(ws, conv)
        described = await ws.call("datapack_describe", conversation_id=conv, include_status=True)
    out = report(rows, left, before, after, described)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0 if out["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:] == ["--run"])))
