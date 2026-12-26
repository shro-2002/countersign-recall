"""Countersign Recall live application: a local server that runs the recovery lifecycle on Meko.

Console (/): dashboard/app.html, the recorded Cloud runs plus live incidents. "Report an incident" starts an investigation that
runs in the background, stops only where a person must decide, shows one recovery plan and writes a readable report.
Which agents and memory it covers comes from the settings file in COUNTERSIGN_WORKSPACE (workspace.example.json).
Operator page (/operate): the same stages by hand, for an incident written as JSON.
REPLAY (/replay): the recorded local Recovery v2 dashboard; nothing runs.
Credentials stay server-side (environment); the browser never sees Anthropic or Meko keys. Opening and running
incidents needs COUNTERSIGN_OPERATOR_TOKEN (sent as the X-Countersign-Operator header); approvals need an approver
token: COUNTERSIGN_APPROVERS="name:token,name2:token2". Requests with a foreign Host or Origin are refused
(DNS-rebinding and cross-site request protection), and POST bodies must be JSON.
State is a SQLite file, or PostgreSQL / YugabyteDB when COUNTERSIGN_DATABASE_URL is set (docker-compose.yml).
Usage: MEKO_TARGET=cloud uv run python -m countersign.app [--port 8765]
"""

import asyncio
import hmac
import json
import logging
import os
import secrets
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from countersign import validity
from countersign.orchestrator import Orchestrator, Unauthorized
from countersign.recall_stages import EVALUATED_PIPELINE, EVALUATED_STAGE_TIMEOUT_S, SECOND_MODEL, Stages
from countersign.recovery import SIGN_OFFS, left_in_place, recovery_state
from countersign.report import recovery_report
from countersign.workflow import incident_spec, load_workspace, plan

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(os.environ.get("COUNTERSIGN_STATE", ROOT / "state" / "incidents.db"))
LOG = logging.getLogger("countersign")
MAX_BODY = 256_000
MAX_ITEMS = 500
DECISIONS = ("APPROVE", "REJECT", "DEFER")
# Claude models are priced in scripts/judges.py and capped; the NVIDIA model is a free trial endpoint (no spend).
ALLOWED_MODELS = frozenset({"claude-sonnet-5-6", "claude-opus-5-6", SECOND_MODEL})


def approver_tokens() -> dict[str, str]:
    pairs = [p.split(":", 1) for p in os.environ.get("COUNTERSIGN_APPROVERS", "").split(",") if ":" in p]
    return {name.strip(): token.strip() for name, token in pairs if name.strip() and len(token.strip()) >= 16}


def _spend_file() -> Path:
    return STATE.with_name("claude-spend.json")


def build_orchestrator() -> Orchestrator:
    """Live wiring: Meko client + models + the stage settings that produced the published evaluation.
    The Meko client and the models are imported lazily so tests can stub them."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import judges  # the $10 checkpoint and the $15 cap live there

    from countersign.meko import connect

    stages = Stages(connect, lambda model, prompt, tokens: judges.judge(model, prompt, max_tokens=tokens, effort="low"),
                    **EVALUATED_PIPELINE)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    judges.LEDGER, judges.USAGE = _spend_file(), STATE.with_name("hosted-usage.json")  # this installation's own, not the recorded experiments'
    return Orchestrator(os.environ.get("COUNTERSIGN_DATABASE_URL") or STATE, stages.handlers(), approvers=frozenset(approver_tokens()),
                        timeout_s=EVALUATED_STAGE_TIMEOUT_S, recovery=recovery_state)


class Ignored(Exception):
    """The request was valid but an earlier decision prevails (HTTP 409)."""


class Busy(Exception):
    """Another investigation is running (HTTP 409)."""


class App:
    def __init__(self, orch: Orchestrator, workspace: dict | None = None) -> None:
        self.orch, self.lock = orch, threading.Lock()  # one request at a time over the one connection
        self.workspace = workspace  # agents, datapack and scope for incidents reported in the console
        self.worker = replace(orch)  # a second connection for background stages, so pages stay readable meanwhile
        self.work, self.running = threading.Lock(), None  # ponytail: one investigation at a time; a queue if several are needed

    def health(self) -> dict:
        spent = None
        ledger = _spend_file()
        if ledger.exists():
            spent = json.loads(ledger.read_text()).get("spent_usd")
        return {"ok": True, "mode": "live", "meko_target": os.environ.get("MEKO_TARGET", "local"),
                "database": self.orch.db.engine, "is_recorded": bool((self.workspace or {}).get("recorded")), "claude_spent_usd": spent, "approvers_configured": len(self.orch.approvers)}

    def settings(self) -> dict:
        """What the report form shows: who and what is in scope. Ids of datapacks and models' keys stay on the server."""
        w = self.workspace or {}
        return {"is_ready": bool(w), "is_recorded": bool(w.get("recorded")), "is_reconstructed": w.get("recorded") == "reconstructed", "agents": [a["role"] for a in w.get("agents", [])],
                "scope": w.get("scope_agent_prefixes", []), "report": w.get("report")}

    def incidents(self) -> list[dict]:
        with self.lock:
            return self._incidents()

    def _incidents(self) -> list[dict]:
        rows = self.orch.db.execute("select id, status, created from incidents order by created desc").fetchall()
        return [{"id": i, "status": s, "created": c} for i, s, c in rows]

    def detail(self, incident: str) -> dict:
        with self.lock:
            return self._detail(incident)

    def _detail(self, incident: str) -> dict:
        running = self.running == incident  # read first: if the run ends meanwhile, the page asks once more
        st = self.orch.status(incident)
        st["results"] = {s["stage"]: self.orch.result(incident, s["stage"]) for s in st["steps"]}
        rows = self.orch.db.execute("select result from actions where incident=? and kind='REVIEW_RECOMMENDATION' "
                                    "and status='DONE'", (incident,)).fetchall()
        done = {k.split(":", 1)[1] for (k,) in self.orch.db.execute(
            "select key from actions where incident=? and status='DONE'", (incident,))}
        st["decisions"] = {i: {**d, "executed": (f"purge:{i[7:]}" in done) if i.startswith("review:")
                               else bool({f"release:{i}", f"escalate:{i}"} & done)}  # the authorised action already ran
                           for i, d in self.orch.decisions(incident).items()}
        decided = {i for i, v in st["decisions"].items() if v["decision"] in ("APPROVE", "REJECT")}  # DEFER = open
        st["review"] = [{**json.loads(r), "decided": f"review:{json.loads(r)['memory_id']}" in decided} for (r,) in rows]
        st["running"] = running
        spec = self._spec(incident)
        if spec.get("reported"):  # opened from the console's form
            readers = self.orch.db.execute("select result from actions where key=? and status='DONE'",
                                           (f"{incident}:mention-readers",)).fetchone()
            st["plan"] = plan(st, spec, json.loads(readers[0]) if readers else {})
        return st

    def _spec(self, incident: str) -> dict:
        return json.loads(self.orch.db.execute("select spec from incidents where id=?", (incident,)).fetchone()[0])

    def report(self, incident: str) -> str:
        with self.lock:
            steps = self.orch.status(incident)["steps"]
            results = {s["stage"]: r for s in steps if (r := self.orch.result(incident, s["stage"])) is not None}
            return recovery_report(incident, self._spec(incident), results, self.orch.decisions(incident), self.orch.chain(incident))

    def evidence(self, incident: str) -> list[dict]:
        """What each past decision was shown, what it said then, what it says now, and the correction."""
        with self.lock:
            self.orch.status(incident)  # KeyError for an unknown incident
            return validity.evidence(self.orch.db, incident)

    def _approvable(self, incident: str) -> set[str]:
        queue = (self.orch.result(incident, "queue") or {}).get("queue", [])
        items = {q["id"] for q in queue if q.get("action") != "CONFIRM"}
        rows = self.orch.db.execute("select result from actions where incident=? and kind='REVIEW_RECOMMENDATION' "
                                    "and status='DONE'", (incident,)).fetchall()
        results = {s: self.orch.result(incident, s) or {} for s in ("hunt", "impact", "contain", "queue", "recurrence")}
        items |= {f"review:{m}" for m in left_in_place(results)}
        items |= {item for item, (stage, key) in SIGN_OFFS.items() if results[stage].get(key)}
        impact = next((s["status"] for s in self.orch.status(incident)["steps"] if s["stage"] == "impact"), None)
        mentions = {f"review:{m}" for m in results["hunt"].get("mentions", [])}
        # a kept note the reader finds wrong can still be removed with this recall; later, an approval can only be withdrawn
        items |= mentions if impact == "WAITING" else mentions & {i for i, d in self.orch.decisions(incident).items() if d["decision"] == "APPROVE"}
        return items | {f"review:{json.loads(r)['memory_id']}" for (r,) in rows}

    def open(self, body: dict) -> dict:
        incident, spec = str(body["id"]), body["spec"]
        bad = [a.get("model") for a in spec.get("agents", []) if a.get("model") not in ALLOWED_MODELS]
        if bad:
            raise ValueError(f"models not allowed: {bad}; allowed: {sorted(ALLOWED_MODELS)}")
        if not incident.replace("-", "").isalnum() or len(incident) > 40:
            raise ValueError("incident id: letters, digits and hyphens only")
        with self.lock:
            self.orch.open_incident(incident, spec)
        return {"id": incident}

    def advance(self, incident: str) -> dict:
        """Run stages and answer when they stop (the operator page). Pages wait meanwhile; `start` is the one that does not."""
        if not self.work.acquire(blocking=False):
            raise Busy(f"{self.running or 'another investigation'} is running")
        try:
            with self.lock:
                return asyncio.run(self.orch.run(incident))
        finally:
            self.work.release()

    def investigate(self, report: dict) -> dict:
        """One report starts everything: check it, open the incident, and run until a person is needed."""
        if self.workspace is None:
            raise ValueError("no workspace settings: start the server with COUNTERSIGN_WORKSPACE (see docs/deployment.md)")
        spec = incident_spec(report, self.workspace)
        incident = f"INC-{spec['claim']['id']}-{secrets.token_hex(3)}"
        self.open({"id": incident, "spec": spec})
        return self.start(incident)

    def start(self, incident: str) -> dict:
        """Start, or resume after a crash or an error, in the background. Finished stages and actions are not repeated."""
        with self.lock:
            self.orch.status(incident)  # KeyError for an unknown incident
        if not self.work.acquire(blocking=False):
            raise Busy(f"{self.running or 'another investigation'} is running: try again when it has finished")
        self.running = incident
        threading.Thread(target=self._work, args=(incident,), daemon=True).start()
        return {"id": incident, "running": True}

    def _work(self, incident: str) -> None:
        try:
            asyncio.run(self.worker.run(incident))
        except Exception:  # the ledger still holds every finished stage: the page offers to resume
            LOG.exception("investigation %s stopped", incident)
        finally:
            self.running = None
            self.work.release()

    def _check_credentials(self, incident: str, body: dict) -> str:
        name, token = str(body.get("approver", "")), str(body.get("token", ""))
        expected = approver_tokens().get(name)
        if expected is None or not hmac.compare_digest(expected.encode(), token.encode()):
            with self.lock:
                self.orch.log(incident, {"type": "APPROVAL_REJECTED", "approver": name, "reason": "bad credentials"})
            raise Unauthorized("approver name or token not accepted")
        return name

    def _check_items(self, incident: str, name: str, items: list[str], decision: str) -> None:
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {', '.join(DECISIONS)}")
        if decision == "REJECT" and set(items) & set(SIGN_OFFS):
            raise ValueError("a reading list can be signed off or left open, not rejected")
        unknown = sorted(set(items) - self._approvable(incident))
        if unknown:  # only items this incident's own queue or review list currently asks a person about
            self.orch.log(incident, {"type": "APPROVAL_REFUSED", "approver": name, "unknown_items": unknown[:20]})
            raise ValueError(f"not awaiting a decision in {incident}: {unknown[:5]}")

    def decide(self, incident: str, body: dict) -> dict:
        """One submission of a recovery plan: an individual decision for each item. All are checked before any is stored.
        When nothing the investigation waits for is left undecided, it continues by itself."""
        name, decisions = self._check_credentials(incident, body), body.get("decisions")
        if not isinstance(decisions, dict) or not 0 < len(decisions) <= MAX_ITEMS:
            raise ValueError(f"decisions: 1 to {MAX_ITEMS} items, each with its own decision")
        groups = {d: [i for i, x in decisions.items() if x == d] for d in sorted({str(x) for x in decisions.values()})}
        out: dict[str, list] = {}
        with self.lock:
            for decision, items in groups.items():
                self._check_items(incident, name, items, decision)
            for decision, items in groups.items():
                for key, found in self.orch.approve(incident, items, name, decision, authenticated=True).items():
                    out.setdefault(key, []).extend(found)
            detail = self._detail(incident)
        at_a_stop = any(s["status"] == "WAITING" for s in detail["steps"])
        is_ready = at_a_stop and not detail["running"] and not (detail.get("plan") or {"needed": True})["needed"]
        if is_ready:
            try:
                self.start(incident)
            except Busy:  # the decisions are stored; the page offers to continue later
                is_ready = False
        return {"approver": name, **out, "continued": is_ready}

    def approve(self, incident: str, body: dict) -> dict:
        name = self._check_credentials(incident, body)
        items, decision = [str(i) for i in body.get("items", [])][:MAX_ITEMS], str(body.get("decision", "APPROVE"))
        with self.lock:
            self._check_items(incident, name, items, decision)
            out = self.orch.approve(incident, items, name, decision, authenticated=True)
        if out["ignored"] and not out["stored"]:  # nothing recorded: an earlier decision prevails for every item
            raise Ignored(f"earlier decision prevails for: {out['ignored'][:5]}")
        return {"approver": name, **out}  # partial batches: 200 with both lists; late REJECTs flagged


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # stalled clients cannot hold a worker forever
        def _send(self, code: int, payload: object, ctype: str = "application/json", filename: str = "") -> None:
            data = payload if isinstance(payload, bytes) else json.dumps(payload, default=str).encode()
            self.send_response(code)
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                                        "style-src 'self' 'unsafe-inline'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _drain(self) -> None:
            # Read the (bounded) request body before any response, even a refusal: closing a socket with unread
            # bytes makes the kernel send a TCP reset that can reach the client before the response does.
            try:
                n = int(self.headers.get("Content-Length", 0))
            except ValueError:
                n = -1
            self._raw = self.rfile.read(n) if 0 < n <= MAX_BODY else b""
            self._oversize = n < 0 or n > MAX_BODY

        def _body(self) -> dict:
            if self._oversize:
                raise ValueError("request too large")
            return json.loads(self._raw or b"{}")

        def _guard(self, method: str) -> str | None:
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host", "").lower() not in hosts:
                return "forbidden_host"
            if method == "POST":
                origin = self.headers.get("Origin")
                if origin is not None and origin not in {f"http://{h}" for h in hosts}:
                    return "forbidden_origin"
                if self.headers.get_content_type() != "application/json":
                    return "json_required"
            return None

        def _operator(self) -> None:
            expected = os.environ.get("COUNTERSIGN_OPERATOR_TOKEN", "")
            given = self.headers.get("X-Countersign-Operator", "")
            if len(expected) < 16 or not hmac.compare_digest(expected, given):
                raise Unauthorized("operator token required (COUNTERSIGN_OPERATOR_TOKEN)")

        def _route(self, method: str) -> None:
            parts = [p for p in self.path.split("?")[0].split("/") if p]
            self._drain()
            refused = self._guard(method)
            if refused:
                return self._send(403 if refused != "json_required" else 415, {"error": refused})
            try:
                if method == "GET" and parts == []:
                    return self._send(200, (ROOT / "dashboard" / "app.html").read_bytes(), "text/html; charset=utf-8")
                if method == "GET" and parts == ["operate"]:
                    return self._send(200, (ROOT / "dashboard" / "live.html").read_bytes(), "text/html; charset=utf-8")
                if method == "GET" and parts == ["replay"]:
                    return self._send(200, (ROOT / "dashboard" / "index.html").read_bytes(), "text/html; charset=utf-8")
                if method == "GET" and parts == ["health"]:
                    return self._send(200, app.health())
                if method == "GET" and parts == ["api", "workspace"]:
                    return self._send(200, app.settings())
                if method == "POST" and parts == ["api", "investigations"]:
                    self._operator()
                    return self._send(201, app.investigate(self._body()))
                if parts[:2] == ["api", "incidents"]:
                    if method == "GET" and len(parts) == 2:
                        return self._send(200, app.incidents())
                    if method == "POST" and len(parts) == 2:
                        self._operator()
                        return self._send(201, app.open(self._body()))
                    if method == "GET" and len(parts) == 3:
                        return self._send(200, app.detail(parts[2]))
                    if method == "GET" and len(parts) == 4 and parts[3] == "evidence":
                        return self._send(200, app.evidence(parts[2]))
                    if method == "GET" and len(parts) == 4 and parts[3] == "report":
                        return self._send(200, app.report(parts[2]).encode(), "text/markdown; charset=utf-8",
                                          f"recovery-report-{parts[2]}.md")  # an unknown id has already raised KeyError
                    if method == "POST" and len(parts) == 4 and parts[3] == "resume":
                        self._operator()
                        return self._send(202, app.start(parts[2]))
                    if method == "POST" and len(parts) == 4 and parts[3] == "decisions":
                        return self._send(200, app.decide(parts[2], self._body()))
                    if method == "POST" and len(parts) == 4 and parts[3] == "advance":
                        self._operator()
                        return self._send(200, app.advance(parts[2]))
                    if method == "POST" and len(parts) == 4 and parts[3] == "approve":
                        return self._send(200, app.approve(parts[2], self._body()))
                self._send(404, {"error": "not_found"})
            except Ignored as e:
                self._send(409, {"error": "earlier_decision_prevails", "detail": str(e)})
            except Busy as e:
                self._send(409, {"error": "busy", "detail": str(e)})
            except Unauthorized as e:
                self._send(403, {"error": "unauthorized", "detail": str(e)})
            except KeyError:
                self._send(404, {"error": "no_such_incident"})
            except (ValueError, json.JSONDecodeError) as e:
                self._send(400, {"error": "bad_request", "detail": str(e)[:200]})
            except Exception as e:  # never leak a trace to the browser; log it server-side
                LOG.exception("request failed")
                self._send(500, {"error": "internal", "type": type(e).__name__})

        def do_GET(self) -> None:
            self._route("GET")

        def do_POST(self) -> None:
            self._route("POST")

        def log_message(self, fmt: str, *args) -> None:
            LOG.info("%s %s", self.address_string(), fmt % args)
    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO, format='{"t":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}')
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    settings = os.environ.get("COUNTERSIGN_WORKSPACE")
    app = App(build_orchestrator(), load_workspace(settings) if settings else None)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    LOG.info("Countersign on http://127.0.0.1:%d (operator page /operate, replay /replay)", port)
    server.serve_forever()


if __name__ == "__main__":
    main()
