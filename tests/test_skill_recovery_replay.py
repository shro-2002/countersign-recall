"""The recorded recovery of a real withdrawn advisory, through today's code (offline)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import judges  # noqa: E402
import replay_skill_recovery as real  # noqa: E402
import skill_recovery  # noqa: E402
import skill_recovery_offline as offline  # noqa: E402
from skill_recovery import MODEL  # noqa: E402
from test_skill_recovery import both  # noqa: E402

from countersign import meko  # noqa: E402
from countersign.orchestrator import Orchestrator  # noqa: E402


@pytest.fixture(scope="module")
def outcome(tmp_path_factory):
    folder = tmp_path_factory.mktemp("replay")
    return folder, *real.replay(folder)


def test_every_step_of_the_recovery_holds(outcome):
    _, checks, _, _ = outcome
    assert len(checks) == 10 and [what for what, _, is_ok in checks if not is_ok] == []


def test_the_stand_in_stores_the_notice_as_meko_did():
    notice = f"# Countersign correction skill-recovery-1 {'0' * 16}\n{real.CASE['notice']}"
    assert sorted(map(len, real.as_meko_stores(notice))) == real.CASE["recorded"]["notice_chunk_lengths"]


def test_a_repeated_approval_is_not_a_persons_and_keeps_the_incident_open(outcome):
    _, _, report, state = outcome
    assert (state["outcome"], [o["kind"] for o in state["open"]]) == ("PARTIAL", ["simulated decisions"])
    assert "made by a script, not by a person" in report


def test_nothing_else_stays_open_once_a_person_approves(tmp_path, monkeypatch):
    approve = Orchestrator.approve
    monkeypatch.setattr(real, "SCRIPT", "ana")
    monkeypatch.setattr(Orchestrator, "approve", lambda self, incident, items, who: approve(self, incident, items, who, authenticated=True))
    assert real.replay(tmp_path)[2] == {"outcome": "RECOVERED", "open": []}


def test_the_report_names_who_approved_a_rewrite(outcome):
    _, _, report, _ = outcome
    [row] = [line for line in report.splitlines() if line.startswith("| Corrected |")]
    assert row.endswith(f"| {real.SCRIPT} (SIMULATED, not a person) |")


def test_the_report_does_not_call_the_same_model_independent(outcome):
    _, _, report, _ = outcome
    assert "independent model" not in report and f"checked by the same model ({MODEL})" in report


def test_the_recorded_result_is_kept_as_it_was():
    recorded = json.loads((real.DATA / "case.json").read_text())["recorded"]
    assert recorded["outcome"] == "PARTIAL" and len(recorded["open"]) == 2


@pytest.mark.parametrize("method", ["conventional", "countersign"])
def test_a_participant_can_do_the_real_case_without_keys(tmp_path, monkeypatch, method):
    study = tmp_path / "P1"
    offline.prepare(study)
    for owner, name in ((judges, "judge"), (judges, "LEDGER"), (meko, "connect")):
        monkeypatch.setattr(owner, name, getattr(owner, name))  # put back after the test
    monkeypatch.setattr(skill_recovery, "POLL_S", 0.01)
    monkeypatch.setenv("MEKO_DATAPACK_ID", "")
    judges.LEDGER = study / "study" / "spend.json"
    offline.use_recorded_answers()
    work = both(study, method, monkeypatch, "y")
    assert all(f["exactly the approved text"] and f["5 nothing else changed"] for f in skill_recovery.accept(work).values())
    if method == "countersign":  # a token was checked, so nothing is left open
        assert json.loads((work.dir / "record.json").read_text())["status"]["recovery"] == {"outcome": "RECOVERED", "open": []}


def test_the_recorded_times_come_from_the_event_logs():
    got = {m: (v["human_s"], v["machine_s"], v["active_s"], v["decisions"], v["cost_usd"]) for m, v in real.measured().items()}
    assert got == {"manual": (283, 0, 283, 0, 0), "conventional": (584, 23, 608, 4, 0.25), "countersign": (18, 185, 202, 1, 0.9)}
