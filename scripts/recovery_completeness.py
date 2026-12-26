"""Recovery completeness on the recorded Cloud v3 run: what was repaired, by whose authority, and what is still unresolved.

It answers three questions from committed files alone (offline, no keys, no model call):
1. Each planted false note: repaired by standing policy, repaired only because of a (simulated) approval, or unresolved, and why.
2. Would an unresolved note now be put in front of a person? The report form asks for other names of the entity; the same
   deterministic matcher then lists every kept note that uses one. REGRESSION RESULT: measured on the notes that revealed the
   gap, so it says nothing about unseen data.
3. What a person has to do for one incident: judgements (unchanged) and operating steps (fewer).
Writes runs/recovery-completeness.json. Usage: uv run python scripts/recovery_completeness.py
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

from demo_server import ALIASES  # noqa: E402
from recorded_run import RecordedV3  # noqa: E402

from countersign.hunt import entity_hunt  # noqa: E402
from countersign.recall_stages import claim_spec  # noqa: E402
from countersign.world import Memory  # noqa: E402

OUT = ROOT / "runs" / "recovery-completeness.json"
SETTLED = ("PURGED", "CORRECT", "REPLACE")
# Operating steps in the live app before this change: write the JSON, open it, run the stages three times, and send approvals
# and rejections separately for the notes, then approvals for the customers. Judgements are counted apart.
STEPS_BEFORE = ("write the incident as JSON", "open it", "run stages", "approve the marked notes", "reject the other notes",
                "run stages", "approve the marked customers", "run stages")
STEPS_AFTER = ("fill in the form and start", "send the note decisions", "send the customer decisions")


def why_unresolved(note: dict) -> str:
    """Every unresolved note was listed and read by both models, so none is a retrieval failure."""
    if note["action"] == note["second_action"] == "KEEP":
        return "classification: both models judged it harmless"
    return "approval: a model was unsure and the simulated reviewer kept it"


def listed_for_a_person(run: RecordedV3, aliases: list[str]) -> set[str]:
    claim = claim_spec({**run.spec, "claim": {**run.spec["claim"], "aliases": aliases}})
    notes = run.f["hunt"]["notes"]
    named = entity_hunt([Memory(i, "recall", n["text"], "", False) for i, n in notes.items()], claim)
    return {i for i in named if notes[i]["triage"] == "KEEP"} | {i for i, n in notes.items() if n["triage"] == "REVIEW"}


def completeness(summary: dict, runs: dict[str, RecordedV3], ids: dict) -> dict:
    owner = {memory_id: label for label, found in ids.items() for memory_id in found}
    notes: dict[str, dict] = {}
    for name, run in runs.items():
        for memory_id, note in run.f["hunt"]["notes"].items():
            notes.setdefault((owner.get(memory_id), name), {**note, "memory_id": memory_id})
    rows = []
    for planted in (n for n in summary["notes"] if n["contaminated"]):
        run, note = runs[planted["claim"]], notes[planted["note"], planted["claim"]]
        reviewed = note["memory_id"] in run.f["impact"]["reviewed"]
        is_repaired = planted["outcome"] in SETTLED
        state = ("repaired after a simulated approval" if reviewed else "repaired by standing policy") if is_repaired else "unresolved"
        rows.append({"note": planted["note"], "claim": planted["claim"], "state": state,
                     **({} if is_repaired else {"text": note["text"], "memory_id": note["memory_id"], "why": why_unresolved(note),
                                                "read_by_decisions": sum(note["memory_id"] in d["memory_ids"]
                                                                         for d in run.f["impact"]["decisions"])})})
    return {"planted": len(rows), "by_state": dict(Counter(r["state"] for r in rows)),
            "unresolved": [r for r in rows if r["state"] == "unresolved"]}


def result() -> dict:
    summary = json.loads((ROOT / "runs" / "cloud-v3-summary.json").read_text())
    data = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())
    runs = {name: RecordedV3(name) for name in ALIASES}
    out = completeness(summary, runs, data["ids"])
    for row in out["unresolved"]:
        run = runs[row["claim"]]
        row["shown_to_a_person"] = {"before": row["memory_id"] in listed_for_a_person(run, []),
                                    "with_other_names": row["memory_id"] in listed_for_a_person(run, ALIASES[row["claim"]])}
    memory = summary["memory"]
    return {
        "what": "recorded Cloud v3 run, synthetic notes, SIMULATED approvals; question 2 is a regression result, not unseen data",
        **out, "true_notes": {"total": memory["true_notes"], "damaged": len(memory["true_notes_damaged"])},
        "reading_list": {name: {"without_other_names": len(listed_for_a_person(run, [])),
                                "with_other_names": len(listed_for_a_person(run, ALIASES[name]))} for name, run in runs.items()},
        "work_for_one_incident": {name: {
            "judgements": len(run.f["impact"]["reviewed"]) + sum(q["action"] != "CONFIRM" for q in run.f["queue"]["queue"]),
            "operating_steps_before": len(STEPS_BEFORE), "operating_steps_after": len(STEPS_AFTER)} for name, run in runs.items()}}


def main() -> None:
    OUT.write_text(json.dumps(result(), indent=1) + "\n")
    print(OUT.read_text())


if __name__ == "__main__":
    main()
