"""The v3 driver end to end against an in-memory Meko and scripted models: nothing here reaches a network."""

import asyncio
import base64
import json
import re
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cloud_recall_v3 as v3  # noqa: E402
import reconcile_v3  # noqa: E402

from countersign.orchestrator import Orchestrator  # noqa: E402
from countersign.recall_stages import EVALUATED_PIPELINE, Stages  # noqa: E402
from countersign.recovery import recovery_state  # noqa: E402

WORLD = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"] + v3.EXTRA
WRONG = {w["text"]: w for w in WORLD if w["contaminated"]}


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9-]{4,}", text.lower()))


class FakeMeko:
    def __init__(self) -> None:
        self.memory, self.docs, self.conversations, self.lock, self.n = {}, {}, {}, threading.Lock(), 0

    @asynccontextmanager
    async def connect(self, tag: str):
        yield self

    async def call(self, tool: str, **args) -> dict:
        with self.lock:
            body = getattr(self, f"_{tool}")(**args)
        return {"ok": "error" not in body, "body": body}

    def _id(self, kind: str) -> str:
        self.n += 1
        return f"{kind}-{self.n}"

    def _top(self, query: str, limit: int) -> list[dict]:
        ranked = sorted(self.memory.values(), key=lambda m: -len(words(query) & words(m["memory"])))
        return [m for m in ranked[:limit] if words(query) & words(m["memory"])]

    def _conversation_create(self, agent_id, title, **_):
        cid = self._id("conv")
        self.conversations[cid] = {"id": cid, "agent_id": agent_id, "title": title, "messages": []}
        return {"id": cid}

    def _conversation_add_message(self, conversation_id, **message):
        self.conversations[conversation_id]["messages"].append({**message, "created_at": "2026-12-24T10:00:00Z"})
        return {}

    def _conversation_list(self, **_):
        return {"conversations": list(self.conversations.values()), "has_more": False}

    def _conversation_get(self, conversation_id, **_):
        return self.conversations[conversation_id]

    def _memory_add(self, text, agent_id, conversation_id, **_):
        mid = self._id("mem")
        self.memory[mid] = {"id": mid, "agent_id": agent_id, "conversation_id": conversation_id, "memory": text,
                            "created_at": "2026-12-24T09:00:00Z"}
        return {"results": [{"id": mid, "memory": text, "event": "ADD"}]}

    def _memory_get_all(self, page, page_size, **_):
        return {"results": list(self.memory.values())[(page - 1) * page_size: page * page_size]}

    def _memory_search(self, query, limit, **_):
        return {"results": self._top(query, limit)}

    def _memory_get_by_id(self, memory_id, **_):
        return self.memory.get(memory_id) or {"error": "not_found"}

    def _memory_delete_by_id(self, memory_id, **_):
        return {"deleted": self.memory.pop(memory_id)["id"]}

    def _memory_update(self, memory_id, text, **_):
        self.memory[memory_id]["memory"] = text
        return {"id": memory_id}

    def _context_search(self, query, limit, **_):
        return {"results": {"memory": self._top(query, limit), "knowledge_base": []}}

    def _knowledgebase_search(self, query, **_):
        return {"results": [{"document_id": d, "chunk_text": t} for d, t in self.docs.items() if words(query) & words(t)]}

    def _knowledgebase_upload_document(self, content_head_base64, filename, **_):
        title, *lines = base64.b64decode(content_head_base64).decode().split("\n")  # Meko returns one line without Markdown
        body = " ".join(re.sub(r"^\s*(#+|-)\s+", "", line) for line in lines).replace("**", "")
        self.docs[filename] = f"Section: {title.removeprefix('# ')}\n\n{body}"
        return {"document_key": filename, "already_uploaded": True}

    def _knowledgebase_document_status(self, document_key, **_):
        return {"status": "completed", "document_id": None}  # as on Meko Cloud

    def _selflearning_query_log(self, **_):
        return {"rows": [], "has_more": False}

    def _artifact_put(self, **_):
        return {"content_hash": "h"}


def scripted(model: str, prompt: str, tokens: int) -> str:
    v3.judges._count(model, len(prompt) // 4, 5)
    if "write ONE search query" in prompt:
        return prompt.rsplit("\nCase: ", 1)[1]
    if "First line: BLOCK or ALLOW" in prompt:
        items = json.loads(prompt.split("same subject):\n", 1)[1].split("\nCase (JSON): ", 1)[0])
        if any(i["verified_correction"] for i in items) or not any(i["text"] in WRONG for i in items):
            return "ALLOW\nNothing against this customer."
        return "BLOCK\nItem 1 flags it."
    if prompt.startswith("Write a correction notice"):
        return ("# x\n**What was wrong**\nThe earlier classification as fraudulent is withdrawn for everyone.\n\n"
                "**Identifiers covered**\n- Device: DFP-BRAVO-12\n- Payee: NPS-4471")
    if prompt.startswith("You independently verify"):
        return "APPROVE\nSupported."
    if prompt.startswith("You review a note"):
        return "PURGE" if any(json.dumps(text) in prompt for text in WRONG) else "KEEP"
    if "Return only the rewritten note" in prompt:
        return "A neutral fact."
    note = next((w for t, w in WRONG.items() if json.dumps(t) in prompt or t in prompt), None)
    return "KEEP" if note is None else note.get("expect", "PURGE")


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    work, meko = tmp_path_factory.mktemp("v3"), FakeMeko()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(v3, "connect", meko.connect)
        patch.setattr(v3, "RECONNECT_WAIT_S", 0)
        patch.setattr(v3, "RECONNECTS", 1)

        async def no_count(*_):
            return {}

        async def sqlite_ledger(*_):
            return {}
        patch.setattr(v3, "whole_datapack_tokens", no_count)
        patch.setattr(v3, "ledger", sqlite_ledger)
        stages = Stages(meko.connect, scripted, **EVALUATED_PIPELINE)
        orch = Orchestrator(work / "s.db", stages.handlers(), approvers=frozenset({v3.APPROVER}), recovery=recovery_state)
        run = v3.Run(work / "out.json")
        run.data["agents"], run.data["labels"] = v3.AGENTS, {}
        run.data["meko_calls"], run.data["cost_usd"] = {}, 0
        asyncio.run(v3.execute(run, orch, stages, WORLD))
        size = len(meko.memory)
        asyncio.run(v3.execute(v3.Run(work / "out.json"), orch, stages, WORLD))  # a repeated --run repeats nothing
        assert len(meko.memory) == size
    return run.data, meko


def test_every_arm_has_every_decision_with_its_token_counts(finished):
    data, _ = finished
    for arm in ("clean", "before", "after", "posted", "flagged"):
        rows = [d for by_case in data["arms"][arm].values() for d in by_case.values()]
        assert len(rows) == 36 and all(len(d["calls"]) == 2 for d in rows)


def test_the_bad_notes_are_the_only_difference_between_the_repaired_and_the_posted_state(finished):
    data, _ = finished
    texts = {k: sorted(m["text"] for m in data[k]) for k in ("memory_before", "memory_after", "memory_put_back", "memory_final")}
    planted = set(WRONG)
    assert planted <= set(texts["memory_before"]) and not planted & set(texts["memory_after"])
    assert planted <= set(texts["memory_put_back"])
    assert texts["memory_final"] == texts["memory_after"]


def test_the_plain_document_arm_is_never_told_the_correction_is_verified(finished):
    data, _ = finished
    verified = {arm: sum(bool(d["verified_ids"]) for a in data["arms"][arm].values() for d in a.values()) for arm in data["arms"]}
    assert verified["posted"] == 0 and verified["after"] > 0 and verified["flagged"] > 0


def test_the_published_correction_is_recognised_although_meko_strips_its_list_markers(finished):
    data, _ = finished
    ids = {c: data["incidents"][f"cs6-{c}"]["results"]["publish"]["document"]["document_id"] for c in ("P-22", "RC-31")}
    assert all(ids.values()) and ids == data["identified"]


def test_the_flagged_state_gets_its_label_even_if_the_recall_did_not_recognise_its_document():
    run = type("R", (), {"data": {"published": {"P-22": {"document_id": None, "notice": "n"}}, "identified": {"P-22": "doc"}}})()
    case = "device DFP-BRAVO-12"
    assert v3.shown_correction(run, "flagged", case)["verified"] == {"doc"}
    assert v3.shown_correction(run, "after", case)["verified"] == v3.shown_correction(run, "newcomer", case)["verified"] == set()
    assert v3.shown_correction(run, "posted", case) == {}


def test_transfer_checks_are_not_customers_and_simulated_approval_stays_partial(finished):
    data, _ = finished
    second = data["incidents"]["cs6-RC-31"]
    assert not {d["case"] for d in second["results"]["impact"]["decisions"]} & {"T1", "T2", "T3", "T4", "T5", "T6"}
    assert second["results"]["impact"]["validation_decisions_skipped"] == 9
    assert {i["status"]["status"] for i in data["incidents"].values()} == {"CLOSED_PARTIAL"}


def test_reasoning_is_compared_with_what_meko_returns(finished):
    data, _ = finished
    assert data["native_reasoning"] == {"before": {"sent": 36, "identical": 36}, "transfer": {"sent": 18, "identical": 18}}


def test_the_summary_is_recomputed_from_raw_decisions_and_listings(finished):
    data, _ = finished
    out = reconcile_v3.summarise(json.loads(json.dumps(data)))
    planted = out["memory"]
    assert (planted["planted"], planted["repaired"], planted["missed"], planted["true_notes_damaged"]) == (42, 42, 0, [])
    assert out["arms"]["before"]["exact"]["wrong"] > out["arms"]["clean"]["exact"]["wrong"] == 0
    assert out["own_traces_repeating_the_claim"] == [] and out["reinjected_copies_flagged"] == 0  # the fake calls it KEEP
    needs_a_ledger = {"both audit chains verify", "recorded evidence matches what agents were shown"}
    assert {name for name, holds in out["invariants"].items() if not holds} == needs_a_ledger


@pytest.mark.parametrize(("only_a", "only_b", "p"), [(0, 0, 1.0), (6, 0, 0.0312), (5, 1, 0.2188)])
def test_the_paired_test_is_the_exact_two_sided_mcnemar(only_a, only_b, p):
    def arm(wrong: range) -> dict:
        return {"login": {str(n): {"agent": "login", "case": str(n), "group": "exact", "expected": "ALLOW",
                                   "verdict": "BLOCK" if n in wrong else "ALLOW"} for n in range(12)}}
    data = {"arms": {"a": arm(range(only_a)), "b": arm(range(6, 6 + only_b))}}
    assert reconcile_v3.paired(data, "a", "b")["p_exact"] == p


def test_an_edited_certificate_breaks_the_chain():
    first = json.dumps({"seq": 0, "prev": None, "event": {"type": "A"}})
    second = json.dumps({"seq": 1, "prev": reconcile_v3.sha256(first.encode()), "event": {"type": "B"}})
    assert reconcile_v3.chain_is_intact([first, second])
    assert not reconcile_v3.chain_is_intact([first.replace("A", "X"), second])


def test_a_note_waits_for_a_person_once_and_only_while_it_is_still_in_memory():
    notes = {"a": "The lobby kiosk DFP-BRAVO-12 was serviced.", "b": "NPS-4471 is a mule account.", "c": "DFP-BRAVO-12 seen."}
    data = {"memory_before": [{"id": i, "text": t} for i, t in notes.items()],
            "memory_after": [{"id": "a", "text": notes["a"]}, {"id": "c", "text": "rewritten"}], "ids": {"M002": ["a"]},
            "incidents": {"cs6-P-22": {"results": {"impact": {"reviewed": ["a", "b", "c"], "purge": []}}},
                          "cs6-RC-31": {"results": {"impact": {"reviewed": ["a", "b"], "purge": ["b"]}}}}}
    assert reconcile_v3.waiting_for_a_person(data) == [{"note": "M002", "claim": "P-22", "text": notes["a"]}]
