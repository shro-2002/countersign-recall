-- Countersign governance schema (external PostgreSQL; see analysis/07 R1).
-- Enforcement lives here: roles, table-held simulation clock (fixes T3b), terminal retraction,
-- commit-time ledger_seq check, transitive invalidation, trusted audit checkpoint.

CREATE ROLE gate_writer NOLOGIN;
CREATE ROLE agent_reader NOLOGIN;
CREATE ROLE orchestrator NOLOGIN;

-- Simulation clock: only the orchestrator moves it (session variables are agent-settable, T3b).
CREATE TABLE sim_clock (
  one    boolean PRIMARY KEY DEFAULT true CHECK (one),
  now_ts timestamptz NOT NULL
);

CREATE TABLE labels (
  incident_id  text PRIMARY KEY,
  account_id   text NOT NULL,
  is_ato       boolean NOT NULL,
  available_at timestamptz NOT NULL
);

CREATE VIEW labels_visible WITH (security_barrier) AS
  SELECT l.incident_id, l.account_id, l.is_ato
  FROM labels l, sim_clock c
  WHERE l.available_at <= c.now_ts;

CREATE TABLE pattern_ledger (
  pattern_id  text   NOT NULL,
  version     int    NOT NULL,
  status      text   NOT NULL CHECK (status IN
                ('CANDIDATE','VERIFIED','SHADOW','ACTIVE','EXPIRED','RETRACTED','REJECTED','QUARANTINED')),
  indicators  jsonb  NOT NULL,
  valid_until timestamptz NOT NULL,
  cert_hash   text,
  ledger_seq  bigint NOT NULL DEFAULT 1,
  PRIMARY KEY (pattern_id, version)
);

CREATE FUNCTION ledger_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IN ('ACTIVE', 'RETRACTED') THEN
    RAISE EXCEPTION 'pattern % v% must enter the ledger before activation', NEW.pattern_id, NEW.version;
  END IF;
  NEW.ledger_seq := 1;
  RETURN NEW;
END $$;
CREATE TRIGGER ledger_insert_guard BEFORE INSERT ON pattern_ledger
  FOR EACH ROW EXECUTE FUNCTION ledger_insert_guard();

CREATE FUNCTION ledger_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.pattern_id IS DISTINCT FROM OLD.pattern_id OR NEW.version IS DISTINCT FROM OLD.version THEN
    RAISE EXCEPTION 'pattern identity is immutable';
  END IF;
  IF OLD.status = 'RETRACTED' THEN
    RAISE EXCEPTION 'retracted pattern % v% is immutable and cannot be reactivated', OLD.pattern_id, OLD.version;
  END IF;
  IF NEW.status = 'RETRACTED' AND current_setting('transaction_isolation') <> 'read committed' THEN
    RAISE EXCEPTION 'retraction requires read committed isolation';
  END IF;
  NEW.ledger_seq := OLD.ledger_seq + 1;
  RETURN NEW;
END $$;
CREATE TRIGGER ledger_guard BEFORE UPDATE ON pattern_ledger FOR EACH ROW EXECUTE FUNCTION ledger_guard();

CREATE VIEW active_patterns AS
  SELECT p.pattern_id, p.version, p.indicators, p.cert_hash, p.ledger_seq
  FROM pattern_ledger p, sim_clock c
  WHERE p.status = 'ACTIVE' AND p.valid_until > c.now_ts;

CREATE TABLE derived_record (
  record_id         text PRIMARY KEY,
  agent_id          text NOT NULL,
  meko_memory_id    text,
  source_pattern_id text,
  source_version    int,
  derived_from      text REFERENCES derived_record(record_id),
  invalidated       boolean NOT NULL DEFAULT false
);

-- Invalidation is monotonic and enforced for every write route (fail-closed).
CREATE FUNCTION derived_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF OLD.invalidated AND NOT NEW.invalidated THEN
      RAISE EXCEPTION 'invalidated record % cannot be revalidated', OLD.record_id;
    END IF;
    IF (NEW.record_id, NEW.source_pattern_id, NEW.source_version, NEW.derived_from)
       IS DISTINCT FROM (OLD.record_id, OLD.source_pattern_id, OLD.source_version, OLD.derived_from) THEN
      RAISE EXCEPTION 'lineage of record % is immutable', OLD.record_id;
    END IF;
  END IF;
  -- Row locks only serialize under READ COMMITTED; every writer must use it (fail closed).
  IF current_setting('transaction_isolation') <> 'read committed' THEN
    RAISE EXCEPTION 'derived_record writes require read committed isolation';
  END IF;
  -- Lock the source pattern and parent so inserts serialize with a concurrent retraction.
  PERFORM 1 FROM public.pattern_ledger p WHERE p.pattern_id = NEW.source_pattern_id
    AND p.version = NEW.source_version FOR SHARE;
  IF NEW.derived_from IS NOT NULL THEN
    PERFORM 1 FROM public.derived_record d WHERE d.record_id = NEW.derived_from FOR SHARE;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'parent record % not found', NEW.derived_from;
    END IF;
  END IF;
  IF EXISTS (SELECT 1 FROM public.pattern_ledger p WHERE p.pattern_id = NEW.source_pattern_id
             AND p.version = NEW.source_version AND p.status = 'RETRACTED')
     OR EXISTS (SELECT 1 FROM public.derived_record d WHERE d.record_id = NEW.derived_from AND d.invalidated) THEN
    NEW.invalidated := true;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER derived_guard BEFORE INSERT OR UPDATE ON derived_record
  FOR EACH ROW EXECUTE FUNCTION derived_guard();

-- Invalidating any record invalidates its descendants (recurses through this trigger).
CREATE FUNCTION derived_propagate() RETURNS trigger LANGUAGE plpgsql
  SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  UPDATE public.derived_record SET invalidated = true
    WHERE derived_from = NEW.record_id AND NOT invalidated;
  RETURN NULL;
END $$;
CREATE TRIGGER derived_propagate AFTER UPDATE ON derived_record
  FOR EACH ROW WHEN (NEW.invalidated AND NOT OLD.invalidated) EXECUTE FUNCTION derived_propagate();
CREATE TRIGGER derived_propagate_insert AFTER INSERT ON derived_record
  FOR EACH ROW WHEN (NEW.invalidated) EXECUTE FUNCTION derived_propagate();

CREATE TABLE decisions (
  decision_id    text PRIMARY KEY,
  agent_id       text NOT NULL,
  pattern_id     text NOT NULL,
  version        int  NOT NULL,
  ledger_seq     bigint NOT NULL,
  action         text NOT NULL,
  cert_hash      text,
  needs_reassess boolean NOT NULL DEFAULT false
);

-- Trusted audit checkpoint for the Meko artifact chain (single row).
CREATE TABLE audit_checkpoint (
  one    boolean PRIMARY KEY DEFAULT true CHECK (one),
  head   text NOT NULL,
  length int  NOT NULL CHECK (length >= 1)
);

CREATE FUNCTION commit_decision(p_decision text, p_agent text, p_pattern text, p_version int,
                                p_seq bigint, p_action text, p_cert text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE cur record; clock_ts timestamptz;
BEGIN
  SELECT c.now_ts INTO clock_ts FROM public.sim_clock c;
  SELECT status, ledger_seq, valid_until, cert_hash INTO cur
    FROM public.pattern_ledger WHERE pattern_id = p_pattern AND version = p_version FOR SHARE;
  IF cur IS NULL OR cur.status <> 'ACTIVE' OR cur.ledger_seq <> p_seq OR cur.valid_until <= clock_ts THEN
    RAISE EXCEPTION 'stale pattern read: % v% (status %, seq % vs read %)',
      p_pattern, p_version, cur.status, cur.ledger_seq, p_seq;
  END IF;
  IF cur.cert_hash IS NULL OR cur.cert_hash IS DISTINCT FROM p_cert THEN
    RAISE EXCEPTION 'certificate mismatch for % v%', p_pattern, p_version;
  END IF;
  -- ponytail: agent identity is caller-supplied (one shared agent role); per-agent login roles if needed.
  INSERT INTO public.decisions VALUES (p_decision, p_agent, p_pattern, p_version, p_seq, p_action,
                                       cur.cert_hash, false);
END $$;

-- Cascade runs on every route to RETRACTED, not only through retract_pattern().
CREATE FUNCTION retraction_cascade() RETURNS trigger LANGUAGE plpgsql
  SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  WITH RECURSIVE chain AS (
    SELECT record_id FROM public.derived_record
      WHERE source_pattern_id = NEW.pattern_id AND source_version = NEW.version
    UNION
    SELECT d.record_id FROM public.derived_record d JOIN chain c ON d.derived_from = c.record_id
  )
  UPDATE public.derived_record SET invalidated = true WHERE record_id IN (SELECT record_id FROM chain);
  UPDATE public.decisions SET needs_reassess = true WHERE pattern_id = NEW.pattern_id AND version = NEW.version;
  RETURN NULL;
END $$;
CREATE TRIGGER retraction_cascade AFTER UPDATE OF status ON pattern_ledger
  FOR EACH ROW WHEN (NEW.status = 'RETRACTED' AND OLD.status <> 'RETRACTED')
  EXECUTE FUNCTION retraction_cascade();

CREATE FUNCTION retract_pattern(p_pattern text, p_version int,
  OUT derived_invalidated int, OUT decisions_flagged int)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  UPDATE public.pattern_ledger SET status = 'RETRACTED' WHERE pattern_id = p_pattern AND version = p_version;
  WITH RECURSIVE chain AS (
    SELECT record_id FROM public.derived_record
      WHERE source_pattern_id = p_pattern AND source_version = p_version
    UNION
    SELECT d.record_id FROM public.derived_record d JOIN chain c ON d.derived_from = c.record_id
  )
  SELECT count(*) INTO derived_invalidated FROM public.derived_record
    WHERE record_id IN (SELECT record_id FROM chain) AND invalidated;
  SELECT count(*) INTO decisions_flagged FROM public.decisions
    WHERE pattern_id = p_pattern AND version = p_version AND needs_reassess;
END $$;

REVOKE EXECUTE ON FUNCTION retract_pattern(text, int) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION retraction_cascade() FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION derived_propagate() FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION commit_decision(text, text, text, int, bigint, text, text) FROM PUBLIC;

GRANT SELECT ON labels_visible, active_patterns, derived_record, sim_clock TO agent_reader;
GRANT EXECUTE ON FUNCTION commit_decision(text, text, text, int, bigint, text, text) TO agent_reader;

GRANT SELECT ON labels_visible, sim_clock TO gate_writer;
GRANT SELECT, INSERT, UPDATE ON pattern_ledger TO gate_writer;
GRANT SELECT, INSERT ON derived_record TO gate_writer;
GRANT UPDATE (invalidated, meko_memory_id) ON derived_record TO gate_writer;
REVOKE TEMPORARY ON DATABASE postgres FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON audit_checkpoint TO gate_writer;
GRANT EXECUTE ON FUNCTION retract_pattern(text, int) TO gate_writer;

GRANT SELECT, UPDATE ON sim_clock TO orchestrator;
