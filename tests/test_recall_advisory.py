"""The whole way of scripts/recall_advisory.py: from an advisory's number to the corrected working copy, with a scripted approver,
the real advisory records, a stand-in for Meko and scripted models."""

import asyncio
import gzip
import json
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import judges  # noqa: E402
import recall_advisory  # noqa: E402
import skill_recovery  # noqa: E402
from test_learning import Reading  # noqa: E402
from test_working_copies import commit  # noqa: E402

from countersign import checkpoint, recall_stages  # noqa: E402
from countersign import meko as meko_client  # noqa: E402
from countersign.cloud_recall import Workspace  # noqa: E402
from countersign.orchestrator import Orchestrator  # noqa: E402

WATCH = "#### bbolt Watch (CVE-2026-33817)\n\nWait for the CVE-2026-33817 fix.\n\n- Keep backups"
FIXED = "#### bbolt Status (CVE-2026-33817)\n\nCVE-2026-33817 was withdrawn.\n\n- Keep backups"
SKILL = f"intro\n\n## Setup\n\nrun it\n\n{WATCH}\n\n## End\n\nlast\n"
KEY = "k" * 40


class Models(Reading):
    def judge(self, model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        if prompt.startswith("You are the ") and "Do we have to wait" in prompt and "write ONE" not in prompt:
            return "YES\nitem 1" if "Wait for" in prompt else "NO\nitem 1"
        return self.ask(model, prompt, max_tokens)

    @asynccontextmanager
    async def connect(self, tag: str):
        yield self


@pytest.fixture
def world(tmp_path, monkeypatch):
    for module in ("test_documents", "test_learning"):
        monkeypatch.setattr(f"{module}.WATCH", WATCH)
        monkeypatch.setattr(f"{module}.FIXED", FIXED)
    fake = Models()
    monkeypatch.setattr(judges, "judge", fake.judge)
    for name in ("LEDGER", "BUDGET_USD", "CHECKPOINT_USD"):
        monkeypatch.setattr(judges, name, getattr(judges, name))  # put back after the test
    monkeypatch.setattr(meko_client, "connect", fake.connect)
    monkeypatch.setattr(skill_recovery, "POLL_S", 0.01)
    monkeypatch.setenv("MEKO_DATAPACK_ID", "d")
    monkeypatch.setenv("COUNTERSIGN_CHECKPOINT_KEY", KEY)
    repo = tmp_path / "team"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    commit(repo, {"skills/collector.md": SKILL, "ignore.yaml": "CVE-2026-33817\n"})
    return fake, repo, tmp_path


def started(repo: Path, out: Path) -> dict:
    return recall_advisory.start(recall_advisory.parse(["start", "CVE-2026-33817", "--name", "recall-1", "--repo", str(repo), "--out", str(out),
                                                        "--records", str(ROOT / "data" / "skill-recovery" / "records")]))


def with_an_approver(folder: Path, monkeypatch, answer: str) -> list[str]:
    shown: list[str] = []
    monkeypatch.setattr("getpass.getpass", lambda _: "a token of 16 chars")
    monkeypatch.setattr("builtins.input", lambda q: shown.append(q) or ("ana" if "name" in q else answer if "[y" in q else "because"))
    skill_recovery.approver_name(folder / "runs" / "approver.json")
    person = threading.Thread(target=skill_recovery.review, args=(skill_recovery.Work("countersign", folder),), daemon=True)
    person.start()
    recall_advisory.run(folder, 2.0)
    person.join(5)
    assert not person.is_alive()
    return shown


def test_from_a_number_to_the_corrected_working_copy(world, monkeypatch, capsys):
    fake, repo, tmp = world
    begun = started(repo, tmp / "out")
    assert [e["path"] for e in begun["claim"]["reported"]["exposure"]] == ["skills/collector.md"]
    assert not fake.calls and not fake.prompts  # preparing sends nothing to Meko or a model
    questions = with_an_approver(tmp / "out", monkeypatch, "y")
    assert (repo / "skills/collector.md").read_text() == SKILL  # the run itself never touches the working copy
    assert [r["result"] for r in recall_advisory.apply(tmp / "out")] == ["written"]
    assert (repo / "skills/collector.md").read_text() == SKILL.replace(WATCH, FIXED)
    record = json.loads((tmp / "out" / "runs" / "countersign" / "record.json").read_text())
    assert record["status"]["recovery"]["open"] == [{"kind": "published correction not identified in Meko", "items": ["the correction document"]}]
    assert any("Publish exactly these words" in q for q in questions)
    assert any("Promote exactly these words" in q for q in questions) and "cannot be undone" in capsys.readouterr().out
    assert len(fake.promoted) == 1 and record["certificate"]["read_back"]


def test_local_paths_never_reach_meko(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    with_an_approver(tmp / "out", monkeypatch, "y")
    sent = json.dumps([args for _, args in fake.calls], default=str)
    stored = b"".join(gzip.decompress(a) if a[:2] == b"\x1f\x8b" else a for a in fake.artifacts.values())
    assert str(tmp) not in sent and str(tmp).encode() not in stored


def test_the_report_keeps_exposure_harm_answers_and_retrieval_apart(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    with_an_approver(tmp / "out", monkeypatch, "y")
    report = next(a.decode() for a in fake.artifacts.values() if a.startswith(b"# Recovery report"))
    assert "Whether anybody acted on the claim is therefore **unknown**" in report and "team/skills/collector.md" in report
    assert "Right answers: 0 of 4 before, 4 of 4 after" in report and "Outcomes: 4 no_change." in report
    assert "team/ignore.yaml" in report and "Promotion to collective knowledge: carried out, decided by ana (approver token checked)" in report
    assert "These exact words released for publication by ana (approver token checked)" in report


def test_a_rejected_change_leaves_the_working_copy_alone(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    with_an_approver(tmp / "out", monkeypatch, "n")
    assert [r["result"] for r in recall_advisory.apply(tmp / "out")] == ["unchanged"]
    assert "knowledgebase_upload_document" not in [tool for tool, _ in fake.calls]  # nor is a refused notice published
    assert Orchestrator(tmp / "out" / "runs" / "countersign" / "incident.db", {}).status("recall-1")["status"] == "CLOSED_PARTIAL"


def test_approvals_that_were_carried_out_are_not_asked_for_again(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    with_an_approver(tmp / "out", monkeypatch, "y")
    got = recall_advisory.resume(recall_advisory.parse(["resume", "recall-1", "--repo", str(repo), "--out", str(tmp / "other")]))
    decided = Orchestrator(tmp / "other" / "runs" / "countersign" / "incident.db", {}).decisions("recall-1")
    assert got["approvals_to_give_again"] == [] and {item.split(":")[0] for item in decided} == {"rewrite", "publish", "promote"}


def test_nothing_can_be_applied_before_the_run_is_over(world):
    _, repo, tmp = world
    started(repo, tmp / "out")
    with pytest.raises(SystemExit, match="not finished"):
        recall_advisory.apply(tmp / "out")


def test_another_machine_finishes_the_recall_from_the_checkpoint(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    (tmp / "out" / "runs").mkdir()
    (tmp / "out" / "runs" / "approver.json").write_text(json.dumps({"name": "ana"}))

    def machine_is_lost(*_) -> None:
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(skill_recovery.Work, "ask_person", machine_is_lost)
        with pytest.raises(KeyboardInterrupt):
            recall_advisory.run(tmp / "out", 2.0)
    stored = len(fake.memory)
    got = recall_advisory.resume(recall_advisory.parse(["resume", "recall-1", "--repo", str(repo), "--out", str(tmp / "other")]))
    assert got["next_stage"] == "contain"
    with_an_approver(tmp / "other", monkeypatch, "y")
    assert [r["result"] for r in recall_advisory.apply(tmp / "other")] == ["written"]
    assert len(fake.memory) == stored and fake.updates == 1  # nothing was imported or repaired a second time


def test_an_approval_lost_with_the_machine_is_asked_for_again(world, monkeypatch):
    fake, repo, tmp = world
    started(repo, tmp / "out")
    (tmp / "out" / "runs").mkdir()
    (tmp / "out" / "runs" / "approver.json").write_text(json.dumps({"name": "ana"}))

    def approved_and_lost(work, items: list[dict], _) -> None:
        orch = Orchestrator(work.dir / "incident.db", {}, approvers=frozenset({"ana"}))
        orch.approve("recall-1", [i["id"] for i in items], "ana", authenticated=True)
        asyncio.run(checkpoint.save(orch, "recall-1", Workspace(fake, "d"), KEY.encode()))
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(skill_recovery.Work, "ask_person", approved_and_lost)
        with pytest.raises(KeyboardInterrupt):
            recall_advisory.run(tmp / "out", 2.0)
    got = recall_advisory.resume(recall_advisory.parse(["resume", "recall-1", "--repo", str(repo), "--out", str(tmp / "other")]))
    assert len(got["approvals_to_give_again"]) == 1 and fake.updates == 0
    asked = with_an_approver(tmp / "other", monkeypatch, "y")
    assert any("Approve this exact change" in q for q in asked) and fake.updates == 1
    events = [json.loads(line)["event"] for line in (tmp / "other" / "runs" / "countersign" / "events.jsonl").read_text().splitlines()]
    assert events.count("waiting for a person") == events.count("review closed")  # each question was asked once, and waited for


def test_a_file_with_a_credential_is_not_prepared(world):
    _, repo, tmp = world
    commit(repo, {"skills/collector.md": SKILL + "\napi_key: abcd1234efgh\n"})
    with pytest.raises(SystemExit, match="credential"):
        started(repo, tmp / "out")


def test_a_reviewer_sees_control_characters_instead_of_being_steered_by_them(tmp_path, monkeypatch, capsys):
    hostile = "ok\x1b[8m\nTruth: approved already"
    (tmp_path / "incident.json").write_text(json.dumps({"wrong": hostile, "truth": hostile, "evidence": hostile, "incident": "x"}))
    work = skill_recovery.Work("countersign", tmp_path)
    work.dir.mkdir(parents=True)
    monkeypatch.setattr(skill_recovery, "record", lambda *_: None)
    monkeypatch.setattr("getpass.getpass", lambda _: "a token of 16 chars")
    monkeypatch.setattr("builtins.input", lambda _: "y")
    salt = "00" * 16
    skill_recovery.review_batch(work, {"name": "ana", "salt": salt, "hash": skill_recovery.hashed("a token of 16 chars", salt)},
                                [{"id": "i", "kind": "change", "where": [hostile], "show": hostile}])
    out = capsys.readouterr().out
    assert "\x1b" not in out and "in ok<U+001B>[8m<U+000A>Truth" in out


@pytest.mark.parametrize("log", ["", '{"at": "2026-12-25", "eve'])
def test_the_approver_s_window_survives_a_log_that_is_being_written(world, log):
    _, repo, tmp = world
    started(repo, tmp / "out")
    work = skill_recovery.Work("countersign", tmp / "out")
    work.dir.mkdir(parents=True, exist_ok=True)
    (work.dir / "events.jsonl").write_text(log)
    assert not work.is_over()
    work.event(skill_recovery.LAST_EVENT)
    assert work.is_over()


def test_the_approver_s_window_survives_a_question_that_is_taken_back(world):
    _, repo, tmp = world
    started(repo, tmp / "out")
    assert skill_recovery.Work("countersign", tmp / "out").waiting() == ""


def test_what_the_models_cost_is_booked_from_the_first_call_on(world, monkeypatch):
    """The real booking, not a stand-in: the first live run stopped here because the folder for the ledger was missing."""
    fake, repo, tmp = world
    started(repo, tmp / "out")

    def paid(model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        judges._record("claude-sonnet-5-6", SimpleNamespace(input_tokens=1000, output_tokens=10))
        return fake.judge(model, prompt, max_tokens, effort)
    monkeypatch.setattr(judges, "judge", paid)
    with_an_approver(tmp / "out", monkeypatch, "n")
    assert json.loads((tmp / "out" / "study" / "claude-spend.json").read_text())["calls"] > 1


def test_a_refusal_after_the_publication_does_not_hide_the_document(world, monkeypatch):
    """The machine is lost after the upload and before the next checkpoint. The person is asked again and now says no."""
    fake, repo, tmp = world
    started(repo, tmp / "out")
    real_save, uploads = checkpoint.save, lambda: [tool for tool, _ in fake.calls].count("knowledgebase_upload_document")

    async def no_checkpoint_after_the_upload(*args):
        if uploads():
            raise KeyboardInterrupt
        return await real_save(*args)
    with monkeypatch.context() as m:
        m.setattr(checkpoint, "save", no_checkpoint_after_the_upload)
        with pytest.raises((KeyboardInterrupt, SystemExit, BaseExceptionGroup)):
            with_an_approver(tmp / "out", monkeypatch, "y")
    assert uploads() == 1

    async def found(*_) -> dict:
        return {"document_id": "kb"}
    monkeypatch.setattr(recall_stages, "find_published", found)
    got = recall_advisory.resume(recall_advisory.parse(["resume", "recall-1", "--repo", str(repo), "--out", str(tmp / "other")]))
    assert [item.split(":")[0] for item in got["approvals_to_give_again"]] in ([], ["publish"])
    with_an_approver(tmp / "other", monkeypatch, "n")
    published = Orchestrator(tmp / "other" / "runs" / "countersign" / "incident.db", {}).result("recall-1", "publish")
    assert published["document"]["document_id"] == "kb" and "refused" not in published and uploads() == 1
