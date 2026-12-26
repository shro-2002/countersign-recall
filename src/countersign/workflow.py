"""From a person's incident report to an investigation, and from its state to the one plan that person has to decide.

A report says what was believed, what is true, and which evidence proves it. Which agents, datapack and memory owners are in
scope is a workspace setting, so nobody types it during an incident and a report cannot widen it. Plain code: no model call.
"""

import json
import re
from pathlib import Path

from countersign.hunt import ClaimSpec, entity_hunt, is_usable_alias
from countersign.provenance import names_entity
from countersign.recovery import left_in_place, unread_notes
from countersign.report import has_answer, impact_counts, note_counts
from countersign.validity import past
from countersign.world import Memory

TEXT_FIELDS = {"reference": 40, "wrong": 600, "truth": 1000, "evidence": 4000, "source": 200}  # longest accepted length
LABELS = {"reference": "the reference", "wrong": "what the agents believed", "truth": "what is true",
          "evidence": "the evidence", "source": "who issued the evidence"}
MAX_NAMES, MAX_NAME = 10, 80
WORKSPACE_FIELDS = ("datapack_id", "agents", "ops_agents", "scope_agent_prefixes")
FINAL = ("APPROVE", "REJECT")


def load_workspace(path: str | Path) -> dict:
    workspace = json.loads(Path(path).read_text())
    if missing := [field for field in WORKSPACE_FIELDS if not workspace.get(field)]:
        raise ValueError(f"workspace settings need {', '.join(missing)}")
    return workspace


def _names(report: dict, field: str) -> list[str]:
    values = report.get(field) or []
    if not isinstance(values, list) or len(values) > MAX_NAMES or not all(isinstance(v, str) and len(v) <= MAX_NAME for v in values):
        raise ValueError(f"{field}: at most {MAX_NAMES} names of up to {MAX_NAME} characters")
    return list(dict.fromkeys(v.strip() for v in values if v.strip()))


def incident_spec(report: dict, workspace: dict) -> dict:
    """Refuses a report that could not be investigated, before anything is stored or sent. The evidence must name the entity:
    a correction about something else must not start a recall."""
    fields = {name: str(report.get(name) or "").strip() for name in TEXT_FIELDS}
    if missing := [LABELS[name] for name, value in fields.items() if not value]:
        raise ValueError(f"please fill in {', '.join(missing)}")
    if long := [LABELS[name] for name, value in fields.items() if len(value) > TEXT_FIELDS[name]]:
        raise ValueError(f"too long: {', '.join(long)}")
    if not re.fullmatch(r"[A-Za-z0-9-]+", fields["reference"]):
        raise ValueError("reference: letters, digits and hyphens only")
    identifiers, aliases = _names(report, "identifiers"), _names(report, "aliases")
    if not identifiers:
        raise ValueError("please give at least one identifier, such as a device or account number")
    if vague := [a for a in aliases if not is_usable_alias(a)]:
        raise ValueError(f"other names need at least one significant word: {', '.join(vague)}")
    claim = ClaimSpec(fields["reference"], tuple(identifiers), (fields["wrong"],), fields["wrong"], fields["truth"], tuple(aliases))
    if names_entity(fields["reference"], claim):  # it goes into every message to Meko, which must not name the entity
        raise ValueError("reference: use another word than the identifier itself, for example a ticket number")
    if not entity_hunt([Memory("evidence", "report", fields["evidence"], "", False)], claim):
        raise ValueError(f"the evidence does not mention {' or '.join(identifiers + aliases)}: check that it is about this incident")
    try:
        since = past(str(report.get("wrong_since") or "").strip() or None)
    except ValueError as e:
        raise ValueError("since when it is wrong: please give a date such as 2026-11-10 that is not in the future, or leave it empty") from e
    is_automatic = report.get("remove_when_both_models_agree", True)
    if not isinstance(is_automatic, bool):
        raise ValueError("remove_when_both_models_agree must be true or false")
    settings = {k: v for k, v in workspace.items() if k != "report"}  # `report` only pre-fills the form
    return {**settings, "claim": {"id": claim.id, "identifiers": identifiers, "aliases": aliases, "wrong": claim.wrong,
                                   "truth": claim.truth, "queries": [claim.wrong, *identifiers, *aliases],
                                   **({"wrong_since": since} if since else {})},
            "evidence": fields["evidence"], "policy": {"remove_when_both_models_agree": is_automatic},
            "read_entity_notes": True, "reported": {"source": fields["source"]}}


def _note(memory_id: str, text: str, read_by: list[dict], roles: dict) -> dict:
    return {"id": f"review:{memory_id}", "text": text,
            "read_by": [{**r, "agent": roles.get(r["agent"], r["agent"])} for r in read_by]}


def _notes(detail: dict, roles: dict) -> list[dict]:
    seen = ((detail["results"].get("hunt") or {}).get("notes")) or {}
    return [{**_note(r["memory_id"], r["text"], r.get("read_by", []), roles), "recommendation": r["recommendation"],
             "recommended_by": r["by"], "first": seen.get(r["memory_id"], {}).get("action"),
             "second": seen.get(r["memory_id"], {}).get("second_action")} for r in detail["review"]]


def _cases(detail: dict, roles: dict) -> list[dict]:
    details = (detail["results"].get("redecide") or {}).get("details", {})
    return [{"id": q["id"], "activity": q["activity"], "agent": roles.get(q["agent"], q["agent"]), "before": q["verdict_before"],
             "after": q["verdict_after"], "action": q["action"], "caution": q.get("caution", []),
             "harm_class": q.get("harm_class"), "basis": q.get("basis", ""), "proposal": _readable(q.get("proposal"), roles),
             "is_answered": has_answer(detail["results"], q), "relied_on": [e["text"] for e in q["evidence"]],
             "reason": (details.get(f"{q['agent']}|{q['incident']}") or {}).get("reply", "").partition("\n")[2].strip()}
            for q in (detail["results"].get("queue") or {}).get("queue", []) if q["action"] != "CONFIRM"]


def _readable(proposal: dict | None, roles: dict) -> dict | None:
    if not proposal:
        return None
    return {**proposal, "later_decisions": [{**d, "agent": roles.get(d["agent"], d["agent"])} for d in proposal["later_decisions"]]}


def _mentions(detail: dict, readers: dict, roles: dict) -> list[dict]:
    """Kept notes that name the entity, those that past decisions read most first."""
    hunt = detail["results"].get("hunt") or {}
    notes = [_note(m, hunt["notes"][m]["text"], readers.get(m, []), roles) for m in hunt.get("mentions", [])]
    return sorted(notes, key=lambda n: (-len(n["read_by"]), n["text"]))


def _left_over(results: dict, notes: list[dict]) -> list[dict]:
    """After closing: notes still in memory that nobody was asked about, such as a rewrite that failed its check."""
    seen, known = (results.get("hunt") or {}).get("notes", {}), {n["id"] for n in notes}
    return [{**_note(m, seen[m]["text"], [], {}), "recommendation": "REVIEW", "recommended_by": "", "first": seen[m].get("action"),
             "second": seen[m].get("second_action")} for m in sorted(left_in_place(results)) if f"review:{m}" not in known and m in seen]


def plan(detail: dict, spec: dict, mention_readers: dict) -> dict:
    """Everything a person has to know and decide, in one place. `needed` lists what waits for a person right now: at a stop,
    or after closing. It is empty while stages run and after an error, so an interruption never looks like a question."""
    results, decisions = detail["results"], detail["decisions"]
    roles = {a["id"]: a["role"] for a in spec["agents"]}
    notes, cases, mentions = _notes(detail, roles), _cases(detail, roles), _mentions(detail, mention_readers, roles)

    def is_open(item: str) -> bool:
        return (decisions.get(item) or {}).get("decision") not in FINAL
    is_repaired, is_closed, needed = bool(results.get("contain")), detail["status"].startswith("CLOSED"), []
    stop = next((s["stage"] for s in detail["steps"] if s["status"] == "WAITING"), None)
    recurrence = results.get("recurrence") or {}
    new_mentions = [_note(m, recurrence["notes"][m], [], roles) for m in recurrence.get("new_mentions", [])]
    queue = results.get("queue") or {}
    before_date = [{"id": q["id"], "text": q["activity"]} for q in queue.get("queue", []) if q["id"] in queue.get("before_date", [])]
    if stop == "impact":
        needed = [n["id"] for n in notes if is_open(n["id"])] + ["mentions"] * bool(mentions and is_open("mentions"))
    elif stop == "approval":
        needed = [c["id"] for c in cases if is_open(c["id"])]
    elif is_closed:
        notes += _left_over(results, notes)
        left = {f"review:{m}" for m in left_in_place(results)}
        lists = {"new-mentions": new_mentions, "reported-date": before_date}
        needed = [n["id"] for n in notes if n["id"] in left and is_open(n["id"])] + [i for i, entries in lists.items() if entries and is_open(i)]
    return {"reported": {k: spec["claim"].get(k, []) for k in ("wrong", "truth", "identifiers", "aliases", "wrong_since")}
            | {"evidence": spec["evidence"], **spec["reported"], **spec["policy"]},
            "is_recorded": bool(spec.get("recorded")), "is_reconstructed": spec.get("recorded") == "reconstructed", "notes": notes, "mentions": mentions, "new_mentions": new_mentions, "before_date": before_date, "cases": cases, "needed": needed,
            "scanned": (hunt := results.get("hunt") or {}).get("scanned", 0), "unread": unread_notes(hunt),
            "false_notes": _planned(results) if not is_repaired else None,
            "repairs": note_counts(results, decisions) if is_repaired else None,
            "impact": impact_counts(results) if results.get("queue") else None,
            "left_in_place": len(left_in_place(results)) if is_repaired else None}


def _planned(results: dict) -> dict:
    """What the standing policy will do without asking, shown before it is done."""
    notes = ((results.get("hunt") or {}).get("notes") or {}).values()
    return {kind: sum(n["final"] == action for n in notes)
            for kind, action in (("remove", "PURGE"), ("correct", "CORRECT"), ("history", "REPLACE"))}
