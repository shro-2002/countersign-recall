"""Countersign recall operations on one Meko datapack (Cloud or local).

Product code used by the recall pipelines:
- decision traces as conversation turns, agent retrieval through context_search (+ knowledgebase_search),
- scoped purge verified by retrieval,
- the reversible correction path: a reviewed correction uploaded to the knowledge base (deletable), as opposed to
  memory_promote, which Meko documents as one-way over MCP and which therefore needs explicit human approval,
- self-learning: read the search log, replay weak searches with selflearning_verify,
- recall certificates, reports and checkpoints stored as artifacts and read back.
Every call either returns its body or raises MekoError: an error is never treated as an empty result.
"""

import asyncio
import base64
import hashlib
import json
from dataclasses import dataclass

import httpx


MESSAGES_PAGE = 200


class MekoError(RuntimeError):
    """A Meko call failed; carries only the tool name and an error code (`.code`)."""

    def __init__(self, message: str, code: str = "tool_error") -> None:
        super().__init__(message)
        self.code = code


def _code(body: object) -> str:
    err = body.get("error") if isinstance(body, dict) else None
    return err if isinstance(err, str) and err.replace("_", "").isalnum() else "tool_error"


@dataclass
class Workspace:
    m: object  # countersign.meko.Meko
    datapack_id: str

    async def call(self, tool: str, **args) -> dict:
        r = await self.m.call(tool, datapack_id=self.datapack_id, **args)
        if not r["ok"] or not isinstance(r["body"], dict):
            raise MekoError(f"{tool}: {_code(r['body'])}", _code(r["body"]))
        return r["body"]

    async def conversation(self, agent: str, title: str, metadata: dict | None = None) -> str:
        args = {"agent_id": agent, "title": title}
        if metadata:
            args["metadata"] = json.dumps(metadata)
        return (await self.call("conversation_create", **args))["id"]

    async def remember(self, agent: str, conv: str, text: str, metadata: dict) -> list[dict]:
        """memory_add; returns the stored rows (Meko may rewrite or merge the text: keep what it stored)."""
        body = await self.call("memory_add", text=text, agent_id=agent, conversation_id=conv,
                               metadata=json.dumps(metadata))
        return [{"id": r["id"], "memory": r.get("memory"), "event": r.get("event")} for r in body.get("results", [])]

    async def retrieve(self, agent: str, conv: str, query: str, limit: int = 6, with_kb: bool = True) -> dict:
        """What an agent sees: context_search buckets, plus knowledgebase_search hits (logged separately)."""
        ctx = await self.call("context_search", query=query, agent_id=agent, conversation_id=conv, limit=limit)
        res = ctx.get("results") or {}
        out = {"memory": [{"id": h.get("id"), "text": h.get("memory"), "score": h.get("score"),
                           "agent_id": h.get("agent_id")}
                          for h in res.get("memory") or []],
               "context_kb": [{"document_id": h.get("document_id"), "text": h.get("chunk_text") or h.get("text")}
                              for h in res.get("knowledge_base") or []]}
        out["kb"] = []
        if with_kb:
            kb = await self.call("knowledgebase_search", query=query, agent_id=agent, conversation_id=conv, limit=3)
            out["kb"] = [{"document_id": h.get("document_id"), "text": h.get("chunk_text"),
                          "rerank": h.get("rerank_score")} for h in kb.get("results") or []]
        return out

    async def search_ids(self, conv: str, query: str, limit: int, agent: str, run_id: str | None = None) -> list[dict]:
        args = {"query": query, "conversation_id": conv, "agent_id": agent, "limit": limit}
        if run_id:
            args["run_id"] = run_id
        body = await self.call("memory_search", **args)
        return [{"id": h["id"], "text": h.get("memory")} for h in body.get("results", [])]

    async def messages(self, agent: str, conv: str) -> list[dict]:
        """Every turn of a conversation. Meko returns one page at a time and says how many turns there are."""
        out: list[dict] = []
        while True:
            page = await self.call("conversation_get", conversation_id=conv, agent_id=agent, include_messages=True, limit=MESSAGES_PAGE, offset=len(out))
            batch = page.get("messages") or []
            out += batch
            if not batch or (len(batch) < MESSAGES_PAGE and len(out) >= (page.get("message_count") or 0)):
                return out

    async def trace(self, agent: str, conv: str, incident: str, decision: str, metadata: dict,
                    reasoning: str | None = None, plan: list[str] | None = None, seed: str | None = None) -> None:
        """One decision as a conversation turn. reasoning: Meko's native field behind its decision-trace cards; optional.
        plan: the steps taken, one line each (native too). seed: Meko stores a turn with the same seed only once.
        Meko extracts memories from `incident` (the turn's input), so it must never state a withdrawn belief."""
        native = {k: v for k, v in (("reasoning", reasoning), ("plan", plan), ("seed", seed)) if v}
        await self.call("conversation_add_message", conversation_id=conv, agent_id=agent, input=incident,
                        output=decision, metadata=json.dumps(metadata), **native)

    async def purge(self, agent: str, conv: str, memory_id: str) -> None:
        await self.call("memory_delete_by_id", memory_id=memory_id, agent_id=agent, conversation_id=conv)

    async def kb_upload(self, agent: str, conv: str, filename: str, content: bytes, wait_s: int = 180) -> dict:
        """Upload a correction document (presigned S3 POST), wait for indexing; returns status incl. document_key."""
        up = await self.call("knowledgebase_upload_document", agent_id=agent, conversation_id=conv,
                             filename=filename, size=len(content), content_hash=hashlib.sha256(content).hexdigest(),
                             content_head_base64=base64.b64encode(content[:3072]).decode())
        key = up.get("document_key") or up.get("key")
        if up.get("already_uploaded") not in (True, "True", "true"):
            r = httpx.post(up["url"], data=up.get("fields") or {}, files={"file": (filename, content)}, timeout=60)
            if r.status_code >= 300:
                raise MekoError(f"kb presigned upload: HTTP {r.status_code}")
        status: dict = {}
        for _ in range(max(1, wait_s // 5)):
            status = await self.call("knowledgebase_document_status", document_key=key, agent_id=agent,
                                     conversation_id=conv)
            state = str(status.get("status") or status.get("state") or "").lower()
            if state in ("completed", "failed", "abandoned", "oversized"):
                break
            await asyncio.sleep(5)
        return {"document_key": key, "status": status.get("status") or status.get("state"),
                "document_id": status.get("document_id")}

    async def kb_delete(self, conv: str, document_id: str) -> dict:
        return await self.call("knowledgebase_delete_document", document_id=document_id, conversation_id=conv)

    async def search_log(self, conv: str, band: str = "low", pages: int = 5) -> list[dict]:
        rows: list[dict] = []
        for page in range(1, pages + 1):
            body = await self.call("selflearning_query_log", conversation_id=conv, band=band, page=page)
            rows += body.get("rows", [])
            if not body.get("has_more"):
                break
        return rows

    async def verify_fix(self, conv: str, log_id: str) -> dict:
        """selflearning_verify replays a logged weak search; 10 replays/min/user/datapack."""
        return await self.call("selflearning_verify", log_id=log_id, conversation_id=conv)

    async def store_artifact(self, agent: str, conv: str, filename: str, content: bytes,
                             content_type: str = "application/json") -> str:
        body = await self.call("artifact_put", filename=filename, content_type=content_type,
                               content_base64=base64.b64encode(content).decode(), agent_id=agent,
                               conversation_id=conv)
        return body["content_hash"]

    async def read_artifact(self, conv: str, content_hash: str) -> bytes:
        """The stored bytes, checked against the hash they were asked for."""
        body = await self.call("artifact_get", content_hash=content_hash, conversation_id=conv)
        content = base64.b64decode(body.get("content_base64") or "")
        if hashlib.sha256(content).hexdigest() != content_hash:
            raise MekoError("artifact_get: the content does not match its hash", "hash_mismatch")
        return content

    async def promote(self, agent: str, conv: str, memory_id: str) -> None:
        """One-way over MCP: the memory leaves private memory and becomes collective knowledge."""
        await self.call("memory_promote", memory_ids=[memory_id], agent_id=agent, conversation_id=conv)


def certificate(run: dict) -> bytes:
    """Recall effectiveness certificate: canonical JSON of outcomes, unresolved items and the audit head."""
    return json.dumps(run, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
