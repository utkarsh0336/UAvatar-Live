-- Help (help.py): somebody of a school tells UAvatar that something does not work, and reads the answer. UAvatar sees the school, the role and the words, never who wrote.
create table um.ticket (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null, role text not null check (role in ('student', 'teacher', 'school_admin', 'guardian')),
  kind text not null check (kind in ('broken', 'question', 'wish', 'plan')), page text not null default '' check (page ~ '^[a-z.]{0,40}$'),
  state text not null default 'open' check (state in ('open', 'answered', 'closed')), at timestamptz not null default clock_timestamp(), seen_at timestamptz not null default clock_timestamp());
select core.protect('um.ticket'), core.link('um.ticket', 'person_id', 'core.person', 'cascade');
revoke delete on um.ticket from school_app;
-- Everybody sees the own ones, the office those of its school. Written only by the person.
create policy own_or_office on um.ticket as restrictive for select to school_app
  using (person_id = core.this_person() or core.this_person() is null or exists (select from core.role r where r.person_id = core.this_person() and r.role = 'school_admin'));
create policy only_own on um.ticket as restrictive for insert to school_app with check (person_id = core.this_person());
create policy only_own_change on um.ticket as restrictive for update to school_app using (person_id = core.this_person());
create policy platform on um.ticket for all to school_platform using (true) with check (true);
grant select (id, school_id, role, kind, page, state, at, changed_at), update (state) on um.ticket to school_platform; -- not the person

create table um.ticket_word (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, ticket_id uuid not null, ours boolean not null, words text not null check (words <> '' and length(words) <= 2000),
  at timestamptz not null default clock_timestamp());
select core.protect('um.ticket_word'), core.link('um.ticket_word', 'ticket_id', 'um.ticket', 'cascade');
revoke update, delete on um.ticket_word from school_app; -- what was said stays as it was said
create policy of_the_ticket on um.ticket_word as restrictive for select to school_app using (exists (select from um.ticket t where t.id = ticket_id));
create policy only_own on um.ticket_word as restrictive for insert to school_app with check (not ours and exists (select from um.ticket t where t.id = ticket_id and t.person_id = core.this_person()));
create policy platform on um.ticket_word for all to school_platform using (true) with check (ours);
grant select (id, school_id, ticket_id, ours, words, at), insert (school_id, ticket_id, ours, words) on um.ticket_word to school_platform;
