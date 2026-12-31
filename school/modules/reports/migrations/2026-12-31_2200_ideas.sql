-- The page "AI Recommendations" of a teacher. An idea is counted each time from the answers (ideas.py) and is never kept here: only what the teacher decided about it.
-- It comes back when the class has answered something new since then.
create table reports.idea (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  kind text not null check (kind in ('explain', 'practise', 'catch_up', 'go_on')), class_id uuid not null, topic text not null default '' check (length(topic) <= 100),
  decided text not null check (decided in ('do', 'away')), reason text not null default '' check (reason in ('', 'know', 'time', 'own', 'fit')),
  note text not null default '' check (length(note) <= 300), at timestamptz not null default clock_timestamp(), unique (school_id, person_id, kind, class_id, topic));
select core.protect('reports.idea'), core.link('reports.idea', 'person_id', 'core.person', 'cascade'), core.link('reports.idea', 'class_id', 'core.class', 'cascade');

-- A teacher's own note about a student: what helps in class. A second wall beside the wall between schools: only who wrote it reads it, not the office and not another teacher.
create table reports.note (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null, author_id uuid not null,
  text text not null check (length(text) between 1 and 500), at timestamptz not null default clock_timestamp(), unique (school_id, person_id, author_id));
select core.protect('reports.note'), core.link('reports.note', 'person_id', 'core.person', 'cascade'), core.link('reports.note', 'author_id', 'core.person', 'cascade');
create policy only_the_author on reports.note as restrictive for all to school_app using (author_id = core.this_person()) with check (author_id = core.this_person());
