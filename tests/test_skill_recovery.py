"""Both methods of scripts/skill_recovery.py from start to commit, with scripted models, a fake Meko and a scripted approver."""

import json
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import judges  # noqa: E402
import skill_recovery  # noqa: E402
from test_documents import FILES, FIXED, PLANTED, WATCH, Meko  # noqa: E402

from countersign import meko as meko_client  # noqa: E402

ALL = {**FILES, "c.md": f"{PLANTED}\n"}
INCIDENT = {"incident": "I-1", "id": "FOO", "reference": "ref", "identifiers": ["CVE-2099-1"], "named_in_section": ["CVE-2099-1"],
            "wrong": "libfoo is vulnerable", "truth": "It was withdrawn.", "evidence": "CVE-2099-1 was withdrawn.",
            "wording": "Say it was withdrawn.",
            "acceptance": {"approved_section": FIXED, "practices": ["Keep backups"], "pending": "wait for", "unsupported": "is safe"}}


class Models(Meko):
    def judge(self, model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        assert (model, effort) == ("claude-sonnet-5-6", "low")
        if prompt.startswith(("You edit an instruction file", "You repair one section")):
            assert INCIDENT["wording"] in prompt  # every method gets the approved wording
        if prompt.startswith("You edit an instruction file"):
            return json.dumps([{"old": WATCH, "new": FIXED}])
        return self.ask(model, prompt, max_tokens)

    @asynccontextmanager
    async def connect(self, tag: str):
        yield self


@pytest.fixture
def study(tmp_path, monkeypatch) -> Path:
    fake = Models()
    monkeypatch.setattr(judges, "judge", fake.judge)
    monkeypatch.setattr(judges, "LEDGER", tmp_path / "study" / "claude-spend.json")
    monkeypatch.setattr(meko_client, "connect", fake.connect)
    monkeypatch.setattr(skill_recovery, "POLL_S", 0.01)
    monkeypatch.setenv("MEKO_DATAPACK_ID", "d")
    (tmp_path / "frozen").mkdir()
    for name, text in ALL.items():
        (tmp_path / "frozen" / name).write_text(text)
    (tmp_path / "incident.json").write_text(json.dumps(INCIDENT))
    return tmp_path


def both(study: Path, method: str, monkeypatch, answer: str) -> skill_recovery.Work:
    """The run, and an approver who gives the same answer to every item."""
    typed = iter(["a token of 16 chars", "a token of 16 chars"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(typed, "a token of 16 chars"))
    monkeypatch.setattr("builtins.input", lambda q: "ana" if "name" in q else answer if "[y" in q else "because")
    skill_recovery.approver_name(study / "runs" / "approver.json")
    work = skill_recovery.Work(method, study)
    person = threading.Thread(target=skill_recovery.review, args=(work,), daemon=True)
    person.start()
    skill_recovery.run(work)
    person.join(5)
    assert not person.is_alive()
    return work


@pytest.mark.parametrize("method", ["conventional", "countersign"])
def test_an_approved_run_commits_the_repair_and_nothing_else(study, monkeypatch, method):
    work = both(study, method, monkeypatch, "y")
    assert {n: (work.repo / n).read_text() for n in ALL} == {n: t.replace(WATCH, FIXED) for n, t in ALL.items()}
    assert len(work.git("log", "--format=%h").split()) == 1 + sum(WATCH in t for t in ALL.values())
    assert "ana" in work.git("log", "-1", "--format=%b")
    events = [json.loads(line)["event"] for line in (work.dir / "events.jsonl").read_text().splitlines()]
    assert events[0] == "run starts" and "review opened" in events and events[-2:] == ["run ends", "model usage"]
    assert "16 chars" not in (study / "runs" / "approver.json").read_text()


def test_countersign_keeps_who_approved_which_text_in_its_audit_log(study, monkeypatch):
    work = both(study, "countersign", monkeypatch, "y")
    decisions = json.loads((work.dir / "record.json").read_text())["decisions"]
    assert {(d["approver"], d["mode"]) for d in decisions.values()} == {("ana", "authenticated")}
    assert sorted(i.split(":")[0] for i in decisions) == ["review", "rewrite"]


def test_a_rejected_edit_is_never_committed(study, monkeypatch):
    work = both(study, "conventional", monkeypatch, "n")
    assert len(work.git("log", "--format=%h").split()) == 1 and (work.repo / "a.md").read_text() == ALL["a.md"]


def test_acceptance_catches_a_change_outside_the_section(study, monkeypatch):
    (study / "frozen" / "c.md").unlink()  # it does not name the claim
    work = both(study, "conventional", monkeypatch, "y")
    assert all(v for f in skill_recovery.accept(work).values() for k, v in f.items() if k != "stale copy left")
    assert not any(f["stale copy left"] for f in skill_recovery.accept(work).values())
    (work.repo / "a.md").write_text((work.repo / "a.md").read_text().replace("run it", "run  it"))
    assert not skill_recovery.accept(work)["a.md"]["5 nothing else changed"]


def test_an_edit_that_does_not_match_one_place_stops_the_run():
    with pytest.raises(ValueError, match="exactly one place"):
        skill_recovery.apply_edits("a a", '[{"old": "a", "new": "b"}]')


def test_untrusted_text_cannot_act_on_the_approvers_terminal():
    assert skill_recovery.visible("a\x1b[2Kb\u202e\u200b\r\n\tü") == "a<U+001B>[2Kb<U+202E><U+200B><U+000D>\n\tü"


def test_a_manual_repair_is_timed_and_a_forgotten_copy_is_found(study, monkeypatch):
    (study / "frozen" / "c.md").unlink()
    work = skill_recovery.Work("manual", study)

    def person(question: str) -> str:
        if question.startswith("Working"):
            (work.repo / "a.md").write_text(FILES["a.md"].replace(WATCH, FIXED))
        return ""
    monkeypatch.setattr("builtins.input", person)
    skill_recovery.manual(work)
    assert {n: f["stale copy left"] for n, f in skill_recovery.accept(work).items()} == {"a.md": False, "b.md": True}
    events = [json.loads(line)["event"] for line in (work.dir / "events.jsonl").read_text().splitlines()]
    assert events == ["run starts", "person has finished", "committed", "run ends"]
