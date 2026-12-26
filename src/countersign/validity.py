"""What shared memory said, and when: validity periods keyed by Meko memory and document ids.

Meko keeps only the current text of a memory. When a recall removes or rewrites one, its earlier text is closed here
(valid_to) and never deleted, so "what did the agent know when it decided?" stays answerable. Rows are written in the same
transaction as the stage result they come from.

A recall first sees a note when it hunts, which can be after someone edited it. So each decision also keeps the text its
own trace says it was shown; where that is not the text on record here, `matches_ledger` is False.
"""

from datetime import UTC, datetime
from itertools import zip_longest

from countersign.audit import sha256
from countersign.store import Store

ENDED = {"CORRECT": "CORRECTED", "REPLACE": "SUPERSEDED"}

EVIDENCE_SQL = """
select e.agent, e.case_id, e.verdict, e.decided_at, e.meko_id, e.shown, was.content, was.valid_from, was.valid_to, was.end_reason,
       now.content, correction.meko_id
from decision_evidence e
left join memory_validity was on was.meko_id = e.meko_id
  and (was.valid_from is null or was.valid_from <= coalesce(e.decided_at, e.recorded_at))
  and (was.valid_to is null or was.valid_to > coalesce(e.decided_at, e.recorded_at))
left join memory_validity now on now.meko_id = e.meko_id and now.valid_to is null
left join memory_validity correction on correction.kind = 'document' and correction.opened_by = was.closed_by
  and correction.valid_to is null
where e.incident = ? and exists (select 1 from memory_validity known where known.meko_id = e.meko_id)
order by e.case_id, e.agent, e.meko_id
"""
EVIDENCE_FIELDS = ("agent", "case", "verdict", "decided_at", "meko_id", "shown_per_trace", "on_record", "valid_from", "valid_to",
                   "end_reason", "says_now", "correction_document")
AS_OF_SQL = """
select meko_id, version, kind, content, valid_from, valid_to from memory_validity
where (valid_from is null or valid_from <= ?) and (valid_to is null or valid_to > ?)
order by kind, meko_id
"""
AS_OF_FIELDS = ("meko_id", "version", "kind", "content", "valid_from", "valid_to")


def utc(moment: str | datetime | None) -> str | None:
    """One text form for every timestamp, so that SQLite can compare them as text."""
    if moment is None:
        return None
    parsed = moment if isinstance(moment, datetime) else datetime.fromisoformat(moment)
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).astimezone(UTC).isoformat(timespec="microseconds")


def past(moment: str | None) -> str | None:
    """A date something stopped being true. One in the future is a typing error that would clear every case."""
    at = utc(moment)
    if at and at > utc(datetime.now(UTC)):
        raise ValueError(f"{moment} is in the future")
    return at


def close(db: Store, meko_id: str, at: str, by: str, reason: str) -> None:
    db.execute("update memory_validity set valid_to=?, closed_by=?, end_reason=? where meko_id=? and valid_to is null",
               (at, by, reason, meko_id))


def put(db: Store, meko_id: str, text: str, since: str | None, by: str, kind: str = "memory",
        ended: str = "CHANGED") -> None:
    """Record that this id now carries this text. Unchanged text adds nothing; new text ends the version before it."""
    digest = sha256(text.encode())
    last = db.execute("select version, content_sha256, valid_to from memory_validity where meko_id=? "
                      "order by version desc limit 1", (meko_id,)).fetchone()
    if last and last[2] is None:
        if last[1] == digest:
            return
        close(db, meko_id, since, by, ended)
    db.execute("insert into memory_validity (meko_id, version, kind, content, content_sha256, valid_from, opened_by) "
               "values (?,?,?,?,?,?,?)", (meko_id, last[0] + 1 if last else 1, kind, text, digest, since, by))


def _sources(decision: dict) -> list[tuple[str, str | None]]:
    """(id, text shown) of everything a decision read. A trace names the published documents without their text."""
    memories = zip_longest(decision["memory_ids"], decision.get("memories") or [])
    return [*memories, *((document, None) for document in decision.get("knowledge_ids") or [])]


def _relied_on(db: Store, incident: str, now: str, decisions: list[dict]) -> None:
    """One row for each source of each decision. A document found in several pieces is one source."""
    db.executemany("insert into decision_evidence (incident, agent, case_id, verdict, decided_at, recorded_at, "
                   "meko_id, shown) values (?,?,?,?,?,?,?,?) on conflict do nothing",
                   [(incident, d["agent"], str(d["case"]), d["verdict"], utc(d.get("at")), now, meko_id, shown)
                    for d in decisions for meko_id, shown in _sources(d)])


def record(db: Store, incident: str, stage: str, results: dict, at: datetime) -> None:
    """Project one finished stage into the ledger. Runs inside the caller's transaction."""
    now, result = utc(at), results[stage]
    if stage == "hunt":
        for meko_id, note in result.get("notes", {}).items():
            known = db.execute("select 1 from memory_validity where meko_id=?", (meko_id,)).fetchone()
            since = utc(note.get("updated_at") or note.get("created_at"))
            put(db, meko_id, note["text"], now if known or (since and since > now) else since, incident)
    elif stage == "impact":
        _relied_on(db, incident, now, result.get("decisions", []))
    elif stage in ("baseline", "transfer") and (results.get("baseline") or {}).get("decisions"):
        # fresh agents that read instruction files: what each one was shown before and after the repair
        _relied_on(db, incident, now, [{**d, "case": f"{d['case']} ({stage})"} for d in result.get("decisions", [])])
    elif stage == "contain":
        for meko_id in result.get("purged_ids", []):
            close(db, meko_id, now, incident, "REMOVED")
        for change in result.get("rewritten", []):
            put(db, change["memory_id"], change["after"], now, incident, ended=ENDED[change["action"]])
    elif stage == "publish" and (document := (result.get("document") or {}).get("document_id")):
        verified = results.get("verify") or {}
        put(db, document, verified.get("notice") or results["correct"]["notice"], now, incident, kind="document")


def _rows(cursor, fields: tuple[str, ...]) -> list[dict]:
    times = {"decided_at", "valid_from", "valid_to"}
    return [{f: utc(v) if f in times else v for f, v in zip(fields, row, strict=True)} for row in cursor.fetchall()]


def evidence(db: Store, incident: str) -> list[dict]:
    """Every past decision with, for each memory it read: the ledger's text for that moment (on_record), the text the
    agent's trace claims (shown_per_trace), whether they match, what it says now, and the correction."""
    rows = _rows(db.execute(EVIDENCE_SQL, (incident,)), EVIDENCE_FIELDS)
    for row in rows:
        shown = row["shown_per_trace"]
        row["matches_ledger"] = None if shown is None else shown == row["on_record"]
    return rows


def as_of(db: Store, moment: str | datetime) -> list[dict]:
    """The memories and documents in force at one moment."""
    at = utc(moment)
    return _rows(db.execute(AS_OF_SQL, (at, at)), AS_OF_FIELDS)
