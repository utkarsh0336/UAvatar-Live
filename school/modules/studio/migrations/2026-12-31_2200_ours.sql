-- Avatars that a person of UAvatar itself makes (the owner's decision of 31 December 2026: UMaster and teachers make avatars, nobody else). They belong to no school,
-- so they lie in tables of their own with the same columns as studio.avatar and studio.request: only school_platform reads and writes them, and no school sees them.
grant usage on schema studio to school_platform;

create table studio.ours (
  id uuid primary key default core.uuid7(),
  maker_id uuid references core.platform_person on delete set null, -- only this person sees it; without a maker it stands only in the list for a withdrawn consent
  trainer_id text not null unique check (trainer_id ~ '^[a-z0-9-]{1,40}$'),
  name text not null check (name <> '' and length(name) <= 20),
  language text not null check (language in ('en', 'he', 'ar')),
  speed numeric(3, 2) not null default 1.00 check (speed between 0.70 and 1.30),
  person text not null check (person in ('ai', 'real')),
  adult boolean not null check (adult),  -- never pictures of children
  consent_at timestamptz,
  rented boolean not null default false,
  state text not null default 'draft', percent int not null default 0,
  created_at timestamptz not null default now(), changed_at timestamptz not null default clock_timestamp(),
  check (person = 'ai' or consent_at is not null));
create index on studio.ours (maker_id);

create table studio.ours_request (
  id uuid primary key default core.uuid7(),
  studio_id uuid not null references studio.ours on delete cascade, asked_by uuid references core.platform_person on delete set null,
  place text not null check (place in ('amd', 'modal', 'runpod')),
  state text not null default 'waiting' check (state in ('waiting', 'yes', 'no', 'withdrawn')),
  asked_at timestamptz not null default now(), answered_at timestamptz, answer text not null default '' check (length(answer) <= 300), changed_at timestamptz not null default clock_timestamp());
create unique index on studio.ours_request (studio_id) where state = 'waiting';
create index on studio.ours_request (asked_by);

create trigger mark_change before update on studio.ours for each row execute function core.mark_change();
create trigger mark_change before update on studio.ours_request for each row execute function core.mark_change();
alter table studio.ours enable row level security;
alter table studio.ours force row level security;
alter table studio.ours_request enable row level security;
alter table studio.ours_request force row level security;
grant select, insert, update, delete on studio.ours, studio.ours_request to school_platform;
create policy uavatar on studio.ours for all to school_platform using (true) with check (true);
create policy uavatar on studio.ours_request for all to school_platform using (true) with check (true);
