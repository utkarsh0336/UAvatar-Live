-- The school year that counts today: the one that runs, else the next one, else the last one. A school that has moved its classes up already has the classes of two years side by side,
-- and a page shows those of this year: `where k.year_id = masters.this_year()`.
create function masters.this_year() returns uuid language sql stable as $$
  select y.id from core.year y join core.school z on z.id = y.school_id cross join lateral (select (now() at time zone z.time_zone)::date as day) d where y.school_id = core.this_school()
  order by d.day between y.starts_on and y.ends_on desc, y.starts_on > d.day desc, case when y.starts_on > d.day then y.starts_on end, y.starts_on desc limit 1 $$;
grant execute on function masters.this_year() to school_app;
