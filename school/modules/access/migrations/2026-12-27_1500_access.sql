-- Module 8: the help each person chose for seeing, hearing, reading and time (PDF A1.1 to A1.4). One row per person; without a row nothing is changed.
-- Which help a student uses can say something about his health. So a second wall stands here beside the wall between schools:
-- only the person himself writes his row; he and the teachers of his classes read it. No reason is asked or stored, and no report shows it.
create schema access;
grant usage on schema access to school_app;

create table access.setting (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  captions boolean not null default true,                    -- captions of everything he says
  caption_size numeric(3, 2) not null default 1 check (caption_size in (1, 1.25, 1.5, 2)),
  caption_colour text not null default 'light' check (caption_colour in ('light', 'yellow', 'dark')),
  caption_place text not null default 'bottom' check (caption_place in ('bottom', 'top')),
  caption_sounds boolean not null default true,              -- a visible sign for each sound that matters
  caption_read boolean not null default false,               -- a screen reader reads the captions too (off: it never speaks over him)
  text_size numeric(3, 2) not null default 1 check (text_size in (1, 1.25, 1.5, 2)),
  contrast boolean not null default false,
  more_time numeric(3, 2) default 1 check (more_time in (1, 1.5, 2)), -- null: no time limit at all
  speech numeric(3, 2) not null default 1 check (speech in (0.7, 0.85, 1)),
  simple boolean not null default false,
  answer_by text[] not null default '{voice,text,picture}' check (cardinality(answer_by) between 1 and 3 and answer_by <@ '{voice,text,picture}'::text[]),
  unique (school_id, person_id));
select core.protect('access.setting'), core.link('access.setting', 'person_id', 'core.person', 'cascade');

-- A teacher of one of his classes: in charge of it, or teaching in it. Not the office, not a parent: the PDF gives them no reason to know it.
create function access.teaches(student uuid) returns boolean language sql stable as $$
  select exists (select from core.class_student s join core.class k on k.id = s.class_id
                 where s.person_id = student and (k.in_charge = core.this_person()
                   or exists (select from core.teaches t where t.class_id = k.id and t.person_id = core.this_person()))) $$;

-- The second wall, in the database itself. Restrictive: it holds together with the wall between schools of core.protect.
-- Work without a person (core.this_person() is null, db.school_by_id) may read, so that a timer of module 5 can still give the extra time at night.
create policy he_and_his_teachers_read on access.setting as restrictive for select to school_app
  using (person_id = core.this_person() or core.this_person() is null or access.teaches(person_id));
create policy only_he_writes on access.setting as restrictive for insert to school_app with check (person_id = core.this_person());
-- A change of a row that one may read but not write is refused with an error, not passed over in silence (school/modules/people/tests/test_wall.py).
create policy only_he_changes on access.setting as restrictive for update to school_app
  using (person_id = core.this_person() or core.this_person() is null or access.teaches(person_id)) with check (person_id = core.this_person());
create policy only_he_deletes on access.setting as restrictive for delete to school_app using (person_id = core.this_person());
