-- The classroom box (module 9, task 9.1): a PC in the school that runs the same service with a small database of its own, so that a class begins, goes on and ends without internet.
-- This is what the centre keeps about it. The box is a device of the kind 'box' (core.device): its name, its key (only the hash, core.device.key_hash), and whether it is blocked.

-- room_id: the classroom it stands in (also a core.device). code_hash: the code that is typed once into the box; afterwards it is gone. keep_days: so many days the box keeps what the
-- centre has saved. waiting, refused, clock_off (seconds), disk, version: what the box said the last time it came; disk: whether Windows encrypts the whole drive.
create table box.box (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, device_id uuid not null unique, room_id uuid,
  code_hash text unique, code_until timestamptz, joined_at timestamptz, keep_days int not null default 14 check (keep_days between 1 and 90),
  up_at timestamptz, down_at timestamptz, waiting int not null default 0 check (waiting >= 0), refused int not null default 0 check (refused >= 0), clock_off int not null default 0,
  disk text not null default 'unknown' check (disk in ('yes', 'no', 'unknown')), version text not null default '' check (length(version) <= 40));
select core.protect('box.box'), core.link('box.box', 'device_id', 'core.device', 'cascade'), core.link('box.box', 'room_id', 'core.device', 'set null');

-- The classes of its room: it gets these, and it may bring back only what happened in these.
create table box.room_class (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, box_id uuid not null, class_id uuid not null, unique (box_id, class_id));
select core.protect('box.room_class'), core.link('box.room_class', 'box_id', 'box.box', 'cascade'), core.link('box.room_class', 'class_id', 'core.class', 'cascade');

-- Whose data lies on which box, since when and until when. If a box is stolen, the school knows at once whom it is about; and a box brings back nothing about anybody else.
create table box.holds (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, box_id uuid not null, person_id uuid not null,
  since timestamptz not null default clock_timestamp(), gone_at timestamptz, unique (box_id, person_id));
select core.protect('box.holds'), core.link('box.holds', 'box_id', 'box.box', 'cascade'), core.link('box.holds', 'person_id', 'core.person', 'cascade');

-- The lessons that were held on a box: from then on the box says how they stand, and the centre only keeps it. both_places: it was begun in the centre too; then both stay, and nobody is counted twice.
create table box.held (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, session_id uuid not null unique, box_id uuid not null,
  both_places boolean not null default false, at timestamptz not null default clock_timestamp());
select core.protect('box.held'), core.link('box.held', 'session_id', 'core.session', 'cascade'), core.link('box.held', 'box_id', 'box.box', 'cascade');

-- The log of every sync between a box and the centre, both ways (PDF A4). saved: new or changed here; had: it was here already; later: not yet possible, it comes again; refused: never.
create table box.sync (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, box_id uuid not null, at timestamptz not null default clock_timestamp(),
  way text not null check (way in ('join', 'up', 'down', 'lesson')), sent int not null default 0, saved int not null default 0, had int not null default 0, later int not null default 0,
  refused int not null default 0, waiting int not null default 0, bytes bigint not null default 0, ms int not null default 0, why jsonb not null default '{}');
select core.append_only('box.sync'), core.link('box.sync', 'box_id', 'box.box', 'cascade');
create index on box.sync (box_id, at desc);
select safety.may_clean('box.sync', 'at', 30);

-- A box is not signed in. The door finds it by its name and the hash of its key; a visitor can only give the code.
create function box.by_key(of_uid text, hash text) returns table (device_id uuid, box_id uuid, school_id uuid, name text, blocked boolean)
  language sql stable security definer set search_path = box, core, pg_temp as $$
  select d.id, b.id, d.school_id, d.name, d.blocked from core.device d join box.box b on b.device_id = d.id where d.uid = of_uid and d.key_hash = hash and d.kind = 'box'
$$;
create function box.join_up(code text, hash text) returns table (device_id uuid, box_id uuid, school_id uuid) language sql volatile security definer set search_path = box, core, pg_temp as $$
  with mine as (update box.box b set code_hash = null, code_until = null, joined_at = clock_timestamp() from core.device x
                where b.code_hash = code and b.code_until > clock_timestamp() and x.id = b.device_id and not x.blocked returning b.id, b.device_id),
       key as (update core.device d set key_hash = hash, last_seen = clock_timestamp() from mine where d.id = mine.device_id returning d.id, d.school_id)
  select key.id, mine.id, key.school_id from key join mine on mine.device_id = key.id
$$;
revoke all on function box.by_key(text, text), box.join_up(text, text) from public;
grant usage on schema box to school_door, school_visitor;
grant execute on function box.by_key(text, text) to school_door;
grant execute on function box.join_up(text, text) to school_visitor;
