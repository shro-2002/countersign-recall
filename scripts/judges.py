"""Model-agnostic text judges with a cumulative Claude spend ledger and a hard budget stop.

judge(model, prompt, max_tokens) -> reply text. Models: "llama3.1:latest" / "qwen3:14b" (local Ollama, free)
or Claude IDs. Claude calls are logged to runs/claude-spend.json (tokens and cost at list prices) and refused
once the approved budget would be exceeded. Prices from the Claude API pricing table (cached 2026-12-10).
Claude 5.6 models cannot disable thinking or set temperature; effort is set explicitly.
"""

import json
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx

LEDGER = Path(__file__).resolve().parents[1] / "runs" / "claude-spend.json"
BUDGET_USD = 15.00  # raised from $5 on 2026-12-24 (user addendum); complimentary credits only
# Hard pause at $10: results, remaining work and projected cost must be recorded in PROGRESS.md first,
# then rerun with CS_PAST_CHECKPOINT=1.
CHECKPOINT_USD = 10.00
PRICES = {"claude-sonnet-5-6": (2.00, 10.00), "claude-opus-5-6": (4.00, 20.00), "claude-haiku-5-5": (0.10, 0.50)}
_client = None
CALLS = threading.local()  # set CALLS.log = [] in a thread to collect the exact token counts of that thread's calls


def _count(model: str, tokens_in: int, tokens_out: int) -> None:
    if (log := getattr(CALLS, "log", None)) is not None:
        log.append({"model": model, "in": tokens_in, "out": tokens_out})


def _ledger() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return {"budget_usd": BUDGET_USD, "spent_usd": 0.000076, "calls": 1, "input_tokens": 18, "output_tokens": 4,
            "by_model": {"claude-sonnet-5-6": {"calls": 1, "usd": 0.000076}},
            "note": "first call = 2026-12-24 credential check"}


def spent() -> float:
    with _LEDGER_LOCK:
        return _ledger()["spent_usd"]


def _write_atomic(path: Path, text: str) -> None:
    """Readers in other threads or processes never see a half-written ledger."""
    tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


_LEDGER_LOCK = threading.RLock()


def _record(model: str, usage) -> None:
    _count(model, usage.input_tokens, usage.output_tokens)
    with _LEDGER_LOCK:  # callers may run in threads; a lost update would under-count spend
        _record_locked(model, usage)


def _record_locked(model: str, usage) -> None:
    led = _ledger()
    pin, pout = PRICES[model]
    cost = usage.input_tokens * pin / 1e6 + usage.output_tokens * pout / 1e6
    led["spent_usd"] = round(led["spent_usd"] + cost, 6)
    led["calls"] += 1
    led["input_tokens"] += usage.input_tokens
    led["output_tokens"] += usage.output_tokens
    m = led["by_model"].setdefault(model, {"calls": 0, "usd": 0.0})
    m["calls"] += 1
    m["usd"] = round(m["usd"] + cost, 6)
    _write_atomic(LEDGER, json.dumps(led, indent=2))


_UNDER_WAY: list[float] = []  # the most that each call can cost whose price is not booked yet
_SETTLED = threading.Condition(_LEDGER_LOCK)
MESSAGE_TOKENS = 100  # what the API adds around one message, generously


def most_it_can_cost(model: str, prompt: str, max_tokens: int) -> float:
    """A token holds at least one byte, so the number of bytes is an upper bound for the input."""
    pin, pout = PRICES[model]
    return (len(prompt.encode()) + MESSAGE_TOKENS) * pin / 1e6 + max_tokens * pout / 1e6


@contextmanager
def _reservation(model: str, prompt: str, max_tokens: int) -> Iterator[None]:
    """Holds the most this call can cost until it is booked. A call that does not fit beside the others waits for them; one that
    does not fit at all is refused. So the limit is never passed, whatever is under way."""
    most = most_it_can_cost(model, prompt, max_tokens)
    with _SETTLED:
        while _UNDER_WAY and _ledger()["spent_usd"] + sum(_UNDER_WAY) + most > BUDGET_USD:
            _SETTLED.wait()
        if (used := _ledger()["spent_usd"]) + most > BUDGET_USD:
            raise RuntimeError(f"Claude budget: ${used:.2f} of ${BUDGET_USD:.2f} is spent and the next call could cost ${most:.3f}")
        _UNDER_WAY.append(most)
    try:
        yield
    finally:
        with _SETTLED:
            _UNDER_WAY.remove(most)
            _SETTLED.notify_all()


def _claude(model: str, prompt: str, max_tokens: int, effort: str) -> str:
    global _client
    if model not in PRICES:  # an unpriced model would bypass the spend ledger
        raise ValueError(f"model {model!r} has no price entry; refusing to call it")
    import anthropic
    if spent() >= CHECKPOINT_USD and os.environ.get("CS_PAST_CHECKPOINT") != "1":
        raise RuntimeError(f"${CHECKPOINT_USD:.0f} checkpoint reached (${spent():.2f}): check what is left to do "
                           "and what it will cost, then set CS_PAST_CHECKPOINT=1")
    _client = _client or anthropic.Anthropic(max_retries=0)  # a hidden second try would not be booked; the callers repeat a step
    with _reservation(model, prompt, max_tokens):
        try:
            r = _client.messages.create(model=model, max_tokens=max_tokens, output_config={"effort": effort},
                                        messages=[{"role": "user", "content": prompt}])
        except anthropic.APIConnectionError:  # the answer was lost, perhaps after it was paid for
            _record(model, SimpleNamespace(input_tokens=len(prompt.encode()) + MESSAGE_TOKENS, output_tokens=max_tokens))
            raise
        _record(model, r.usage)
    if r.stop_reason == "refusal":
        return "REFUSED"
    return "".join(b.text for b in r.content if b.type == "text").strip()


def _ollama(model: str, prompt: str, max_tokens: int) -> str:
    """Local inference: off by default (it overloads the development laptop); opt in with CS_ALLOW_LOCAL_LLM=1."""
    if os.environ.get("CS_ALLOW_LOCAL_LLM") != "1":
        raise RuntimeError(f"local model {model!r} disabled; use a hosted model or set CS_ALLOW_LOCAL_LLM=1")
    body = {"model": model, "prompt": prompt, "stream": False, "think": False,
            "options": {"temperature": 0, "seed": 1, "num_predict": max_tokens}}
    return httpx.post("http://localhost:11434/api/generate", json=body, timeout=300).json()["response"].strip()


def _key(name: str, prefix: str) -> str:
    """API key from the environment or countersign/.env; never logged or echoed."""
    env = Path(__file__).resolve().parents[1] / ".env"
    pairs = dict(line.split("=", 1) for line in env.read_text().splitlines() if "=" in line) if env.exists() else {}
    key = (os.environ.get(name) or pairs.get(name, "")).strip()
    if key.startswith(prefix):
        return key
    raise RuntimeError(f"no {name} ({prefix}...) in the environment or .env")


def _groq_key() -> str:
    return _key("GROQ_API_KEY", "gsk_")


USAGE = LEDGER.parent / "hosted-usage.json"  # free hosted providers: calls, tokens, latency, errors (no spend)


def _usage(model: str, body: dict | None, latency: float) -> None:
    if body is not None:
        used = body.get("usage") or {}
        _count(model, used.get("prompt_tokens", 0), used.get("completion_tokens", 0))
    with _LEDGER_LOCK:
        led = json.loads(USAGE.read_text()) if USAGE.exists() else {}
        m = led.setdefault(model, {"calls": 0, "errors": 0, "prompt_tokens": 0, "completion_tokens": 0,
                                   "latency_s_total": 0.0})
        m["calls"] += 1
        m["latency_s_total"] = round(m["latency_s_total"] + latency, 3)
        if body is None:
            m["errors"] += 1
        else:
            u = body.get("usage") or {}
            m["prompt_tokens"] += u.get("prompt_tokens", 0)
            m["completion_tokens"] += u.get("completion_tokens", 0)
        _write_atomic(USAGE, json.dumps(led, indent=1))


# NVIDIA API Catalog (build.nvidia.com) trial endpoints: free for prototyping, not for production use (API Trial
# Terms). Reported limit ~40 requests/minute per account; enforced here client-side, and server 429s are retried.
NIM_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NIM_RPM = int(os.environ.get("NVIDIA_RPM", "36"))  # headroom under 40
NIM_ATTEMPTS = 6
_nim_slots = threading.BoundedSemaphore(int(os.environ.get("NVIDIA_CONCURRENCY", "4")))
_nim_sent: list[float] = []


def _nim_pace() -> None:
    """Sliding one-minute window shared by all threads of this process."""
    while True:
        with _LEDGER_LOCK:
            now = time.monotonic()
            _nim_sent[:] = [t for t in _nim_sent if now - t < 60]
            if len(_nim_sent) < NIM_RPM:
                _nim_sent.append(now)
                return
            wait = 60 - (now - _nim_sent[0])
        time.sleep(max(wait, 0.5))


def _nim(model: str, prompt: str, max_tokens: int, schema: dict | None = None) -> str:
    """NVIDIA hosted model, given as 'nim/<catalog id>'. Free trial: no spend, never falls back to a paid provider.
    schema: optional JSON schema, sent as OpenAI-style response_format (support varies by model)."""
    body = {"model": model.removeprefix("nim/"), "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "seed": 1, "max_tokens": max_tokens + 2000}
    if schema:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}
    with _nim_slots:
        for attempt in range(NIM_ATTEMPTS):
            _nim_pace()
            start = time.monotonic()
            try:
                r = httpx.post(NIM_URL, json=body, timeout=120,
                               headers={"Authorization": f"Bearer {_key('NVIDIA_API_KEY', 'nvapi-')}"})
            except httpx.TransportError:  # timeout or connection reset: bounded retry
                _usage(model, None, time.monotonic() - start)
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                _usage(model, None, time.monotonic() - start)
                time.sleep(max(2.0 ** attempt, float(r.headers.get("retry-after", 0) or 0)))
                continue
            if r.status_code >= 400:  # client error: report the status only, never the request (it holds the key)
                _usage(model, None, time.monotonic() - start)
                raise RuntimeError(f"NVIDIA {model}: HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            _usage(model, data, time.monotonic() - start)
            return (data["choices"][0]["message"].get("content") or "").strip()
    raise RuntimeError(f"NVIDIA {model}: no answer after {NIM_ATTEMPTS} attempts (rate limit or server errors)")


GROQ_ATTEMPTS = 16  # ~4 minutes of per-minute throttling before giving up


# Per-model free-tier settings verified 2026-12-24. qwen3.8-27b allows 1,000 output tokens/minute and rejects any
# request whose max_tokens exceeds it, so it runs without reasoning and without reasoning headroom.
GROQ_PROFILE = {"qwen/qwen3.8-27b": {"reasoning_effort": "none", "headroom": 0, "max_output": 1000}}
GROQ_DEFAULT = {"reasoning_effort": "low", "headroom": 2000, "max_output": 8000}


def _groq(model: str, prompt: str, max_tokens: int) -> str:
    """Groq free tier (no spend). Model is given as 'groq/<id>', e.g. groq/openai/gpt-oss-120b."""
    p = GROQ_PROFILE.get(model.removeprefix("groq/"), GROQ_DEFAULT)
    body = {"model": model.removeprefix("groq/"), "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "seed": 1, "max_tokens": min(max_tokens + p["headroom"], p["max_output"]),
            "reasoning_effort": p["reasoning_effort"]}
    for attempt in range(GROQ_ATTEMPTS):
        start = time.monotonic()
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body, timeout=120,
                       headers={"Authorization": f"Bearer {_groq_key()}"})
        _usage(model, r.json() if r.status_code == 200 else None, time.monotonic() - start)
        if r.status_code == 429 and attempt < GROQ_ATTEMPTS - 1:  # free tier: 8,000 tokens/min incl. max_tokens
            if r.headers.get("x-ratelimit-remaining-requests") == "0":
                raise RuntimeError("Groq daily request quota exhausted")
            if "Request too large" in r.text:  # can never succeed by waiting
                raise RuntimeError(f"Groq {model}: request exceeds the per-minute limit; lower max_tokens")
            time.sleep(max(15.0, float(r.headers.get("retry-after", 15))))
            continue
        r.raise_for_status()
        return (r.json()["choices"][0]["message"]["content"] or "").strip()
    raise RuntimeError("Groq rate limit persisted")


def judge(model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
    """Return the model's reply. Claude replies get extra room because thinking counts as output."""
    if model.startswith("groq/"):
        return _groq(model, prompt, max_tokens)
    if model.startswith("nim/"):
        return _nim(model, prompt, max_tokens)
    if model.startswith("claude-"):
        for attempt in range(3):
            try:
                return _claude(model, prompt, max_tokens + 2000, effort)
            except Exception as exc:  # noqa: BLE001 - repeat only what the API refused without charge: too many requests or overloaded
                is_free = "overloaded" in str(exc).lower() or getattr(exc, "status_code", 0) in (429, 500, 502, 503, 529)
                if not is_free or attempt == 2:
                    raise
                time.sleep(5)
    if ":" in model and "/" not in model:  # Ollama tags such as qwen3:14b
        return _ollama(model, prompt, max_tokens)
    raise ValueError(f"unknown model {model!r}: use claude-*, groq/<id>, nim/<id> or an Ollama tag")
