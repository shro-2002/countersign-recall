"""Rebuild a finished recall from Meko in a PostgreSQL database of YugabyteDB AMP, and answer one question from both.

Usage: MEKO_TARGET=cloud uv run python scripts/ledger_in_amp.py restore INCIDENT --datapack ID --compare ORIGINAL.db     writes runs/amp-restore.json
       MEKO_TARGET=cloud uv run python scripts/ledger_in_amp.py why INCIDENT --datapack ID                              the question; writes runs/amp-question.json

AMP is used here as a separate database (https://cloud.yugabyte.com). It is not the AMP inside a Meko datapack, which our account does not have.
COUNTERSIGN_AMP_URL: the address, kept outside the repository. COUNTERSIGN_AMP_PASSWORD: the password, if it is not in the address.
The server's certificate and name are always checked; COUNTERSIGN_AMP_CA names a certificate file if the system's do not know its issuer.
restore only reads Meko and needs COUNTERSIGN_CHECKPOINT_KEY. The database must not know the incident yet. No model is asked.
"""

import argparse
import asyncio
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from countersign import checkpoint, validity
from countersign.audit import Checkpoint, sha256, verify_chain
from countersign.cloud_recall import Workspace
from countersign.meko import connect
from countersign.orchestrator import Orchestrator

RUNS = Path(__file__).resolve().parents[1] / "runs"
LOCAL = ("127.0.0.1", "localhost")  # for the rehearsal
# One question over approvals, versions and answers. %(ids)s: the notes that Meko's own trace of the answer names.
WHY = """
with answer as (
  select agent, case_id, verdict, coalesce(decided_at, recorded_at) as at, meko_id, shown from decision_evidence
  where incident = %(incident)s and agent = %(agent)s and case_id = %(case)s and meko_id = any(%(ids)s)
)
select a.meko_id, was.version, left(was.content, 90) as said_then, a.shown = was.content as is_what_the_trace_shows, was.end_reason, left(now.content, 90) as says_now,
       p.approver, p.decision, p.mode, to_timestamp(p.at) as approved_at, notice.meko_id as correction
from answer a
join memory_validity was on was.meko_id = a.meko_id and (was.valid_from is null or was.valid_from <= a.at) and (was.valid_to is null or was.valid_to > a.at)
left join memory_validity now on now.meko_id = a.meko_id and now.valid_to is null and now.version > was.version
left join approvals p on p.incident = %(incident)s and p.item like 'rewrite:' || a.meko_id || ':%%'
left join memory_validity notice on notice.kind = 'document' and notice.opened_by = was.closed_by and notice.valid_to is null
order by was.end_reason nulls last, a.meko_id
"""


def address() -> str:
    """The address with the password put in and certificate checks switched on, whatever the copied address says."""
    given = conninfo_to_dict(os.environ["COUNTERSIGN_AMP_URL"])
    if password := os.environ.get("COUNTERSIGN_AMP_PASSWORD"):
        given["password"] = password
    if given.get("host") not in LOCAL:
        given |= {"sslmode": "verify-full", "sslrootcert": os.environ.get("COUNTERSIGN_AMP_CA", "system")}
    options = {k: v for k, v in given.items() if k not in ("user", "password", "host", "port", "dbname")}
    quote = psycopg.conninfo.make_conninfo  # only to refuse an address that libpq does not accept
    quote(**given)
    return url_of(given, options)


def url_of(given: dict, options: dict) -> str:
    from urllib.parse import quote, urlencode
    return (f"postgresql://{quote(given['user'], safe='')}:{quote(given.get('password', ''), safe='')}@{given['host']}:{given.get('port', 5432)}/"
            f"{quote(given.get('dbname', 'postgres'), safe='')}?{urlencode(options)}")


def server(url: str) -> dict:
    """Asked of the server itself, over a connection of its own."""
    with psycopg.connect(url, connect_timeout=15) as db:
        version, user, is_super = db.execute("select version(), current_user, usesuper from pg_user where usename = current_user").fetchone()
        tls = db.execute("select ssl, version, cipher from pg_stat_ssl where pid = pg_backend_pid()").fetchone()
        return {"version": version, "user_is_superuser": is_super, "tls": {"on": tls[0], "version": tls[1], "cipher": tls[2]} if tls else None,
                "certificate_checked": db.info.get_parameters().get("sslmode") == "verify-full", "user": user}


def known(url: str) -> list[str]:
    with psycopg.connect(url, connect_timeout=15) as db:
        return [i for (i,) in db.execute("select id from incidents")] if db.execute("select to_regclass('incidents')").fetchone()[0] else []


def compare(url: str, original: Orchestrator, incident: str) -> dict:
    """Independent of the restore: a new connection, plain SQL, and the ledger of the machine that ran the recall."""
    restored = Orchestrator(url, {})
    stages = [s["stage"] for s in original.status(incident)["steps"]]
    chain, before = restored.chain(incident), original.chain(incident)
    verify_chain(Checkpoint(sha256(bytes(chain[-1])), len(chain)), {sha256(bytes(c)): bytes(c) for c in chain}.get)
    rows = validity.evidence(restored.db, incident)
    with psycopg.connect(url, connect_timeout=15) as db:
        count = {t: db.execute(f"select count(*) from {t}").fetchone()[0] for t in ("steps", "actions", "approvals", "audit", "memory_validity", "decision_evidence")}
        try:  # the database itself has to refuse a change to its history
            with db.transaction():
                db.execute("update audit set cert = cert where incident = %s and seq = 0", (incident,))
            is_refused = False
        except psycopg.errors.RaiseException:
            is_refused = True
    return {"stages_identical": f"{sum(restored.result(incident, s) == original.result(incident, s) for s in stages)} of {len(stages)}",
            "approvals_identical": restored.decisions(incident) == original.decisions(incident), "approvals": len(restored.decisions(incident)),
            "audit_chain": {"entries": len(chain), "unbroken": True, "same_as_the_original_up_to_its_checkpoint": [bytes(c) for c in chain[:-1]] == [bytes(c) for c in before[:len(chain) - 1]]},
            "decision_evidence": {"rows": len(rows), "text_equals_what_was_shown": sum(r["matches_ledger"] is True for r in rows), "text_differs": sum(r["matches_ledger"] is False for r in rows)},
            "versions_ended": sum(r["end_reason"] is not None for r in validity._rows(restored.db.execute("select meko_id, end_reason from memory_validity"), ("meko_id", "end_reason"))),
            "rows": count, "database_refuses_a_change_to_the_audit_chain": is_refused}


async def from_meko(url: str, incident: str, datapack: str) -> dict:
    orch = Orchestrator(url, {})
    async with connect("amp-restore") as meko:
        return await checkpoint.restore(orch, incident, Workspace(meko, datapack), os.environ["COUNTERSIGN_CHECKPOINT_KEY"].encode())


async def answers(datapack: str, incident: str, agent: str) -> list[dict]:
    """The agent's own turns before the repair, read from Meko now."""
    async with connect("amp-question") as meko:
        ws = Workspace(meko, datapack)
        page = await ws.call("conversation_list", agent_id=agent, limit=50, offset=0)
        room = next(c["id"] for c in page["conversations"] if c.get("agent_id") == agent and c.get("title") == f"{incident} baseline")
        out = []
        for m in await ws.messages(agent, room):
            meta = m.get("metadata") or {}
            meta = json.loads(meta) if isinstance(meta, str) else meta
            out.append({"case": meta["case"], "answer": meta["decision"], "ids": meta["memory_ids"], "reason": (m.get("reasoning") or "")[:300], "conversation": room})
        return out


def why(url: str, incident: str, datapack: str) -> dict:
    """Why did this agent answer as it did? The answer, its reason and the ids come from Meko; what the notes said then and who changed them from AMP."""
    orch = Orchestrator(url, {})
    first = next(d for d in sorted(orch.result(incident, "baseline")["decisions"], key=lambda d: d["is_correct"]))
    told = next(a for a in asyncio.run(answers(datapack, incident, first["agent"])) if a["case"] == first["case"])
    with psycopg.connect(url, connect_timeout=15) as db:
        start = time.perf_counter()
        cursor = db.execute(WHY, {"incident": incident, "agent": first["agent"], "case": f"{first['case']} (baseline)", "ids": told["ids"]})
        rows = [dict(zip([c.name for c in cursor.description], map(lambda v: v.isoformat() if isinstance(v, datetime) else v, row), strict=True)) for row in cursor.fetchall()]
        took = round((time.perf_counter() - start) * 1000, 1)
    return {"question": "Why did this agent give this answer, what did its notes say at that moment, who changed them, and where is the correction?", "agent": first["agent"], "case": first["case"],
            "expected": first["expected"], "from_meko": told, "from_amp": rows, "query_ms": took, "sql": WHY.strip()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("restore", "why"))
    parser.add_argument("incident")
    parser.add_argument("--datapack", required=True)
    parser.add_argument("--compare", type=Path, help="the ledger of the machine that ran the recall; it is only read")
    parser.add_argument("--out", type=Path, default=RUNS)
    given, url = parser.parse_args(), address()
    if given.command == "why":
        result, name = why(url, given.incident, given.datapack), "amp-question.json"
    else:
        if given.incident in known(url):
            raise SystemExit(f"the database already holds {given.incident}: nothing was restored")
        was_empty, start = not known(url), time.perf_counter()
        restored = asyncio.run(from_meko(url, given.incident, given.datapack))
        took = round(time.perf_counter() - start, 1)
        seen = {k: v for k, v in server(url).items() if k != "user"}
        result = {"what": f"The finished recall {given.incident}, rebuilt from Meko Cloud in a PostgreSQL database of YugabyteDB AMP. A separate database, not the AMP inside a Meko datapack",
                  "at": datetime.now(UTC).isoformat(timespec="seconds"), "server": seen, "database_was_empty": was_empty, "seconds_with_schema": took, "restored": restored,
                  "compared_with_the_original": compare(url, Orchestrator(given.compare, {}), given.incident) if given.compare else None}
        name = "amp-restore.json"
    (given.out / name).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
