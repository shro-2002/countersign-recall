"""Where the orchestrator keeps its state: SQLite (default, no setup) or PostgreSQL / YugabyteDB YSQL.

Both speak the same small dialect: `?` placeholders, `with store:` for a transaction, `for_update` to lock a row,
`try_lock` to be the only process running an incident. Select PostgreSQL with COUNTERSIGN_DATABASE_URL. There the database
itself also refuses to rewrite the audit chain or the validity history (postgres.sql); in SQLite only the code does.
"""

import re
import sqlite3
import time
from collections.abc import Iterable, Sequence
from pathlib import Path

import psycopg

SQLITE_SCHEMA = """
create table if not exists incidents (id text primary key, created real, spec text, status text);
create table if not exists steps (incident text, stage text, status text, attempts integer default 0,
  result text, error text, primary key (incident, stage));
create table if not exists actions (key text primary key, incident text, kind text, status text, result text);
create table if not exists approvals (incident text, item text, approver text, decision text, at real, mode text,
  primary key (incident, item));
create table if not exists audit (incident text, seq integer, cert blob, primary key (incident, seq));
create table if not exists memory_validity (meko_id text, version integer, kind text, content text, content_sha256 text,
  valid_from text, valid_to text, opened_by text, closed_by text, end_reason text, primary key (meko_id, version));
create unique index if not exists memory_validity_one_open on memory_validity (meko_id) where valid_to is null;
create table if not exists decision_evidence (incident text, agent text, case_id text, verdict text, decided_at text,
  recorded_at text, meko_id text, shown text, primary key (incident, agent, case_id, meko_id));
"""
POSTGRES_SCHEMA = Path(__file__).with_name("postgres.sql")
STATEMENT_END = re.compile(r";\n(?=create |--|\n|\Z)")  # not the ones inside a function
# YugabyteDB: another client changed the catalog ("Try again"), or our view of it was out of date and the table exists already
CATALOG_CONFLICTS = (psycopg.errors.SerializationFailure, psycopg.errors.UniqueViolation)
SCHEMA_ATTEMPTS = 12  # each one gets further: what exists already is not created again


class Sqlite(sqlite3.Connection):
    engine, for_update = "SQLite", ""

    def __enter__(self) -> "Sqlite":
        """Take the write lock before reading: a decision made on one connection and an action claimed on another are
        ordered, as they are by the row lock on a database server."""
        if not self.in_transaction:
            self.execute("begin immediate")
        return self

    def prepare(self) -> None:
        self.executescript(SQLITE_SCHEMA)
        if "mode" not in {row[1] for row in self.execute("pragma table_info(approvals)")}:
            with self:  # stored before modes existed: stays null, so it never counts as a person's decision
                self.execute("alter table approvals add column mode text")
        if "shown" not in {row[1] for row in self.execute("pragma table_info(decision_evidence)")}:
            with self:
                self.execute("alter table decision_evidence add column shown text")

    def try_lock(self, name: str) -> bool:
        return True  # ponytail: one process per SQLite file (App.lock); several processes need PostgreSQL

    def unlock(self, name: str) -> None:
        return None


class Postgres:
    """One connection in autocommit mode; `with store:` opens a transaction, and nested ones become savepoints."""
    for_update = " for update"

    def __init__(self, url: str) -> None:
        self.conn = psycopg.connect(url, autocommit=True, connect_timeout=10)
        self._open: list = []
        version = self.conn.execute("select version()").fetchone()[0]
        self.engine = "YugabyteDB YSQL" if "-YB-" in version else "PostgreSQL"
        if self.engine != "PostgreSQL":  # else a lock conflict surfaces as an error in the middle of an approval
            level = self.conn.execute("show yb_effective_transaction_isolation_level").fetchone()[0]
            if level != "read committed":
                raise RuntimeError(f"YugabyteDB runs at {level!r}: start it with yb_enable_read_committed_isolation=true")

    def prepare(self) -> None:
        for attempt in range(SCHEMA_ATTEMPTS):
            try:
                return self._create_schema()
            except CATALOG_CONFLICTS:
                if attempt == SCHEMA_ATTEMPTS - 1:
                    raise
                time.sleep(0.1 * (attempt + 1))

    def _create_schema(self) -> None:
        with self:  # two processes starting together must not race on the DDL
            self.conn.execute("select pg_advisory_xact_lock(hashtextextended('countersign-schema', 0))")
            if self.conn.execute("select to_regclass('decision_evidence_meko_id')").fetchone()[0] is None:
                for statement in STATEMENT_END.split(POSTGRES_SCHEMA.read_text()):
                    self.conn.execute(statement)  # one by one: YugabyteDB cannot repeat a statement that is part of a longer query
            if self.conn.execute("select 1 from pg_attribute where attrelid = to_regclass('decision_evidence') "
                                   "and attname = 'shown'").fetchone() is None:
                self.conn.execute("alter table decision_evidence add column shown text")

    def execute(self, sql: str, params: Sequence = ()) -> psycopg.Cursor:
        return self.conn.execute(sql.replace("?", "%s"), params or None)

    def executemany(self, sql: str, rows: Iterable[Sequence]) -> None:
        with self.conn.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)

    def __enter__(self) -> "Postgres":
        transaction = self.conn.transaction()
        transaction.__enter__()
        self._open.append(transaction)
        return self

    def __exit__(self, *error: object) -> bool | None:
        return self._open.pop().__exit__(*error)

    def try_lock(self, name: str) -> bool:
        return self.conn.execute("select pg_try_advisory_lock(hashtextextended(%s, 0))", (name,)).fetchone()[0]

    def unlock(self, name: str) -> None:
        self.conn.execute("select pg_advisory_unlock(hashtextextended(%s, 0))", (name,))

    def close(self) -> None:
        self.conn.close()


Store = Sqlite | Postgres


def open_store(target: str | Path) -> Store:
    """target: a SQLite file, or a postgresql:// URL (PostgreSQL or YugabyteDB YSQL)."""
    if str(target).startswith(("postgresql://", "postgres://")):
        store: Store = Postgres(str(target))
    else:
        store = sqlite3.connect(str(target), check_same_thread=False, factory=Sqlite)  # callers serialise (App.lock)
    store.prepare()
    return store
