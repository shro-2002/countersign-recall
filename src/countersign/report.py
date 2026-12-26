"""The recovery report: what happened, what was repaired, who decided, what is still open, as Markdown a person can read.

Written by code from the ledger alone (stage results, decisions, audit chain); no model writes any of it. Text that came from
memory, agents or people is untrusted: it is flattened to one line, freed of credentials and card numbers, and escaped. "Changed when decided again" is what was
observed. It shows that the outcome depended on the repaired notes, not that either answer was right.
"""

import json
import re
from collections import Counter
from datetime import UTC, datetime

from countersign.audit import sha256
from countersign.harm import ADVICE, Harm, counts
from countersign.learning import answer_change
from countersign.recovery import by_person, recovery_state, unread_notes
from countersign.redaction import redact

OPEN_LABELS = {"reintroduced": "notes that the second search flagged as repeating the claim"}
OUTCOMES = {"RECOVERED": "Fully recovered: nothing is left open", "PARTIAL": "Partially recovered: see what is still open"}
STAGE_NAMES = {"intake": "Incident recorded", "hunt": "Shared memory searched", "baseline": "Fresh agents asked before the repair", "impact": "Affected decisions traced",
               "contain": "Memory repaired", "redecide": "Affected decisions made again", "queue": "Customer cases prepared",
               "approval": "Customer cases decided", "apply": "Approved cases carried out", "correct": "Correction drafted",
               "verify": "Correction checked by a second model", "publish": "Correction published",
               "selflearn": "Weak searches replayed", "transfer": "Agents tested on new cases",
               "recurrence": "Memory searched again", "promote": "Promotion to collective knowledge decided", "certify": "Certificate stored"}
MARKDOWN = re.compile(r"([\\`*_{}\[\]<>|#])")


def text(value: object) -> str:
    return MARKDOWN.sub(r"\\\1", redact(" ".join(str(value).split())))  # the report is stored in the shared memory


def table(columns: list[str], rows: list[list[object]]) -> list[str]:
    if not rows:
        return ["None.", ""]
    lines = [columns, ["---"] * len(columns), *([text(cell) for cell in row] for row in rows)]
    return [*(f"| {' | '.join(line)} |" for line in lines), ""]


def _when(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _who(decision: dict | None) -> str:
    if not decision:
        return "standing policy"
    return f"{decision['approver']} ({'approver token checked' if by_person(decision) else 'SIMULATED, not a person'})"


def _authorised(decision: dict | None) -> str:
    """Who stands behind an action that ran. A rejection that came afterwards must not read as an approval."""
    too_late = decision and decision["decision"] != "APPROVE"
    return f"REJECTED AFTERWARDS by {_who(decision)}: it had already been carried out" if too_late else _who(decision)


def has_answer(results: dict, item: dict) -> bool:
    """False if the agent gave no usable answer when it decided again: the BLOCK on record is then only the safe default."""
    details = (results.get("redecide") or {}).get("details", {})
    return (details.get(f"{item['agent']}|{item['incident']}") or {}).get("answered", True)


def impact_counts(results: dict) -> dict:
    """Exposed: read a note that was repaired. Changed: the same agent answered differently once it was repaired."""
    result = results.get("queue") or {}
    queue = [q for q in result.get("queue", []) if q["verdict_before"] != ADVICE]
    answered = [q for q in queue if has_answer(results, q)]
    changed = sum(q["verdict_before"] != q["verdict_after"] for q in answered)
    return {"exposed": len(queue), "changed": changed, "unchanged": len(answered) - changed, "unanswered": len(queue) - len(answered),
            "classes": counts(result), "answers": len(result.get("queue", [])) - len(queue), "advice_examined": sum(q.get("told_customer") is not None for q in result.get("queue", []))}


def note_counts(results: dict, decisions: dict) -> dict:
    """How each repair was authorised: by standing policy (nobody was asked) or by a decision on that note."""
    contain = results.get("contain") or {}
    decided = [m for m in contain.get("purged_ids", []) if f"review:{m}" in decisions]
    return {"removed_by_policy": len(contain.get("purged_ids", [])) - len(decided), "removed_by_decision": len(decided),
            "corrected": sum(r["action"] == "CORRECT" for r in contain.get("rewritten", [])),
            "kept_as_history": sum(r["action"] == "REPLACE" for r in contain.get("rewritten", []))}


def _incident(spec: dict) -> list[str]:
    claim, reported = spec["claim"], spec.get("reported") or {}
    names = [*claim["identifiers"], *claim.get("aliases", [])]
    is_automatic = (spec.get("policy") or {}).get("remove_when_both_models_agree", True)
    return ["## What was wrong", "", f"- **Agents believed:** {text(claim['wrong'])}", f"- **In truth:** {text(claim['truth'])}",
            f"- **Wrong since:** {text(claim.get('wrong_since') or 'it was never true')}", f"- **Evidence:** {text(spec['evidence'])}", f"- **Evidence came from:** {text(reported.get('source') or 'not stated')}",
            f"- **Names searched for:** {text(', '.join(names))}",
            "- **Policy:** " + ("notes that both checking models call false are removed without asking"
                                if is_automatic else "no note is removed without a person's decision"), ""]


def _coverage(hunt: dict) -> str:
    in_scope = hunt.get("scanned", 0)
    if unread := unread_notes(hunt):
        return f"{in_scope - unread} of {in_scope} notes in scope were read. The other {unread} were only searched by name and by meaning: a false note in other words can be among them."
    return f"{in_scope} notes in scope were read."


def _repairs(results: dict, decisions: dict) -> list[str]:
    hunt, contain = results.get("hunt") or {}, results.get("contain") or {}
    notes = hunt.get("notes", {})
    if not contain:
        return ["## Repairs to shared memory", "", "Nothing has been changed yet.", ""]
    rows = [["Removed", notes[m]["text"], "", _authorised(decisions.get(f"review:{m}"))] for m in contain["purged_ids"]]
    rows += [["Corrected" if r["action"] == "CORRECT" else "Kept as history", r["before"], r["after"],
              _authorised(decisions.get(r["approved_item"])) if r.get("approved_item") else "standing policy"]
             for r in contain.get("rewritten", [])]
    kept = [[notes[i[7:]]["text"], _who(d)] for i, d in sorted(decisions.items())
            if i.startswith("review:") and d["decision"] == "REJECT" and i[7:] in notes]
    return ["## Repairs to shared memory", "", _coverage(hunt), "",
            *table(["Action", "Note before", "Note now", "Authorised by"], rows), "Notes a reviewer decided to keep:", "",
            *table(["Note", "Decided by"], kept)]


def _cases(results: dict, decisions: dict, roles: dict) -> list[str]:
    queue, counts = (results.get("queue") or {}).get("queue"), impact_counts(results)
    if queue is None:
        return ["## Affected decisions", "", "Not decided again yet.", ""]
    details, applied = (results.get("redecide") or {}).get("details", {}), results.get("apply") or {}
    held = {h["item"]: h["why"] for h in applied.get("held", [])}

    def outcome(q: dict) -> str:
        if q["id"] in held:
            return f"Approved, but held: {held[q['id']]}"
        if q["id"] in applied.get("applied", []):
            return "Release approved and recorded"
        if q["id"] in applied.get("escalated", []):
            return "Sent to an investigator"
        if q["action"] == "CONFIRM":
            return "Not yet given the correct information" if q.get("told_customer") else "No change needed"
        stands = "Not sent to an investigator" if q["verdict_before"] == ADVICE else "Rejected: the original decision stands"
        return {"REJECT": stands, "APPROVE": "Approved, not carried out yet"}.get(
            (decisions.get(q["id"]) or {}).get("decision"), "Waiting for a person")

    def decided_by(q: dict) -> str:
        if q["action"] == "CONFIRM":
            return ""
        ran = q["id"] in applied.get("applied", []) + applied.get("escalated", [])
        return (_authorised if ran else _who)(decisions[q["id"]]) if q["id"] in decisions else "nobody yet"

    def reason(q: dict) -> str:
        return (details.get(f"{q['agent']}|{q['incident']}") or {}).get("reply", "").partition("\n")[2].strip()

    def verdicts(q: dict) -> list[str]:
        if q["verdict_before"] == ADVICE:
            return ["told the customer something", "not a decision"]
        return [q["verdict_before"], q["verdict_after"] if has_answer(results, q) else "no usable answer"]
    rows = [[q["activity"], roles.get(q["agent"], q["agent"]), *verdicts(q), reason(q), q.get("harm_class", ""), outcome(q), decided_by(q)]
            for q in queue]
    unanswered = f" For {counts['unanswered']} the agent gave no usable answer." if counts["unanswered"] else ""
    return ["## Affected decisions", "",
            f"{counts['exposed']} past decisions had read a note that was repaired"
            f"{', and so had ' + str(counts['answers']) + ' answer(s) to customers' if counts['answers'] else ''}. When the same agents decided again on repaired "
            f"memory, {counts['changed']} came out differently and {counts['unchanged']} did not.{unanswered} Being exposed is not the same "
            "as being wrong, and an unchanged decision does not show that nobody was harmed.", "",
            *(table(["What it did to customers", "Past turns"], [[kind, n] for kind, n in counts["classes"].items()]) if counts["classes"] else []),
            *table(["Customer case", "Agent", "Before", "Decided again", "Reason given", "What it did", "Outcome", "Decided by"], rows),
            *_reliance(queue, roles)]


def _reliance(queue: list[dict], roles: dict) -> list[str]:
    """What each customer was told and did, in the words of the record. A finding about conduct, not about loss or liability."""
    found = [q for q in queue if q.get("proposal")]
    doubtful = [[q["activity"], roles.get(q["agent"], q["agent"]), q["basis"]] for q in queue if q.get("harm_class") == Harm.INSUFFICIENT]
    lines = ["### Customers who acted on wrong advice", "", "Quoted from the traces. Whether anything is owed is for a person to decide.", "",
             *table(["Told", "On", "Then", "On", "Later decisions"], [
                 [p["told"], p["told_at"], p["acted"], p["acted_at"],
                  ", ".join(f"{d['verdict']} by {roles.get(d['agent'], d['agent'])}" for d in p["later_decisions"]) or "none"]
                 for p in (q["proposal"] for q in found)])] if found else []
    return lines + (["### Cases the record cannot settle", "", *table(["Customer case", "Agent", "Why"], doubtful)] if doubtful else [])


def _exposure(spec: dict, results: dict) -> list[str]:
    """For instruction files: where the claim stood, and what is known about anybody acting on it. Three different things."""
    if "exposure" not in (reported := spec.get("reported") or {}):
        return []
    decisions = (results.get("impact") or {}).get("decisions", [])
    rows = [[f"{e['repository']}/{e['path']}", (e["first_seen"] or "unknown")[:10] + (" or earlier: the history is cut short" if e["is_shallow"] else "")]
            for e in reported["exposure"]]
    traced = f"{len(decisions)} past decision(s) were found in the traces that this incident may read; see below." if decisions else \
        "No trace of a past decision was available. Whether anybody acted on the claim is therefore **unknown**. It is not shown that nobody did."
    return ["## Exposure and harm", "", "- **Exposed** (shown by the files): the claim stood in these instruction files.",
            f"- **Harm:** {traced}", "", *table(["File", "Since"], rows),
            *(["These files name it too and were not changed: " + text(", ".join(reported["elsewhere"])) + ".", ""] if reported.get("elsewhere") else [])]


def _learning(spec: dict, results: dict, decisions: dict) -> list[str]:
    """Answers and retrieval are reported apart: one can improve without the other."""
    rows, questions = answer_change(results), {c["id"]: c["text"] for c in spec.get("reader_cases", [])}
    if not rows:
        return []
    right = [sum(bool(r.get(k)) for r in rows) for k in ("was_correct", "is_correct")]
    replayed = (results.get("selflearn") or {}).get("replayed", [])
    outcomes = ", ".join(f"{n} {kind}" for kind, n in sorted(Counter(r.get("outcome") or "failed" for r in replayed).items())) or "none"
    lines = ["## Fresh agents, before and after", "",
             f"The same questions were asked before anything was repaired and again after the correction. Right answers: {right[0]} of {len(rows)} before, "
             f"{right[1]} of {len(rows)} after. These are tests by this product, not decisions anybody made in their work.", "",
             *table(["Question", "Agent", "Before", "After", "Right answer", "Read the correction"], [
                 [questions.get(r["case"], r["case"]), r["agent"], r["before"], r.get("after", "not asked yet"), r["expected"],
                  "yes" if r.get("read_correction") else "no"] for r in rows]),
             f"Retrieval is measured separately, by Meko: its self-learning replayed {len(replayed)} of the searches made before the repair. Outcomes: {outcomes}.", ""]
    if promoted := results.get("promote"):
        who = _authorised(decisions.get(promoted["item"])) if promoted["is_promoted"] else _who(decisions.get(promoted["item"]))
        lines += [f"Promotion to collective knowledge: {'carried out' if promoted['is_promoted'] else 'refused'}, decided by {who}. "
                  + (("The entry was found again by a search. " if promoted["is_retrievable"] else "The entry was **not** found again by a search. ")
                     + "It cannot be taken back over MCP." if promoted["is_promoted"] else ""), ""]
    return lines


def _after(results: dict, state: dict, decisions: dict) -> list[str]:
    verify, recurrence = results.get("verify") or {}, results.get("recurrence")
    lines = ["## Correction and second search", ""]
    is_same_model = verify and (results.get("correct") or {}).get("author") == verify["verifier"]
    lines.append(f"- Correction written by a model, then {'approved' if verify['verdict'] == 'APPROVE' else 'rejected'} when "
                 f"checked by {'the same' if is_same_model else 'an independent'} model ({text(verify['verifier'])}) after {verify.get('revisions', 0)} revision(s)."
                 if verify else "- No correction has been published yet.")
    if release := next((d for item, d in decisions.items() if item.startswith("publish:")), None):
        is_refused = bool((results.get("publish") or {}).get("refused"))
        lines.append(f"- Publication refused by {_who(release)}." if is_refused else f"- These exact words released for publication by {_authorised(release)}.")
    missing = ((results.get("publish") or {}).get("document") or {}).get("not_returned")
    if missing:
        lines.append(f"- What Meko returned of the published notice matches the approved text. It did not return {len(missing['links'])} link "
                     f"address(es) and {len(missing['lines'])} line(s) of the notice, so those were **not checked**.")
    if recurrence:
        lines.append(f"- Second search: {len(recurrence['reintroduced'])} note(s) flagged as repeating the claim, {len(recurrence.get('new_mentions', []))} new note(s) "
                     f"that name the entity.{' ' + _coverage(recurrence) if 'scanned' in recurrence else ''}")
    else:
        lines.append("- Memory has not been searched a second time yet.")
    return [*lines, "", "## Still open", "",
            *table(["What", "How many"], [[OPEN_LABELS.get(o["kind"], o["kind"]), len(o["items"])] for o in state["open"]])]


def recovery_report(incident: str, spec: dict, results: dict, decisions: dict, chain: list[bytes]) -> str:
    """results: stage -> result (missing stages have not run). chain: the audit certificates, oldest first."""
    events = [json.loads(raw)["event"] for raw in chain]
    state = recovery_state(results, decisions)
    is_finished = bool(results.get("recurrence"))
    roles = {a["id"]: a["role"] for a in spec["agents"]}
    simulated = sum(not by_person(d) for d in decisions.values())
    steps = [[_when(e["at"]), STAGE_NAMES.get(e["stage"], e["stage"])] for e in events if e.get("type") == "STAGE_DONE"]
    lines = [f"# Recovery report: {text(incident)}", "",
             f"**{OUTCOMES[state['outcome']] if is_finished else 'Not finished: this is the state so far'}.**", ""]
    if spec.get("recorded") == "reconstructed":
        lines += ["> Reconstructed case. The customers, notes, conversations and model answers are invented; no model was asked. "
                  "The decisions below were made in this session.", ""]
    elif spec.get("recorded"):
        lines += ["> Demonstration. The answers of Meko and the models are recordings of an earlier live run on synthetic "
                  "customers. The decisions below were made in this session.", ""]
    if simulated:
        lines += [f"> {simulated} of {len(decisions)} decisions were made by a script, not by a person.", ""]
    lines += [*_incident(spec), *_exposure(spec, results), "## Timeline", "", *table(["When", "Step"], steps), *_repairs(results, decisions),
              *_cases(results, decisions, roles), *_learning(spec, results, decisions), *_after(results, state, decisions), "## Integrity", "",
              f"- {len(chain)} records in the audit chain. SHA-256 of the last one: `{sha256(chain[-1]) if chain else 'none'}`",
              "- Written by code from the recovery ledger. No model wrote this report.",
              "- A release here is a recorded instruction. This product does not move money or contact customers.", ""]
    return "\n".join(lines)
