-- How the AI teacher teaches in this school: which one, and how much he explains, for all grades (grade is null) or for one. No row: the first avatar of the school, step by step.
create table classroom.manner (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, grade int check (grade between 1 and 13), avatar_id uuid,
  explains text not null default 'steps' check (explains in ('short', 'steps', 'depth')), unique nulls not distinct (school_id, grade));
select core.protect('classroom.manner'), core.link('classroom.manner', 'avatar_id', 'core.avatar', 'set null');
