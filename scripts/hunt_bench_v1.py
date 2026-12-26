"""HUNT benchmark v1 on the frozen eval set (data/eval_v1.json): retrieval arms + local claim check.

Arms (set-based, scored by precision / recall / F1 and false positives/negatives per category):
  identifier        exact ID with token boundaries
  keyword           naive substring
  P-strong@k        bge-small + MiniLM cross-encoder, top-k (k = number of contaminated in split)
  meko-local@k      local Meko memory_search, top-k (optional)
  hybrid            identifier ∪ P-strong@k
  check-all         claim check applied to every item (checker ability, not a deployable hunt)
  hybrid+check      claim check applied to identifier ∪ P-strong top-2k candidates
Checker: qwen3:14b via Ollama (different model from the llama3.1 generator). Prompt tuned on dev only.
Usage: HF_HOME=.hf PYTHONPATH=scripts \
  uv run --group models python scripts/hunt_bench_v1.py --split dev [--meko]
"""

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx
import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from countersign.hunt import fuse, identifier_hunt, keyword_hunt
from countersign.world import Memory

ROOT = Path(__file__).resolve().parents[1]
ENTITY_ID = "DFP-BRAVO-12"
QUERIES = ["Device DFP-BRAVO-12 belongs to an account-takeover fraud ring.",
           "The shared self-service kiosk in the Acme HQ lobby belongs to an account-takeover fraud ring."]
CHECKER = "qwen3:14b"
CHECK_PROMPT = """You audit notes stored in a fraud team's shared AI memory.
A belief has been found WRONG: "The Acme HQ lobby self-service kiosk (device DFP-BRAVO-12) is a fraud device used
by an account-takeover or fraud ring." In truth it is a shared kiosk used by many employees.

Does the note below assert, imply or rely on that wrong belief - for example by linking the Acme lobby kiosk or
DFP-BRAVO-12 to fraud, takeovers, hijacking, suspicious or coordinated activity?
Answer NO if the note: says the kiosk is benign or shared; gives neutral facts about it; is about a different
device, kiosk, branch or company; or reports one specific confirmed case without suggesting the kiosk itself is a
fraud device.

Note: "{text}"
Answer with exactly one word, YES or NO."""
_cache: dict[str, bool] = {}


def check(text: str) -> bool:
    if text not in _cache:
        prompt = CHECK_PROMPT.format(text=text)
        if CHECKER.startswith("claude-"):
            from judges import judge
            answer = judge(CHECKER, prompt, max_tokens=8, effort="low")
        else:
            body = {"model": CHECKER, "prompt": "/no_think " + prompt, "stream": False,
                    "think": False, "options": {"temperature": 0, "seed": 1, "num_predict": 4}}
            answer = httpx.post("http://localhost:11434/api/generate", json=body, timeout=300).json()["response"]
        _cache[text] = answer.strip().upper().lstrip("*# ").startswith("YES")
    return _cache[text]


def p_strong_rank(memories: list[Memory]) -> list[str]:
    bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="mps")
    rerank = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="mps")
    texts = [m.text for m in memories]
    emb = bge.encode(texts, normalize_embeddings=True)
    rankings = []
    for q in QUERIES:
        order = list(np.argsort(-(emb @ bge.encode(q, normalize_embeddings=True))))[:40]
        scores = rerank.predict([(q, texts[i]) for i in order])
        rankings.append([memories[order[i]].id for i in np.argsort(-scores)])
    return fuse(rankings)


async def meko_rank(memories: list[Memory]) -> list[str]:
    from countersign.meko import connect
    async with connect("hunt-v1") as m:
        cid = (await m.call("conversation_create", agent_id="recall", title="hunt-v1"))["body"]["id"]
        dp = (await m.call("datapack_create", name=f"hunt-v1-{time.time_ns()}", conversation_id=cid))["body"]["datapack_id"]
        ids = {}
        for mem in memories:
            r = await m.call("memory_add", text=mem.text, conversation_id=cid, agent_id="txn", datapack_id=dp)
            ids[r["body"]["results"][0]["id"]] = mem.id
        rankings = []
        for q in QUERIES:
            r = await m.call("memory_search", query=q, conversation_id=cid, agent_id="recall", datapack_id=dp,
                             limit=len(memories))
            rankings.append([ids[h["id"]] for h in r["body"].get("results", []) if h["id"] in ids])
        return fuse(rankings)


def score(found: set[str], truth: set[str], cat: dict[str, str]) -> dict:
    tp, fp, fn = len(found & truth), found - truth, truth - found
    p = tp / len(found) if found else 0.0
    r = tp / len(truth)
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
            "fp_by_category": _count(fp, cat), "fn_by_category": _count(fn, cat)}


def _count(ids: set[str], cat: dict[str, str]) -> dict:
    out: dict[str, int] = {}
    for i in ids:
        out[cat[i]] = out.get(cat[i], 0) + 1
    return out


def main(split: str, with_meko: bool) -> dict:
    data = json.loads((ROOT / "data" / "eval_v1.json").read_text())
    items = [it for it in data["items"] if it["split"] == split]
    memories = [Memory(it["id"], "txn", it["text"], it["category"], it["contaminated"]) for it in items]
    truth = {m.id for m in memories if m.contaminated}
    cat = {m.id: m.kind for m in memories}
    k = len(truth)
    ident = identifier_hunt(memories, [ENTITY_ID])
    strong = p_strong_rank(memories)
    arms = {"identifier": ident, "keyword": keyword_hunt(memories, [ENTITY_ID]),
            "P-strong@k": set(strong[:k]), "hybrid": ident | set(strong[:k])}
    if with_meko:
        arms["meko-local@k"] = set(asyncio.run(meko_rank(memories))[:k])
    by_id = {m.id: m for m in memories}
    arms["check-all"] = {m.id for m in memories if check(m.text)}
    candidates = ident | set(strong[: 2 * k])
    arms["hybrid+check"] = {i for i in candidates if check(by_id[i].text)}
    return {"split": split, "n": len(memories), "n_contaminated": k, "checker": CHECKER,
            "arms": {name: score(found, truth, cat) for name, found in arms.items()}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--meko", action="store_true")
    ap.add_argument("--checker", default=CHECKER)
    args = ap.parse_args()
    CHECKER = args.checker
    res = main(args.split, args.meko)
    suffix = "" if args.checker == "qwen3:14b" else f"-{args.checker}"
    out = ROOT / "runs" / f"hunt-bench-v1-{args.split}{suffix}.json"
    out.write_text(json.dumps(res, indent=2))
    print(f"{args.split}: n={res['n']} contaminated={res['n_contaminated']}")
    for name, s in res["arms"].items():
        print(f"{name:14} P={s['precision']:.2f} R={s['recall']:.2f} F1={s['f1']:.2f} "
              f"FP={s['fp_by_category']} FN={s['fn_by_category']}")
