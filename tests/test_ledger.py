"""The recall ledger behaves the same on SQLite, PostgreSQL and YugabyteDB, and a server enforces what SQLite cannot.

Run against the containers: docker compose --profile postgres up -d --wait && uv run pytest tests/test_ledger.py -q
"""

import asyncio
import json
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from conftest import run_ddl
from recorded_run import ROOT
from test_parity import replay

from countersign import app as live
from countersign import validity
from countersign.audit import Checkpoint, canonical, sha256, verify_chain
from countersign.orchestrator import ApprovalWithdrawn, Context, Orchestrator, Unauthorized, WaitingForHuman
from countersign.store import open_store

APPROVERS = frozenset({"ana", "sim"})


def orchestrator(target: str, handlers: dict | None = None) -> Orchestrator:
    return Orchestrator(target, handlers or {}, approvers=APPROVERS, backoff_s=0)


def opened(target: str, handlers: dict | None = None) -> tuple[Orchestrator, str]:
    orch, incident = orchestrator(target, handlers), f"I-{uuid.uuid4().hex[:10]}"
    orch.open_incident(incident, {"claim": "synthetic"})
    return orch, incident


def events(orch: Orchestrator, incident: str) -> list[dict]:
    chain = orch.chain(incident)
    verified = verify_chain(Checkpoint(orch.head(incident), len(chain)), {sha256(c): c for c in chain}.get)
    return [c["event"] for c in verified]


# ---- same behaviour on every database ------------------------------------------------------------------------------
@pytest.mark.parametrize(("decisions", "stands"), [
    ([("sim", "APPROVE"), ("sim", "REJECT")], "REJECT"),
    ([("sim", "REJECT"), ("sim", "APPROVE")], "REJECT"),
    ([("sim", "DEFER"), ("sim", "APPROVE")], "APPROVE"),
    ([("sim", "APPROVE"), ("sim", "DEFER")], "APPROVE"),
    ([("sim", "REJECT"), ("ana", "APPROVE")], "APPROVE"),  # a person overrules a simulated decision
    ([("ana", "APPROVE"), ("sim", "REJECT")], "APPROVE"),  # never the reverse
    ([("ana", "APPROVE"), ("ana", "REJECT")], "REJECT"),
])
def test_which_decision_stands(ledger, decisions, stands):
    orch, incident = opened(ledger)
    for approver, decision in decisions:
        orch.approve(incident, ["Q1"], approver, decision, authenticated=approver == "ana")
    assert orch.decisions(incident)["Q1"]["decision"] == stands
    assert [e["decision"] for e in events(orch, incident) if e["type"] == "APPROVAL"] == [d for _, d in decisions]


def test_state_survives_a_restart_and_the_chain_verifies(ledger):
    async def gate(ctx):
        if "Q1" not in ctx.approved():
            raise WaitingForHuman("Q1")
        return {"approved": ["Q1"]}
    orch, incident = opened(ledger, {"approval": gate})
    assert asyncio.run(orch.run(incident))["status"] == "WAITING"
    with pytest.raises(Unauthorized):
        orch.approve(incident, ["Q1"], "mallory")
    again = orchestrator(ledger, {"approval": gate})
    again.approve(incident, ["Q1"], "ana", authenticated=True)
    assert asyncio.run(again.run(incident))["status"] == "CLOSED"
    assert [e["type"] for e in events(again, incident)] == [
        "INCIDENT_OPENED", "APPROVAL_REJECTED", "APPROVAL", "STAGE_DONE", "INCIDENT_CLOSED"]
    assert again.db.execute("select created from incidents where id=?", (incident,)).fetchone()[0] == \
        pytest.approx(time.time(), abs=60)  # a 4-byte float would be minutes off


def test_an_action_is_not_claimed_once_its_approval_is_withdrawn(ledger):
    orch, incident = opened(ledger)
    orch.approve(incident, ["Q1"], "ana", "APPROVE", authenticated=True)
    orch.approve(incident, ["Q1"], "ana", "REJECT", authenticated=True)
    ran = []

    async def release():
        ran.append("Q1")
    with pytest.raises(ApprovalWithdrawn):
        asyncio.run(Context(orch, incident, {}, {}).once("release:Q1", "RELEASE", release, approval="Q1"))
    assert ran == [] and Context(orch, incident, {}, {}).action_state("release:Q1") is None


def test_a_failed_transaction_leaves_nothing_behind(ledger, monkeypatch):
    orch, incident = opened(ledger)

    def crash(*_):
        raise OSError("crash")
    monkeypatch.setattr(orch, "_append", crash)
    with pytest.raises(OSError, match="crash"):
        orch.approve(incident, ["Q1"], "ana", authenticated=True)
    assert orch.decisions(incident) == {}


def test_an_unknown_incident_is_refused(ledger):
    orch = orchestrator(ledger)
    with pytest.raises(KeyError):
        orch.approve("no-such-incident", ["Q1"], "ana")
    with pytest.raises(KeyError):
        orch.log("no-such-incident", {"type": "NOTE"})


def test_the_recorded_recall_gives_the_same_result_and_an_evidence_history(ledger, tmp_path, monkeypatch):
    """The live app's own wiring, driven through the frozen Cloud v2 incident on each database."""
    monkeypatch.setenv("COUNTERSIGN_DATABASE_URL", ledger)
    monkeypatch.setattr(live, "ROOT", ROOT)
    original = live.build_orchestrator
    built = []
    monkeypatch.setattr(live, "build_orchestrator", lambda: built.append(original()) or built[-1])
    run, got = replay("RC-31", tmp_path, monkeypatch)
    assert built[0].db.engine != "" and str(built[0].path) == ledger
    assert sorted(got["contain"]["purged_ids"]) == sorted(run.f["contain"]["purged_ids"])
    rows = validity.evidence(built[0].db, "LIVE-RC-31")
    shown = {(d["agent"], d["case"], m) for d in run.f["impact"]["decisions"] for m in d["memory_ids"]}
    known = set(got["hunt"]["notes"])
    assert {(r["agent"], r["case"].split("#")[0], r["meko_id"]) for r in rows} == {s for s in shown if s[2] in known}
    for row in rows:
        assert row["on_record"] == got["hunt"]["notes"][row["meko_id"]]["text"]
        assert row["matches_ledger"] is not False  # None: this trace kept the memory's id but not its text
        if row["meko_id"] in got["contain"]["purged_ids"]:
            assert (row["end_reason"], row["says_now"]) == ("REMOVED", None)
    after = {r["memory_id"]: r["after"] for r in got["contain"]["rewritten"]}
    changed = [r for r in rows if r["meko_id"] in after]
    assert changed and all(r["says_now"] == after[r["meko_id"]] != r["on_record"] for r in changed)


def test_a_note_edited_before_the_hunt_does_not_rewrite_what_the_agent_was_shown(ledger):
    orch, incident = opened(ledger)
    edited, same = str(uuid.uuid4()), str(uuid.uuid4())
    note = {"created_at": "2026-12-01T00:00:00Z", "text": "text at hunt time"}
    decision = {"agent": "login", "case": "E1", "verdict": "BLOCK", "at": "2026-12-05T00:00:00Z",
                "memory_ids": [edited, same], "memories": ["text the agent read", "text at hunt time"]}
    now = datetime.now(UTC)
    with orch.db:
        validity.record(orch.db, incident, "hunt", {"hunt": {"notes": {
            edited: {**note, "updated_at": "2026-12-10T00:00:00Z"}, same: note}}}, now)
        validity.record(orch.db, incident, "impact", {"impact": {"decisions": [decision]}}, now)
    rows = {r["meko_id"]: r for r in validity.evidence(orch.db, incident)}
    assert (rows[edited]["shown_per_trace"], rows[edited]["matches_ledger"]) == ("text the agent read", False)
    assert rows[edited]["on_record"] is None  # the ledger never saw what the note said before the edit
    assert (rows[same]["shown_per_trace"], rows[same]["matches_ledger"]) == ("text at hunt time", True)


def test_a_fresh_agents_answer_is_joined_to_the_version_it_read(ledger):
    """The readers of instruction files: before the repair they read version 1, afterwards version 2 and the correction."""
    orch, incident = opened(ledger)
    section, document = str(uuid.uuid4()), str(uuid.uuid4())
    start = datetime(2026, 12, 20, tzinfo=UTC)

    def reader(verdict: str, minute: int, text: str, documents: list[str]) -> dict:
        return {"decisions": [{"agent": "reviewer", "case": "fix-pending", "verdict": verdict, "at": validity.utc(start + timedelta(minutes=minute)),
                               "memory_ids": [section], "memories": [text], "knowledge_ids": documents}]}
    results = {"hunt": {"notes": {section: {"text": "a fix is pending", "created_at": validity.utc(start)}}},
               "baseline": reader("PENDING", 1, "a fix is pending", []),
               "contain": {"rewritten": [{"memory_id": section, "after": "withdrawn", "action": "CORRECT"}]},
               "correct": {"notice": "NOTICE"}, "publish": {"document": {"document_id": document}},
               "transfer": reader("WITHDRAWN", 5, "withdrawn", [document, document])}
    with orch.db:
        for minute, stage in enumerate(("hunt", "baseline", "contain", "publish", "transfer")):
            validity.record(orch.db, incident, stage, results, start + timedelta(minutes=minute + 1))
    rows = {(r["case"], r["meko_id"]): r for r in validity.evidence(orch.db, incident)}
    assert set(rows) == {("fix-pending (baseline)", section), ("fix-pending (transfer)", section), ("fix-pending (transfer)", document)}
    before, after = rows["fix-pending (baseline)", section], rows["fix-pending (transfer)", section]
    assert (before["verdict"], before["on_record"], before["matches_ledger"], before["end_reason"]) == ("PENDING", "a fix is pending", True, "CORRECTED")
    assert (before["says_now"], before["correction_document"]) == ("withdrawn", document)
    assert (after["verdict"], after["on_record"], after["matches_ledger"]) == ("WITHDRAWN", "withdrawn", True)
    assert rows["fix-pending (transfer)", document]["on_record"] == "NOTICE"


def test_a_result_that_cannot_be_recorded_fails_the_stage_and_records_nothing(ledger):
    async def hunt(ctx):
        return {"notes": {"m-bad": {"text": "note", "created_at": "not a time"}}}
    orch, incident = opened(ledger, {"hunt": hunt})
    assert asyncio.run(orch.run(incident))["status"] == "FAILED"
    assert orch.result(incident, "hunt") is None and orch.status(incident)["status"] == "FAILED"
    assert "STAGE_DONE" not in [e["type"] for e in events(orch, incident)]


def test_point_in_time_answers_for_the_real_sec_restatement(ledger):
    """Symbotic Q3 FY2024 revenue: the figure in force on each decision date, from the frozen SEC filings."""
    case = next(c for c in json.loads((ROOT / "data/sec/cases.json").read_text())["cases"] if c["slug"] == "symbotic")
    item, withdrawn = case["line_items"][0], case["non_reliance_8k"][0]["filed"]
    store, memory = open_store(ledger), str(uuid.uuid4())
    with store:
        validity.put(store, memory, str(item["original"]["val"]), validity.utc(item["original"]["filed"]), "SEC")
        validity.close(store, memory, validity.utc(withdrawn), "SEC", "SUPERSEDED")
        validity.put(store, memory, str(item["restated"]["val"]), validity.utc(item["restated"]["filed"]), "SEC")

    def figure(day: str) -> list[str]:
        return [r["content"] for r in validity.as_of(store, day) if r["meko_id"] == memory]
    assert figure("2024-09-01") == [str(item["original"]["val"])]
    assert figure("2024-11-20") == []  # withdrawn, restated figure not yet filed: nothing to rely on
    assert figure("2024-12-10") == [str(item["restated"]["val"])]


# ---- what only a server enforces -------------------------------------------------------------------------------------
@pytest.mark.parametrize("statement", ["update audit set cert = cert where incident = ?", "delete from audit where incident = ?"])
def test_the_database_refuses_to_change_the_audit_chain(server_ledger, statement):
    orch, incident = opened(server_ledger)
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        orch.db.execute(statement, (incident,))


@pytest.mark.parametrize(("seq", "prev"), [(1, "0" * 64), (2, "0" * 64), (1, None)])
def test_the_database_refuses_a_certificate_that_does_not_link(server_ledger, seq, prev):
    orch, incident = opened(server_ledger)
    forged = canonical({"v": 1, "seq": seq, "prev": prev, "event": {"type": "APPROVAL"}})
    with pytest.raises(psycopg.errors.RaiseException):
        orch.db.execute("insert into audit values (?,?,?)", (incident, seq, forged))


def test_the_database_refuses_to_rewrite_what_a_memory_said(server_ledger):
    store, memory = open_store(server_ledger), str(uuid.uuid4())
    validity.put(store, memory, "the kiosk is a fraud device", None, "I")
    with pytest.raises(psycopg.errors.RaiseException, match="history"):
        store.execute("update memory_validity set content='nothing to see' where meko_id=?", (memory,))
    validity.close(store, memory, validity.utc(datetime.now(UTC)), "I", "REMOVED")
    with pytest.raises(psycopg.errors.RaiseException, match="history"):
        store.execute("update memory_validity set valid_to=null, closed_by=null, end_reason=null where meko_id=?", (memory,))
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        store.execute("delete from memory_validity where meko_id=?", (memory,))


def test_a_rejection_waits_for_an_open_claim_and_then_reports_it(server_ledger):
    """Two processes: while one holds the incident to claim a release, the other's REJECT cannot slip in between."""
    first, incident = opened(server_ledger)
    first.approve(incident, ["Q1"], "ana", "APPROVE", authenticated=True)
    second, out = orchestrator(server_ledger), {}
    reject = threading.Thread(target=lambda: out.update(
        second.approve(incident, ["Q1"], "ana", "REJECT", authenticated=True)))
    with first._locked(incident):
        reject.start()
        reject.join(timeout=1)
        assert reject.is_alive() and out == {}  # blocked on the row lock
        first.db.execute("insert into actions values (?,?,?,?,?)",
                         (f"{incident}:release:Q1", incident, "RELEASE", "PENDING", None))
    reject.join(timeout=20)
    assert out["stored"] == ["Q1"] and out["indeterminate"] == ["Q1"]  # told that the release had already started


def test_concurrent_approvers_keep_one_unbroken_chain(server_ledger):
    first, incident = opened(server_ledger)
    workers = [orchestrator(server_ledger) for _ in range(4)]
    threads = [threading.Thread(target=lambda o=o, n=n: [o.approve(incident, [f"Q{n}-{i}"], "ana", authenticated=True)
                                                         for i in range(3)]) for n, o in enumerate(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=50)
    assert len(first.decisions(incident)) == 12
    assert len(events(first, incident)) == 13  # verify_chain inside: no gap, no fork


def test_only_one_process_runs_an_incident(server_ledger):
    async def stage(ctx):
        return {}
    first, incident = opened(server_ledger, {"hunt": stage})
    second = orchestrator(server_ledger, {"hunt": stage})
    assert first.db.try_lock(incident)
    assert asyncio.run(second.run(incident))["status"] == "BUSY"
    first.db.unlock(incident)
    assert asyncio.run(second.run(incident))["status"] == "CLOSED"


def test_servers_that_start_together_all_get_the_schema(server_ledger):
    """Four processes open the same empty schema at the same moment."""
    base, failures = server_ledger.rsplit("search_path%3D", 1)[0], []

    def start(schema: str) -> None:
        try:
            store = open_store(f"{base}search_path%3D{schema}")
            assert store.execute("select count(*) from incidents").fetchone() == (0,)
        except Exception as error:  # noqa: BLE001 - reported by the main thread
            failures.append(error)
    shared = f"cs_test_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(server_ledger, autocommit=True)
    run_ddl(admin, f"create schema {shared}")
    try:
        threads = [threading.Thread(target=start, args=(shared,)) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=50)
        assert failures == []
    finally:
        run_ddl(admin, f"drop schema {shared} cascade")
