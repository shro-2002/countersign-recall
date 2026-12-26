"""The smallest live check of the two faults that the first real run on Meko showed. No model is asked.

1. Is our published notice recognised in Meko, and an altered copy of it not?
2. Are notes of other teams that have nothing to do with the incident left out of its report?
It uploads two short documents, searches for each twice (to check it and to delete it), lists the memories without changing any, and
deletes both documents and its conversation. Whatever it cannot delete, it names.
Usage: MEKO_TARGET=cloud MEKO_DATAPACK_ID=... uv run python scripts/live_notice_check.py --live
"""

import asyncio
import json
import os
import secrets
import sys
from collections.abc import Callable
from pathlib import Path

from skill_recovery import spec

from countersign.cloud_recall import MekoError, Workspace
from countersign.meko import connect
from countersign.recall_stages import claim_spec, foreign_mentions, not_returned, published_document

ROOT = Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT / "data" / "skill-recovery" / "case.json").read_text())
AGENT, PAGE_SIZE = "countersign-live-check", 100
ALTERED = ("2026-04-08", "2026-04-09")  # one digit, in every sentence that gives the date


def new_title() -> str:
    return f"Countersign live check {secrets.token_hex(8)}"


async def chunks_of(ws: Workspace, conversation: str, title: str) -> list[dict]:
    hits = (await ws.call("knowledgebase_search", query=title, agent_id=AGENT, conversation_id=conversation, limit=10)).get("results") or []
    return [h for h in hits if title in (h.get("chunk_text") or "").split("\n", 1)[0]]


async def recognised(ws: Workspace, conversation: str, title: str, published: str) -> tuple[str | None, dict, int]:
    """Publish a text, then look for the approved notice: its id, what did not come back, and how many parts came back."""
    await ws.kb_upload(AGENT, conversation, f"{title}.md", f"# {title}\n{published}".encode())
    chunks, approved = await chunks_of(ws, conversation, title), f"# {title}\n{CASE['notice']}"
    return published_document(chunks, title, approved), not_returned(approved, [h["chunk_text"] for h in chunks]), len(chunks)


async def remove(ws: Workspace, conversation: str, titles: list[str]) -> None:
    """Delete what was uploaded, each on its own, and name whatever may still be there: one failure must not hide another."""
    for title in titles:
        try:
            documents = {h["document_id"] for h in await chunks_of(ws, conversation, title)}
            if not documents:
                raise MekoError("not found by its title")
            for document in documents:
                await ws.kb_delete(conversation, document)
        except Exception as error:  # noqa: BLE001 - reported, and the next one is still tried
            print(f"Still in Meko, please delete: {title} ({error})", file=sys.stderr)
    try:
        await ws.call("conversation_delete", conversation_id=conversation, agent_id=AGENT)
    except Exception as error:  # noqa: BLE001
        print(f"Still in Meko, please delete: conversation {conversation} ({error})", file=sys.stderr)


async def all_memories(ws: Workspace, conversation: str) -> list[dict]:
    rows, page = [], 1
    while True:
        batch = (await ws.call("memory_get_all", conversation_id=conversation, page_size=PAGE_SIZE, page=page)).get("results") or []
        rows += batch
        if len(batch) < PAGE_SIZE:
            return rows
        page += 1


async def check(connect_to_meko: Callable, datapack: str) -> dict:
    async with connect_to_meko("live-notice-check") as meko:
        ws = Workspace(meko, datapack)
        conversation = await ws.conversation(AGENT, "live notice check")
        titles = []  # noted before each upload, so that a failure in the middle leaves nothing unnamed
        try:
            titles.append(new_title())
            found, missing, _ = await recognised(ws, conversation, titles[-1], CASE["notice"])
            titles.append(new_title())
            altered, _, altered_parts = await recognised(ws, conversation, titles[-1], CASE["notice"].replace(*ALTERED))
            rows = await all_memories(ws, conversation)
        finally:
            await remove(ws, conversation, titles)
    others = [r for r in rows if not str(r.get("agent_id") or "").startswith("skillfiles-")]
    reported = foreign_mentions(others, claim_spec(spec(CASE["incident"], datapack)))
    return {"notice_recognised": found is not None, "altered_notice_refused": altered is None and altered_parts > 0,
            "not_returned": {kind: len(items) for kind, items in missing.items()},
            "memories_of_others": len(others), "of_those_reported": reported}


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit(__doc__)
    result = asyncio.run(check(connect, os.environ["MEKO_DATAPACK_ID"]))
    print(json.dumps(result, indent=1))
    raise SystemExit(0 if result["notice_recognised"] and result["altered_notice_refused"] and not result["of_those_reported"] else 1)
