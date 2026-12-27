-- Module 12: plans, licences, switches and invoices. They belong to UAvatar, not to a school: only the role school_platform writes them,
-- and the service of a school reads its own rows and nothing else. The policies are written by hand, because core.protect would let a school change its own licence.
create schema licences;
grant usage on schema licences to school_app, school_platform;

-- A plan: what is in it and its limits. Its price lives only in the database, never in git. Until the owner says otherwise: A, B and C with the price 0,
-- in XTS, the ISO code that is kept for tests (no money at all).
create table licences.plan (id uuid primary key default core.uuid7(), code text not null unique check (code ~ '^[A-Z0-9][A-Z0-9_-]{0,19}$'),
  name text not null check (name <> '' and length(name) <= 80), price numeric(12, 2) not null default 0 check (price >= 0), currency char(3) not null default 'XTS' check (currency ~ '^[A-Z]{3}$'),
  functions text[] not null default '{}', hours_month int check (hours_month between 1 and 744), active boolean not null default true,
  made_at timestamptz not null default now(), changed_at timestamptz not null default clock_timestamp());

-- A licence: which school, which plan, from when until when, for how many students. ended_on: ended early by hand.
create table licences.licence (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, plan_id uuid not null references licences.plan,
  starts_on date not null, ends_on date not null check (ends_on >= starts_on), ended_on date check (ended_on is null or ended_on >= starts_on), seats int not null check (seats between 1 and 1000000),
  note text not null default '' check (length(note) <= 300), made_at timestamptz not null default now(), made_by uuid, changed_at timestamptz not null default clock_timestamp(), unique (school_id, id));
create index on licences.licence (school_id, starts_on);

-- A function of a school that UAvatar switches on or off. No row: off.
create table licences.switch (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, key text not null check (key ~ '^[a-z_]{2,30}$'),
  is_on boolean not null default false, changed_at timestamptz not null default clock_timestamp(), changed_by uuid, unique (school_id, key));

-- Invoices: numbers one after the other, without a gap (licences.counter, in the same transaction). Never deleted. Paid is marked by hand: no payment company.
create table licences.counter (year int primary key, last int not null check (last > 0));
create table licences.invoice (id uuid primary key default core.uuid7(), number text not null unique, year int not null, n int not null, unique (year, n),
  school_id uuid not null references core.school, licence_id uuid not null, foreign key (school_id, licence_id) references licences.licence (school_id, id),
  issued_on date not null default current_date, period_from date not null, period_to date not null check (period_to >= period_from),
  currency char(3) not null check (currency ~ '^[A-Z]{3}$'), lines jsonb not null, total numeric(14, 2) not null check (total >= 0), practice boolean not null,
  paid_on date, paid_note text not null default '' check (length(paid_note) <= 200), marked_by uuid, made_at timestamptz not null default now(), made_by uuid);
create index on licences.invoice (school_id, issued_on);

alter table licences.plan enable row level security;
alter table licences.plan force row level security;
alter table licences.licence enable row level security;
alter table licences.licence force row level security;
alter table licences.switch enable row level security;
alter table licences.switch force row level security;
alter table licences.counter enable row level security;
alter table licences.counter force row level security;
alter table licences.invoice enable row level security;
alter table licences.invoice force row level security;

create policy platform on licences.plan for all to school_platform using (true) with check (true);
create policy platform on licences.licence for all to school_platform using (true) with check (true);
create policy platform on licences.switch for all to school_platform using (true) with check (true);
create policy platform on licences.counter for all to school_platform using (true) with check (true);
create policy platform on licences.invoice for all to school_platform using (true) with check (true);
-- A school reads its own licences, switches and invoices, and only the plans of its own licences.
create policy own_school on licences.licence for select to school_app using (school_id = core.this_school());
create policy own_school on licences.switch for select to school_app using (school_id = core.this_school());
create policy own_school on licences.invoice for select to school_app using (school_id = core.this_school());
create policy own_plan on licences.plan for select to school_app using (exists (select from licences.licence l where l.plan_id = plan.id));

grant select, insert, update on licences.plan, licences.licence, licences.switch, licences.counter to school_platform;
grant select, insert on licences.invoice to school_platform;
grant update (paid_on, paid_note, marked_by) on licences.invoice to school_platform;
grant select on licences.plan, licences.licence, licences.switch, licences.invoice to school_app;

-- Use, counted for UAvatar: numbers only, never a name, a mark or an answer. The role school_platform cannot read people or sessions itself.
create function licences.usage(since timestamptz) returns table (school_id uuid, students int, teachers int, classes int, sessions int, minutes int, last_session timestamptz)
  language sql stable security definer set search_path = core, pg_temp as $$
  select s.id,
    (select count(*) from core.person p where p.school_id = s.id and p.kind = 'student' and p.left_on is null)::int,
    (select count(distinct r.person_id) from core.role r join core.person p on p.id = r.person_id where r.school_id = s.id and r.role = 'teacher' and p.left_on is null)::int,
    (select count(*) from core.class k where k.school_id = s.id)::int,
    (select count(*) from core.session x where x.school_id = s.id and x.started_at >= since)::int,
    (select coalesce(round(sum(extract(epoch from (coalesce(x.ended_at, least(now(), x.started_at + interval '4 hours')) - x.started_at)) / 60)), 0) from core.session x
      where x.school_id = s.id and x.started_at >= since)::int,
    (select max(x.started_at) from core.session x where x.school_id = s.id)
  from core.school s
$$;
-- Lessons with the avatar and their minutes, month by month, for one school.
create function licences.months(school uuid, n int) returns table (month date, sessions int, minutes int)
  language sql stable security definer set search_path = core, pg_temp as $$
  select m::date, count(x.id)::int,
    coalesce(round(sum(extract(epoch from (coalesce(x.ended_at, least(now(), x.started_at + interval '4 hours')) - x.started_at)) / 60)), 0)::int
  from generate_series(date_trunc('month', now()) - make_interval(months => greatest(least(n, 24), 1) - 1), date_trunc('month', now()), interval '1 month') m
  left join core.session x on x.school_id = school and x.started_at >= m and x.started_at < m + interval '1 month'
  group by m order by m
$$;
revoke all on function licences.usage(timestamptz), licences.months(uuid, int) from public;
grant execute on function licences.usage(timestamptz), licences.months(uuid, int) to school_platform;
