-- Links to other school software (module 11, tasks 11.1 and 11.2, PDF section 14).
-- Keys for other programs: only the hash of a key is kept, never the key. The ids of another program (OneRoster sourcedId) for people, classes, years and the school.
-- The settings of Google and Microsoft, prepared: nothing is sent anywhere until a school has an account there.
create schema links;
grant usage on schema links to school_app, school_door;

-- A key for another program. hash: SHA-256 of the whole key (32 random bytes); the key is shown once when it is made and kept nowhere.
-- prefix: its first signs, so that the office recognises it in the list. scopes: what it may read. per_minute: how many calls in one minute.
-- made_by is a person of the school or UAvatar's own admin: no link, the name is kept beside it. Each use counts, and stands in core.audit.
create table links.key (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  name text not null check (length(name) between 1 and 80),
  prefix text not null check (prefix ~ '^uak_[0-9A-Za-z_-]{6}$'),
  hash text not null unique check (hash ~ '^[0-9a-f]{64}$'),
  scopes text[] not null check (cardinality(scopes) > 0 and scopes <@ array['classes.read', 'students.read', 'teachers.read', 'oneroster.read']),
  per_minute int not null default 60 check (per_minute between 1 and 600),
  expires_at timestamptz not null,
  made_by uuid, made_by_name text not null default '', made_at timestamptz not null default clock_timestamp(),
  revoked_at timestamptz, revoked_by_name text not null default '', revoked_why text not null default '' check (revoked_why in ('', 'office', 'in_address')),
  last_used_at timestamptz, uses bigint not null default 0, minute timestamptz, in_minute int not null default 0,
  practice boolean not null default false);
select core.protect('links.key');
-- The school sees its keys and counts their use, but never reads a hash. Only the door finds a key by its hash.
revoke select, update on links.key from school_app;
grant select (id, school_id, name, prefix, scopes, per_minute, expires_at, made_by, made_by_name, made_at, revoked_at, revoked_by_name, revoked_why,
              last_used_at, uses, minute, in_minute, practice, changed_at) on links.key to school_app;
grant update (revoked_at, revoked_by_name, revoked_why, last_used_at, uses, minute, in_minute) on links.key to school_app;
create policy door on links.key for select to school_door using (true);
grant select on links.key to school_door;

-- The id that another program gives a student, a class, a school year or the school itself (OneRoster: sourcedId).
-- It comes in with a list and goes out again unchanged; without one, the U Avatar ID goes out. Exactly one of the three columns, or none for the school.
create table links.outside (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  person_id uuid, class_id uuid, year_id uuid,
  kind text not null generated always as (case when person_id is not null then 'person' when class_id is not null then 'class' when year_id is not null then 'year' else 'school' end) stored,
  sourced_id text not null check (length(sourced_id) between 1 and 255 and sourced_id !~ '[[:cntrl:]]'),
  check (num_nonnulls(person_id, class_id, year_id) <= 1),
  unique (school_id, kind, sourced_id));
create unique index on links.outside (school_id) where kind = 'school';
create unique index on links.outside (person_id) where person_id is not null;
create unique index on links.outside (class_id) where class_id is not null;
create unique index on links.outside (year_id) where year_id is not null;
select core.protect('links.outside'), core.link('links.outside', 'person_id', 'core.person', 'cascade'), core.link('links.outside', 'class_id', 'core.class', 'cascade'),
  core.link('links.outside', 'year_id', 'core.year', 'cascade');

-- Google Workspace for Education and Microsoft 365 of a school: the settings, prepared. state stays 'account_needed' until the owner has made the free developer entries;
-- the secret of such an entry never stands here, it goes into the key store. Nothing of this is sent anywhere in this version.
create table links.account (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  provider text not null check (provider in ('google', 'microsoft')),
  domain text not null default '' check (domain = '' or domain ~ '^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$'),
  tenant text not null default '' check (tenant = '' or tenant ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'),
  client_id text not null default '' check (length(client_id) <= 200 and client_id !~ '[[:cntrl:][:space:]]'),
  sign_in boolean not null default false, rosters boolean not null default false, classes boolean not null default false,
  state text not null default 'account_needed' check (state in ('account_needed')),
  saved_by_name text not null default '', saved_at timestamptz,
  unique (school_id, provider));
select core.protect('links.account');
