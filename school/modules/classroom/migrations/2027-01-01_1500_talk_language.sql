-- The language in which the AI teacher gives this lesson. '': the lesson's own. The words come from languages.lesson.
alter table classroom.talk add column language text not null default '' check (language ~ '^([a-z]{2,3})?$');
