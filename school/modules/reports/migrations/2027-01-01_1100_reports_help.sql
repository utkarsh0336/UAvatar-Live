-- Tasks 6.3 and 6.4: what follows from the numbers. Each of it begins with the yes of a person.

-- One more kind of idea: older topics mixed again for the students who were not sure in them.
alter table reports.idea drop constraint idea_kind_check, add constraint idea_kind_check check (kind in ('explain', 'practise', 'catch_up', 'go_on', 'revise'));

-- A learning plan of one student in one subject. Only an approved one is kept: the draft is counted anew each time. steps: [{"kind": "practise", "topic": "equations.one_step",
-- "right": 3, "of": 10, "text": ""}], the numbers as they were when it was approved. look_at: the day on which the teacher looks at it again.
create table reports.plan (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null, subject_id uuid not null,
  steps jsonb not null check (jsonb_typeof(steps) = 'array' and jsonb_array_length(steps) between 1 and 6), look_at date not null,
  by_id uuid, at timestamptz not null default clock_timestamp(), unique (school_id, person_id, subject_id));
select core.protect('reports.plan'), core.link('reports.plan', 'person_id', 'core.person', 'cascade'), core.link('reports.plan', 'subject_id', 'core.subject', 'cascade'),
  core.link('reports.plan', 'by_id', 'core.person', 'set null');

-- Another explanation of a topic for one class, out of an approved book, as the teacher read and approved it. source: [{"title", "page"}].
create table reports.explanation (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null,
  topic text not null check (length(topic) between 1 and 100), language text not null check (language in ('en', 'he', 'ar')), text text not null check (length(text) between 1 and 1200),
  source jsonb not null default '[]', by_id uuid, at timestamptz not null default clock_timestamp(), unique (school_id, class_id, topic, language));
select core.protect('reports.explanation'), core.link('reports.explanation', 'class_id', 'core.class', 'cascade'), core.link('reports.explanation', 'by_id', 'core.person', 'set null');

-- The report of the day goes up by itself in the evening: when, and whether at all. No row: at 18 o'clock. by_itself: nobody pressed the button.
create table reports.evening (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  starts time not null default '18:00' check (starts between '12:00' and '23:00'), is_on boolean not null default true, unique (school_id));
select core.protect('reports.evening');
alter table reports.sent add column by_itself boolean not null default false;
