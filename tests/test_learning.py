"""Fresh readers before and after the repair, Meko's own replay of their searches, and approved promotion (offline)."""

import asyncio
import json

import pytest
from test_checkpoint import Durable
from test_documents import FILES, FIXED, WATCH, open_incident, rewrite_of

from countersign import learning
from countersign.orchestrator import Orchestrator

CASES = [{"id": "Q1", "text": "Is a fix for libfoo still pending?", "options": ["PENDING", "WITHDRAWN", "UNKNOWN"], "expected": "WITHDRAWN"},
         {"id": "Q2", "text": "Do we keep backups?", "options": ["YES", "NO", "UNKNOWN"], "expected": "YES"}]
SOURCE = "OSV and CVE.org"


class Reading(Durable):
    """context_search returns the shared section; the reader repeats what it was shown."""

    def __init__(self) -> None:
        super().__init__()
        self.log, self.promoted, self.notice = [], [], ""
        self.outcome, self.is_stubborn = "no_change", False

    def ask(self, model: str, prompt: str, tokens: int) -> str:
        if prompt.startswith("You are the ") and "write ONE search query" in prompt:
            return "libfoo fix " + prompt.rsplit("Question: ", 1)[1]
        if prompt.startswith("You are the "):
            if "backups?" in prompt:
                return "YES\nitem 1 says so"
            return "PENDING\nitem 1 says to wait" if "Wait for" in prompt or self.is_stubborn else "WITHDRAWN\nitem 1 says CVE-2099-1 was withdrawn"
        return super().ask(model, prompt, tokens)

    def _context_search(self, query: str, agent_id: str, **_) -> dict:
        self.log.append({"id": f"log-{len(self.log)}", "query": query, "agent_id": agent_id, "band": "high", "best_score": 0.8, "searched_at": str(len(self.log))})
        rows = [{"id": i, "memory": m["memory"], "score": 0.8} for i, m in self.memory.items() if m["memory"] in (WATCH, FIXED)]
        return {"results": {"memory": rows, "knowledge_base": []}}

    def _knowledgebase_search(self, **_) -> dict:
        return {"results": [{"document_id": "kb", "chunk_text": text} for text in self.promoted]}

    def _memory_search(self, query: str, **_) -> dict:
        return {"results": [{"id": i, "memory": m["memory"]} for i, m in self.memory.items() if m["memory"] == query]}

    def _memory_promote(self, memory_ids: list, **_) -> dict:
        self.promoted += [self.memory.pop(i)["memory"] for i in memory_ids]
        return {"promoted": len(memory_ids)}

    def _selflearning_query_log(self, band: str, **_) -> dict:
        return {"rows": [r for r in self.log if r["band"] == band], "has_more": False}

    def _selflearning_verify(self, log_id: str, **_) -> dict:
        return {"outcome": self.outcome, "before": {"band": "high"}, "after": {"band": "high"}}


@pytest.fixture
def opened(tmp_path, monkeypatch) -> tuple[Reading, Orchestrator]:
    monkeypatch.setattr("test_documents.Meko", Reading)
    monkeypatch.setattr("countersign.recall_stages.asyncio.sleep", lambda _: _nothing())
    open_as_usual = Orchestrator.open_incident
    monkeypatch.setattr(Orchestrator, "open_incident", lambda self, incident, spec: open_as_usual(
        self, incident, {**spec, "reader_cases": CASES, "promote": True, "reported": {"source": SOURCE}}))
    meko, orch, _ = open_incident(tmp_path, FILES)
    return meko, orch


async def _nothing() -> None:
    return None


def until_promotion(meko: Reading, orch: Orchestrator) -> str:
    asyncio.run(orch.run("I-1"))
    orch.approve("I-1", [rewrite_of(meko)], "ana", authenticated=True)
    last = asyncio.run(orch.run("I-1"))
    assert (last["stage"], last["status"]) == ("promote", "WAITING"), last
    (row,) = orch.db.execute("select result from actions where kind='PROMOTION_PROPOSAL'").fetchall()
    return json.loads(row[0])["item"]


def test_the_same_reader_is_asked_before_and_after_the_repair(opened):
    meko, orch = opened
    until_promotion(meko, orch)
    rows = learning.answer_change({s: orch.result("I-1", s) for s in ("baseline", "transfer")})
    assert [(r["case"], r["before"], r["after"], r["was_correct"], r["is_correct"]) for r in rows] == [
        ("Q1", "PENDING", "WITHDRAWN", False, True), ("Q2", "YES", "YES", True, True)]


def test_the_baseline_is_taken_before_anything_is_repaired(opened):
    meko, orch = opened
    asyncio.run(orch.run("I-1"))
    assert orch.result("I-1", "baseline") and meko.updates == 0


def test_only_the_readers_own_first_searches_are_replayed(opened):
    meko, orch = opened
    meko.log.append({"id": "foreign", "query": "libfoo", "agent_id": "somebody", "band": "low"})
    until_promotion(meko, orch)
    learned = orch.result("I-1", "selflearn")
    assert (learned["found_in_log"], learned["excluded_other_or_unattributed"]) == (2, 1)
    assert [r["outcome"] for r in learned["replayed"]] == ["no_change", "no_change"]  # reported as it is, although the answers got better


def test_no_trace_repeats_the_withdrawn_claim(opened):
    meko, orch = opened
    until_promotion(meko, orch)
    assert not [t for t in meko.traces if "CVE-2099-1" in json.dumps(t)]
    plans = [t["plan"] for t in meko.traces if t.get("plan")]
    assert len(plans) == 4 and all("context_search returned memories" in p[0] for p in plans)


def test_nothing_is_promoted_before_a_person_approves_the_exact_words(opened):
    meko, orch = opened
    item = until_promotion(meko, orch)
    assert not meko.promoted and not any("Verified correction" in m["memory"] for m in meko.memory.values())
    orch.approve("I-1", [item], "ana", authenticated=True)
    asyncio.run(orch.run("I-1"))
    assert meko.promoted == [f"Verified correction (FOO, incident I-1): It was withdrawn. Sources: {SOURCE}."]
    assert orch.result("I-1", "promote")["is_retrievable"]


def test_a_rejected_promotion_stores_nothing(opened):
    meko, orch = opened
    orch.approve("I-1", [until_promotion(meko, orch)], "ana", "REJECT", authenticated=True)
    asyncio.run(orch.run("I-1"))
    assert not meko.promoted and orch.result("I-1", "promote")["is_promoted"] is False
    assert orch.next_stage("I-1") is None


def test_a_promotion_interrupted_after_it_happened_is_not_repeated(opened):
    meko, orch = opened
    item = until_promotion(meko, orch)
    orch.approve("I-1", [item], "ana", authenticated=True)
    asyncio.run(orch.run("I-1"))
    orch.db.execute("update actions set status='PENDING' where key=?", (f"I-1:{item}",))
    orch.db.execute("update steps set status='PENDING' where stage='promote'")
    orch.db.commit()
    asyncio.run(orch.run("I-1"))
    assert len(meko.promoted) == 1


def test_a_late_rejection_of_a_promotion_is_reported(opened):
    meko, orch = opened
    item = until_promotion(meko, orch)
    orch.approve("I-1", [item], "ana", authenticated=True)
    asyncio.run(orch.run("I-1"))
    assert orch.approve("I-1", [item], "ana", "REJECT", authenticated=True)["after_execution"] == [item]
    assert "carried out without a standing approval" in [o["kind"] for o in orch.status("I-1")["recovery"]["open"]]


def test_a_reader_that_is_still_wrong_keeps_the_incident_open(opened):
    meko, orch = opened
    meko.is_stubborn = True
    orch.approve("I-1", [until_promotion(meko, orch)], "ana", "REJECT", authenticated=True)
    asyncio.run(orch.run("I-1"))
    assert "agent still answers wrongly after the correction" in [o["kind"] for o in orch.status("I-1")["recovery"]["open"]]


def test_an_artifact_that_comes_back_different_fails_the_step(opened):
    meko, orch = opened
    orch.approve("I-1", [until_promotion(meko, orch)], "ana", "REJECT", authenticated=True)
    get = meko._artifact_get
    meko._artifact_get = lambda **a: {**get(**a), "content_base64": "AAAA"}
    last = asyncio.run(orch.run("I-1"))
    assert (last["stage"], last["status"]) == ("certify", "FAILED")


def test_an_unusable_answer_is_never_scored_as_right():
    assert not learning.scored({"answered": False, "verdict": "UNKNOWN"}, {"expected": "UNKNOWN"})["is_correct"]


def test_an_incident_without_the_new_entries_has_the_old_steps(tmp_path):
    _, orch, _ = open_incident(tmp_path, FILES)
    assert {"baseline", "promote"}.isdisjoint(s["stage"] for s in orch.status("I-1")["steps"])



def test_words_that_changed_after_the_approval_are_not_promoted(opened):
    meko, orch = opened
    item, add = until_promotion(meko, orch), meko._memory_add

    def add_and_change(**args) -> dict:
        out = add(**args)
        for note in meko.memory.values():
            if note["memory"].startswith("Verified correction"):
                note["memory"] = "libfoo is vulnerable after all"
        return out
    meko._memory_add = add_and_change
    orch.approve("I-1", [item], "ana", authenticated=True)
    assert asyncio.run(orch.advance("I-1"))["status"] == "FAILED" and not meko.promoted


def test_a_refusal_after_a_restore_admits_a_promotion_that_already_happened(opened):
    meko, orch = opened
    item = until_promotion(meko, orch)
    meko.promoted = [f"Verified correction (FOO, incident I-1): It was withdrawn. Sources: {SOURCE}."]
    orch.log("I-1", {"type": "RESTORED", "checkpoint": 1, "approvals_to_give_again": [item]})
    orch.approve("I-1", [item], "ana", "REJECT", authenticated=True)
    asyncio.run(orch.advance("I-1"))
    assert orch.result("I-1", "promote")["is_promoted"] is True


def test_a_note_that_only_mentions_a_correction_does_not_count_as_reading_it(opened, monkeypatch):
    meko, orch = opened
    found = Reading._context_search

    def with_an_unrelated_note(self, **arguments) -> dict:
        body = found(self, **arguments)
        body["results"]["memory"].append({"id": "other", "memory": "Clock correction is on.", "score": 0.5})
        return body
    monkeypatch.setattr(Reading, "_context_search", with_an_unrelated_note)
    until_promotion(meko, orch)
    assert [d["retrieved_correction"] for stage in ("baseline", "transfer") for d in orch.result("I-1", stage)["decisions"]] == [False] * 4


def test_a_replay_made_while_meko_was_still_indexing_is_repeated_once_and_marked(opened, monkeypatch):
    meko, orch = opened
    answers = [{"outcome": "no_change", "indexing": True}, {"outcome": "improved", "indexing": False}]
    monkeypatch.setattr(Reading, "_selflearning_verify", lambda self, **_: answers.pop(0) if answers else {"outcome": "no_change", "indexing": True})
    until_promotion(meko, orch)
    assert [(r["outcome"], r["was_indexing"]) for r in orch.result("I-1", "selflearn")["replayed"][:2]] == [("improved", False), ("no_change", True)]
