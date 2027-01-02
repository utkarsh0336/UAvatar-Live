-- Online classes (plan 1.10, prompt 17). One row for each lesson whose picture goes over LiveKit: its room, and which one student may speak now.
-- Nothing of what is said or seen stands here or anywhere: no sound, no picture, no list of who came when (that is classroom.participant).
create schema online;
grant usage on schema online to school_app, school_platform;

create table online.room (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, session_id uuid not null unique,
  name text not null unique check (name ~ '^c-[0-9a-f]{32}$'),
  speaker_id uuid, opened_at timestamptz not null default clock_timestamp(), closed_at timestamptz,
  check (closed_at is null or speaker_id is null));
select core.protect('online.room'), core.link('online.room', 'session_id', 'core.session', 'cascade'), core.link('online.room', 'speaker_id', 'core.person', 'set null');
create index on online.room (opened_at) where closed_at is null;

-- The one that looks after the rooms of all schools, and the page of UAvatar's admin, see which rooms are open, and never who speaks.
create policy rooms on online.room for select to school_platform using (true);
grant select (school_id, session_id, name, opened_at, closed_at) on online.room to school_platform;
