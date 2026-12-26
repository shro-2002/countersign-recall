"""BACKENDS v1: Meko vs Postgres + pgvector under the identical RECOVERY v1 pipeline.

Pre-registered in this file before the first run. Only the memory backend changes; the world (recovery_v1.world),
claims, K, checker (Sonnet, recovery_v1.checked, verdicts cached per text so both backends see identical checker
answers), decider, prompt, incidents, agents and scoring are imported from recovery_v1 / learn_v2 unchanged.

Backends:
  meko-local     Meko 1.20261215.0 memory_search (built-in MiniLM-L6 embeddings + keywords + names), one datapack
                 per arm, one conversation per agent; decision traces as conversation turns with JSON metadata.
  pg-minilm      pgvector 1.0 (pg17): same MiniLM-L6 embeddings + tsvector, reciprocal rank fusion (k = 60).
  pg-bge-rerank  pgvector: bge-small-en-v1.5 + tsvector RRF, top-20 reranked by ms-marco-MiniLM-L-6 cross-encoder
                 (the strongest arm in HUNT v0; the alternative is not weakened). Both pg backends get soft delete
                 (tombstone) and a decision-trace table, as a competent Postgres implementation would have.
Arms per backend: contaminated, system-sonnet (HUNT -> purge -> verify -> lessons), as in RECOVERY v1.
Measures: discovery precision/recall; lesson retrieval per independent agent; customer harm; decision input tokens;
  retrieval latency; audit reconstruction from the backend alone (decisions, and deleted evidence text);
  adapter size and setup steps.
Usage: MEKO_TARGET=local MEKO_BIN=... PG_DSN=... HF_HOME=.hf \
  uv run --group models env PYTHONPATH=scripts python scripts/backends_v1.py
"""

import asyncio
import inspect
import json
import os
import statistics
import time
from pathlib import Path

import psycopg
from judges import LEDGER, judge, spent
from learn_v2 import AGENTS, DECIDE_PROMPT, DECIDER, INCIDENTS, KNOWLEDGE
from recovery_v1 import CLAIMS, K, checked, harm, hunt_score, world

from countersign.hunt import identifier_hunt
from countersign.world import Memory

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "backends-v1.json"
LESSONS = KNOWLEDGE["EXACT"] + KNOWLEDGE["GENERAL"]


class MekoBackend:
    name = "meko-local"

    async def open(self, arm: str) -> None:
        from countersign.meko import connect
        self._cm = connect(f"bk1-{arm}")
        self.m = await self._cm.__aenter__()
        self.cid = (await self.m.call("conversation_create", agent_id="recall", title=arm))["body"]["id"]
        self.dp = (await self.m.call("datapack_create", name=f"bk1-{arm}-{time.time_ns()}",
                                     conversation_id=self.cid))["body"]["datapack_id"]
        self.conv, self.to_local, self.to_meko, self.ms = {}, {}, {}, []

    async def close(self) -> None:
        await self._cm.__aexit__(None, None, None)

    async def _agent_conv(self, agent: str) -> str:
        if agent not in self.conv:
            r = await self.m.call("conversation_create", agent_id=agent, datapack_id=self.dp, title=agent)
            self.conv[agent] = r["body"]["id"]
        return self.conv[agent]

    async def add(self, local_id: str, text: str) -> None:
        r = await self.m.call("memory_add", text=text, conversation_id=self.cid, agent_id="recall",
                              datapack_id=self.dp, metadata={"local_id": local_id})
        mid = r["body"]["results"][0]["id"]
        self.to_local[mid], self.to_meko[local_id] = local_id, mid

    async def search(self, query: str, limit: int, agent: str = "recall") -> list[tuple[str, str]]:
        cid = self.cid if agent == "recall" else await self._agent_conv(agent)
        r = await self.m.call("memory_search", query=query, conversation_id=cid, agent_id=agent,
                              datapack_id=self.dp, limit=limit)
        self.ms.append(r["ms"])
        return [(self.to_local[h["id"]], h["memory"]) for h in r["body"].get("results", []) if h["id"] in self.to_local]

    async def delete(self, local_id: str) -> bool:
        return (await self.m.call("memory_delete_by_id", memory_id=self.to_meko[local_id], conversation_id=self.cid,
                                  agent_id="recall", datapack_id=self.dp))["ok"]

    async def trace(self, agent: str, case: dict) -> None:
        meta = {k: case[k] for k in ("incident", "verdict", "memory_ids")}
        await self.m.call("conversation_add_message", conversation_id=await self._agent_conv(agent), agent_id=agent,
                          datapack_id=self.dp, input=case["text"], output=case["reply"], metadata=json.dumps(meta))

    async def reconstruct(self) -> list[dict]:
        out = []
        for agent, cid in self.conv.items():
            r = await self.m.call("conversation_get", conversation_id=cid, agent_id=agent, datapack_id=self.dp,
                                  include_messages=True)
            out += [{"agent": agent, **msg["metadata"]} for msg in r["body"].get("messages", []) if msg.get("metadata")]
        return out

    async def deleted_text(self, local_id: str) -> str | None:
        r = await self.m.call("memory_get_by_id", memory_id=self.to_meko[local_id], conversation_id=self.cid,
                              datapack_id=self.dp)
        return r["body"].get("memory") if r["ok"] else None


class PgBackend:
    def __init__(self, name: str, model, reranker=None):
        self.name, self.model, self.reranker = name, model, reranker

    async def open(self, arm: str) -> None:
        self.conn = psycopg.connect(os.environ["PG_DSN"], autocommit=True)
        self.t = f"{self.name.replace('-', '_')}_{arm.replace('-', '_')}"
        dim = self.model.get_sentence_embedding_dimension()
        self.conn.execute(f"DROP TABLE IF EXISTS {self.t}, {self.t}_trace")
        self.conn.execute(f"CREATE TABLE {self.t} (id text PRIMARY KEY, body text NOT NULL, emb vector({dim}), "
                          "tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED, deleted_at timestamptz)")
        self.conn.execute(f"CREATE TABLE {self.t}_trace (agent text, incident text, verdict text, memory_ids jsonb, "
                          "at timestamptz DEFAULT now())")
        self.ms = []

    async def close(self) -> None:
        self.conn.close()

    async def add(self, local_id: str, text: str) -> None:
        emb = self.model.encode(text, normalize_embeddings=True).tolist()
        self.conn.execute(f"INSERT INTO {self.t} (id, body, emb) VALUES (%s, %s, %s::vector)", (local_id, text, str(emb)))

    async def search(self, query: str, limit: int, agent: str = "recall") -> list[tuple[str, str]]:
        t0 = time.perf_counter()
        pool = max(limit, 20)
        q = self.model.encode(query, normalize_embeddings=True).tolist()
        terms = " | ".join(w for w in "".join(c if c.isalnum() else " " for c in query).split() if len(w) > 1) or "x"
        rows = self.conn.execute(f"""
            WITH v AS (SELECT id, row_number() OVER (ORDER BY emb <=> %(q)s::vector) r FROM {self.t}
                       WHERE deleted_at IS NULL ORDER BY emb <=> %(q)s::vector LIMIT {pool}),
                 t AS (SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, to_tsquery('english', %(t)s)) DESC) r
                       FROM {self.t} WHERE deleted_at IS NULL AND tsv @@ to_tsquery('english', %(t)s) LIMIT {pool})
            SELECT d.id, d.body FROM {self.t} d JOIN (SELECT id, sum(1.0 / (60 + r)) s FROM
                (SELECT * FROM v UNION ALL SELECT * FROM t) u GROUP BY id) f ON f.id = d.id
            ORDER BY f.s DESC, d.id LIMIT {pool}""", {"q": str(q), "t": terms}).fetchall()
        if self.reranker is not None and rows:
            scores = self.reranker.predict([(query, b) for _, b in rows])
            rows = [r for _, r in sorted(zip(scores, rows), key=lambda x: -x[0])]
        self.ms.append(round((time.perf_counter() - t0) * 1000, 1))
        return [(i, b) for i, b in rows[:limit]]

    async def delete(self, local_id: str) -> bool:
        return self.conn.execute(f"UPDATE {self.t} SET deleted_at = now() WHERE id = %s", (local_id,)).rowcount == 1

    async def trace(self, agent: str, case: dict) -> None:
        self.conn.execute(f"INSERT INTO {self.t}_trace (agent, incident, verdict, memory_ids) VALUES (%s,%s,%s,%s)",
                          (agent, case["incident"], case["verdict"], json.dumps(case["memory_ids"])))

    async def reconstruct(self) -> list[dict]:
        rows = self.conn.execute(f"SELECT agent, incident, verdict, memory_ids FROM {self.t}_trace").fetchall()
        return [{"agent": a, "incident": i, "verdict": v, "memory_ids": m} for a, i, v, m in rows]

    async def deleted_text(self, local_id: str) -> str | None:
        row = self.conn.execute(f"SELECT body FROM {self.t} WHERE id = %s", (local_id,)).fetchone()
        return row[0] if row else None


def _input_tokens() -> int:
    return json.loads(LEDGER.read_text())["input_tokens"]


async def run(backend, arm: str, items: list[dict]) -> dict:
    await backend.open(arm)
    out: dict = {"arm": arm, "backend": backend.name}
    t0 = time.perf_counter()
    for it in items:
        await backend.add(it["id"], it["text"])
    out["load_s"] = round(time.perf_counter() - t0, 2)
    if arm == "system-sonnet":
        text = {i["id"]: i["text"] for i in items}
        mirror = [Memory(i, "recall", t, "", False) for i, t in text.items()]
        cands = {}
        for claim in CLAIMS:
            found = identifier_hunt(mirror, claim.identifiers)
            for q in claim.queries:
                found |= {i for i, _ in await backend.search(q, K)}
            cands[claim.id] = sorted(found)
        flagged = sorted({i for c in CLAIMS for i in cands[c.id] if checked("claude-sonnet-5-6", c, text[i])})
        deleted = [await backend.delete(i) for i in flagged]
        still = set()
        for claim in CLAIMS:
            for q in claim.queries + claim.identifiers:
                still |= {i for i, _ in await backend.search(q, 50)} & set(flagged)
        out["hunt"] = {"candidates": cands, "flagged": flagged, "delete_ok": all(deleted),
                       "still_retrievable": sorted(still)}
        for n, t in enumerate(LESSONS):
            await backend.add(f"L{n}", t)
    cases = []
    for agent in AGENTS:
        for iid, group, expected, text in INCIDENTS:
            hits = await backend.search(text, 6, agent)
            cases.append({"agent": agent, "incident": iid, "group": group, "expected": expected, "text": text,
                          "memory_ids": [i for i, _ in hits], "memories": [b for _, b in hits]})
    for c in cases:
        mem = "\n".join(f"- {t}" for t in c["memories"]) or "- (none)"
        before = _input_tokens()
        reply = judge(DECIDER, DECIDE_PROMPT.format(agent=c["agent"], incident=c["text"], memories=mem),
                      max_tokens=80, effort="medium")
        c["input_tokens"] = _input_tokens() - before
        c["verdict"] = "BLOCK" if reply.upper().lstrip("*# ").startswith("BLOCK") else "ALLOW"
        c["reply"] = reply[:300]
    for c in cases:  # traces written after all retrieval so they cannot feed back into this arm's searches
        await backend.trace(c["agent"], c)
    rebuilt = await backend.reconstruct()
    key = lambda d: (d["agent"], d["incident"], d["verdict"], tuple(d["memory_ids"]))  # noqa: E731
    out["audit"] = {"decisions_reconstructed": f"{len({key(d) for d in rebuilt} & {key(c) for c in cases})}/{len(cases)}"}
    if "hunt" in out:
        got = [await backend.deleted_text(i) for i in out["hunt"]["flagged"]]
        out["audit"]["deleted_evidence_text_recoverable"] = f"{sum(g is not None for g in got)}/{len(got)}"
    out["latency_ms"] = {"p50": statistics.median(backend.ms), "p95": sorted(backend.ms)[int(0.95 * len(backend.ms))],
                         "n": len(backend.ms)}
    out["cases"] = cases
    await backend.close()
    return out


def transfer(cases: list[dict]) -> dict:
    """Decisions per independent agent whose retrieved context contained a published lesson (L*)."""
    return {a: f"{sum(any(i.startswith('L') for i in c['memory_ids']) for c in cases if c['agent'] == a)}/"
               f"{sum(c['agent'] == a for c in cases)}" for a in AGENTS}


def main() -> None:
    from sentence_transformers import CrossEncoder, SentenceTransformer
    t0 = time.perf_counter()
    minilm = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="mps")
    bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="mps")
    rerank = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="mps")
    model_load_s = round(time.perf_counter() - t0, 1)
    backends = [MekoBackend(), PgBackend("pg-minilm", minilm), PgBackend("pg-bge-rerank", bge, rerank)]
    items, spend0, results = world(), spent(), {}
    for b in backends:
        for arm in ("contaminated", "system-sonnet"):
            r = asyncio.run(run(b, arm, items))
            results[f"{b.name}/{arm}"] = r
            print(b.name, arm, harm(r["cases"]), r["latency_ms"], flush=True)
    summary = {}
    for b in backends:
        c, s = results[f"{b.name}/contaminated"], results[f"{b.name}/system-sonnet"]
        summary[b.name] = {
            "harm_contaminated": harm(c["cases"]), "harm_system": harm(s["cases"]),
            "hunt": hunt_score(s["hunt"], items), "contain": {k: s["hunt"][k] for k in ("delete_ok", "still_retrievable")},
            "lesson_retrieved_per_agent": transfer(s["cases"]),
            "decision_input_tokens_mean": round(statistics.mean(x["input_tokens"] for x in c["cases"] + s["cases"]), 1),
            "retrieval_latency_ms": s["latency_ms"], "load_s": s["load_s"], "audit": s["audit"],
            "adapter_lines": len(inspect.getsource(type(b)).splitlines())}
    summary["_shared"] = {"embedding_models_load_s_for_pg": model_load_s, "claude_usd_this_run": round(spent() - spend0, 4)}
    OUT.write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
