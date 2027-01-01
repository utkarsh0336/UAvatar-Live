-- Module 5, task 5.5: a quiz at home for some students only, own exercises for each of them, and a limit for the whole day.

-- kind: an ordinary quiz, own exercises (each student other questions, out of his own answers) or a revision of older topics. for_some: only for the students
-- in learning.quiz_for. It stays true when a student leaves, so that a quiz for three never becomes one for the whole class.
alter table learning.quiz add column kind text not null default 'quiz' check (kind in ('quiz', 'own', 'revision')),
  add column for_some boolean not null default false,
  add constraint quiz_some_at_home check (not for_some or place = 'home'), add constraint quiz_kind_for_some check (kind = 'quiz' or for_some);

-- Who gets it. question_ids: his questions, out of those of the quiz, in his order (null: all of them). minutes: how long it takes, as it was reckoned.
-- why: the numbers it comes from, as the student reads them: [{"topic": "equations.one_step", "right": 4, "of": 10, "n": 3}].
create table learning.quiz_for (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  quiz_id uuid not null, person_id uuid not null, question_ids uuid[] check (cardinality(question_ids) between 1 and 50), minutes int not null default 0 check (minutes between 0 and 600),
  why jsonb not null default '[]', unique (quiz_id, person_id));
select core.protect('learning.quiz_for'), core.link('learning.quiz_for', 'quiz_id', 'learning.quiz', 'cascade'), core.link('learning.quiz_for', 'person_id', 'core.person', 'cascade');
create index on learning.quiz_for (person_id);

-- The teacher reminded a student of a quiz that he has not handed in.
create table learning.reminder (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  quiz_id uuid not null, person_id uuid not null, by_id uuid, at timestamptz not null default now());
select core.protect('learning.reminder'), core.link('learning.reminder', 'quiz_id', 'learning.quiz', 'cascade'), core.link('learning.reminder', 'person_id', 'core.person', 'cascade'),
  core.link('learning.reminder', 'by_id', 'core.person', 'set null');
create index on learning.reminder (quiz_id, person_id, at desc);

-- How many minutes of homework a student may have on one day, over all subjects together: the office, for one class level or (grade null) for all.
create table learning.homework_rule (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  grade int check (grade between 0 and 13), minutes int not null check (minutes between 5 and 240), unique nulls not distinct (school_id, grade));
select core.protect('learning.homework_rule');

-- Own exercises for one student in one subject: on since the teacher's first yes, or switched off for him.
create table learning.own_homework (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  class_id uuid not null, subject_id uuid not null, person_id uuid not null, is_on boolean not null, by_id uuid, at timestamptz not null default now(), unique (class_id, subject_id, person_id));
select core.protect('learning.own_homework'), core.link('learning.own_homework', 'class_id', 'core.class', 'cascade'), core.link('learning.own_homework', 'subject_id', 'core.subject', 'cascade'),
  core.link('learning.own_homework', 'person_id', 'core.person', 'cascade'), core.link('learning.own_homework', 'by_id', 'core.person', 'set null');
