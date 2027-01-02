-- The switch "assistant" (the AI teacher answers the questions of a class) is asked from today on; until today nobody asked it, and he answered in every school. So every plan and every
-- school with a licence has it from the beginning, as with "avatars" before. Where UAvatar had switched it off by hand it stays off, and now it counts: the questions go to the human teacher.
update licences.plan set functions = array_append(functions, 'assistant') where not 'assistant' = any(functions);
insert into licences.switch (school_id, key, is_on) select distinct l.school_id, 'assistant', true from licences.licence l on conflict (school_id, key) do nothing;
