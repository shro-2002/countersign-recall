"""Databases for the ledger tests: every test that takes `ledger` runs on SQLite and on each reachable server.

Servers: COUNTERSIGN_TEST_DATABASE_URL if set, else the docker-compose.yml containers that are up, else a throwaway
cluster from a local PostgreSQL install (PGBIN). With none of these the server runs are skipped. Each run uses its own
schema, dropped afterwards, so a demo ledger in the same database is never touched.
"""

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import psycopg
import pytest

COMPOSE = {"yugabyte": "postgresql://yugabyte@127.0.0.1:5433/yugabyte",
           "postgres": "postgresql://countersign:countersign@127.0.0.1:5434/countersign"}
PGBIN = Path(os.environ.get("PGBIN", "/Library/PostgreSQL/18/bin"))
SOCKET_PORT = 55452


def _reachable(url: str) -> bool:
    try:
        psycopg.connect(url, connect_timeout=2).close()
        return True
    except psycopg.OperationalError:
        return False


def run_ddl(connection: psycopg.Connection, statement: str) -> None:
    """The tests' own schema changes. YugabyteDB asks clients to repeat one that conflicts with somebody else's."""
    for pause in (0.2, 0.5, 1, 2, 4, None):
        try:
            connection.execute(statement)
            return
        except psycopg.errors.SerializationFailure:
            if pause is None:
                raise
            time.sleep(pause)


def _servers() -> dict[str, str | None]:
    if url := os.environ.get("COUNTERSIGN_TEST_DATABASE_URL"):
        return {"server": url}
    return {name: url for name, url in COMPOSE.items() if _reachable(url)} or {"local-postgres": None}


SERVERS = _servers()


@pytest.fixture(scope="session")
def throwaway_cluster():
    if not (PGBIN / "initdb").exists():
        pytest.skip("no database: run `docker compose up -d --wait yugabyte`, or set COUNTERSIGN_TEST_DATABASE_URL or PGBIN")
    work = Path(tempfile.mkdtemp(prefix="cs-ledger-"))

    def run(*args: str) -> None:
        subprocess.run([str(PGBIN / args[0]), *args[1:]], check=True, capture_output=True)
    run("initdb", "-D", str(work / "data"), "-U", "probe", "--auth=trust", "-E", "UTF8", "--locale=C")
    run("pg_ctl", "-D", str(work / "data"), "-o", f"-p {SOCKET_PORT} -k {work} -c listen_addresses=''",
        "-l", str(work / "pg.log"), "-w", "start")
    try:
        yield f"postgresql://probe@/postgres?host={work}&port={SOCKET_PORT}"
    finally:
        run("pg_ctl", "-D", str(work / "data"), "-m", "fast", "stop")
        shutil.rmtree(work, ignore_errors=True)


@pytest.fixture(scope="session", params=["sqlite", *SERVERS])
def ledger(request, tmp_path_factory) -> str:
    """A database target for Orchestrator, shared by the session: use a fresh incident id in every test."""
    if request.param == "sqlite":
        yield str(tmp_path_factory.mktemp("ledger") / "state.db")
        return
    url = SERVERS[request.param] or request.getfixturevalue("throwaway_cluster")
    schema = f"cs_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(url, autocommit=True) as admin:
        run_ddl(admin, f"create schema {schema}")
        try:
            yield f"{url}{'&' if '?' in url else '?'}options=-csearch_path%3D{schema}"
        finally:
            run_ddl(admin, f"drop schema {schema} cascade")


@pytest.fixture
def server_ledger(ledger) -> str:
    if not ledger.startswith("postgresql://"):
        pytest.skip("only a database server enforces this")
    return ledger
