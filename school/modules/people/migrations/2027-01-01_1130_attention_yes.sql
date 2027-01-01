-- A yes of its own: a camera may notice whether a student looks at the lesson (module 10, camera/attention.py). It is never part of the other answers, and in the EU and the EEA it is
-- not offered: the law there is strict about AI that watches students. The same list stands in camera/attention.py; tests/test_agreed.py compares them.
alter table people.agreed drop constraint agreed_yes_check, add constraint agreed_yes_check check (yes <@ array['voice', 'camera', 'history', 'photo', 'outside', 'attention']);

create function people.attention_possible(country text) returns boolean language sql immutable as $$
  select country <> all (array['AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE', 'NO', 'IS', 'LI'])
$$;

create function people.attention_only_where_possible() returns trigger language plpgsql as $$
begin
  if 'attention' = any(new.yes) and not (select people.attention_possible(country) from core.school where id = new.school_id) then
    raise check_violation using message = 'people.agreed: no yes to attention in the EU or the EEA';
  end if;
  return new;
end $$;
create trigger attention_only_where_possible before insert or update of yes on people.agreed for each row execute function people.attention_only_where_possible();

-- The invented parents of a practice school on a PC, once: so that it can be shown. A server has no such rows.
update people.agreed a set yes = yes || '{attention}' from core.school s where s.id = a.school_id and a.practice and a.back_at is null and people.attention_possible(s.country);
