-- What the school office keeps about a classroom beside its device (core.device): whose room it is, how many seats, what stands in it, and how its computer says "I am here".
-- The code is typed once into the computer of the room and is then gone; the computer keeps a key. Both stand here only as hashes. The key opens nothing:
-- it only tells that this room is on. (core.device.key_hash is another key, for the knowledge of module 4: this one never becomes that.)
create table masters.room (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, device_id uuid not null unique, class_id uuid,
  seats int check (seats between 1 and 200), things text[] check (things <@ array['board', 'speakers', 'mic', 'camera']),
  code_hash text unique, code_until timestamptz, sign_hash text unique, joined_at timestamptz);
select core.protect('masters.room'), core.link('masters.room', 'device_id', 'core.device', 'cascade'), core.link('masters.room', 'class_id', 'core.class', 'set null');

-- The computer of a room is not signed in: these two are all it can do. They say the name of the room and of the school, nothing else.
create function masters.room_join(code text, sign text) returns table (room text, school text) language sql volatile security definer set search_path = masters, pg_temp as $$
  with mine as (update masters.room r set code_hash = null, code_until = null, sign_hash = sign, joined_at = clock_timestamp()
                where r.code_hash = code and r.code_until > clock_timestamp() returning r.device_id),
       here as (update core.device d set last_seen = clock_timestamp() from mine where d.id = mine.device_id returning d.name, d.school_id)
  select here.name, s.name from here join core.school s on s.id = here.school_id
$$;
create function masters.room_here(sign text) returns table (room text, school text) language sql volatile security definer set search_path = masters, pg_temp as $$
  with here as (update core.device d set last_seen = clock_timestamp() from masters.room r where r.sign_hash = sign and d.id = r.device_id and not d.blocked returning d.name, d.school_id)
  select here.name, s.name from here join core.school s on s.id = here.school_id
$$;
revoke all on function masters.room_join(text, text), masters.room_here(text) from public;
grant usage on schema masters to school_visitor;
grant execute on function masters.room_join(text, text), masters.room_here(text) to school_visitor;
