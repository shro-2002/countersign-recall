"""Try the whole recovery in the real application, offline: no keys, no network, no cost.

The server, orchestrator, ledger, approvals, safety checks and report are the live application's own code. Only Meko and the
models are stand-ins that repeat their recorded answers from the Cloud v3 run (synthetic customers). The decisions are yours
and are stored as such. If you decide differently from the recording, the safety checks react for real, but a recorded
answer cannot change; where the recording holds none, the customer goes to an investigator.

Stop the server at any point (Ctrl+C) and start it again: the page offers to resume, and no finished action runs twice.
BF-90 is a third, reconstructed incident (tests/scripted_case.py): customers acted on wrong advice while every decision stayed the
same. Its data and its model answers are written by us; the product code that handles them is the same.
Usage: uv run python scripts/demo_server.py [--incident RC-31|P-22|BF-90] [--session NAME] [--port 8767] [--fresh]
"""

import argparse
import asyncio
import os
import re
import secrets
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "scripts")]

from recorded_run import RecordedRun, RecordedV3  # noqa: E402
from scripted_case import CASE, ScriptedCase  # noqa: E402

from countersign.app import App, make_handler  # noqa: E402
from countersign.orchestrator import Orchestrator  # noqa: E402
from countersign.recall_stages import EVALUATED_PIPELINE, Stages  # noqa: E402
from countersign.recovery import recovery_state  # noqa: E402

REVIEWER = "reviewer"
STAGE_PAUSE_S = 1.2  # recorded answers come back at once: a pause makes each step visible
RECONSTRUCTED = CASE["claim"]["id"]  # invented data and scripted answers: wrong advice that customers acted on
ALIASES = {"P-22": ["lobby kiosk"], "RC-31": ["Northgate Payroll"]}
SOURCES = {"P-22": "Fraud Ops, verified 2026-12-14", "RC-31": "Payments Risk, verified 2026-12-15"}


def stand_in(incident: str) -> RecordedRun:
    return (ScriptedCase if incident == RECONSTRUCTED else RecordedV3)(incident)


def workspace(run: RecordedRun) -> dict:
    """The incident's own scope and agents, plus the report that fills the form."""
    claim = run.spec["claim"]
    is_reconstructed = claim["id"] == RECONSTRUCTED
    report = {"reference": claim["id"], "wrong": claim["wrong"], "truth": claim["truth"], "evidence": run.spec["evidence"],
              "source": CASE["source"] if is_reconstructed else SOURCES[claim["id"]], "identifiers": claim["identifiers"],
              "aliases": claim["aliases"] if is_reconstructed else ALIASES[claim["id"]]}
    return {**{k: v for k, v in run.spec.items() if k not in ("claim", "evidence")}, "recorded": "reconstructed" if is_reconstructed else True, "report": report}


def restore(run: RecordedRun, orch: Orchestrator) -> None:
    """After a restart, bring the stand-in memory to the state that the ledger says Meko was left in."""
    for (incident,) in orch.db.execute("select id from incidents order by created desc limit 1").fetchall():
        for (key,) in orch.db.execute("select key from actions where incident=? and kind='PURGE' and status='DONE'", (incident,)):
            run.memory.pop(key.rpartition(":")[2], None)
        after = {note["memory_id"]: note["after"] for note in run.f["contain"]["rewritten"]}
        for (key,) in orch.db.execute("select key from actions where incident=? and kind='REWRITE' and status='DONE'", (incident,)):
            run.memory[key.rpartition(":")[2]]["memory"] = after[key.rpartition(":")[2]]
        run.published = orch.result(incident, "publish") is not None
        if orch.result(incident, "recurrence") is not None:
            run.reinject()


def build(incident: str, state: Path, pause_s: float = STAGE_PAUSE_S) -> App:
    run = stand_in(incident)
    stages = Stages(run.connect, run.judge, **EVALUATED_PIPELINE)

    def paced(name: str, handler):
        async def stage(ctx):
            await asyncio.sleep(pause_s)
            if name == "intake":  # each investigation starts from the memory as it was before the recorded repair
                run.__init__(incident)
            if name == "recurrence":  # as in the recorded run: one false note comes back, to test the second search
                run.reinject()
            return await handler(ctx)
        return stage
    handlers = {name: paced(name, handler) for name, handler in stages.handlers().items()}
    orch = Orchestrator(state, handlers, approvers=frozenset({REVIEWER}), backoff_s=0, recovery=recovery_state)
    restore(run, orch)
    return App(orch, workspace(run))


def main() -> None:
    parser = argparse.ArgumentParser(description="The real application on recorded answers (offline)")
    parser.add_argument("--incident", choices=[*sorted(ALIASES), RECONSTRUCTED], default="RC-31",
                        help=f"{RECONSTRUCTED} is reconstructed: invented data, scripted answers")
    parser.add_argument("--session", default="demo", help="keeps each person's decisions apart; a code, never a name")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--fresh", action="store_true", help="start over: the earlier session file is kept under another name")
    options = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,20}", options.session):
        parser.error("--session: letters, digits and hyphens only")
    state = Path(os.environ.get("TRIAL_STATE_DIR", ROOT / "state")) / f"demo-{options.session}-{options.incident}.db"
    state.parent.mkdir(parents=True, exist_ok=True)
    if options.fresh and state.exists():
        state.rename(state.with_suffix(f".{secrets.token_hex(3)}.old"))
    token = secrets.token_hex(8)
    os.environ.update(COUNTERSIGN_APPROVERS=f"{REVIEWER}:{token}", COUNTERSIGN_OPERATOR_TOKEN=token,
                      MEKO_TARGET="scripted answers" if options.incident == RECONSTRUCTED else "recorded Cloud v3 answers")
    server = ThreadingHTTPServer(("127.0.0.1", options.port), make_handler(build(options.incident, state)))
    kind = "RECONSTRUCTED case: invented data, scripted answers" if options.incident == RECONSTRUCTED else "Recorded demonstration of"
    print(f"{kind} {options.incident}. No keys, no network, synthetic customers.\n\n"
          f"  Open:   http://127.0.0.1:{options.port}/#/report\n  Token:  {token}   (reviewer name: {REVIEWER})\n\nCtrl+C stops it.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Start it again to resume.")


if __name__ == "__main__":
    main()
