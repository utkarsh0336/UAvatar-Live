-- The studio (module 19): every adult who can sign in makes avatars from pictures, and sees only his own.
-- Pictures, voices and clips lie in the service of module 1 (trainer_id is the folder there). Here: who made it, what he chose, and his requests for a rented GPU.
create schema studio;
grant usage on schema studio to school_app;

create table studio.avatar (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  avatar_id uuid not null,  -- its row in core.avatar: there the knowledge admin attaches lessons to it (CONTRACTS.md, section 5)
  maker_id uuid not null,   -- only he sees it, changes it and deletes it
  trainer_id text not null check (trainer_id ~ '^[a-z0-9-]{1,40}$'),
  name text not null check (name <> '' and length(name) <= 20),
  language text not null check (language in ('en', 'he', 'ar')),
  speed numeric(3, 2) not null default 1.00 check (speed between 0.70 and 1.30),  -- PDF 5.2: adjustable speech speed
  person text not null check (person in ('ai', 'real')),
  adult boolean not null check (adult),  -- the maker said that the person in the pictures is an adult: never pictures of children
  consent_at timestamptz,                -- the signed form of a real person; module 1 keeps the file and never gives it out
  rented boolean not null default false, -- the form allows rented machines to get the photos
  state text not null default 'draft', percent int not null default 0, -- as module 1 said the last time
  created_at timestamptz not null default now(),
  check (person = 'ai' or consent_at is not null), unique (school_id, trainer_id));
select core.protect('studio.avatar'), core.link('studio.avatar', 'avatar_id', 'core.avatar', 'restrict'), core.link('studio.avatar', 'maker_id', 'core.person', 'restrict');

-- A training on a rented GPU costs money: it waits here for the yes of UAvatar's own admin. Practice runs at once and needs no request.
create table studio.request (
  id uuid primary key default core.uuid7(), school_id uuid not null references core.school,
  studio_id uuid not null, asked_by uuid not null,
  place text not null check (place in ('amd', 'modal', 'runpod')),
  state text not null default 'waiting' check (state in ('waiting', 'yes', 'no', 'withdrawn')),
  asked_at timestamptz not null default now(), answered_at timestamptz, answer text not null default '' check (length(answer) <= 300));
select core.protect('studio.request'), core.link('studio.request', 'studio_id', 'studio.avatar', 'cascade'), core.link('studio.request', 'asked_by', 'core.person', 'cascade');
create unique index on studio.request (studio_id) where state = 'waiting';
