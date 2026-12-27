-- Module 5, after review round 1.

-- An answer that comes late is kept, never dropped: made in time on a device without a line, or after the time or the closing. late: why it is late
-- (time, closed, handed_in); made_after: the seconds since the start that the service gave, as the device counted them. The teacher decides on it.
alter table learning.answer add column late text check (late in ('time', 'closed', 'handed_in')), add column made_after numeric(10, 1) check (made_after >= 0);

-- how = late: the machine's suggestion for a late answer, never final; the teacher decides.
do $$
declare
  name text;
begin
  for name in select conname from pg_constraint where conrelid = 'learning.mark'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%how%' loop
    execute format('alter table learning.mark drop constraint %I', name);
  end loop;
end $$;
alter table learning.mark add constraint mark_how_check check (how in ('key', 'sum', 'rubric', 'teacher', 'nobody', 'late')),
  add constraint mark_final_check check (final = (how in ('key', 'sum', 'teacher')));

-- A question is changed only while it is a draft that nobody used. After that the one change is approved -> withdrawn, in any number of steps:
-- never back to a draft, never a withdrawn one again, and a question that is in a quiz or a paper or has answers is never changed or deleted.
create or replace function learning.keep_question() returns trigger language plpgsql as $$
declare
  used boolean := exists (select from learning.quiz_question x where x.question_id = old.id) or exists (select from learning.answer a where a.question_id = old.id)
                  or exists (select from learning.paper_question p where p.question_id = old.id);
begin
  if tg_op = 'DELETE' then
    -- a school that leaves takes its whole bank along (the delete of core.school cascades here after its own row is gone)
    if (old.state <> 'draft' or used) and exists (select from core.school s where s.id = old.school_id) then
      raise exception 'A question that was approved or used is never deleted. Withdraw it.' using errcode = 'check_violation';
    end if;
    return old;
  end if;
  if old.state = 'draft' and not used then
    return new;
  end if;
  -- who made or approved it may become unknown (a person deleted: set null); nothing else changes
  if (to_jsonb(new) - 'state' - 'made_by' - 'approved_by') is distinct from (to_jsonb(old) - 'state' - 'made_by' - 'approved_by') then
    raise exception 'A question that was approved or used is never changed. Withdraw it and write a new one.' using errcode = 'check_violation';
  end if;
  if new.state is distinct from old.state and not (old.state = 'approved' and new.state = 'withdrawn') then
    raise exception 'An approved question can only be withdrawn, and a withdrawn one stays withdrawn.' using errcode = 'check_violation';
  end if;
  return new;
end $$;
drop trigger keep_question on learning.question;
create trigger keep_question before update or delete on learning.question for each row execute function learning.keep_question();
