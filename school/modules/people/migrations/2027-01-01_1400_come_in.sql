-- Another program may say who somebody is (people.come_in): such a sign-in is noted as "outside". And an account that the office has stopped stays stopped for it too.
alter table people.attempt drop constraint attempt_step_check;
alter table people.attempt add constraint attempt_step_check check (step in ('password', 'factor', 'start', 'box', 'outside'));
alter table people.secret add column stopped_at timestamptz;
