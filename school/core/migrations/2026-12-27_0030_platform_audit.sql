-- Who of UAvatar itself did what. The people of the platform belong to no school, so their rows cannot stand in core.audit (school_id not null).
-- events.audit() writes here when the person has no school. The same chain of hashes as core.audit: a changed or missing row shows.
create table core.platform_audit (id uuid primary key default core.uuid7(), n bigint not null unique, at timestamptz not null default clock_timestamp(),
  person_id uuid, what text not null check (what ~ '^[a-z]+\.[a-z_]+$'), target text not null default '', detail jsonb not null default '{}', before_hash text not null, hash text not null);
create function core.platform_audit_hash(r core.platform_audit) returns text language sql immutable as $$
  select encode(sha256(convert_to(concat_ws('|', r.id, r.n, extract(epoch from r.at), r.person_id, r.what, r.target, r.detail::text, r.before_hash), 'UTF8')), 'hex')
$$;
create function core.platform_audit_chain() returns trigger language plpgsql as $$
declare last record;
begin
  perform pg_advisory_xact_lock(hashtextextended('platform-audit', 0)); -- one after the other
  select n, hash into last from core.platform_audit order by n desc limit 1;
  new.n := coalesce(last.n, 0) + 1; new.before_hash := coalesce(last.hash, ''); new.at := clock_timestamp(); new.hash := core.platform_audit_hash(new);
  return new;
end $$;
create trigger platform_audit_chain before insert on core.platform_audit for each row execute function core.platform_audit_chain();
-- Only rows are added: nobody gets update or delete. The service of a school never sees it.
grant select, insert on core.platform_audit to school_platform;
