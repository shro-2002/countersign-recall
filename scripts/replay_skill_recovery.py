"""Replay the recovery of a real, withdrawn security advisory: offline, no keys, no cost.

Four public skill files told AI coding agents to wait for the fix of CVE-2026-33817, which had been rejected as a false positive.
The files, the advisory text, the models' answers and Meko's behaviour are those of the recorded run of 25 December 2026
(data/skill-recovery/); the product code is today's. So this shows what the code does now with what happened then. It is not a
new live run, and the recorded result stays as it was. The approval is repeated by this script, not given by a person, which is
why the incident cannot close as recovered here.
Usage: uv run python scripts/replay_skill_recovery.py [--out DIRECTORY]
"""

import argparse
import asyncio
import json
import re
import sys
import tempfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "scripts")]

from recorded_run import RecordedRun  # noqa: E402
from skill_recovery import MODEL, PIPELINE, diff, spec  # noqa: E402

from countersign import documents  # noqa: E402
from countersign.cloud_recall import Workspace  # noqa: E402
from countersign.orchestrator import Orchestrator  # noqa: E402
from countersign.recall_stages import Stages  # noqa: E402
from countersign.recovery import recovery_state  # noqa: E402
from countersign.report import recovery_report  # noqa: E402

DATA = ROOT / "data" / "skill-recovery"
CASE = json.loads((DATA / "case.json").read_text())
SCRIPT = "simulated-approver"
Check = tuple[str, str, bool]


class RecordedCase(RecordedRun):
    """Meko and the models, as they answered in the recorded run."""

    def __init__(self) -> None:
        self.memory = {f"other-team-{n}": dict(note) for n, note in enumerate(CASE["notes_of_other_teams"])}
        self.calls, self.traces, self.published, self.chunks = [], [], False, []

    def judge(self, model: str, prompt: str, tokens: int) -> str:
        section = CASE["section"]
        if prompt.startswith("You guard a review process"):
            return "NO"  # for all 122 sections and for the rewrite
        if prompt.startswith("You review sections"):
            return section["action"] if json.dumps(section["before"]) in prompt else "KEEP"
        if prompt.startswith("You repair one section"):
            return section["after"]
        if prompt.startswith("Write a correction notice"):
            return f"# title\n{CASE['notice']}"
        if prompt.startswith("You independently verify"):
            return CASE["verifier_reply"]
        raise AssertionError(f"the recording holds no answer to: {prompt[:120]}")

    def _memory_add(self, text: str, agent_id: str, **_) -> dict:
        memory_id = f"section-{len(self.memory)}"
        self.memory[memory_id] = {"agent_id": agent_id, "memory": text}
        return {"results": [{"id": memory_id, "memory": text, "event": "ADD"}]}

    def _memory_search(self, **_) -> dict:
        return {"results": []}

    def _knowledgebase_search(self, query: str, **_) -> dict:
        return {"results": [{"document_id": "notice", "chunk_text": c} for c in as_meko_stores(f"# {query}\n{CASE['notice']}")]}


def measured() -> dict:
    """What each method took in the recorded runs, from their event logs. `waiting` is the time until the person came: it depends on
    their day, not on the method. The model-assisted review holds an interruption, so its human time is an upper bound."""
    out = {}
    for method in ("manual", "conventional", "countersign"):
        events = [json.loads(line) for line in (DATA / "events" / f"{method}.jsonl").read_text().splitlines()]
        at = {e["event"]: datetime.fromisoformat(e["at"]) for e in events if e["event"] not in ("stage", "committed")}
        usage = next((e for e in events if e["event"] == "model usage"), {"calls": 0, "spent_usd": 0})
        start, end = at["run starts"], at["run ends"]
        if method == "manual":
            human, waiting, machine = at["person has finished"] - start, timedelta(), timedelta()
        else:
            human, waiting = at["review closed"] - at["review opened"], at["review opened"] - at["waiting for a person"]
            machine = end - start - human - waiting
        decisions = next((len(e["decisions"]) for e in events if e["event"] == "review closed"), 0)
        out[method] = {"human_s": round(human.total_seconds()), "machine_s": round(machine.total_seconds()), "waiting_s": round(waiting.total_seconds()),
                       "active_s": round((human + machine).total_seconds()), "decisions": decisions, "files": sum(e["event"] == "committed" for e in events),
                       "model_calls": usage["calls"], "cost_usd": round(usage["spent_usd"], 2)}
    return out


def as_meko_stores(notice: str) -> Iterator[str]:
    """One chunk for each heading, without list marks and link addresses, and with the lines joined, as observed in Meko."""
    title, *parts = re.split(r"(?m)^##? ", notice)[1:]
    for part in parts:
        heading, *lines = part.strip().split("\n")
        plain = (re.sub(r"\[(.+?)\]\(\S+?\)(?=[\s,.]|$)", r"\1", line.removeprefix("- ")) for line in lines)
        yield f"Section: {title.strip()} > {heading}\n\n{''.join(plain)}"


def replay(folder: Path) -> tuple[list[Check], str, dict]:
    """The ten steps: (what, detail, did it hold), the report, and the closing state."""
    incident, meko = CASE["incident"]["incident"], RecordedCase()
    originals = {name: (DATA / "files" / f["file"]).read_bytes().decode() for name, f in CASE["files"].items()}
    has_real_files = all(documents.digest(text) == CASE["files"][name]["sha256"] for name, text in originals.items())
    others = {i: m["memory"] for i, m in meko.memory.items()}

    class Session:
        async def __aenter__(self) -> Workspace:
            return Workspace(meko, "replay")

        async def __aexit__(self, *_) -> None:
            return None
    manifest = asyncio.run(documents.import_files(Session, "skillfiles-import", originals))
    orch = Orchestrator(folder / "ledger.db", Stages(meko.connect, meko.judge, **PIPELINE).handlers(), approvers=frozenset({SCRIPT}),
                        backoff_s=0, recovery=recovery_state)
    details = spec(CASE["incident"], "replay")
    orch.open_incident(incident, details)
    stop = asyncio.run(orch.run(incident))
    before_approval = {m["memory"] for m in meko.memory.values()}
    hunt, proposals = orch.result(incident, "hunt"), [json.loads(r) for (r,) in orch.db.execute(
        "select result from actions where kind='REWRITE_PROPOSAL'").fetchall()]
    false_ids = {p["memory_id"] for p in proposals}
    copies = sum(m in false_ids for f in manifest["files"].values() for m, _ in f["sections"])
    orch.approve(incident, [p["item"] for p in proposals], SCRIPT)
    asyncio.run(orch.run(incident))

    async def export() -> dict[str, str]:
        async with Session() as ws:
            return await documents.export_files(ws, "c", manifest, originals, orch.result(incident, "contain"))
    corrected, status = asyncio.run(export()), orch.status(incident)
    results = {s["stage"]: orch.result(incident, s["stage"]) for s in status["steps"]}
    report = recovery_report(incident, details, results, orch.decisions(incident), orch.chain(incident))
    changed = {name: sum(a != b for a, b in zip(documents.split(originals[name]), documents.split(corrected[name]), strict=True)) for name in originals}
    left = [name for name, text in corrected.items() if CASE["section"]["before"] in text]
    missing = results["publish"]["document"]["not_returned"]
    is_waiting = (stop["stage"], stop["status"]) == ("contain", "WAITING") and CASE["section"]["before"] in before_approval
    checks = [
        ("One report starts the investigation", CASE["incident"]["wrong"], stop["stage"] == "contain"),
        ("Authoritative evidence is on record", CASE["incident"]["reference"] + " (given with the report; Countersign does not fetch evidence itself)", details["evidence"] == CASE["incident"]["evidence"]),
        ("Affected copies are found", f"{copies} copies in {len(originals)} public files ({'files unchanged since the run' if has_real_files else 'FILES DIFFER'})", copies == len(originals) and has_real_files),
        ("Valid and invalid information are told apart", f"{hunt['scanned']} distinct sections read, {len(proposals)} wrong", (hunt["scanned"], len(proposals)) == (CASE["recorded"]["sections"], CASE["recorded"]["flagged"])),
        ("A targeted correction is prepared", "the wrong section only; the security advice in it is kept word for word", [p["after"] for p in proposals] == [CASE["section"]["after"]]),
        ("Identical corrections need one approval", f"1 decision for {copies} copies; nothing was changed before it", is_waiting),
        ("The approved change is applied", "all files equal the corrected files of the recorded run; 1 section differs in each", all(
            documents.digest(corrected[n]) == f["corrected_sha256"] for n, f in CASE["files"].items()) and set(changed.values()) == {1}),
        ("The correction is published and recognised", f"every sentence came back as approved; Meko returns no link addresses, so {len(missing['links'])} were not compared",
         results["publish"]["document"]["document_id"] == "notice" and not missing["lines"]),
        ("What is left is searched", f"{len(left)} files still hold the old text; {len(hunt['out_of_scope_flagged'])} unrelated notes of other teams reported, none touched",
         not left and not results["recurrence"]["reintroduced"] and all(meko.memory[i]["memory"] == t for i, t in others.items())),
        ("There is a record to audit", f"{len(orch.chain(incident))} linked records, head {status['audit_head'][:16]}", "# Recovery report" in report)]
    patch = "".join(diff(f"{name}.md", originals[name], corrected[name]) for name in originals)
    for name, text in {"report.md": report, "changes.patch": patch, "audit.jsonl": b"\n".join(orch.chain(incident)).decode() + "\n"}.items():
        (folder / name).write_text(text)
    return checks, report, status["recovery"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay the recovery of a real withdrawn advisory (offline)")
    parser.add_argument("--out", type=Path, help="where to keep the report, the patch and the audit record; must not hold a ledger yet")
    folder = parser.parse_args().out or Path(tempfile.mkdtemp(prefix="countersign-replay-"))
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / "ledger.db").exists():
        raise SystemExit(f"{folder} already holds a replay: choose another folder")
    checks, _, state = replay(folder)
    for n, (what, detail, is_ok) in enumerate(checks, 1):
        print(f"{'ok  ' if is_ok else 'FAIL'} {n:2} {what}: {detail}")
    then = ", ".join(o["kind"] for o in CASE["recorded"]["open"])
    print(f"\nRecorded run:  {CASE['recorded']['outcome']}, open: {then}\nThis replay:   {state['outcome']}, open: {', '.join(o['kind'] for o in state['open'])}")
    print(f"Models and Meko answered from the recording ({MODEL}). A script repeated the approval.\nFiles: {folder}")
    return 0 if all(is_ok for *_, is_ok in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
