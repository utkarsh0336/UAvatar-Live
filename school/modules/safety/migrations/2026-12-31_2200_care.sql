-- What the pages "Privacy & Consent" of a school and "Security & Audit" of UAvatar need beside the log and the clean-up (PDF 9.3, 9.5).

-- What a school lets the AI do. No row: allowed. safety.may reads it at each use, so a switch works at once.
create table safety.may (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, what text not null check (what in ('teach', 'listen', 'marks', 'parents')),
  is_on boolean not null, by_name text not null default '', at timestamptz not null default clock_timestamp(), unique (school_id, what));
select core.protect('safety.may');

-- What a parent asked the school for: a copy of everything, a correction, or to delete it all. 30 days. A deletion needs two people: the office of the school (agreed) and UAvatar.
-- uid stays when the person is gone: the row proves that it was done, without a name.
create table safety.request (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid, uid text not null,
  kind text not null check (kind in ('copy', 'correct', 'delete')), state text not null default 'open' check (state in ('open', 'agreed', 'done', 'refused')),
  asked_on date not null default current_date, by_name text not null default '', agreed_by text not null default '', agreed_at timestamptz, closed_by text not null default '', closed_at timestamptz,
  practice boolean not null default false, check (state <> 'agreed' or kind = 'delete'));
select core.protect('safety.request'), core.link('safety.request', 'person_id', 'core.person', 'set null');

-- What went wrong, written down by UAvatar: found, stopped, the school told, closed with what is done so that it does not happen again. Never a name of a student.
create table safety.incident (id uuid primary key default core.uuid7(), kind text not null check (kind in ('seen', 'lost', 'account', 'other')), school_id uuid references core.school on delete set null,
  words text not null check (length(words) between 1 and 600), found_at timestamptz not null default clock_timestamp(), by_name text not null default '',
  stopped_at timestamptz, told_at timestamptz, closed_at timestamptz, lesson text not null default '' check (length(lesson) <= 600), practice boolean not null default false,
  check (closed_at is null or (stopped_at is not null and told_at is not null and lesson <> '')));
alter table safety.incident enable row level security;
alter table safety.incident force row level security;
create policy platform on safety.incident for all to school_platform using (true) with check (true);
grant select, insert, update on safety.incident to school_platform;
