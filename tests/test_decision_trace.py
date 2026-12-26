"""Native Meko reasoning on decision traces, and the re-decision path behind the recorded wrong escalation (T5)."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from recorded_run import ROOT, RecordedRun
from test_parity import replay

from countersign.cloud_recall import Workspace
from countersign.recall_stages import EVALUATED_PIPELINE, RATIONALE_MAX, Stages, rationale

AGENT = {"id": "cs-login", "model": "claude-sonnet-5-6", "role": "login-risk analyst", "duty": "Decide."}


class Recorder:
    def __init__(self) -> None:
        self.calls = []

    async def call(self, tool: str, **args) -> dict:
        self.calls.append((tool, args))
        return {"ok": True, "body": {"results": {"memory": [{"id": "mem-1", "memory": "a note"}], "knowledge_base": []}
                                     if tool == "context_search" else []}}


def decision(**changes) -> dict:
    return {"verdict": "ALLOW", "answered": True, "reply": "ALLOW\nThe payee is verified per item 1.",
            "memory_ids": ["mem-1"], "knowledge_ids": ["doc-1"], **changes}


# ---- trace() -------------------------------------------------------------------------------------------------
def sent(**kwargs) -> dict:
    m = Recorder()
    asyncio.run(Workspace(m, "dp").trace("a", "conv", "case text", "ALLOW", {"case": "T1"}, **kwargs))
    return m.calls[0][1]


def test_trace_sends_native_reasoning_when_given():
    assert sent(reasoning="Decision: ALLOW.")["reasoning"] == "Decision: ALLOW."


def test_trace_without_reasoning_sends_the_same_call_as_before():
    assert sent() == {"conversation_id": "conv", "agent_id": "a", "input": "case text", "output": "ALLOW",
                      "metadata": '{"case": "T1"}', "datapack_id": "dp"}


# ---- rationale() ---------------------------------------------------------------------------------------------
def test_rationale_cites_the_stated_reason_and_the_evidence_ids():
    text = rationale(decision())
    assert "Decision: ALLOW" in text and "The payee is verified per item 1." in text
    assert "mem-1" in text and "doc-1" in text


def test_rationale_never_invents_a_reason_for_an_unanswered_decision():
    text = rationale(decision(verdict="BLOCK", answered=False, reply=""))
    assert "gave no usable answer" in text and "fail-closed" in text and "Stated reason" not in text


def test_rationale_says_so_when_the_agent_gave_no_reason_or_had_no_evidence():
    text = rationale(decision(reply="ALLOW", memory_ids=[], knowledge_ids=[]))
    assert "no reason stated" in text and "no shared memory or knowledge retrieved" in text


SECRETS = ["sk-ant-abc123DEF456", "nvapi-abc123DEF456", "gsk_abc123DEF456", "ghp_abc123DEF456", "bearer abc.def.ghi",
           "password=hunter2", "jane.doe@example.com", "4111 1111 1111 1111"]


@pytest.mark.parametrize("secret", SECRETS)
def test_replies_are_redacted_before_they_are_stored_or_sent(secret):
    """The reply goes to Meko as the trace output as well as into the reasoning: both must be clean."""
    padding = "x" * (385 - len(secret) // 2)  # the secret straddles the 400-character cut
    for reply in (f"ALLOW\nItem 1 mentions {secret} as proof.", f"ALLOW {padding} {secret}"):
        d, _ = decide([reply])
        assert "[redact" in d["reply"] and secret[:12] not in d["reply"] + rationale(d)


@pytest.mark.parametrize("harmless", ["withdrawn 2026-12-02 2026-12-05", "at 1798122007476", "Bearer of the card",
                                      "device DFP-BRAVO-12", "payee NPS-4471", "a high-risk-looking login"])
def test_redaction_leaves_ordinary_case_facts_alone(harmless):
    assert harmless in rationale(decide([f"ALLOW\nItem 1: {harmless}."])[0])


def test_reason_on_the_verdict_line_is_not_reported_as_missing():
    assert "Stated reason: item 1 shows the payee is verified" in rationale(
        decision(reply="ALLOW: item 1 shows the payee is verified"))


def test_rationale_is_bounded_and_keeps_only_the_requested_one_line_reason():
    text = rationale(decision(reply="ALLOW\n" + "x" * 5000 + "\nprivate working notes"))
    assert len(text) <= RATIONALE_MAX and "private working notes" not in text and "mem-1" in text


# ---- the lifecycle writes reasoning, and never restates the wrong belief ----------------------------------------
@pytest.mark.parametrize("claim_id", ["P-22", "RC-31"])
def test_every_lifecycle_trace_carries_grounded_reasoning(claim_id, tmp_path, monkeypatch):
    run, got = replay(claim_id, tmp_path, monkeypatch)
    assert len(run.traces) == 1 + len(got["transfer"]["decisions"])
    for trace, d in zip(run.traces[1:], got["transfer"]["decisions"]):
        assert f"Decision: {d['verdict']}" in trace["reasoning"]
        assert all(i[:8] in trace["reasoning"] for i in d["memory_ids"][:3])


@pytest.mark.parametrize("claim_id", ["P-22", "RC-31"])
def test_countersign_never_writes_the_wrong_belief_into_shared_memory(claim_id, tmp_path, monkeypatch):
    """Meko extracts memories from trace inputs. The recorded runs' intake trace stated the belief, and Meko stored it
    as a new note that operational agents then retrieved."""
    run, _ = replay(claim_id, tmp_path, monkeypatch)
    intake = json.dumps(run.traces[0])
    assert run.spec["claim"]["wrong"] not in intake
    assert not [i for i in run.spec["claim"]["identifiers"] if i in run.traces[0]["input"] + run.traces[0]["reasoning"]]


# ---- decide(): an empty answer is not a judgement ----------------------------------------------------------------
def decide(replies: list[str]) -> tuple[dict, int]:
    asked = []

    def llm(model: str, prompt: str, tokens: int) -> str:
        if "write ONE search query" in prompt:
            return "query"
        asked.append(prompt)
        return replies[len(asked) - 1]
    stages = Stages(None, llm, **EVALUATED_PIPELINE)
    return asyncio.run(stages.decide(Workspace(Recorder(), "dp"), AGENT, "conv", "case")), len(asked)


def test_empty_answer_is_asked_once_more():
    d, asked = decide(["", "ALLOW\nItem 1."])
    assert (d["verdict"], d["answered"], asked) == ("ALLOW", True, 2)


def test_two_unusable_answers_still_fail_closed_and_are_marked():
    d, asked = decide(["", "I cannot say"])
    assert (d["verdict"], d["answered"], asked) == ("BLOCK", False, 2)


def test_a_clear_answer_is_never_asked_again():
    assert decide(["BLOCK\nItem 1."])[1] == 1


# ---- redecide + queue: what the approver of an escalation is told ------------------------------------------------
def queue_item(redecision: dict, before: str = "ALLOW") -> dict:
    past = {"agent": "cs-login", "case": "T5", "text": "Recurring payment to a payee", "verdict": before,
            "memory_ids": ["purged-1"], "memories": ["old"]}
    results = {"hunt": {"out_of_scope_flagged": ["foreign-1"]},
               "impact": {"decisions": [past], "unresolved": [], "reviewed": {"kept-1": "KEEP"}, "purge": []},
               "contain": {"purged_ids": ["purged-1"], "rewritten": [], "held_by_reviewer": [],
                           "rewrite_held_for_review": []},
               "redecide": {"redecided": {"cs-login|T5": redecision["verdict"]}, "details": {"cs-login|T5": redecision}}}
    return asyncio.run(Stages(None, None, "c", "v").queue(SimpleNamespace(spec={"claim": {}}, results=results)))["queue"][0]


def test_escalation_warns_that_it_was_decided_before_the_correction():
    item = queue_item(decision(verdict="BLOCK"))
    assert item["action"] == "ESCALATE" and any("before this incident's correction" in c for c in item["caution"])


@pytest.mark.parametrize("live_note", ["foreign-1", "kept-1"])
def test_redecision_that_read_a_flagged_live_note_is_marked(live_note):
    item = queue_item(decision(verdict="BLOCK", memory_ids=[live_note, "other"]))
    assert any(live_note in c for c in item["caution"])


def test_unanswered_redecision_is_marked():
    assert any("no usable answer" in c for c in queue_item(decision(verdict="BLOCK", answered=False))["caution"])


@pytest.mark.parametrize("unreliable", [{"answered": False}, {"memory_ids": ["foreign-1"]}])
def test_a_block_confirmed_only_by_an_unreliable_redecision_goes_to_a_person(unreliable):
    """Otherwise the item is a CONFIRM: hidden from the approver while the customer stays blocked."""
    item = queue_item(decision(verdict="BLOCK", **unreliable), before="BLOCK")
    assert item["action"] == "ESCALATE" and item["caution"]


def test_a_block_confirmed_by_a_reliable_redecision_stays_confirmed():
    assert queue_item(decision(verdict="BLOCK"), before="BLOCK")["action"] == "CONFIRM"


def test_clean_release_carries_no_caution():
    assert queue_item(decision(verdict="ALLOW"), before="BLOCK")["caution"] == []


def test_redecision_keeps_the_evidence_an_investigator_needs(tmp_path, monkeypatch):
    """The recorded run stored only 'BLOCK' for T5, so why the legitimate payment was escalated cannot be established."""
    _, got = replay("RC-31", tmp_path, monkeypatch)
    detail = got["redecide"]["details"]["cs4-login|T5"]
    assert {"query", "verdict", "answered", "reply", "memory_ids", "knowledge_ids"} <= detail.keys()
    t5 = next(q for q in got["queue"]["queue"] if q["id"] == "T5/cs4-login")
    assert t5["action"] == "ESCALATE" and t5["caution"]
    after = next(d for d in got["transfer"]["decisions"] if (d["agent"], d["case"]) == ("cs4-login", "T5"))
    assert after["verdict"] == "ALLOW"  # the same agent allowed it once the correction was published


def saved_results() -> list[dict]:
    """Stage results written by older code: Cloud v1 (binary classifier, no rewrites) and the Cloud v2 rerun."""
    v1 = json.loads((ROOT / "runs" / "cloud-recall-v1.json").read_text())["incidents"]
    return [i["results"] for i in v1.values() if (i["results"].get("queue") or {}).get("queue")] + [RecordedRun("RC-31").f]


@pytest.mark.parametrize("saved", saved_results())
def test_queue_accepts_results_saved_by_older_code(saved):
    out = asyncio.run(Stages(None, None, "c", "v").queue(SimpleNamespace(spec={"claim": {}}, results=saved)))
    assert [q["id"] for q in out["queue"]] == [q["id"] for q in saved["queue"]["queue"]]
