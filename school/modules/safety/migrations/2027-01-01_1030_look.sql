-- What a yes of a school to UAvatar's question (um.asked, the same id) has opened: one class, one lesson, how often it was looked at, and whether the school ended it early.
create table safety.look (id uuid primary key, school_id uuid not null references core.school, class_id uuid, lesson_id uuid, about text not null default '',
  seen int not null default 1, ended_at timestamptz, ended_name text);
select core.protect('safety.look'), core.link('safety.look', 'class_id', 'core.class', 'cascade'), core.link('safety.look', 'lesson_id', 'core.session', 'cascade');
revoke delete on safety.look from school_app;
