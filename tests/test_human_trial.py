"""The human-approval trial harness records each decision and its consequence in a verifiable chain (automated
stand-in for the reviewer; this test is not, and is never reported as, a human approval)."""

import argparse
import asyncio
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import human_approval_trial as trial  # noqa: E402
from test_app import call  # noqa: E402

from countersign.app import App, make_handler  # noqa: E402


def test_trial_records_decisions_and_consequences(tmp_path, monkeypatch):
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", "automated-test:0123456789abcdef0123")
    orch = trial.orchestrator(tmp_path / "t.db", frozenset({"automated-test"}))
    orch.open_incident(trial.INCIDENT, {"demo": True})
    assert asyncio.run(orch.run(trial.INCIDENT))["status"] == "WAITING"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(orch)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, creds = f"http://127.0.0.1:{srv.server_address[1]}", {"approver": "automated-test",
                                                               "token": "0123456789abcdef0123"}
    try:
        approve = f"/api/incidents/{trial.INCIDENT}/approve"
        assert call(base, approve, {**creds, "items": ["HT-CONFIRM"]})[0] == 400  # nothing to decide there
        assert call(base, approve, {**creds, "items": ["HT-RELEASE"], "token": "wrong-token-xxxxxxxx"})[0] == 403
        assert call(base, approve, {**creds, "items": ["HT-RELEASE"], "decision": "DEFER"})[0] == 200
        assert asyncio.run(orch.run(trial.INCIDENT))["status"] == "WAITING"  # DEFER keeps it waiting
        assert call(base, approve, {**creds, "items": ["HT-RELEASE"], "decision": "APPROVE"})[0] == 200
        assert call(base, approve, {**creds, "items": ["HT-ESCALATE"], "decision": "REJECT"})[0] == 200
    finally:
        srv.shutdown()
    assert asyncio.run(orch.run(trial.INCIDENT))["status"] == "CLOSED"
    out = trial.verify(orch)
    assert out["chain_ok"] and out["apply"] == {"released": ["HT-RELEASE"], "escalated": [],
                                                "not_actioned": ["HT-ESCALATE"]}
    assert any(e.get("approver") == "automated-test" for e in out["approval_events"])
    assert len(out["approval_events"]) >= 3  # bad token, DEFER, APPROVE, REJECT are all audited
    assert [a["kind"] for a in out["actions"]] == ["RELEASE"]


def options(**changed) -> argparse.Namespace:
    return argparse.Namespace(**{"reviewer": "R1", "builder": "no", "witnessed_by": "F1", "answer_seconds": 74,
                                 "answer_points": 3, "checks_correct": 5, **changed})


def decided_by(reviewer: str, authenticated: bool) -> None:
    orch = trial.orchestrator(trial.state_file(reviewer), frozenset({reviewer}))
    orch.open_incident(trial.INCIDENT, {"demo": True})
    asyncio.run(orch.run(trial.INCIDENT))
    orch.approve(trial.INCIDENT, ["HT-RELEASE"], reviewer, "APPROVE", authenticated=authenticated)
    orch.approve(trial.INCIDENT, ["HT-ESCALATE"], reviewer, "REJECT", authenticated=authenticated)


def test_only_decisions_made_with_the_token_can_be_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(trial, "STATE_DIR", tmp_path)
    decided_by("R1", authenticated=True)
    decided_by("R2", authenticated=False)
    row = trial.record(options())
    assert row["decisions"] == {"HT-RELEASE": "APPROVE", "HT-ESCALATE": "REJECT"} and row["status"] == "CLOSED"
    for reviewer in ("R2", "R3"):  # a scripted decision, and a trial that never ran
        with pytest.raises(SystemExit):
            trial.record(options(reviewer=reviewer))
    with pytest.raises(SystemExit):
        trial.state_file("Jane Doe")


def test_results_count_an_answer_only_if_it_is_complete_and_in_time():
    row = {"builder": False, "answer_points": 3, "answer_seconds": 74}
    out = {}
    for reviewer, change in (("R1", {}), ("R2", {"answer_seconds": 121}), ("R3", {"answer_points": 2, "builder": True}),
                             ("R1", {"answer_seconds": 80})):
        out = trial.add_result(out, {**row, "reviewer": reviewer, **change})
    assert [r["reviewer"] for r in out["reviewers"]] == ["R1", "R2", "R3"]
    assert (out["explained_within_2_minutes"], out["outside_the_team"]) == ("1/3", 2)
