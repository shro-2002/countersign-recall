"""Minimal real-human approval trial on non-sensitive demo data (no Meko, no model calls, no spend).

Runs the real Countersign approval path (App + Orchestrator + hash-chained audit) over one synthetic incident whose
queue holds a RELEASE item, an ESCALATE item and a CONFIRM item. Consequences are recorded in the audit chain only;
nothing outside this machine changes. Protocol: docs/human-approval-test.md.

  serve   start the console on http://127.0.0.1:8766 with this reviewer's own state file, open incident HT-1 and run it to
          the approval gate; prints the one-time approver token for the facilitator to hand to the reviewer
  record  re-verify the reviewer's chain and add their decisions and their timed answer to runs/human-trial.json, which the
          console and README show

Usage: uv run python scripts/human_approval_trial.py serve --reviewer R1
       uv run python scripts/human_approval_trial.py record --reviewer R1 --answer-seconds 74 --answer-points 3 \\
           --checks-correct 4 --builder no --witnessed-by <facilitator code>
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
from http.server import ThreadingHTTPServer
from pathlib import Path

from countersign.app import App, make_handler
from countersign.orchestrator import Orchestrator, WaitingForHuman

ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = Path(os.environ.get("TRIAL_STATE_DIR", ROOT / "state"))  # override for dry runs
RESULTS = ROOT / "runs" / "human-trial.json"
ANSWER_LIMIT_S, ANSWER_POINTS, CHECKS = 120, 3, 5
INCIDENT, PORT = "HT-1", 8766
QUEUE = [
    {"id": "HT-RELEASE", "action": "RELEASE", "verdict_before": "BLOCK", "verdict_after": "ALLOW",
     "activity": "Demo customer DEMO-101 pays a verified payroll provider; the payment was blocked because of a "
                 "withdrawn note. After repair the decision is ALLOW."},
    {"id": "HT-ESCALATE", "action": "ESCALATE", "verdict_before": "ALLOW", "verdict_after": "BLOCK",
     "activity": "Demo customer DEMO-202 was allowed; after repair the agent would BLOCK. Approve sends the case to a "
                 "fraud investigator; the customer is not blocked automatically."},
    {"id": "HT-CONFIRM", "action": "CONFIRM", "verdict_before": "ALLOW", "verdict_after": "ALLOW",
     "activity": "Demo customer DEMO-303: no change after repair (no decision needed)."},
]


async def intake(ctx):
    return {"demo": True, "note": "synthetic trial incident; no customer, no Meko"}


async def queue(ctx):
    return {"queue": QUEUE}


def awaiting(ctx) -> list[str]:
    final = {i for i, d in ctx.decisions().items() if d["decision"] in ("APPROVE", "REJECT")}  # DEFER keeps waiting
    return [q["id"] for q in QUEUE if q["action"] != "CONFIRM" and q["id"] not in final]


async def approval(ctx):
    if awaiting(ctx):
        raise WaitingForHuman(f"waiting for a person on {awaiting(ctx)}")
    return {"decisions": ctx.decisions()}


async def apply(ctx):
    approved, out = ctx.approved(), {"released": [], "escalated": [], "not_actioned": []}
    for q in (q for q in QUEUE if q["action"] != "CONFIRM"):
        if q["id"] not in approved:
            out["not_actioned"].append(q["id"])
            continue
        kind = q["action"]
        await ctx.once(f"{kind.lower()}:{q['id']}", kind, lambda: _record(q["id"], kind))
        out["released" if kind == "RELEASE" else "escalated"].append(q["id"])
    return out


async def _record(item: str, kind: str) -> dict:
    return {"item": item, "action": kind, "effect": "recorded only (demo incident)"}


HANDLERS = {"intake": intake, "queue": queue, "approval": approval, "apply": apply}


def orchestrator(state: Path, approvers: frozenset[str]) -> Orchestrator:
    state.parent.mkdir(parents=True, exist_ok=True)
    return Orchestrator(state, HANDLERS, approvers=approvers, backoff_s=0)


def verify(orch: Orchestrator, incident: str = INCIDENT) -> dict:
    prev, events = None, []
    for i, raw in enumerate(orch.chain(incident)):
        cert = json.loads(raw)
        if cert["seq"] != i or cert["prev"] != prev:
            raise SystemExit(f"audit chain broken at certificate {i}")
        prev, events = hashlib.sha256(raw).hexdigest(), events + [cert["event"]]
    return {"incident": incident, "chain_ok": True, "certificates": len(events), "head": prev,
            "status": orch.status(incident)["status"],
            "approval_events": [e for e in events if e.get("type", "").startswith("APPROVAL")],
            "actions": [e for e in events if e.get("type") == "ACTION"],
            "apply": orch.result(incident, "apply"),
            "label": "HUMAN TRIAL on a synthetic demo incident, witnessed by a facilitator; not a customer decision"}


def add_result(results: dict, reviewer: dict) -> dict:
    """One row per reviewer; recording the same reviewer again replaces their row."""
    others = [r for r in results.get("reviewers", []) if r["reviewer"] != reviewer["reviewer"]]
    rows = sorted([*others, reviewer], key=lambda r: r["reviewer"])
    explained = [r for r in rows if r["answer_points"] == ANSWER_POINTS and r["answer_seconds"] <= ANSWER_LIMIT_S]
    return {"what": "real people, synthetic demo incident, no Meko; protocol docs/human-approval-test.md",
            "reviewers": rows, "explained_within_2_minutes": f"{len(explained)}/{len(rows)}",
            "outside_the_team": sum(not r["builder"] for r in rows)}


def record(options: argparse.Namespace) -> dict:
    state = state_file(options.reviewer)
    if not state.exists():
        raise SystemExit(f"no trial for {options.reviewer}: run `serve --reviewer {options.reviewer}` first")
    orch = orchestrator(state, frozenset())
    asyncio.run(orch.run(INCIDENT))  # finish the stages a decision unblocked
    trial = verify(orch)
    decided = {item: e["decision"] for e in trial["approval_events"] if e["type"] == "APPROVAL" and e["mode"] == "authenticated"
               for item in e["items"]}
    if not decided:
        raise SystemExit(f"{options.reviewer} made no decision with the approver token: nothing to record")
    return {"reviewer": options.reviewer, "builder": options.builder == "yes", "witnessed_by": options.witnessed_by,
            "answer_seconds": options.answer_seconds, "answer_points": options.answer_points,
            "checks_correct": options.checks_correct, "decisions": decided, "certificates": trial["certificates"],
            "chain_head": trial["head"], "status": trial["status"]}


def state_file(reviewer: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,20}", reviewer):
        raise SystemExit("use a short reviewer code such as R1, never a name")
    return STATE_DIR / f"human-trial-{reviewer}.db"


def serve(approver: str) -> None:
    state = state_file(approver)
    token = secrets.token_hex(16)
    os.environ["COUNTERSIGN_APPROVERS"] = f"{approver}:{token}"
    os.environ.setdefault("COUNTERSIGN_OPERATOR_TOKEN", secrets.token_hex(16))
    os.environ["MEKO_TARGET"] = "none (demo trial)"  # shown in the console header; nothing calls Meko
    orch = orchestrator(state, frozenset({approver}))
    if INCIDENT not in {i for (i,) in orch.db.execute("select id from incidents")}:
        orch.open_incident(INCIDENT, {"demo": True})
    print(json.dumps(asyncio.run(orch.run(INCIDENT)), default=str)[:300])
    print(f"\nApprover '{approver}' one-time token (hand it to the reviewer privately, then close this terminal "
          f"view):\n{token}\n\nConsole: http://127.0.0.1:{PORT}/#/recovery/live:{INCIDENT}  (Ctrl+C to stop; then run `record`)")
    ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(App(orch))).serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Human approval and explainability trial (docs/human-approval-test.md)")
    commands = parser.add_subparsers(dest="command", required=True)
    serving, recording = commands.add_parser("serve"), commands.add_parser("record")
    for command in (serving, recording):
        command.add_argument("--reviewer", required=True, help="a code such as R1, never a name")
    recording.add_argument("--answer-seconds", type=int, required=True, help="time to answer 'why did the agent do that?'")
    recording.add_argument("--answer-points", type=int, choices=range(ANSWER_POINTS + 1), required=True)
    recording.add_argument("--checks-correct", type=int, choices=range(CHECKS + 1), required=True)
    recording.add_argument("--builder", choices=("yes", "no"), required=True, help="did this person help build it?")
    recording.add_argument("--witnessed-by", required=True, help="the facilitator's code")
    options = parser.parse_args()
    if options.command == "serve":
        serve(options.reviewer)
        return
    results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    RESULTS.write_text(json.dumps(add_result(results, record(options)), indent=1) + "\n")
    print(RESULTS.read_text())


if __name__ == "__main__":
    main()
