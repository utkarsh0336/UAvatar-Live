-- Module 17, home and show. One table: which practice school this module built, and the numbers it built.
-- The start pages count again from the common tables; a test compares both, so that the numbers add up on every page.
create schema home;
grant usage on schema home to school_app;

create table home.practice (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  key text not null check (key ~ '^[a-z]+$'), built_at timestamptz not null default now(), made jsonb not null default '{}', unique (school_id));
select core.protect('home.practice');
