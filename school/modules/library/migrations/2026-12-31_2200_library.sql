-- The knowledge base: folders in folders, files, and which document an avatar may teach from (the owner's words of 31 December 2026: "like Google Drive").
-- What an avatar really knows stays in the schema knowledge, where only UAvatar's knowledge admin writes. Here lies what people collected, and what they asked for.
create schema library;
grant usage on schema library to school_app, school_platform;

-- What a school has: a folder, a file or the address of a web page. owner_id: a teacher's own material; empty: the school's.
create table library.item (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, parent uuid, owner_id uuid,
  kind text not null check (kind in ('folder', 'file', 'link')), name text not null check (name <> '' and length(name) <= 120),
  subject text not null default '' check (length(subject) <= 40), grade int check (grade between 0 and 13), language text not null default '' check (language in ('', 'en', 'he', 'ar')),
  format text not null default '' check (format in ('', 'pdf', 'word', 'powerpoint', 'picture', 'text')), file_name text not null default '', file_hash text not null default '', size bigint not null default 0,
  reading text not null default '' check (reading in ('', 'reading', 'read', 'unreadable')), -- of a file: whether its text could be read
  pages int not null default 0, begins text not null default '', outline jsonb not null default '[]', empty_pages int[] not null default '{}',
  about text not null default '' check (length(about) <= 1000), url text not null default '' check (length(url) <= 500),
  made_by uuid, by_name text not null default '', made_at timestamptz not null default now(),
  binned_at timestamptz, bin_root uuid, -- bin_root: what was put into the bin; everything inside went with it, and comes back with it
  check (kind <> 'file' or (format <> '' and file_hash <> '')), check (kind <> 'link' or url <> ''), check ((binned_at is null) = (bin_root is null)));
select core.protect('library.item'), core.link('library.item', 'parent', 'library.item', 'cascade'), core.link('library.item', 'owner_id', 'core.person', 'cascade'),
       core.link('library.item', 'made_by', 'core.person', 'set null');
create unique index one_name on library.item (school_id, coalesce(parent, owner_id, school_id), lower(name)) where binned_at is null;

-- A document that somebody of the school wants an avatar to teach from. state: 'office' waits for the school's office, 'uavatar' was handed in to UAvatar
-- (knowledge.proposal says what became of it), 'no' was refused by the office.
create table library.given (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, item_id uuid not null,
  avatar text not null check (avatar ~ '^[a-z0-9][a-z0-9_-]{0,63}$'), avatar_name text not null default '',
  state text not null check (state in ('office', 'uavatar', 'no')), asked_by uuid, asked_name text not null default '', asked_at timestamptz not null default now(),
  answered_by uuid, answered_name text not null default '', answered_at timestamptz, reason text not null default '' check (reason in ('', 'name', 'copy', 'class', 'wrong')),
  answer text not null default '' check (length(answer) <= 500), proposal_id uuid, unique (item_id, avatar));
select core.protect('library.given'), core.link('library.given', 'item_id', 'library.item', 'cascade'), core.link('library.given', 'asked_by', 'core.person', 'set null'),
       core.link('library.given', 'answered_by', 'core.person', 'set null');
create index on library.given (state);

-- What UAvatar has. It belongs to no school. shared: every school sees it; else nobody but UAvatar.
create table library.ours (
  id uuid primary key default core.uuid7(), parent uuid references library.ours on delete cascade, shared boolean not null default false,
  kind text not null check (kind in ('folder', 'file', 'link')), name text not null check (name <> '' and length(name) <= 120),
  subject text not null default '' check (length(subject) <= 40), grade int check (grade between 0 and 13), language text not null default '' check (language in ('', 'en', 'he', 'ar')),
  format text not null default '' check (format in ('', 'pdf', 'word', 'powerpoint', 'picture', 'text')), file_name text not null default '', file_hash text not null default '', size bigint not null default 0,
  reading text not null default '' check (reading in ('', 'reading', 'read', 'unreadable')),
  pages int not null default 0, begins text not null default '', outline jsonb not null default '[]', empty_pages int[] not null default '{}',
  about text not null default '' check (length(about) <= 1000), url text not null default '' check (length(url) <= 500),
  made_by uuid, by_name text not null default '', made_at timestamptz not null default now(), changed_at timestamptz not null default clock_timestamp(),
  binned_at timestamptz, bin_root uuid,
  book_id uuid, asked_avatar text not null default '', -- the book that knowledge made of it, once an avatar was to teach from it, and that avatar
  licence text not null default '', allowed_by text not null default '',
  check (kind <> 'file' or (format <> '' and file_hash <> '')), check (kind <> 'link' or url <> ''), check ((binned_at is null) = (bin_root is null)));
create index on library.ours (parent);
create unique index one_name_ours on library.ours (coalesce(parent, '00000000-0000-0000-0000-000000000000'::uuid), (case when parent is null then shared end), lower(name)) where binned_at is null;
create trigger mark_change before update on library.ours for each row execute function core.mark_change();
alter table library.ours enable row level security;
alter table library.ours force row level security;
grant select, insert, update, delete on library.ours to school_platform;
grant select on library.ours to school_app;
create policy uavatar on library.ours for all to school_platform using (true) with check (true);
create policy shared on library.ours for select to school_app using (shared and binned_at is null and core.this_school() is not null);
