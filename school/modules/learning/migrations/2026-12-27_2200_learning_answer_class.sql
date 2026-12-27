-- An answer to a quiz belongs to the class the quiz was given to, also at home, outside a lesson: answer.given names its class and subject from now on
-- (module 6 counts it in the reports of that class). The answers given before get them too, from their quiz; nothing else of them changes.
update core.event e
   set data = e.data || jsonb_build_object('class', z.class_id::text, 'subject', z.subject_id::text)
  from learning.quiz z
 where e.kind = 'answer.given' and e.data ? 'quiz' and not e.data ? 'class' and z.id::text = e.data->>'quiz' and z.school_id = e.school_id;
