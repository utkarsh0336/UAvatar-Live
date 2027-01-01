-- How a class hears its AI teacher, and what the students answer to his questions (module 2 with module 1).

-- One row for each class that ran or is planned.
-- spoken: which try of the avatar's service this class plays, a folder of his such as school/<lesson>/try-01/. It stays the same for all screens, so that the clock of
-- the lesson is the same everywhere. '': the words without a voice. rate: how quickly he goes through the lesson (the human teacher: "slower").
-- held: the step after which he already waited once for a student who was writing an answer. praised: the step whose answer he already spoke about before the class.
create table classroom.talk (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, session_id uuid not null unique,
  spoken text not null default '' check (spoken ~ '^(school/[a-z0-9-]{1,40}/try-[0-9]{1,4}/)?$'),
  rate double precision not null default 1 check (rate between 0.6 and 1.2), held text not null default '', praised text not null default '');
select core.protect('classroom.talk'), core.link('classroom.talk', 'session_id', 'core.session', 'cascade');

-- What a student answered to a question that he put to the class. right_: true, false, or null when nobody can say it for certain. A second try takes the place of the first.
-- No sound is kept: a spoken answer only as what was understood.
create table classroom.answer (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, session_id uuid not null, person_id uuid not null,
  step text not null check (length(step) <= 40), way text not null check (way in ('voice', 'text', 'choice')), text text not null check (length(text) between 1 and 300),
  right_ boolean, tries int not null default 1, at timestamptz not null default clock_timestamp(), unique (session_id, person_id, step));
select core.protect('classroom.answer'), core.link('classroom.answer', 'session_id', 'core.session', 'cascade'), core.link('classroom.answer', 'person_id', 'core.person', 'cascade');
