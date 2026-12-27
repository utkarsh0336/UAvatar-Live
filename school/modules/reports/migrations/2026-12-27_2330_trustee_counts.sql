-- Module 6, after the review: a kept day of the trustee holds counts only. Until now each answer was kept with the id of its event and a token, the first 16
-- hex characters of an unsalted sha256 of the student's id, so the school could link every row back to a child. Now: per lesson its class, subject, block
-- (alone), places, present, answers, right and wrong; per topic of the day its answers, right, wrong and how many students answered it. No id of an answer,
-- a lesson or a student, no mark of one. The days kept so far get the same counts here, and their ids and tokens are gone. It may run twice: it changes
-- only rows that still hold answers.
alter table reports.trustee_day add column if not exists topics jsonb not null default '[]';
update reports.trustee_day d set
  topics = coalesce((select jsonb_agg(jsonb_build_object('subject', t.subject, 'topic', t.topic, 'students', t.students, 'answers', t.answers, 'right', t.right_n,
                                                         'wrong', t.wrong_n) order by t.subject, t.topic)
                     from (select r->>'subject' as subject, coalesce(r->>'topic', '') as topic, count(distinct r->>'person') as students, count(*) as answers,
                                  count(*) filter (where r->'right' = 'true'::jsonb) as right_n, count(*) filter (where r->'right' = 'false'::jsonb) as wrong_n
                           from jsonb_array_elements(d.lessons) x cross join jsonb_array_elements(coalesce(x->'rows', '[]'::jsonb)) r group by 1, 2) t), '[]'::jsonb),
  lessons = coalesce((select jsonb_agg(jsonb_build_object('class', x->'class', 'subject', x->'subject', 'alone', x->'alone', 'places', x->'places', 'present', x->'present',
                                                          'answers', jsonb_array_length(coalesce(x->'rows', '[]'::jsonb)),
                                                          'right', (select count(*) from jsonb_array_elements(coalesce(x->'rows', '[]'::jsonb)) r where r->'right' = 'true'::jsonb),
                                                          'wrong', (select count(*) from jsonb_array_elements(coalesce(x->'rows', '[]'::jsonb)) r where r->'right' = 'false'::jsonb)))
                      from jsonb_array_elements(d.lessons) x), '[]'::jsonb)
where jsonb_path_exists(d.lessons, '$[*].rows') or jsonb_path_exists(d.lessons, '$[*].id');
