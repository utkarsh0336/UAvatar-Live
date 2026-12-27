-- Module 9, after the first review. (2026-12-27_1600_box.sql has run in databases of its own and is never changed.)

-- The last word of each open page. The service knows only what a device has told: so the teacher's page says who is away since when, and that it is not known
-- what is held there, and never "all saved" while a page went silent without a word. A page says every few seconds that it is there and what still waits on its
-- device, and says goodbye when it is closed. practice: this person tries on the page how it is without line; the line itself is there.
-- One row for each page that is open at the same time: a new page takes over the row of an old one of the same person and device, so nothing piles up.
create table box.word (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, person_id uuid not null,
  device text not null check (device ~ '^[A-Za-z0-9-]{4,40}$'), page uuid not null, mode text not null check (mode in ('online', 'weak', 'offline')),
  practice text not null default '' check (practice in ('', 'cut', 'slow')), waiting int not null check (waiting between 0 and 500), refused int not null check (refused between 0 and 500),
  open boolean not null, seen_at timestamptz not null default clock_timestamp(), unique (person_id, device, page));
select core.protect('box.word'), core.link('box.word', 'person_id', 'core.person', 'cascade');

-- waited: it lay on the device because there was no line, so it "came later", however short the cut was (null: an older page did not say).
-- named: the lesson that the device named, when the answer was given after its end: it is kept, but it does not count in that lesson (session_id).
alter table box.answer add column waited boolean, add column named uuid;
-- practice: the change was made with "Cut the line" on the page. It is listed as practice and never becomes the mode of a lesson.
alter table box.line add column waited boolean, add column practice boolean not null default false;
alter table box.round add column practice boolean not null default false;
