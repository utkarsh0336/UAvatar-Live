-- Lines of the audit log that are older than their time (the data map: 730 days) leave the database: the keeper seals them into a file and deletes them here (marks.py).
-- Where the log begins since then is noted here: the number and the hash of the last line that left. The chain is checked from there on. Only the owner's login writes it,
-- and the signed mark beside the database says the same, so that nobody can hide lines with a false beginning.
create table safety.log_start (school_id uuid primary key references core.school, n bigint not null, hash text not null, at timestamptz not null default clock_timestamp());
alter table safety.log_start enable row level security;
alter table safety.log_start force row level security;
create policy own_school on safety.log_start for select to school_app using (school_id = core.this_school());
grant select on safety.log_start to school_app;

create table safety.platform_log_start (one boolean primary key default true check (one), n bigint not null, hash text not null, at timestamptz not null default clock_timestamp());
alter table safety.platform_log_start enable row level security;
alter table safety.platform_log_start force row level security;
create policy platform on safety.platform_log_start for select to school_platform using (true);
grant select on safety.platform_log_start to school_platform;

-- With which models and settings the service started last (starts.py): so that every start can say what has changed. Of a setting only a keyed hash, never its value.
create table safety.started (one boolean primary key default true check (one), at timestamptz not null default clock_timestamp(), version text not null, models jsonb not null, settings jsonb not null);
alter table safety.started enable row level security;
alter table safety.started force row level security;
create policy platform on safety.started for all to school_platform using (true) with check (true);
grant select, insert, update on safety.started to school_platform;
