-- Module 5: the wall of the schools speaks first. A change of school_id is left to core.protect (it refuses it), so that its answer stays the same for every table.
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
  if tg_op = 'UPDATE' and new.school_id is distinct from old.school_id then
    return new;  -- core.protect refuses it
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
