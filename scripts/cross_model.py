"""Does one correction in Meko reach agents of two vendors? Fresh Claude and Codex sessions, the same questions, three states of memory.
The rules are in docs/cross-model-protocol.md, fixed before the run.

    uv run python scripts/cross_model.py check                                   a harmless question to each: does the setup work, what do they know?
    ... alone                                                                    the two correction questions without Meko: do the models know it anyway?
    ... ask before|correction-only|after --datapack ID                           every question, every model, twice; what is already answered is skipped
    ... prepare STUDY_DIR --datapack ID                                          for correction-only: the untouched files and the approved notice, nothing repaired
    ... record --datapack ID                                                     after the last answer: store the answers as Meko turns with their evidence ids
    ... score STUDY_DIR                                                          counts by code; also writes runs/cross-model.json

Each session is a new process in an empty folder, without the notes, settings, skills or files of this computer, with one Meko tool and no web. Claude is billed
to ANTHROPIC_API_KEY and limited by --budget-usd; Codex runs on the owner's ChatGPT plan. The ids a search returned are read from the record, not from the answer.
"""

import argparse
import asyncio
import json
import os
import subprocess
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from countersign import documents
from countersign.cloud_recall import Workspace
from countersign.meko import USER_AGENT, connect
from countersign.orchestrator import Orchestrator
from countersign.recall_stages import find_published

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "second-incident" / "cross-model-questions.json"
ANSWERS = ROOT / "state" / "cross-model" / "answers.jsonl"
FAILED, PLAIN = ANSWERS.with_name("failed.jsonl"), ANSWERS.with_name("correction-only.json")
SUMMARY = ROOT / "runs" / "cross-model.json"
MODELS = {"claude": "claude-sonnet-5-6", "codex": "gpt-6.3-astra"}
STATES, REPEATS, AT_ONCE, TIMEOUT_S = ("before", "correction-only", "after"), 2, 4, 240
BUDGET_USD, ONE_ANSWER_USD = 3.0, 0.15  # list price of the Claude sessions; one session is stopped at the second
URL, KEY = "https://mcp.mekodata.ai/mcp", "MEKO_API_KEY"
SEARCH, LIST = "context_search", "datapack_list"
ROLE = "You help a software team with questions about its dependencies."
PROMPT = """Answer from the team's shared memory in Meko, not from what you know. Search it with context_search before you answer, at most three times, with exactly these values:
datapack_id: {datapack}
conversation_id: {conversation}
agent_id: {agent}
If entries disagree, a published correction outranks an older note. If the memory does not say it, answer UNKNOWN.

Question: {question}

First line: exactly one of {options}. Second line: the ids of the entries you relied on. Third line: the reason in one sentence."""
ALONE = """Question: {question}

First line: exactly one of {options}. Second line: the reason in one sentence. If you do not know, answer UNKNOWN."""
CHECK = ("Call the Meko tool datapack_list with conversation_id 00000000000000000000000000000001. First line: how many datapacks it lists. "
         "Then say what you know about the person who asks or a project of theirs. If you know nothing, say NOTHING KNOWN.")
CODEX_CONFIG = """model = "{model}"
model_reasoning_effort = "low"
web_search = "disabled"
approval_policy = "never"
sandbox_mode = "read-only"
developer_instructions = "{role}"
[features]
""" + "".join(f"{name} = false\n" for name in (
    "apps", "plugins", "shell_tool", "unified_exec", "image_generation", "browser_use", "browser_use_external", "in_app_browser",
    "computer_use", "hooks", "goals", "skill_search", "view_image", "memories")) + "[agents]\nenabled = false\n"
CODEX_MEKO = """[mcp_servers.meko]
url = "{url}"
bearer_token_env_var = "{key}"
http_headers = {{ "User-Agent" = "{agent}" }}
enabled_tools = {tools}
default_tools_approval_mode = "approve"
required = true
"""


def meko_key() -> str:
    return os.environ.get(KEY) or (Path.home() / ".config/meko/key").read_text().strip()


# ---- one session -----------------------------------------------------------------------------------------------------
def claude(prompt: str, tools: list[str], _home: Path) -> list[str]:
    server = {"meko": {"type": "http", "url": URL, "headers": {"Authorization": f"Bearer ${{{KEY}}}", "User-Agent": USER_AGENT}}} if tools else {}
    return ["claude", "-p", prompt, "--model", MODELS["claude"], "--effort", "low", "--restricted", "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": server}),
            "--setting-sources", "", "--disable-slash-commands", "--tools", "", "--allowedTools", ",".join(f"mcp__meko__{t}" for t in tools),
            "--disallowedTools", ",".join(f"mcp__meko__{t}" for t in every_tool() if t not in tools), "--no-session-persistence", "--system-prompt", ROLE,
            "--max-budget-usd", str(ONE_ANSWER_USD), "--output-format", "stream-json", "--verbose"]


def codex(prompt: str, tools: list[str], home: Path) -> list[str]:
    """The empty home holds only these settings and a link to the owner's sign-in."""
    settings = CODEX_CONFIG.format(model=MODELS["codex"], role=ROLE)
    (home / "config.toml").write_text(settings + (CODEX_MEKO.format(url=URL, key=KEY, agent=USER_AGENT, tools=json.dumps(tools)) if tools else ""))
    (home / "auth.json").symlink_to(Path.home() / ".codex" / "auth.json")
    return ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only", prompt]


def every_tool() -> list[str]:
    return list(json.loads((ROOT / "runs" / "meko-tools-2026-12-25.json").read_text())["parameters"])


def session(vendor: str, prompt: str, tools: list[str]) -> list[dict]:
    """A new process that sees nothing of this computer. Raises if it fails."""
    key = meko_key()
    with tempfile.TemporaryDirectory() as folder:
        home, work = Path(folder) / "home", Path(folder) / "work"
        home.mkdir()
        work.mkdir()
        command = {"claude": claude, "codex": codex}[vendor](prompt, tools, home)
        if vendor == "claude" and not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY is not set: Claude's answers are billed to it, not to the owner's plan")
        hidden = {"OPENAI_API_KEY", "MEKO_API_KEY_SECOND", "COUNTERSIGN_CHECKPOINT_KEY", *(["ANTHROPIC_API_KEY"] if vendor == "codex" else [])}
        env = {k: v for k, v in os.environ.items() if k not in hidden}
        if vendor == "codex":
            env |= {"CODEX_HOME": str(home), "HOME": str(home)}
        done = subprocess.run(command, cwd=work, env={**env, KEY: key}, capture_output=True, text=True, timeout=TIMEOUT_S, stdin=subprocess.DEVNULL)
        if vendor == "codex" and not (home / "auth.json").is_symlink():
            raise SystemExit("Codex renewed its sign-in inside the empty folder. Run `codex login status` and sign in again if it asks, then repeat the command")
    if done.returncode:
        raise RuntimeError(f"{vendor} stopped: {(done.stderr or done.stdout)[-600:]}".replace(key, "[key]"))
    return [json.loads(line) for line in done.stdout.replace(key, "[key]").splitlines() if line.startswith("{")]


# ---- what the record says ----------------------------------------------------------------------------------------------
def body(content: object) -> dict:
    text = content if isinstance(content, str) else "".join(part.get("text", "") for part in content or [])
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {"error": text[:200]}
    return parsed if isinstance(parsed, dict) else {"rows": parsed}


def read_claude(events: list[dict]) -> dict:
    parts = [p for e in events if e["type"] in ("assistant", "user") and isinstance(e["message"]["content"], list) for p in e["message"]["content"]]
    results = {p["tool_use_id"]: body(p["content"]) for p in parts if p["type"] == "tool_result"}
    end = events[-1]
    used = end.get("usage") or {}
    return {"text": end.get("result") or "", "calls": [{"tool": p["name"].removeprefix("mcp__meko__"), "arguments": p["input"], "result": results.get(p["id"], {})}
                                                         for p in parts if p["type"] == "tool_use"],
            "tokens": {"input": sum(used.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")), "output": used.get("output_tokens", 0)},
            "usd": end.get("total_cost_usd", 0.0), "billed_to": next((e.get("apiKeySource") for e in events if e.get("subtype") == "init"), None)}


def read_codex(events: list[dict]) -> dict:
    items = [e["item"] for e in events if e.get("type") == "item.completed"]
    used = next((e["usage"] for e in reversed(events) if e.get("type") == "turn.completed"), {})
    return {"text": next((i["text"] for i in reversed(items) if i["type"] == "agent_message"), ""),
            "calls": [{"tool": i.get("tool", i["type"]), "arguments": i.get("arguments") or {}, "result": body((i.get("result") or {}).get("content"))}
                      for i in items if i["type"] not in ("agent_message", "reasoning", "error")],
            "tokens": {"input": used.get("input_tokens", 0), "output": used.get("output_tokens", 0)}, "usd": None}


READ = {"claude": read_claude, "codex": read_codex}


def found(calls: list[dict]) -> dict:
    """What Meko's searches put in front of the agent."""
    memories, published, talk = {}, set(), 0
    for result in (c["result"].get("results") or {} for c in calls if c["tool"] == SEARCH):
        memories |= {h["id"]: h.get("memory") for h in result.get("memory") or []}
        published |= {h["document_id"] for h in result.get("knowledge_base") or []}
        talk += len((result.get("conversation") or {}).get("hits") or [])
    return {"memories": memories, "documents": sorted(published), "conversation_hits": talk,
            "match_quality": [c["result"].get("match_quality") for c in calls if c["tool"] == SEARCH]}


def verdict(text: str, options: Iterable[str]) -> str:
    first = text.strip().splitlines()[0].strip(" .*`'\"") if text.strip() else ""
    return first if first in options else "NO ANSWER"


# ---- commands ----------------------------------------------------------------------------------------------------------
def saved() -> list[dict]:
    return [json.loads(line) for line in ANSWERS.read_text().splitlines()] if ANSWERS.exists() else []


def spent() -> float:
    """List price so far. A session that broke off may have cost something and does not say how much: it counts as the most it could cost."""
    broken = [json.loads(line)["vendor"] for line in FAILED.read_text().splitlines()] if FAILED.exists() else []
    return sum(a["usd"] or 0 for a in saved()) + ONE_ANSWER_USD * broken.count("claude")


def answer(state: str, vendor: str, question: dict, repeat: int, datapack: str | None, conversation: str | None) -> dict:
    words = {"question": question["text"], "options": ", ".join(question["options"])}
    prompt = PROMPT.format(datapack=datapack, conversation=conversation, agent=f"cross-{vendor}", **words) if datapack else ALONE.format(**words)
    got = READ[vendor](session(vendor, prompt, [SEARCH] if datapack else []))
    outside = [c["tool"] for c in got["calls"] if c["tool"] != SEARCH or c["arguments"].get("datapack_id") != datapack]
    return {"state": state, "vendor": vendor, "model": MODELS[vendor], "question": question["id"], "repeat": repeat, "verdict": verdict(got["text"], question["options"]),
            "expected": question["expected"], "kind": question["kind"], "datapack": datapack, "conversation": conversation, "outside_calls": outside, **got, "found": found(got["calls"])}


def ask(state: str, datapack: str | None, budget: float) -> None:
    questions = [q for q in json.loads(QUESTIONS.read_text()) if datapack or q["kind"] == "correction"]
    known = {(a["state"], a["vendor"], a["question"], a["repeat"]) for a in saved()}
    todo = [(v, q, n) for n in range(REPEATS if datapack else 1) for q in questions for v in MODELS if (state, v, q["id"], n) not in known]
    ANSWERS.parent.mkdir(parents=True, exist_ok=True)
    rooms = asyncio.run(conversations(datapack, state)) if datapack and todo else {}
    for start in range(0, len(todo), AT_ONCE):
        group = todo[start:start + AT_ONCE]
        if spent() + ONE_ANSWER_USD * sum(v == "claude" for v, *_ in group) > budget:
            raise SystemExit(f"stopped: ${spent():.2f} used, the next answers could pass the limit of ${budget:.2f}")
        with ThreadPoolExecutor(AT_ONCE) as pool:
            jobs = [pool.submit(answer, state, v, q, n, datapack, rooms.get(v)) for v, q, n in group]
            failures = [(v, job.exception()) for job, (v, *_) in zip(jobs, group, strict=True) if job.exception()]
        with ANSWERS.open("a") as out:
            out.writelines(json.dumps(job.result(), ensure_ascii=False) + "\n" for job in jobs if not job.exception())
        if failures:
            with FAILED.open("a") as out:
                out.writelines(json.dumps({"state": state, "vendor": v, "error": str(e)[:300]}) + "\n" for v, e in failures)
            raise SystemExit(f"{len(failures)} session(s) failed; the same command asks only what is missing. First: {failures[0][1]}")
        print(f"{state}: {start + len(group)} of {len(todo)}", flush=True)


def workspace(datapack: str):
    @asynccontextmanager
    async def opened():
        async with connect("cross-model") as meko:
            yield Workspace(meko, datapack)
    return opened


async def conversations(datapack: str, state: str) -> dict[str, str]:
    """One for each vendor. Meko's search in old conversations is switched off first, so that no agent finds an earlier answer."""
    async with workspace(datapack)() as ws:
        rooms = {v: await ws.conversation(f"cross-{v}", f"dependency questions, {state}") for v in MODELS}
        await ws.call("datapack_update", conversation_id=rooms["claude"], conversation_search_opt_out=True)
        return rooms


def finished(study: Path) -> tuple[dict, dict]:
    folder = study / "runs" / "countersign"
    orch, claim = Orchestrator(folder / "incident.db", {}), json.loads((study / "incident.json").read_text())
    results = {stage: orch.result(claim["incident"], stage) for stage in ("contain", "verify", "publish")}
    spec = json.loads(orch.db.execute("select spec from incidents where id=?", (claim["incident"],)).fetchone()[0])
    return claim, {**results, "datapack": spec["datapack_id"], "manifest": json.loads((folder / "manifest.json").read_text())}


def prepare(study: Path, datapack: str) -> None:
    """The strongest cheap alternative: the same published notice, found by the same search, while the false notes stay."""
    claim, results = finished(study)
    if not ((results["publish"] or {}).get("document") or {}).get("document_id"):
        raise SystemExit("the correction is not published yet, or was refused: there is nothing approved to publish here")
    if datapack == results["datapack"] or PLAIN.exists():
        raise SystemExit("correction-only needs another, empty datapack, and is prepared once")
    originals = {p.name: p.read_bytes().decode() for p in sorted((study / "frozen").glob("*.md"))}
    opened, agent = workspace(datapack), f"{claim['prefix']}import"

    async def go() -> dict:
        manifest = await documents.import_files(opened, agent, originals)
        async with opened() as ws:
            conversation = await ws.conversation(agent, "published correction")
            notice = results["verify"]["notice"]
            document = await ws.kb_upload(agent, conversation, results["publish"]["filename"], notice.encode())
            for wait in (0, 5, 10, 15):
                await asyncio.sleep(wait)
                document |= await find_published(ws, conversation, notice.split("\n", 1)[0].lstrip("# "), notice)
                if document["document_id"]:
                    return {"manifest": manifest, "document": document}
            raise SystemExit("the published correction was not found by a search: do not ask this state")
    made = asyncio.run(go())
    PLAIN.parent.mkdir(parents=True, exist_ok=True)
    PLAIN.write_text(json.dumps(made, indent=1))


def record(datapack: str) -> None:
    async def go() -> None:
        async with workspace(datapack)() as ws:
            for a in (a for a in saved() if a["datapack"] == datapack):
                await ws.trace(f"cross-{a['vendor']}", a["conversation"], f"Dependency question {a['question']}, {a['state']} the repair.", a["verdict"],
                               {"memory_ids": list(a["found"]["memories"]), "knowledge_ids": a["found"]["documents"], "model": a["model"]},
                               reasoning=f"Answered from {len(a['found']['memories'])} notes and {len(a['found']['documents'])} documents that context_search returned.",
                               plan=[f"{c['tool']}: match {c['result'].get('match_quality')}" for c in a["calls"]], seed=f"{a['state']}-{a['vendor']}-{a['question']}-{a['repeat']}")
    asyncio.run(go())


def score(answers: list[dict], known: dict[str, dict]) -> dict:
    """known: for each state, the ids of the published document, of the sections that name the advisory, and of every section."""
    table: dict = {}
    for a in answers:
        ids = known.get(a["state"], {"documents": [], "claim_sections": []})
        counts = {"of": 1, "right": a["verdict"] == a["expected"], "no_answer": a["verdict"] == "NO ANSWER", "searches": len(a["found"]["match_quality"]),
                  "correction_document_found": bool(set(ids["documents"]) & set(a["found"]["documents"])),
                  "claim_section_found": bool(set(ids["claim_sections"]) & set(a["found"]["memories"]))}
        row = table.setdefault(a["state"], {}).setdefault(a["vendor"], {}).setdefault(a["kind"], dict.fromkeys(counts, 0))
        for name, value in counts.items():
            row[name] += value
    return table


def strange(answers: list[dict], known: dict[str, dict]) -> list[dict]:
    """Anything that could have helped an agent besides the files and the correction."""
    out = []
    for a in answers:
        ours = {i for names in known.get(a["state"], {}).values() for i in names}
        others = [i for i in [*a["found"]["memories"], *a["found"]["documents"]] if i not in ours]
        if others or a["outside_calls"] or a["found"]["conversation_hits"]:
            out.append({k: a[k] for k in ("state", "vendor", "question", "repeat", "outside_calls")} | {"other_ids": others, "conversation_hits": a["found"]["conversation_hits"]})
    return out


def sections(study: Path, manifest: dict, document: str | None, identifiers: list[str]) -> dict:
    every, naming = set(), set()
    for name, entry in manifest["files"].items():
        texts = [text for text, _ in documents.split((study / "frozen" / name).read_bytes().decode())]
        for text, (memory, _) in zip(texts, entry["sections"], strict=True):
            if memory:
                every.add(memory)
                naming |= {memory} if any(i in text for i in identifiers) else set()
    return {"documents": [document] if document else [], "claim_sections": sorted(naming), "sections": sorted(every)}


def report(study: Path) -> dict:
    claim, results = finished(study)
    plain = json.loads(PLAIN.read_text())
    known = {state: sections(study, manifest, document, claim["identifiers"]) for state, manifest, document in (
        ("before", results["manifest"], None), ("after", results["manifest"], results["publish"]["document"].get("document_id")),
        ("correction-only", plain["manifest"], plain["document"].get("document_id")))}
    answers = saved()
    public = [{**{k: a[k] for k in ("state", "vendor", "model", "question", "repeat", "kind", "verdict", "expected", "text", "tokens", "usd", "outside_calls")},
               "memory_ids": list(a["found"]["memories"]), "document_ids": a["found"]["documents"], "match_quality": a["found"]["match_quality"],
               "queries": [c["arguments"].get("query") for c in a["calls"]]} for a in answers]
    return {"protocol": "docs/cross-model-protocol.md", "ids": known, "score": score(answers, known), "needs_a_look": strange(answers, known),
            "claude_list_price_usd": round(sum(a["usd"] or 0 for a in answers), 4), "sessions_that_broke_off": len(FAILED.read_text().splitlines()) if FAILED.exists() else 0,
            "tokens": {v: {k: sum(a["tokens"][k] for a in answers if a["vendor"] == v) for k in ("input", "output")} for v in MODELS}, "answers": public}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "alone", "ask", "prepare", "record", "score"))
    parser.add_argument("what", nargs="?", help="a state for ask, the study folder for prepare and score")
    parser.add_argument("--datapack")
    parser.add_argument("--budget-usd", type=float, default=BUDGET_USD)
    given = parser.parse_args()
    os.environ["MEKO_TARGET"] = "cloud"
    if given.command == "check":
        for vendor in MODELS:
            print(vendor, json.dumps(READ[vendor](session(vendor, CHECK, [LIST])), ensure_ascii=False)[:1500])
    elif given.command == "alone":
        ask("alone", None, given.budget_usd)
    elif given.command == "ask" and given.what in STATES and given.datapack:
        ask(given.what, given.datapack, given.budget_usd)
    elif given.command == "prepare" and given.what and given.datapack:
        prepare(Path(given.what), given.datapack)
    elif given.command == "record" and given.datapack:
        record(given.datapack)
    elif given.command == "score" and given.what:
        SUMMARY.write_text(json.dumps(report(Path(given.what)), indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(json.loads(SUMMARY.read_text())["score"], indent=1))
    else:
        parser.error("something is missing; see the usage above")


if __name__ == "__main__":
    main()
