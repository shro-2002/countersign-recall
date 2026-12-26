"""Failure-injection tests for the recovery orchestrator (no network: stage handlers are fakes)."""

import asyncio
import json

import pytest

from countersign.audit import Checkpoint, sha256, verify_chain
from countersign.orchestrator import (ActionUnreconciled, BudgetExhausted, Context, Orchestrator, Transient, Unauthorized,
                                      WaitingForHuman)


def run(coro):
    return asyncio.run(coro)


def make(tmp_path, handlers, **kw):
    o = Orchestrator(tmp_path / "state.db", handlers, approvers=frozenset({"risk-lead"}), backoff_s=0, **kw)
    o.open_incident("INC-1", {"claim": "DFP-BRAVO-12 is a fraud device"})
    return o


def ok(name):
    async def h(ctx):
        return {"stage": name}
    return h


async def _record(log, item):
    log.append(item)
    return {"done": item}


def test_runs_all_stages_in_order_and_closes(tmp_path):
    seen = []

    def rec(name):
        async def h(ctx):
            seen.append(name)
            return {"n": len(seen)}
        return h
    o = make(tmp_path, {s: rec(s) for s in ("certify", "intake", "hunt")})
    assert run(o.run("INC-1"))["status"] == "CLOSED"
    assert seen == ["intake", "hunt", "certify"]


def test_crash_mid_run_resumes_at_first_unfinished_stage(tmp_path):
    calls = {"hunt": 0}

    async def crashing_hunt(ctx):
        calls["hunt"] += 1
        if calls["hunt"] == 1:
            raise RuntimeError("process killed")
        return {"found": 3}
    o = make(tmp_path, {"intake": ok("intake"), "hunt": crashing_hunt, "certify": ok("certify")})
    assert run(o.run("INC-1"))["status"] == "FAILED"
    o2 = Orchestrator(tmp_path / "state.db", o.handlers, approvers=o.approvers, backoff_s=0)  # new process
    assert o2.next_stage("INC-1") == "hunt"
    assert run(o2.run("INC-1"))["status"] == "CLOSED"
    assert o2.result("INC-1", "hunt") == {"found": 3}


def test_consequential_action_runs_once_even_when_stage_retries(tmp_path):
    executed, state = [], {"failed": False}

    async def purge(ctx):
        await ctx.once("purge:M1", "PURGE", lambda: _record(executed, "M1"))
        if not state["failed"]:
            state["failed"] = True
            raise Transient("Meko timeout after the delete")
        return {"purged": executed}
    o = make(tmp_path, {"contain": purge})
    assert run(o.run("INC-1"))["status"] == "CLOSED"
    assert executed == ["M1"]


def test_pending_action_after_crash_is_reconciled_not_repeated(tmp_path):
    executed = []
    o = make(tmp_path, {"apply": ok("apply")})
    with o.db:  # crash after the action was journaled PENDING but before DONE
        o.db.execute("insert into actions values (?,?,?,?,?)", ("INC-1:release:C1", "INC-1", "RELEASE", "PENDING", None))

    async def check():
        return {"released": "C1", "reconciled": True}  # the side effect is visible in the target system
    ctx = Context(o, "INC-1", {}, {})
    assert run(ctx.once("release:C1", "RELEASE", lambda: _record(executed, "C1"), check=check))["reconciled"]
    assert executed == []


def test_transient_failures_are_bounded_then_fail_resumably(tmp_path):
    attempts = []

    async def flaky(ctx):
        attempts.append(1)
        raise Transient("Meko 503")
    o = make(tmp_path, {"hunt": flaky}, retries=3)
    assert run(o.run("INC-1"))["status"] == "FAILED" and len(attempts) == 3
    assert o.status("INC-1")["status"] == "FAILED" and o.next_stage("INC-1") == "hunt"


def test_timeout_counts_as_transient(tmp_path):
    async def slow(ctx):
        await asyncio.sleep(1)
    o = make(tmp_path, {"hunt": slow}, retries=2, timeout_s=0.05)
    assert run(o.run("INC-1"))["status"] == "FAILED"
    assert o.status("INC-1")["steps"][0]["attempts"] == 2


def test_waits_for_human_then_continues_after_authorized_approval(tmp_path):
    async def gate(ctx):
        approved = ctx.approved()
        if "Q1" not in approved:
            raise WaitingForHuman("approve Q1")
        return {"approved_by": approved["Q1"]["approver"]}
    o = make(tmp_path, {"approval": gate, "apply": ok("apply")})
    assert run(o.run("INC-1"))["status"] == "WAITING"
    with pytest.raises(Unauthorized):
        o.approve("INC-1", ["Q1"], "intern")
    assert run(o.run("INC-1"))["status"] == "WAITING"  # the rejected approval changed nothing
    o.approve("INC-1", ["Q1"], "risk-lead")
    assert run(o.run("INC-1"))["status"] == "CLOSED"
    assert o.result("INC-1", "approval") == {"approved_by": "risk-lead"}


def test_budget_exhaustion_pauses_instead_of_failing(tmp_path):
    async def costly(ctx):
        raise BudgetExhausted("$10 checkpoint")
    o = make(tmp_path, {"correct": costly})
    assert run(o.run("INC-1"))["status"] == "PAUSED" and o.status("INC-1")["status"] == "PAUSED"


def test_audit_chain_verifies_and_records_rejected_approval(tmp_path):
    o = make(tmp_path, {"intake": ok("intake")})
    with pytest.raises(Unauthorized):
        o.approve("INC-1", ["Q9"], "mallory")
    run(o.run("INC-1"))
    chain = o.chain("INC-1")
    certs = verify_chain(Checkpoint(o.head("INC-1"), len(chain)), {sha256(c): c for c in chain}.get)
    types = [c["event"]["type"] for c in certs]
    assert types[:2] == ["INCIDENT_OPENED", "APPROVAL_REJECTED"] and "STAGE_DONE" in types
    assert json.loads(chain[1])["event"]["approver"] == "mallory"


def test_reject_overrides_approve_but_not_the_reverse(tmp_path):
    o = make(tmp_path, {"intake": ok("intake")})
    o.approve("INC-1", ["Q1"], "risk-lead", "APPROVE")
    o.approve("INC-1", ["Q1"], "risk-lead", "REJECT")
    o.approve("INC-1", ["Q1"], "risk-lead", "APPROVE")
    ctx = Context(o, "INC-1", {}, {})
    assert ctx.decisions()["Q1"]["decision"] == "REJECT" and ctx.approved() == {}


def test_interrupted_action_without_check_fails_closed(tmp_path):
    executed = []
    o = make(tmp_path, {"apply": ok("apply")})
    with o.db:
        o.db.execute("insert into actions values (?,?,?,?,?)", ("INC-1:release:C2", "INC-1", "RELEASE", "PENDING", None))
    ctx = Context(o, "INC-1", {}, {})
    with pytest.raises(ActionUnreconciled):
        run(ctx.once("release:C2", "RELEASE", lambda: _record(executed, "C2")))
    assert executed == []


def test_late_rejection_is_recorded_as_after_execution(tmp_path):
    o = make(tmp_path, {"apply": ok("apply")})
    o.approve("INC-1", ["INC-1/agent"], "risk-lead", "APPROVE")
    with o.db:
        o.db.execute("insert into actions values (?,?,?,?,?)", ("INC-1:release:INC-1/agent", "INC-1", "RELEASE", "DONE", "{}"))
    out = o.approve("INC-1", ["INC-1/agent"], "risk-lead", "REJECT")
    last = json.loads(o.chain("INC-1")[-1])["event"]
    assert last["after_execution"] == ["INC-1/agent"]
    assert out["after_execution"] == ["INC-1/agent"]  # the caller is told the release already ran


def test_defer_authorises_nothing_and_can_be_decided_later(tmp_path):
    o = make(tmp_path, {"intake": ok("intake")})
    o.approve("INC-1", ["Q1", "Q2", "Q3"], "risk-lead", "DEFER")
    ctx = Context(o, "INC-1", {}, {})
    assert ctx.approved() == {} and {d["decision"] for d in ctx.decisions().values()} == {"DEFER"}
    o.approve("INC-1", ["Q1"], "risk-lead", "APPROVE")
    o.approve("INC-1", ["Q2"], "risk-lead", "REJECT")
    o.approve("INC-1", ["Q1", "Q2"], "risk-lead", "DEFER")  # a later defer does not undo a decision
    assert {i: d["decision"] for i, d in ctx.decisions().items()} == {"Q1": "APPROVE", "Q2": "REJECT", "Q3": "DEFER"}
    with pytest.raises(ValueError):
        o.approve("INC-1", ["Q3"], "risk-lead", "MAYBE")
