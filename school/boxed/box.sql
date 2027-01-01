-- What only a box has, beside the same tables as the centre. It never leaves the box.
create schema if not exists boxed;

-- Which rows the centre has named as saved, and in which state (its changed_at): a row whose time is another one still waits. no: the centre refused it, with the reason. It stays here.
create table if not exists boxed.sent (of_table text not null, row_id uuid not null, changed_at timestamptz not null, no text not null default '', primary key (of_table, row_id));
-- How far the box has read each table of the centre: the newest change it has, and when it asked.
create table if not exists boxed.got (of_table text primary key, at timestamptz, after uuid, asked timestamptz not null);
-- The files of the lessons that lie here, encrypted, each under the name of its content.
create table if not exists boxed.file (avatar text not null, path text not null, sha256 text not null, bytes bigint not null, here boolean not null default false, primary key (avatar, path));
-- The log of every try, also of those that did not reach the centre.
create table if not exists boxed.round (id bigint generated always as identity primary key, at timestamptz not null default clock_timestamp(), way text not null, rows int not null default 0, ms int not null default 0, wrong text not null default '');
-- How the box stands, for its own pages: one row.
create table if not exists boxed.state (one boolean primary key default true check (one), name text not null, room text not null default '', school text not null default '', waiting int not null default 0,
  refused int not null default 0, last timestamptz, tried timestamptz, line boolean not null default false, lessons int not null default 0, lessons_missing int not null default 0, disk text not null default 'unknown');
grant usage on schema boxed to school_app;
grant select on boxed.state to school_app;
