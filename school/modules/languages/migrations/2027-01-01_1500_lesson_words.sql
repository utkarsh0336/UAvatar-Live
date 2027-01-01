-- A lesson in another language: the same steps, the same board, other words (module 7). One row for a lesson and a language.
-- of_words: a print of the words of the lesson in its own language when this was made; if they have changed since, the two no longer say the same.
-- read_by: the person of the school who speaks this language as a mother tongue and has read every sentence. Without one the lesson says so on every page where it is chosen.
create table languages.lesson (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, lesson_id uuid not null,
  language text not null check (language ~ '^[a-z]{2,3}$'), title text not null, body jsonb not null, of_words text not null default '', written_by text not null default '',
  read_by uuid, read_name text not null default '', read_at timestamptz, remark text not null default '' check (length(remark) <= 1000),
  made_at timestamptz not null default now(), unique (school_id, lesson_id, language), check ((read_at is null) = (read_name = '')));
select core.protect('languages.lesson'), core.link('languages.lesson', 'lesson_id', 'core.lesson', 'cascade'), core.link('languages.lesson', 'read_by', 'core.person', 'set null');
