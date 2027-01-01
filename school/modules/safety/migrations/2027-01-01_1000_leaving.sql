-- The end of a contract (task 14.5): the office says that it ends, UAvatar says yes, both can stop it while it waits, and then the keeper deletes the school.
-- This row, the empty line of the school and its invoices are all that stays: the proof of what was deleted and when the last copy of it is gone.
create table safety.leaving (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  state text not null default 'asked' check (state in ('asked', 'waiting', 'stopped', 'done')),
  asked_at timestamptz not null default clock_timestamp(), asked_name text not null check (asked_name <> ''),
  yes_at timestamptz, yes_name text, due_at timestamptz, stopped_at timestamptz, stopped_name text,
  done_at timestamptz, gone jsonb not null default '{}', copies_until timestamptz,
  check (state not in ('waiting', 'done') or (yes_at is not null and yes_name <> '' and due_at >= yes_at + interval '7 days')));
select core.protect('safety.leaving');
create unique index one_end on safety.leaving (school_id) where state in ('asked', 'waiting');

-- The service cannot shorten the wait and cannot say that something is done: the office asks and stops, UAvatar says yes and stops, the keeper (the owner) does the rest.
revoke insert, update, delete on safety.leaving from school_app;
grant insert (school_id, asked_name), update (state, stopped_at, stopped_name) on safety.leaving to school_app;
create policy only_stops on safety.leaving as restrictive for update to school_app using (state in ('asked', 'waiting')) with check (state = 'stopped');
grant select, update (state, yes_at, yes_name, due_at, stopped_at, stopped_name) on safety.leaving to school_platform;
create policy platform_reads on safety.leaving for select to school_platform using (true);
create policy platform_answers on safety.leaving for update to school_platform using (state in ('asked', 'waiting')) with check (state in ('waiting', 'stopped'));
