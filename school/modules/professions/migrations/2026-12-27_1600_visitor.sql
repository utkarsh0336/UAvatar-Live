-- Module 13, task 13.6: the open calls of the demo class get a database role of their own. Whatever a visitor sends, this role reaches this one table and nothing else:
-- no school, no person, no log of UAvatar. It may also delete: rows older than visits.KEEP_DAYS go.
do $$ begin
  if not exists (select from pg_roles where rolname = 'school_visitor') then create role school_visitor nologin nobypassrls; end if;
end $$;
grant usage on schema core, professions to school_visitor;  -- core only for core.uuid7(), the number of a new row; no table of core is given
grant select, insert, delete, update (ended_at, steps, questions) on professions.visit to school_visitor;
revoke all on professions.visit from school_platform;
revoke all on schema professions from school_platform;
