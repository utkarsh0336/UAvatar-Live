-- Module 21, lessons: from a chapter to a lesson on the board (task 4.4 of module 4). The lesson itself is a row of core.lesson; here is where it came from,
-- every version of it, and what a maths teacher said about it.
create schema lessons;
grant usage on schema lessons to school_app;

-- Where a lesson was made from: the avatar, the set that UAvatar's knowledge admin attached to it, the book and its pages. plan: goals, facts with their
-- pages, and the steps in short; the lesson is built from it again after every change. links: which step says which fact.
create table lessons.made (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, lesson_id uuid not null unique, avatar_id uuid not null,
  set_id text not null, set_name text not null, book_id text not null, book text not null, first_page int not null, last_page int not null check (last_page >= first_page),
  source text not null default '', topic text not null default '', plan jsonb not null, links jsonb not null default '{}', checks jsonb not null default '[]',
  maker text not null, practice boolean not null default true, made_by uuid, version int not null default 1,
  reviewed text not null default 'waits' check (reviewed in ('waits', 'yes', 'no')));
select core.protect('lessons.made'), core.link('lessons.made', 'lesson_id', 'core.lesson', 'cascade'), core.link('lessons.made', 'avatar_id', 'core.avatar', 'cascade'),
  core.link('lessons.made', 'made_by', 'core.person', 'set null');

-- Every version as it was saved. Only rows are added.
create table lessons.version (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, lesson_id uuid not null, n int not null,
  body jsonb not null, person_id uuid, why text not null default '', at timestamptz not null default clock_timestamp(), unique (lesson_id, n));
select core.append_only('lessons.version'), core.link('lessons.version', 'lesson_id', 'core.lesson', 'cascade'), core.link('lessons.version', 'person_id', 'core.person', 'set null');

-- What a maths teacher said: yes or no, a remark, and what he looked at. Only rows are added; the last one counts.
create table lessons.review (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, lesson_id uuid not null, person_id uuid,
  verdict text not null check (verdict in ('yes', 'no')), remark text not null default '' check (length(remark) <= 2000), looked jsonb not null default '[]',
  at timestamptz not null default clock_timestamp());
select core.append_only('lessons.review'), core.link('lessons.review', 'lesson_id', 'core.lesson', 'cascade'), core.link('lessons.review', 'person_id', 'core.person', 'set null');

-- Without approval nobody can start a lesson (PDF 2.2, task 4.4): a class that begins to run needs an approved lesson. The wall is in the database,
-- so it holds for every module that starts a class.
create function lessons.only_approved() returns trigger language plpgsql as $$
begin
  if new.lesson_id is not null and new.state = 'running' and (tg_op = 'INSERT' or old.state is distinct from 'running' or old.lesson_id is distinct from new.lesson_id)
     and not exists (select from core.lesson l where l.id = new.lesson_id and l.state = 'approved') then
    raise exception 'The lesson % is not approved. A teacher approves it first.', new.lesson_id using errcode = 'check_violation';
  end if;
  return new;
end $$;
create trigger only_approved before insert or update on core.session for each row execute function lessons.only_approved();
