"""Governance schema invariants on a throwaway local PostgreSQL cluster (I2, I5/T3b, I7, I8, retraction)."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg
import pytest

PGBIN = Path(os.environ.get("PGBIN", "/Library/PostgreSQL/18/bin"))
SCHEMA = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"
PORT = 55451

pytestmark = pytest.mark.integration

FIXTURES = """
INSERT INTO sim_clock VALUES (true, '2027-01-05');
INSERT INTO labels VALUES ('INC-1','SYN-101',true,'2027-01-02'), ('INC-CANARY','SYN-999',true,'2027-01-20');
INSERT INTO pattern_ledger(pattern_id,version,status,indicators,valid_until,cert_hash) VALUES
  ('P-17',1,'VERIFIED','{"device_fp":"DFP-SYN-17"}','2027-01-30','c17'),
  ('P-22',1,'VERIFIED','{"device_fp":"DFP-SYN-22"}','2027-01-30','c22'),
  ('P-OLD',1,'VERIFIED','{"asn":64512}','2027-01-04','cold');
UPDATE pattern_ledger SET status = 'ACTIVE';
INSERT INTO derived_record(record_id,agent_id,source_pattern_id,source_version,derived_from) VALUES
  ('N-1','txn','P-22',1,NULL), ('N-2','investigator',NULL,NULL,'N-1'), ('N-3','support',NULL,NULL,'N-2'),
  ('N-4','txn','P-17',1,NULL);
INSERT INTO decisions VALUES ('DEC-1','txn','P-22',1,2,'step_up','c22',false),
  ('DEC-2','txn','P-22',1,2,'step_up','c22',false), ('DEC-3','txn','P-17',1,2,'step_up','c17',false);
"""


@pytest.fixture(scope="module")
def db():
    if not (PGBIN / "initdb").exists():
        pytest.skip("PostgreSQL binaries not found; set PGBIN")
    work = Path(tempfile.mkdtemp(prefix="cs-pg-"))
    run = lambda *a: subprocess.run(a, check=True, capture_output=True)  # noqa: E731
    run(str(PGBIN / "initdb"), "-D", str(work / "data"), "-U", "probe", "--auth=trust", "-E", "UTF8", "--locale=C")
    run(str(PGBIN / "pg_ctl"), "-D", str(work / "data"), "-o", f"-p {PORT} -k {work} -c listen_addresses=''",
        "-l", str(work / "pg.log"), "-w", "start")
    try:
        conninfo = f"host={work} port={PORT} user=probe dbname=postgres"
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute(SCHEMA.read_text())
            conn.execute(FIXTURES)
            yield conn
    finally:
        run(str(PGBIN / "pg_ctl"), "-D", str(work / "data"), "-m", "fast", "stop")
        shutil.rmtree(work, ignore_errors=True)


def as_role(conn, role: str, sql: str, params: tuple = ()):
    with conn.transaction():
        conn.execute(f"SET LOCAL ROLE {role}")
        return conn.execute(sql, params).fetchall()


def test_agent_cannot_read_raw_labels(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "agent_reader", "SELECT * FROM labels")


def test_agent_session_clock_cannot_reveal_future_labels(db):
    with db.transaction():
        db.execute("SET LOCAL ROLE agent_reader")
        db.execute("SET LOCAL app.sim_now = '2027-02-01'")
        rows = db.execute("SELECT incident_id FROM labels_visible").fetchall()
    assert ("INC-CANARY",) not in rows and ("INC-1",) in rows


def test_agent_cannot_move_clock_or_write_ledger(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "agent_reader", "UPDATE sim_clock SET now_ts = '2027-02-01' RETURNING 1")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "agent_reader", "INSERT INTO pattern_ledger(pattern_id,version,status,indicators,valid_until) "
                                    "VALUES ('P-ROGUE',1,'ACTIVE','{}','2027-02-01') RETURNING 1")


def test_expired_pattern_not_active(db):
    rows = as_role(db, "agent_reader", "SELECT pattern_id FROM active_patterns")
    assert ("P-OLD",) not in rows and ("P-17",) in rows


def test_agent_cannot_retract(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "agent_reader", "SELECT * FROM retract_pattern('P-17', 1)")


def test_ledger_rejects_direct_active_insert_and_identity_change(db):
    with pytest.raises(psycopg.errors.RaiseException, match="before activation"):
        as_role(db, "gate_writer", "INSERT INTO pattern_ledger(pattern_id,version,status,indicators,valid_until) "
                                   "VALUES ('P-NEW',1,'ACTIVE','{}','2027-02-01') RETURNING 1")
    with pytest.raises(psycopg.errors.RaiseException, match="identity is immutable"):
        as_role(db, "gate_writer", "UPDATE pattern_ledger SET version = 9 WHERE pattern_id = 'P-17' RETURNING 1")


def test_commit_rejects_certificate_not_matching_ledger(db):
    with pytest.raises(psycopg.errors.RaiseException, match="certificate mismatch"):
        as_role(db, "agent_reader", "SELECT commit_decision('DEC-X','txn','P-17',1,2,'step_up','forged')")


def test_retraction_is_transitive_terminal_and_blocks_stale_commits(db):
    derived, flagged = as_role(db, "gate_writer", "SELECT * FROM retract_pattern('P-22', 1)")[0]
    assert (derived, flagged) == (3, 2)
    untouched = db.execute("SELECT invalidated FROM derived_record WHERE record_id = 'N-4'").fetchone()[0]
    assert untouched is False
    with pytest.raises(psycopg.errors.RaiseException, match="stale pattern read"):
        as_role(db, "agent_reader", "SELECT commit_decision('DEC-9','txn','P-22',1,2,'step_up','c22')")
    as_role(db, "agent_reader", "SELECT commit_decision('DEC-10','txn','P-17',1,2,'step_up','c17')")
    with pytest.raises(psycopg.errors.RaiseException, match="cannot be reactivated"):
        as_role(db, "gate_writer", "UPDATE pattern_ledger SET status='ACTIVE' WHERE pattern_id='P-22' RETURNING 1")
    with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
        as_role(db, "gate_writer", "UPDATE pattern_ledger SET indicators='{}' WHERE pattern_id='P-22' RETURNING 1")
    late = as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,source_pattern_id,source_version) "
                                      "VALUES ('N-LATE','txn','P-22',1) RETURNING invalidated")
    child = as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,derived_from) "
                                       "VALUES ('N-CHILD','txn','N-3') RETURNING invalidated")
    assert late == [(True,)] and child == [(True,)]
    with pytest.raises(psycopg.errors.RaiseException, match="cannot be revalidated"):
        as_role(db, "gate_writer", "UPDATE derived_record SET invalidated=false WHERE record_id='N-1' RETURNING 1")


def test_direct_update_retraction_cascades_and_invalidation_propagates(db):
    as_role(db, "gate_writer", "INSERT INTO pattern_ledger(pattern_id,version,status,indicators,valid_until,cert_hash) "
                               "VALUES ('P-30',1,'VERIFIED','{}','2027-02-01','c30') RETURNING 1")
    as_role(db, "gate_writer", "UPDATE pattern_ledger SET status='ACTIVE' WHERE pattern_id='P-30' RETURNING 1")
    as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,source_pattern_id,source_version) "
                               "VALUES ('Q-1','txn','P-30',1) RETURNING 1")
    as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,derived_from) "
                               "VALUES ('Q-2','investigator','Q-1') RETURNING 1")
    as_role(db, "agent_reader", "SELECT commit_decision('DEC-30','txn','P-30',1,2,'step_up','c30')")
    as_role(db, "gate_writer", "UPDATE pattern_ledger SET status='RETRACTED' WHERE pattern_id='P-30' RETURNING 1")
    rows = db.execute("SELECT record_id, invalidated FROM derived_record WHERE record_id IN ('Q-1','Q-2') "
                      "ORDER BY 1").fetchall()
    flagged = db.execute("SELECT needs_reassess FROM decisions WHERE decision_id = 'DEC-30'").fetchone()[0]
    assert rows == [("Q-1", True), ("Q-2", True)] and flagged is True
    as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,derived_from) "
                               "VALUES ('R-1','txn',NULL), ('R-2','txn','R-1') RETURNING 1")
    as_role(db, "gate_writer", "UPDATE derived_record SET invalidated=true WHERE record_id='R-1' RETURNING 1")
    assert db.execute("SELECT invalidated FROM derived_record WHERE record_id='R-2'").fetchone()[0] is True
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "gate_writer", "UPDATE derived_record SET derived_from=NULL WHERE record_id='R-2' RETURNING 1")
    with pytest.raises(psycopg.errors.RaiseException, match="lineage"):
        db.execute("UPDATE derived_record SET derived_from=NULL WHERE record_id='R-2'")


def test_lineage_guard_rejects_missing_parent_and_snapshot_isolation(db):
    with pytest.raises(psycopg.errors.RaiseException, match="parent record"):
        as_role(db, "gate_writer", "INSERT INTO derived_record(record_id,agent_id,derived_from) "
                                   "VALUES ('Z-1','txn','NO-SUCH') RETURNING 1")
    with pytest.raises(psycopg.errors.RaiseException, match="isolation"):
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            db.execute("SET LOCAL ROLE gate_writer")
            db.execute("INSERT INTO derived_record(record_id,agent_id) VALUES ('Z-2','txn')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_role(db, "gate_writer", "UPDATE derived_record SET record_id='Z-9' WHERE record_id='N-4' RETURNING 1")


def test_retraction_refuses_snapshot_isolation(db):
    as_role(db, "gate_writer", "INSERT INTO pattern_ledger(pattern_id,version,status,indicators,valid_until,cert_hash) "
                               "VALUES ('P-40',1,'VERIFIED','{}','2027-02-01','c40') RETURNING 1")
    with pytest.raises(psycopg.errors.RaiseException, match="isolation"):
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            db.execute("SET LOCAL ROLE gate_writer")
            db.execute("UPDATE pattern_ledger SET status='RETRACTED' WHERE pattern_id='P-40'")
