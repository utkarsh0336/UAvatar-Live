-- The log says that a count began only when it did: with the first numbers (or, for a count that ended before them, at its end, unless the page says that no camera opened).
alter table camera.run add column counted boolean not null default false;
