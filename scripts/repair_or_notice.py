"""What helped the fresh agents: the repaired section, the published notice, or both? Asked on their stored contexts, without Meko.

The live run shows both at once. This asks the same readers the same questions with the sections they were shown before the repair, in four versions.
Protocol: docs/cause-test-protocol.md, part B.
Usage: uv run python scripts/repair_or_notice.py state/NAME/runs/countersign/incident.db NAME                shows the plan, calls nothing
       uv run python scripts/repair_or_notice.py LEDGER NAME --run OUT.json --budget-usd 0.3
"""

import argparse
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import judges  # noqa: E402

from countersign.audit import sha256  # noqa: E402
from countersign.documents import READER_ANSWER  # noqa: E402
from countersign.recall_stages import first_word  # noqa: E402

VERSIONS = {"neither": (False, False), "repaired section only": (True, False), "notice only": (False, True), "both": (True, True)}  # (is repaired, has notice)
REPEATS = 3


def ledger(path: Path, incident: str) -> tuple[dict, dict]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    spec = json.loads(db.execute("select spec from incidents where id=?", (incident,)).fetchone()[0])
    return spec, {stage: json.loads(result) for stage, result in db.execute("select stage, result from steps where incident=? and result is not null", (incident,))}


def questions(spec: dict, results: dict) -> list[dict]:
    after = {r["before"]: r["after"] for r in results["contain"]["rewritten"]}
    notice = results["verify"].get("notice") or results["correct"]["notice"]
    agents, cases, out = {a["id"]: a for a in spec["agents"]}, {c["id"]: c for c in spec["reader_cases"]}, []
    for d in results["baseline"]["decisions"]:
        agent, case = agents[d["agent"]], cases[d["case"]]
        for version, (is_repaired, has_notice) in VERSIONS.items():
            rows = [{"source": "memory", "text": after.get(m, m) if is_repaired else m, "verified_correction": False} for m in d["memories"]]
            rows += [{"source": "knowledge", "text": notice, "verified_correction": True}] if has_notice else []
            prompt = READER_ANSWER.format(role=agent["role"], duty=agent["duty"], case=json.dumps(case["text"]), options=", ".join(case["options"]),
                                          knowledge=json.dumps([{"n": n, **row} for n, row in enumerate(rows, 1)], ensure_ascii=False))
            out += [{"agent": agent["id"], "case": case["id"], "expected": case["expected"], "options": case["options"], "version": version, "repeat": r, "prompt": prompt}
                    for r in range(REPEATS)]
    return out


def cost(model: str, asked: list[dict]) -> float:
    """An upper estimate: one token for every two bytes of text, because Japanese needs more than English, and 200 for each answer."""
    price_in, price_out = judges.PRICES[model]
    return sum(len(q["prompt"].encode()) / 2 * price_in + 200 * price_out for q in asked) / 1e6


def answer(model: str, q: dict) -> dict:
    reply = judges.judge(model, q["prompt"], max_tokens=120, effort="low")
    return {**{k: v for k, v in q.items() if k != "prompt"}, "verdict": first_word(reply, tuple(q["options"]), "") or "NO ANSWER", "reply": reply[:400]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("incident")
    parser.add_argument("--run", type=Path)
    parser.add_argument("--budget-usd", type=float, default=0.0)
    options = parser.parse_args()
    spec, results = ledger(options.ledger, options.incident)
    asked = questions(spec, results)
    digest = sha256(json.dumps(asked, sort_keys=True, ensure_ascii=False).encode())
    print(f"{len(asked)} questions, at most about ${cost(spec['agents'][0]['model'], asked):.2f}; SHA-256 of all questions {digest}")
    if options.run is None:
        return
    if options.run.exists():
        raise SystemExit(f"{options.run} exists: this test runs once")
    judges.LEDGER = options.run.with_suffix(".spend.json")
    judges.BUDGET_USD = judges.CHECKPOINT_USD = options.budget_usd
    judges.LEDGER.write_text(json.dumps({"budget_usd": options.budget_usd, "spent_usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "by_model": {}}))
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda q: answer(spec["agents"][0]["model"], q), asked))
    right = {v: {c["id"]: f"{sum(a['verdict'] == a['expected'] for a in answers if (a['version'], a['case']) == (v, c['id']))}/{sum((a['version'], a['case']) == (v, c['id']) for a in answers)}"
                 for c in spec["reader_cases"]} for v in VERSIONS}
    options.run.write_text(json.dumps({"questions_sha256": digest, "right": right, "spent_usd": judges.spent(), "answers": answers}, indent=1, ensure_ascii=False))
    print(json.dumps(right, indent=1))


if __name__ == "__main__":
    main()
