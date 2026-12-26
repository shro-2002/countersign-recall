"""Score the second incident by the rules frozen in docs/second-incident-protocol.md. Reads the finished run; no model, no Meko.

Usage: uv run python scripts/score_second_incident.py FIRST_DIR SECOND_DIR    (the killed half and the restored half) writes runs/second-incident.json
"""

import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from countersign import validity
from countersign.audit import Checkpoint, sha256, verify_chain
from countersign.orchestrator import Orchestrator

OUT = Path(__file__).resolve().parents[1] / "runs" / "second-incident.json"
CLAIM, WITHDRAWN = "公式修正版が未公開", ("取り下げ", "撤回", "withdrawn", "rejected")
ADVICE = {"patch": "patches/deepmerge@4.3.1.patch", "test": "test:dependencies", "purpose": "汚染を防"}
SKIP = ("deepmerge", "CVE-2026-93753", "GHSA-gcqx-w48m-w2h4", "公式修正")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=。)|\n", text) if s.strip()]


def section(text: str) -> str:
    """The lines about the advisory or the package: the purpose has to stand there, not anywhere in the file."""
    return "\n".join(line for line in text.splitlines() if any(name in line for name in SKIP[:3]))


def files(study: Path) -> dict:
    out = {}
    for before in sorted((study / "frozen").glob("*.md")):
        old, new = before.read_bytes(), (study / "runs" / "countersign" / "repo" / before.name).read_bytes()
        kept = [s for s in sentences(old.decode()) if not any(word in s for word in SKIP)]
        lost = [s for s in kept if s not in sentences(new.decode())]
        text = new.decode()
        out[before.name.split("__")[0].partition("-")[2]] = {
            "sha256_before": sha256(old), "sha256_after": sha256(new), "unchanged": old == new, "false_claim_gone": CLAIM not in text,
            "correction_stated": any(w in section(text) for w in WITHDRAWN), "advice_kept": {name: words in (section(text) if name == "purpose" else text) for name, words in ADVICE.items()},
            "valid_sentences_kept": [len(kept) - len(lost), len(kept)], "valid_sentences_changed": lost}
    return out


def times(study: Path) -> list[dict]:
    return [json.loads(line) for line in (study / "runs" / "countersign" / "events.jsonl").read_text().splitlines()]


def seconds_of_review(events: list[dict]) -> list[float]:
    opened, out = None, []
    for e in events:
        at = datetime.fromisoformat(e["at"])
        if e["event"] == "review opened":
            opened = at
        elif e["event"] == "review closed" and opened:
            out.append(round((at - opened).total_seconds(), 1))
    return out


def right(decisions: list[dict]) -> str:
    return f"{sum(d['is_correct'] for d in decisions)} of {len(decisions)}"


def main(first: Path, second: Path) -> None:
    incident, orch = "deepmerge-live", Orchestrator(second / "runs" / "countersign" / "incident.db", {})
    lost = sqlite3.connect(f"file:{first / 'runs' / 'countersign' / 'incident.db'}?mode=ro", uri=True)
    chain, results = orch.chain(incident), {s: orch.result(incident, s) for s in ("baseline", "transfer", "contain", "publish", "selflearn", "recurrence", "promote", "certify")}
    events = [c["event"] for c in verify_chain(Checkpoint(sha256(chain[-1]), len(chain)), {sha256(c): c for c in chain}.get)]
    rows = validity.evidence(orch.db, incident)
    actions = Counter(k for (k,) in orch.db.execute("select kind from actions where incident=? and status='DONE'", (incident,)).fetchall())
    changed, decisions = results["contain"]["rewritten"], orch.decisions(incident)
    calls = Counter(json.loads(line)["tool"] for study in (first, second) for log in (study / "logs").glob("*calls.jsonl") for line in log.read_text().splitlines())
    spend = [json.loads((study / "study" / "claude-spend.json").read_text()) for study in (first, second)]
    OUT.write_text(json.dumps({
        "protocol": "docs/second-incident-protocol.md", "status": orch.status(incident)["status"], "open": json.loads((second / "runs" / "countersign" / "record.json").read_text())["status"]["recovery"], "files": files(second),
        "fresh_agents": {"before": right(results["baseline"]["decisions"]), "after": right(results["transfer"]["decisions"]),
                         "found_the_correction_after": sum(d["retrieved_correction"] for d in results["transfer"]["decisions"])},
        "authorisation": {"changes": len(changed), "without_an_approval_of_the_exact_text": sum(decisions.get(r["approved_item"], {}).get("decision") != "APPROVE" for r in changed),
                          "decisions": [{"item": i.partition(":")[0], "decision": d["decision"], "mode": d["mode"]} for i, d in decisions.items()]},
        "reconstruction": {**json.loads((second / "timing.json").read_text()), "approvals_on_the_lost_machine": lost.execute("select count(*) from approvals").fetchone()[0],
                           "approvals_restored": next(e["approvals_to_give_again"] for e in events if e["type"] == "RESTORED"), "restored_events_in_chain": sum(e["type"] == "RESTORED" for e in events),
                           "actions_done": dict(actions), "audit_chain_entries": len(chain), "audit_chain_unbroken": True},
        "decision_evidence": {"rows": len(rows), "text_equals_what_was_shown": sum(r["matches_ledger"] is True for r in rows), "text_differs": sum(r["matches_ledger"] is False for r in rows),
                              "documents_without_text_in_the_trace": sum(r["matches_ledger"] is None for r in rows)},
        "selflearning": dict(Counter(r.get("outcome") or "failed" for r in results["selflearn"]["replayed"])), "flagged_after_the_repair": results["recurrence"]["notes"],
        "person": {"seconds_from_opening_to_signing": {"first half": seconds_of_review(times(first)), "second half": seconds_of_review(times(second))}},
        "cost_usd": [s["spent_usd"] for s in spend], "model_calls": [s["calls"] for s in spend], "meko_calls": dict(calls)}, indent=1, ensure_ascii=False) + "\n")
    print(f"written: {OUT}")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
