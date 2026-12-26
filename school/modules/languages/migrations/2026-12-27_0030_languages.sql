-- Module 7: the language each person chose for the pages, the voice of the avatar and what is sent to him. One row per person; without a row the language of
-- the person (core.person.language) holds, and then that of the school.
create schema languages;
grant usage on schema languages to school_app;

create table languages.choice (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  person_id uuid not null, language text not null check (language in ('en', 'he', 'ar')), at timestamptz not null default now(), unique (school_id, person_id));
select core.protect('languages.choice'), core.link('languages.choice', 'person_id', 'core.person', 'cascade');
