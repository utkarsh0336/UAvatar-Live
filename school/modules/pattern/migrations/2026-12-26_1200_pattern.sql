-- The example of a module: one table. A schema of its own, the two columns id and school_id, core.protect for the wall between schools,
-- and core.link for every column that points to another table.
create schema pattern;
grant usage on schema pattern to school_app;

create table pattern.notice (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  class_id uuid not null, person_id uuid not null,
  text text not null check (text <> ''), at timestamptz not null default now());
select core.protect('pattern.notice'), core.link('pattern.notice', 'class_id', 'core.class', 'cascade'), core.link('pattern.notice', 'person_id', 'core.person', 'cascade');
