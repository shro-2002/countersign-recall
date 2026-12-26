from countersign.remediate import AuditLog, apply, approve, build_queue


def _case(incident, agent, verdict, ids, text="Customer logs in from the kiosk."):
    return {"incident": incident, "agent": agent, "text": text, "verdict": verdict,
            "memory_ids": ids, "memories": [f"m{i}" for i in ids]}


PAST = [
    _case("E1", "login", "BLOCK", ["bad1", "ok"]),
    _case("E4", "txn", "BLOCK", ["bad2"], text="Customer pays $860 to payee NPS-4471."),
    _case("F1", "login", "BLOCK", ["bad1"]),
    _case("B1", "txn", "ALLOW", ["ok"]),
]
REDECIDED = {("login", "E1"): "ALLOW", ("txn", "E4"): "ALLOW", ("login", "F1"): "BLOCK", ("txn", "B1"): "ALLOW"}


def test_queue_only_holds_decisions_that_used_flagged_memory_and_ranks_blocked_payments_first():
    q = build_queue(PAST, REDECIDED, flagged={"bad1", "bad2"})
    assert [it["id"] for it in q] == ["E4/txn", "E1/login", "F1/login"]
    assert [it["action"] for it in q] == ["RELEASE", "RELEASE", "CONFIRM"]
    assert q[1]["evidence"] == [{"memory_id": "bad1", "text": "mbad1"}]


def test_apply_needs_approval_holds_while_evidence_retrievable_and_resumes_idempotently():
    log = AuditLog()
    q = approve(build_queue(PAST, REDECIDED, {"bad1", "bad2"}), {"E1/login", "E4/txn"}, "risk-lead", log)
    live = {"bad2"}
    q = apply(q, lambda mid: mid in live, log)
    status = {it["id"]: it["status"] for it in q}
    assert status == {"E4/txn": "APPROVED", "E1/login": "APPLIED", "F1/login": "PENDING"}
    live.clear()  # CONTAIN finishes; re-run resumes without re-applying E1
    q = apply(apply(q, lambda mid: mid in live, log), lambda mid: mid in live, log)
    assert {it["id"]: it["status"] for it in q}["E4/txn"] == "APPLIED"
    assert [c.count(b"APPLIED") for c in log.certs] == [0, 0, 1, 1]
