-- Recall ledger on PostgreSQL 16+ or YugabyteDB YSQL. Selected with COUNTERSIGN_DATABASE_URL; applied by store.py.
-- Meko holds what agents remember. This holds what must not be editable by an agent: approvals, the action journal,
-- the audit chain, and what each Meko memory or document said at every point in time.
-- Every statement can be repeated: YugabyteDB commits each one on its own, so an interrupted setup leaves a part behind.
-- store.py takes the last object below as the sign that the setup was finished.

create table if not exists incidents (
  id      text primary key,
  created double precision not null,
  spec    text not null,
  status  text not null
);

create table if not exists steps (
  incident text not null references incidents (id),
  stage    text not null,
  status   text not null,
  attempts integer not null default 0,
  result   text,
  error    text,
  primary key (incident, stage)
);

-- One row per consequential write. Claimed PENDING under a lock on the incident row, in the same transaction that
-- re-checks the approval, so a rejection can never slip in between the check and the claim.
create table if not exists actions (
  key      text primary key,
  incident text not null references incidents (id),
  kind     text not null,
  status   text not null check (status in ('PENDING', 'DONE', 'VOID')),
  result   text
);
create index if not exists actions_incident on actions (incident);

create table if not exists approvals (
  incident text not null references incidents (id),
  item     text not null,
  approver text not null,
  decision text not null check (decision in ('APPROVE', 'REJECT', 'DEFER')),
  at       double precision not null,
  mode     text check (mode in ('authenticated', 'simulated')),
  primary key (incident, item)
);

-- Hash-chained certificates. The database refuses edits, deletions, gaps and certificates that do not link.
create table if not exists audit (
  incident text not null references incidents (id),
  seq      integer not null check (seq >= 0),
  cert     bytea not null,
  primary key (incident, seq)
);

create or replace function audit_links() returns trigger language plpgsql as $$
declare
  previous bytea;
  event    jsonb := convert_from(new.cert, 'UTF8')::jsonb;
begin
  select cert into previous from audit where incident = new.incident and seq = new.seq - 1;
  if new.seq > 0 and previous is null then
    raise exception 'audit certificate % of % has no predecessor', new.seq, new.incident;
  end if;
  if (event ->> 'seq')::integer <> new.seq
     or (event ->> 'prev') is distinct from encode(sha256(previous), 'hex') then
    raise exception 'audit certificate % of % does not link to the chain', new.seq, new.incident;
  end if;
  return new;
end $$;
create or replace trigger audit_links before insert on audit for each row execute function audit_links();

create or replace function append_only() returns trigger language plpgsql as $$
begin
  raise exception '% is append-only', tg_table_name;
end $$;
create or replace trigger audit_append_only before update or delete on audit for each row execute function append_only();

-- Every version of a Meko memory or knowledge-base document, keyed by its Meko id, with the period it was in force.
-- valid_from null: it existed before the recall and Meko gave no creation time.
create table if not exists memory_validity (
  meko_id        text not null,
  version        integer not null check (version >= 1),
  kind           text not null check (kind in ('memory', 'document')),
  content        text not null,
  content_sha256 text not null,
  valid_from     timestamptz,
  valid_to       timestamptz,
  opened_by      text not null,
  closed_by      text,
  end_reason     text check (end_reason in ('REMOVED', 'CORRECTED', 'SUPERSEDED', 'CHANGED')),
  primary key (meko_id, version),
  check (valid_to is null or valid_from is null or valid_to >= valid_from),
  check ((valid_to is null) = (closed_by is null) and (valid_to is null) = (end_reason is null))
);
create unique index if not exists memory_validity_one_open on memory_validity (meko_id) where valid_to is null;

create or replace function validity_history() returns trigger language plpgsql as $$
begin
  if old.valid_to is not null
     or (new.meko_id, new.version, new.kind, new.content, new.content_sha256, new.valid_from, new.opened_by)
        is distinct from (old.meko_id, old.version, old.kind, old.content, old.content_sha256, old.valid_from, old.opened_by)
  then
    raise exception 'version % of % is history: it can only be ended, once', old.version, old.meko_id;
  end if;
  return new;
end $$;
create or replace trigger validity_history before update on memory_validity for each row execute function validity_history();
create or replace trigger validity_append_only before delete on memory_validity for each row execute function append_only();

-- Which Meko memories each past decision was shown.
create table if not exists decision_evidence (
  incident    text not null references incidents (id),
  agent       text not null,
  case_id     text not null,
  verdict     text not null,
  decided_at  timestamptz,
  recorded_at timestamptz not null,
  meko_id     text not null,
  shown       text,  -- what the decision's own trace says the memory read; null: the trace did not keep it
  primary key (incident, agent, case_id, meko_id)
);
create index if not exists decision_evidence_meko_id on decision_evidence (meko_id);
