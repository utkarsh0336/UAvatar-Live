-- Module 12, review round 1: what the database itself refuses from now on, whoever writes. The first file has run already, so it stays as it was.

-- Two licences of one school never overlap, also when two requests come in the same moment (a double click on "Save"):
-- a lock for the school, then the check, in the same transaction. An exclusion constraint would need btree_gist, which the PostgreSQL of the PC does not have.
create function licences.no_overlap() returns trigger language plpgsql set search_path = licences, pg_temp as $$
begin
  perform pg_advisory_xact_lock(hashtextextended('licences.licence ' || new.school_id::text, 0));
  if exists (select from licences.licence l where l.school_id = new.school_id and l.id <> new.id
             and daterange(l.starts_on, coalesce(l.ended_on, l.ends_on), '[]') && daterange(new.starts_on, coalesce(new.ended_on, new.ends_on), '[]')) then
    raise exception 'two licences of one school never overlap' using errcode = 'exclusion_violation';
  end if;
  return new;
end $$;
create trigger no_overlap before insert or update on licences.licence for each row execute function licences.no_overlap();

-- One invoice per licence and period: a second click on "Issue" is refused, and its number goes back (same transaction as the counter).
alter table licences.invoice add constraint one_per_period unique (licence_id, period_from, period_to);
-- Paid is paid: the day of payment is never before the day of the invoice, and the mark is never taken away again. A wrong day is corrected by the service, with a line in the log.
alter table licences.invoice add constraint paid_after_issue check (paid_on is null or paid_on >= issued_on) not valid;
create function licences.paid_stays() returns trigger language plpgsql set search_path = licences, pg_temp as $$
begin
  if old.paid_on is not null and new.paid_on is null then
    raise exception 'a paid invoice stays paid' using errcode = 'check_violation';
  end if;
  return new;
end $$;
create trigger paid_stays before update on licences.invoice for each row execute function licences.paid_stays();

-- The right of the school office to decide what its avatars know waits for the owner (27 December 2026): until he gives it, the switch is never on.
-- When he gives it, a new file drops this check, together with WAITS_FOR_OWNER in rules.py.
update licences.switch set is_on = false, changed_at = clock_timestamp() where key = 'knowledge_office' and is_on;
alter table licences.switch add constraint knowledge_office_waits check (key <> 'knowledge_office' or not is_on);

-- "This month" is the month of the school, in its own time zone, not the month of the database.
drop function licences.usage(timestamptz);
create function licences.usage() returns table (school_id uuid, students int, teachers int, classes int, sessions int, minutes int, last_session timestamptz)
  language sql stable security definer set search_path = core, pg_temp as $$
  select s.id,
    (select count(*) from core.person p where p.school_id = s.id and p.kind = 'student' and p.left_on is null)::int,
    (select count(distinct r.person_id) from core.role r join core.person p on p.id = r.person_id where r.school_id = s.id and r.role = 'teacher' and p.left_on is null)::int,
    (select count(*) from core.class k where k.school_id = s.id)::int,
    (select count(*) from core.session x where x.school_id = s.id and x.started_at >= m.since)::int,
    (select coalesce(round(sum(extract(epoch from (coalesce(x.ended_at, least(now(), x.started_at + interval '4 hours')) - x.started_at)) / 60)), 0) from core.session x
      where x.school_id = s.id and x.started_at >= m.since)::int,
    (select max(x.started_at) from core.session x where x.school_id = s.id)
  from core.school s cross join lateral (select date_trunc('month', now() at time zone s.time_zone) at time zone s.time_zone as since) m
$$;
revoke all on function licences.usage() from public;
grant execute on function licences.usage() to school_platform;

create or replace function licences.months(school uuid, n int) returns table (month date, sessions int, minutes int)
  language sql stable security definer set search_path = core, pg_temp as $$
  select m::date, count(x.id)::int,
    coalesce(round(sum(extract(epoch from (coalesce(x.ended_at, least(now(), x.started_at + interval '4 hours')) - x.started_at)) / 60)), 0)::int
  from core.school s
  cross join generate_series(date_trunc('month', now() at time zone s.time_zone) - make_interval(months => greatest(least(n, 24), 1) - 1),
                             date_trunc('month', now() at time zone s.time_zone), interval '1 month') m
  left join core.session x on x.school_id = s.id and x.started_at >= m at time zone s.time_zone and x.started_at < (m + interval '1 month') at time zone s.time_zone
  where s.id = school
  group by m order by m
$$;
