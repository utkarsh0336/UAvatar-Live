-- Module 6, review round 2: the trustee's days as they were when a figure of them was first asked for. A late mark, a late answer from a classroom box or a
-- change of a class counts for the principal and the teacher, never again for the trustee: the same figure read twice is the same, and the difference of
-- two readings can never be one child's answer. It holds counts and answers under a one-way token, no name and no id of a student.
create table reports.trustee_day (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, day date not null,
  lessons jsonb not null, at timestamptz not null default now(), unique (school_id, day));
select core.protect('reports.trustee_day');
