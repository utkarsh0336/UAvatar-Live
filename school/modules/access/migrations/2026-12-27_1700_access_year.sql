-- Module 8, second step: a teacher reads the help of his students only in the school year in which he teaches them, and only of students who are still here.
-- Before, the teacher of last year still read what a student chooses this year. The service asks the same function as the wall, so the two never differ.

-- The classes of this person, today: taught by him or in his charge, in the school year that runs on the school's own day.
create function access.my_class(class uuid) returns boolean language sql stable as $$
  select exists (select from core.class k join core.year y on y.id = k.year_id join core.school s on s.id = k.school_id
                 where k.id = my_class.class and (now() at time zone s.time_zone)::date between y.starts_on and y.ends_on
                   and (k.in_charge = core.this_person() or exists (select from core.teaches t where t.class_id = k.id and t.person_id = core.this_person()))) $$;

create or replace function access.teaches(student uuid) returns boolean language sql stable as $$
  select exists (select from core.class_student s join core.person p on p.id = s.person_id
                 where s.person_id = student and p.left_on is null and access.my_class(s.class_id)) $$;
