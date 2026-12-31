-- Which school asked for which link to another program: UAvatar sees what to prepare next. Nothing is sent anywhere with it.
create table links.wish (id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  kind text not null check (kind in ('google', 'teams', 'books', 'signin', 'moodle', 'lti')), by_name text not null default '', at timestamptz not null default clock_timestamp(), unique (school_id, kind));
select core.protect('links.wish');
