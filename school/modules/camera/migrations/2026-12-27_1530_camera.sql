-- The classroom camera (module 10). It counts people and raised hands in the browser of the teacher's PC. No picture, no face, no point of a body and no number
-- that was counted is ever written into a table: the two numbers of a running lesson live in the memory of the service only (school/modules/camera/api.py, NOW).
-- Who switched it on and off, when and why, and when a count began and ended, stands in core.audit, which only grows.
create schema camera;
grant usage on schema camera to school_app;

-- The yes of the school's office for one class (PDF 6.1, 9.3). No row: off.
create table camera.class_yes (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null unique,
  is_on boolean not null default false, why text not null default '' check (length(why) <= 300), person_id uuid, at timestamptz not null default clock_timestamp(),
  check (not is_on or length(btrim(why)) >= 3));
select core.protect('camera.class_yes'), core.link('camera.class_yes', 'class_id', 'core.class', 'cascade'), core.link('camera.class_yes', 'person_id', 'core.person', 'set null');

-- A count that runs now: at most one for a class. The row goes when it ends. seen_at: the last sign of life of the browser that counts;
-- after 20 seconds without one it counts as ended. session_id: the running lesson that gets the numbers, or none (the teacher tries where the camera stands).
create table camera.run (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null unique, session_id uuid, person_id uuid not null,
  started_at timestamptz not null default clock_timestamp(), seen_at timestamptz not null default clock_timestamp());
select core.protect('camera.run'), core.link('camera.run', 'class_id', 'core.class', 'cascade'), core.link('camera.run', 'session_id', 'core.session', 'cascade'),
  core.link('camera.run', 'person_id', 'core.person', 'cascade');
