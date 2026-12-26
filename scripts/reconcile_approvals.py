"""Match every approval in the two live incidents with the exact text it named and with the final bytes of each corrected file.

    uv run python scripts/reconcile_approvals.py                              check the published record (offline, no keys, writes nothing)
    uv run python scripts/reconcile_approvals.py record KILLED RESTORED BBOLT  write the record from the owner's finished ledgers

An approval names the first 16 characters of the SHA-256 of the text it allows. The check takes the original public files, puts the
approved text in place of the old section, and compares the result with the SHA-256 of the file that the run left behind. It also checks
that every action came after its own approval, that a person with a token signed, that the approvals lost with the killed program were
never used, and that the one notice nobody approved is marked as such. It cannot check that the recorded times are true.
"""

import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from countersign.audit import sha256

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "approvals.json"
CASE = ROOT / "data" / "skill-recovery"
SECOND = ROOT / "data" / "second-incident"


def iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="seconds")


def approvals(folder: Path, ledger: str) -> list[dict]:
    """Every approval of one ledger, with the text it named and when the change was carried out in Meko."""
    db = sqlite3.connect(f"file:{folder / 'runs' / 'countersign' / 'incident.db'}?mode=ro", uri=True)
    proposals = {p["item"]: p for (text,) in db.execute("select result from actions where kind like '%PROPOSAL'") for p in [json.loads(text)]}
    done = {}
    for (cert,) in db.execute("select cert from audit order by seq"):
        event = json.loads(cert)["event"]
        if event["type"] == "ACTION":
            done[event["key"]] = event["at"]
    out = []
    for item, decision, at, mode in db.execute("select item, decision, at, mode from approvals order by at, item"):
        kind, *_, named = item.split(":")
        text = proposals[item].get("after") or proposals[item]["text"]
        carried_out = done.get({"rewrite": item.rpartition(":")[0], "publish": "publish", "promote": item}[kind])
        out.append({"ledger": ledger, "kind": kind, "decision": decision, "mode": mode, "approved_at": iso(at), "names": named, "text_sha256": sha256(text.encode()),
                    "carried_out_at": iso(carried_out) if carried_out else None, **({"note": proposals[item]["memory_id"]} if kind == "rewrite" else {"text": text})})
    return out


def left_behind(folder: Path) -> dict[str, str]:
    """SHA-256 of each working copy, by the name of its repository."""
    return {file.name.split("__")[0].partition("-")[2]: sha256(file.read_bytes()) for file in sorted((folder / "runs" / "countersign" / "repo").glob("*.md"))}


def record(killed: Path, restored: Path, bbolt: Path) -> None:
    corrected = SECOND / "corrected"
    corrected.mkdir(exist_ok=True)
    for file in sorted((restored / "runs" / "countersign" / "repo").glob("*.md")):
        (corrected / file.name).write_bytes(file.read_bytes())
    timing = json.loads((restored / "timing.json").read_text())
    OUT.write_text(json.dumps({
        "what": "Every approval of the two live incidents of 26 December 2026, read from the finished ledgers. Times are UTC",
        "bbolt": {"approvals": approvals(bbolt, "bbolt"), "final_files": left_behind(bbolt), "notice": {
            "approved_by_a_person": False, "checked_by": "a second call of claude-sonnet-5-6, the model that wrote it",
            "why": "The program did not ask a person about the notice yet. It has asked since the deepmerge incident"}},
        "deepmerge": {"killed_at": (killed / "logs" / "killed").read_text().strip().replace("Z", "+00:00"), "restored_at": iso(timing["restored_unix"]),
                      "approvals": approvals(killed, "killed run") + approvals(restored, "restored run"), "final_files": left_behind(restored)}}, indent=1, ensure_ascii=False) + "\n")
    print(f"written: {OUT}")


def bbolt_files() -> list[tuple[str, bytes, bytes, bytes, str]]:
    """Name, original, old section, approved section, SHA-256 of the corrected file: the four copies of the first incident."""
    case = json.loads((CASE / "case.json").read_text())
    old, new = (case["section"][k].encode() for k in ("before", "after"))
    return [(name, (CASE / "files" / f["file"]).read_bytes(), old, new, f["corrected_sha256"]) for name, f in case["files"].items()]


def deepmerge_files() -> list[tuple[str, bytes, bytes, bytes, str]]:
    """The same for the three outdated files of the second incident. Each file is one section and a line break."""
    scored = json.loads((ROOT / "runs" / "second-incident.json").read_text())["files"]
    out = []
    for original in sorted((SECOND / "files").glob("*.md")):
        name = original.name.split("__")[0].partition("-")[2]
        old, new = original.read_bytes(), (SECOND / "corrected" / original.name).read_bytes()
        if not scored[name]["unchanged"]:
            out.append((name, old, old.strip(), new.strip(), scored[name]["sha256_after"]))
        elif old != new:
            raise SystemExit(f"{name} was to stay as it is, and does not")
    return out


def signing_problems(incident: str, entries: list[dict], notes: list[str]) -> list[str]:
    """What is wrong with the approvals themselves, whatever the files say."""
    found = []
    for a in entries:
        if not a["text_sha256"].startswith(a["names"]) or ("text" in a and sha256(a["text"].encode()) != a["text_sha256"]):
            found.append(f"{incident}: the approval {a['names']} does not name its text")
        if a["mode"] != "authenticated":
            found.append(f"{incident}: {a['names']} was not signed by a person with a token")
        if a["carried_out_at"] and (a["decision"] != "APPROVE" or a["carried_out_at"] < a["approved_at"]):
            found.append(f"{incident}: {a['names']} was carried out without an approval, or before it")
        if a["kind"] == "rewrite" and a["note"] not in notes:
            found.append(f"{incident}: {a['names']} names a note that did not hold the claim")
    return found


def kill_problems(second: dict) -> list[str]:
    lost = [a for a in second["approvals"] if a["ledger"] == "killed run"]
    used = [a for a in second["approvals"] if a["ledger"] == "restored run"]
    found = []
    if {a["text_sha256"] for a in lost} != {a["text_sha256"] for a in used if a["kind"] == "rewrite"}:
        found.append("deepmerge: the lost approvals and those given again are not for the same texts")
    if any(a["carried_out_at"] or not second["killed_at"] < a["approved_at"] < second["restored_at"] for a in lost):
        found.append("deepmerge: an approval of the killed run was used, or does not lie between the kill and the restore")
    if any(a["approved_at"] < second["restored_at"] for a in used):
        found.append("deepmerge: the restored run holds an approval that is older than itself")
    if not any(a["kind"] == "publish" and a["carried_out_at"] for a in used):
        found.append("deepmerge: no approval of the published notice")
    return found


def file_problems(incident: str, saved: dict, files: list[tuple[str, bytes, bytes, bytes, str]]) -> list[str]:
    """Whether each final file is its original with an approved text in place of the old section, and nothing else."""
    found, used = [], set()
    allowed = {a["text_sha256"] for a in saved["approvals"] if a["kind"] == "rewrite" and a["decision"] == "APPROVE" and a["carried_out_at"]}
    for name, original, old, new, final in files:
        used.add(sha256(new))
        if original.count(old) != 1 or sha256(original.replace(old, new)) != final:
            found.append(f"{incident}, {name}: the approved text in the original file does not give the final file")
        if saved["final_files"].get(name) != final:
            found.append(f"{incident}, {name}: the run of 26 December left another file behind")
        if sha256(new) not in allowed:
            found.append(f"{incident}, {name}: no approval names this text")
    if allowed != used:
        found.append(f"{incident}: an approved change is in no file")
    return found


def problems() -> list[str]:
    saved, found = json.loads(OUT.read_text()), []
    first = json.loads((ROOT / "runs" / "live-recall-2.json").read_text())["before"][0]["memory_ids"][:1]  # item 1 of the wrong answer
    claims = json.loads((ROOT / "runs" / "cross-model.json").read_text())["ids"]["before"]["claim_sections"]
    if saved["bbolt"]["notice"]["approved_by_a_person"] or any(a["kind"] == "publish" for a in saved["bbolt"]["approvals"]):
        found.append("bbolt: the record says that a person approved the published notice; nobody did")
    found += signing_problems("bbolt", saved["bbolt"]["approvals"], first) + signing_problems("deepmerge", saved["deepmerge"]["approvals"], claims) + kill_problems(saved["deepmerge"])
    return found + file_problems("bbolt", saved["bbolt"], bbolt_files()) + file_problems("deepmerge", saved["deepmerge"], deepmerge_files())


def main() -> None:
    if sys.argv[1:2] == ["record"] and len(sys.argv) == 5:
        record(*map(Path, sys.argv[2:]))
    elif len(sys.argv) > 1:
        sys.exit(__doc__)
    found = problems()
    print("\n".join(found) or "Every corrected file equals its original with the approved text in place: 4 bbolt copies, 3 deepmerge files. The fourth deepmerge file is unchanged.")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
