"""The published approval record fits the final files, and the check notices when it does not."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_approvals as reconcile  # noqa: E402


@pytest.fixture
def saved(tmp_path, monkeypatch):
    """A copy of the record that a test may change."""
    data, copy = json.loads(reconcile.OUT.read_text()), tmp_path / "approvals.json"
    monkeypatch.setattr(reconcile, "OUT", copy)

    def problems_after(change) -> list[str]:
        change(data)
        copy.write_text(json.dumps(data))
        return reconcile.problems()
    return problems_after


def test_every_final_file_is_the_original_with_the_approved_text():
    assert reconcile.problems() == []


def test_lost_approvals_were_never_used_and_were_given_again():
    second = json.loads(reconcile.OUT.read_text())["deepmerge"]
    lost, again = ([a for a in second["approvals"] if a["ledger"] == ledger and a["kind"] == "rewrite"] for ledger in ("killed run", "restored run"))
    assert len(lost) == len(again) == 3 and {a["text_sha256"] for a in lost} == {a["text_sha256"] for a in again}
    assert second["killed_at"] < min(a["approved_at"] for a in lost) < second["restored_at"] < min(a["approved_at"] for a in again)


def test_an_approval_of_other_words_is_noticed(saved):
    def other_words(data):
        data["bbolt"]["approvals"][0].update(text_sha256="0" * 64, names="0" * 16)
    assert any("no approval" in p for p in saved(other_words))


def test_a_change_before_its_approval_is_noticed(saved):
    def too_early(data):
        data["bbolt"]["approvals"][0]["carried_out_at"] = "2026-12-26T00:00:00+00:00"
    assert any("before it" in p for p in saved(too_early))


def test_a_carried_out_rejection_is_noticed(saved):
    def anyway(data):
        data["deepmerge"]["approvals"][-1]["carried_out_at"] = "2026-12-27T00:00:00+00:00"
    assert any("without an approval" in p for p in saved(anyway))


@pytest.mark.parametrize("change", [
    lambda d: d["bbolt"]["notice"].update(approved_by_a_person=True),
    lambda d: d["deepmerge"]["approvals"].pop(-2),
    lambda d: d["deepmerge"]["approvals"][-2].update(approved_at="2026-12-26T23:00:00+00:00"),
    lambda d: d["bbolt"]["approvals"][1].update(approved_at="2026-12-26T23:00:00+00:00"),
    lambda d: d["bbolt"]["approvals"][0].update(mode="simulated"),
    lambda d: d["bbolt"]["approvals"][0].update(note="another-note"),
    lambda d: d["deepmerge"].update(killed_at="2026-12-26T12:50:00+00:00"),
    lambda d: d["deepmerge"].update(approvals=[a for a in d["deepmerge"]["approvals"] if a["ledger"] != "killed run"]),
    lambda d: d["bbolt"]["final_files"].update(kwatz="0" * 64),
], ids=["notice said to be approved", "notice approval gone", "notice approved too late", "promotion approved too late", "signed by a script", "another note", "killed after the approvals", "lost approvals left out", "another file"])
def test_the_check_notices(saved, change):
    assert saved(change)


def test_the_page_and_the_record_say_that_no_person_approved_the_first_notice():
    assert json.loads(reconcile.OUT.read_text())["bbolt"]["notice"]["approved_by_a_person"] is False
    assert "No person approved the notice" in (ROOT / "README.md").read_text()
