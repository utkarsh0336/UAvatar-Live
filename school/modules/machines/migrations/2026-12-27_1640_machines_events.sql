-- Module 15, after the first review: an alarm is one event with a beginning and an end; a state says when the thing really answered the last time; and what was seen
-- while the database was away is taken in once.

-- "off": normally not running on this PC. "not_checked": nobody asked it, so nobody says that it works.
alter table machines.state drop constraint state_state_check;
alter table machines.state add constraint state_state_check check (state in ('works', 'slow', 'down', 'off', 'not_checked', 'not_set_up'));
alter table machines.state add column answered_at timestamptz;

alter table machines.alarm drop constraint alarm_kind_check;
alter table machines.alarm add constraint alarm_kind_check check (kind in ('down', 'memory', 'disk', 'gpu_long', 'may_run', 'ledger', 'money'));

-- What was raised stays, and what our admin read, wrote and acknowledged stays. The end of the fault comes when it comes, also after it was acknowledged;
-- an alarm that has ended never begins again: the next time is a new one.
create or replace function machines.alarm_kept() returns trigger language plpgsql as $$
begin
  if new.kind <> old.kind or new.about <> old.about or new.raised_at <> old.raised_at or new.practice <> old.practice or new.uid <> old.uid then
    raise exception 'an alarm keeps what it was raised for';
  end if;
  if old.acknowledged_at is not null and (new.acknowledged_at, new.acknowledged_by, new.note, new.read_at, new.read_by)
     is distinct from (old.acknowledged_at, old.acknowledged_by, old.note, old.read_at, old.read_by) then
    raise exception 'what was said about an alarm does not change any more';
  end if;
  if old.cleared_at is not null and new.cleared_at is distinct from old.cleared_at then
    raise exception 'an alarm that has ended does not begin again';
  end if;
  return new;
end $$;

-- One open EVENT for each thing (before: one that was not acknowledged, so an acknowledged fault raised a new alarm at every look).
drop index machines.alarm_open;
update machines.alarm a set cleared_at = greatest(now(), a.raised_at) where a.cleared_at is null
  and (a.kind = 'gpu_long' or a.why = 'trainer_off' -- a service that is normally off is no alarm; "longer than its limit" is now a reason of "may still run"
       or exists (select from machines.alarm b where b.kind = a.kind and b.about = a.about and b.cleared_at is null and (b.raised_at, b.id) > (a.raised_at, a.id)));
create unique index alarm_event on machines.alarm (kind, about) where cleared_at is null and not practice;
update machines.state set state = 'off' where what = 'trainer' and why = 'trainer_off';
-- counted without having asked: these numbers said nothing
delete from machines.day where what not in ('school', 'pages', 'database', 'trainer');

-- The files with looks of an outage (watch.py) that are in the counts already.
create table machines.taken_in (file uuid primary key, at timestamptz not null default now());
grant select, insert on machines.taken_in to school_machines;
alter table machines.taken_in enable row level security;
alter table machines.taken_in force row level security;
create policy watch on machines.taken_in for all to school_machines using (true) with check (true);

-- For the start page of UAvatar's admin (module 17, machines.alarms): one number, never a row. Alarms about rented GPUs and the owner's money only when asked for.
create function machines.open_alarms(rented boolean) returns int language sql stable security definer set search_path = machines, pg_temp as $$
  select count(*)::int from machines.alarm where acknowledged_at is null and (rented or practice or about not in ('modal', 'ledger'))
$$;
revoke all on function machines.open_alarms(boolean) from public;
grant execute on function machines.open_alarms(boolean) to school_platform, school_machines;
