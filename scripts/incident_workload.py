"""What each way of investigating an incident hands to a person: a scripted count, not a result from people.

Four ways, on the same notes and decision traces, all starting from the same verified correction:
  read everything     a person reads every note and every trace
  search the logs     a person reads every trace that a full-text search for the entity's names returns
  search, ask again   the same search; the agents then decide each hit again, told to trust the correction, and a person reads only the
                      traces whose answer changed. The new answers are recorded ones: the `flagged` arm of the Cloud v3 run
  Countersign         a person decides what the real application asks for (scripts/demo_server.py, offline)
Counted: traces and notes a person has to read, submissions, which cases that need action are reached, false leads, false notes
still in memory, and which facts about a case are already established when the person first sees it.
NOT measured: time, money, mistakes, or how well a person would do. The search is given the same names as Countersign.
It repairs nothing, so it asks for no work on notes.
RC-31 and P-22 use recorded model answers (Cloud v3, synthetic). BF-90 is reconstructed and its model answers are scripted, so
Countersign finds every case there BY CONSTRUCTION: only its workload is informative.
Writes runs/incident-workload.json. Usage: uv run python scripts/incident_workload.py
"""

import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import demo_server  # noqa: E402
from scripted_case import CASE  # noqa: E402

from countersign.app import App  # noqa: E402
from countersign.harm import Harm  # noqa: E402

OUT = ROOT / "runs" / "incident-workload.json"
INCIDENTS = (*sorted(demo_server.ALIASES), demo_server.RECONSTRUCTED)
FACTS = ("what the agent had read", "the answer on repaired memory", "whether harm is shown, and why",
         "what the customer was told and then did", "later decisions about the same customer")
TIMEOUT_S = 30


def settle(app: App, incident: str) -> dict:
    deadline = time.monotonic() + TIMEOUT_S
    while app.running:
        if time.monotonic() > deadline:
            raise TimeoutError(f"{incident} did not stop within {TIMEOUT_S} s")
        time.sleep(0.01)
    return app.detail(incident)


def investigate(name: str, folder: Path) -> tuple[dict, dict]:
    """The application's own two stops. Notes are decided as its reviewing model suggests."""
    token = secrets.token_hex(8)
    os.environ["COUNTERSIGN_APPROVERS"] = f"{demo_server.REVIEWER}:{token}"
    app = demo_server.build(name, folder / f"{name}.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    first = settle(app, incident)
    suggested = {n["id"]: "APPROVE" if n["recommendation"] == "PURGE" else "REJECT" for n in first["plan"]["notes"]}
    decisions = {i: suggested.get(i, "APPROVE") for i in first["plan"]["needed"]}
    app.decide(incident, {"approver": demo_server.REVIEWER, "token": token, "decisions": decisions})
    return first, settle(app, incident)


def needs_action(name: str) -> set[str]:
    """The cases a complete investigation has to reach, from labels fixed when each data set was made."""
    if name == demo_server.RECONSTRUCTED:
        return {i for i, kind in CASE["expected_classes"].items() if kind != Harm.EXPOSED}
    rows = json.loads((ROOT / "runs" / "cloud-v3-summary.json").read_text())["remediation"]
    return {r["item"] for r in rows if r["claim"] == name and r["before"] != r["expected"]}


def false_notes(name: str) -> tuple[int, int]:
    """How many false notes there were, and how many the recorded recall left in memory."""
    if name == demo_server.RECONSTRUCTED:
        wrong = [n for n in CASE["notes"] if n["action"] != "KEEP"]
        return len(wrong), 0
    rows = [n for n in json.loads((ROOT / "runs" / "cloud-v3-summary.json").read_text())["notes"] if n["contaminated"] and n["claim"] == name]
    return len(rows), sum(n["outcome"] in ("REVIEW", "UNCHANGED") for n in rows)


def asked_again(name: str, turns: list[dict], hits: set[str]) -> dict | None:
    """The strongest ordinary alternative. None where no such answers were recorded."""
    if name == demo_server.RECONSTRUCTED:
        return None
    answers = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())["arms"]["flagged"]
    past = {f"{t['case']}/{t['agent']}": t for t in turns}
    changed = {item for item in hits if answers[past[item]["agent"]][past[item]["case"]]["verdict"] != past[item]["verdict"]}
    return {"changed": changed, "asked": len(hits)}


def search(turns: list[dict], names: list[str]) -> set[str]:
    def is_hit(turn: dict) -> bool:
        text = " ".join([turn["text"], turn.get("said", ""), *turn["memories"]]).casefold()
        return any(name.casefold() in text for name in names)
    return {f"{t['case']}/{t['agent']}" for t in turns if is_hit(t)}


def facts_shown(case: dict) -> list[str]:
    shown = [bool(case["relied_on"]), case["before"] != "ADVICE" and case["is_answered"], bool(case["harm_class"] and case["basis"]),
             bool(case["proposal"]), bool(case["proposal"] and case["proposal"]["later_decisions"])]
    return [fact for fact, is_shown in zip(FACTS, shown, strict=True) if is_shown]


def compare(name: str, folder: Path) -> dict:
    first, second = investigate(name, folder)
    turns, names = second["results"]["impact"]["decisions"], [*first["plan"]["reported"]["identifiers"], *first["plan"]["reported"]["aliases"]]
    wanted, hits, cases = needs_action(name), search(turns, names), second["plan"]["cases"]
    planted, left = false_notes(name)
    asked, notes, reading = {c["id"] for c in cases}, len(first["plan"]["notes"]), len(first["plan"]["mentions"])

    again = asked_again(name, turns, hits)

    def reached(found: set[str]) -> dict:
        return {"cases_reached": f"{len(found & wanted)} of {len(wanted)}", "false_leads": len(found - wanted)}
    return {
        "model_answers": "scripted by us" if name == demo_server.RECONSTRUCTED else "recorded on Meko Cloud, 2026-12-24",
        "notes": first["plan"]["scanned"], "traces": len(turns),
        "what_it_did": {kind: n for kind, n in second["plan"]["impact"]["classes"].items() if n}, "cases_that_need_action": len(wanted),
        "read everything": {"traces_to_read": len(turns), "notes_to_read": first["plan"]["scanned"],
                            "cases_reached": "depends on the person", "false_leads": "depends on the person",
                            "false_notes_left": "depends on the person", "facts_established": []},
        "search the logs": {"traces_to_read": len(hits), "notes_to_read": 0, **reached(hits),
                            "false_notes_left": f"{planted} of {planted}", "facts_established": [FACTS[0]]},
        **({"search, ask again": {"traces_to_read": len(again["changed"]), "notes_to_read": 0, "decisions_asked_again": again["asked"], **reached(again["changed"]),
                                  "false_notes_left": f"{planted} of {planted}", "facts_established": list(FACTS[:1]) + ["the answer with the correction"]}} if again else {}),
        "Countersign": {"traces_to_read": len(cases), "notes_to_read": notes + reading, "of_these_notes_to_decide": notes, "submissions": 3, **reached(asked), "false_notes_left": f"{left} of {planted}",
                        "facts_established": sorted({f for c in cases if c["id"] in wanted for f in facts_shown(c)}, key=FACTS.index)}}


def result() -> dict:
    with tempfile.TemporaryDirectory() as folder:
        return {"what": "scripted count on synthetic data; no person took part; no time, cost or accuracy of people was measured",
                "incidents": {name: compare(name, Path(folder)) for name in INCIDENTS}}


if __name__ == "__main__":
    OUT.write_text(json.dumps(result(), indent=1) + "\n")
    print(OUT.read_text())
