-- What one AI teacher may teach in this school (3.8). Codes of subjects, grades, languages, and topics in the school's own words that are not for it.
-- No row, or an empty list: no limit besides what no avatar ever does (guard.json). The name of the avatar and its own languages stay in core.avatar.
create table masters.guard (id uuid primary key default core.uuid7(), school_id uuid not null references core.school, avatar_id uuid not null unique,
  subjects text[] not null default '{}' check (cardinality(subjects) <= 30), grades int[] not null default '{}' check (grades <@ array[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]),
  languages text[] not null default '{}' check (languages <@ array['en', 'he', 'ar']), not_topics text[] not null default '{}' check (cardinality(not_topics) <= 40));
select core.protect('masters.guard'), core.link('masters.guard', 'avatar_id', 'core.avatar', 'cascade');
