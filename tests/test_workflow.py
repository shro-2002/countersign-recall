"""One report runs the whole investigation in the application's own code, on the recorded Cloud v3 answers (offline)."""

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import demo_server  # noqa: E402
from recorded_run import RecordedV3  # noqa: E402

from countersign.app import App, Busy  # noqa: E402
from countersign.orchestrator import Unauthorized  # noqa: E402
from countersign.workflow import incident_spec, load_workspace  # noqa: E402

TOKEN = "0123456789abcdef"
V3_RUN = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())
V3 = V3_RUN["incidents"]


@pytest.fixture
def credentials(monkeypatch):
    monkeypatch.setenv("COUNTERSIGN_APPROVERS", f"{demo_server.REVIEWER}:{TOKEN}")
    return {"approver": demo_server.REVIEWER, "token": TOKEN}


def wait(app: App, incident: str) -> dict:
    deadline = time.monotonic() + 30
    while app.running and time.monotonic() < deadline:
        time.sleep(0.01)
    return app.detail(incident)


def as_recorded(incident: str, plan: dict) -> dict:
    """The decisions of the recorded (simulated) reviewer, for every item the plan asks about now."""
    impact = V3[f"cs6-{incident}"]["results"]["impact"]
    notes = {f"review:{m}": "APPROVE" if m in impact["purge"] else "REJECT" for m in impact["reviewed"]}
    return {item: notes.get(item, "APPROVE") for item in plan["needed"]}


@pytest.fixture(params=["RC-31", "P-22"])
def started(request, tmp_path, credentials):
    app = demo_server.build(request.param, tmp_path / "demo.db", pause_s=0)
    return request.param, app, app.investigate(app.settings()["report"])["id"], credentials


def test_one_report_and_two_submissions_reach_the_recorded_result(started):
    name, app, incident, credentials = started
    first = wait(app, incident)
    assert first["status"] == "WAITING" and first["results"]["contain"] is None  # nothing repaired before a person has looked
    out = app.decide(incident, {**credentials, "decisions": as_recorded(name, first["plan"])})
    assert out["continued"]
    second = wait(app, incident)
    assert [i for i in second["plan"]["needed"] if i.startswith("review:")] == []
    assert app.decide(incident, {**credentials, "decisions": as_recorded(name, second["plan"])})["continued"]
    done, want = wait(app, incident), V3[f"cs6-{name}"]["results"]
    assert done["status"] == "CLOSED_PARTIAL", done["steps"]
    assert done["results"]["contain"]["purged_ids"] == want["contain"]["purged_ids"]
    assert done["results"]["contain"]["rewritten"] == want["contain"]["rewritten"]
    assert sorted(done["results"]["apply"]["applied"]) == sorted(want["apply"]["applied"])
    # The recorded run repaired both incidents side by side, so the kiosk's second search also met two notes that the payroll
    # repair had just edited. Here one incident runs alone: only the note that was put back may be flagged, or a recorded one.
    flagged = set(done["results"]["recurrence"]["reintroduced"])
    assert set(V3_RUN["reinjected"][name]) <= flagged <= set(want["recurrence"]["reintroduced"])
    assert {d["mode"] for d in done["decisions"].values()} == {"authenticated"}
    assert done["results"]["certify"]["report"]


def test_the_report_states_what_the_ledger_holds(started):
    name, app, incident, credentials = started
    decisions = as_recorded(name, wait(app, incident)["plan"])
    app.decide(incident, {**credentials, "decisions": decisions})
    app.decide(incident, {**credentials, "decisions": as_recorded(name, wait(app, incident)["plan"])})
    done, report = wait(app, incident), app.report(incident)
    queue = done["results"]["queue"]["queue"]
    changed = sum(q["verdict_before"] != q["verdict_after"] for q in queue)
    assert f"{len(queue)} past decisions had read a note" in report and f"{changed} came out differently" in report
    assert "Partially recovered" in report and "Demonstration." in report and "SIMULATED" not in report
    assert report.count("| Removed |") == len(done["results"]["contain"]["purged_ids"])
    assert "Fully recovered" not in report


def test_a_person_can_remove_a_note_that_both_models_kept(tmp_path, credentials):
    """M031 was missed in the recorded run. The reader of the entity's notes can have it removed in the same recall."""
    app = demo_server.build("P-22", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    plan = wait(app, incident)["plan"]
    missed = next(n for n in plan["mentions"] if n["text"].startswith("User recorded multiple login attempts"))
    assert missed["read_by"] and missed["id"] not in plan["needed"]
    app.decide(incident, {**credentials, "decisions": {**as_recorded("P-22", plan), missed["id"]: "APPROVE"}})
    detail = wait(app, incident)
    assert missed["id"][7:] in detail["results"]["contain"]["purged_ids"]
    with pytest.raises(ValueError, match="not awaiting"):  # too late now: memory has been repaired
        app.decide(incident, {**credentials, "decisions": {plan["mentions"][-1]["id"]: "APPROVE"}})


def test_without_the_standing_policy_every_removal_is_decided(tmp_path, credentials):
    app = demo_server.build("RC-31", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate({**app.settings()["report"], "remove_when_both_models_agree": False})["id"]
    detail = wait(app, incident)
    agreed = {f"review:{m}" for m, n in detail["results"]["hunt"]["notes"].items() if n["final"] == "PURGE"}
    assert agreed and agreed <= set(detail["plan"]["needed"])
    app.decide(incident, {**credentials, "decisions": {**dict.fromkeys(detail["plan"]["needed"], "REJECT"), "mentions": "APPROVE"}})
    assert wait(app, incident)["results"]["contain"]["purged_ids"] == []


def finish(app: App, name: str, incident: str, credentials: dict, first: dict | None = None) -> dict:
    app.decide(incident, {**credentials, "decisions": first or as_recorded(name, wait(app, incident)["plan"])})
    app.decide(incident, {**credentials, "decisions": as_recorded(name, wait(app, incident)["plan"])})
    return wait(app, incident)


def test_a_rejection_after_the_release_is_not_reported_as_an_approval(tmp_path, credentials):
    app = demo_server.build("RC-31", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    released = finish(app, "RC-31", incident, credentials)["results"]["apply"]["applied"][0]
    assert app.approve(incident, {**credentials, "items": [released], "decision": "REJECT"})["after_execution"] == [released]
    assert app.report(incident).count("REJECTED AFTERWARDS by reviewer") == 1
    assert "| reintroduced |" not in app.report(incident)  # a reader sees words, not the ledger's key


def test_removed_notes_are_not_listed_as_kept_and_unread(tmp_path, credentials):
    app = demo_server.build("RC-31", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    plan = wait(app, incident)["plan"]
    every_note = {n["id"]: "APPROVE" for n in plan["mentions"]}
    decisions = {i: d for i, d in as_recorded("RC-31", plan).items() if i != "mentions"}
    app.decide(incident, {**credentials, "decisions": {**decisions, **every_note}})
    detail = wait(app, incident)  # no reading list was signed, but nothing is left to read
    if any(s["status"] == "WAITING" and s["stage"] == "impact" for s in detail["steps"]):
        app.start(incident)
        detail = wait(app, incident)
    assert {i[7:] for i in every_note} <= set(detail["results"]["contain"]["purged_ids"])
    assert "not read by a person" not in app.report(incident)
    assert detail["plan"]["impact"]["unanswered"]  # the recording has no answer for these cases: not called a change


def test_an_error_is_shown_as_a_stop_and_not_as_a_question(tmp_path, credentials):
    app = demo_server.build("RC-31", tmp_path / "demo.db", pause_s=0)

    def broken(*_args, **_named):
        raise ValueError("the reviewing model is not available")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(RecordedV3, "_review", broken)
        incident = app.investigate(app.settings()["report"])["id"]
        detail = wait(app, incident)
        assert detail["status"] == "FAILED" and detail["plan"]["needed"] == []
    app.start(incident)
    assert wait(app, incident)["plan"]["needed"]


def test_nothing_continues_while_an_item_is_deferred(started):
    name, app, incident, credentials = started
    decisions = as_recorded(name, wait(app, incident)["plan"])
    later = next(i for i in decisions if i.startswith("review:"))
    assert not app.decide(incident, {**credentials, "decisions": {**decisions, later: "DEFER"}})["continued"]
    detail = app.detail(incident)
    assert detail["plan"]["needed"] == [later] and detail["results"]["contain"] is None


def test_a_bad_submission_stores_nothing(started):
    name, app, incident, credentials = started
    decisions = as_recorded(name, wait(app, incident)["plan"])
    for wrong in ({**decisions, "E9/unknown": "APPROVE"}, {**decisions, "mentions": "REJECT"}, {"mentions": "MAYBE"}, {}):
        with pytest.raises(ValueError):
            app.decide(incident, {**credentials, "decisions": wrong})
    with pytest.raises(Unauthorized):
        app.decide(incident, {**credentials, "token": "guess", "decisions": decisions})
    assert app.detail(incident)["decisions"] == {}


def test_a_restarted_server_resumes_and_repeats_no_action(tmp_path, credentials):
    """The first server dies while repairing memory. The second one finishes from the ledger."""
    state = tmp_path / "demo.db"
    app = demo_server.build("RC-31", state, pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    plan = wait(app, incident)["plan"]
    purge, calls = RecordedV3._memory_delete_by_id, []

    def dies_after_three(run, memory_id, **args):
        if len(calls) == 3:
            raise SystemExit("power cut")
        calls.append(memory_id)
        return purge(run, memory_id, **args)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(RecordedV3, "_memory_delete_by_id", dies_after_three)
        patch.setattr("threading.excepthook", lambda _: None)
        app.decide(incident, {**credentials, "decisions": as_recorded("RC-31", plan)})
        assert wait(app, incident)["results"]["contain"] is None
    again = demo_server.build("RC-31", state, pause_s=0)

    def counted(run, memory_id, **args):
        calls.append(memory_id)
        return purge(run, memory_id, **args)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(RecordedV3, "_memory_delete_by_id", counted)
        again.start(incident)
        detail = wait(again, incident)
    assert detail["results"]["contain"]["purged_ids"] == V3["cs6-RC-31"]["results"]["contain"]["purged_ids"]
    assert sorted(calls) == sorted(set(calls)) == detail["results"]["contain"]["purged_ids"]


def test_pages_answer_while_an_investigation_runs(tmp_path, credentials):
    app = demo_server.build("RC-31", tmp_path / "demo.db", pause_s=0.3)
    incident = app.investigate(app.settings()["report"])["id"]
    began = time.monotonic()
    assert app.detail(incident)["running"] and app.incidents() and time.monotonic() - began < 0.25
    with pytest.raises(Busy):
        app.start(incident)
    wait(app, incident)


REPORT = {"reference": "RC-31", "wrong": "NPS-4471 is a mule account.", "truth": "It is a payroll account.",
          "evidence": "Payments Risk withdrew the rating of NPS-4471.", "source": "Payments Risk", "identifiers": ["NPS-4471"]}


@pytest.mark.parametrize("change, message", [
    ({"evidence": ""}, "the evidence"),
    ({"evidence": "Another account was cleared."}, "does not mention"),
    ({"identifiers": []}, "at least one identifier"),
    ({"identifiers": "NPS-4471"}, "names of up to"),
    ({"aliases": ["the"]}, "significant word"),
    ({"reference": "RC 31; drop"}, "reference"),
    ({"truth": "x" * 1001}, "too long"),
    ({"remove_when_both_models_agree": "yes"}, "true or false"),
])
def test_a_report_that_cannot_be_investigated_is_refused(change, message):
    workspace = load_workspace(ROOT / "workspace.example.json")
    with pytest.raises(ValueError, match=message):
        incident_spec({**REPORT, **change}, workspace)


def test_a_report_cannot_widen_the_workspace():
    workspace = load_workspace(ROOT / "workspace.example.json")
    spec = incident_spec({**REPORT, "scope_agent_prefixes": [""], "datapack_id": "other", "agents": []}, workspace)
    assert {k: spec[k] for k in workspace} == workspace
