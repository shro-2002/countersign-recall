"""Smoke test of the live app over HTTP with fake stage handlers (no Meko, no model calls)."""

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from countersign.app import App, make_handler
from countersign.orchestrator import Orchestrator, WaitingForHuman


@pytest.fixture()
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", "risk-lead:correct-horse-battery-1")
    monkeypatch.setenv("COUNTERSIGN_OPERATOR_TOKEN", "operator-token-0123456789")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-secret-should-never-leak")

    async def intake(ctx):
        return {"ok": True}

    async def approval(ctx):
        if "Q1" not in ctx.decisions():
            raise WaitingForHuman("approve Q1")
        return {"approved": list(ctx.approved())}
    async def queue(ctx):
        return {"queue": [{"id": "Q1", "action": "RELEASE"}, {"id": "Q2", "action": "CONFIRM"},
                          {"id": "Q3", "action": "ESCALATE"}]}
    orch = Orchestrator(tmp_path / "s.db", {"intake": intake, "queue": queue, "approval": approval},
                        approvers=frozenset({"risk-lead"}), backoff_s=0)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(orch)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def call(base, path, body=None, headers=None, op="operator-token-0123456789"):
    h = {"Content-Type": "application/json", "X-Countersign-Operator": op, **(headers or {})}
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers=h, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_lifecycle_over_http_with_token_gated_approval(server):
    assert json.loads(call(server, "/health")[1])["ok"]
    assert call(server, "/api/incidents", {"id": "INC-7", "spec": {"claim": {}}})[0] == 201
    assert json.loads(call(server, "/api/incidents/INC-7/advance", {})[1])["status"] == "WAITING"
    bad = call(server, "/api/incidents/INC-7/approve", {"approver": "risk-lead", "token": "guess", "items": ["Q1"]})
    assert bad[0] == 403
    good = call(server, "/api/incidents/INC-7/approve",
                {"approver": "risk-lead", "token": "correct-horse-battery-1", "items": ["Q1"]})
    assert good[0] == 200
    assert json.loads(call(server, "/api/incidents/INC-7/advance", {})[1])["status"] == "CLOSED"
    detail = json.loads(call(server, "/api/incidents/INC-7")[1])
    assert detail["results"]["approval"] == {"approved": ["Q1"]}


def test_pages_and_errors_never_expose_secrets(server):
    pages = [call(server, p)[1] for p in ("/", "/operate", "/replay", "/health", "/api/incidents", "/api/incidents/nope")]
    assert call(server, "/api/incidents/nope")[0] == 404
    assert call(server, "/api/incidents", {"id": "bad id!", "spec": {}})[0] == 400
    for body in pages:
        assert b"sk-ant" not in body and b"correct-horse" not in body
    assert b"2-minute walkthrough" in pages[0]  # the console is served at /


def test_cross_site_and_rebinding_requests_are_refused(server):
    body = {"id": "INC-8", "spec": {}}
    assert call(server, "/api/incidents", body, {"Origin": "https://evil.example"})[0] == 403
    assert call(server, "/api/incidents", body, {"Host": "evil.example:80"})[0] == 403
    assert call(server, "/api/incidents", body, {"Content-Type": "text/plain"})[0] == 415
    assert call(server, "/api/incidents", body, op="wrong-operator-token")[0] == 403
    assert call(server, "/api/incidents", body)[0] == 201


def test_approval_only_for_items_the_incident_is_waiting_on(server):
    assert call(server, "/api/incidents", {"id": "INC-9", "spec": {"claim": {}}})[0] == 201
    call(server, "/api/incidents/INC-9/advance", {})
    creds = {"approver": "risk-lead", "token": "correct-horse-battery-1"}
    for items in (["E4/cs4-login"], ["Q2"], ["Q1", "INC-OTHER/item"]):  # recorded row, confirmation, mixed
        assert call(server, "/api/incidents/INC-9/approve", {**creds, "items": items})[0] == 400
    assert call(server, "/api/incidents/INC-9/approve", {**creds, "items": ["Q1"], "decision": "DEFER"})[0] == 200
    assert call(server, "/api/incidents/INC-9/approve", {**creds, "items": ["Q1"], "decision": "REJECT"})[0] == 200
    late = call(server, "/api/incidents/INC-9/approve", {**creds, "items": ["Q1"], "decision": "APPROVE"})
    assert late[0] == 409  # a REJECT is final; the client must not report the approval as recorded
    assert json.loads(call(server, "/api/incidents/INC-9")[1])["decisions"]["Q1"]["decision"] == "REJECT"

def test_partial_batch_reports_stored_and_ignored(server):
    assert call(server, "/api/incidents", {"id": "INC-10", "spec": {"claim": {}}})[0] == 201
    call(server, "/api/incidents/INC-10/advance", {})
    creds = {"approver": "risk-lead", "token": "correct-horse-battery-1"}
    assert call(server, "/api/incidents/INC-10/approve", {**creds, "items": ["Q1"], "decision": "REJECT"})[0] == 200
    code, body = call(server, "/api/incidents/INC-10/approve", {**creds, "items": ["Q1", "Q3"]})
    assert code == 200 and json.loads(body)["stored"] == ["Q3"] and json.loads(body)["ignored"] == ["Q1"]
