-- More time of a student (module 8) counts only when he chose it before his own time, or the due time, was over.
-- `until` is his own end, already lengthened; `free`: no time limit for this quiz. An answer that counts only thanks to more time says so to his teacher.
alter table learning.attempt add column free boolean not null default false;
alter table learning.answer add column more_time boolean not null default false;
