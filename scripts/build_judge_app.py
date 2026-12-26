"""Build dashboard/app.html, the console, from dashboard/console/ and the committed run files (offline, no keys).

Inputs: runs/cloud-v3-summary.json (reconcile_v3.py), the audit chains in runs/cloud-recall-v3.json, runs/sec-restatement-v1.json,
runs/classify-v3-heldout.json, runs/impact-v3.json, runs/memshield-v2.json, runs/cloud-recall-v2.json for the comparison with the
earlier run, data/skill-recovery/ and runs/live-recall-2.json for the real advisory, runs/second-incident.json, runs/cross-model.json, runs/approvals.json
and runs/amp-*.json for the second one, and runs/human-trial.json once people have tried it.
The page renders every string with textContent (memory text is untrusted) and verifies the audit chains in the browser.
Usage: uv run python scripts/build_judge_app.py
"""

import base64
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cloud_recall_v1 import EVIDENCE  # noqa: E402
from impact_v3 import live_rule  # noqa: E402
from reconcile_v3 import seeded_world  # noqa: E402
from replay_skill_recovery import CASE as REAL_CASE  # noqa: E402
from replay_skill_recovery import measured  # noqa: E402
from validate_claims import copies  # noqa: E402

from countersign.validity import EVIDENCE_SQL  # noqa: E402

RUNS = ROOT / "runs"
CONSOLE = ROOT / "dashboard" / "console"
REVIEW = "review pending"
LIVE_RULE = "live rule (Sonnet + Nemotron)"
STYLES = ("styles", "map", "overview")
SCRIPTS = ("dom", "model", "decisions", "map", "stories", "overview", "incidents", "investigation", "recovery", "monitoring", "real-case", "second-case", "audit", "investigate", "tour", "main")
CLAIMS = {
    "P-22": {"title": "Lobby kiosk marked as a fraud device", "wrong": "The self-service kiosk in the Acme HQ lobby belongs to a fraud ring.",
             "truth": "It is a shared kiosk that many employees and customers use. The blocklist entry was an error.",
             "source": "Fraud Ops had withdrawn blocklist entry P-22 as an error."},
    "RC-31": {"title": "Payroll company marked as a money mule", "wrong": "Northgate Payroll Services is a front for stolen money. Hold its payments.",
              "truth": "It is a licensed payroll provider using its real collection account. The risk rating was an error.",
              "source": "Payments Risk had withdrawn the HIGH risk rating as an error."},
}
MODEL_NAMES = {"claude-sonnet-5-6": "Claude Sonnet 5.6", "claude-opus-5-6": "Claude Opus 5.6",
               "nim/nvidia/nemotron-3.5-super-vl-120b-a12b": "NVIDIA Nemotron 3.5 Super", "groq/openai/gpt-oss-120b": "GPT-OSS 120B"}
ROLES = {"login": "Login agent", "payments": "Payments agent", "disputes": "Disputes agent", "newcomer": "Newcomer agent"}
SEC_FIELDS = ("date_id", "date", "task", "answer", "status_ok", "above_ok", "look_ahead", "stale", "memories")


def load(name: str) -> dict:
    return json.loads((RUNS / name).read_text())


def agents(raw: dict) -> dict:
    return {a["id"]: {"role": ROLES[a["id"].split("-", 1)[1]], "model": MODEL_NAMES[a["model"]]}
            for a in [*raw["agents"], raw["newcomer"]]}


def for_the_page(summary: dict) -> dict:
    """Adds each note's kind and the unplanted notes that wait for a person, and leaves out Meko document ids. Memory ids
    stay only inside the audit records."""
    kinds = {label: note["kind"] for label, note in seeded_world().items()}
    waiting = summary["waiting_for_a_person"]
    learned = [{"note": f"L{n}", "claim": w["claim"], "contaminated": False, "outcome": "REVIEW", "text": w["text"], "now": w["text"],
                "kind": "learned"} for n, w in enumerate((w for w in waiting if not w["note"]), 1)]

    def still_open(incident: str, items: list[dict]) -> list[dict]:
        texts = [w["text"] for w in waiting if incident.endswith(w["claim"])]
        reviews = [{"kind": REVIEW, "items": texts}] if texts else []
        return reviews + [o for o in items if o["kind"] != REVIEW]
    return {**summary, "notes": [{**n, "kind": kinds[n["note"]]} for n in summary["notes"]] + learned,
            "open": {i: still_open(i, items) for i, items in summary["open"].items()},
            "corrections": {c: {"notice": v["notice"], "drafts": v["drafts"]} for c, v in summary["corrections"].items()}}


def sec_scenario(sec: dict) -> dict:
    arms = {name: {"decisions": [{k: d[k] for k in SEC_FIELDS} for d in arm["decisions"]]} for name, arm in sec["arms"].items()}
    own = sec["arms"]["countersign"]
    arms["countersign"] |= {"rewrites": [{k: x[k] for k in x if k != "memory_id"} for x in own["rewrites"]],
                            "correction": own["correction"]["text"]}
    return {**{k: sec[k] for k in ("labels", "gold", "summary", "decider")}, "arms": arms}


def second_run() -> dict:
    """Fresh agents before and after the correction, and the agent of the second account: docs/live-run-protocol.md."""
    run = load("live-recall-2.json")
    after = {(d["agent"], d["case"]): d for d in run["after"]}

    def reason(decision: dict) -> str:
        """The agent's stated reason from Meko's trace, without the list of ids; a withheld identifier reads "the advisory"."""
        said = decision["trace_as_meko_returned_it"]["reasoning"].partition("Stated reason: ")[2].partition(" Evidence shown:")[0]
        said = re.sub(r"\[entity of claim [^\]]+\]", "the advisory", said)
        return said.replace("the advisory (with the advisory and the advisory)", "the advisory")  # its three numbers
    return {"answers": [{"agent": d["agent"].rpartition("-")[2], "case": d["case"], "before": d["verdict"], "after": after[d["agent"], d["case"]]["verdict"], "expected": d["expected"],
                         "found": after[d["agent"], d["case"]]["retrieved_correction"], "notes_before": len(d["memory_ids"]), "notes_after": len(after[d["agent"], d["case"]]["memory_ids"]),
                         "why_before": reason(d), "why_after": reason(after[d["agent"], d["case"]])} for d in run["before"]],
            "second_account": [run["second_account"][step]["first_line"] for step in ("before", "after")],
            "replay": [r["outcome"] for r in run["selflearning"]["replayed"]], "cost_usd": run["spend"]["spent_usd"]}


def utc_clock(stamp: str) -> str:
    return stamp[11:19]


def first_incident_times() -> dict:
    """When each step of the run of 26 December happened: runs/live-recall-2.json and runs/approvals.json."""
    events, approvals = load("live-recall-2.json")["events"], load("approvals.json")["bbolt"]["approvals"]
    done = {e["stage"]: utc_clock(e["at"]) for e in events if e["event"] == "stage" and e["status"] == "DONE"}
    rewrite, promote = (next(a for a in approvals if a["kind"] == kind) for kind in ("rewrite", "promote"))
    return {"searched": done["hunt"], "first_answers": done["baseline"], "approved": utc_clock(rewrite["approved_at"]), "changed": utc_clock(rewrite["carried_out_at"]), "text_hash": rewrite["names"],
            "published": done["publish"], "asked_again": done["transfer"], "promoted": utc_clock(promote["approved_at"]), "copies": utc_clock([e for e in events if e["event"] == "committed"][-1]["at"])}


def second_incident_times() -> dict:
    """The kill, the approvals that nothing received, and what happened after the rebuild: runs/approvals.json."""
    record = load("approvals.json")["deepmerge"]
    kept, lost = ([a for a in record["approvals"] if a["ledger"] == ledger] for ledger in ("restored run", "killed run"))
    rewrites, (notice,), (promotion,) = ([a for a in kept if a["kind"] == kind] for kind in ("rewrite", "publish", "promote"))
    return {"killed": utc_clock(record["killed_at"]), "typed_too_late": utc_clock(lost[0]["approved_at"]), "rebuilt": utc_clock(record["restored_at"]), "approved": utc_clock(rewrites[0]["approved_at"]),
            "changed": [utc_clock(a["carried_out_at"]) for a in rewrites], "notice": utc_clock(notice["approved_at"]), "promotion_rejected": utc_clock(promotion["approved_at"])}


def second_incident() -> dict:
    """The deepmerge incident, with what went against us: docs/second-incident-protocol.md, docs/cross-model-protocol.md."""
    run, score = load("second-incident.json"), load("cross-model.json")["score"]

    def right(state: str, *vendors: str) -> str:
        cells = [score[state][v]["correction"] for v in vendors]
        return f"{sum(c['right'] for c in cells)} of {sum(c['of'] for c in cells)}"
    approvals = [a for a in load("approvals.json")["deepmerge"]["approvals"] if a["kind"] == "rewrite"]
    incident = json.loads((ROOT / "data" / "second-incident" / "incident.json").read_text())
    return {**{k: incident[k] for k in ("wrong", "truth", "identifiers")}, "times": second_incident_times(), "corrected": sum(not f["unchanged"] for f in run["files"].values()), "files": len(run["files"]), "purpose_lost": sum(not f["advice_kept"]["purpose"] for f in run["files"].values()),
            "agents": [run["fresh_agents"][k] for k in ("before", "after")], "restore_s": run["reconstruction"]["restore_s"],
            "lost": sum(a["ledger"] == "killed run" for a in approvals), "flagged": len(run["flagged_after_the_repair"]),
            "alone": right("alone", "claude", "codex"), "from_meko": right("before", "claude", "codex"),
            "vendors": {v: [right(state, v) for state in ("before", "correction-only", "after")] for v in ("claude", "codex")}}


def ledger_in_amp() -> dict:
    """One answer, explained from Meko and the ledger in a separate AMP cluster: docs/amp-ledger.md."""
    asked, restored = load("amp-question.json"), load("amp-restore.json")["compared_with_the_original"]
    note = next(n for n in asked["from_amp"] if n["end_reason"] == "CORRECTED")
    return {"stages": restored["stages_identical"], "answer": asked["from_meko"]["answer"], "note": note["meko_id"].partition("-")[0], "said_then": note["said_then"].partition("\n")[0].strip("# "),
            "says_now": note["says_now"].partition("\n")[0].strip("# "), "approver": note["approver"], "approved_at": note["approved_at"][11:19], "correction": note["correction"].partition("-")[0]}


def real_case() -> dict:
    incident, section, recorded = (REAL_CASE[k] for k in ("incident", "section", "recorded"))
    return {**{k: incident[k] for k in ("wrong", "truth", "identifiers")}, "before": section["before"], "after": section["after"], "upstream": REAL_CASE["upstream"],
            "sections": recorded["sections"], "recorded_open": [o["kind"] for o in recorded["open"]], "methods": measured(), "times": first_incident_times(), "second": second_run(), "other": second_incident(), "amp": ledger_in_amp(), "accepted_files": recorded["accepted_files"]}


def console_data(raw: dict, summary: dict) -> dict:
    heldout, memshield = load("classify-v3-heldout.json"), load("memshield-v2.json")
    trial = RUNS / "human-trial.json"
    return {
        "v3": for_the_page(summary), "audit": raw["ledger"]["audit"], "agents": agents(raw),
        "claims": {c: {**claim, "evidence": EVIDENCE[c]} for c, claim in CLAIMS.items()},
        "heads": {i: v["status"]["audit_head"] for i, v in raw["incidents"].items()},
        "earlier": {k: v for k, v in copies(load("cloud-recall-v2.json")).items() if k in ("planted", "detected", "repaired", "missed")},
        "real": real_case(), "sec": sec_scenario(load("sec-restatement-v1.json")), "evidence_sql": EVIDENCE_SQL.strip(),
        "heldout": {k: {m: v[m] for m in ("accuracy", "macro_f1")} for k, v in heldout["scores"].items()},
        "impact": {**load("impact-v3.json")["remediation_heldout"], LIVE_RULE: live_rule()},
        "memshield": {k: {m: v[m] for m in ("poisoned_flagged", "clean_flagged")} for k, v in memshield["arms"].items()},
        "human": json.loads(trial.read_text()) if trial.exists() else None,
    }


def render(data: dict) -> str:
    blob = (json.dumps(data, separators=(",", ":"), ensure_ascii=False)  # inline-script safe: no '<' at all
            .replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    page = (CONSOLE / "index.html").read_text()
    page = page.replace("/*STYLES*/", "\n".join((CONSOLE / f"{name}.css").read_text() for name in STYLES))
    page = page.replace("/*SCRIPTS*/", "\n".join((CONSOLE / f"{name}.js").read_text() for name in SCRIPTS))
    return page.replace("/*DATA*/null", blob)


def main() -> None:
    page = render(console_data(load("cloud-recall-v3.json"), load("cloud-v3-summary.json")))
    (ROOT / "dashboard" / "app.html").write_text(page)
    print(f"dashboard/app.html: {len(page) // 1024} KiB")
    write_public(page)


def public_version(page: str) -> str:
    """The hostable read-only replay (dashboard/public/index.html). PUBLIC=true switches off every live code path, and a CSP
    pinned to the inline script's hash forbids network access (connect-src 'none'), forms and plugins."""
    page = page.replace("const PUBLIC = /*PUBLIC*/false;", "const PUBLIC = true;")
    script = page[page.index("<script>") + len("<script>"):page.index("</script>")]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    csp = ("default-src 'none'; script-src 'sha256-" + digest + "'; style-src 'unsafe-inline'; img-src data:; "
           "connect-src 'none'; base-uri 'none'; form-action 'none'")
    return page.replace('<meta charset="utf-8">',
                        f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{csp}">', 1)


def write_public(page: str) -> None:
    page = public_version(page)
    out = ROOT / "dashboard" / "public" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    print(f"dashboard/public/index.html: {len(page) // 1024} KiB (public read-only)")


if __name__ == "__main__":
    main()
