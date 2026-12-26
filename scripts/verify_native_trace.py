"""One check that Meko Cloud stores Countersign's native `reasoning` and returns it (no model calls).

Default: prints the exact message it would send and stops. Nothing is sent without --run (owner authorization) and
nothing is deleted without --rollback <conversation id>.
Usage: uv run python scripts/verify_native_trace.py [--run | --rollback <conversation id>]
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from countersign.cloud_recall import MekoError, Workspace  # noqa: E402
from countersign.meko import connect  # noqa: E402
from countersign.recall_stages import rationale  # noqa: E402

AGENT = "cs-trace-check"
PAGE = 100
CASE = "Countersign trace check, synthetic. No customer, device or payment is involved."
EVIDENCE = {"SYNTHETIC-NOTE-1": "Synthetic statement: the trace check needs no real evidence."}
DECISION = {"verdict": "ALLOW", "answered": True, "reply": "ALLOW\nItem 1 says the trace check needs no real evidence.",
            "memory_ids": list(EVIDENCE), "knowledge_ids": []}
METADATA = {"synthetic": True, "decision": DECISION["verdict"], "evidence": EVIDENCE}


async def run(ws: Workspace) -> dict:
    """Three calls: create the conversation, add one turn with reasoning, read it back."""
    conv = await ws.conversation(AGENT, "native reasoning check", {"synthetic": True})
    print(f"conversation {conv}: undo with --rollback {conv}")  # first, so an interrupted check can be undone
    await ws.trace(AGENT, conv, CASE, DECISION["reply"], METADATA, reasoning=rationale(DECISION))
    body = await ws.call("conversation_get", conversation_id=conv, agent_id=AGENT, include_messages=True, limit=5)
    stored = [m.get("reasoning") for m in body.get("messages") or []]
    return {"conversation_id": conv, "stored_reasoning": stored, "match": stored == [rationale(DECISION)]}


async def own_memories(ws: Workspace, conv: str) -> list[dict]:
    mine, page, rows = [], 1, [None] * PAGE
    while len(rows) == PAGE:
        listing = await ws.call("memory_get_all", conversation_id=conv, page_size=PAGE, page=page)
        rows = listing.get("results") or listing.get("memories") or []
        mine += [r for r in rows if r.get("agent_id") == AGENT]
        page += 1
    return mine


async def rollback(ws: Workspace, conv: str) -> dict:
    """Delete memories Meko extracted for this check's own agent id, then the conversation; then look again."""
    mine = await own_memories(ws, conv)
    for memory in mine:
        await ws.purge(AGENT, conv, memory["id"])
    left = await own_memories(ws, conv)
    await ws.call("conversation_delete", conversation_id=conv, agent_id=AGENT)
    try:
        await ws.call("conversation_get", conversation_id=conv, agent_id=AGENT)
        lookup = "still readable"
    except MekoError as e:
        lookup = e.code
    return {"conversation": conv, "extracted_memories": [m.get("memory") for m in mine], "memories_left": len(left),
            "conversation_lookup_after_delete": lookup, "match": not left and lookup == "not_found"}


async def main(args: list[str]) -> int:
    if args not in (["--run"], ["--rollback", args[-1] if args else ""]):
        print("DRY RUN, nothing sent. conversation_add_message would carry:")
        print(json.dumps({"agent_id": AGENT, "input": CASE, "output": DECISION["reply"],
                          "metadata": METADATA, "reasoning": rationale(DECISION)}, indent=1))
        return 0
    from cloud_recall_v1 import DP  # the demo datapack
    async with connect(AGENT) as m:
        ws = Workspace(m, DP)
        out = await (run(ws) if args[0] == "--run" else rollback(ws, args[1]))
    print(json.dumps(out, indent=1))
    return 0 if out.get("match", True) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
