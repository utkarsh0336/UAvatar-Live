-- The links that work by themselves: lists each night (OneRoster over the line), Moodle and other programs that speak LTI 1.3, sign-in with Google and Microsoft, Google Classroom and
-- Microsoft Teams, and the marks that go back. Every secret of another program stands here sealed (school/modules/links/sealed.py); its key lies outside the database.

-- A key may also write: students (name, e-mail, here or gone) and who sits in which class. How much in one day has an end, so that a program gone wrong cannot change a whole school.
alter table links.key drop constraint key_scopes_check, add constraint key_scopes_check
  check (cardinality(scopes) > 0 and scopes <@ array['classes.read', 'students.read', 'teachers.read', 'oneroster.read', 'students.write', 'seats.write']);
alter table links.key add column writes_a_day int not null default 200 check (writes_a_day between 1 and 5000), add column wrote_on date, add column wrote int not null default 0;
grant select (writes_a_day, wrote_on, wrote), update (wrote_on, wrote) on links.key to school_app;

-- Where a school's own program gives its lists (OneRoster 1.2 or 1.1 over the line). accepted_at: the office has looked at a whole list and brought it in; before that nothing comes by itself.
-- most_gone: a run that would take away more people than this stops and waits for the office. changes_at: only what changed since then is asked for.
create table links.source (
  id uuid primary key default core.uuid7(), school_id uuid not null unique references core.school,
  address text not null check (length(address) between 10 and 2000), token_address text not null default '' check (length(token_address) <= 2000),
  client_id text not null default '' check (length(client_id) <= 255), secret text not null default '', org text not null default '' check (length(org) <= 255),
  staff boolean not null default false, parents boolean not null default false, marks_back boolean not null default false, nightly boolean not null default false,
  most_gone int not null default 10 check (most_gone between 0 and 500), practice boolean not null default false,
  accepted_at timestamptz, accepted_by_name text not null default '', changes_at timestamptz, full_at timestamptz,
  saved_by_name text not null default '', saved_at timestamptz not null default clock_timestamp());
select core.protect('links.source');

-- Each time the lists were asked for: numbers only, no name. stopped: more people than allowed would have gone, or a question is open; the office looks.
create table links.run (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, at timestamptz not null default clock_timestamp(), ended_at timestamptz,
  how text not null check (how in ('look', 'hand', 'night')), whole boolean not null default true,
  state text not null default 'running' check (state in ('running', 'good', 'nothing', 'stopped', 'failed')), code text not null default '' check (length(code) <= 40),
  counts jsonb not null default '{}', by_name text not null default '');
select core.protect('links.run');

-- A program that opens our lessons and quizzes from a course (LTI 1.3), such as the school's Moodle. First only its name; the values come from the program after ours were typed there.
create table links.lti (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, name text not null check (length(name) between 1 and 80),
  issuer text not null default '' check (length(issuer) <= 500), client_id text not null default '' check (length(client_id) <= 255), deployments text[] not null default '{}' check (cardinality(deployments) <= 20),
  auth_url text not null default '' check (length(auth_url) <= 2000), token_url text not null default '' check (length(token_url) <= 2000), keys_url text not null default '' check (length(keys_url) <= 2000),
  trust_email boolean not null default false, is_on boolean not null default true, practice boolean not null default false,
  asked text not null default '' check (length(asked) <= 255), saved_by_name text not null default '', saved_at timestamptz not null default clock_timestamp(), used_at timestamptz);
select core.protect('links.lti');
create policy door on links.lti for select to school_door using (true);
grant select on links.lti to school_door;

-- The key with which we sign for these programs. The public half is read by everybody, the private one is sealed. An old key stays readable for a while after a new one was made.
create table links.own_key (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, kid text not null, public jsonb not null, private text not null,
  made_at timestamptz not null default clock_timestamp(), ended_at timestamptz, unique (school_id, kid));
select core.protect('links.own_key');
create policy door on links.own_key for select to school_door using (true);
grant select (id, school_id, kid, public, made_at, ended_at) on links.own_key to school_door;

-- Who somebody of another program is here. subject: the name that the program gives him, not his e-mail. how: by the number of the lists, by an e-mail that the program vouches for,
-- or because the person has signed in here once himself.
create table links.known (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, program text not null check (program in ('lti', 'google', 'microsoft')),
  lti_id uuid, subject text not null check (length(subject) between 1 and 255), person_id uuid not null, how text not null check (how in ('list', 'email', 'self')), at timestamptz not null default clock_timestamp(),
  check ((program = 'lti') = (lti_id is not null)), unique nulls not distinct (school_id, program, lti_id, subject));
select core.protect('links.known'), core.link('links.known', 'lti_id', 'links.lti', 'cascade'), core.link('links.known', 'person_id', 'core.person', 'cascade');

-- A step that was begun in another program or before a sign-in and is not over: it counts once and for some minutes. token, nonce and browser are hashes.
-- verifier: the other half of PKCE, needed in the clear for one question and then deleted with the row. Only the door reads and writes it.
create table links.step (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school on delete cascade, token text not null unique, kind text not null check (kind in ('lti', 'signin', 'grant', 'arrive', 'choose', 'back')),
  about uuid, browser text not null default '', nonce text not null default '', verifier text not null default '', data jsonb not null default '{}', ends timestamptz not null);
select core.protect('links.step');
revoke all on links.step from school_app;
drop trigger mark_gone on links.step; -- a classroom box never holds one
create policy door on links.step for all to school_door using (true) with check (true);
grant select, insert, delete on links.step to school_door;
create index on links.step (ends);

-- Sign-in with Google and Microsoft: the secret of the entry there, sealed, and the practice sign-in of a PC.
alter table links.account drop constraint account_state_check, add constraint account_state_check check (state in ('account_needed', 'ready', 'practice'));
alter table links.account add column secret text not null default '';
create policy door on links.account for select to school_door using (true);
grant select (id, school_id, provider, domain, tenant, client_id, secret, sign_in, classes, state) on links.account to school_door;

-- UAvatar's own entry at Google and at Microsoft, once for all schools (a school may have one of its own in links.account). It belongs to no school: only UAvatar's admin writes it, and the door
-- reads it when somebody signs in. A school has no right on it at all.
create table links.client (
  id uuid primary key default core.uuid7(), provider text not null unique check (provider in ('google', 'microsoft')), client_id text not null check (length(client_id) between 1 and 200),
  secret text not null check (secret <> ''), saved_by_name text not null default '', saved_at timestamptz not null default clock_timestamp());
alter table links.client enable row level security;
alter table links.client force row level security;
create policy ours on links.client for all to school_platform using (true) with check (true);
create policy door on links.client for select to school_door using (true);
grant usage on schema links to school_platform;
grant select, insert, update, delete on links.client to school_platform;
grant select (provider, client_id, secret) on links.client to school_door;

-- A teacher let UAvatar work in his Google Classroom or his Teams: the sealed refresh token, and for what exactly.
create table links.permit (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, provider text not null check (provider in ('google', 'microsoft')), person_id uuid not null,
  refresh text not null, scopes text not null default '', practice boolean not null default false, made_at timestamptz not null default clock_timestamp(), used_at timestamptz, unique (provider, person_id));
select core.protect('links.permit'), core.link('links.permit', 'person_id', 'core.person', 'cascade');

-- Which course there is which class here, and what was put into it.
create table links.course (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, provider text not null check (provider in ('google', 'microsoft')), person_id uuid not null,
  course text not null check (length(course) between 1 and 255), name text not null default '' check (length(name) <= 255), class_id uuid not null, at timestamptz not null default clock_timestamp(),
  unique (school_id, provider, course));
select core.protect('links.course'), core.link('links.course', 'person_id', 'core.person', 'cascade'), core.link('links.course', 'class_id', 'core.class', 'cascade');

-- One place in another program that leads to a quiz or a lesson of ours: an activity in a Moodle course (lti_id), or an assignment in Classroom or Teams (course_id).
-- marks_to: the address for the marks that the program gave (LTI), or the number of the assignment.
create table links.place (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, lti_id uuid, course_id uuid, outside_id text not null check (length(outside_id) between 1 and 255),
  what text not null check (what in ('quiz', 'lesson')), thing_id uuid not null, title text not null default '' check (length(title) <= 255), marks_to text not null default '' check (length(marks_to) <= 2000),
  link text not null default '' check (length(link) <= 2000), at timestamptz not null default clock_timestamp(), check (num_nonnulls(lti_id, course_id) = 1), unique nulls not distinct (school_id, lti_id, course_id, outside_id));
select core.protect('links.place'), core.link('links.place', 'lti_id', 'links.lti', 'cascade'), core.link('links.place', 'course_id', 'links.course', 'cascade');

-- A mark that goes back: to a place above, or to the school's own program (place_id empty). One row for each student and quiz; a corrected mark goes again.
create table links.mark (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, place_id uuid, quiz_id uuid not null, person_id uuid not null,
  points numeric(8, 2) not null check (points >= 0), out_of numeric(8, 2) not null check (out_of > 0), state text not null default 'waits' check (state in ('waits', 'sent', 'failed')),
  tries int not null default 0, code text not null default '' check (length(code) <= 40), next_at timestamptz not null default now(), sent_at timestamptz,
  unique nulls not distinct (school_id, place_id, quiz_id, person_id));
select core.protect('links.mark'), core.link('links.mark', 'place_id', 'links.place', 'cascade'), core.link('links.mark', 'person_id', 'core.person', 'cascade');
create index on links.mark (school_id, state, next_at);
