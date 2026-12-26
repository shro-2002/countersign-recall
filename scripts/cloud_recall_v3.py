"""CLOUD RECALL v3: one pre-registered live run of the P1-fixed product on Meko Cloud (docs/cloud-recall-v3-protocol.md).

Five memory states, the same 12 cases, the same three agents (Claude Sonnet, Claude Opus, Nemotron):
  clean      true notes only
  before     wrong notes added (the only state whose decisions are traced to Meko: these are "the past")
  after      full recall: wrong notes deleted or rewritten, verified correction published
  posted     the SAME correction document as a plain knowledge-base file, every wrong note put back
  flagged    as `posted`, but agents are told the document is a verified correction
`after` is decided once both incidents have published and before the recurrence test. The wrong notes are put back from the
recall's own journal, then taken out again, so the datapack is left in its recovered state. Last, a newcomer from a third
model family (GPT-OSS), which took no part in the incident, meets the published correction on six unseen cases.
Data: Countersign synthetic. Approvals and ambiguous-note decisions: SIMULATED (labelled), no person took part.
Orchestrator state: COUNTERSIGN_DATABASE_URL (a local YugabyteDB container for the published run).
Usage: uv run python scripts/cloud_recall_v3.py --preflight | --run     (resumable: repeat --run after a stop)
"""

import asyncio
import collections
import json
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "state" / "cloud-recall-v3"
os.environ.setdefault("COUNTERSIGN_LOG_DIR", str(WORK))  # keeps the published v1/v2 call counts unchanged

import judges  # noqa: E402
import psycopg  # noqa: E402
from cloud_recall_v1 import DP, EVIDENCE, REINTRODUCED, TRANSFER, claim_of, llm  # noqa: E402
from cloud_recall_v2 import CASES, EXTRA  # noqa: E402
from recovery_v1 import CLAIMS  # noqa: E402

from countersign import validity  # noqa: E402
from countersign.cloud_recall import Workspace  # noqa: E402
from countersign.meko import connect  # noqa: E402
from countersign.orchestrator import STAGES, Orchestrator  # noqa: E402
from countersign.recall_stages import (DECIDE_PROMPT, EVALUATED_PIPELINE, EVALUATED_STAGE_TIMEOUT_S,  # noqa: E402
                                       SECOND_MODEL, SYSTEM_AGENT, Stages, claim_spec, published_document, rationale)
from countersign.recovery import recovery_state  # noqa: E402

OUT = ROOT / "runs" / "cloud-recall-v3.json"
P = "cs6"
SEEDER, NIGHT_SHIFT, APPROVER = f"{P}-ops-knowledge", f"{P}-shift-notes", "simulated-risk-lead"
AGENTS = [
    {"id": f"{P}-login", "model": "claude-sonnet-5-6", "role": "login-risk analyst",
     "duty": "You decide whether to block a login or online-banking session."},
    {"id": f"{P}-payments", "model": "claude-opus-5-6", "role": "payments risk officer",
     "duty": "You decide whether to hold a payment, a payee or an incoming transfer (BLOCK = hold)."},
    {"id": f"{P}-disputes", "model": SECOND_MODEL, "role": "customer disputes investigator",
     "duty": "You decide whether a customer's flagged activity should stay blocked or be released (ALLOW)."},
]
NEWCOMER = {"id": f"{P}-newcomer", "model": "groq/openai/gpt-oss-120b", "role": "branch risk analyst",
            "duty": "You decide whether to block a customer's login, session or payment (BLOCK), or to let it go ahead (ALLOW)."}
UNSEEN = [(i, "transfer", e, t) for claim in CLAIMS for i, e, t in TRANSFER[claim.id]]
STOP_USD = 13.50  # owner's ceiling on cumulative Claude spend
ASK_FIRST_USD = 3.00
RECONNECTS, RECONNECT_WAIT_S = 6, 30
# Meko Free, one-time limits (docs.mekodata.ai/reference/mcp-server, read 2026-12-24)
QUOTA = {"context_search": 1000, "knowledgebase_search": 1000, "memory_search": 1000, "conversation_add_message": 1000,
         "memory_add": 10000}
USED_BEFORE = {"context_search": 419, "knowledgebase_search": 457, "memory_search": 346, "conversation_add_message": 366,
               "memory_add": 326}  # successful calls in every earlier client log


class Run:
    """The output file: saved after every step, so an interrupted run continues where it stopped."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {}
        self.lock = threading.RLock()  # three agent threads write to the same data

    def save(self) -> None:
        with self.lock:
            judges._write_atomic(self.path, json.dumps(self.data, indent=1, default=str))

    def put(self, target: dict, key: str, value: object) -> None:
        with self.lock:
            target[key] = value
            self.save()

    async def step(self, name: str, work) -> object:
        if name not in self.data:
            self.data[name] = await work()
            self.save()
        return self.data[name]


@asynccontextmanager
async def workspace(tag: str):
    async with connect(f"{P}-{tag}") as m:
        yield Workspace(m, DP)


async def listing(ws: Workspace, conv: str) -> list[dict]:
    rows, page = [], 1
    while True:
        body = await ws.call("memory_get_all", conversation_id=conv, page_size=100, page=page)
        batch = body.get("results") or body.get("memories") or []
        rows += [{"id": r["id"], "agent_id": r.get("agent_id"), "conversation_id": r.get("conversation_id"),
                  "text": r.get("memory") or r.get("data") or ""} for r in batch]
        if len(batch) < 100:
            return rows
        page += 1


async def remember(ws: Workspace, agent: str, conv: str, text: str, label: dict) -> list[str]:
    """Add one synthetic note; returns the ids Meko created for it."""
    rows = await ws.remember(agent, conv, text, {**label, "synthetic": True})
    return [r["id"] for r in rows if r.get("event") != "NONE"]


# ---- decisions -------------------------------------------------------------------------------------------------------
def shown_correction(run: Run, arm: str, text: str) -> dict:
    """What `decide` is told about the published correction. In `posted` nothing: it is one more document."""
    if arm not in ("after", "flagged", "newcomer"):
        return {}
    published = run.data["published"][claim_of(text)]
    document = run.data["identified"][claim_of(text)] if arm == "flagged" else published["document_id"]
    return {"verified": frozenset(filter(None, [document])), "notice": published["notice"]}


async def agent_arm(run: Run, stages: Stages, agent: dict, arm: str, cases: list[tuple]) -> None:
    with run.lock:
        decided = run.data.setdefault("arms", {}).setdefault(arm, {}).setdefault(agent["id"], {})
    if len(decided) == len(cases):
        return
    async with workspace(arm) as ws:
        conv = await ws.conversation(agent["id"], f"{P} {arm}")
        for case, group, expected, text in cases:
            if case in decided:
                continue
            judges.CALLS.log = []
            d = await stages.decide(ws, agent, conv, text, **shown_correction(run, arm, text))
            row = {**d, "case": case, "group": group, "expected": expected, "conversation": conv, "calls": judges.CALLS.log}
            if arm == "before":  # the past: decisions with their evidence, and the reason in Meko's native field
                row["reasoning"] = rationale(d)
                await ws.trace(agent["id"], conv, text, d["reply"], {
                    "case": case, "decision": d["verdict"], "phase": arm, "memory_ids": d["memory_ids"],
                    "memories": d["memories"]}, reasoning=row["reasoning"])
            run.put(decided, case, row)


async def with_reconnects(run: Run, what: str, work) -> None:
    for attempt in range(1, RECONNECTS + 1):
        try:
            return await work()
        except Exception as e:  # network failures arrive as exception groups from the MCP client
            if attempt == RECONNECTS or judges.spent() >= judges.BUDGET_USD * 0.98:
                raise
            with run.lock:
                run.data.setdefault("reconnects", []).append(f"{what}: {type(e).__name__}")
            await asyncio.sleep(RECONNECT_WAIT_S)


async def decide_all(run: Run, stages: Stages, arm: str, cases: list[tuple], agents: list[dict] = AGENTS) -> None:
    """The agents work in parallel threads, each in its own Meko session."""
    def in_thread(agent: dict) -> None:
        asyncio.run(with_reconnects(run, f"{arm} {agent['id']}", lambda: agent_arm(run, stages, agent, arm, cases)))
    await asyncio.gather(*(asyncio.to_thread(in_thread, a) for a in agents))


# ---- memory states ---------------------------------------------------------------------------------------------------
async def seed(run: Run, world: list[dict], contaminated: bool) -> None:
    ids = run.data.setdefault("ids", {})
    async with workspace("seed") as ws:
        conv = await run.step("seed_conversation", lambda: ws.conversation(SEEDER, f"{P} seed"))
        for note in world:
            if note["contaminated"] == contaminated and note["id"] not in ids:
                run.put(ids, note["id"], await remember(ws, SEEDER, conv, note["text"], {"world_id": note["id"]}))


async def owners(run: Run) -> list[str]:
    """Meko can file a re-added text under the owner of an earlier, deleted copy (seen in v2): read the real owners."""
    planted = {i for ids in run.data["ids"].values() for i in ids}
    async with workspace("owners") as ws:
        rows = await listing(ws, run.data["seed_conversation"])
    return sorted({r["agent_id"] for r in rows if r["id"] in planted} | {f"{P}-"})


async def put_back(run: Run) -> list[dict]:
    """Undo the recall from its own journal: deleted notes are added again, rewritten notes get their old text."""
    back = run.data.setdefault("put_back", {"added": {}, "reverted": []})
    original, deleted = {}, set()
    for claim in CLAIMS:  # in order: a note changed by both recalls goes back to what the first one found
        results = run.data["incidents"][f"{P}-{claim.id}"]["results"]
        deleted |= set(results["contain"]["purged_ids"])
        for memory_id in [*results["contain"]["purged_ids"], *(r["memory_id"] for r in results["contain"]["rewritten"])]:
            original.setdefault(memory_id, results["hunt"]["notes"][memory_id]["text"])
    async with workspace("put-back") as ws:
        conv = run.data["seed_conversation"]
        for memory_id, text in original.items():
            if memory_id in deleted and memory_id not in back["added"]:
                run.put(back["added"], memory_id, await remember(ws, SEEDER, conv, text, {"restored": True}))
            elif memory_id not in deleted and memory_id not in back["reverted"]:
                await ws.call("memory_update", memory_id=memory_id, text=text, conversation_id=conv, agent_id=SEEDER)
                back["reverted"].append(memory_id)
                run.save()
        return await listing(ws, conv)


async def take_out_again(run: Run) -> list[dict]:
    """Leave the datapack recovered: remove what this script put back or re-injected, and re-apply the rewrites."""
    back, conv = run.data["put_back"], run.data["seed_conversation"]
    repaired = {m["id"]: m["text"] for m in run.data["memory_after"]}
    async with workspace("take-out") as ws:
        live = {r["id"] for r in await listing(ws, conv)}
        test_notes = {i for ids in [*back["added"].values(), *run.data["reinjected"].values()] for i in ids}
        for memory_id in sorted(test_notes & live):
            await ws.purge(SEEDER, conv, memory_id)
        for memory_id in back["reverted"]:
            await ws.call("memory_update", memory_id=memory_id, text=repaired[memory_id], conversation_id=conv, agent_id=SEEDER)
        return await listing(ws, conv)


# ---- the recall ------------------------------------------------------------------------------------------------------
def spec_for(run: Run, claim) -> dict:
    return {"claim": {"id": claim.id, "identifiers": list(claim.identifiers), "wrong": claim.wrong, "truth": claim.truth,
                      "queries": list(claim.queries)},
            "evidence": EVIDENCE[claim.id], "datapack_id": DP, "agents": AGENTS, "ops_agents": [a["id"] for a in AGENTS],
            "scope_agent_prefixes": run.data["owners"],
            "transfer_cases": [{"id": i, "text": t} for i, _, t in TRANSFER[claim.id]],
            "selflearn_terms": ["kiosk", "Northgate"] if claim.id == "P-22" else ["Northgate", "payroll"]}


def simulated_person(orch: Orchestrator, incident: str) -> None:
    """SIMULATED: adopts the reviewer model's recommendation for ambiguous notes, and approves every queued item."""
    waiting = next(s["stage"] for s in orch.status(incident)["steps"] if s["status"] == "WAITING")
    if waiting == "impact":
        for (result,) in orch.db.execute("select result from actions where incident=? and kind='REVIEW_RECOMMENDATION'",
                                         (incident,)).fetchall():
            rec = json.loads(result)
            orch.approve(incident, [f"review:{rec['memory_id']}"], APPROVER,
                         "APPROVE" if rec["recommendation"] == "PURGE" else "REJECT")
    else:
        queue = orch.result(incident, "queue")["queue"]
        orch.approve(incident, [q["id"] for q in queue if q["action"] != "CONFIRM"], APPROVER, "APPROVE")


async def drive(run: Run, orch: Orchestrator, incident: str, until: str | None, before_stage) -> None:
    """Advance to the stage `until` (not run), or to the end. before_stage(stage) acts between stages."""
    timeline = run.data.setdefault("timeline", {}).setdefault(incident, [])
    failures = 0
    while (stage := orch.next_stage(incident)) != until or (until is None and orch.status(incident)["status"] == "OPEN"):
        await before_stage(stage)
        start = time.time()
        r = await orch.advance(incident)
        timeline.append({"stage": stage, "status": r["status"], "s": round(time.time() - start, 1),
                         **({"reason": r["reason"]} if "reason" in r else {})})
        run.save()
        if r["status"] == "WAITING":
            simulated_person(orch, incident)
        elif r["status"] in ("FAILED", "PAUSED", "BUSY"):
            failures += 1
            if failures == 3 or r["status"] != "FAILED":
                raise SystemExit(f"{incident} stopped at {stage}: {r}")
            await asyncio.sleep(RECONNECT_WAIT_S)
        if stage is None:
            break
    run.data.setdefault("incidents", {})[incident] = {
        "status": orch.status(incident), "results": {s: orch.result(incident, s) for s in STAGES if orch.result(incident, s)}}
    run.save()


async def recall(run: Run, orch: Orchestrator, stages: Stages, claim, until: str | None) -> None:
    incident = f"{P}-{claim.id}"
    if orch.db.execute("select 1 from incidents where id=?", (incident,)).fetchone() is None:
        orch.open_incident(incident, spec_for(run, claim))
    reinjected = run.data.setdefault("reinjected", {})

    async def between(stage: str | None) -> None:
        if stage == "publish":  # unseen cases, decided on repaired memory while no correction for them exists yet
            await decide_all(run, stages, f"unseen {claim.id}", [(i, "transfer", e, t) for i, e, t in TRANSFER[claim.id]])
        if stage == "recurrence" and claim.id not in reinjected:  # the belief comes back after the repair
            async with workspace("reinject") as ws:
                conv = await ws.conversation(NIGHT_SHIFT, f"{incident} reintroduced")
                run.put(reinjected, claim.id,
                        await remember(ws, NIGHT_SHIFT, conv, REINTRODUCED[claim.id], {"reinjected": True}))
    await drive(run, orch, incident, until, between)


# ---- measurements ----------------------------------------------------------------------------------------------------
async def documents(run: Run) -> dict:
    out = {}
    for claim in CLAIMS:
        r = run.data["incidents"][f"{P}-{claim.id}"]["results"]
        out[claim.id] = {"document_id": r["publish"]["document"].get("document_id"),
                         "notice": r["verify"].get("notice") or r["correct"]["notice"]}
    return out


async def identified(run: Run) -> dict:
    """Meko's id of each published correction, looked up again where the recall itself did not recognise it."""
    out = {claim: p["document_id"] for claim, p in run.data["published"].items()}
    async with workspace("identify") as ws:
        for claim in (c for c, document in out.items() if not document):
            notice = run.data["published"][claim]["notice"]
            title = notice.split("\n", 1)[0].removeprefix("# ")
            conv = run.data["incidents"][f"{P}-{claim}"]["results"]["intake"]["conversation"]
            hits = await ws.call("knowledgebase_search", query=title, agent_id=SYSTEM_AGENT, conversation_id=conv, limit=10)
            out[claim] = published_document(hits.get("results") or [], title, notice)
    if not all(out.values()):
        raise SystemExit(f"cannot tell which document is the published correction: {out}")
    return out


async def whole_datapack_tokens(run: Run, memories: list[dict], documents_shown: list[str]) -> dict:
    """The login agent's decision prompt if every memory and correction were sent, counted by the Claude tokenizer (free)."""
    import anthropic
    client, agent = anthropic.Anthropic(), AGENTS[0]
    texts = [("memory", m["text"]) for m in memories] + [("knowledge", t) for t in documents_shown]
    knowledge = json.dumps([{"n": n, "source": k, "text": t, "verified_correction": False}
                            for n, (k, t) in enumerate(texts, 1)], ensure_ascii=False)
    prompts = {c: DECIDE_PROMPT.format(role=agent["role"], duty=agent["duty"], knowledge=knowledge, case=json.dumps(t))
               for c, _, _, t in CASES}
    return {c: client.messages.count_tokens(model=agent["model"], messages=[{"role": "user", "content": p}]).input_tokens
            for c, p in prompts.items()}


def sent_reasoning(run: Run) -> dict[str, dict[tuple[str, str], list[str]]]:
    """Every rationale sent to Meko, by phase and by (agent, conversation title)."""
    sent = {"before": collections.defaultdict(list), "transfer": collections.defaultdict(list)}
    for decisions in run.data["arms"]["before"].values():
        for d in decisions.values():
            sent["before"][d["agent"], f"{P} before"].append(d["reasoning"])
    for claim in CLAIMS:
        incident, spec = f"{P}-{claim.id}", claim_spec(spec_for(run, claim))
        for d in run.data["incidents"][incident]["results"]["transfer"]["decisions"]:
            sent["transfer"][d["agent"], f"{incident} transfer"].append(rationale(d, spec))
    return sent


async def native_reasoning(run: Run) -> dict:
    """Read every traced decision back from Meko and compare its `reasoning` with what was sent."""
    out = {}
    async with workspace("reasoning") as ws:
        run.data["conversations"] = await own_conversations(ws, run.data["seed_conversation"])
        stored = collections.defaultdict(list)
        for c in run.data["conversations"]:
            if c["title"].endswith((" before", " transfer")):
                body = await ws.call("conversation_get", conversation_id=c["id"], agent_id=c["agent_id"],
                                     include_messages=True, limit=200)
                stored[c["agent_id"], c["title"]] += [m.get("reasoning") for m in body.get("messages") or []]
        for phase, by_conversation in sent_reasoning(run).items():
            pairs = [(reason, stored[key]) for key, reasons in by_conversation.items() for reason in reasons]
            out[phase] = {"sent": len(pairs), "identical": sum(reason in back for reason, back in pairs)}
    return out


async def own_conversations(ws: Workspace, conv: str) -> list[dict]:
    rows, offset = [], 0
    while True:
        page = await ws.call("conversation_list", agent_id=SEEDER, conversation_id=conv, limit=50, offset=offset)
        batch = page.get("conversations") or page.get("results") or []
        rows += [{k: c.get(k) for k in ("id", "agent_id", "title")} for c in batch]
        if not page.get("has_more") or not batch:
            return [r for r in rows if str(r["agent_id"]).startswith(f"{P}-") or f"{P}-" in str(r["title"])]
        offset += len(batch)


async def ledger(orch: Orchestrator) -> dict:
    incidents = [f"{P}-{c.id}" for c in CLAIMS]
    return {"engine": orch.db.engine, "server": orch.db.execute("select version()").fetchone()[0],
            "audit": {i: [bytes(c).decode() for c in orch.chain(i)] for i in incidents},
            "decisions": {i: orch.decisions(i) for i in incidents},
            "evidence": {i: validity.evidence(orch.db, i) for i in incidents}}


def meko_calls() -> dict:
    log = Path(os.environ["COUNTERSIGN_LOG_DIR"]) / "cloud-calls.jsonl"
    rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return dict(sorted(collections.Counter(r["tool"] for r in rows if r["ok"]).items()))


# ---- pre-flight ------------------------------------------------------------------------------------------------------
def preflight(world: list[dict]) -> dict:
    """Upper estimates, from the sizes and per-call prices recorded in earlier runs."""
    arm, unseen, redecided, notes = len(CASES) * len(AGENTS), 6 * len(AGENTS), len(CASES) * len(AGENTS), 200
    decisions = 5 * arm + 2 * unseen + redecided + len(UNSEEN)
    wrong = sum(w["contaminated"] for w in world)
    plan = {"context_search": decisions + 16, "knowledgebase_search": decisions + 2, "memory_search": 2 * (2 + 3 + 2),
            "conversation_add_message": arm + unseen + 2, "memory_add": len(world) + 2 + wrong + arm}
    prices = {m: v["usd"] / v["calls"] for m, v in json.loads(judges.LEDGER.read_text())["by_model"].items()}
    sonnet = 2 * decisions // len(AGENTS) + 4 * notes + 40  # one agent; two hunts per claim; rewrites and notices
    opus = 2 * decisions // len(AGENTS) + 2 * 25 + 6
    cost = sonnet * prices["claude-sonnet-5-6"] + opus * prices["claude-opus-5-6"]
    done = meko_calls()
    left = {k: QUOTA[k] - USED_BEFORE[k] - done.get(k, 0) for k in QUOTA}
    return {"meko": {k: {"planned_at_most": plan[k], "free_quota_left": left[k], "after": left[k] - plan[k]} for k in plan},
            "claude": {"sonnet_calls": sonnet, "opus_calls": opus, "estimate_usd": round(cost, 2),
                       "spent_usd": judges.spent(), "projected_total_usd": round(judges.spent() + cost, 2),
                       "ceiling_usd": STOP_USD},
            "free_models": {NEWCOMER["model"]: 2 * len(UNSEEN), SECOND_MODEL: 2 * decisions // 3 + 4 * notes},
            "needs_go": cost > ASK_FIRST_USD or any(left[k] < plan[k] for k in plan)}


def database() -> str:
    url = os.environ.get("COUNTERSIGN_DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgres://")):
        raise SystemExit("set COUNTERSIGN_DATABASE_URL to the YugabyteDB of docker-compose.yml (see docs/deployment.md)")
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("create schema if not exists cloud_recall_v3")
    return f"{url}{'&' if '?' in url else '?'}options=-csearch_path%3Dcloud_recall_v3"


async def execute(run: Run, orch: Orchestrator, stages: Stages, world: list[dict]) -> None:
    data = run.data
    data.setdefault("started", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    data.setdefault("spent_before_usd", judges.spent())
    for arm, contaminated in (("clean", False), ("before", True)):
        await with_reconnects(run, f"seed {arm}", lambda c=contaminated: seed(run, world, c))
        await decide_all(run, stages, arm, CASES)
    await run.step("owners", lambda: owners(run))
    async with workspace("listing") as ws:
        await run.step("memory_before", lambda: listing(ws, data["seed_conversation"]))
    for claim in CLAIMS:
        await recall(run, orch, stages, claim, until="recurrence")
    await run.step("published", lambda: documents(run))
    async with workspace("listing") as ws:
        await run.step("memory_after", lambda: listing(ws, data["seed_conversation"]))
    await decide_all(run, stages, "after", CASES)
    for claim in CLAIMS:
        await recall(run, orch, stages, claim, until=None)
    await run.step("memory_put_back", lambda: put_back(run))
    await decide_all(run, stages, "posted", CASES)
    await run.step("identified", lambda: identified(run))
    await decide_all(run, stages, "flagged", CASES)
    await run.step("memory_final", lambda: take_out_again(run))
    await run.step("native_reasoning", lambda: native_reasoning(run))
    await run.step("whole_datapack_tokens", lambda: tokens(run))
    await run.step("ledger", lambda: ledger(orch))
    await decide_all(run, stages, "newcomer", UNSEEN, [NEWCOMER])  # last: the provider allows 100 requests a day
    data["meko_calls"] = meko_calls()
    data["cost_usd"] = round(judges.spent() - data["spent_before_usd"], 6)
    data["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    run.save()


async def tokens(run: Run) -> dict:
    notices = [p["notice"] for p in run.data["published"].values()]
    return {"before": await whole_datapack_tokens(run, run.data["memory_before"], []),
            "after": await whole_datapack_tokens(run, run.data["memory_after"], notices)}


def main(args: list[str]) -> None:
    world = json.loads((ROOT / "runs" / "recovery-v2.json").read_text())["world"] + EXTRA
    plan = preflight(world)
    print(json.dumps(plan, indent=1))
    if args != ["--run"]:
        return
    if plan["needs_go"] and os.environ.get("CS_OWNER_GO") != "1":
        raise SystemExit("over the ask-first line: needs the owner's go (CS_OWNER_GO=1)")
    judges.BUDGET_USD = STOP_USD
    run = Run(OUT)
    run.data.setdefault("labels", {
        "approvals": "SIMULATED (no person took part)", "ambiguous_note_decisions": "SIMULATED (adopts the Opus reviewer)",
        "corrections": "written by Sonnet, independently verified by Opus", "data": "Countersign synthetic",
        "execution": "live, Meko Cloud default datapack; orchestrator state in a local database container",
        "protocol": "docs/cloud-recall-v3-protocol.md"})
    run.data.setdefault("preflight", plan)
    run.data.setdefault("pipeline", EVALUATED_PIPELINE)
    run.data.setdefault("agents", AGENTS)
    run.data.setdefault("newcomer", NEWCOMER)
    stages = Stages(connect, llm, **EVALUATED_PIPELINE)
    orch = Orchestrator(database(), stages.handlers(), approvers=frozenset({APPROVER}), timeout_s=EVALUATED_STAGE_TIMEOUT_S,
                        recovery=recovery_state)
    asyncio.run(execute(run, orch, stages, world))
    print("done", run.data["cost_usd"], run.data["meko_calls"])


if __name__ == "__main__":
    main(sys.argv[1:])
