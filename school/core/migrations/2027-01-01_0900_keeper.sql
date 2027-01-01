-- The keeper (school/keeper.py): a program beside the service, with the owner's login, that makes the copies at night, tries them, and deletes what is over its time.
-- The service has no right to do any of this. It asks by adding a row here, and reads what became of it.
create table core.task (id uuid primary key default core.uuid7(), kind text not null check (kind ~ '^[a-z_]{1,40}$'), about text not null default '' check (length(about) <= 200),
  asked_at timestamptz not null default clock_timestamp(), asked_by text not null default '', -- '': the clock asked for it
  state text not null default 'asked' check (state in ('asked', 'running', 'good', 'failed')), started_at timestamptz, ended_at timestamptz, said jsonb not null default '{}');
create index on core.task (kind, asked_at desc);
create unique index one_at_a_time on core.task (kind, about) where state in ('asked', 'running');
alter table core.task enable row level security;
alter table core.task force row level security;
create policy platform_reads on core.task for select to school_platform using (true);
create policy platform_asks on core.task for insert to school_platform with check (state = 'asked' and started_at is null and ended_at is null and said = '{}');
grant select, insert on core.task to school_platform;

-- When the keeper was here last, and how it is set up. Never an address or the name of a folder.
create table core.keeper (one boolean primary key default true check (one), at timestamptz not null default clock_timestamp(), set_up jsonb not null default '{}');
alter table core.keeper enable row level security;
alter table core.keeper force row level security;
create policy platform_reads on core.keeper for select to school_platform using (true);
grant select on core.keeper to school_platform;
