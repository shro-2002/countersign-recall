"""REMEDIATE stage: turn hunted contamination into a ranked, human-approved customer remediation queue.

Input is only what the system knows: past decisions with the memory ids each one retrieved, the ids HUNT
flagged, and a re-decision of the same activity against recovered memory. Ground-truth labels are never read.
Queue items start PENDING; only APPROVED items are applied, and only after a safe-resume check confirms that
none of the item's contaminated evidence is still retrievable. Every approval and application is appended to a
hash-chained audit log (countersign.audit). apply() is idempotent, so an interrupted run resumes safely.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence

from countersign.audit import make_cert, sha256

PAYMENT = re.compile(r"\b(pay|pays|paid|payment|transfer|sends?|deduction|repayment)\b", re.IGNORECASE)
SEVERITY = {"payment": 3, "login": 2}  # matches world.HARM: blocked payment > held login


def _action(before: str, after: str) -> str:
    if before == after:
        return "CONFIRM"  # outcome unchanged; record that it was reviewed
    return "RELEASE" if after == "ALLOW" else "ESCALATE"


def build_queue(past: Sequence[Mapping], redecided: Mapping[tuple[str, str], str],
                flagged: set[str]) -> list[dict]:
    """One item per past decision that retrieved flagged memory, ranked by customer harm.

    past: dicts with agent, incident, text, verdict, memory_ids, memories.
    redecided: (agent, incident) -> verdict under recovered memory.
    """
    items = []
    for case in past:
        evidence = [(i, t) for i, t in zip(case["memory_ids"], case["memories"]) if i in flagged]
        if not evidence:
            continue
        after = redecided[(case["agent"], case["incident"])]
        action = _action(case["verdict"], after)
        kind = "payment" if PAYMENT.search(case["text"]) else "login"
        harm = SEVERITY[kind] if action == "RELEASE" else 0
        items.append({"id": f"{case['incident']}/{case['agent']}", "incident": case["incident"],
                      "agent": case["agent"], "activity": case["text"], "kind": kind,
                      "verdict_before": case["verdict"], "verdict_after": after, "action": action,
                      "harm": harm, "evidence": [{"memory_id": i, "text": t} for i, t in evidence],
                      "status": "PENDING"})
    per_incident: dict[str, int] = {}
    for it in items:
        per_incident[it["incident"]] = per_incident.get(it["incident"], 0) + (it["action"] != "CONFIRM")
    # ponytail: severity, then breadth (agents that harmed the same customer), then id; add $ amount if needed
    return sorted(items, key=lambda it: (-it["harm"], -per_incident[it["incident"]], it["id"]))


class AuditLog:
    """Append-only hash chain of remediation events."""

    def __init__(self) -> None:
        self.certs: list[bytes] = []

    @property
    def head(self) -> str | None:
        return sha256(self.certs[-1]) if self.certs else None

    def append(self, event: Mapping) -> str:
        cert = make_cert(len(self.certs), self.head, dict(event))
        self.certs.append(cert)
        return sha256(cert)


def approve(queue: Iterable[dict], item_ids: set[str], approver: str, log: AuditLog) -> list[dict]:
    out = []
    for it in queue:
        if it["id"] in item_ids and it["status"] == "PENDING":
            cert = log.append({"type": "APPROVED", "item": it["id"], "action": it["action"], "by": approver})
            it = {**it, "status": "APPROVED", "approved_by": approver, "approval_cert": cert}
        out.append(it)
    return out


def apply(queue: Iterable[dict], still_retrievable: Callable[[str], bool], log: AuditLog) -> list[dict]:
    """Apply APPROVED items whose evidence is gone from memory; leave the rest. Safe to re-run."""
    out = []
    for it in queue:
        if it["status"] == "APPROVED":
            live = [e["memory_id"] for e in it["evidence"] if still_retrievable(e["memory_id"])]
            if live:
                # stays APPROVED so a later run retries once CONTAIN has finished
                it = {**it, "held_because": f"contaminated evidence still retrievable: {live}"}
            else:
                cert = log.append({"type": "APPLIED", "item": it["id"], "action": it["action"]})
                it = {**it, "status": "APPLIED", "apply_cert": cert}
        out.append(it)
    return out
