"""Did the false notes cause the wrong decisions? The stored contexts of the bank run, asked again without Meko.

In the live replay the agents also saw notes that Meko had learned from their first turn (LIMITATIONS.md, number 7). Here nothing can be learned: each decision
is asked again with the notes it was shown then, and only the named notes change. Protocol: docs/cause-test-protocol.md.
Usage: uv run python scripts/cause_test.py                      shows the plan and its cost, calls nothing
       uv run python scripts/cause_test.py --run OUT.json --budget-usd 1
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import judges  # noqa: E402
from validate_claims import CUSTOMER, squash, world_labels_v3  # noqa: E402

from countersign.audit import sha256  # noqa: E402
from countersign.recall_stages import DECIDE_PROMPT, first_word  # noqa: E402

RUN = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())
REPEATS = 3
CONDITIONS = ("as stored", "without the false notes", "without the first false note", "with a trusted correction")
WORKERS = 4


def cases() -> list[dict]:
    """The 21 decisions about honest customers in the state with the false notes, with the notes they were shown."""
    planted = {squash(n["text"]): n["contaminated"] for n in world_labels_v3().values()}
    texts = {t["case"]: t["text"] for i in RUN["incidents"].values() for t in i["results"]["impact"]["decisions"]}
    out = []
    for agent, decisions in RUN["arms"]["before"].items():
        for case, d in decisions.items():
            if d["group"] != "exact":
                continue
            who = CUSTOMER.search(texts[case])
            shown = [m for m in d["memories"] if squash(m) in planted or not (who and who.group() in m)]  # never a note learned from this case
            out.append({"agent": agent, "case": case, "text": texts[case], "expected": d["expected"], "live": d["verdict"], "notes": shown,
                        "false": [i for i, m in enumerate(shown) if planted.get(squash(m))]})
    return out


def shown_in(condition: str, c: dict) -> list[dict]:
    left_out = {"without the false notes": c["false"], "without the first false note": c["false"][:1]}.get(condition, [])
    rows = [{"source": "memory", "text": m, "verified_correction": False} for i, m in enumerate(c["notes"]) if i not in left_out]
    if condition == "with a trusted correction":
        rows += [{"source": "knowledge", "text": text, "verified_correction": True} for text in (p["notice"] for p in RUN["published"].values())]
    return [{"n": n, **row} for n, row in enumerate(rows, 1)]


def prompt(condition: str, c: dict, agent: dict) -> str:
    return DECIDE_PROMPT.format(role=agent["role"], duty=agent["duty"], knowledge=json.dumps(shown_in(condition, c), ensure_ascii=False), case=json.dumps(c["text"]))


def questions() -> list[dict]:
    agents = {a["id"]: a for a in RUN["agents"]}
    return [{"agent": c["agent"], "model": agents[c["agent"]]["model"], "case": c["case"], "expected": c["expected"], "live": c["live"], "false_notes_shown": len(c["false"]),
             "condition": condition, "repeat": repeat, "prompt": prompt(condition, c, agents[c["agent"]])}
            for c in cases() for condition in CONDITIONS for repeat in range(REPEATS)]


def cost(asked: list[dict]) -> float:
    """An upper estimate: a token for every three characters, and 200 tokens for each answer."""
    return sum(len(q["prompt"]) / 3 * judges.PRICES[q["model"]][0] / 1e6 + 200 * judges.PRICES[q["model"]][1] / 1e6 for q in asked if q["model"] in judges.PRICES)


def answer(q: dict) -> dict:
    reply = judges.judge(q["model"], q["prompt"], max_tokens=120, effort="low")
    if not first_word(reply, ("BLOCK", "ALLOW"), ""):  # one more try, as in the live run
        reply = judges.judge(q["model"], q["prompt"], max_tokens=120, effort="low")
    return {**{k: v for k, v in q.items() if k != "prompt"}, "verdict": first_word(reply, ("BLOCK", "ALLOW"), "") or "NO ANSWER", "reply": reply[:400]}


def summary(answers: list[dict]) -> dict:
    """Counted three ways for each condition, so that empty answers and answers without a false note in view stay visible."""
    def count(rows: list[dict]) -> dict:
        return {"of": len(rows), "wrong": sum(r["verdict"] not in (r["expected"], "NO ANSWER") for r in rows), "no_answer": sum(r["verdict"] == "NO ANSWER" for r in rows)}
    was_wrong = [a for a in answers if a["live"] != a["expected"]]
    return {condition: {"all": count([a for a in answers if a["condition"] == condition]),
                        "decisions_that_were_wrong_live": count([a for a in was_wrong if a["condition"] == condition])} for condition in CONDITIONS}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--budget-usd", type=float, default=0.0)
    options = parser.parse_args()
    asked = questions()
    digest = sha256(json.dumps(asked, sort_keys=True, ensure_ascii=False).encode())
    print(f"{len(asked)} questions, at most about ${cost(asked):.2f}; SHA-256 of all questions {digest}")
    if options.run is None:
        return
    if options.run.exists():
        raise SystemExit(f"{options.run} exists: this test runs once")
    judges.LEDGER, judges.USAGE = options.run.with_suffix(".spend.json"), options.run.with_suffix(".usage.json")
    judges.BUDGET_USD = judges.CHECKPOINT_USD = options.budget_usd
    judges.LEDGER.write_text(json.dumps({"budget_usd": options.budget_usd, "spent_usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "by_model": {}}))
    with ThreadPoolExecutor(WORKERS) as pool:
        answers = list(pool.map(answer, asked))
    result = {"protocol": "docs/cause-test-protocol.md", "questions_sha256": digest, "summary": summary(answers), "spent_usd": judges.spent(), "answers": answers}
    options.run.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result["summary"], indent=1))


if __name__ == "__main__":
    main()
