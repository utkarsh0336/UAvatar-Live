-- Whether somebody looks at the lesson (module 10, task 10.3). Only the yes of the school's office for one class stands in a table, beside the one for counting. No row: off.
-- What a device says about its own student ("looks away") and how often somebody was reminded is never written down: it lives in the memory of the service, for the lesson only
-- (school/modules/camera/attention.py, NOW).
create table camera.attention_yes (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, class_id uuid not null unique,
  is_on boolean not null default false, why text not null default '' check (length(why) <= 300), person_id uuid, at timestamptz not null default clock_timestamp(),
  check (not is_on or length(btrim(why)) >= 3));
select core.protect('camera.attention_yes'), core.link('camera.attention_yes', 'class_id', 'core.class', 'cascade'), core.link('camera.attention_yes', 'person_id', 'core.person', 'set null');
