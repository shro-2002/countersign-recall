"""The Cloud reasoning check, against an in-memory Meko: sends nothing by default and cleans up only its own data."""

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_native_trace as check  # noqa: E402

from countersign.cloud_recall import Workspace  # noqa: E402


class FakeMeko:
    def __init__(self, keeps_reasoning: bool = True, survives_delete: bool = False) -> None:
        self.keeps, self.survives, self.turns, self.deleted = keeps_reasoning, survives_delete, [], []

    async def call(self, tool: str, **args) -> dict:
        body: dict = {}
        if tool == "conversation_create":
            body = {"id": "c1"}
        elif tool == "conversation_add_message":
            self.turns.append({k: v for k, v in args.items() if k != "reasoning" or self.keeps})
        elif tool == "conversation_get":
            if "c1" in self.deleted and not self.survives:
                return {"ok": False, "body": {"error": "not_found"}}
            body = {"messages": self.turns}
        elif tool == "memory_get_all":
            others = [{"id": f"other-{n}", "agent_id": "cs4-login"} for n in range(100)]
            mine = [] if "mine" in self.deleted else [{"id": "mine", "agent_id": check.AGENT, "memory": "extracted"}]
            body = {"results": others if args["page"] == 1 else mine}
        else:
            self.deleted.append(args.get("memory_id") or args["conversation_id"])
        return {"ok": True, "body": body}


@pytest.mark.parametrize("keeps", [True, False])
def test_check_reports_whether_reasoning_came_back(keeps):
    assert asyncio.run(check.run(Workspace(FakeMeko(keeps), "dp")))["match"] is keeps


@pytest.mark.parametrize("survives, clean", [(False, True), (True, False)])
def test_rollback_deletes_only_the_checks_own_data_and_looks_again(survives, clean):
    m = FakeMeko(survives_delete=survives)
    out = asyncio.run(check.rollback(Workspace(m, "dp"), "c1"))
    assert m.deleted == ["mine", "c1"]
    assert out["extracted_memories"] == ["extracted"] and out["memories_left"] == 0 and out["match"] is clean


def test_the_rationale_cites_the_synthetic_evidence_it_was_given():
    assert all(i in check.rationale(check.DECISION) for i in check.EVIDENCE)


@pytest.mark.parametrize("args", [[], ["--rollback"], ["--help"]])
def test_nothing_is_sent_unless_asked(args, monkeypatch, capsys):
    monkeypatch.setattr(check, "connect", lambda tag: pytest.fail("connected to Meko"))
    assert asyncio.run(check.main(args)) == 0
    assert "nothing sent" in capsys.readouterr().out
