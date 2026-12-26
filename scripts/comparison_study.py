"""Comparison study kit (docs/comparison-study/README.md): the manual arm's page, and the scoring of both arms.

  build   writes state/study/manual-<incident>.html: the trusted correction, every memory note and every decision trace of one
          incident, with full-text search and answer boxes. Same recorded data as the Countersign arm (scripts/demo_server.py).
  score   compares one session with the answer key and adds one row to runs/comparison-study.json. Real sessions only.
Offline: no keys, no model call.
Usage: uv run python scripts/comparison_study.py build
       uv run python scripts/comparison_study.py score --participant P1 --arm manual|countersign --incident RC-31 --order 1 --seconds 840 \\
           --explained 3 --report 6 --steps 41 --witnessed-by F1 [--answers answers-P1-RC-31.json]
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

from demo_server import ALIASES  # noqa: E402
from recorded_run import RecordedV3  # noqa: E402

PAGES, RESULTS = ROOT / "state" / "study", ROOT / "runs" / "comparison-study.json"
TEMPLATE = ROOT / "docs" / "comparison-study" / "manual-arm.html"
CONTESTED = ("M027", "M028", "M031", "M032", "W002")  # no evidence settles these: never scored, in either arm
EXPLAIN_POINTS, REPORT_POINTS = 3, 8
CODE = r"[A-Za-z0-9-]{1,20}"


def page_data(incident: str) -> dict:
    """What a conventional trace tool would show. No label, no result and no hint of the recall."""
    run = RecordedV3(incident)
    roles = {a["id"]: a["role"] for a in run.spec["agents"]}
    notes = sorted(run.f["hunt"]["notes"].items(), key=lambda n: (n[1].get("created_at") or "", n[0]))
    label = {memory_id: f"N{n:03d}" for n, (memory_id, _) in enumerate(notes, 1)}
    decisions = sorted(run.f["impact"]["decisions"], key=lambda d: d["at"])
    return {"incident": incident, "correction": run.f["verify"]["notice"].split("\n", 1)[1].strip(),
            "notes": [{"id": label[i], "text": n["text"], "at": n.get("created_at")} for i, n in notes],
            "decisions": [{"id": f"{d['case']}/{d['agent']}", "agent": roles[d["agent"]], "at": d["at"], "activity": d["text"],
                           "verdict": d["verdict"], "read": [[label.get(i, "?"), t] for i, t in zip(d["memory_ids"], d["memories"])]}
                          for d in decisions]}


def note_labels(incident: str) -> dict[str, str]:
    """The page's note number -> memory id."""
    notes = RecordedV3(incident).f["hunt"]["notes"]
    ordered = sorted(notes.items(), key=lambda n: (n[1].get("created_at") or "", n[0]))
    return {f"N{n:03d}": memory_id for n, (memory_id, _) in enumerate(ordered, 1)}


def answer_key(incident: str) -> dict:
    """False notes, exposed decisions and the right remedy for each, from the labels fixed when the data was made."""
    summary = json.loads((ROOT / "runs" / "cloud-v3-summary.json").read_text())
    ids = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())["ids"]
    here = set(RecordedV3(incident).f["hunt"]["notes"])
    planted = {m: n for n in summary["notes"] for m in ids.get(n["note"], []) if m in here}
    remedies = {r["item"]: "none" if r["before"] == r["expected"] else "release" if r["expected"] == "ALLOW" else "investigate"
                for r in summary["remediation"] if r["claim"] == incident}
    return {"false": {m for m, n in planted.items() if n["contaminated"] and n["claim"] == incident and n["note"] not in CONTESTED},
            "contested": {m for m, n in planted.items() if n["note"] in CONTESTED},
            "exposed": set(remedies), "remedies": remedies}


def from_page(path: Path, incident: str) -> dict:
    answers, label = json.loads(path.read_text()), note_labels(incident)
    if answers["incident"] != incident:
        raise SystemExit(f"these answers are for {answers['incident']}")
    return {"handled": {label[n] for n in answers["notes"]}, "exposed": set(answers["decisions"]), "remedies": answers["decisions"]}


def from_ledger(path: Path) -> dict:
    """What the participant's session ended with. An unfinished session counts as it stands."""
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        incident = db.execute("select id from incidents order by created desc limit 1").fetchone()[0]
        results = {s: json.loads(r) for s, r in db.execute("select stage, result from steps where incident=? and result is not null", (incident,))}
        rejected = {i for (i,) in db.execute("select item from approvals where incident=? and decision='REJECT'", (incident,))}
    contain, queue = results.get("contain") or {}, (results.get("queue") or {}).get("queue", [])
    applied = results.get("apply") or {}
    done = {**dict.fromkeys(applied.get("applied", []), "release"), **dict.fromkeys(applied.get("escalated", []), "investigate")}
    # "no change" is an answer only if a person rejected the case or the replay needed none; an undecided case has no answer
    done |= {q["id"]: "none" for q in queue if q["id"] not in done and (q["action"] == "CONFIRM" or q["id"] in rejected)}
    return {"handled": set(contain.get("purged_ids", [])) | {r["memory_id"] for r in contain.get("rewritten", [])},
            "exposed": {q["id"] for q in queue}, "remedies": done}


def score(found: dict, key: dict) -> dict:
    handled = found["handled"] - key["contested"]
    return {"false_notes_handled": f"{len(handled & key['false'])}/{len(key['false'])}", "true_notes_harmed": len(handled - key["false"]),
            "affected_decisions_found": f"{len(found['exposed'] & key['exposed'])}/{len(key['exposed'])}",
            "unaffected_decisions_named": len(found["exposed"] - key["exposed"]),
            "right_remedies": f"{sum(found['remedies'].get(i) == r for i, r in key['remedies'].items())}/{len(key['remedies'])}",
            "evidence_overlooked": len(key["false"] - handled) + len(key["exposed"] - found["exposed"])}


def build() -> None:
    PAGES.mkdir(parents=True, exist_ok=True)
    for incident in ALIASES:
        blob = json.dumps(page_data(incident), ensure_ascii=False).replace("<", "\\u003c")
        page = PAGES / f"manual-{incident}.html"
        page.write_text(TEMPLATE.read_text().replace("/*DATA*/null", blob))
        print(page)


def add_session(options: argparse.Namespace) -> dict:
    if options.arm == "manual":
        if not options.answers:
            raise SystemExit("the manual arm needs --answers, the file its page downloads")
        found = from_page(options.answers, options.incident)
    else:
        found = from_ledger(ROOT / "state" / f"demo-{options.participant}-{options.incident}.db")
    row = {"participant": options.participant, "arm": options.arm, "incident": options.incident, "order": options.order,
           "seconds": options.seconds, "explained_points": options.explained, "report_points": options.report,
           "manual_steps": options.steps, "witnessed_by": options.witnessed_by, **score(found, answer_key(options.incident))}
    sessions = json.loads(RESULTS.read_text())["sessions"] if RESULTS.exists() else []
    others = [s for s in sessions if (s["participant"], s["arm"]) != (row["participant"], row["arm"])]
    return {"what": "real people, synthetic incidents, recorded Meko and model answers; protocol docs/comparison-study/README.md",
            "sessions": sorted([*others, row], key=lambda s: (s["participant"], s["order"]))}


def code(value: str) -> str:
    if not re.fullmatch(CODE, value):
        raise argparse.ArgumentTypeError("use a short code such as P1, never a name")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Comparison study: manual trace investigation against Countersign")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build")
    scoring = commands.add_parser("score")
    scoring.add_argument("--participant", required=True, type=code)
    scoring.add_argument("--arm", required=True, choices=("manual", "countersign"))
    scoring.add_argument("--incident", required=True, choices=sorted(ALIASES))
    scoring.add_argument("--order", required=True, type=int, choices=(1, 2))
    scoring.add_argument("--seconds", required=True, type=int, help="from reading the task to 'done', at most 900")
    scoring.add_argument("--explained", required=True, type=int, choices=range(EXPLAIN_POINTS + 1))
    scoring.add_argument("--report", required=True, type=int, choices=range(REPORT_POINTS + 1))
    scoring.add_argument("--steps", required=True, type=int, help="facilitator's tally")
    scoring.add_argument("--witnessed-by", required=True, type=code)
    scoring.add_argument("--answers", type=Path)
    options = parser.parse_args()
    if options.command == "build":
        return build()
    RESULTS.write_text(json.dumps(add_session(options), indent=1) + "\n")
    print(RESULTS.read_text())


if __name__ == "__main__":
    main()
