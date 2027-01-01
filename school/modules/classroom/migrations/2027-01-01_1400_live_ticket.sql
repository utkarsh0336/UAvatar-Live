-- Tickets for the live line (live.py): valid once and for 30 seconds. In a table, so that the ticket of one copy of the service opens the line of another one.
-- Only the door touches it, as people.session: who comes with a ticket is nobody yet. Not written to the log of the database: after a crash a page asks for a new one.
create unlogged table classroom.ticket (token text primary key, session_id uuid not null, screen text not null check (screen in ('board', 'console', 'student')),
  person jsonb not null, until timestamptz not null);
create index on classroom.ticket (until);
alter table classroom.ticket enable row level security;
alter table classroom.ticket force row level security;
create policy door on classroom.ticket for all to school_door using (true) with check (true);
grant usage on schema classroom to school_door;
grant select, insert, delete on classroom.ticket to school_door;
