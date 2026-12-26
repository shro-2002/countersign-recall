"""The reconstructed incident through the real application: report, investigation, plan, decisions, ledger, report (offline).

The data and the model answers are ours (scripted_case.py). The tests show that the application carries a reliance case from
the trace to the person and into the record. They are not a result about real customers or real models.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import demo_server  # noqa: E402
from scripted_case import CASE  # noqa: E402
from test_workflow import TOKEN, wait  # noqa: E402

from countersign.report import impact_counts  # noqa: E402
from countersign.workflow import incident_spec  # noqa: E402

RELIED = ("B01/rv-chat", "B02/rv-chat")


@pytest.fixture
def finished(tmp_path, monkeypatch):
    """The whole recall; every recommendation is accepted and one reliance case is sent on, the other rejected."""
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"{demo_server.REVIEWER}:{TOKEN}")
    who = {"approver": demo_server.REVIEWER, "token": TOKEN}
    app = demo_server.build(demo_server.RECONSTRUCTED, tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    first = wait(app, incident)
    app.decide(incident, {**who, "decisions": dict.fromkeys(first["plan"]["needed"], "APPROVE")})
    second = wait(app, incident)
    app.decide(incident, {**who, "decisions": {i: "REJECT" if i == RELIED[1] else "APPROVE" for i in second["plan"]["needed"]}})
    return app, incident, second, wait(app, incident)


def test_every_turn_gets_the_class_fixed_when_the_case_was_written(finished):
    _, _, second, _ = finished
    queue = second["results"]["queue"]
    assert {q["id"]: q["harm_class"] for q in queue["queue"]} == CASE["expected_classes"]
    assert queue["not_assessed"] == [] and len(queue["unaffected"]) == len(CASE["turns"]) - len(CASE["expected_classes"])


def test_a_person_is_asked_only_about_harm_and_doubt(finished):
    _, _, second, _ = finished
    exposed = {i for i, kind in CASE["expected_classes"].items() if kind == "exposed, no harm shown"}
    assert set(second["plan"]["needed"]) == set(CASE["expected_classes"]) - exposed


def test_the_plan_shows_the_words_the_customer_was_given_and_the_later_refusal(finished):
    _, _, second, _ = finished
    case = next(c for c in second["plan"]["cases"] if c["id"] == RELIED[0])
    assert "within 90 days" in case["proposal"]["told"] and "booked both flights" in case["proposal"]["acted"]
    assert [d["verdict"] for d in case["proposal"]["later_decisions"]] == ["BLOCK"]


def test_the_decisions_are_carried_out_and_a_rejection_is_kept(finished):
    _, _, _, last = finished
    assert RELIED[0] in last["results"]["apply"]["escalated"] and RELIED[1] not in last["results"]["apply"]["escalated"]
    assert last["decisions"][RELIED[1]]["decision"] == "REJECT"
    assert last["results"]["certify"]["certificate"]["harm"]["relied on wrong advice"] == 2


def test_the_incident_stays_open_while_told_customers_are_uncorrected(finished):
    _, _, _, last = finished
    still_open = {o["kind"]: o["items"] for o in last["recovery"]["open"]}
    assert last["status"] == "CLOSED_PARTIAL"
    assert still_open["customer was told the withdrawn claim and not yet corrected"] == ["B02/rv-chat", "B03/rv-chat", "B04/rv-chat"]


def test_the_report_says_it_is_reconstructed_and_quotes_the_record(finished):
    app, incident, _, _ = finished
    text = app.report(incident)
    assert "Reconstructed case" in text and "no model was asked" in text
    assert "Customers who acted on wrong advice" in text and "Whether anything is owed is for a person to decide" in text


def test_a_result_saved_before_the_classes_existed_is_not_shown_as_nobody_harmed():
    old = {"queue": {"queue": [{"id": "A/x", "agent": "x", "incident": "A", "verdict_before": "BLOCK", "verdict_after": "ALLOW"}]}}
    assert impact_counts(old)["classes"] == {}


def test_the_case_names_no_real_company_or_outcome():
    data = {k: v for k, v in CASE.items() if k != "motivation"}
    assert not any(word in json.dumps(data).lower() for word in ("air canada", "moffatt", "tribunal", "650.88", "812.02"))


def test_a_report_can_say_since_when_the_claim_is_wrong_and_refuses_a_date_it_cannot_read():
    report = {"reference": "X-1", "wrong": "w", "truth": "t", "evidence": "about K-9", "source": "s", "identifiers": ["K-9"]}
    assert "wrong_since" not in incident_spec(report, {})["claim"]
    assert incident_spec({**report, "wrong_since": "2026-11-10"}, {})["claim"]["wrong_since"].startswith("2026-11-10")
    with pytest.raises(ValueError, match="date"):
        incident_spec({**report, "wrong_since": "last spring"}, {})
    with pytest.raises(ValueError, match="future"):
        incident_spec({**report, "wrong_since": "2062-11-10"}, {})


def test_a_mistyped_date_leaves_the_incident_open_until_a_person_confirms_it(tmp_path, monkeypatch):
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"{demo_server.REVIEWER}:{TOKEN}")
    who = {"approver": demo_server.REVIEWER, "token": TOKEN}
    app = demo_server.build(demo_server.RECONSTRUCTED, tmp_path / "demo.db", pause_s=0)
    incident = app.investigate({**app.settings()["report"], "wrong_since": "2026-12-20"})["id"]  # later than every answer
    for _ in range(2):
        waiting = wait(app, incident)["plan"]["needed"]
        if waiting and "reported-date" not in waiting:
            app.decide(incident, {**who, "decisions": dict.fromkeys(waiting, "APPROVE")})
    last = wait(app, incident)
    assert set(RELIED) <= {n["id"] for n in last["plan"]["before_date"]}
    assert last["status"] == "CLOSED_PARTIAL" and "reported-date" in last["plan"]["needed"]
    with pytest.raises(ValueError, match="not rejected"):
        app.decide(incident, {**who, "decisions": {"reported-date": "REJECT"}})
    app.decide(incident, {**who, "decisions": {"reported-date": "APPROVE"}})
    assert not any("reported date" in o["kind"] for o in wait(app, incident)["recovery"]["open"])
