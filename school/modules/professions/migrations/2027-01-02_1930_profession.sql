-- A profession by settings (13.7): an AI avatar for other work, such as a receptionist or a trainer of new employees. UMaster fills it in; no line of code is written for it.
-- It belongs to no school and holds nobody's data: what a company wants to have said. A visitor reaches only what UMaster has switched to "ready", and only to read it.
create table professions.profession (id uuid primary key default core.uuid7(), role text not null check (length(role) between 2 and 60), company text not null check (length(company) between 2 and 80),
  avatar text not null check (avatar ~ '^[a-z0-9_-]{1,60}$'), avatar_name text not null check (length(avatar_name) between 1 and 60),
  languages text[] not null check (languages <@ array['en', 'he', 'ar'] and cardinality(languages) >= 1),
  words jsonb not null, not_topics text[] not null default '{}' check (cardinality(not_topics) <= 40), ready boolean not null default false,
  practice boolean not null default false, made_by uuid references core.platform_person on delete set null, made_at timestamptz not null default clock_timestamp(), changed_at timestamptz not null default clock_timestamp());
create trigger mark_change before update on professions.profession for each row execute function core.mark_change();
alter table professions.profession enable row level security;
alter table professions.profession force row level security;
create policy uavatar on professions.profession for all to school_platform using (true) with check (true);
create policy visitor on professions.profession for select to school_visitor using (ready);
grant usage on schema professions to school_platform;
grant select, insert, update, delete on professions.profession to school_platform;
grant select on professions.profession to school_visitor;
