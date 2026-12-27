-- Module 15: what its very first version counted and wrote about module 1's service came from a wrong rule ("does not run" was an outage, although that is normal on this PC).
-- That version was only on the PCs of the builders. Its numbers and alarms said nothing true, so they go; the practice alarm says now what an alarm of that service is: it fell.
delete from machines.day where what = 'trainer';
delete from machines.alarm where not practice and about = 'trainer' and why = 'trainer_off';
update machines.alarm set why = 'trainer_fell' where practice and about = 'trainer' and why = 'trainer_off';
