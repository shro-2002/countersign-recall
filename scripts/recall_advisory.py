"""Recall a withdrawn security advisory from the instruction files of your repositories, starting from its number.

Usage: uv run python scripts/recall_advisory.py start CVE-2026-33817 --name NAME --repo PATH [--repo PATH] --out DIR
           checks with the authorities that the advisory is withdrawn, finds the files that name it, shows what a run would take.
           Asks public databases only; nothing is sent to Meko or a model, and nothing is changed.
       ... run DIR --budget-usd 1.5    the recall on Meko Cloud (paid model calls; needs MEKO_TARGET=cloud and MEKO_DATAPACK_ID).
           No call starts above the limit; up to eight that are under way still finish, so choose it below what you can accept
       ... review DIR                  for the approver, in their own terminal, while the run waits
       ... apply DIR                   write the approved files into the same working copies; you commit them yourself
       ... resume NAME --repo PATH --out DIR   on another machine: take the recall from its last checkpoint in Meko, then `run DIR`
           (--conversation ID if several recalls had this name)
Set COUNTERSIGN_CHECKPOINT_KEY (32 characters or more, kept outside Meko) to make a run resumable.
start also takes --records DIR (saved answers instead of the network), --wording FILE (words a person approved, to be used for the
repair), --questions FILE (more questions for the readers), --accept-one-source and --allow-secret-like-text.
"""

import argparse
import asyncio
import json
import os
import re
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

import judges
import skill_recovery

from countersign import advisory, checkpoint, documents, working_copies
from countersign import meko as meko_client
from countersign.cloud_recall import Workspace
from countersign.hunt import ClaimSpec
from countersign.orchestrator import STAGES, Orchestrator
from countersign.provenance import names_entity

NAME = re.compile(r"[a-z0-9][a-z0-9-]{2,40}")
DEFAULT_BUDGET_USD = 2.0
# observed in the recorded run (122 sections): 492 model calls, 0.90 USD, 162 Meko calls, of which 122 stored the sections
RECORDED = {"sections": 122, "model_calls": 492, "usd": 0.90, "other_meko_calls": 40}
READERS, PHASES, CALLS_PER_READING = 2, 2, 2


def saved_answers(folder: Path) -> advisory.Fetch:
    answers = json.loads((folder / "index.json").read_text())["answers"]
    return lambda url: (folder / answers[url]).read_bytes() if url in answers else None


def estimate(files: dict[str, str], claim: dict) -> dict:
    """What a run takes, scaled from the recorded one. An estimate for the approval, not a promise."""
    sections = len({body for text in files.values() for body, _ in documents.split(text) if body})
    readings = READERS * PHASES * len(claim["reader_cases"])
    calls = round(sections * RECORDED["model_calls"] / RECORDED["sections"]) + readings * CALLS_PER_READING
    return {"files": len(files), "distinct_sections": sections, "model_calls": calls, "usd": round(calls * RECORDED["usd"] / RECORDED["model_calls"], 2),
            "meko": {"memory_adds": sections + 1, "context_searches": readings, "knowledge_searches": readings + 5,
                     "conversation_turns": readings + 1 + len(STAGES), "other_calls": RECORDED["other_meko_calls"]}}


def start(options: argparse.Namespace) -> dict:
    if not NAME.fullmatch(options.name):
        raise SystemExit("--name: 3 to 41 lower-case letters, digits and hyphens")
    if options.out.exists() and any(options.out.iterdir()):
        raise SystemExit(f"{options.out} is not empty")
    records, answers = advisory.collect(options.identifiers, saved_answers(options.records) if options.records else advisory.fetch)
    claim = advisory.incident(options.name, records, options.accept_one_source)
    if names_entity(options.name, ClaimSpec(claim["id"], tuple(claim["identifiers"]), (claim["wrong"],), claim["wrong"], claim["truth"])):
        raise SystemExit("--name: use another word than the advisory's number. The name goes into every message to Meko, which must not repeat the withdrawn claim")
    claim["wording"] = options.wording.read_text().strip() if options.wording else ""
    claim["reader_cases"] += json.loads(options.questions.read_text()) if options.questions else []
    scope = working_copies.discover(options.repo, claim["identifiers"], claim["package"])
    risky = [f"{d['repository']}/{d['path']}" for d in scope["documents"] if d["holds_secret"]]
    if risky and not options.allow_secret_like_text:
        raise SystemExit("a run would send these files to Meko and a model, and they hold something that looks like a credential: " + skill_recovery.one_line(", ".join(risky)))
    files = working_copies.read(options.repo, scope["documents"])
    claim["reported"]["exposure"] = [{k: d[k] for k in ("repository", "path", "first_seen", "is_shallow")} for d in scope["documents"]]
    claim["reported"]["elsewhere"] = [f"{w['repository']}/{w['path']}" for w in scope["elsewhere"]]
    write_study(options.out, {**claim, "documents": scope["documents"]}, options.repo, files)
    (options.out / "scope.json").write_text(json.dumps(scope, indent=1, ensure_ascii=False))
    save_records(options.out / "records", answers)
    return {"claim": claim, "scope": scope, "estimate": estimate(files, claim)}


def save_records(folder: Path, answers: dict[str, bytes]) -> None:
    folder.mkdir()
    names = {url: f"{n}.json" for n, url in enumerate(answers)}
    for url, name in names.items():
        (folder / name).write_bytes(answers[url])
    (folder / "index.json").write_text(json.dumps({"answers": names}, indent=1))


def write_study(out: Path, claim: dict, repos: list[Path], files: dict[str, str]) -> None:
    """The folder that scripts/skill_recovery.py works in."""
    (out / "frozen").mkdir(parents=True)
    for name, text in files.items():
        (out / "frozen" / name).write_bytes(text.encode())
    (out / "incident.json").write_text(json.dumps(claim, indent=1, ensure_ascii=False))
    (out / "repositories.json").write_text(json.dumps([str(Path(r).resolve()) for r in repos], indent=1))  # stays on this machine


def show(started: dict, out: Path) -> None:
    line = skill_recovery.one_line
    claim, scope, needed = started["claim"], started["scope"], started["estimate"]
    print(skill_recovery.visible(f"Withdrawn:  {', '.join(claim['identifiers'])}\nClaim:      {claim['wrong']}\nIn truth:   {claim['truth']}\n\nEvidence\n{claim['evidence']}\n"))
    print(f"Read {scope['read']} tracked files; {len(scope['documents'])} instruction file(s) name it:")
    for d in scope["documents"]:
        since = f"since {d['first_seen'][:10]}" if d["first_seen"] else "since an unknown date"
        print(f"  {line(d['repository'] + '/' + d['path'])} ({since}{', history is cut short' if d['is_shallow'] else ''})")
    print(f"Other files that name it, not changed by a run: {len(scope['elsewhere'])}. Documents that name only the software, not checked: {len(scope['package_only'])}.")
    print("Who read these files, and what they did with them, is not recorded in a repository: harm is unknown, not excluded.")
    print(f"\nA run would take about {needed['model_calls']} model calls (about {needed['usd']} USD) and on Meko: {json.dumps(needed['meko'])}\nPrepared in {out}. Nothing was changed.")


def run(folder: Path, budget: float) -> None:
    work = skill_recovery.Work("countersign", folder)
    judges.LEDGER, judges.BUDGET_USD, judges.CHECKPOINT_USD = folder / "study" / "claude-spend.json", budget, budget
    if not work.originals:
        raise SystemExit("no file names this advisory: there is nothing to repair")
    if not skill_recovery.checkpoint_key():
        print("COUNTERSIGN_CHECKPOINT_KEY is not set: this run cannot be resumed on another machine.")
    judges.LEDGER.parent.mkdir(exist_ok=True)  # a paid answer that cannot be booked stops the run
    skill_recovery.run(work)


def apply(folder: Path) -> list[dict]:
    """The files of the finished run: each holds only text that a person approved, or the original."""
    work = skill_recovery.Work("countersign", folder)
    if not (work.dir / "record.json").exists():
        raise SystemExit("the run is not finished, so there is no approved text to write")
    found = work.incident["documents"]
    repos = [Path(r) for r in json.loads((folder / "repositories.json").read_text())]
    corrected = {d["name"]: (work.repo / d["name"]).read_bytes().decode() for d in found}
    done = working_copies.apply(repos, found, corrected)
    (folder / "applied.json").write_text(json.dumps(done, indent=1))
    return done


def resume(options: argparse.Namespace, connect: Callable | None = None) -> dict:
    connect = connect or meko_client.connect
    if not (key := skill_recovery.checkpoint_key()):
        raise SystemExit("COUNTERSIGN_CHECKPOINT_KEY is not set")
    folder = options.out / "runs" / "countersign"
    folder.mkdir(parents=True)
    orch = Orchestrator(folder / "incident.db", {})

    @asynccontextmanager
    async def workspace():
        async with connect("resume") as meko:
            yield Workspace(meko, os.environ["MEKO_DATAPACK_ID"])

    async def go() -> dict:
        async with workspace() as ws:
            return await checkpoint.restore(orch, options.name, ws, key, options.conversation)
    restored = asyncio.run(go())
    study = json.loads(orch.db.execute("select spec from incidents where id=?", (options.name,)).fetchone()[0])["study"]
    claim = study["incident"]
    write_study(options.out, claim, options.repo, working_copies.read(options.repo, claim["documents"]))
    (folder / "manifest.json").write_text(json.dumps(study["manifest"], indent=1))
    skill_recovery.Work("countersign", options.out).prepare()
    return restored


def parse(arguments: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("start")
    first.add_argument("identifiers", nargs="+")
    first.add_argument("--name", required=True)
    for option in ("--records", "--wording", "--questions"):
        first.add_argument(option, type=Path)
    for option in ("--accept-one-source", "--allow-secret-like-text"):
        first.add_argument(option, action="store_true")
    again = commands.add_parser("resume")
    again.add_argument("name")
    again.add_argument("--conversation")
    for command in (first, again):
        command.add_argument("--repo", type=Path, action="append", required=True)
        command.add_argument("--out", type=Path, required=True)
    for name in ("run", "review", "apply"):
        command = commands.add_parser(name)
        command.add_argument("folder", type=Path)
        if name == "run":
            command.add_argument("--budget-usd", type=float, default=DEFAULT_BUDGET_USD)
    return parser.parse_args(arguments)


def main() -> None:
    options = parse()
    try:
        if options.command == "start":
            show(start(options), options.out)
        elif options.command == "resume":
            print(json.dumps(resume(options), indent=1))
        elif options.command == "run":
            run(options.folder.resolve(), options.budget_usd)
        elif options.command == "review":
            skill_recovery.review(skill_recovery.Work("countersign", options.folder.resolve()))
        else:
            for row in apply(options.folder.resolve()):
                print(skill_recovery.one_line(f"{row['result']}: {row['repository']}/{row['path']}"))
            print("Nothing was committed. Check each repository with git diff.")
    except (advisory.NotRecallable, checkpoint.NoCheckpoint) as e:
        raise SystemExit(f"Stopped: {e}") from e


if __name__ == "__main__":
    main()
