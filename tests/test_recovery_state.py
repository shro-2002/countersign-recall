"""An incident is only 'recovered' when nothing is left open, and a simulated decision is never shown as a person's."""

import asyncio
import json

import pytest
from recorded_run import RecordedRun
from test_parity import TOKEN, replay, wire

from countersign.audit import Checkpoint, sha256, verify_chain
from countersign.orchestrator import Orchestrator, WaitingForHuman
from countersign.recovery import recovery_state


def results(**changes) -> dict:
    base = {"hunt": {"out_of_scope_flagged": [], "mentions": [], "listing_capped": False, "unlisted_hits": []},
            "impact": {"reviewed": {}, "purge": [], "unresolved": []},
            "contain": {"purged_ids": [], "still_retrievable": [], "rewrite_held_for_review": []},
            "apply": {"held": []},
            "recurrence": {"reintroduced": [], "new_mentions": [], "out_of_scope_flagged": [], "listing_capped": False,
                           "unlisted_hits": []}}
    for path, value in changes.items():
        stage, key = path.split("__")
        base[stage] = {**base.get(stage, {}), key: value}
    return base


def person(decision: str) -> dict:
    return {"approver": "ana", "decision": decision, "mode": "authenticated"}


def simulated(decision: str) -> dict:
    return {"approver": "simulated-risk-lead", "decision": decision, "mode": "simulated"}


def kinds(state: dict) -> set[str]:
    return {o["kind"] for o in state["open"]}


def test_nothing_open_is_recovered():
    assert recovery_state(results(), {}) == {"outcome": "RECOVERED", "open": []}


@pytest.mark.parametrize("change, kind", [
    ({"impact__unresolved": ["n"]}, "review pending"),
    ({"contain__rewrite_held_for_review": [{"memory_id": "n"}]}, "review pending"),
    ({"contain__still_retrievable": ["n"]}, "not removed"),
    ({"apply__held": [{"item": "N2/login"}]}, "customer decision held"),
    ({"recurrence__reintroduced": ["n"]}, "reintroduced"),
    ({"recurrence__out_of_scope_flagged": ["n"]}, "outside this incident's scope"),
    ({"hunt__listing_capped": True}, "memory not fully checked"),
    ({"hunt__mentions": ["n"]}, "kept notes naming the entity, not read by a person"),
    ({"recurrence__new_mentions": ["n"]}, "new notes naming the entity, not read by a person"),
    ({"publish__document": {"status": "failed", "document_id": None}}, "correction not published"),
    ({"publish__document": {"status": "completed", "document_id": None}}, "published correction not identified in Meko"),
])
def test_every_kind_of_unfinished_work_keeps_the_incident_partial(change, kind):
    state = recovery_state(results(**change), {})
    assert state["outcome"] == "PARTIAL" and kinds(state) == {kind}


def test_a_note_kept_by_a_simulated_reviewer_is_still_pending_and_a_real_decision_settles_it():
    left = results(impact__reviewed={"n": "KEEP"})
    assert kinds(recovery_state(left, {"review:n": simulated("REJECT")})) == {"review pending", "simulated decisions"}
    assert recovery_state(left, {"review:n": person("REJECT")})["outcome"] == "RECOVERED"


def test_decisions_stored_before_modes_existed_do_not_count_as_a_persons():
    old = {"approver": "ana", "decision": "REJECT", "mode": None}
    assert "simulated decisions" in kinds(recovery_state(results(impact__reviewed={"n": "KEEP"}), {"review:n": old}))


@pytest.mark.parametrize("decision", ["DEFER", "REJECT"])
@pytest.mark.parametrize("done, item", [({"contain__purged_ids": ["n"]}, "review:n"), ({"apply__applied": ["N2"]}, "N2")])
def test_work_already_carried_out_needs_a_standing_approval(done, item, decision):
    assert kinds(recovery_state(results(**done), {item: person(decision)})) == \
        {"carried out without a standing approval"}
    assert recovery_state(results(**done), {item: person("APPROVE")})["outcome"] == "RECOVERED"


def test_a_release_approved_after_the_apply_stage_is_not_reported_as_done():
    """Simulated REJECT during the run, a person's APPROVE after closure: nothing was released."""
    late = results(queue__queue=[{"id": "N2", "action": "RELEASE"}, {"id": "R1", "action": "CONFIRM"}])
    assert kinds(recovery_state(late, {"N2": person("APPROVE")})) == {"approved but not carried out: open a new recall"}
    assert recovery_state(late, {"N2": person("REJECT")})["outcome"] == "RECOVERED"
    done = {**late, "apply": {"applied": ["N2"], "held": []}}
    assert recovery_state(done, {"N2": person("APPROVE")})["outcome"] == "RECOVERED"


@pytest.mark.parametrize("decisions", [{}, {"N2": person("DEFER")}, {"N2": simulated("DEFER")}])
def test_a_customer_decision_nobody_settled_stays_open(decisions):
    """Reachable: a simulated REJECT during the run, replaced by a person's DEFER after closure."""
    waiting = results(queue__queue=[{"id": "N2", "action": "RELEASE"}])
    assert kinds(recovery_state(waiting, decisions)) == {"customer decision waiting for a person"}


def test_a_late_purge_approval_stays_open_until_it_is_carried_out():
    state = recovery_state(results(impact__reviewed={"n": "KEEP"}), {"review:n": person("APPROVE")})
    assert kinds(state) == {"approved but not carried out: open a new recall"}


# ---- orchestrator ------------------------------------------------------------------------------------------------
def orchestrator(tmp_path) -> Orchestrator:
    async def impact(ctx):
        if (ctx.decisions().get("review:n") or {}).get("decision") not in ("APPROVE", "REJECT"):
            raise WaitingForHuman("review:n")
        return results()["impact"] | {"reviewed": {"n": "KEEP"}}

    def stage(name):
        async def run(ctx):
            return results()[name]
        return run
    handlers = {s: stage(s) for s in ("hunt", "contain", "apply", "recurrence")} | {"impact": impact}
    return Orchestrator(tmp_path / "s.db", handlers, approvers=frozenset({"ana", "sim"}), backoff_s=0,
                        recovery=recovery_state)


def close(o: Orchestrator) -> str:
    return asyncio.run(o.run("I"))["status"]


def test_pending_review_is_visible_then_simulated_closure_is_partial_then_a_person_settles_it(tmp_path):
    o = orchestrator(tmp_path)
    o.open_incident("I", {})
    assert close(o) == "WAITING"
    o.approve("I", ["review:n"], "sim", "REJECT")  # in-process call, no token checked: simulated by definition
    assert close(o) == "CLOSED_PARTIAL"
    assert "review pending" in kinds(o.status("I")["recovery"])
    o.approve("I", ["review:n"], "ana", "REJECT", authenticated=True)
    assert o.status("I")["status"] == "CLOSED" and o.status("I")["recovery"]["outcome"] == "RECOVERED"


def test_a_simulated_decision_never_replaces_an_authenticated_one(tmp_path):
    o = orchestrator(tmp_path)
    o.open_incident("I", {})
    o.approve("I", ["review:n"], "ana", "APPROVE", authenticated=True)
    assert o.approve("I", ["review:n"], "sim", "REJECT")["ignored"] == ["review:n"]


def test_the_audit_chain_keeps_every_reviewer_decision_with_who_and_how(tmp_path):
    o = orchestrator(tmp_path)
    o.open_incident("I", {})
    close(o)
    o.approve("I", ["review:n"], "sim", "DEFER")
    o.approve("I", ["review:n"], "sim", "REJECT")
    close(o)
    o.approve("I", ["review:n"], "ana", "REJECT", authenticated=True)
    chain = o.chain("I")
    store = {sha256(c): c for c in chain}
    events = [c["event"] for c in verify_chain(Checkpoint(o.head("I"), len(chain)), store.get)]
    assert [(e["approver"], e["decision"], e["mode"], e["items"]) for e in events if e["type"] == "APPROVAL"] == [
        ("sim", "DEFER", "simulated", ["review:n"]), ("sim", "REJECT", "simulated", ["review:n"]),
        ("ana", "REJECT", "authenticated", ["review:n"])]
    assert [e["status"] for e in events if e["type"] == "INCIDENT_CLOSED"] == ["CLOSED_PARTIAL", "CLOSED"]


def test_status_change_and_approval_commit_together(tmp_path, monkeypatch):
    o = orchestrator(tmp_path)
    o.open_incident("I", {})
    o.approve("I", ["review:n"], "sim", "REJECT")
    close(o)
    append = o._append

    def crash_on_closure(incident, event):
        if event["type"] == "INCIDENT_CLOSED":
            raise OSError("crash")
        return append(incident, event)
    monkeypatch.setattr(o, "_append", crash_on_closure)
    with pytest.raises(OSError):
        o.approve("I", ["review:n"], "ana", "REJECT", authenticated=True)
    assert o.decisions("I")["review:n"]["mode"] == "simulated"  # rolled back as one unit


def test_an_incident_closed_by_older_code_is_re_examined_when_the_app_starts(tmp_path):
    o = orchestrator(tmp_path)
    o.recovery = None  # the older rule: every stage ran, so CLOSED
    o.open_incident("I", {})
    o.approve("I", ["review:n"], "sim", "REJECT")
    assert close(o) == "CLOSED"
    again = orchestrator(tmp_path)
    assert again.status("I")["status"] == "CLOSED_PARTIAL"
    assert json.loads(again.chain("I")[-1])["event"]["status"] == "CLOSED_PARTIAL"


def test_a_database_from_before_modes_existed_still_opens(tmp_path):
    import sqlite3
    db = sqlite3.connect(tmp_path / "s.db")
    db.execute("create table approvals (incident text, item text, approver text, decision text, at real, "
               "primary key (incident, item))")
    db.execute("insert into approvals values ('I','review:n','ana','REJECT',1)")
    db.commit()
    db.close()
    o = orchestrator(tmp_path)
    o.open_incident("I", {})
    assert close(o) == "CLOSED_PARTIAL"  # how that decision was made is unknown, so it is not a person's


# ---- the live application --------------------------------------------------------------------------------------------
def test_recorded_incidents_close_as_partial_with_their_open_items_in_the_certificate(tmp_path, monkeypatch):
    run, got = replay("P-22", tmp_path, monkeypatch)
    cert = got["certify"]["certificate"]
    assert cert["outcome"] == "PARTIAL"
    assert {"outside this incident's scope", "reintroduced"} <= {o["kind"] for o in cert["open"]}
    assert {d["mode"] for d in cert["decisions"]} == {"authenticated"} and len(cert["decisions"]) == 24


def test_the_approval_api_needs_a_valid_token_and_records_it_as_authenticated(tmp_path, monkeypatch):
    from countersign.orchestrator import Unauthorized
    run = RecordedRun("P-22")
    app = wire(run, tmp_path, monkeypatch)
    app.open({"id": "I", "spec": run.spec})
    app.advance("I")
    item = f"review:{app.detail('I')['review'][0]['memory_id']}"
    for body in ({"approver": "risk-lead", "token": "guess"}, {"approver": "simulated-risk-lead", "token": TOKEN},
                 {"approver": "risk-lead", "token": TOKEN[:-1]}):
        with pytest.raises(Unauthorized):
            app.approve("I", {**body, "decision": "APPROVE", "items": [item], "mode": "authenticated"})
    assert app.detail("I")["decisions"] == {}
    app.approve("I", {"approver": "risk-lead", "token": TOKEN, "decision": "APPROVE", "items": [item]})
    assert app.detail("I")["decisions"][item]["mode"] == "authenticated"
    assert json.loads(app.orch.chain("I")[-1])["event"]["mode"] == "authenticated"


def test_a_person_can_sign_off_the_reading_list_but_only_when_there_is_one(tmp_path, monkeypatch):
    run = RecordedRun("P-22")
    app = wire(run, tmp_path, monkeypatch)
    app.open({"id": "I", "spec": run.spec})
    body = {"approver": "risk-lead", "token": TOKEN, "decision": "APPROVE", "items": ["mentions"]}
    with pytest.raises(ValueError):
        app.approve("I", body)
    app.advance("I")
    with pytest.raises(ValueError):  # a REJECT is final and could never be signed off afterwards
        app.approve("I", {**body, "decision": "REJECT"})
    assert app.approve("I", body)["stored"] == ["mentions"]
