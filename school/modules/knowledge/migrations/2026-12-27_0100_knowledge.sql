-- What an avatar knows: books and papers, their pages, sets of them, and which set is attached to which avatar (the owner's decision of 27 December 2026).
-- The wall is here too, not only in the service: only the role school_knowledge writes, and the service takes it only after rights.knowledge_admin().
-- A school (school_app) reads only approved books of sets that are attached to an avatar, and never a book of another school.
create schema knowledge;
do $$ begin
  if not exists (select from pg_roles where rolname = 'school_knowledge') then create role school_knowledge nologin nobypassrls; end if;
end $$;
grant usage on schema knowledge to school_knowledge, school_app;
grant usage on schema core to school_knowledge;
grant select, insert on core.platform_audit to school_knowledge;

-- A book, a paper, a presentation or a picture. A new version is a new row that `replaces` the old one; the old one stays until the new one is approved.
-- owner_school: empty for UAvatar's own books; filled for material that a teacher of that school proposed: only that school ever reads it.
create table knowledge.book (
  id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('B'),
  title text not null check (title <> '' and length(title) <= 200), subject text not null default '', grade int check (grade between 0 and 13), language text not null default 'en',
  kind text not null check (kind in ('pdf', 'word', 'powerpoint', 'picture', 'text')), file_name text not null default '', file_hash text not null, size bigint not null,
  pages int not null default 0, pages_read int not null default 0, problems text[] not null default '{}',
  first_page int not null default 1 check (first_page between 1 and 9999), -- the number printed on the first page of the file: a chapter of a book begins at page 126
  state text not null default 'reading' check (state in ('reading', 'read', 'unreadable', 'checked', 'approved', 'withdrawn')),
  version int not null default 1, replaces uuid references knowledge.book on delete set null,
  owner_school uuid references core.school, proposal_id uuid,
  licence text not null default '', allowed_by text not null default '',
  uploaded_by uuid not null, uploaded_at timestamptz not null default now(), checked_by uuid, checked_at timestamptz,
  approved_by uuid, approved_at timestamptz, withdrawn_at timestamptz,
  check (state <> 'approved' or (approved_at is not null and allowed_by <> '' and licence <> '')));
create index on knowledge.book (state);

-- One paragraph of one page. `cfg` is the dictionary of the language: english for English, simple for the others.
create table knowledge.passage (
  id uuid primary key default core.uuid7(), book_id uuid not null references knowledge.book on delete cascade,
  page int not null check (page >= 1), paragraph int not null check (paragraph >= 1), text text not null check (text <> ''),
  cfg regconfig not null default 'simple', words tsvector generated always as (to_tsvector(cfg, text)) stored, unique (book_id, page, paragraph));
create index on knowledge.passage using gin (words);

-- A set: books for one subject, class level and language, with a version.
create table knowledge.kset (
  id uuid primary key default core.uuid7(), uid text not null unique default core.new_uid('K'),
  name text not null check (name <> '' and length(name) <= 120), subject text not null check (subject <> ''), grade int not null check (grade between 0 and 13),
  language text not null, version int not null default 1 check (version >= 1), made_by uuid not null, made_at timestamptz not null default now(), unique (name, version));
create table knowledge.set_book (set_id uuid not null references knowledge.kset on delete cascade, book_id uuid not null references knowledge.book on delete cascade, primary key (set_id, book_id));

-- Which set an avatar knows. `avatar` is the name of the avatar in module 1 (core.avatar.trainer_id): Eitan is the same Eitan in every school.
create table knowledge.attached (
  avatar text not null check (avatar ~ '^[a-z0-9][a-z0-9_-]{0,63}$'), set_id uuid not null references knowledge.kset on delete cascade,
  attached_by uuid not null, attached_at timestamptz not null default now(), primary key (avatar, set_id));

-- The rights. Only school_knowledge writes; a school reads only what is approved, attached, and UAvatar's own or its own.
grant select, insert, update on knowledge.book, knowledge.kset to school_knowledge;
grant select, insert, update, delete on knowledge.passage, knowledge.set_book, knowledge.attached to school_knowledge;
grant select on knowledge.book, knowledge.passage, knowledge.kset, knowledge.set_book, knowledge.attached to school_app;
alter table knowledge.book enable row level security;
alter table knowledge.book force row level security;
alter table knowledge.passage enable row level security;
alter table knowledge.passage force row level security;
alter table knowledge.kset enable row level security;
alter table knowledge.kset force row level security;
alter table knowledge.set_book enable row level security;
alter table knowledge.set_book force row level security;
alter table knowledge.attached enable row level security;
alter table knowledge.attached force row level security;
create policy admin on knowledge.book for all to school_knowledge using (true) with check (true);
create policy admin on knowledge.passage for all to school_knowledge using (true) with check (true);
create policy admin on knowledge.kset for all to school_knowledge using (true) with check (true);
create policy admin on knowledge.set_book for all to school_knowledge using (true) with check (true);
create policy admin on knowledge.attached for all to school_knowledge using (true) with check (true);
create policy school on knowledge.book for select to school_app using (state = 'approved' and (owner_school is null or owner_school = core.this_school()));
create policy school on knowledge.passage for select to school_app using (exists (select from knowledge.book b where b.id = book_id));
create policy school on knowledge.kset for select to school_app using (true);
create policy school on knowledge.set_book for select to school_app using (exists (select from knowledge.book b where b.id = book_id));
create policy school on knowledge.attached for select to school_app using (true);

-- What a teacher hands in: a proposal of his school. The admin accepts it (then it becomes a book of that school) or refuses it.
-- The school may add and read its own, never change the decision: no update for school_app.
create table knowledge.proposal (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null, by_name text not null,
  title text not null check (title <> '' and length(title) <= 200), note text not null default '' check (length(note) <= 1000), subject text not null default '', grade int check (grade between 0 and 13),
  language text not null default 'en', kind text not null check (kind in ('pdf', 'word', 'powerpoint', 'picture', 'text')), file_name text not null default '', file_hash text not null, size bigint not null,
  state text not null default 'proposed' check (state in ('proposed', 'accepted', 'refused')), answer text not null default '', decided_at timestamptz, book_id uuid,
  at timestamptz not null default now());
select core.protect('knowledge.proposal'), core.link('knowledge.proposal', 'person_id', 'core.person', 'cascade');
revoke update on knowledge.proposal from school_app;
-- a school hands in, and may take back what is not decided yet; a decision is only the admin's
create policy undecided_in on knowledge.proposal as restrictive for insert to school_app
  with check (state = 'proposed' and answer = '' and decided_at is null and book_id is null);
create policy undecided_out on knowledge.proposal as restrictive for delete to school_app using (state = 'proposed');
create policy admin on knowledge.proposal for all to school_knowledge using (true) with check (true);
grant select, update (state, answer, decided_at, book_id) on knowledge.proposal to school_knowledge;

-- The admin sees every avatar of every school, and the names of the schools; nothing else of a school.
create function knowledge.all_avatars() returns table (id uuid, uid text, school_id uuid, school text, name text, trainer_id text, languages text[], active boolean)
  language sql stable security definer set search_path = core, pg_temp as $$
  select a.id, a.uid, a.school_id, s.name, a.name, a.trainer_id, a.languages, a.active from core.avatar a join core.school s on s.id = a.school_id order by a.name, s.name
$$;
create function knowledge.school_names() returns table (id uuid, name text) language sql stable security definer set search_path = core, pg_temp as $$
  select id, name from core.school order by name
$$;
-- The two doors of the teacher: a classroom computer shows its key; only its hash is kept in core.device.
create function knowledge.device_by_key(hash text) returns table (id uuid, school_id uuid) language sql stable security definer set search_path = core, pg_temp as $$
  select id, school_id from core.device where key_hash = hash and not blocked
$$;
revoke all on function knowledge.all_avatars(), knowledge.school_names(), knowledge.device_by_key(text) from public;
grant execute on function knowledge.all_avatars(), knowledge.school_names() to school_knowledge;
grant usage on schema knowledge to school_door;
grant execute on function knowledge.device_by_key(text) to school_door;
