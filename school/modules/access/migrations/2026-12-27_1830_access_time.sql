-- Module 8, third step: since when a person has his "more time". A quiz that is over does not begin again because he chooses more time afterwards,
-- so module 7 asks when he chose it (access.more_time). Only a new choice of the time counts, not a change of the letters or the captions.
alter table access.setting add column more_time_at timestamptz not null default now();
alter table access.setting disable trigger user;
update access.setting set more_time_at = changed_at;
alter table access.setting enable trigger user;

create function access.time_chosen() returns trigger language plpgsql as $$
begin
  new.more_time_at := case when new.more_time is distinct from old.more_time then now() else old.more_time_at end;
  return new;
end $$;
create trigger time_chosen before update on access.setting for each row execute function access.time_chosen();
