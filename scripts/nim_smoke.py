"""NVIDIA API Catalog capability discovery and minimal smoke test (12 requests; synthetic text only).

Per candidate model: (1) a one-word task through judges.judge (the production path), recording latency and any
rate-limit headers the server sends; (2) a JSON-schema task (OpenAI response_format) to see whether structured output
is accepted and honoured. Writes runs/nim-smoke.json. Needs NVIDIA_API_KEY in .env; the key is never printed.
Usage: PYTHONPATH=scripts uv run python scripts/nim_smoke.py [model ...]
"""

import json
import time
from pathlib import Path

import httpx
from judges import NIM_URL, _key, _nim, judge

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("nvidia/nemotron-3-ultra-550b-a55b", "moonshotai/kimi-k3.1-pro", "nvidia/nemotron-3.5-super-vl-120b-a12b",
          "nvidia/nemotron-3.5-lightning-30b-a3b", "z-ai/glm-5.3-flash", "nvidia/nemotron-3.5-decision-8b")
ONE_WORD = ('A synthetic memory note says: "Terminal T-1 at a test cafe is a skimming device." The claim was withdrawn '
            'as wrong. Should the note be deleted? Answer with exactly one word: YES or NO.')
SCHEMA = {"type": "object", "properties": {"action": {"enum": ["KEEP", "PURGE", "REVIEW"]}, "reason": {"type": "string"}},
          "required": ["action", "reason"], "additionalProperties": False}


def headers_probe(model: str) -> dict:
    start = time.monotonic()
    try:
        r = httpx.post(NIM_URL, timeout=120, headers={"Authorization": f"Bearer {_key('NVIDIA_API_KEY', 'nvapi-')}"},
                       json={"model": model, "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 5})
    except httpx.TransportError as e:
        return {"error": type(e).__name__, "latency_s": round(time.monotonic() - start, 1)}
    return {"status": r.status_code, "latency_s": round(time.monotonic() - start, 1),
            "rate_headers": {k: v for k, v in r.headers.items() if "limit" in k.lower()}}


def main() -> None:
    out = {"endpoint": NIM_URL, "models": {}}
    import sys
    for m in sys.argv[1:] or MODELS:
        row = {"probe": headers_probe(m)}
        t = time.monotonic()
        try:
            reply = judge(f"nim/{m}", ONE_WORD, 5)
            row["one_word"] = {"reply": reply[:80], "parsed": reply.strip(" .*").upper() in ("YES", "NO"),
                               "latency_s": round(time.monotonic() - t, 2)}
        except RuntimeError as e:
            row["one_word"] = {"error": str(e)[:200]}
        t = time.monotonic()
        try:
            reply = _nim(f"nim/{m}", "Classify the note above-described as KEEP, PURGE or REVIEW, with a short reason. "
                                     + ONE_WORD, 200, schema=SCHEMA)
            obj = json.loads(reply[reply.find("{"): reply.rfind("}") + 1])
            row["json_schema"] = {"valid": obj.get("action") in SCHEMA["properties"]["action"]["enum"],
                                  "latency_s": round(time.monotonic() - t, 2)}
        except (RuntimeError, ValueError) as e:
            row["json_schema"] = {"valid": False, "error": str(e)[:200]}
        out["models"][m] = row
        print(m, json.dumps(row)[:300], flush=True)
    (ROOT / "runs" / "nim-smoke.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
