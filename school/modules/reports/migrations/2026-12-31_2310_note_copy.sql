-- A family may ask the school for a copy of everything that is kept about a student, and a teacher's own note belongs to it. The wall of reports.note stays:
-- only who wrote a note reads it, changes it or deletes it. One more way to READ is there for the copy of one student: offers.export_person names that student
-- for its own transaction (app.family_copy), and the office's role counts here too.
drop policy only_the_author on reports.note;
create policy read_own on reports.note as restrictive for select to school_app using (author_id = core.this_person()
  or (person_id::text = current_setting('app.family_copy', true)
      and exists (select from core.role r where r.person_id = core.this_person() and r.role = 'school_admin')));
create policy add_own on reports.note as restrictive for insert to school_app with check (author_id = core.this_person());
create policy change_own on reports.note as restrictive for update to school_app using (author_id = core.this_person()) with check (author_id = core.this_person());
create policy delete_own on reports.note as restrictive for delete to school_app using (author_id = core.this_person());
