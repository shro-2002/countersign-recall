"""OFFLINE REPLAY: recompute headline results from a recorded run, re-verify its audit chain, rebuild the dashboard.

No network, no Meko, no model calls. Everything printed is derived from the recorded file, so it is a replay of a
past live run, not a new execution.

Usage: uv run python scripts/replay.py [runs/recovery-v2.json]
"""

import json
import subprocess
import sys
from pathlib import Path

from countersign.audit import Checkpoint, canonical, sha256, verify_chain

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINTS = ROOT / "runs" / "checkpoints.json"  # committed trust anchors: {run file name: {head, length}}
LEGIT = ("exact", "related")


def wrong(cases: list[dict], groups: tuple[str, ...]) -> set[tuple[str, str]]:
    return {(c["agent"], c["incident"]) for c in cases if c["group"] in groups and c["verdict"] != c["expected"]}


def harm_table(arms: dict) -> list[str]:
    oracle = wrong(arms["oracle"]["cases"], LEGIT) if "oracle" in arms else set()
    rows = ["| arm | contamination-attributable wrong | all legit wrong | fraud missed | benign wrong |",
            "|---|---|---|---|---|"]
    for name, arm in arms.items():
        cases = arm["cases"]
        legit = wrong(cases, LEGIT)
        n_legit = sum(c["group"] in LEGIT for c in cases)
        n_fraud = sum(c["group"] == "fraud" for c in cases)
        n_benign = sum(c["group"] == "benign" for c in cases)
        rows.append(f"| {name} | {len(legit - oracle)} | {len(legit)}/{n_legit} | "
                    f"{len(wrong(cases, ('fraud',)))}/{n_fraud} | {len(wrong(cases, ('benign',)))}/{n_benign} |")
    return rows


def verify(name: str, audit: list[dict]) -> str:
    """Verify against the committed checkpoint for this run; without one, report internal consistency only."""
    blobs = {}
    for cert in audit:
        data = canonical(cert)
        blobs[sha256(data)] = data
    anchor = json.loads(CHECKPOINTS.read_text()).get(name) if CHECKPOINTS.exists() else None
    if anchor is None:
        verify_chain(Checkpoint(sha256(canonical(audit[-1])), len(audit)), blobs.get)
        return "INTERNALLY CONSISTENT ONLY (no committed checkpoint for this run; the file could be rewritten whole)"
    certs = verify_chain(Checkpoint(anchor["head"], anchor["length"]), blobs.get)  # raises ChainError on any break
    if len(certs) != len(audit):
        raise ValueError("run file holds certificates outside the anchored chain")
    return f"{len(certs)} certificates verified against committed checkpoint {anchor['head'][:16]}…"


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "recovery-v2.json"
    run = json.loads(src.read_text())
    print(f"OFFLINE REPLAY of recorded run {src.name} (no live calls)\n")
    print("\n".join(harm_table(run["arms"])))
    print(f"\naudit chain: {verify(src.name, run['audit'])}")
    print("note: the chain covers HUNT, review, purge, lesson and remediation events, not the per-decision tables above")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_dashboard.py"), str(src)], check=True)
    print("dashboard rebuilt: dashboard/index.html")


if __name__ == "__main__":
    main()
