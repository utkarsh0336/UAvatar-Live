-- Module 18, masters (UMaster): what the lists of a school keep beyond the common tables of core.
-- The common tables themselves (school, person, role, guardian_of, year, subject, class, class_student, teaches, slot, avatar, device) are written by this module.
create schema masters;
grant usage on schema masters to school_app;

-- Who made an avatar: a person of this school. Empty for the avatars of UAvatar itself, such as Eitan.
-- The studio (module 19) may add the same column: whoever comes first adds it, the second one finds it there.
do $$ begin
  if not exists (select from pg_attribute where attrelid = 'core.avatar'::regclass and attname = 'made_by' and not attisdropped) then
    alter table core.avatar add column made_by uuid;
    perform core.link('core.avatar', 'made_by', 'core.person', 'set null');
  end if;
end $$;

-- What the school office keeps about its staff (HR). Rights and positions stay in core.role.
create table masters.staff (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null unique,
  job_title text not null default '', phone text not null default '', started_on date);
select core.protect('masters.staff'), core.link('masters.staff', 'person_id', 'core.person', 'cascade');

-- The curriculum: the topics of a subject in one grade, in their order (PDF 2.3: assign educational curricula).
create table masters.topic (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, subject_id uuid not null,
  grade int not null check (grade between 0 and 13), code text not null check (code ~ '^[a-z0-9_.-]+$'), name text not null check (name <> ''), place int not null default 0,
  unique (school_id, subject_id, grade, code));
select core.protect('masters.topic'), core.link('masters.topic', 'subject_id', 'core.subject', 'cascade');
