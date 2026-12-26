"""Resume a recovery after the machine that ran it is lost, from Meko alone.

After every step the incident's ledger is stored in Meko as an artifact, and a turn in the incident's own conversation points to
it. On an empty ledger `restore` finds that conversation, takes the newest checkpoint and puts the ledger back; the orchestrator
then goes on at the first unfinished step. Meko's content is untrusted, so a checkpoint counts only with a valid signature
made with a key that never leaves the operator (COUNTERSIGN_CHECKPOINT_KEY), and its audit chain is verified again.

A checkpoint can be older than what was done after it. Therefore every action the restored ledger does not know is looked up in
Meko before it is run (Context.once), and an approval that was not carried out yet has to be given again: it may have been
withdrawn since. It is restored as DEFER, not left out, because no entry means that the step never needed a person. Whoever can delete artifacts can hide the newest checkpoints, but not forge or alter one.
"""

import base64
import gzip
import hashlib
import hmac
import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from countersign import validity
from countersign.audit import Checkpoint, sha256, verify_chain
from countersign.cloud_recall import MekoError, Workspace
from countersign.orchestrator import STAGES, Orchestrator

AGENT = "countersign"
KEY_MIN = 32
COLUMNS = {"steps": ("incident", "stage", "status", "attempts", "result", "error"), "actions": ("key", "incident", "kind", "status", "result"),
           "approvals": ("incident", "item", "approver", "decision", "at", "mode")}


class NoCheckpoint(RuntimeError):
    """Meko holds no checkpoint of this incident that was signed with this key."""


def _usable(key: bytes) -> bytes:
    if len(key) < KEY_MIN:
        raise ValueError(f"the checkpoint key needs at least {KEY_MIN} bytes")
    return key


def _signature(key: bytes, incident: str, conversation: str, number: int, artifact: str) -> str:
    return hmac.new(key, json.dumps([incident, conversation, number, artifact]).encode(), hashlib.sha256).hexdigest()


def snapshot(orch: Orchestrator, incident: str) -> bytes:
    created, spec, status = orch.db.execute("select created, spec, status from incidents where id=?", (incident,)).fetchone()
    body = {"incident": incident, "created": created, "spec": json.loads(spec), "status": status,
            "audit": [base64.b64encode(c).decode() for c in orch.chain(incident)],
            **{table: [list(row) for row in orch.db.execute(f"select {', '.join(columns)} from {table} where incident=?", (incident,)).fetchall()]
               for table, columns in COLUMNS.items()}}
    return gzip.compress(json.dumps(body, sort_keys=True).encode(), mtime=0)


async def save(orch: Orchestrator, incident: str, ws: Workspace, key: bytes) -> int | None:
    """Store the ledger as it is now. None before the incident has a conversation: there is nothing to resume yet."""
    if not (intake := orch.result(incident, "intake")):
        return None
    number, content, conv = len(orch.chain(incident)), snapshot(orch, incident), intake["conversation"]
    artifact = await ws.store_artifact(AGENT, conv, f"checkpoint-{incident}-{number}.json.gz", content, "application/gzip")
    steps = orch.status(incident)["steps"]
    done = sum(s["status"] == "DONE" for s in steps)
    await ws.trace(AGENT, conv, f"Checkpoint {number} of recall incident {incident}.", f"{done} of {len(steps)} steps are done; next: {orch.next_stage(incident) or 'none'}.",
                   {"stage": "checkpoint", "number": number, "artifact": artifact, "signature": _signature(_usable(key), incident, conv, number, artifact)},
                   reasoning="Rule: the ledger is stored after every step, so that another machine can go on from here.",
                   plan=["artifact_put stored the ledger", "this turn points to it"], seed=f"checkpoint-{incident}-{number}")
    return number


async def run(orch: Orchestrator, incident: str, workspace: Callable, key: bytes) -> dict:
    """orch.run with a checkpoint after every step. workspace: opens a Meko session. A checkpoint that cannot be stored does not
    stop the recovery; the audit chain says so."""
    while (last := await step(orch, incident, workspace, key))["status"] == "DONE":
        pass
    return last


async def step(orch: Orchestrator, incident: str, workspace: Callable, key: bytes) -> dict:
    """One step, and its checkpoint."""
    _usable(key)
    last = await orch.advance(incident)
    if last["stage"] is None or last["status"] == "BUSY":
        return last
    try:
        async with workspace() as ws:
            await save(orch, incident, ws, key)
    except (MekoError, OSError, TimeoutError, httpx.HTTPError, ExceptionGroup) as e:  # a lost MCP session raises a group
        orch.log(incident, {"type": "CHECKPOINT_FAILED", "error": type(e).__name__})
    return last


async def _signed(ws: Workspace, incident: str, key: bytes) -> list[tuple[int, str, str]]:
    """Every genuine checkpoint of the incident: (number, artifact, conversation)."""
    found, offset = [], 0
    while True:
        page = await ws.call("conversation_list", agent_id=AGENT, limit=50, offset=offset)
        batch = page.get("conversations") or []
        for conv in (c["id"] for c in batch if c.get("agent_id") == AGENT and c.get("title") == f"incident {incident}"):
            found += [(n, a, conv) for n, a in await _pointers(ws, conv, incident, key)]
        if not page.get("has_more") or not batch:
            return found
        offset += len(batch)


async def _pointers(ws: Workspace, conv: str, incident: str, key: bytes) -> list[tuple[int, str]]:
    out = []
    for message in await ws.messages(AGENT, conv):
        try:
            meta = message.get("metadata") or {}
            meta = json.loads(meta) if isinstance(meta, str) else meta
            number, artifact, given = int(meta["number"]), str(meta["artifact"]), str(meta["signature"]).encode()
        except (KeyError, TypeError, ValueError, OverflowError):
            continue  # another turn of the conversation
        if hmac.compare_digest(given, _signature(key, incident, conv, number, artifact).encode()):
            out.append((number, artifact))
    return out


async def restore(orch: Orchestrator, incident: str, ws: Workspace, key: bytes, conversation: str | None = None) -> dict:
    """Put the newest readable checkpoint into this ledger, which must not know the incident yet.
    conversation: which run is meant, if several recalls had the same name."""
    _usable(key)
    if orch.db.execute("select 1 from incidents where id=?", (incident,)).fetchone():
        raise ValueError(f"this ledger already holds {incident}: nothing was restored")
    signed = [s for s in await _signed(ws, incident, key) if conversation in (None, s[2])]
    if len(runs := {conv: number for number, _, conv in sorted(signed)}) > 1:
        raise NoCheckpoint(f"several runs were called {incident}; name one by its conversation: " + ", ".join(f"{c} (checkpoint {n})" for c, n in runs.items()))
    skipped = 0
    for number, artifact, conv in sorted(signed, reverse=True):
        try:
            content = await ws.read_artifact(conv, artifact)
        except MekoError as e:
            if e.code not in ("not_found", "hash_mismatch"):
                raise
            skipped += 1  # deleted or damaged: an older one still helps
            continue
        renewed = _load(orch, incident, number, json.loads(gzip.decompress(content)))
        return {"checkpoint": number, "skipped": skipped, "approvals_to_give_again": renewed, "next_stage": orch.next_stage(incident)}
    raise NoCheckpoint(f"no usable checkpoint of {incident} was signed with this key")


def _load(orch: Orchestrator, incident: str, number: int, body: dict) -> list[str]:
    certs = [base64.b64decode(c) for c in body["audit"]]
    if body["incident"] != incident or len(certs) != number:
        raise ValueError("the checkpoint belongs to another incident or step")
    by_address = {sha256(c): c for c in certs}
    events = [c["event"] for c in verify_chain(Checkpoint(sha256(certs[-1]), number), by_address.get)]
    done = {key.removeprefix(f"{incident}:") for key, _, _, status, _ in body["actions"] if status == "DONE"}
    renewed = sorted(item for _, item, _, decision, *_ in body["approvals"] if decision == "APPROVE" and not _is_carried_out(item, done))
    kept = {**body, "approvals": [[*row[:3], "DEFER", *row[4:]] if row[1] in renewed else row for row in body["approvals"]]}
    finished = {e["stage"]: e["at"] for e in events if e.get("type") == "STAGE_DONE"}
    results = {stage: json.loads(result) for _, stage, status, _, result, _ in body["steps"] if status == "DONE"}
    with orch.db:
        orch.db.execute("insert into incidents values (?,?,?,?)", (incident, body["created"], json.dumps(body["spec"]), body["status"]))
        for table, columns in COLUMNS.items():
            orch.db.executemany(f"insert into {table} ({', '.join(columns)}) values ({', '.join('?' * len(columns))})", kept[table])
        for seq, cert in enumerate(certs):
            orch.db.execute("insert into audit values (?,?,?)", (incident, seq, cert))
        seen: dict = {}
        for stage in (s for s in STAGES if s in results):  # the validity history follows from the results
            seen[stage] = results[stage]
            validity.record(orch.db, incident, stage, seen, datetime.fromtimestamp(finished[stage], UTC))
    orch.log(incident, {"type": "RESTORED", "checkpoint": number, "approvals_to_give_again": renewed})
    return renewed


def _is_carried_out(item: str, done: set[str]) -> bool:
    """The same pairs of approval and action as in Orchestrator.approve."""
    if item.startswith("review:"):
        return f"purge:{item.removeprefix('review:')}" in done
    if item.startswith("publish:"):
        return "publish" in done
    if item.startswith("rewrite:"):
        return item.rpartition(":")[0] in done
    return bool({item, f"release:{item}", f"escalate:{item}"} & done)
