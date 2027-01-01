-- A new switch, "avatars": a school makes avatars of its own. Until today every school could, so every plan and every school with a licence has it from the beginning; UAvatar takes it away by hand.
update licences.plan set functions = array_append(functions, 'avatars') where not 'avatars' = any(functions);
insert into licences.switch (school_id, key, is_on) select distinct l.school_id, 'avatars', true from licences.licence l on conflict (school_id, key) do nothing;
