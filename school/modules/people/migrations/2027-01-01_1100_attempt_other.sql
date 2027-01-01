-- Wrong tries at other doors than the sign-in of a person count in the same place: box = the code that makes a PC a classroom box (people.slow).
alter table people.attempt drop constraint attempt_step_check;
alter table people.attempt add constraint attempt_step_check check (step in ('password', 'factor', 'start', 'box'));
