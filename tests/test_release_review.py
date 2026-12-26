"""Faults found by the last review before the release. Each test failed on the version that was reviewed (offline)."""

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import demo_server  # noqa: E402
import judges  # noqa: E402
import recall_advisory  # noqa: E402
import skill_recovery  # noqa: E402
from recorded_run import ROOT, RecordedV3  # noqa: E402
from test_documents import FILES, WATCH, Meko, Session, open_incident, rewrite_of  # noqa: E402
from test_parity import TOKEN, wire  # noqa: E402
from test_workflow import REPORT  # noqa: E402

from countersign import app as live  # noqa: E402
from countersign import documents  # noqa: E402
from countersign.cloud_recall import MESSAGES_PAGE  # noqa: E402
from countersign.orchestrator import Orchestrator  # noqa: E402
from countersign.recall_stages import Stages  # noqa: E402
from countersign.recovery import recovery_state  # noqa: E402
from countersign.report import recovery_report  # noqa: E402
from countersign.workflow import incident_spec, load_workspace  # noqa: E402

EARLIER_TURNS = [{"id": f"t{n}", "input": f"chat {n}", "metadata": "{}"} for n in range(MESSAGES_PAGE)]


def settled(app: live.App, incident: str) -> dict:
    while app.running:
        time.sleep(0.01)
    return app.detail(incident)


def test_decisions_after_the_first_page_of_a_conversation_are_traced(tmp_path, monkeypatch):
    recorded = RecordedV3._conversation_get

    def paged(self, agent_id: str, limit: int, offset: int = 0, **_) -> dict:
        turns = EARLIER_TURNS + recorded(self, agent_id)["messages"]
        return {"messages": turns[offset:offset + limit], "message_count": len(turns)}
    monkeypatch.setattr(RecordedV3, "_conversation_get", paged)
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"{demo_server.REVIEWER}:{TOKEN}")
    app = demo_server.build("RC-31", tmp_path / "i.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    needed = settled(app, incident)["plan"]["needed"]
    app.decide(incident, {"approver": demo_server.REVIEWER, "token": TOKEN, "decisions": dict.fromkeys(needed, "APPROVE")})
    detail = settled(app, incident)
    assert len(detail["results"]["impact"]["decisions"]) == 36


def test_a_page_that_the_server_cuts_short_does_not_end_the_reading():
    class Short(Meko):
        def _conversation_get(self, offset: int = 0, **_) -> dict:
            return {"messages": EARLIER_TURNS[offset:offset + 50], "message_count": len(EARLIER_TURNS)}

    async def read() -> list[dict]:
        async with Session(Short()) as workspace:
            return await workspace.messages("a", "c")
    assert len(asyncio.run(read())) == len(EARLIER_TURNS)


def test_text_that_changed_while_the_approval_waited_is_not_overwritten(tmp_path):
    meko, orch, _ = open_incident(tmp_path, FILES)
    asyncio.run(orch.run("I-1"))
    item = rewrite_of(meko)
    note = meko.memory[item.split(":")[1]]
    note["memory"] = f"{WATCH}\n- Added by a colleague"
    orch.approve("I-1", [item], "ana", authenticated=True)
    asyncio.run(orch.run("I-1"))
    assert note["memory"].endswith("Added by a colleague")
    contain = orch.result("I-1", "contain")
    assert contain["rewritten"] == [] and contain["rewrite_held_for_review"][0]["checker_on_rewrite"] == "CHANGED SINCE IT WAS READ"
    assert any(o["kind"] == "review pending" for o in orch.status("I-1")["recovery"]["open"])


def test_a_lookup_that_fails_is_not_taken_for_a_rewrite_that_never_happened(tmp_path):
    meko, orch, _ = open_incident(tmp_path, FILES)
    asyncio.run(orch.run("I-1"))
    orch.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    meko._memory_get_by_id = lambda **_: {"error": "rate_limited"}
    assert asyncio.run(orch.advance("I-1"))["status"] != "DONE"
    assert not any("ACTION_VOID" in record.decode() for record in orch.chain("I-1"))


class LargeMemory(Meko):
    """500 notes, one of them false in words that no search finds."""

    def __init__(self) -> None:
        super().__init__()
        self.memory = {f"m{n}": {"agent_id": "ops-1", "memory": f"Ordinary note number {n}."} for n in range(499)}
        self.memory["bad"] = {"agent_id": "ops-1", "memory": "That lobby machine is run by thieves."}

    def _knowledgebase_document_status(self, **_) -> dict:
        return {"status": "completed", "document_id": "doc"}


def test_a_large_memory_is_not_called_fully_read(tmp_path):
    meko = LargeMemory()
    stages = Stages(meko.connect, meko.ask, "checker", "verifier", classifier="action", enumerate_max=200)
    orch = Orchestrator(tmp_path / "i.db", stages.handlers(), backoff_s=0, recovery=recovery_state)
    spec = {"claim": {"id": "P-9", "identifiers": ["DFP-9"], "wrong": "DFP-9 is a fraud device", "truth": "It is a shared kiosk.", "queries": ["fraud device"]},
            "evidence": "DFP-9 is fine.", "datapack_id": "d", "agents": [{"id": "ops-1", "role": "r", "duty": "d", "model": "m"}],
            "scope_agent_prefixes": ["ops-"], "reported": {"source": "x"}, "policy": {"remove_when_both_models_agree": True}}
    orch.open_incident("I-9", spec)
    asyncio.run(orch.run("I-9"))
    status = orch.status("I-9")
    results = {s["stage"]: orch.result("I-9", s["stage"]) for s in status["steps"]}
    report = recovery_report("I-9", spec, results, {}, orch.chain("I-9"))
    assert status["status"] == "CLOSED_PARTIAL"
    assert {"kind": "memory not fully checked", "items": ["500 notes in scope not read by the first search", "500 notes in scope not read by the second search"]} in status["recovery"]["open"]
    assert "0 of 500 notes in scope were read" in report and "Fully recovered" not in report


def test_a_memory_that_grew_during_the_recall_is_not_called_fully_read():
    small, large = {"scanned": 3, "candidates": 3}, {"scanned": 250, "candidates": 4}
    state = recovery_state({"hunt": small, "recurrence": large}, {})
    assert state["open"] == [{"kind": "memory not fully checked", "items": ["246 notes in scope not read by the second search"]}]


def test_a_reference_that_repeats_the_identifier_is_refused_before_anything_is_stored():
    with pytest.raises(ValueError, match="another word than the identifier"):
        incident_spec({**REPORT, "reference": "NPS-4471"}, load_workspace(ROOT / "workspace.example.json"))


def test_a_recall_cannot_be_named_after_the_advisory(tmp_path):
    options = recall_advisory.parse(["start", "CVE-2026-33817", "--name", "cve-2026-33817", "--repo", str(tmp_path), "--out", str(tmp_path / "out"),
                                     "--records", str(ROOT / "data" / "skill-recovery" / "records")])
    with pytest.raises(SystemExit, match="another word than the advisory's number"):
        recall_advisory.start(options)
    assert not (tmp_path / "out").exists()


def test_copies_left_by_a_broken_import_do_not_stop_the_recall(tmp_path):
    meko, add = Meko(), Meko._memory_add
    distinct = len({body for text in FILES.values() for body, _ in documents.split(text) if body})

    def breaks_at_the_end(text: str, agent_id: str, **_) -> dict:
        return {"error": "rate_limited"} if len(meko.memory) == distinct - 1 else add(meko, text, agent_id)
    meko._memory_add = breaks_at_the_end
    with pytest.raises(BaseException):  # noqa: B017 - Meko's session wraps the error
        asyncio.run(documents.import_files(lambda: Session(meko), "skill-import", FILES))
    del meko._memory_add
    meko, orch, manifest = open_incident(tmp_path, FILES, meko)
    asyncio.run(orch.run("I-1"))
    places = [item["where"] for item in skill_recovery.waiting_items(orch, "I-1", manifest)]
    assert [skill_recovery.LEFTOVER] in places and any("a.md" in where for where in places)


def test_a_new_installation_starts_with_its_own_spend_file(tmp_path, monkeypatch):
    app = wire(RecordedV3("RC-31"), tmp_path, monkeypatch)
    assert judges.LEDGER == tmp_path / "claude-spend.json" and judges.spent() < 0.01
    judges.LEDGER.write_text(json.dumps({"spent_usd": 1.5}))
    assert app.health()["claude_spent_usd"] == 1.5
