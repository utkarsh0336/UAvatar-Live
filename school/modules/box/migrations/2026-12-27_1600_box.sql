-- Offline mode and sync (module 9). What a device kept while the line was weak or gone comes here later: each piece once, by the id it got on the spot.
-- Nothing is changed afterwards, so there are no conflicts to solve, only gaps to fill (docs/school/modules/M09.md).
create schema box;
grant usage on schema box to school_app;

-- A practice answer: the stand-in until the questions of module 5 are there. id: made on the device when the student answered, so the same answer sent
-- twice, from two tabs or after a cut, is the same row. One answer for each question, student and lesson: the first one counts.
-- made_at: the clock of the device, which can be wrong (clock_ok false: it was, and came_at stands in its place); came_at: our own clock.
create table box.answer (id uuid primary key, school_id uuid not null references core.school, person_id uuid not null, session_id uuid,
  question text not null check (question ~ '^[a-z0-9-]{1,40}$'), answer jsonb not null, device text not null check (device ~ '^[A-Za-z0-9-]{4,40}$'),
  made_at timestamptz not null, clock_ok boolean not null default true, came_at timestamptz not null default clock_timestamp());
create unique index box_answer_once on box.answer (school_id, person_id, question, coalesce(session_id, '00000000-0000-0000-0000-000000000000'));
select core.append_only('box.answer'), core.link('box.answer', 'person_id', 'core.person', 'cascade'), core.link('box.answer', 'session_id', 'core.session', 'cascade');

-- The log of every sync (PDF A4): one row each time a device sent what it had kept. The service counts what it saved; waiting is what the device said it
-- still holds after this round.
create table box.round (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  device text not null check (device ~ '^[A-Za-z0-9-]{4,40}$'), mode text not null check (mode in ('online', 'weak', 'offline')),
  sent int not null check (sent >= 0), saved int not null, had int not null, later int not null, refused int not null, waiting int not null check (waiting >= 0),
  at timestamptz not null default clock_timestamp());
select core.append_only('box.round'), core.link('box.round', 'person_id', 'core.person', 'cascade');
create index on box.round (school_id, at);

-- What a device saw of its line (PDF A5): every change of the mode, kept on the device and sent like an answer, so a time without line arrives afterwards.
-- From the teacher's device during a lesson it is the mode of that lesson (box.mode). rtt_ms: there and back; loss: share of the probes lost; kbps: speed.
create table box.line (id uuid primary key, school_id uuid not null references core.school, person_id uuid not null, session_id uuid,
  device text not null check (device ~ '^[A-Za-z0-9-]{4,40}$'), mode text not null check (mode in ('online', 'weak', 'offline')),
  was text check (was in ('online', 'weak', 'offline')), rtt_ms int, loss real, kbps int,
  made_at timestamptz not null, clock_ok boolean not null default true, came_at timestamptz not null default clock_timestamp());
select core.append_only('box.line'), core.link('box.line', 'person_id', 'core.person', 'cascade'), core.link('box.line', 'session_id', 'core.session', 'cascade');
create index on box.line (school_id, made_at);
