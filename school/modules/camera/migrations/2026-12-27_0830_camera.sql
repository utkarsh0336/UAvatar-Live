-- The classroom camera (module 10). It counts people and raised hands in the browser of the class's PC; no picture, frame, face or body point is ever kept.
-- These two tables hold only switches and times: who said yes and when the camera ran. The number of raised hands goes into core.event as hand.raised.
create schema camera;
grant usage on schema camera to school_app;

-- The school's own yes (PDF 6.1, 9.3). No row: off. Only the office of the school changes it, and only when UAvatar's switch (module 12) allows the camera.
create table camera.school_yes (id uuid primary key default core.uuid7(), school_id uuid not null unique references core.school,
  is_on boolean not null default false, person_id uuid, at timestamptz not null default now());
select core.protect('camera.school_yes'), core.link('camera.school_yes', 'person_id', 'core.person', 'set null');

-- When the camera ran: switched on by a teacher for one lesson, or without a lesson to try where it stands (session_id null). Times only, never a picture.
-- stopped_by: the teacher, the school (its switch went off), the end of the lesson, or UAvatar's switch.
create table camera.run (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  session_id uuid, person_id uuid, started_at timestamptz not null default clock_timestamp(), stopped_at timestamptz,
  stopped_by text check (stopped_by in ('teacher', 'school', 'lesson_end', 'licence')), check ((stopped_at is null) = (stopped_by is null)));
select core.protect('camera.run'), core.link('camera.run', 'session_id', 'core.session', 'cascade'), core.link('camera.run', 'person_id', 'core.person', 'set null');
create unique index camera_one_run_a_lesson on camera.run (session_id) where stopped_at is null and session_id is not null;
create unique index camera_one_try_a_teacher on camera.run (person_id) where stopped_at is null and session_id is null;
