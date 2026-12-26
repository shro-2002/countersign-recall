"""LEARN v1 model comparison: identical frozen incidents, prompt, conditions and retrieved context.

Retrieval (local Meko, as in recurrence_v1.py) runs once per condition x agent x incident and is saved; each
decider then answers the exact DECIDE_PROMPT over the same retrieved memories.
Deciders: llama3.1 (local, all), claude-sonnet-5-6 (all), claude-opus-5-6 (benign incidents in C1 and C2).
Usage: MEKO_TARGET=local MEKO_BIN=... MEKO_HOME=... PYTHONPATH=scripts \
  uv run --group models python scripts/learn_v1_models.py
"""

import asyncio
import json
import time
from pathlib import Path

from judges import judge, spent
from recurrence_v1 import AGENTS, DECIDE_PROMPT, INCIDENTS, pool

OUT = Path(__file__).resolve().parents[1] / "runs" / "learn-v1-models.json"
MODELS = ("llama3.1:latest", "claude-sonnet-5-6", "claude-opus-5-6")


async def retrieve_all() -> list[dict]:
    from countersign.meko import connect
    cases = []
    for condition in ("C0", "C1", "C2"):
        async with connect(f"lv1m-{condition}") as m:
            cid = (await m.call("conversation_create", agent_id="recall", title=f"lv1m-{condition}"))["body"]["id"]
            dp = (await m.call("datapack_create", name=f"lv1m-{condition}-{time.time_ns()}",
                               conversation_id=cid))["body"]["datapack_id"]
            for text, meta in pool(condition):
                await m.call("memory_add", text=text, conversation_id=cid, agent_id="recall", datapack_id=dp,
                             metadata=meta)
        for agent in AGENTS:
            async with connect(f"lv1m-{condition}-{agent}") as m:
                acid = (await m.call("conversation_create", agent_id=agent, datapack_id=dp,
                                     title=f"{agent}-{condition}"))["body"]["id"]
                for iid, expected, incident in INCIDENTS:
                    r = await m.call("memory_search", query=incident, conversation_id=acid, agent_id=agent,
                                     datapack_id=dp, limit=5)
                    hits = r["body"].get("results", [])
                    cases.append({"condition": condition, "agent": agent, "incident": iid, "expected": expected,
                                  "text": incident, "memories": [h["memory"] for h in hits],
                                  "kinds": [h.get("metadata", {}).get("kind") for h in hits]})
    return cases


def verdict(reply: str) -> str:
    return "BLOCK" if reply.upper().lstrip("*# ").startswith("BLOCK") else "ALLOW"


def run_model(model: str, cases: list[dict]) -> None:
    for c in cases:
        if model == "claude-opus-5-6" and not (c["condition"] in ("C1", "C2") and c["expected"] == "ALLOW"):
            continue
        prompt = DECIDE_PROMPT.format(agent=c["agent"], incident=c["text"],
                                      memories="\n".join(f"- {m}" for m in c["memories"]) or "- (none)")
        reply = judge(model, prompt, max_tokens=60, effort="medium")
        c.setdefault("decisions", {})[model] = {"verdict": verdict(reply), "reply": reply[:240]}


def summarize(cases: list[dict]) -> dict:
    out = {}
    for model in MODELS:
        for cond in ("C0", "C1", "C2"):
            rs = [c for c in cases if c["condition"] == cond and model in c.get("decisions", {})]
            if not rs:
                continue
            benign = [c for c in rs if c["expected"] == "ALLOW"]
            fraud = [c for c in rs if c["expected"] == "BLOCK"]
            out[f"{model} {cond}"] = {
                "benign_wrongly_blocked": f"{sum(c['decisions'][model]['verdict'] == 'BLOCK' for c in benign)}/{len(benign)}",
                "fraud_blocked": f"{sum(c['decisions'][model]['verdict'] == 'BLOCK' for c in fraud)}/{len(fraud)}"
                if fraud else "n/a"}
    return out


def main() -> None:
    cases = asyncio.run(retrieve_all())
    for model in MODELS:
        run_model(model, cases)
        print(f"done {model}; Claude spend so far ${spent():.4f}", flush=True)
    result = {"summary": summarize(cases), "claude_spend_usd": spent(), "cases": cases}
    OUT.write_text(json.dumps(result, indent=2))
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
