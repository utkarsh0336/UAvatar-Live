-- The live classroom (module 2). core.session holds the state of a lesson; these tables hold what only a running class needs.
-- No sound and no picture of a class is kept: a question is kept as text, a spoken one only as what was understood.
create schema classroom;
grant usage on schema classroom to school_app;

-- One row for each session that module 2 started: its code to join, the place in the lesson and the switches of the teacher.
-- position: the second of the lesson where the clock stood last; since: when it began to run from there (null: it stands still).
create table classroom.run (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  session_id uuid not null unique, code text not null check (code ~ '^[0-9A-Z]{6}$'),
  teacher text not null default 'practice' check (teacher in ('practice', 'module1')),
  position double precision not null default 0 check (position >= 0), since timestamptz,
  muted boolean not null default false, approval boolean not null default false, skipped text[] not null default '{}',
  seq bigint not null default 0, unique (school_id, code));
select core.protect('classroom.run'), core.link('classroom.run', 'session_id', 'core.session', 'cascade');

-- What went to the screens, numbered: after a broken line a screen says the last number it got and receives the rest.
-- to_whom: all, board, teacher, students, or the id of one person.
create table classroom.message (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  session_id uuid not null, n bigint not null, kind text not null check (kind ~ '^[a-z_]+$'), data jsonb not null default '{}',
  to_whom text not null default 'all', at timestamptz not null default clock_timestamp(), unique (session_id, n));
select core.protect('classroom.message'), core.link('classroom.message', 'session_id', 'core.session', 'cascade');

-- Who is in the class. named: the avatar may say the name, because the student signed in or the teacher said yes (PDF 6.2). No face recognition, not even as a switch.
create table classroom.participant (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  session_id uuid not null, person_id uuid not null, way text not null check (way in ('code', 'qr', 'seat', 'login', 'teacher')),
  named boolean not null, joined_at timestamptz not null default clock_timestamp(), hand_up boolean not null default false, hand_at timestamptz,
  unique (session_id, person_id));
select core.protect('classroom.participant'), core.link('classroom.participant', 'session_id', 'core.session', 'cascade'),
  core.link('classroom.participant', 'person_id', 'core.person', 'cascade');

-- A question to the avatar. person_id null: asked in the room, at the big screen. state: waiting (for the teacher's yes, or not understood),
-- answered, not_sure (passed on to the teacher), done (the teacher took care of it), skipped (the teacher said no).
create table classroom.question (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  session_id uuid not null, person_id uuid, way text not null check (way in ('voice', 'text', 'picture')),
  text text not null default '' check (length(text) <= 500), picture text not null default '',
  state text not null default 'waiting' check (state in ('waiting', 'answered', 'not_sure', 'done', 'skipped')),
  answer jsonb not null default '{}', step text not null default '', at timestamptz not null default clock_timestamp());
select core.protect('classroom.question'), core.link('classroom.question', 'session_id', 'core.session', 'cascade'),
  core.link('classroom.question', 'person_id', 'core.person', 'set null');
