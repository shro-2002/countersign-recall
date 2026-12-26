"""The comparison kit scores both arms with one key. These sessions are made up by the test and are never written to runs/."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import comparison_study as study  # noqa: E402
import test_workflow as workflow  # noqa: E402


@pytest.mark.parametrize("incident, exposed", [("RC-31", 6), ("P-22", 14)])
def test_perfect_and_empty_manual_answers_get_the_best_and_the_worst_score(incident, exposed, tmp_path):
    key, label = study.answer_key(incident), {m: n for n, m in study.note_labels(incident).items()}
    path = tmp_path / "answers.json"
    path.write_text(json.dumps({"incident": incident, "notes": [label[m] for m in key["false"]], "decisions": key["remedies"]}))
    best = study.score(study.from_page(path, incident), key)
    total = len(key["false"])
    assert (best["false_notes_handled"], best["true_notes_harmed"], best["evidence_overlooked"]) == (f"{total}/{total}", 0, 0)
    assert best["right_remedies"] == best["affected_decisions_found"] == f"{exposed}/{exposed}"
    path.write_text(json.dumps({"incident": incident, "notes": [], "decisions": {}}))
    worst = study.score(study.from_page(path, incident), key)
    assert worst["evidence_overlooked"] == total + exposed and worst["right_remedies"] == f"0/{exposed}"


def test_removing_a_true_note_is_counted_and_a_contested_one_is_not():
    key = study.answer_key("P-22")
    other = next(m for m in study.note_labels("P-22").values() if m not in key["false"] | key["contested"])
    out = study.score({"handled": {other, *key["contested"]}, "exposed": set(), "remedies": {}}, key)
    assert out["true_notes_harmed"] == 1 and len(key["contested"]) == 5


@pytest.mark.parametrize("incident", ["RC-31", "P-22"])
def test_the_manual_page_shows_the_same_data_and_gives_nothing_away(incident):
    data = study.page_data(incident)
    run = study.RecordedV3(incident)
    assert len(data["notes"]) == run.f["hunt"]["scanned"] and len(data["decisions"]) == len(run.f["impact"]["decisions"])
    text = json.dumps(data)
    assert "contaminated" not in text and "PURGE" not in text and "SUPERSEDED" not in " ".join(n["text"] for n in data["notes"] if incident == "P-22")
    assert data["correction"] and not any(memory_id in text for memory_id in run.f["hunt"]["notes"])


def test_a_case_nobody_decided_earns_no_point(tmp_path, monkeypatch):
    """An unfinished Countersign session must not score better than an unfinished manual one."""
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"{workflow.demo_server.REVIEWER}:{workflow.TOKEN}")
    credentials, state = {"approver": workflow.demo_server.REVIEWER, "token": workflow.TOKEN}, tmp_path / "demo.db"
    app = workflow.demo_server.build("P-22", state, pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    key = study.answer_key("P-22")
    app.decide(incident, {**credentials, "decisions": workflow.as_recorded("P-22", workflow.wait(app, incident)["plan"])})
    queue = workflow.wait(app, incident)["results"]["queue"]["queue"]
    undecided = study.from_ledger(state)["remedies"]
    assert set(undecided) == {q["id"] for q in queue if q["action"] == "CONFIRM"}
    app.decide(incident, {**credentials, "decisions": workflow.as_recorded("P-22", workflow.wait(app, incident)["plan"])})
    workflow.wait(app, incident)
    assert study.score(study.from_ledger(state), key)["right_remedies"] == "14/14"


def test_a_name_is_refused_as_participant_code():
    with pytest.raises(study.argparse.ArgumentTypeError):
        study.code("Jane Doe")
