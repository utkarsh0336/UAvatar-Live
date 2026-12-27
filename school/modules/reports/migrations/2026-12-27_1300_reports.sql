-- Module 6, reports. Every number is counted from core.event when it is asked for; nothing here holds a number.
-- The report of the day goes up one level at a time (UTemplates, task 6.4): the teacher sends his to the class in charge, the class in charge to the principal,
-- the principal to the trustee. This table keeps only who sent the report of which day, with a short note for the level above (never for the trustee).
create schema reports;
grant usage on schema reports to school_app;

create table reports.sent (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  day date not null, level text not null check (level in ('teacher', 'class', 'school')), person_id uuid not null,
  note text not null default '' check (length(note) <= 1000), at timestamptz not null default now(), unique (school_id, day, level, person_id));
select core.protect('reports.sent'), core.link('reports.sent', 'person_id', 'core.person', 'cascade');
