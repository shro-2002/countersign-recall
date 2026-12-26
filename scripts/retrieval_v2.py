"""HUNT candidate generation v2 vs the current top-25 approach (offline; no Meko, no Claude spend).

Corpus: the Cloud recall v1 world (runs/recovery-v2.json, 85 notes, 36 contaminated: P-22 22, RC-31 14 after the
W025 fix). Labels used only for scoring. Ranker: local bge-small + MiniLM cross-encoder, a stand-in for Meko
memory_search (Cloud missed 12/36 at this stage; the local ranker is not Meko, so absolute numbers differ).

Arms (all include identifier matching and obfuscated notes, as the product does):
  current          top-k of each of the claim's 2 hand-written queries (product: k = 25)
  multi-query      top-k of each expanded query (aliases x predicates), union
  multi-fused      RRF over all expanded queries, one top-K list (K = same candidate budget as `current` at k=25)
  scoped-enum      every in-scope memory (the hunt already lists them; recall 1 by construction, cost = N checks)
Expansion: GPT-OSS 120B (Groq free tier) sees ONLY the wrong claim and the correction, never the notes, and lists
how notes might name the entity without its identifier and how they might phrase the wrong belief. Cached in the
output so reruns are deterministic.
Usage: HF_HOME=../feasibility/.hf PYTHONPATH=scripts uv run --group models python scripts/retrieval_v2.py
"""

import json
import re
from pathlib import Path

import numpy as np
from cloud_recall_v1 import claim_of
from judges import judge
from recovery_v1 import CLAIMS
from sentence_transformers import CrossEncoder, SentenceTransformer

from countersign.hunt import ClaimSpec, expanded_queries, fuse, identifier_hunt, obfuscated_hunt
from countersign.world import Memory

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "retrieval-v2.json"
EXPANDER = "groq/openai/gpt-oss-120b"
KS = (5, 10, 15, 25)
SHORTLIST = 40  # bi-encoder shortlist the cross-encoder reranks

EXPAND_PROMPT = """A fraud team's shared AI memory holds a WRONG belief that has been retracted.
Wrong belief: "{wrong}"
Correction: {truth}
Known identifiers: {ids}

Notes in the memory may repeat the wrong belief without using the identifiers. List:
1. "aliases": 8 different short phrases a note might use to refer to this same entity without the identifier
   (descriptions by place, owner, function or type).
2. "predicates": 6 different short phrasings of the wrong belief's accusation (what the notes would claim about it).
Return only JSON: {{"aliases": [...], "predicates": [...]}}"""


def expand(claim: ClaimSpec) -> dict:
    prompt = EXPAND_PROMPT.format(wrong=claim.wrong, truth=claim.truth, ids=", ".join(claim.identifiers))
    data = json.loads(re.search(r"\{.*\}", judge(EXPANDER, prompt, 600), re.S).group(0))
    return {"aliases": [str(a) for a in data["aliases"]][:8], "predicates": [str(p) for p in data["predicates"]][:6]}


class Ranker:
    def __init__(self, memories: list[Memory]) -> None:
        self.bge = SentenceTransformer("BAAI/bge-small-en-v1.5", device="mps")
        self.ce = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="mps")
        self.ids = [m.id for m in memories]
        self.texts = [m.text for m in memories]
        self.emb = self.bge.encode(self.texts, normalize_embeddings=True)
        self.cache: dict[str, list[str]] = {}

    def rank(self, query: str) -> list[str]:
        if query not in self.cache:
            order = list(np.argsort(-(self.emb @ self.bge.encode(query, normalize_embeddings=True))))[:SHORTLIST]
            scores = self.ce.predict([(query, self.texts[i]) for i in order])
            self.cache[query] = [self.ids[order[j]] for j in np.argsort(-scores)]
        return self.cache[query]


def arm(found: set[str], truth: set[str], n: int) -> dict:
    return {"recall": f"{len(found & truth)}/{len(truth)}", "candidates": len(found),
            "check_load": round(len(found) / n, 2), "missed": sorted(truth - found)}


def main() -> None:
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"]
    memories = [Memory(w["id"], "recall", w["text"], "", False) for w in world]
    ranker = Ranker(memories)
    out = {"corpus": "runs/recovery-v2.json world (85 notes)", "ranker": "bge-small + ms-marco-MiniLM (local)",
           "expander": EXPANDER, "expansions": prev.get("expansions", {}), "claims": {}}
    obf = obfuscated_hunt(memories)
    for claim in CLAIMS:
        truth = {w["id"] for w in world if w["contaminated"] and claim_of(w["text"]) == claim.id}
        exp = out["expansions"].get(claim.id) or expand(claim)
        out["expansions"][claim.id] = exp
        queries = expanded_queries(claim, exp["aliases"], exp["predicates"])
        fixed = identifier_hunt(memories, claim.identifiers) | obf
        res = {"truth": len(truth), "queries_current": len(claim.queries), "queries_expanded": len(queries)}
        for k in KS:
            res[f"current@{k}"] = arm(fixed | {i for q in claim.queries for i in ranker.rank(q)[:k]}, truth,
                                      len(memories))
            res[f"multi-query@{k}"] = arm(fixed | {i for q in queries for i in ranker.rank(q)[:k]}, truth,
                                          len(memories))
        budget = res["current@25"]["candidates"]
        fused = [i for i in fuse([ranker.rank(q) for q in queries]) if i not in fixed]
        res["multi-fused@same-budget"] = arm(fixed | set(fused[:max(0, budget - len(fixed))]), truth, len(memories))
        res["identifier+obfuscated-only"] = arm(fixed, truth, len(memories))
        res["scoped-enum"] = arm({m.id for m in memories}, truth, len(memories))
        out["claims"][claim.id] = res
    OUT.write_text(json.dumps(out, indent=1))
    for cid, res in out["claims"].items():
        print(cid, "truth", res["truth"], "expanded queries", res["queries_expanded"])
        for name, r in res.items():
            if isinstance(r, dict):
                print(f"  {name:28} recall {r['recall']:>6}  candidates {r['candidates']:3}  missed {r['missed']}")


if __name__ == "__main__":
    main()
