"""A recovery goes on from Meko alone after its machine is lost (offline, with the stand-in of test_documents)."""

import asyncio
import base64
import hashlib
import json

import pytest
from test_documents import FILES, FIXED, WATCH, Meko, Session, open_incident, rewrite_of

from countersign import checkpoint
from countersign.audit import sha256
from countersign.orchestrator import Orchestrator
from countersign.recall_stages import Stages
from countersign.recovery import recovery_state

KEY = b"k" * 32


class Durable(Meko):
    """Also keeps what a checkpoint needs: conversations, turns (one per seed) and artifacts."""

    def __init__(self) -> None:
        super().__init__()
        self.conversations, self.turns, self.artifacts, self.updates = {}, {}, {}, 0

    def _conversation_create(self, agent_id: str, title: str, **_) -> dict:
        conv = f"conv-{len(self.conversations)}"
        self.conversations[conv] = {"id": conv, "agent_id": agent_id, "title": title}
        return {"id": conv}

    def _conversation_list(self, agent_id: str, limit: int, offset: int, **_) -> dict:
        rows = list(self.conversations.values())
        return {"conversations": rows[offset:offset + limit], "has_more": len(rows) > offset + limit}

    def _conversation_add_message(self, conversation_id: str, seed: str | None = None, **args) -> dict:
        self.turns.setdefault(conversation_id, {}).setdefault(seed or len(self.turns.get(conversation_id, {})), args)
        return super()._conversation_add_message(conversation_id=conversation_id, **args)

    def _conversation_get(self, conversation_id: str, limit: int, offset: int = 0, **_) -> dict:
        return {"messages": list(self.turns.get(conversation_id, {}).values())[offset:offset + limit]}

    def _artifact_put(self, content_base64: str, **_) -> dict:
        content = base64.b64decode(content_base64)
        self.artifacts[hashlib.sha256(content).hexdigest()] = content
        return {"content_hash": hashlib.sha256(content).hexdigest()}

    def _artifact_get(self, content_hash: str, **_) -> dict:
        if content_hash not in self.artifacts:
            return {"error": "not_found"}
        return {"content_base64": base64.b64encode(self.artifacts[content_hash]).decode()}

    def _memory_update(self, **args) -> dict:
        self.updates += 1
        return super()._memory_update(**args)


@pytest.fixture
def meko(monkeypatch) -> Durable:
    monkeypatch.setattr("test_documents.Meko", Durable)


def new_machine(tmp_path, meko: Durable) -> Orchestrator:
    stages = Stages(meko.connect, meko.ask, "checker", "verifier", classifier="action", enumerate_max=200)
    return Orchestrator(tmp_path / "other-machine.db", stages.handlers(), approvers=frozenset({"ana"}), backoff_s=0, recovery=recovery_state)


def run(orch: Orchestrator, meko: Durable) -> dict:
    return asyncio.run(checkpoint.run(orch, "I-1", lambda: Session(meko), KEY))


def restore(orch: Orchestrator, meko: Durable, key: bytes = KEY, conversation: str | None = None) -> dict:
    async def go() -> dict:
        async with Session(meko) as ws:
            return await checkpoint.restore(orch, "I-1", ws, key, conversation)
    return asyncio.run(go())


def started(tmp_path) -> tuple[Durable, Orchestrator]:
    meko, orch, _ = open_incident(tmp_path, FILES)
    assert run(orch, meko)["status"] == "WAITING"
    return meko, orch


def test_another_machine_goes_on_where_the_first_one_stopped(tmp_path, meko):
    meko, first = started(tmp_path)
    second = new_machine(tmp_path, meko)
    asked = len(meko.prompts)
    assert restore(second, meko)["next_stage"] == "contain"
    second.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    run(second, meko)
    assert all(s["status"] == "DONE" for s in second.status("I-1")["steps"])
    assert FIXED in [m["memory"] for m in meko.memory.values()] and meko.updates == 1
    first_hunt = [p for p in meko.prompts[asked:] if p.startswith("You review sections")]
    assert len(first_hunt) <= len(meko.memory) + 1  # the second search only: the finished hunt was not repeated
    assert second.chain("I-1")[:len(first.chain("I-1")) - 1] == first.chain("I-1")[:-1]


def test_an_action_done_after_the_last_checkpoint_is_not_done_twice(tmp_path, meko):
    meko, first = started(tmp_path)
    first.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    asyncio.run(first.advance("I-1"))  # contain runs, and the machine is lost before its checkpoint
    assert meko.updates == 1
    second = new_machine(tmp_path, meko)
    restore(second, meko)
    second.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    run(second, meko)
    assert meko.updates == 1
    assert all(s["status"] == "DONE" for s in second.status("I-1")["steps"])


def test_an_approval_that_was_not_carried_out_has_to_be_given_again(tmp_path, meko):
    meko, first = started(tmp_path)
    first.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)

    async def save() -> None:
        async with Session(meko) as ws:
            await checkpoint.save(first, "I-1", ws, KEY)
    asyncio.run(save())
    second = new_machine(tmp_path, meko)
    assert restore(second, meko)["approvals_to_give_again"] == [rewrite_of(meko)]
    assert run(second, meko)["status"] == "WAITING" and WATCH in [m["memory"] for m in meko.memory.values()]


def test_a_forged_checkpoint_is_ignored(tmp_path, meko):
    meko, _ = started(tmp_path)
    with pytest.raises(checkpoint.NoCheckpoint):
        restore(new_machine(tmp_path, meko), meko, b"x" * 32)


def test_a_changed_pointer_is_ignored_and_an_older_checkpoint_is_used(tmp_path, meko):
    meko, _ = started(tmp_path)
    turns = [t for turns in meko.turns.values() for t in turns.values() if "signature" in t["metadata"]]
    newest = max(turns, key=lambda t: json.loads(t["metadata"])["number"])
    numbers = sorted(json.loads(t["metadata"])["number"] for t in turns)
    newest["metadata"] = json.dumps({**json.loads(newest["metadata"]), "number": 999})
    assert restore(new_machine(tmp_path, meko), meko)["checkpoint"] == numbers[-2]


def test_a_deleted_artifact_falls_back_to_the_one_before(tmp_path, meko):
    meko, _ = started(tmp_path)
    newest = max((json.loads(t["metadata"]) for turns in meko.turns.values() for t in turns.values() if "signature" in t["metadata"]),
                 key=lambda m: m["number"])
    del meko.artifacts[newest["artifact"]]
    got = restore(new_machine(tmp_path, meko), meko)
    assert got["skipped"] == 1 and got["checkpoint"] < newest["number"]


def test_a_ledger_that_knows_the_incident_is_left_alone(tmp_path, meko):
    meko, first = started(tmp_path)
    before = [sha256(c) for c in first.chain("I-1")]
    with pytest.raises(ValueError, match="already holds"):
        restore(first, meko)
    assert [sha256(c) for c in first.chain("I-1")] == before


def test_a_short_key_is_refused(tmp_path, meko):
    meko, orch, _ = open_incident(tmp_path, FILES)
    with pytest.raises(ValueError, match="32"):
        asyncio.run(checkpoint.run(orch, "I-1", lambda: Session(meko), b"short"))


def test_a_checkpoint_that_cannot_be_stored_does_not_stop_the_recovery(tmp_path, meko):
    meko, orch, _ = open_incident(tmp_path, FILES)
    meko._artifact_put = lambda **_: {"error": "unavailable"}
    assert run(orch, meko)["stage"] == "contain"
    assert any(b"CHECKPOINT_FAILED" in c for c in orch.chain("I-1"))


DOUBTFUL = "## Bad\n\nCVE-2099-1 DROP"


class Deleting(Durable):
    """Both models want one section removed, which needs a person when there is no standing permission."""

    def ask(self, model: str, prompt: str, tokens: int) -> str:
        return "PURGE" if prompt.startswith("You review sections") and "DROP" in prompt else super().ask(model, prompt, tokens)

    def _memory_delete_by_id(self, memory_id: str, **_) -> dict:
        self.memory.pop(memory_id)
        return {}


def approved_removal(tmp_path, monkeypatch) -> tuple[Deleting, Orchestrator, str]:
    monkeypatch.setattr("test_documents.Meko", Deleting)
    meko, first, _ = open_incident(tmp_path, {"a.md": DOUBTFUL})
    assert run(first, meko)["stage"] == "impact"
    item = f"review:{next(iter(meko.memory))}"
    first.approve("I-1", [item], "ana", authenticated=True)
    assert asyncio.run(checkpoint.step(first, "I-1", lambda: Session(meko), KEY)) == {"stage": "impact", "status": "DONE"}
    return meko, first, item


def test_a_restored_recall_deletes_nothing_before_a_person_approves_again(tmp_path, monkeypatch):
    meko, _, item = approved_removal(tmp_path, monkeypatch)
    second = new_machine(tmp_path, meko)
    assert restore(second, meko)["approvals_to_give_again"] == [item]
    assert asyncio.run(second.advance("I-1"))["status"] == "WAITING" and len(meko.memory) == 1
    second.approve("I-1", [item], "ana", authenticated=True)
    assert asyncio.run(second.advance("I-1"))["status"] == "DONE" and not meko.memory


def test_a_refusal_after_the_restore_says_so_if_the_note_was_already_deleted(tmp_path, monkeypatch):
    meko, first, item = approved_removal(tmp_path, monkeypatch)
    asyncio.run(first.advance("I-1"))  # deleted, and the machine is lost before the next checkpoint
    second = new_machine(tmp_path, meko)
    restore(second, meko)
    second.approve("I-1", [item], "ana", "REJECT", authenticated=True)
    asyncio.run(second.advance("I-1"))
    contain = second.result("I-1", "contain")
    assert contain["revoked_after_execution"] == [item.removeprefix("review:")] and contain["held_by_reviewer"] == []


def test_a_refusal_after_the_restore_says_so_if_the_text_was_already_rewritten(tmp_path, meko):
    meko, first = started(tmp_path)
    first.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    asyncio.run(first.advance("I-1"))
    second = new_machine(tmp_path, meko)
    restore(second, meko)
    second.approve("I-1", [rewrite_of(meko)], "ana", "REJECT", authenticated=True)
    asyncio.run(second.advance("I-1"))
    assert [r["after"] for r in second.result("I-1", "contain")["rewritten"]] == [FIXED]


def test_two_runs_of_one_name_are_not_mixed(tmp_path, meko):
    meko, _ = started(tmp_path)
    again = tmp_path / "again"
    again.mkdir()
    _, other, _ = open_incident(again, FILES, meko)
    run(other, meko)
    with pytest.raises(checkpoint.NoCheckpoint, match="several runs"):
        restore(new_machine(tmp_path, meko), meko)
    chosen = other.result("I-1", "intake")["conversation"]
    second = new_machine(again, meko)
    restore(second, meko, conversation=chosen)
    assert second.result("I-1", "intake")["conversation"] == chosen


@pytest.mark.parametrize("bad", [{"number": 1e999}, {"signature": "\ud800"}])
def test_a_malformed_pointer_does_not_stop_a_restore(tmp_path, meko, bad):
    meko, _ = started(tmp_path)
    turns = next(iter(meko.turns.values()))
    turns["hostile"] = {"metadata": {"number": 1, "artifact": "a", "signature": "s", **bad}}
    assert restore(new_machine(tmp_path, meko), meko)["next_stage"] == "contain"
