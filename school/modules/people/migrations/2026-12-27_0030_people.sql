-- Sign-in (module 3, task 3.2). Kept are only hashes, and the key of the phone app encrypted with a key that is not in the database:
-- never a password, a code or a second factor in plain text.
create schema people;
grant usage on schema people to school_app, school_door, school_platform;

-- How a person of a school signs in. The row is made when the office gives a card or an invitation with a start code.
-- password: scrypt; factor: the key of the phone app, encrypted (school/modules/people/guard.py); factor_step: the last 30 seconds whose code was used, so a code counts once;
-- spare: the hashes of the spare codes that are left; start_code: the hash of the code on the card or in the invitation, valid once until start_until.
create table people.secret (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null unique,
  password text not null default '', password_at timestamptz,
  factor text not null default '', factor_on boolean not null default false, factor_step bigint not null default 0, spare text[] not null default '{}',
  start_code text not null default '', start_until timestamptz, start_by uuid,
  signed_in_at timestamptz);
select core.protect('people.secret'), core.link('people.secret', 'person_id', 'core.person', 'cascade'), core.link('people.secret', 'start_by', 'core.person', 'set null');
-- The school sees whether a person can sign in, and gives start codes. It never reads a hash or a key, and never sets a password.
revoke select, update on people.secret from school_app;
grant select (id, school_id, person_id, password_at, factor_on, start_until, start_by, signed_in_at, changed_at) on people.secret to school_app;
grant update (start_code, start_until, start_by) on people.secret to school_app;
-- The door checks the sign-in of every school.
create policy door on people.secret for all to school_door using (true) with check (true);
grant select, update on people.secret to school_door;

-- The same for the people of UAvatar itself, who belong to no school. Only the door reads and writes it.
create table people.platform_secret (
  id uuid primary key references core.platform_person on delete cascade,
  password text not null default '', password_at timestamptz,
  factor text not null default '', factor_on boolean not null default false, factor_step bigint not null default 0, spare text[] not null default '{}',
  start_code text not null default '', start_until timestamptz,
  signed_in_at timestamptz, changed_at timestamptz not null default clock_timestamp());
create trigger mark_change before update on people.platform_secret for each row execute function core.mark_change();
alter table people.platform_secret enable row level security;
alter table people.platform_secret force row level security;
create policy door on people.platform_secret for all to school_door using (true) with check (true);
grant select, update on people.platform_secret to school_door;

-- Who is signed in. token is the hash of the cookie, never the cookie itself. step 'factor' and 'enrol': the password was right, the second factor is still missing.
-- school_id is empty for the people of UAvatar. Only the door reads and writes it.
create table people.session (
  token text primary key, person_id uuid not null, school_id uuid, factors int not null check (factors in (1, 2)),
  step text not null default 'in' check (step in ('in', 'factor', 'enrol')),
  started timestamptz not null default clock_timestamp(), seen timestamptz not null default clock_timestamp(), ends timestamptz not null, address text not null default '');
create index on people.session (person_id);
alter table people.session enable row level security;
alter table people.session force row level security;
create policy door on people.session for all to school_door using (true) with check (true);
grant select, insert, update, delete on people.session to school_door;

-- Every try to sign in, right or wrong: to slow down guessing, for the person and for the address. login is a keyed hash of what was typed
-- (somebody may type the password into the name field). Only the door reads and writes it.
create table people.attempt (
  id uuid primary key default core.uuid7(), at timestamptz not null default clock_timestamp(), address text not null, login text not null,
  person_id uuid, school_id uuid, step text not null check (step in ('password', 'factor', 'start')), ok boolean not null);
create index on people.attempt (login, at);
create index on people.attempt (address, at);
alter table people.attempt enable row level security;
alter table people.attempt force row level security;
create policy door on people.attempt for all to school_door using (true) with check (true);
grant select, insert, delete on people.attempt to school_door;
