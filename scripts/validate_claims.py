"""Check every registered public claim against the raw run files (offline, no keys, writes nothing).

analysis/claim-evidence-registry.json lists each claim with its value, definition, sources and public wording. For each:
  1. the value is recomputed here from the raw artifacts (not from the summary files it is usually quoted from);
  2. each quoted wording must still be present in the named public file;
  3. no superseded wording may appear on any public surface.
Usage: uv run python scripts/validate_claims.py
"""

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from impact_v3 import live_rule  # noqa: E402
from reconcile_v2 import claim_of, world_labels  # noqa: E402
from reconcile_v3 import seeded_world as world_labels_v3  # noqa: E402
from reconcile_v3 import summarise  # noqa: E402

from countersign.audit import sha256  # noqa: E402
from countersign.recovery import recovery_state  # noqa: E402

REGISTRY = ROOT / "analysis" / "claim-evidence-registry.json"
STATUSES = {"VERIFIED", "VERIFIED_WITH_LIMITS", "NOT_YET_VERIFIED"}
CLAIMS = ("P-22", "RC-31")
CUSTOMER = re.compile(r"SYN-\d+")
OWN_INCIDENT_NOTE = re.compile(r"\bcs\d\w*-(P-22|RC-31)\b")


def load(name: str) -> dict:
    return json.loads((ROOT / "runs" / name).read_text())


def correct(decisions: list[dict], expected: dict) -> int:
    return sum(d["verdict"] == expected[d["case"]] for d in decisions)


def copies(run: dict) -> dict:
    """Outcome of every planted copy, from the raw hunt / contain / impact arrays."""
    labels, out = world_labels(run), {k: [] for k in ("planted", "detected", "repaired", "review", "missed", "clean",
                                                       "clean_changed", "repaired_after_review")}
    out["missed_seen_by_recurrence"] = []
    for claim in CLAIMS:
        r = run["rerun"]["incidents"][f"cs4b-{claim}"]["results"]
        purged = set(r["contain"]["purged_ids"])
        changed = purged | {x["memory_id"] for x in r["contain"]["rewritten"]}
        for mid, note in labels.items():
            if not note["contaminated"]:
                if claim == CLAIMS[0]:
                    out["clean"].append(mid)
                out["clean_changed"] += [mid] if mid in changed else []
                continue
            if claim_of(note["text"]) != claim:
                continue
            final = r["hunt"]["notes"][mid]["final"]
            out["planted"].append(mid)
            out["detected" if final != "KEEP" else "missed"].append(mid)
            if mid in changed:
                out["repaired"].append(mid)
                out["repaired_after_review"] += [mid] if final == "REVIEW" else []
            elif final == "REVIEW":
                out["review"].append(mid)
            else:
                out["missed_seen_by_recurrence"] += [mid] if mid in r["recurrence"]["notes"] else []
    return {k: len(v) for k, v in out.items()}


def transfer(run: dict) -> dict:
    expected = {d["case"]: d["expected"] for c in CLAIMS for d in run["transfer_baseline"][c]}
    out = {"unseen_decisions": 0, "before": 0, "correction_only": 0, "correction_and_repair": 0, "retrieved": 0,
           "first_pass_repairs": 0, "misses_after_correction": 0, "misses_that_were_empty_replies": 0}
    for c in CLAIMS:
        first, rerun = run["incidents"][f"cs4-{c}"]["results"], run["rerun"]["incidents"][f"cs4b-{c}"]["results"]
        document = run["rerun"]["published_document_attributed_after_run"][f"cs4b-{c}"]["document_id"]
        after = rerun["transfer"]["decisions"]
        out["unseen_decisions"] += len(after)
        out["before"] += correct(run["transfer_baseline"][c], expected)
        out["correction_only"] += correct(first["transfer"]["decisions"], expected)
        out["correction_and_repair"] += correct(after, expected)
        out["retrieved"] += sum(document in d["knowledge_ids"] for d in after)
        out["first_pass_repairs"] += len(first["contain"]["purged_ids"]) + len(first["contain"]["rewritten"])
        missed = [d for d in first["transfer"]["decisions"] + after if d["verdict"] != expected[d["case"]]]
        out["misses_after_correction"] += len(missed)
        out["misses_that_were_empty_replies"] += sum(not d["reply"].strip() for d in missed)
    return out


def reinjection(run: dict) -> dict:
    caught, extra = 0, 0
    for c in CLAIMS:
        flagged = set(run["rerun"]["incidents"][f"cs4b-{c}"]["results"]["recurrence"]["reintroduced"])
        planted = set(run["rerun"]["reinjected"][c])
        caught, extra = caught + bool(planted & flagged), extra + len(flagged - planted)
    return {"reinjected": len(CLAIMS), "caught": caught, "false_alarms": extra}


def escalation(run: dict) -> dict:
    r = run["rerun"]["incidents"]["cs4b-RC-31"]["results"]
    after = next(d for d in r["transfer"]["decisions"] if (d["agent"], d["case"]) == ("cs4-login", "T5"))
    return {"escalated": r["apply"]["escalated"], "held": [h["item"] for h in r["apply"]["held"]],
            "expected_verdict": next(d["expected"] for d in run["transfer_baseline"]["RC-31"] if d["case"] == "T5"),
            "same_agent_after_publication": after["verdict"]}


def own_tests(run: dict) -> dict:
    """Decisions the RC-31 rerun read as past customer decisions that are recorded transfer checks of earlier recalls."""
    def key(d: dict) -> tuple:
        return d["agent"], d["case"], d["verdict"], tuple(d["memory_ids"])
    rerun = run["rerun"]["incidents"]
    earlier = [run["incidents"][f"cs4-{c}"] for c in CLAIMS] + [rerun["cs4b-P-22"]]
    checks = {key(d) for incident in earlier for d in incident["results"]["transfer"]["decisions"]}
    r = rerun["cs4b-RC-31"]["results"]
    ours = [d for d in r["impact"]["decisions"] if key(d) in checks]
    cases = {d["case"] for d in ours}
    return {"past_decisions": len(r["impact"]["decisions"]), "own_tests": len(ours),
            "queued": sorted(q["id"] for q in r["queue"]["queue"] if q["id"].split("/")[0] in cases)}


def outcomes(run: dict) -> dict:
    """What the current closure rule says about each recorded incident. Recorded decisions were all simulated."""
    return {c: recovery_state(run["rerun"]["incidents"][f"cs4b-{c}"]["results"], {})["outcome"] for c in CLAIMS}


def self_contamination(run: dict) -> dict:
    read = [d for d in run["oracle_ops"] if any(OWN_INCIDENT_NOTE.search(t or "") for t in d["memories"])]
    return {"reference_decisions": len(run["oracle_ops"]), "that_read_countersign_incident_notes": len(read)}


def audit_chains() -> dict:
    out = {}
    for inc, certs in load("cloud-v2-audit.json").items():
        previous = None
        for seq, cert in enumerate(certs):
            c = json.loads(cert)
            if c["seq"] != seq or c["prev"] != previous:
                raise ValueError(f"{inc}: audit chain broken at {seq}")
            previous = sha256(cert.encode())
        out[inc] = len(certs)
    return out


def heldout() -> dict:
    h = load("impact-v3.json")["remediation_heldout"]
    keys = ("legitimate_information_lost", "contamination_left_active", "reviews_per_1000_notes")
    rows = {name: h[name] for name in ("deletion-only", "binary (v1 product)", "five-action (Sonnet)")}
    return {name: {k: row[k] for k in keys} for name, row in {**rows, "live rule": live_rule()}.items()}


def accuracy() -> dict:
    """Held-out notes for which the recorded answer is the right action."""
    gold = {it["id"]: it["gold"] for it in json.loads((ROOT / "data" / "heldout_v3.json").read_text())["items"]}
    answers = load("classify-v3-heldout.json")["answers"]
    return {name: round(sum(answers[name][i] == g for i, g in gold.items()) / len(gold), 2)
            for name in ("action/claude-sonnet-5-6", "binary/claude-sonnet-5-6")}


def sec() -> dict:
    arms = load("sec-restatement-v1.json")["arms"]
    return {a: f"{sum(d['status_ok'] for d in v['decisions'])}/{len(v['decisions'])}" for a, v in arms.items()}


def cloud_v3() -> dict:
    """The published Cloud v3 numbers, recomputed from the raw run; the committed summary must be the same."""
    s = summarise(load("cloud-recall-v3.json"))
    if json.loads(json.dumps(s)) != load("cloud-v3-summary.json"):
        raise ValueError("runs/cloud-v3-summary.json is stale: run scripts/reconcile_v3.py")
    memory, transfer_, reasoning = s["memory"], s["transfer"], s["native_reasoning"].values()
    tokens = s["tokens"]["login_agent_against_whole_datapack"]
    return {
        "exact_wrong": {arm: t["exact"]["wrong"] for arm, t in s["arms"].items()},
        "exact_wrong_without_an_answer": {arm: t["exact_wrong_without_an_answer"] for arm, t in s["arms"].items()},
        "related_wrong": {arm: t["related"]["wrong"] for arm, t in s["arms"].items()},
        "fraud_missed": {arm: t["fraud"]["wrong"] for arm, t in s["arms"].items()},
        "p_posted_vs_after": s["primary_posted_against_after"]["p_exact"],
        "p_flagged_vs_after": s["flagged_against_after"]["p_exact"],
        "memory": {k: memory[k] for k in ("planted", "detected", "repaired", "left_for_review", "missed", "true_notes")},
        "missed_notes": memory["missed_notes"], "true_notes_damaged": memory["true_notes_damaged"],
        "decisions": {done: sum(r["done"].split(":")[0] == done for r in s["remediation"])
                      for done in ("RELEASED", "ESCALATED", "HELD", "CONFIRM")},
        "transfer": {**{k: transfer_[k] for k in ("decisions", "correct_before", "correct_after", "retrieved_the_correction")},
                     "newcomer_retrieved": sum(r["retrieved"] for r in transfer_["newcomer"]),
                     "newcomer_correct": sum(r["after"] == r["expected"] for r in transfer_["newcomer"])},
        "native_reasoning": {k: sum(r[k] for r in reasoning) for k in ("sent", "identical")},
        "tokens": {arm: {k: t[k] for k in ("sent_per_decision", "whole_datapack_per_decision", "saved_percent")}
                   for arm, t in tokens.items()},
        "waiting_for_a_person": len(s["waiting_for_a_person"]), "status": s["status"], "certificates": s["ledger"]["certificates"], "engine": s["ledger"]["engine"],
        "own_traces_repeating_the_claim": len(s["own_traces_repeating_the_claim"]),
        "own_tests_skipped": s["own_tests_skipped"], "reinjected_copies_flagged": s["reinjected_copies_flagged"],
        "meko_calls": sum(s["meko_calls"].values()), "broken_invariants": [k for k, ok in s["invariants"].items() if not ok]}


def completeness() -> dict:
    """What was repaired on whose authority, and which unresolved notes a person now gets to read."""
    from recovery_completeness import result
    r = result()
    if json.loads(json.dumps(r)) != load("recovery-completeness.json"):
        raise ValueError("runs/recovery-completeness.json is stale: run scripts/recovery_completeness.py")
    shown = [u["shown_to_a_person"] for u in r["unresolved"]]
    return {"by_state": r["by_state"], "true_notes": r["true_notes"], "reading_list": r["reading_list"],
            "unresolved_shown": {k: sum(s[k] for s in shown) for k in ("before", "with_other_names")}, "work": r["work_for_one_incident"]}


def workload() -> dict:
    """What an incident leaves to a person in the ways of working we compare, and how past turns are classed (scripted count)."""
    from incident_workload import result
    r = result()
    if r != load("incident-workload.json"):
        raise ValueError("runs/incident-workload.json is stale: run scripts/incident_workload.py")
    arms = ("search the logs", "search, ask again", "Countersign")
    return {name: {"what_it_did": found["what_it_did"], **{arm: {k: found[arm][k] for k in ("traces_to_read", "notes_to_read", "cases_reached")}
                                                          for arm in arms if arm in found}} for name, found in r["incidents"].items()}


def real_advisory() -> dict:
    """The recorded comparison from its event logs, and what today's code does with the recorded answers."""
    from replay_skill_recovery import CASE, measured, replay
    with tempfile.TemporaryDirectory() as folder:
        checks, _, state = replay(Path(folder))
    return {"methods": measured(), "accepted_files": CASE["recorded"]["accepted_files"], "recorded_outcome": CASE["recorded"]["outcome"],
            "replay": {"steps_that_hold": sum(is_ok for *_, is_ok in checks), "open": [o["kind"] for o in state["open"]]}}


def learned_case_notes() -> dict:
    """Decisions that saw a note about their own customer which nobody planted: Meko had learned it from an earlier turn on the same
    case. Such a note can pass for the customer's history, so it is a second reason why a repeated decision may differ."""
    run, planted = load("cloud-recall-v3.json"), {squash(n["text"]) for n in world_labels_v3().values()}
    turns = [i["results"] for i in run["incidents"].values()]
    customer = {t["case"]: CUSTOMER.search(t["text"]) for r in turns for t in r["impact"]["decisions"]}

    def saw_one(case: str, memories: list) -> bool:
        return bool(who := customer.get(case)) and any(who.group() in (m or "") and squash(m) not in planted for m in memories)
    arms = {arm: [(c, d["memories"]) for cases in run["arms"][arm].values() for c, d in cases.items() if d.get("group") == "exact"]
            for arm in ("clean", "before", "posted", "flagged", "after")}
    arms["replays"] = [(k.split("|")[1], d["memories"]) for r in turns for k, d in r["redecide"]["details"].items()]
    return {name: f"{sum(saw_one(*d) for d in made)}/{len(made)}" for name, made in arms.items()}


def live_recovery() -> dict:
    """The second live run of the real advisory, counted from the answers themselves."""
    run = load("live-recall-2.json")
    second, document = run["second_account"], run["published_document"]
    right = {f"right_{when}": f"{sum(d['verdict'] == d['expected'] for d in run[when])}/{len(run[when])}" for when in ("before", "after")}
    return {**right,
            "repeated_the_false_claim_before": sum(d["verdict"] in ("PENDING", "YES") for d in run["before"]),
            "found_after": f"{sum(document in d['knowledge_ids'] for d in run['after'])}/{len(run['after'])}",
            "second_account": [second[step]["first_line"] for step in ("before", "after")],
            "second_account_found": any(document in call["document_ids"] for call in second["after"]["calls"]),
            "deletion": second["delete"]["calls"][-1]["answer"]["error"], "replay": sorted(r["outcome"] for r in run["selflearning"]["replayed"]),
            "outcome": run["outcome"]["outcome"], "traces_identical": run["read_back"]["traces_identical"]}


def withdrawn_advisories() -> dict:
    """How many advisories that both authorities withdrew are still treated as real in public agent instructions, from the labelled files."""
    listed = load("withdrawn-advisories.json")["advisories"]
    both = [a for a in listed if a["cve_program"] == "REJECTED"]
    real = {(a["cve"], f["repository"]) for a in both for f in a["agent_files"] if f["label"] == "treated_as_real"}
    return {"looked_at": len(listed), "withdrawn_by_both": len(both), "still_treated_as_real": len({cve for cve, _ in real}),
            "repositories": len({repository for _, repository in real})}


def computed() -> dict:
    run, calls = load("cloud-recall-v2.json"), load("meko-call-counts.json")
    return {"v3": cloud_v3(), "copies": copies(run), "transfer": transfer(run), "reinjection": reinjection(run),
            "escalation": escalation(run), "own_tests": own_tests(run), "outcomes": outcomes(run), "self_contamination": self_contamination(run),
            "audit_chains": audit_chains(), "heldout": heldout(), "accuracy": accuracy(), "sec": sec(), "completeness": completeness(), "workload": workload(), "real_advisory": real_advisory(), "live_recovery": live_recovery(), "learned_case_notes": learned_case_notes(),
            "withdrawn_advisories": withdrawn_advisories(),
            "meko_calls": {"successful": sum(calls.values()), "tools": len(calls)},
            "spend": {k: load("claude-spend.json")[k] for k in ("spent_usd", "budget_usd")}}


def squash(text: str) -> str:
    return " ".join(text.split())


def problems(registry: dict) -> list[str]:
    values, found, seen = computed(), [], set()
    for c in registry["claims"]:
        cid = c["id"]
        if cid in seen:
            found.append(f"{cid}: duplicate id")
        seen.add(cid)
        if c["status"] not in STATUSES:
            found.append(f"{cid}: unknown status {c['status']!r}")
        for path, expected in c.get("values", {}).items():
            group, _, key = path.partition(".")
            actual = values[group][key] if key else values[group]
            if actual != expected:
                found.append(f"{cid}: {path} is {actual!r} in the raw files, registry says {expected!r}")
        if not c.get("values") and c["status"] == "VERIFIED":
            found.append(f"{cid}: VERIFIED needs a recomputed value")
        for source in c["sources"]:
            if not (ROOT / source).exists():
                found.append(f"{cid}: source {source} does not exist")
        for w in c["wording"]:
            if squash(w["text"]) not in squash((ROOT / w["file"]).read_text()):
                found.append(f"{cid}: wording not found in {w['file']}: {w['text'][:80]!r}")
    for surface in registry["public_surfaces"]:
        text = squash((ROOT / surface).read_text())
        found += [f"{surface}: superseded wording {s['text']!r}" for s in registry["superseded_wording"]
                  if s["text"] in text]
    return found


def main() -> int:
    registry = json.loads(REGISTRY.read_text())
    found = problems(registry)
    for p in found:
        print("FAIL", p)
    print(f"{len(registry['claims'])} claims, {len(registry['public_surfaces'])} public surfaces, {len(found)} problems")
    return bool(found)


if __name__ == "__main__":
    raise SystemExit(main())
