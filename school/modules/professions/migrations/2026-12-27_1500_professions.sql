-- Module 13, task 13.6: one row for each demo class that a visitor began. A demo class has no school and no sign-in, so this table belongs to no school
-- (school/tests/test_core.py names it). It holds no name, no address and no words that were asked: only when, which language, how far, how many questions.
-- Only the role school_platform writes it (db.platform()); the service of a school has no right on it.
create schema professions;
grant usage on schema professions to school_platform;

create table professions.visit (id uuid primary key default core.uuid7(), started_at timestamptz not null default now(), ended_at timestamptz,
  language text not null check (language in ('en', 'he', 'ar')),
  steps int not null default 0 check (steps between 0 and 1000), questions int not null default 0 check (questions between 0 and 1000));
create index on professions.visit (started_at);
grant select, insert, update (ended_at, steps, questions) on professions.visit to school_platform;
