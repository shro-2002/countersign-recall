"""The prepared experiments ask what their protocols froze, and nothing else changes between the versions (offline, no model)."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cause_test  # noqa: E402
import cross_model  # noqa: E402
import recall_advisory  # noqa: E402
import repair_or_notice  # noqa: E402

from countersign import advisory  # noqa: E402
from countersign.audit import sha256  # noqa: E402

SECOND = ROOT / "data" / "second-incident"


def frozen(page: str) -> list[str]:
    return re.findall(r"`([0-9a-f]{64})`", (ROOT / "docs" / page).read_text())


def test_the_scripts_and_inputs_are_the_frozen_ones():
    assert frozen("cause-test-protocol.md") == [sha256((ROOT / "scripts" / name).read_bytes()) for name in ("cause_test.py", "repair_or_notice.py")]
    assert frozen("second-incident-protocol.md") == [sha256((SECOND / name).read_bytes()) for name in ("incident.json", "questions.json")]


def test_only_the_named_notes_differ_between_the_versions():
    cases = cause_test.cases()
    assert len(cases) == 21 and sum(c["live"] != c["expected"] for c in cases) == 10
    for c in cases:
        stored = [row["text"] for row in cause_test.shown_in("as stored", c)]
        false = [stored[i] for i in c["false"]]
        assert [row["text"] for row in cause_test.shown_in("without the false notes", c)] == [t for t in stored if t not in false]
        assert len(cause_test.shown_in("without the first false note", c)) == len(stored) - bool(false)
        assert [row["verified_correction"] for row in cause_test.shown_in("with a trusted correction", c)] == [False] * len(stored) + [True, True]


def test_every_decision_that_was_wrong_had_read_a_false_note():
    assert all(c["false"] for c in cause_test.cases() if c["live"] != c["expected"])


def test_an_empty_answer_is_counted_apart():
    row = {"live": "BLOCK", "expected": "ALLOW", "condition": "as stored"}
    counted = cause_test.summary([{**row, "verdict": v} for v in ("BLOCK", "ALLOW", "NO ANSWER")])["as stored"]["all"]
    assert counted == {"of": 3, "wrong": 1, "no_answer": 1}


def test_the_four_versions_show_the_repair_and_the_notice_apart():
    spec = {"agents": [{"id": "r", "role": "a", "duty": "b", "model": "m"}], "reader_cases": [{"id": "q", "text": "?", "options": ["YES", "NO"], "expected": "NO"}]}
    results = {"contain": {"rewritten": [{"before": "OLD", "after": "NEW"}]}, "verify": {"notice": "NOTICE"}, "baseline": {"decisions": [{"agent": "r", "case": "q", "memories": ["OLD", "x"]}]}}
    shown = {q["version"]: ["OLD" in q["prompt"], "NEW" in q["prompt"], "NOTICE" in q["prompt"]] for q in repair_or_notice.questions(spec, results)}
    assert shown == {"neither": [True, False, False], "repaired section only": [False, True, False], "notice only": [True, False, True], "both": [False, True, True]}


def test_a_finished_test_is_not_repeated(tmp_path, monkeypatch):
    done = tmp_path / "done.json"
    done.write_text("{}")
    monkeypatch.setattr(sys, "argv", ["cause_test.py", "--run", str(done), "--budget-usd", "1"])
    with pytest.raises(SystemExit, match="runs once"):
        cause_test.main()


def test_the_second_incident_is_written_from_the_saved_public_records():
    records, _ = advisory.collect(["CVE-2026-93753"], recall_advisory.saved_answers(SECOND / "records"))
    written, saved = advisory.incident("deepmerge-live", records), json.loads((SECOND / "incident.json").read_text())
    assert all(saved[key] == written[key] for key in ("wrong", "truth", "evidence", "identifiers", "id"))
    assert saved["reader_cases"] == written["reader_cases"] + json.loads((SECOND / "questions.json").read_text())


def test_the_cross_model_questions_and_scripts_are_the_frozen_ones():
    assert frozen("cross-model-protocol.md") == [sha256(path.read_bytes()) for path in (cross_model.QUESTIONS, ROOT / "scripts" / "cross_model.py", ROOT / "scripts" / "incident_audit.py")]


def test_an_agent_is_told_neither_the_answer_nor_that_something_was_corrected():
    for q in json.loads(cross_model.QUESTIONS.read_text()):
        prompt = cross_model.PROMPT.format(datapack="d", conversation="c", agent="a", question=q["text"], options=", ".join(q["options"])).lower()
        assert "withdrawn" not in prompt and "rejected" not in prompt


def test_both_records_give_the_ids_that_the_search_returned():
    reply = [{"type": "text", "text": json.dumps({"results": {"memory": [{"id": "m1", "memory": "old"}], "knowledge_base": [{"document_id": "d1"}]}, "match_quality": "high"})}]
    claude = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": "mcp__meko__context_search", "input": {"datapack_id": "p"}}]}},
              {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": reply}]}}, {"type": "result", "result": "NO\nd1", "total_cost_usd": 0.01}]
    codex = [{"type": "item.completed", "item": {"type": "error", "message": "a notice, not a call"}},
             {"type": "item.completed", "item": {"type": "mcp_tool_call", "tool": "context_search", "arguments": {"datapack_id": "p"}, "result": {"content": reply}}},
             {"type": "item.completed", "item": {"type": "agent_message", "text": "NO\nd1"}}, {"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 2}}]
    for vendor, events in (("claude", claude), ("codex", codex)):
        got = cross_model.READ[vendor](events)
        assert [c["tool"] for c in got["calls"]] == ["context_search"] and cross_model.verdict(got["text"], ["YES", "NO"]) == "NO"
        assert cross_model.found(got["calls"]) == {"memories": {"m1": "old"}, "documents": ["d1"], "conversation_hits": 0, "match_quality": ["high"]}


def test_a_right_answer_without_the_correction_and_a_foreign_source_are_both_visible():
    seen = {"memories": {"s1": "x", "learned": "y"}, "documents": [], "conversation_hits": 0, "match_quality": ["low"]}
    row = {"state": "after", "vendor": "codex", "question": "q", "repeat": 0, "kind": "correction", "verdict": "NO", "expected": "NO", "outside_calls": [], "found": seen}
    known = {"after": {"documents": ["d1"], "claim_sections": ["s1"], "sections": ["s1"]}}
    assert cross_model.score([row], known)["after"]["codex"]["correction"] == {"of": 1, "right": 1, "no_answer": 0, "searches": 1, "correction_document_found": 0, "claim_section_found": 1}
    assert cross_model.strange([row], known)[0]["other_ids"] == ["learned"]


def test_a_session_that_broke_off_counts_with_the_most_it_could_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(cross_model, "ANSWERS", tmp_path / "answers.jsonl")
    monkeypatch.setattr(cross_model, "FAILED", tmp_path / "failed.jsonl")
    (tmp_path / "answers.jsonl").write_text('{"usd": 0.02}\n{"usd": null}\n')
    (tmp_path / "failed.jsonl").write_text('{"vendor": "claude"}\n{"vendor": "codex"}\n')
    assert cross_model.spent() == pytest.approx(0.02 + cross_model.ONE_ANSWER_USD)


@pytest.mark.parametrize(("publish", "datapack", "why"), [(None, "other", "not published yet"), ({"document": {}, "refused": "publish:1"}, "other", "refused"),
                                                          ({"document": {"document_id": "d"}}, "own", "another, empty datapack")])
def test_the_alternative_publishes_only_what_a_person_approved_and_elsewhere(tmp_path, monkeypatch, publish, datapack, why):
    monkeypatch.setattr(cross_model, "finished", lambda _: ({}, {"publish": publish, "datapack": "own"}))
    with pytest.raises(SystemExit, match=why):
        cross_model.prepare(tmp_path, datapack)
