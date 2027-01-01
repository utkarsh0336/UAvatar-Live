-- The timetable of a real school. core.slot says what comes back every week; here stands what is different on one date: a lesson that is moved or does not take place,
-- a teacher who is away and who stands in, the holidays, and the terms of a year. masters.planned() puts it together: everybody who asks for a lesson on a date asks there.

-- The days without school: one day or a holiday of some weeks, for the whole school.
create table masters.free (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, name text not null check (name <> ''),
  from_on date not null, until_on date not null check (until_on >= from_on and until_on - from_on < 200));
select core.protect('masters.free');

-- The terms of a school year. As soon as a year has one, there is no school on the days between two terms.
create table masters.term (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, year_id uuid not null, name text not null check (name <> ''),
  starts_on date not null, ends_on date not null check (ends_on > starts_on), unique (year_id, name));
select core.protect('masters.term'), core.link('masters.term', 'year_id', 'core.year', 'cascade');

-- One lesson of the week on one date: it does not take place, or at another time.
create table masters.change (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, slot_id uuid not null, day date not null,
  kind text not null check (kind in ('cancelled', 'moved')), to_day date, to_starts time, check ((kind = 'moved') = (to_day is not null and to_starts is not null)), unique (slot_id, day));
select core.protect('masters.change'), core.link('masters.change', 'slot_id', 'core.slot', 'cascade');

-- A teacher is away from one day to another. One row for each class and subject of this teacher, all with the same `away`: who stands in there; nobody: these lessons do not take place.
create table masters.cover (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, away uuid not null, instead_of uuid not null, class_id uuid not null, subject_id uuid not null,
  person_id uuid, from_on date not null, until_on date not null check (until_on >= from_on and until_on - from_on < 200), check (person_id is distinct from instead_of));
select core.protect('masters.cover'), core.link('masters.cover', 'instead_of', 'core.person', 'cascade'), core.link('masters.cover', 'class_id', 'core.class', 'cascade'),
  core.link('masters.cover', 'subject_id', 'core.subject'), core.link('masters.cover', 'person_id', 'core.person', 'cascade');
create index on masters.cover (away);

-- The rights of who stands in: a row of core.teaches that counts only in its time. The wall below hides it before and afterwards from every call of every module, to the second and
-- without anybody having to take it away. during empty: for good, as all rows before.
alter table core.teaches add column during tstzmultirange;
create policy in_time on core.teaches as restrictive for select to school_app using (during is null or during @> now());

-- Keeps that row as masters.cover says. The days are those of the school's own clock.
create function masters.stand(school uuid, klass uuid, subject uuid, who uuid) returns void language plpgsql set search_path = masters, pg_temp as $$
declare times tstzmultirange;
begin
  select range_agg(tstzrange(c.from_on::timestamp at time zone z.time_zone, (c.until_on + 1)::timestamp at time zone z.time_zone)) into times
    from masters.cover c join core.school z on z.id = c.school_id where c.school_id = school and c.class_id = klass and c.subject_id = subject and c.person_id = who;
  if times is null then
    delete from core.teaches t where t.class_id = klass and t.subject_id = subject and t.person_id = who and t.during is not null;
  elsif exists (select from core.class k where k.id = klass) and exists (select from core.person p where p.id = who) then
    insert into core.teaches as t (school_id, class_id, subject_id, person_id, during) values (school, klass, subject, who, times)
      on conflict (class_id, subject_id, person_id) do update set during = excluded.during where t.during is not null; -- who teaches there anyway keeps that
  end if;
end $$;
revoke all on function masters.stand(uuid, uuid, uuid, uuid) from public;

create function masters.cover_rights() returns trigger language plpgsql security definer set search_path = masters, pg_temp as $$
begin
  if tg_op <> 'INSERT' and old.person_id is not null then perform masters.stand(old.school_id, old.class_id, old.subject_id, old.person_id); end if;
  if tg_op <> 'DELETE' and new.person_id is not null then perform masters.stand(new.school_id, new.class_id, new.subject_id, new.person_id); end if;
  return null;
end $$;
create trigger cover_rights after insert or update or delete on masters.cover for each row execute function masters.cover_rights();

-- Who stood in and now teaches there for good; and who taught there for good and now only stands in.
create function masters.for_good() returns trigger language plpgsql security definer set search_path = masters, pg_temp as $$
begin
  if tg_op = 'DELETE' then perform masters.stand(old.school_id, old.class_id, old.subject_id, old.person_id); return null; end if;
  delete from core.teaches t where t.class_id = new.class_id and t.subject_id = new.subject_id and t.person_id = new.person_id and t.during is not null;
  return new;
end $$;
create trigger for_good before insert on core.teaches for each row when (new.during is null) execute function masters.for_good();
create trigger for_good_ended after delete on core.teaches for each row when (old.during is null) execute function masters.for_good();

-- Every lesson of the timetable on the dates from since to until. happens: it takes place, with person_id as its teacher. state: usual; moved (here, from other_day); cover (somebody stands in for
-- regular_id); and those that do not: gone (moved to other_day), cancelled, away (nobody stands in), free (why: the name of the holiday; empty: between two terms).
create function masters.planned(since date, until date) returns table (day date, starts time, minutes int, slot_id uuid, class_id uuid, subject_id uuid, person_id uuid, regular_id uuid,
  state text, happens boolean, why text, other_day date, other_starts time) language sql stable set search_path = masters, pg_temp as $$
  with places as (
    select d::date as day, t.starts, t.id as slot_id, case c.kind when 'cancelled' then 'cancelled' when 'moved' then 'gone' else 'usual' end as state, c.to_day as other_day, c.to_starts as other_starts
    from generate_series(since, until, interval '1 day') d join core.slot t on t.weekday = extract(isodow from d) left join masters.change c on c.slot_id = t.id and c.day = d::date
    union all
    select c.to_day, c.to_starts, t.id, 'moved', c.day, t.starts
    from masters.change c join core.slot t on t.id = c.slot_id and t.weekday = extract(isodow from c.day) where c.kind = 'moved' and c.to_day between since and until),
  said as (
    select p.*, t.minutes, t.class_id, t.subject_id, t.person_id as regular_id, v.person_id as instead,
           case when p.state in ('cancelled', 'gone') then p.state when h.name is not null or n.outside then 'free' when v.id is null then p.state when v.person_id is null then 'away' else 'cover' end as now,
           coalesce(h.name, '') as why
    from places p join core.slot t on t.id = p.slot_id join core.class k on k.id = t.class_id join core.year y on y.id = k.year_id and p.day between y.starts_on and y.ends_on
      left join lateral (select f.name from masters.free f where p.day between f.from_on and f.until_on order by f.from_on, f.id limit 1) h on true
      left join lateral (select count(*) > 0 and not coalesce(bool_or(p.day between m.starts_on and m.ends_on), false) as outside from masters.term m where m.year_id = y.id) n on true
      left join masters.cover v on v.class_id = t.class_id and v.subject_id = t.subject_id and v.instead_of = t.person_id and p.day between v.from_on and v.until_on)
  select s.day, s.starts, s.minutes, s.slot_id, s.class_id, s.subject_id, coalesce(s.instead, s.regular_id), s.regular_id, s.now, s.now in ('usual', 'moved', 'cover'),
         case when s.now = 'free' then s.why else '' end, s.other_day, s.other_starts from said s
$$;
