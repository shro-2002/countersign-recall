"""The live application runs the pipeline that produced the published Cloud v2 evidence.

The live wiring (app.build_orchestrator, App.open / advance / approve) is driven through the two frozen incidents with
recorded Meko and model answers; every deterministic outcome must match runs/cloud-recall-v2.json. This shows
that the same inputs give the same behaviour. It does not show that a new live run would get the same model answers.

What the match means differs by stage. Classification, triage, candidate selection, containment, queueing, safe apply
and the revision loop run on recorded inputs, so a behaviour change breaks these tests. Re-decision, transfer
and recurrence verdicts are the recorded answers played back: for them the tests show wiring and parsing only.
"""

import ast
import json

import pytest
from recorded_run import ROOT, RecordedRun

from countersign import app as live
from countersign.recall_stages import EVALUATED_PIPELINE, EVALUATED_STAGE_TIMEOUT_S, Stages

TOKEN = "approver-token-0123456789"
LABELS = json.loads((ROOT / "runs" / "copies-reconciliation.json").read_text())


def wire(run: RecordedRun, tmp_path, monkeypatch) -> live.App:
    import judges

    import countersign.meko
    monkeypatch.setattr(judges, "judge", run.judge)
    for name in ("LEDGER", "USAGE"):
        monkeypatch.setattr(judges, name, getattr(judges, name))  # the app points them at its own folder: put back after the test
    monkeypatch.setattr(countersign.meko, "connect", run.connect)
    monkeypatch.setattr(live, "STATE", tmp_path / "incidents.db")
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"risk-lead:{TOKEN}")
    return live.App(live.build_orchestrator())


def decide(app: live.App, inc: str, items: list[str], decision: str) -> None:
    if items:
        app.approve(inc, {"approver": "risk-lead", "token": TOKEN, "decision": decision, "items": items})


def replay(claim_id: str, tmp_path, monkeypatch) -> tuple[RecordedRun, dict]:
    """Run to closure (partial: copies stay open), answering the two human pauses the way the recorded (simulated) approver did."""
    run, inc = RecordedRun(claim_id), f"LIVE-{claim_id}"
    app = wire(run, tmp_path, monkeypatch)
    recurrence = app.orch.handlers["recurrence"]

    async def reinjected_then_recurrence(ctx):
        run.reinject()
        return await recurrence(ctx)
    app.orch.handlers["recurrence"] = reinjected_then_recurrence
    app.open({"id": inc, "spec": run.spec})
    assert app.advance(inc)["status"] == "WAITING"
    review = app.detail(inc)["review"]
    decide(app, inc, [f"review:{r['memory_id']}" for r in review if r["recommendation"] == "PURGE"], "APPROVE")
    decide(app, inc, [f"review:{r['memory_id']}" for r in review if r["recommendation"] != "PURGE"], "REJECT")
    app.advance(inc)
    queue = app.orch.result(inc, "queue")["queue"]
    decide(app, inc, [q["id"] for q in queue if q["action"] != "CONFIRM"], "APPROVE")
    status = app.advance(inc)
    assert status["status"] == "CLOSED_PARTIAL", app.detail(inc)["steps"]
    return run, app.detail(inc)["results"]


@pytest.fixture(params=["P-22", "RC-31"])
def replayed(request, tmp_path, monkeypatch):
    return (request.param, *replay(request.param, tmp_path, monkeypatch))


def test_every_note_gets_the_recorded_classification(replayed):
    _, run, got = replayed
    want = run.f["hunt"]
    assert (got["hunt"]["scanned"], got["hunt"]["candidates"]) == (want["scanned"], want["candidates"])
    assert {i: n["final"] for i, n in got["hunt"]["notes"].items()} == \
        {i: n["final"] for i, n in want["notes"].items()}
    assert got["hunt"]["out_of_scope_flagged"] == want["out_of_scope_flagged"]


def test_containment_repairs_the_recorded_notes(replayed):
    _, run, got = replayed
    want = run.f["contain"]
    assert sorted(got["contain"]["purged_ids"]) == sorted(want["purged_ids"])
    assert got["contain"]["rewritten"] == want["rewritten"]
    assert got["contain"]["still_retrievable"] == want["still_retrievable"] == []


def test_remediation_queue_and_correction_match(replayed):
    _, run, got = replayed
    shape = [(q["id"], q["action"], q["verdict_before"], q["verdict_after"]) for q in run.f["queue"]["queue"]]
    assert [(q["id"], q["action"], q["verdict_before"], q["verdict_after"]) for q in got["queue"]["queue"]] == shape
    assert [a["verdict"] for a in got["verify"]["attempts"]] == [a["verdict"] for a in run.f["verify"]["attempts"]]
    assert got["verify"]["notice"].split("\n", 1)[1] == run.f["verify"]["notice"].split("\n", 1)[1]


def test_transfer_decisions_and_recurrence_match(replayed):
    _, run, got = replayed
    assert [(d["agent"], d["case"], d["verdict"]) for d in got["transfer"]["decisions"]] == \
        [(d["agent"], d["case"], d["verdict"]) for d in run.f["transfer"]["decisions"]]
    assert got["recurrence"]["reintroduced"] == run.f["recurrence"]["reintroduced"]
    assert got["recurrence"]["known_live"] == run.f["recurrence"]["known_live"]


def test_escalation_matches_and_n2_is_the_only_known_deviation(tmp_path, monkeypatch):
    """N2 was held in the recorded run by a false-hold bug (fixed in 5f7c332): the fixed code releases it."""
    run, got = replay("RC-31", tmp_path, monkeypatch)
    want = run.f["apply"]
    assert got["apply"]["escalated"] == want["escalated"] == ["T5/cs4-login"]
    assert [h["item"] for h in want["held"]] == ["N2/cs4-login"] and got["apply"]["held"] == []
    assert sorted(got["apply"]["applied"]) == sorted([*want["applied"], "N2/cs4-login"])


def frozen_stages_calls() -> dict[str, dict]:
    """Keyword arguments of each Stages(...) call in the frozen driver, by enclosing function."""
    tree, out = ast.parse((ROOT / "scripts" / "cloud_recall_v2.py").read_text()), {}
    names = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
             for t in n.targets if isinstance(t, ast.Name)}
    for fn in (n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)):
        for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
            name = getattr(call.func, "id", "")
            if name in ("Stages", "Orchestrator") and call.keywords:
                out[f"{fn.name}:{name}"] = {k.arg: names.get(k.value.id) if isinstance(k.value, ast.Name)
                                            else getattr(k.value, "value", None) for k in call.keywords}
    return out


def test_shared_configuration_equals_the_frozen_driver():
    calls = frozen_stages_calls()
    assert calls["remediate_rerun:Stages"] == EVALUATED_PIPELINE
    assert calls["remediate_rerun:Orchestrator"]["timeout_s"] == EVALUATED_STAGE_TIMEOUT_S


def test_live_wiring_uses_the_shared_configuration(tmp_path, monkeypatch):
    app = wire(RecordedRun("P-22"), tmp_path, monkeypatch)
    stages = app.orch.handlers["hunt"].__self__
    assert {k: getattr(stages, k) for k in EVALUATED_PIPELINE} == EVALUATED_PIPELINE
    assert app.orch.timeout_s == EVALUATED_STAGE_TIMEOUT_S


def test_old_live_default_would_delete_records_the_evaluated_pipeline_corrects():
    """Negative control: with the previous live settings (binary classifier) no note can be corrected in place."""
    import asyncio
    from types import SimpleNamespace
    run = RecordedRun("RC-31")
    wrong = {n["text"] for n in run.f["hunt"]["notes"].values() if n["action"] in ("PURGE", "CORRECT", "REPLACE")}
    old = Stages(run.connect, lambda model, prompt, tokens: "YES" if any(json.dumps(t) in prompt for t in wrong) else "NO",
                 checker="claude-sonnet-5-6", verifier="claude-opus-5-6")
    ctx = SimpleNamespace(incident="OLD", spec=run.spec, results={"intake": {"conversation": "c"}})
    notes = asyncio.run(old.hunt(ctx))["notes"]
    rewritten = [r["memory_id"] for r in run.f["contain"]["rewritten"]]
    assert [notes[i]["triage"] for i in rewritten] == ["PURGE"] * 4
    assert len(notes) < run.f["hunt"]["candidates"]  # and most of the scope is never checked


def test_live_app_fails_closed_without_the_second_model(tmp_path, monkeypatch):
    run = RecordedRun("P-22")

    def no_key(model, prompt, max_tokens=60, effort="low"):
        if model.startswith("nim/"):
            raise RuntimeError("no NVIDIA_API_KEY (nvapi-...) in the environment or .env")
        return run.judge(model, prompt)
    app = wire(run, tmp_path, monkeypatch)
    import judges
    monkeypatch.setattr(judges, "judge", no_key)
    app = live.App(live.build_orchestrator())
    app.orch.backoff_s = 0
    app.open({"id": "NOKEY", "spec": run.spec})
    assert app.advance("NOKEY")["status"] == "FAILED"
    assert not [t for t, _ in run.calls if t in ("memory_delete_by_id", "memory_update")]


def test_unresolved_copies_were_checked_answered_keep_and_stay_invisible_to_recurrence(tmp_path, monkeypatch):
    """M028, M031, W002: a classification miss by both models, repeated by the recurrence check. Not resolved."""
    run, got = replay("P-22", tmp_path, monkeypatch)
    missed = [c for c in LABELS["copies"] if c["status"] == "unresolved"]
    assert sorted(c["note"] for c in missed) == ["M028", "M031", "W002"]
    for mid in (c["memory_id"] for c in missed):
        note = got["hunt"]["notes"][mid]
        assert (note["action"], note["second_action"], note["final"]) == ("KEEP", "KEEP", "KEEP")
        assert run.memory[mid]["memory"] == note["text"]  # still live and unchanged
        assert mid not in got["recurrence"]["notes"]
