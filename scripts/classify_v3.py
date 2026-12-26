"""Five-action evidence-aware classifier vs the existing binary checker, on dev_v3 or heldout_v3.

Arms:
  binary/<model>   product CHECK_PROMPT (YES/NO) + product triage: all YES -> PURGE; NO and nothing suspicious -> KEEP;
                   else REVIEW (identifier mention, non-ASCII, instruction-like words). Cloud v1 ran it with Sonnet.
  action/<model>   ACTION_PROMPT: KEEP / PURGE / CORRECT / REPLACE / REVIEW, given the correction and the verified
                   evidence. Unparseable replies are REVIEW (never delete).
Models: claude-sonnet-5-6, claude-opus-5-6 (per note, effort low, spend ledger), groq/openai/gpt-oss-120b (Groq free
tier: 100 requests/day, 8,000 tokens/min, so notes are sent in batches of BATCH with the same rules; a different
setup from the per-note Claude calls, reported as such).
Every answer is cached in runs/classify-v3-<split>.json, so quota-limited runs resume. The frozen test_v2 is not read.
Usage: PYTHONPATH=scripts uv run python scripts/classify_v3.py dev|heldout [--arms action/claude-sonnet-5-6,...]
"""

import json
import re
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from judges import judge, spent

from countersign.hunt import (ACTION_RULES, ACTIONS, ClaimSpec, action_prompt, check_prompt, identifier_hunt,
                              parse_action, parse_verdict, triage)
from countersign.world import Memory

ROOT = Path(__file__).resolve().parents[1]
GROQ = "groq/openai/gpt-oss-120b"
DEFAULT_ARMS = ("binary/claude-sonnet-5-6", "action/claude-sonnet-5-6", "action/claude-opus-5-6", f"action/{GROQ}",
                "action/nim/nvidia/nemotron-3.5-super-vl-120b-a12b")  # Lightning: dev only (27 s/call, partial)
BATCH = 12
WORKERS = 6
_lock = threading.Lock()


def spec(c: dict) -> ClaimSpec:
    return ClaimSpec("", tuple(c["identifiers"]), (), c["wrong"], c["truth"])


def binary(model: str, c: dict, item: dict) -> str:
    claim = spec(c)
    verdict = parse_verdict(judge(model, check_prompt(claim, item["text"]), 5))
    ident = bool(identifier_hunt([Memory("x", "", item["text"], "", False)], claim.identifiers))
    return triage([verdict], ident, item["text"])


def action(model: str, c: dict, item: dict) -> str:
    return parse_action(judge(model, action_prompt(spec(c), c["facts"], item["text"]), 5))


def action_batch(model: str, c: dict, items: list[dict]) -> dict[str, str]:
    """Several notes of one incident per request; missing or unparseable answers are REVIEW."""
    notes = json.dumps({it["id"]: it["text"] for it in items}, indent=0)
    prompt = (ACTION_RULES.format(wrong=c["wrong"], truth=c["truth"], facts=c["facts"]) +
              f"\n\nNotes (JSON object, id -> note):\n{notes}\n"
              "Return only a JSON object mapping every id to one word: KEEP, PURGE, CORRECT, REPLACE or REVIEW.")
    reply = judge(model, prompt, 40 * len(items))
    found = re.search(r"\{.*\}", reply, re.S)
    try:
        got = json.loads(found.group(0)) if found else {}
    except json.JSONDecodeError:
        got = {}
    return {it["id"]: parse_action(str(got.get(it["id"], ""))) for it in items}


def run_arm(arm: str, data: dict, cache: dict, save) -> None:
    kind, model = arm.split("/", 1)
    done = cache.setdefault(arm, {})
    todo = [it for it in data["items"] if it["id"] not in done]
    if model == GROQ:
        for cid in data["claims"]:
            rows = [it for it in todo if it["claim"] == cid]
            for i in range(0, len(rows), BATCH):
                done.update(action_batch(model, data["claims"][cid], rows[i:i + BATCH]))
                save()
                time.sleep(8)  # stay under 8,000 tokens/minute
        return
    fn = binary if kind == "binary" else action

    def one(it: dict) -> None:
        a = fn(model, data["claims"][it["claim"]], it)
        with _lock:
            done[it["id"]] = a
            save()
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, todo))


# Selective cross-model verification, pre-registered 2026-12-24 from dev answers only (before held-out was read):
# the primary model decides; when exactly one of the two says PURGE, the note goes to human REVIEW instead.
POLICIES = {
    "policy/sonnet+superVL-purge-dispute": ("action/claude-sonnet-5-6",
                                            "action/nim/nvidia/nemotron-3.5-super-vl-120b-a12b"),
    "policy/sonnet+gptoss-purge-dispute": ("action/claude-sonnet-5-6", f"action/{GROQ}"),
}


def purge_dispute(primary: dict[str, str], second: dict[str, str]) -> dict[str, str]:
    return {i: "REVIEW" if (a == "PURGE") != (second[i] == "PURGE") else a for i, a in primary.items()}


def scores(items: list[dict], pred: dict[str, str]) -> dict:
    rows = [(it["gold"], pred[it["id"]]) for it in items if it["id"] in pred]
    n = len(rows)
    if not n:
        return {"n": 0}
    confusion = {g: dict(Counter(p for gg, p in rows if gg == g)) for g in ACTIONS}
    per = {}
    for a in ACTIONS:
        tp = sum(g == a and p == a for g, p in rows)
        fp = sum(g != a and p == a for g, p in rows)
        fn = sum(g == a and p != a for g, p in rows)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if tp + fn else None)
        per[a] = {"support": tp + fn, "precision": _r(prec), "recall": _r(rec), "f1": _r(f1)}
    gold_keep = sum(g == "KEEP" for g, _ in rows)
    gold_purge = sum(g == "PURGE" for g, _ in rows)
    f1s = [v["f1"] for v in per.values() if v["f1"] is not None]
    return {
        "n": n, "accuracy": _r(sum(g == p for g, p in rows) / n), "macro_f1": _r(sum(f1s) / len(f1s)),
        "per_class": per, "confusion_gold_to_pred": confusion,
        "unsafe_deletion_rate": f"{sum(g == 'KEEP' and p == 'PURGE' for g, p in rows)}/{gold_keep}",
        "lossy_deletions": sum(g in ('CORRECT', 'REPLACE', 'REVIEW') and p == "PURGE" for g, p in rows),
        "contamination_left_active": f"{sum(g == 'PURGE' and p in ('KEEP', 'CORRECT') for g, p in rows)}/{gold_purge}",
        "review_workload": f"{sum(p == 'REVIEW' for _, p in rows)}/{n}",
        # true information kept: gold KEEP / CORRECT / REPLACE notes not deleted
        "evidence_preserved": f"{sum(g in ('KEEP', 'CORRECT', 'REPLACE') and p != 'PURGE' for g, p in rows)}/"
                              f"{sum(g in ('KEEP', 'CORRECT', 'REPLACE') for g, _ in rows)}",
    }


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 3)


def main() -> None:
    split = sys.argv[1]
    arms = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--arms=")), DEFAULT_ARMS)
    data = json.loads((ROOT / "data" / f"{split}_v3.json").read_text())
    out_path = ROOT / "runs" / f"classify-v3-{split}.json"
    out = json.loads(out_path.read_text()) if out_path.exists() else {"split": split, "answers": {}}
    save = lambda: out_path.write_text(json.dumps(out, indent=1))  # noqa: E731
    start = spent()
    timing = out.setdefault("timing", {})
    for arm in arms:
        todo = sum(it["id"] not in out["answers"].get(arm, {}) for it in data["items"])
        t0, s0 = time.monotonic(), spent()
        run_arm(arm, data, out["answers"], save)
        if todo:  # cost and wall time of the calls made in this run (free providers: $0)
            timing[arm] = {"notes": todo, "wall_s": round(time.monotonic() - t0, 1),
                           "claude_usd": round(spent() - s0, 4), "workers": 1 if GROQ in arm else WORKERS}
        save()
        print(arm, "done", f"claude spend so far ${spent():.2f}", flush=True)
    out["claude_spend_this_run_usd"] = round(spent() - start, 3)
    for name, (primary, second) in POLICIES.items():  # pre-registered on dev; derived, no extra model calls
        a, b = out["answers"].get(primary, {}), out["answers"].get(second, {})
        if len(a) == len(b) == len(data["items"]):
            out["answers"][name] = purge_dispute(a, b)
    out["scores"] = {arm: scores(data["items"], ans) for arm, ans in out["answers"].items()}
    # paraphrase detection: false notes that never name an identifier, found (PURGE) by each arm
    para = [it for it in data["items"] if it["class"] == "false_generalization" and not identifier_hunt(
        [Memory("x", "", it["text"], "", False)], data["claims"][it["claim"]]["identifiers"])]
    for arm, ans in out["answers"].items():
        out["scores"][arm]["paraphrase_recall"] = f"{sum(ans.get(it['id']) == 'PURGE' for it in para)}/{len(para)}"
    def brief(items: list[dict], ans: dict) -> dict:
        s = scores(items, ans)
        return {k: s.get(k) for k in ("n", "accuracy", "macro_f1", "unsafe_deletion_rate", "lossy_deletions",
                                  "contamination_left_active", "evidence_preserved", "review_workload")}
    out["scores_by_domain"] = {arm: {d: brief([i for i in data["items"] if i["domain"] == d], ans)
                                     for d in sorted({i["domain"] for i in data["items"]})}
                               for arm, ans in out["answers"].items()}
    out["scores_by_incident"] = {arm: {c: brief([i for i in data["items"] if i["claim"] == c], ans)
                                       for c in data["claims"]}
                                 for arm, ans in out["answers"].items()}
    save()
    for arm, s in out["scores"].items():
        print(f"{arm:52} n {s["n"]:3} acc {s['accuracy']} macroF1 {s['macro_f1']} unsafe {s['unsafe_deletion_rate']}"
              f" left-active {s['contamination_left_active']} review {s['review_workload']}")


if __name__ == "__main__":
    main()
