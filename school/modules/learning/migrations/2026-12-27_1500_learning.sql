-- Quizzes, question papers and marks (module 5). The marks are the teacher's: the machine only suggests (PDF 8.3).
create schema learning;
grant usage on schema learning to school_app;

-- The topics of a subject, by class level. Questions, answers and reports are counted by them. code: equations.one_step; names: {"en": ..., "he": ..., "ar": ...}
create table learning.topic (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  subject_id uuid not null, code text not null check (code ~ '^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$'), grade int not null check (grade between 0 and 13),
  names jsonb not null check (names ? 'en'), unique (school_id, subject_id, code));
select core.protect('learning.topic'), core.link('learning.topic', 'subject_id', 'core.subject', 'cascade');

-- A question of the bank. Only an approved one comes into a quiz or a paper. Only a draft may be changed: an approved one is withdrawn and a new one written,
-- so that old results stay right. kind: one (choose one), many (choose several), number (a number or a formula), text (a short text), match, picture (choose a picture).
-- body: what the student sees besides the text (options, pairs, pictures). key: the right answer, or for a short text the ideas of the rubric.
create table learning.question (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  topic_id uuid not null, kind text not null check (kind in ('one', 'many', 'number', 'text', 'match', 'picture')),
  level int not null check (level between 1 and 3), language text not null check (language in ('en', 'he', 'ar')),
  text text not null check (length(text) between 1 and 1000), body jsonb not null default '{}', key jsonb not null,
  marks numeric(5, 2) not null default 1 check (marks > 0 and marks <= 100), source text not null default '' check (length(source) <= 300),
  state text not null default 'draft' check (state in ('draft', 'approved', 'withdrawn')),
  made_how text not null default 'person' check (made_how in ('person', 'machine', 'practice')), made_by uuid, made_at timestamptz not null default now(),
  approved_by uuid, approved_at timestamptz, check (state <> 'approved' or approved_at is not null));
select core.protect('learning.question'), core.link('learning.question', 'topic_id', 'learning.topic'),
  core.link('learning.question', 'made_by', 'core.person', 'set null'), core.link('learning.question', 'approved_by', 'core.person', 'set null');

create function learning.keep_question() returns trigger language plpgsql as $$
begin
  if old.state <> 'draft' and (old.kind, old.text, old.body, old.key, old.marks, old.level, old.topic_id, old.language)
     is distinct from (new.kind, new.text, new.body, new.key, new.marks, new.level, new.topic_id, new.language) then
    raise exception 'A question that was approved is never changed. Withdraw it and write a new one.' using errcode = 'check_violation';
  end if;
  if old.state = 'withdrawn' and new.state <> 'withdrawn' then
    raise exception 'A withdrawn question stays withdrawn.' using errcode = 'check_violation';
  end if;
  return new;
end $$;
create trigger keep_question before update on learning.question for each row execute function learning.keep_question();

-- A quiz for one class, in class (the teacher shows one question after the other, also on the screens of a running lesson) or at home (until due_at).
-- minutes: the time for each student, lengthened by "more time" of module 8. shown: in class, the question on the screens now (0: none yet).
-- released: the teacher's yes; before it no student sees a mark.
create table learning.quiz (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  class_id uuid not null, subject_id uuid not null, title text not null check (length(title) between 1 and 120), language text not null check (language in ('en', 'he', 'ar')),
  place text not null check (place in ('class', 'home')), minutes int check (minutes between 1 and 240), due_at timestamptz,
  state text not null default 'ready' check (state in ('ready', 'open', 'closed')), session_id uuid, shown int not null default 0 check (shown >= 0),
  made_by uuid, made_at timestamptz not null default now(), opened_at timestamptz, closed_at timestamptz,
  released_by uuid, released_at timestamptz, check (released_at is null or state = 'closed'));
select core.protect('learning.quiz'), core.link('learning.quiz', 'class_id', 'core.class', 'cascade'), core.link('learning.quiz', 'subject_id', 'core.subject'),
  core.link('learning.quiz', 'session_id', 'core.session', 'set null'), core.link('learning.quiz', 'made_by', 'core.person', 'set null'),
  core.link('learning.quiz', 'released_by', 'core.person', 'set null');

create table learning.quiz_question (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  quiz_id uuid not null, question_id uuid not null, n int not null check (n between 1 and 50), unique (quiz_id, n), unique (quiz_id, question_id));
select core.protect('learning.quiz_question'), core.link('learning.quiz_question', 'quiz_id', 'learning.quiz', 'cascade'),
  core.link('learning.quiz_question', 'question_id', 'learning.question');

-- A student's turn at a quiz: when it began, until when it runs, when it was handed in.
create table learning.attempt (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  quiz_id uuid not null, person_id uuid not null, started_at timestamptz not null default now(), until timestamptz, sent_at timestamptz, unique (quiz_id, person_id));
select core.protect('learning.attempt'), core.link('learning.attempt', 'quiz_id', 'learning.quiz', 'cascade'), core.link('learning.attempt', 'person_id', 'core.person', 'cascade');

-- One answer of a student to one question, never changed. id: made by the page, so that an answer that comes twice (after a broken line) counts once.
-- given: {"choice": 2} (one, picture), {"choices": [0, 2]} (many), {"value": "4"} (number), {"text": "..."} (text), {"pairs": [2, 0, 1]} (match).
create table learning.answer (id uuid primary key, school_id uuid not null references core.school,
  quiz_id uuid not null, question_id uuid not null, person_id uuid not null, session_id uuid,
  way text not null check (way in ('voice', 'text', 'picture', 'paper')), given jsonb not null, at timestamptz not null default clock_timestamp(),
  unique (quiz_id, question_id, person_id));
select core.append_only('learning.answer'), core.link('learning.answer', 'quiz_id', 'learning.quiz', 'cascade'),
  core.link('learning.answer', 'question_id', 'learning.question'), core.link('learning.answer', 'person_id', 'core.person', 'cascade'),
  core.link('learning.answer', 'session_id', 'core.session', 'set null');

-- The marks of an answer, only ever added: the newest counts, the older ones stay readable. how: key (the choices), sum (calculated with SymPy),
-- rubric (one point for each idea: only a suggestion), teacher (the teacher's yes or correction), nobody (the machine cannot judge it: the teacher marks).
-- why: what the machine saw, for example the ideas it found with their place in the text.
create table learning.mark (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  answer_id uuid not null, points numeric(6, 2) not null check (points >= 0), out_of numeric(6, 2) not null check (out_of > 0 and points <= out_of), correct boolean,
  how text not null check (how in ('key', 'sum', 'rubric', 'teacher', 'nobody')), final boolean not null check (final = (how in ('key', 'sum', 'teacher'))),
  why jsonb not null default '{}', person_id uuid, note text not null default '' check (length(note) <= 300), at timestamptz not null default clock_timestamp());
select core.append_only('learning.mark'), core.link('learning.mark', 'answer_id', 'learning.answer', 'cascade'), core.link('learning.mark', 'person_id', 'core.person', 'set null');
create index on learning.mark (answer_id, at desc);

-- A question paper to print (task 5.2): what the teacher asked for, and the questions in their order. Version B has another order, from the same list.
create table learning.paper (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  subject_id uuid not null, title text not null check (length(title) between 1 and 120), language text not null check (language in ('en', 'he', 'ar')),
  wanted jsonb not null default '{}', made_by uuid, made_at timestamptz not null default now());
select core.protect('learning.paper'), core.link('learning.paper', 'subject_id', 'core.subject'), core.link('learning.paper', 'made_by', 'core.person', 'set null');

create table learning.paper_question (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  paper_id uuid not null, question_id uuid not null, n int not null check (n between 1 and 60), unique (paper_id, n), unique (paper_id, question_id));
select core.protect('learning.paper_question'), core.link('learning.paper_question', 'paper_id', 'learning.paper', 'cascade'),
  core.link('learning.paper_question', 'question_id', 'learning.question');
