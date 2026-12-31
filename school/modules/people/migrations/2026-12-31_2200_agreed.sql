-- What the parents of a student said yes to (PDF 9.3): a school uses a voice, a camera, old questions, a photo or another program only with that yes. The office writes it down from the
-- signed paper. One row for each student whose parents have answered; no row: still open. A yes that was taken back stays as a row without it, and back_at says when.
-- people.agreed reads this table at each use, so taking it back works at once.
create table people.agreed (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  yes text[] not null default '{}' check (yes <@ array['voice', 'camera', 'history', 'photo', 'outside']), said_at timestamptz not null default clock_timestamp(), back_at timestamptz,
  by_name text not null default '', practice boolean not null default false, unique (school_id, person_id));
select core.protect('people.agreed'), core.link('people.agreed', 'person_id', 'core.person', 'cascade');
