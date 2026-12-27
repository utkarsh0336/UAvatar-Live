-- Module 14: what the deletion of old data found (a dry run) or did. One row for each school and each check; the page "When data goes" shows them.
-- A check is a record: the service may add one and the deletion of old data may remove it, nobody changes it.
create schema safety;
grant usage on schema safety to school_app;

create table safety.sweep (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, at timestamptz not null default clock_timestamp(),
  dry boolean not null default true, by_uid text not null default '' check (length(by_uid) <= 20), due jsonb not null default '{}', total bigint not null default 0 check (total >= 0));
select core.protect('safety.sweep');
revoke update on safety.sweep from school_app;
