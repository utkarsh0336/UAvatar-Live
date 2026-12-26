# What everybody can rely on

Read this once completely. It saves you from building something that is there, and from waiting.

## 1. What is there

| For | Use | Where |
|---|---|---|
| Rows of the own school | `with db.school(me) as c:` one transaction, rows are dictionaries, values always as parameters | `school/db.py` |
| Work without a person (at night) | `db.school_by_id(id)`; for UAvatar itself `db.platform()` | `school/db.py` |
| Who may call | `me: Person = need("teacher", "school_admin")` | `school/people.py` |
| Which class, which student | `rights.classes`, `students`, `sees_class`, `sees_student`, `students_may_use` | `school/rights.py` |
| Saying no | `raise Refused(404, "There is no such quiz.", code="no_quiz")`; the page shows the text `problem.no_quiz` of its language | `school/problems.py` |
| What happened | `events.record(c, me, "answer.given", session=…, person=…, data={…})`; kinds in `events.json` | `school/events.py` |
| The log of rights and data | `events.audit(c, me, "report.exported", target)` in the same transaction | `school/events.py` |
| U Avatar IDs | made by the database; `ids.tidy(typed)` reads what a person typed | `school/ids.py` |
| Something of another module | `ask("licences.allows", c, me.school_id, "session", stand_in=True)` | `school/offers.py` |
| A part of a page of another module | `<Offered name="access.Captions" … otherwise={…} />` | `frontend/src/school/kit/offers.tsx` |
| Calls from a page | `useCall<T>("/learning/quizzes")`, `call("POST", …)` | `frontend/src/school/kit/api.ts` |
| Texts, dates, numbers | `const { t, date } = useTexts()`; with a number `t("quiz.left", { n })` | `frontend/src/school/kit/texts.ts` |
| Buttons, fields, tables, dialogs, states | the parts of the kit | `frontend/src/school/kit/ui.tsx` |

**A new module part is found by itself:** `school/modules/<name>/api.py` with a `router` (its calls begin with `/<name>`), `migrations/*.sql`, `events.json`, `offers.py`, `tests/`; `frontend/src/school/modules/<name>/pages.tsx` with `pages`, `texts/en.json`, `he.json`, `ar.json`, `offers.tsx`.

**A new table** has `id` and `school_id`, both `uuid not null`, and then:

```sql
select core.protect('learning.quiz'), core.link('learning.quiz', 'class_id', 'core.class', 'cascade');
```

`core.protect` builds the wall between the schools and notes changes and deletions for the classroom boxes. `core.link` instead of `references`: it also makes sure that both rows belong to the same school. For what may only grow: `core.append_only`. The tests check all tables of all modules.

**Common tables** (`school/core/migrations/0001_core.sql`): school, person, role, guardian_of, year, subject, class, class_student, teaches, slot, avatar, device, lesson, session, event, audit. Everybody may read them; module 3 writes the lists, module 2 writes `session`, module 4 writes `lesson`.

**Practice schools** (`school/demo.py`): Haifa and Bergen, each with two classes, twelve students, one given lesson with 42 answers. Stand for somebody with the header `X-Stand-In: teacher@haifa`, or choose him on the sign-in page. `teacher` leads 8A and teaches there, `teacher2` teaches only 8B, `parent` belongs to `student1`, `trustee` sees nobody.

## 2. What the modules do for each other

The first four columns are fixed: build exactly this. The caller names the stand-in, as shown. If you need more, write it here as a `[core]` commit.

| Offer | From | Gives | Stand-in until then |
|---|---|---|---|
| `people.agreed(c, person_id, function)` | M03, 3.5 | True when the school and, where needed, a parent said yes to `voice`, `camera`, `history`, `photo` or `outside` | `True` in practice |
| `masters.allowed(c, avatar_id, text, language)` | M03, 3.8 | `{"ok": bool, "say": str}` | `{"ok": True, "say": ""}` |
| `knowledge.search(c, text, subject_id, grade, language, n=5)` | M04, 4.2 | list of `{"text", "book", "page", "lesson_id"}`, best first, only approved | `[]` |
| `knowledge.answer(c, question, lesson_id=None, language="en", level=0.5, before=[])` | M04, 4.3 | `{"kind", "sure", "sentences", "side_note", "sources"}`, as in docs/avatar-trainer/KNOWLEDGE.md | `{"kind": "about the lesson", "sure": False, "sentences": [], "side_note": "", "sources": []}` |
| `learning.topics(c, subject_id, grade=None)` | M05, first hour | list of `{"code", "name", "grade"}` | the three topics of `demo.py` |
| `reports.levels(c, student_id)` | M06, 6.1 | `{topic code: {"level": 0 to 1, "answers": n}}`; fewer than 5 answers: the topic is missing | `{}` |
| `reports.pdf(html, landscape=False)` | M06, 6.4 | bytes of a PDF, A4 | `None`: the browser prints |
| `access.settings(c, person_id)` | M08, 8.2 | `{"captions": {...}, "text_size": 1.0, "contrast": False, "more_time": 1.0, "speech": 1.0, "simple": False, "answer_by": [...]}` | `{}` |
| `box.mode(c, session_id)` | M09, 9.3 | `online`, `weak` or `offline` | `"online"` |
| `licences.allows(c, school_id, what)` | M12, 12.1 | True for `session`, `student`, `camera`, `assistant`, `api` | `True` in practice |
| `machines.face(c, session_id)` | M15, 15.2 | `{"state": "starting", "ready", "waiting" or "none", "address": str, "wait": seconds}` | `{"state": "none", "address": "", "wait": 0}`: the practice teacher |
| `safety.keep_days(kind)` | M14, 14.1 | days until deletion | `365` |
| `<module>.export_person(c, person_id)` | every module with data of a person | a dictionary with everything it holds about him | `{}` |
| `classroom.send(c, session_id, kind, data, to="all")` | M02, 2.1 | sends to the screens of a session: `all`, `teacher`, `students` or one person's id | `None` |
| `<Offered name="access.Captions" text lang />` | M08, 8.1 | captions as the student has set them | the text in a `<p>` |
| `<Offered name="learning.Question" question onAnswer />` | M05, 5.1 | one question with all ways to answer | nothing |
| `<Offered name="classroom.Live" session />` | M02, 2.4 | the running lesson: board, captions, teacher | the text "The lesson is not running" |

## 3. The avatar

Module 1 lives in `trainer/` with rules, calls and a service of its own (port 8788, `trainer/contract/openapi.json`, `docs/avatar-trainer`). Two doors join it to the school:

- **Out of the school, into the teacher:** `POST /knowledge/teacher/lesson` and `/knowledge/teacher/ask`, in the form of `docs/avatar-trainer/KNOWLEDGE.md`. Module 4 builds them.
- **Out of the class, to the teacher:** start, pause, go on, stop, mute, say, one step back, ask. Module 2 has the interface with two versions: a stand-in, and the service of module 1.

`core.avatar.trainer_id` is the name of the avatar there. Nobody except module 1 changes `trainer/` or `frontend/src/teacher`. A wish goes under "Ready for other modules" and "Waits for" of your status file and, in one line, to the owner.

## 4. Two walls and a door

1. Between schools: the database (`school_app` sees only its school). 2. Inside a school: `rights`. 3. The door: `people.WAYS`, a list of functions that find out who asks. Module 3 (sign-in), module 9 (classroom box) and module 11 (keys for programs) each append one. On a server (`SCHOOL_LIVE=1`) no stand-in works, neither for people nor for missing modules.
