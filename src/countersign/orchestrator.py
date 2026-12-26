"""Persistent recovery orchestrator: one incident moves through ordered stages, with state in SQLite or PostgreSQL (store.py).

Deterministic by design. Models and Meko run inside stage handlers; everything that decides what happens next
(stage order, retries, approvals, budget, consequential writes) is plain code here:
- every stage result is committed before the next stage starts, so a crash resumes at the first unfinished stage;
- consequential writes go through `Context.once(key, ...)`: a key that finished is never executed again, and a key
  left PENDING by a crash is reconciled with the handler's `check` before any retry (no duplicate actions);
- transient failures (timeouts, Meko errors) are retried a bounded number of times, then the stage is FAILED and the
  incident stays resumable; budget exhaustion PAUSES the incident instead of failing it;
- approvals are accepted only from configured approvers, and every state change is appended to a hash chain.
"""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from countersign import validity
from countersign.audit import sha256
from countersign.remediate import AuditLog
from countersign.store import Store, open_store

STAGES = ("intake", "hunt", "baseline", "impact", "contain", "redecide", "queue", "approval", "apply", "correct", "verify",
          "publish", "selflearn", "transfer", "recurrence", "promote", "certify")
OPTIONAL = {"baseline": "reader_cases", "promote": "promote"}  # stage -> the spec entry that asks for it


class Transient(Exception):
    """Retry may help (timeout, Meko unavailable, rate limit)."""


class WaitingForHuman(Exception):
    """The stage cannot finish until a person acts (e.g. approves remediation)."""


class BudgetExhausted(Exception):
    """Model budget reached: pause, do not fail."""


class Unauthorized(Exception):
    """Approval from someone who is not a configured approver."""


class ActionUnreconciled(Exception):
    """A consequential action was interrupted and cannot be checked automatically (not retried)."""


class ApprovalWithdrawn(Exception):
    """The approval an action depends on no longer stands, so the action was not started."""


@dataclass
class Context:
    """What a stage handler gets: the incident, earlier results, and guarded side effects."""
    orch: "Orchestrator"
    incident: str
    spec: dict
    results: dict

    async def once(self, key: str, kind: str, run: Callable[[], Awaitable[object]],
                   check: Callable[[], Awaitable[object | None]] | None = None, approval: str | None = None) -> object:
        """Run a consequential write at most once per key. After a crash, `check` decides whether it happened.
        approval: the item that must still be approved when the action is claimed, else ApprovalWithdrawn."""
        db, full = self.orch.db, f"{self.incident}:{key}"
        row = db.execute("select status, result from actions where key=?", (full,)).fetchone()
        if row and row[0] == "DONE":
            return json.loads(row[1])
        # a ledger restored from a checkpoint may be older than what was done since: an unknown action is looked up as well
        if (row and row[0] == "PENDING") or (row is None and check and self.orch.is_restored(self.incident)):
            if check is None:  # it may or may not have happened: a person must reconcile it
                raise ActionUnreconciled(f"{kind} {key} was interrupted and has no check; reconcile manually")
            found = await check()
            if found is not None:
                self._finish(full, found, {"type": "ACTION", "kind": kind, "key": key, "reconciled": True})
                return found
        with self.orch._locked(self.incident):  # a decision and this claim are ordered by the incident's row lock
            if approval and approval not in self.approved():
                raise ApprovalWithdrawn(approval)
            db.execute("insert into actions values (?,?,?,?,?) on conflict (key) do update set status=excluded.status, "
                       "result=excluded.result", (full, self.incident, kind, "PENDING", None))
        result = await run()
        self._finish(full, result, {"type": "ACTION", "kind": kind, "key": key})
        return result

    def _finish(self, full: str, result: object, event: dict) -> None:
        with self.orch._locked(self.incident):  # state change and its audit certificate commit together
            self.orch.db.execute("update actions set status='DONE', result=? where key=?", (json.dumps(result), full))
            self.orch._append(self.incident, event)

    async def reconcile(self, key: str, kind: str, check: Callable[[], Awaitable[object | None]], **extra) -> bool:
        """Settle an interrupted (PENDING) action without re-running it; audited either way."""
        full = f"{self.incident}:{key}"
        found = await check()
        if found is not None:
            self._finish(full, found, {"type": "ACTION", "kind": kind, "key": key, "reconciled": True, **extra})
            return True
        with self.orch._locked(self.incident):
            self.orch.db.execute("update actions set status='VOID' where key=?", (full,))
            self.orch._append(self.incident, {"type": "ACTION_VOID", "kind": kind, "key": key, **extra})
        return False

    async def has_happened(self, key: str, kind: str, check: Callable[[], Awaitable[object | None]]) -> bool:
        """For an action that a person refused: was it carried out before the refusal? Never runs it."""
        state = self.action_state(key)
        if state == "DONE":
            return True
        if state is None:
            if not self.orch.is_restored(self.incident) or await check() is None:
                return False
            with self.orch._locked(self.incident):  # done after the checkpoint this ledger came from
                self.orch.db.execute("insert into actions values (?,?,?,?,?)", (f"{self.incident}:{key}", self.incident, kind, "PENDING", None))
        return state != "VOID" and await self.reconcile(key, kind, check, revoked=True)

    def action_state(self, key: str) -> str | None:
        row = self.orch.db.execute("select status from actions where key=?", (f"{self.incident}:{key}",)).fetchone()
        return row[0] if row else None

    def decisions(self) -> dict[str, dict]:
        return self.orch.decisions(self.incident)

    def approved(self) -> dict[str, dict]:
        return {i: d for i, d in self.decisions().items() if d["decision"] == "APPROVE"}


Handler = Callable[[Context], Awaitable[dict]]
CLOSED = ("CLOSED", "CLOSED_PARTIAL")


@dataclass
class Orchestrator:
    path: str | Path  # a SQLite file or a postgresql:// URL
    handlers: dict[str, Handler]
    approvers: frozenset[str] = frozenset()
    retries: int = 3
    timeout_s: float = 600.0
    backoff_s: float = 2.0
    recovery: Callable[[dict, dict], dict] | None = None  # (results, decisions) -> {"outcome", "open"}, at closure
    db: Store = field(init=False)

    def __post_init__(self) -> None:
        self.db = open_store(self.path)
        if self.recovery:  # incidents closed by older code get the outcome the current rule gives
            for (incident,) in self.db.execute("select id from incidents where status='CLOSED'").fetchall():
                self._close(incident)

    @contextmanager
    def _locked(self, incident: str) -> Iterator[None]:
        """A transaction that holds the incident's row: approvals, action claims and audit entries happen one at a time."""
        with self.db:
            if self.db.execute(f"select 1 from incidents where id=?{self.db.for_update}", (incident,)).fetchone() is None:
                raise KeyError(incident)
            yield

    # ---- incidents -------------------------------------------------------------------------------------------
    def open_incident(self, incident: str, spec: dict) -> None:
        with self.db:
            self.db.execute("insert into incidents values (?,?,?,?)", (incident, time.time(), json.dumps(spec), "OPEN"))
            self.db.executemany("insert into steps (incident, stage, status) values (?,?,?)",
                                [(incident, s, "PENDING") for s in STAGES if s in self.handlers and (s not in OPTIONAL or spec.get(OPTIONAL[s]))])
        self.log(incident, {"type": "INCIDENT_OPENED", "spec_sha256": sha256(json.dumps(spec, sort_keys=True).encode())})

    def status(self, incident: str) -> dict:
        inc = self.db.execute("select status, spec from incidents where id=?", (incident,)).fetchone()
        if inc is None:
            raise KeyError(incident)
        steps = self.db.execute("select stage, status, attempts, error from steps where incident=?",
                                (incident,)).fetchall()
        order = {s: i for i, s in enumerate(STAGES)}
        return {"id": incident, "status": inc[0],
                "steps": sorted(({"stage": s, "status": st, "attempts": a, "error": e} for s, st, a, e in steps),
                                key=lambda r: order[r["stage"]]),
                "recovery": self._recovery(incident) if inc[0] in CLOSED else None,
                "audit_head": self.head(incident)}

    def result(self, incident: str, stage: str) -> dict | None:
        row = self.db.execute("select result from steps where incident=? and stage=?", (incident, stage)).fetchone()
        return json.loads(row[0]) if row and row[0] else None

    # ---- approvals -------------------------------------------------------------------------------------------
    def decisions(self, incident: str) -> dict[str, dict]:
        rows = self.db.execute("select item, approver, decision, mode from approvals where incident=?",
                               (incident,)).fetchall()
        return {i: {"approver": a, "decision": d, "mode": m} for i, a, d, m in rows}

    def approve(self, incident: str, items: list[str], approver: str, decision: str = "APPROVE",
                authenticated: bool = False) -> dict:
        """Record a decision; returns {"stored": [...], "ignored": [...]} (ignored = an earlier decision prevails).
        authenticated: the caller checked the approver's token. Anything else is recorded as simulated."""
        if approver not in self.approvers:
            self.log(incident, {"type": "APPROVAL_REJECTED", "approver": approver, "items": items})
            raise Unauthorized(f"{approver!r} is not a configured approver")
        if decision not in ("APPROVE", "REJECT", "DEFER"):  # DEFER: decide later; the item stays undecided
            raise ValueError(decision)
        mode = "authenticated" if authenticated and not approver.lower().startswith("simulated") else "simulated"
        with self._locked(incident):
            stored = []
            for item in items:
                cur = self.db.execute(
                    "insert into approvals (incident, item, approver, decision, at, mode) values (?,?,?,?,?,?) "
                    "on conflict(incident, item) do update set approver=excluded.approver, "
                    "decision=excluded.decision, at=excluded.at, mode=excluded.mode where case "
                    # a person's decision replaces a simulated one, never the reverse
                    "when approvals.mode='simulated' and excluded.mode='authenticated' then true "
                    "when approvals.mode='authenticated' and excluded.mode='simulated' then false "
                    # unknown mode (older database): a person may confirm it
                    "when approvals.mode is null and excluded.mode='authenticated' "
                    "and approvals.decision=excluded.decision then true "
                    # otherwise REJECT is final; APPROVE stands unless REJECTed
                    "else (excluded.decision='REJECT' and approvals.decision!='REJECT') "
                    "or approvals.decision='DEFER' end",
                    (incident, item, approver, decision, time.time(), mode))
                if cur.rowcount:
                    stored.append(item)
            state = dict(self.db.execute("select key, status from actions where incident=?", (incident,)).fetchall())

            def action_state(item: str) -> set[str]:  # approval item -> state of the action it authorises
                keys = ([f"purge:{item[len('review:'):]}"] if item.startswith("review:")
                        else [item] if item.startswith("promote:")
                        else ["publish"] if item.startswith("publish:")
                        else [item.rpartition(":")[0]] if item.startswith("rewrite:")  # rewrite:<memory id>:<hash of the text>
                        else [f"release:{item}", f"escalate:{item}"])
                return {state[f"{incident}:{k}"] for k in keys if f"{incident}:{k}" in state}

            def executed(item: str) -> bool:
                return "DONE" in action_state(item)
            out = {"stored": stored, "ignored": [i for i in items if i not in stored],
                   # a REJECT after the authorised action ran cannot undo it: say so instead of implying it did
                   "after_execution": [i for i in stored if decision == "REJECT" and executed(i)],
                   "indeterminate": [i for i in stored if decision == "REJECT" and not executed(i)
                                     and "PENDING" in action_state(i)]}
            self._append(incident, {"type": "APPROVAL", "approver": approver, "decision": decision, "mode": mode,
                                    **{"items" if k == "stored" else k: v for k, v in out.items()}})
            if self.status(incident)["status"] in CLOSED:
                self._settle(incident)  # a later decision can settle, or reopen, what was left
        return out

    # ---- running ---------------------------------------------------------------------------------------------
    def next_stage(self, incident: str) -> str | None:
        rows = dict(self.db.execute("select stage, status from steps where incident=?", (incident,)).fetchall())
        return next((s for s in STAGES if s in rows and rows[s] != "DONE"), None)

    async def advance(self, incident: str) -> dict:
        """Run the next unfinished stage. Returns {stage, status}; never raises for handler failures.
        BUSY: another process is running this incident."""
        if not self.db.try_lock(incident):
            return {"stage": self.next_stage(incident), "status": "BUSY"}
        try:
            return await self._advance(incident)
        finally:
            self.db.unlock(incident)

    async def _advance(self, incident: str) -> dict:
        stage = self.next_stage(incident)
        if stage is None:
            return {"stage": None, "status": self._close(incident)}
        spec = json.loads(self.db.execute("select spec from incidents where id=?", (incident,)).fetchone()[0])
        done = {s: self.result(incident, s) for s in STAGES if self.result(incident, s) is not None}
        ctx = Context(self, incident, spec, done)
        for _ in range(self.retries):
            self._step(incident, stage, "RUNNING", attempts=True)
            try:
                result = await asyncio.wait_for(self.handlers[stage](ctx), self.timeout_s)
            except WaitingForHuman as e:
                self._step(incident, stage, "WAITING", error=str(e))
                self._set_incident(incident, "WAITING")
                return {"stage": stage, "status": "WAITING", "reason": str(e)}
            except BudgetExhausted as e:
                self._step(incident, stage, "PAUSED", error=str(e))
                self._set_incident(incident, "PAUSED")
                return {"stage": stage, "status": "PAUSED", "reason": str(e)}
            except (Transient, asyncio.TimeoutError) as e:
                self._step(incident, stage, "RETRYING", error=type(e).__name__ + ": " + str(e)[:200])
                await asyncio.sleep(self.backoff_s)
                continue
            except Exception as e:  # deterministic failure: stop, keep the incident resumable
                return self._fail(incident, stage, e)
            try:
                self._commit(incident, stage, done, result)
            except Exception as e:  # rolled back as a whole: nothing of this stage is recorded as done
                return self._fail(incident, stage, e)
            return {"stage": stage, "status": "DONE"}
        self._step(incident, stage, "FAILED")
        self._set_incident(incident, "FAILED")
        return {"stage": stage, "status": "FAILED", "reason": f"{self.retries} transient failures"}

    def _commit(self, incident: str, stage: str, done: dict, result: dict) -> None:
        """The stage result, its certificate and the validity periods it changes: all or none."""
        with self._locked(incident):
            self.db.execute("update steps set status='DONE', result=?, error=null where incident=? and stage=?",
                            (json.dumps(result), incident, stage))
            self.db.execute("update incidents set status='OPEN' where id=?", (incident,))
            self._append(incident, {"type": "STAGE_DONE", "stage": stage,
                                    "result_sha256": sha256(json.dumps(result, sort_keys=True).encode())})
            validity.record(self.db, incident, stage, {**done, stage: result}, datetime.now(UTC))

    def _fail(self, incident: str, stage: str, error: Exception) -> dict:
        self._step(incident, stage, "FAILED", error=type(error).__name__ + ": " + str(error)[:200])
        self._set_incident(incident, "FAILED")
        return {"stage": stage, "status": "FAILED", "reason": str(error)[:200]}

    async def run(self, incident: str, max_stages: int = len(STAGES)) -> dict:
        """Advance until closed, waiting, paused or failed."""
        last: dict = {}
        for _ in range(max_stages):
            last = await self.advance(incident)
            if last["status"] != "DONE":
                break
        return last

    # ---- closure ---------------------------------------------------------------------------------------------
    def _recovery(self, incident: str) -> dict | None:
        results = {s: r for s in STAGES if (r := self.result(incident, s)) is not None}
        return self.recovery(results, self.decisions(incident)) if self.recovery else None

    def _close(self, incident: str) -> str:
        with self._locked(incident):
            return self._settle(incident)

    def _settle(self, incident: str) -> str:
        """All stages ran. CLOSED only if nothing is open; otherwise CLOSED_PARTIAL. Every change is audited.
        Runs inside the caller's transaction."""
        state = self._recovery(incident)
        status = "CLOSED_PARTIAL" if state and state["outcome"] != "RECOVERED" else "CLOSED"
        before = self.db.execute("select status from incidents where id=?", (incident,)).fetchone()[0]
        if status != before:
            self.db.execute("update incidents set status=? where id=?", (status, incident))
            self._append(incident, {"type": "INCIDENT_CLOSED", "status": status, **(state or {})})
        return status

    # ---- bookkeeping -----------------------------------------------------------------------------------------
    def _step(self, incident: str, stage: str, status: str, error: str | None = None, attempts: bool = False) -> None:
        with self.db:
            self.db.execute(f"update steps set status=?, error=?{', attempts=attempts+1' if attempts else ''} "
                            "where incident=? and stage=?", (status, error, incident, stage))

    def _set_incident(self, incident: str, status: str) -> None:
        with self.db:
            self.db.execute("update incidents set status=? where id=?", (status, incident))

    def log(self, incident: str, event: dict) -> str:
        with self._locked(incident):
            return self._append(incident, event)

    def _append(self, incident: str, event: dict) -> str:  # ponytail: reloads the chain per event; fine per incident
        """Append a certificate inside the caller's transaction."""
        chain = AuditLog()
        chain.certs = [r[0] for r in self.db.execute("select cert from audit where incident=? order by seq",
                                                      (incident,))]
        head = chain.append({**event, "at": round(time.time(), 3)})
        self.db.execute("insert into audit values (?,?,?)", (incident, len(chain.certs) - 1, chain.certs[-1]))
        return head

    def is_restored(self, incident: str) -> bool:
        return any(json.loads(c)["event"].get("type") == "RESTORED" for c in self.chain(incident))

    def head(self, incident: str) -> str | None:
        row = self.db.execute("select cert from audit where incident=? order by seq desc limit 1",
                              (incident,)).fetchone()
        return sha256(row[0]) if row else None

    def chain(self, incident: str) -> list[bytes]:
        return [r[0] for r in self.db.execute("select cert from audit where incident=? order by seq", (incident,))]
