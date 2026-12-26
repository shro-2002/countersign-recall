"""HUNT benchmark v0 (offline + local Meko). Same incident, same hunt queries, every arm.

Run from countersign/ with the models group (sentence-transformers):
  MEKO_TARGET=local MEKO_BIN=... MEKO_HOME=... HF_HOME=.hf PYTHONPATH=scripts \
  uv run --group models python scripts/hunt_bench.py [--seeds 5] [--no-meko]
Writes countersign/runs/hunt-bench-v0.json and prints a summary table.
Limitation: v0 contamination templates are builder-written (world.py docstring).
"""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from countersign.hunt import evaluate, fuse, hunt_queries, identifier_hunt, keyword_hunt, lineage_hunt, semantic_hunt
from countersign.world import build_incident

OUT = Path(__file__).resolve().parents[1] / "runs" / "hunt-bench-v0.json"
ENTITY_ID = "DFP-BRAVO-12"
ALIAS = "the shared self-service kiosk in the Acme HQ lobby"


def embed_ranker(model: SentenceTransformer, reranker: CrossEncoder | None = None, rerank_top: int = 40):
    def rank(query, memories):
        texts = [m.text for m in memories]
        emb = model.encode(texts, normalize_embeddings=True)
        q = model.encode(query, normalize_embeddings=True)
        order = list(np.argsort(-(emb @ q)))
        if reranker is not None:
            head = order[:rerank_top]
            scores = reranker.predict([(query, texts[i]) for i in head])
            order = [head[i] for i in np.argsort(-scores)] + order[rerank_top:]
        return [memories[i].id for i in order]
    return rank


async def meko_rankings(incident, queries, seed: int) -> list[list[str]]:
    from countersign.meko import connect
    async with connect(f"hunt-v0-{seed}") as m:
        cid = (await m.call("conversation_create", agent_id="recall", title=f"hunt-{seed}"))["body"]["id"]
        dp = (await m.call("datapack_create", name=f"hunt-v0-s{seed}-{time.time_ns()}", conversation_id=cid))["body"]["datapack_id"]
        meko_to_local = {}
        for mem in incident.memories:
            r = await m.call("memory_add", text=mem.text, conversation_id=cid, agent_id=mem.agent_id,
                             datapack_id=dp, metadata={"local_id": mem.id, **mem.metadata})
            meko_to_local[r["body"]["results"][0]["id"]] = mem.id
        rankings = []
        for q in queries:
            r = await m.call("memory_search", query=q, conversation_id=cid, agent_id="recall",
                             datapack_id=dp, limit=len(incident.memories))
            rankings.append([meko_to_local[h["id"]] for h in r["body"].get("results", []) if h["id"] in meko_to_local])
        return rankings


def run(seeds: int, with_meko: bool) -> dict:
    minilm = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="mps")
    bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="mps")
    rerank = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="mps")
    rankers = {"P-basic": embed_ranker(minilm), "P-strong": embed_ranker(bge, rerank)}
    rows = []
    for seed in range(seeds):
        inc = build_incident(seed)
        truth = {m.id for m in inc.memories if m.contaminated}
        kinds = {m.id: m.kind for m in inc.memories}
        queries = hunt_queries(inc, ENTITY_ID, ALIAS)
        lineage = lineage_hunt(inc.memories, inc.wrong_pattern)
        keyword = keyword_hunt(inc.memories, [ENTITY_ID])
        exact_ids = lineage | identifier_hunt(inc.memories, [ENTITY_ID])
        results = {"lineage": evaluate([], truth, lineage), "keyword": evaluate([], truth, keyword),
                   "lineage+keyword": evaluate([], truth, lineage | keyword)}
        ranked = {name: semantic_hunt(r, queries, inc.memories) for name, r in rankers.items()}
        if with_meko:
            ranked["meko-local"] = fuse(asyncio.run(meko_rankings(inc, queries, seed)))
        for name, order in ranked.items():
            results[name] = evaluate(order, truth)
            results[f"lineage+{name}"] = evaluate(order, truth, lineage)
            top = set((list(lineage) + [m for m in order if m not in lineage])[:len(truth)])
            results[f"lineage+{name}"]["missed_kinds"] = sorted(kinds[i] for i in truth - top)
            results[f"hybrid({name})"] = evaluate(order, truth, exact_ids)
            top = set((list(exact_ids) + [m for m in order if m not in exact_ids])[:len(truth)])
            results[f"hybrid({name})"]["missed_kinds"] = sorted(kinds[i] for i in truth - top)
        rows.append({"seed": seed, "n_memories": len(inc.memories), "n_contaminated": len(truth), "arms": results})
    k = f"recall@{rows[0]['n_contaminated']}"
    summary = {arm: {"ap_median": statistics.median(r["arms"][arm]["ap"] for r in rows),
                     "recall_at_truth_median": statistics.median(r["arms"][arm][k] for r in rows)}
               for arm in rows[0]["arms"]}
    return {"seeds": seeds, "queries": hunt_queries(build_incident(0), ENTITY_ID, ALIAS), "summary": summary,
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--no-meko", action="store_true")
    args = parser.parse_args()
    result = run(args.seeds, not args.no_meko)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2))
    print(f"{'arm':28} {'AP (median)':>12} {'recall@|truth|':>15}")
    for arm, s in result["summary"].items():
        print(f"{arm:28} {s['ap_median']:>12} {s['recall_at_truth_median']:>15}")
