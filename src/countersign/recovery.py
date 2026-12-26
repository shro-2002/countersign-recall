"""Is an incident recovered? Computed from what is still open, never declared.

A decision counts as a person's only if it was made with an approver token ("authenticated"). Decisions made in-process
by a script are "simulated"; those stored before modes existed have none. Neither settles anything. A token proves who
holds it, not that a person pressed the button.
"""

SIGN_OFFS = {"mentions": ("hunt", "mentions"), "new-mentions": ("recurrence", "new_mentions"),
             "reported-date": ("queue", "before_date")}


def by_person(decision: dict | None) -> bool:
    return (decision or {}).get("mode") == "authenticated"


def unread_notes(hunt: dict) -> int:
    """Notes in scope that no model has read. In a large memory the search reads candidates only."""
    return hunt.get("scanned", 0) - hunt.get("candidates", hunt.get("scanned", 0))


def left_in_place(results: dict) -> set[str]:
    """Flagged notes in scope that are still in memory: each needs a person's decision."""
    impact, contain = results.get("impact") or {}, results.get("contain") or {}
    return (set(impact.get("unresolved", [])) | (set(impact.get("reviewed", {})) - set(impact.get("purge", []))) |
            set(contain.get("held_by_reviewer", [])) |
            {r["memory_id"] for r in contain.get("rewrite_held_for_review", [])})


def _review_items(results: dict, decisions: dict) -> tuple[list[str], list[str]]:
    pending, not_done = [], []
    purged = set((results.get("contain") or {}).get("purged_ids", []))
    asked = {i[7:] for i, d in decisions.items() if i.startswith("review:") and d["decision"] == "APPROVE"} if results.get("contain") else set()
    not_done += sorted(asked - purged - left_in_place(results))  # removal approved, but too late for this recall
    for note in left_in_place(results):
        decision = decisions.get(f"review:{note}")
        if not by_person(decision) or decision["decision"] == "DEFER":
            pending.append(note)
        elif decision["decision"] == "APPROVE":
            not_done.append(note)
    return pending, not_done


def recovery_state(results: dict, decisions: dict) -> dict:
    hunt, contain, apply, recurrence = (results.get(s) or {} for s in ("hunt", "contain", "apply", "recurrence"))
    promoted = results.get("promote") or {}
    pending, not_done = _review_items(results, decisions)

    def unread(item: str) -> list[str]:
        stage, key = SIGN_OFFS[item]
        signed = by_person(decisions.get(item)) and decisions[item]["decision"] == "APPROVE"
        listed = (results.get(stage) or {}).get(key, [])
        return [] if signed else [note for note in listed if note not in contain.get("purged_ids", [])]

    def withdrawn(item: str) -> bool:  # no row at all: a step that never needed a person (both models agreed)
        return item in decisions and decisions[item]["decision"] != "APPROVE"
    held = [h["item"] for h in apply.get("held", [])]
    actionable = [q["id"] for q in (results.get("queue") or {}).get("queue", []) if q["action"] != "CONFIRM"]
    settled = set(apply.get("applied", []) + apply.get("escalated", []) + held)
    not_done += [i for i in actionable if (decisions.get(i) or {}).get("decision") == "APPROVE" and i not in settled]
    undecided = [i for i in actionable if i not in settled
                 and (decisions.get(i) or {}).get("decision") not in ("APPROVE", "REJECT")]
    carried_out = [f"review:{m}" for m in contain.get("purged_ids", [])] + apply.get("applied", []) + \
        apply.get("escalated", []) + [r["approved_item"] for r in contain.get("rewritten", []) if r.get("approved_item")] + \
        ([promoted["item"]] if promoted.get("is_promoted") else [])
    unlisted = hunt.get("unlisted_hits", []) + recurrence.get("unlisted_hits", [])
    document = (results.get("publish") or {}).get("document")
    is_unpublished = document is not None and str(document.get("status")).lower() != "completed"
    is_unidentified = document is not None and not is_unpublished and not document.get("document_id")
    capped = hunt.get("listing_capped") or recurrence.get("listing_capped")
    queue = results.get("queue") or {}
    elsewhere = {*undecided, *held, *not_done, *apply.get("escalated", [])}  # already open, with a person
    misinformed = [q["id"] for q in queue.get("queue", []) if q.get("told_customer") and q["id"] not in elsewhere]
    found = {
        "review pending": pending,
        "approved but not carried out: open a new recall": not_done,
        "carried out without a standing approval": [i for i in carried_out if withdrawn(i)],
        "simulated decisions": [i for i, d in decisions.items() if d["decision"] != "DEFER" and not by_person(d)],
        "not removed": contain.get("still_retrievable", []),
        "customer decision held": held,
        "customer decision waiting for a person": undecided,
        "escalated, waiting for an investigator": apply.get("escalated", []),
        "customer was told the withdrawn claim and not yet corrected": misinformed,
        "past decision that could not be assessed": queue.get("not_assessed", []),
        "correction not published": ["the correction document"] if is_unpublished else [],
        "published correction not identified in Meko": ["the correction document"] if is_unidentified else [],
        "reintroduced": recurrence.get("reintroduced", []),
        "outside this incident's scope": hunt.get("out_of_scope_flagged", []) + recurrence.get("out_of_scope_flagged", []),
        "decision trace that could not be read": (results.get("impact") or {}).get("malformed_traces", []),
        "memory not fully checked": unlisted + (["listing capped"] if capped else []) + [f"{unread} notes in scope not read by the {which} search"
                                                                                                for which, unread in (("first", unread_notes(hunt)), ("second", unread_notes(recurrence))) if unread],
        "kept notes naming the entity, not read by a person": unread("mentions"),
        "new notes naming the entity, not read by a person": unread("new-mentions"),
        "agent still answers wrongly after the correction": [f"{d['agent']}: {d['case']}" for d in (results.get("transfer") or {}).get("decisions", [])
                                                              if d.get("is_correct") is False],
        "promoted learning not found again": [promoted["item"]] if promoted.get("is_promoted") and not promoted.get("is_retrievable") else [],
        "advice before the reported date, date not confirmed by a person": unread("reported-date"),
    }
    still_open = [{"kind": kind, "items": sorted(set(items))} for kind, items in found.items() if items]
    return {"outcome": "PARTIAL" if still_open else "RECOVERED", "open": still_open}
