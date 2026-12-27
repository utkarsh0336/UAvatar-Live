-- A reason may hold a digit: "no_module1". On a PC without module 1 the page of the servers was an error, because the database refused that word.
alter table machines.state drop constraint state_why_check, add constraint state_why_check check (why ~ '^[a-z0-9_]{0,40}$');
alter table machines.alarm drop constraint alarm_why_check, add constraint alarm_why_check check (why ~ '^[a-z0-9_]{0,40}$');
