-- Outside a lesson the practice questions may be tried again and again: only in a lesson does the first answer to a question count and the second one is refused.
drop index box.box_answer_once;
create unique index box_answer_once on box.answer (school_id, person_id, question, session_id) where session_id is not null;
