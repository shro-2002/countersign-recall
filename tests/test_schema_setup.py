"""First start of the ledger on a database server. YugabyteDB does not undo `create table` when a transaction rolls back
(its default), so whatever interrupts the setup, the next start has to finish it and leave existing data alone."""

import threading
import time
import uuid

import psycopg
import pytest
from conftest import run_ddl

from countersign.store import POSTGRES_SCHEMA, STATEMENT_END, Postgres, open_store
from test_ledger import events, opened, orchestrator

TRIGGERS = {"audit_links", "audit_append_only", "validity_history", "validity_append_only"}
TABLES = {"incidents", "steps", "actions", "approvals", "audit", "memory_validity", "decision_evidence"}
OBJECTS = """select 'r' || c.relkind::text, c.relname::text, c.oid from pg_class c where c.relnamespace = %(schema)s::regnamespace
  union all select 't', t.tgname::text, t.oid from pg_trigger t join pg_class c on c.oid = t.tgrelid
    where c.relnamespace = %(schema)s::regnamespace and not t.tgisinternal
  union all select 'f', p.proname::text, p.oid from pg_proc p where p.pronamespace = %(schema)s::regnamespace"""


class Server:
    """An empty schema of its own, and a second connection that looks at it from outside."""

    def __init__(self, ledger: str) -> None:
        self.base = ledger.rsplit("search_path%3D", 1)[0]
        self.admin = psycopg.connect(ledger, autocommit=True)
        self.schemas: list[str] = []
        self.url = self.schema()

    def schema(self) -> str:
        self.schemas.append(f"cs_test_{uuid.uuid4().hex[:12]}")
        run_ddl(self.admin, f"create schema {self.schemas[-1]}")
        return f"{self.base}search_path%3D{self.schemas[-1]}"

    def objects(self) -> dict[tuple[str, str], int]:
        return {(kind, name): oid for kind, name, oid in self.admin.execute(OBJECTS, {"schema": self.schemas[0]})}

    def is_complete(self) -> bool:
        names = {name for _, name in self.objects()}
        return names >= TABLES | TRIGGERS | {"actions_incident", "memory_validity_one_open", "decision_evidence_meko_id"}


@pytest.fixture
def server(server_ledger):
    server = Server(server_ledger)
    yield server
    for schema in server.schemas:
        run_ddl(server.admin, f"drop schema {schema} cascade")


def create_until(server: Server, marker: str) -> None:
    done, rest = POSTGRES_SCHEMA.read_text().split(marker, 1)
    assert rest
    with psycopg.connect(server.url, autocommit=True) as interrupted:
        for statement in STATEMENT_END.split(done):
            run_ddl(interrupted, statement)


@pytest.mark.parametrize("marker", ["-- One row per", "-- Hash-chained", "create or replace trigger audit_links", "create index if not exists decision_evidence"])
def test_a_half_created_schema_is_finished_on_the_next_start(server, marker):
    create_until(server, marker)
    assert not server.is_complete()
    open_store(server.url)
    assert server.is_complete()


def test_what_a_half_created_schema_already_holds_is_kept(server):
    create_until(server, "-- Every version of a Meko memory")
    server.admin.execute(f"insert into {server.schemas[0]}.incidents values ('old', 1, '{{}}', 'OPEN')")
    server.admin.execute(f"insert into {server.schemas[0]}.approvals values ('old', 'Q1', 'ana', 'REJECT', 1, 'authenticated')")
    store = open_store(server.url)
    assert store.execute("select id from incidents").fetchall() == [("old",)]
    assert store.execute("select item, decision from approvals").fetchall() == [("Q1", "REJECT")]


def test_a_first_start_that_loses_its_connection_can_be_repeated(server):
    def start() -> None:
        try:
            open_store(server.url)
        except psycopg.Error:
            pass  # the point of the test
    first = threading.Thread(target=start)
    first.start()
    deadline = time.monotonic() + 20
    while first.is_alive() and time.monotonic() < deadline:
        if len(server.objects()) >= 3:
            server.admin.execute("select pg_terminate_backend(pid) from pg_stat_activity where pid <> pg_backend_pid() and query like %s",
                                 ("-- Recall ledger%",))
            break
    first.join(timeout=30)
    open_store(server.url)
    assert server.is_complete()


@pytest.mark.parametrize("conflict", [psycopg.errors.SerializationFailure, psycopg.errors.UniqueViolation])
def test_a_conflict_with_another_first_start_is_tried_again(server, monkeypatch, conflict):
    """The second one: this server's view of the catalog was out of date, and a table that seemed missing already exists."""
    create, conflicts = Postgres._create_schema, [conflict("another client was faster")]

    def create_after_a_conflict(store: Postgres) -> None:
        if conflicts:
            raise conflicts.pop()
        create(store)
    monkeypatch.setattr(Postgres, "_create_schema", create_after_a_conflict)
    open_store(server.url)
    assert server.is_complete()


def test_a_first_start_succeeds_while_others_change_tables(server):
    other, stop = server.schema().rsplit("%3D", 1)[1], threading.Event()

    def change_tables() -> None:
        with psycopg.connect(server.base.rsplit("options=", 1)[0].rstrip("?&"), autocommit=True) as client:
            while not stop.is_set():
                try:  # changes the catalog without using up tablets
                    client.execute(f"create or replace function {other}.f() returns integer language sql as 'select 1'")
                except psycopg.Error:
                    pass  # it conflicts with the setup, as intended
                time.sleep(0.25)
    client = threading.Thread(target=change_tables)
    client.start()
    try:
        open_store(server.url)
    finally:
        stop.set()
        client.join(timeout=30)
    assert server.is_complete()


def test_starting_again_changes_nothing(server):
    orch, incident = opened(server.url)
    orch.approve(incident, ["Q1"], "ana", "APPROVE", authenticated=True)
    before, chain = server.objects(), events(orch, incident)
    again = [orchestrator(server.url) for _ in range(3)][-1]
    assert server.objects() == before  # same tables, triggers and functions, not new ones with the same names
    assert events(again, incident) == chain
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        again.db.execute("delete from audit where incident = ?", (incident,))
