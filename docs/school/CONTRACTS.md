# What everybody can rely on

Read this once completely. It saves you from building something that is there, and from waiting.

## 1. What is there

| For | Use | Where |
|---|---|---|
| Rows of the own school | `with db.school(me) as c:` one transaction, rows are dictionaries, values always as parameters | `school/db.py` |
| Work without a person (at night) | `db.school_by_id(id)`; for UAvatar itself `db.platform()`; for an open call without a sign-in (`openapi_extra={"x-open": True}`) `db.visitor()`, which reaches only the tables that a migration gives to `school_visitor` | `school/db.py` |
| Who may call | `me: Person = need("teacher", "school_admin")` | `school/people.py` |
| How much a call may send | Every call at most 1 MB (JSON, a short recording). A call that takes files declares it: `@takes_files(megabytes=30)` under `@router.post(…)`; then the person must be signed in before a byte is read, and the door adds 1 MB for the form around the files; more is refused with 413 `body_too_large` at once (Content-Length) or while it streams, and `upload()` of the pages tells it. Pages: `<FileDrop maxTotal={…}>` says it before sending | `school/limits.py`; tests in `school/tests/test_limits.py` |
| Which class, which student | `rights.classes`, `students`, `sees_class`, `sees_student`, `students_may_use` | `school/rights.py` |
| Saying no | `raise Refused(404, "There is no such quiz.", code="no_quiz")`; the page shows the text `problem.no_quiz` of its language. With `wait=seconds` the answer has `Retry-After`, and the text gets the minutes as `{n}` | `school/problems.py` |
| What happened | `events.record(c, me, "answer.given", session=…, person=…, data={…})`; kinds in `events.json` | `school/events.py` |
| The log of rights and data | `events.audit(c, me, "report.exported", target)` in the same transaction | `school/events.py` |
| The log of UAvatar's own people | the same `events.audit`: a person without a school is written into `core.platform_audit`, with the same chain of hashes | `school/events.py` |
| U Avatar IDs | made by the database; `ids.tidy(typed)` reads what a person typed | `school/ids.py` |
| Something of another module | `ask("licences.allows", c, me.school_id, "session", stand_in=True)` | `school/offers.py` |
| A part of a page of another module | `<Offered name="access.Captions" … otherwise={…} />` | `frontend/src/school/kit/offers.tsx` |
| Calls from a page | `useCall<T>("/learning/quizzes")`, `call("POST", …)`; with the address written out there: `school/tests/test_pages.py` reads the source and goes red when the service has no such call or `go()` leads to no page | `frontend/src/school/kit/api.ts` |
| Texts, dates, numbers | `const { t, date } = useTexts()`; with a number `t("quiz.left", { n })` | `frontend/src/school/kit/texts.ts` |
| Buttons, fields, tables, dialogs, states | the parts of the kit | `frontend/src/school/kit/ui.tsx` |
| The simple look: page, cards, lines, folds, windows, the teacher at the board | `<Page>`, `<Part>`, `<Cards>`, `<Tile>`, `<Num>`, `<Need>`, `<Lines>`, `<Fold>`, `<Sheet>`, `<Ask>`, `<Stage>` and more, all shown on `/languages/simple` | `frontend/src/school/kit/simple.tsx` |
| What matters today for the person who asks | `useStart()`: numbers, lessons, steps; a step with a number `n` stands in the bell | `frontend/src/school/kit/start.ts`, `GET /home/start` |
| The teacher's pictures without a private file in the page | `GET /home/scene/{name}`: a drawn board where module 1 has no pictures | `school/modules/home/api.py` |
| Tabs, choosing files, progress, long lists, the message after saving, charts, mathematics left to right | `<Tabs>`, `<FileDrop>` with `upload(path, files, { progress })`, `<Progress>`, `<Pager>` with `pageCount`/`pageOf`, `tell(t("kit.saved"))`, `<BarChart>`, `<Formula>`/`ltr()`; all of them at work on the page "Languages", every state on `/languages/parts` | `frontend/src/school/kit/ui.tsx`, `api.ts`; rules of language in `docs/school/GLOSSARY.md` |
| The help a person chose (module 8): text size, contrast, simple mode, more time, slower speech | It is on every page by itself through `<html>`: `data-text-size` (1.25, 1.5, 2: the root font size, so use rem), `data-contrast`, `data-simple`, `data-more-time` (1.5, 2 or `none`), `data-speech` (0.85, 0.7). In simple mode `t("x")` shows `x.simple` where a module gives it; `className="ks-more"` marks what is only more to read (never a button or a field): simple mode hides it. What is a thing and not only words: `<Extra title>…</Extra>` of the kit folds it under one line in simple mode, `menu: { …, rare: true }` puts an entry of the menu under "More", and `useTexts().simple` answers for the rest. When the service has taken a change, `window` gets the event `uav-access-saved`: a page with a clock that runs asks for its time again. `PATCH /access/mine?who=<U Avatar ID>` takes only what was changed; the ID keeps an old page from writing for the person who signed in after it. A page with a clock gives `ask("access.time_for", …)` seconds; a page that plays his voice sets `playbackRate` from `data-speech` | `frontend/src/school/modules/access/store.ts`, `access.css` |
| Mathematics inside Hebrew and Arabic (an equation must never be torn apart) | Written in the page: `<Formula>2x + 3 = 11</Formula>`. A whole sentence from texts or data (a caption, a sentence of the teacher, a title, an `aria-label`, a caption track): `keepMath(t("lesson.caption"))` or `keepMath(line.text)`; every piece of mathematics in it stays whole and left to right, full stop and brackets stay with the sentence, English comes back as it is. One piece as a plain string: `ltr("x = 4")`. All three from `../../kit/ui`; at work on "Languages", tab "My language" | `frontend/src/school/kit/parts.ts`, `ui-more.tsx`; tests in `kit.test.ts` |

**A new module part is found by itself:** `school/modules/<name>/api.py` with a `router` (its calls begin with `/<name>`), `migrations/*.sql`, `events.json`, `offers.py`, `tests/`; `frontend/src/school/modules/<name>/pages.tsx` with `pages`, `texts/en.json`, `he.json`, `ar.json`, `offers.tsx`.

**A new table** has `id` and `school_id`, both `uuid not null`, and then:

```sql
select core.protect('learning.quiz'), core.link('learning.quiz', 'class_id', 'core.class', 'cascade');
```

`core.protect` builds the wall between the schools and notes changes and deletions for the classroom boxes. `core.link` instead of `references`: it also makes sure that both rows belong to the same school. For what may only grow: `core.append_only`. The tests check all tables of all modules.

**Every column goes into the data map** (module 14, PDF 9.2 to 9.4): `school/modules/<name>/data.json`, in the form of `docs/school/security/data.json`. For each table: `what` it holds in one short sentence (`en`, `he`, `ar`: the page "What we store" shows it to students and parents), its `group`, `where` it lives, how long it stays (`keep`), and each column with its kind of data. `python -m school.modules.safety draft` prints a start; `python -m school test safety` says what is missing or not true.
- An end after a number of days needs a `clock`: the column the days count from, or two (`["ended_at", "planned_at"]`: the first that is not empty). The office sees the number on `/safety/keep`, changes it within the borders of `keep`, and the clean-up there really deletes.
- Your module deletes by itself (a picture after the lesson, a session that ended)? Say who and when with `self` (`en`, `he`, `ar`); the page shows it under "What ends by itself".
- A table that may only grow (`core.append_only`) but has an end needs one line in your migration: `select safety.may_clean('your.table', 'at', 365);` with the shortest number of days of its kind. The clean-up then deletes there in the role `school_cleaner`: only rows of the own school, never younger than that.
- The words of the tables of a module stand in its own `school/modules/<name>/data.json`; those that lay ready in `docs/school/security/waiting/` were brought there on 27 December. A module that is still on its branch may put its words there.

**A new action in the audit log** (`events.audit`): details are shown on `/safety` only when their name is on the list `SHOWN` in `school/modules/safety/logbook.py`, or when they are numbers or yes and no; the rest is counted as "not shown". Never put the words of a student into a detail. Names for the action: `safety.what.<action>` in the texts of module 14, or it stands there as you wrote it.

**Common tables** (`school/core/migrations/0001_core.sql`): school, person, role, guardian_of, year, subject, class, class_student, teaches, slot, avatar, device, lesson, session, event, audit. Everybody may read them; module 3 writes the lists, module 2 writes `session`, module 4 writes `lesson`.

**Practice schools** (`school/demo.py`): Haifa and Bergen, each with two classes, twelve students, one given lesson with 42 answers. Stand for somebody with the header `X-Stand-In: teacher@haifa`, or choose him on the sign-in page. `teacher` leads 8A and teaches there, `teacher2` teaches only 8B, `parent` belongs to `student1`, `trustee` sees nobody.

## 2. What the modules do for each other

The first four columns are fixed: build exactly this. The caller names the stand-in, as shown. If you need more, write it here as a `[core]` commit.

| Offer | From | Gives | Stand-in until then |
|---|---|---|---|
| `people.agreed(c, person_id, function)` | M03, 3.5 | True when the school and, where needed, a parent said yes to `voice`, `camera`, `history`, `photo` or `outside` | `True` in practice |
| `masters.allowed(c, avatar_id, text, language)` | M03, 3.8 | `{"ok": bool, "say": str}` | `{"ok": True, "say": ""}` |
| `knowledge.search(c, text, subject_id, grade, language, n=5, avatar_id=None)` | M04, 4.2 | list of `{"text", "book", "page", "lesson_id"}`, best first, only approved. With `avatar_id`: only from the sets attached to that avatar, none without a set | `[]` |
| `knowledge.answer(c, question, lesson_id=None, language="en", level=0.5, before=[], avatar_id=None)` | M04, 4.3 | `{"kind", "sure", "sentences", "side_note", "sources", "to_teacher"}`, as in docs/avatar-trainer/KNOWLEDGE.md; `to_teacher` true: the classroom (M02) hands the question to the human teacher. A sum ("Solve 3x + 5 = 20") is worked out with SymPy, source "SymPy". With `avatar_id`: only from the sets attached to that avatar; without a set `sure` is False and the sentence says that he has no lessons yet | `{"kind": "about the lesson", "sure": False, "sentences": [], "side_note": "", "sources": []}` |
| `knowledge.sets(c, avatar_id)` | M04, 4.1 | list of `{"id", "name", "subject", "grade", "language", "version", "books": [{"id", "title", "pages", "licence", "allowed_by"}]}`: the sets attached to that avatar (`core.avatar.id` or its `trainer_id`), only approved books | `[]` |
| `knowledge.chapter(c, book_id, first_page=None, last_page=None, avatar_id=None)` | M04, 4.1 | list of `{"text", "book", "page", "paragraph"}` in the order of the book; only an approved book, and with `avatar_id` only one of its attached sets | `[]` |
| `knowledge.forget_avatar(c, avatar, *, by, person_id=None, ref="")` | M04, 4.1 (made by M19) | only for the studio's delete (M19), by the maker or UAvatar's admin, with the connection of that delete: every set attached to the avatar (its name in module 1) is detached in the same transaction, and one line `knowledge.avatar_deleted` goes into the knowledge log (sets, who; `ref` instead of the name); gives the number of sets. It looks for itself: an avatar that any school still has in `core.avatar` keeps its sets, 409 `avatar_there`; so first the own row, then this. No route of its own | `0` |
| `lessons.for_door(c, topic, level, language, set_ids)` | M21, 4.4 | an approved lesson in the form `Lesson` of `trainer/contract/openapi.json` that was made from one of these sets, as a dictionary, or `None`; `topic` may be `lesson:<id>` | `None`: the door says that there is no lesson for this topic yet |
| `studio.all_avatars(c)` | M19, 19.1 | for the page "Knowledge admin" only, with `db.platform()`: list of `{"trainer_id", "name", "maker", "school", "state", "made_at"}` of all avatars made in the studio | `[]`: the page shows the avatars of `core.avatar` |
| `library.waiting(c, me)` | knowledge base (`school/modules/library`), 31 December 2026 | how many documents wait for the yes of `me`: for the school's office with the connection of its school, for UAvatar with `db.platform()`, 0 for everybody else; the start page of School Master and its bell show it | `0` |
| `knowledge.look_into`, `standing`, `hand_in`, `teach`, `let_go` and the others under "the knowledge base" in `knowledge/offers.py` | M04 (made with the module library) | only for the module library: read a document without keeping it, how a document stands with an avatar, hand it in to UAvatar (`knowledge.proposal`), UAvatar's yes with licence, take it back | none: the library does not work without them |
| `learning.topics(c, subject_id, grade=None, language="en")` | M05, first hour | list of `{"code", "name", "grade"}`, the name in that language | the three topics of `demo.py` |
| `learning.marks(c, people)` | M05, review 3 | list of `{"person", "quiz", "question", "right"}`: only of quizzes whose marks the teacher gave out, each answer with its newest mark (the teacher's word). An answer to a quiz that is missing here is answered and waiting: module 6 counts its right and wrong only from this | `[]`: every answer to a quiz waits |
| `learning.to_mark(c, person_id)` | M05, 27 December | how many answers wait for this teacher's word (their newest mark is only a suggestion), counted as the list of the quizzes counts them; the start page of M01 shows it | `None`: the start page counts the events `answer.given` without a mark |
| `learning.to_answer(c, person_id)` | M05, 31 December | how many open quizzes of the own classes this student has not handed in; the start page and the bell of M01 show it | 0 |
| `reports.levels(c, student_id)` | M06, 6.1 | `{topic code: {"level": 0 to 1, "answers": n}}`; fewer than 5 answers: the topic is missing | `{}` |
| `reports.pdf(html, landscape=False)` | M06, 6.4 | bytes of a PDF, A4 | `None`: the browser prints |
| `reports.trustee_classes(c, since, until=None)` | M06, 6.4 | for the trustee: `{class id: {"lessons", "present", "expected", "answers", "right", "wrong"}}` of the days that are over from `since` (a date) to `until` (default yesterday at the school), as module 6 kept each day the first time it was asked for. `lessons`: all lessons held; the rest only of lessons with at least ten students there and ten who answered. A late mark or answer never changes them | `{}` |
| `access.settings(c, person_id)` | M08, 8.2 | `{"captions": {...}, "text_size": 1.0, "contrast": False, "more_time": 1.0, "speech": 1.0, "simple": False, "answer_by": [...]}` | `{}` |
| | | `captions` is `{"on", "size", "colour": light/yellow/dark, "place": bottom/top, "sounds", "read"}`; `more_time` 1.0, 1.5, 2.0 or `None` for no time limit; `answer_by` some of voice, text, picture. The database shows his row only to himself, the teachers of his classes and work without a person (`db.school_by_id`); for everybody else it is the standard. Never into a report: it can say something about his health | |
| `access.time_for(c, person_id, seconds)` | M08, 8.2 | the seconds this person gets for a task that has `seconds` for everybody, rounded up; `None`: no time limit for him (PDF A1.4). Module 5 gives it to every timed quiz | `seconds` |
| `box.mode(c, session_id)` | M09, 9.3 | `online`, `weak` or `offline`: the last change of the line that the teacher's device saw during this lesson (a time offline arrives when the line is back) | `"online"` |
| `keep(me, {to, question, answer, session_id, call})` (page, from `modules/box/offers.tsx`) | M09, 9.2 | keeps an answer in the browser at once (IndexedDB: it survives a reload and a closed tab) with an id made on the spot, sends it when the line is there: in rounds to `POST /box/answers`, or with `call` to that call of your own module (see below), and deletes it only when the service names that id as saved | `call("POST", …)` of your own |
| `<module>.take_answer(c, me, item)` (offers.py of the module named in `to`, e.g. M05) | the module whose answers they are | stores one kept answer once by `item["id"]` (`insert … on conflict do nothing` or `events.record(…, id=item["id"], at=item["made_at"])`); checks person, class and question now, at arrival; returns `("saved" \| "had" \| "later" \| "refused", code)` | M09 keeps the answer waiting on the device |
| `<Offered name="box.Line" me={me} />`, `useLine()` | M09, 9.3 | the sign online, weak or offline with what still waits, in the header of every page (kit `App.tsx`); `useLine().mode` for a page that has to show less on a weak line | nothing; `"online"` |
| `<Offered name="box.SignOut" leave={leave} />`, `<Offered name="box.Left" />` | M09, 9.2 | the button "Sign out" of the header, which says first how many answers still wait on this device; and on the sign-in page how many answers wait here for their person (never whose) | the button of the kit; nothing |
| `POST /box/here` (the header of every page calls it, every few seconds) | M09, 9.3 | one word of an open page: which device and page, the mode of its line, how many pieces wait there. From it the teacher's page knows which device is away and since when; what a silent device holds is never called saved | nothing |
| `access.more_time(c, person_id)` | M08, 8.2 | `(1.5, since)`: 1.0, 1.5, 2.0 or `None` for no limit, and when he chose it (`None`: never). For a task that runs already: what he chose after his time was over must not open it again | `(1.0, None)` |
| `licences.allows(c, school_id, what)` | M12, 12.1 | True for `session`, `student`, `camera`, `assistant`, `api`, and the other switches `quizzes`, `reports`, `offline`, `knowledge_office`. `c` is a connection of that school. Ask it before each start of a lesson (`session`), not only when it is planned, and before each new student. "Today" is the school's own day in its time zone. An ended licence closes new lessons and students, never old data; a switch is off until UAvatar switches it on (camera, assistant, api and knowledge_office also in practice) | `True` in practice |
| `licences.switched(c, school_id, key)` | M12, 12.2 | True when UAvatar switched this function on for the school, without asking the plan. `knowledge_office` stays off until the owner gives that right (then `rights.may_manage_knowledge` may ask it) | `False` |
| `licences.state(c, school_id)` | M12, 12.1 | `{"state": "none", "future", "active", "ending" or "ended", "plan", "until", "seats", "students", "open_until", "practice"}`, without a price: for start pages | `{"state": "none", ...}` |
| `machines.face(c, session_id)` | M15, 15.2 | `{"state": "starting", "ready", "waiting", "none" or "unknown", "address": str, "wait": seconds}`. `unknown`: a face server is named, but nobody can say whether its one place is free: go on with the practice teacher and never connect to it "to look", because that ends the live face of the lesson that has the place | `{"state": "none", "address": "", "wait": 0}`: the practice teacher |
| `machines.health(c, school_id)` | M15, 15.1 | `"good"`, `"warning"`, `"bad"` or `"unknown"`: the health of the services of this school, for the page of all schools (M12). `c` is a connection of `db.platform()` | `"unknown"` |
| `machines.alarms(c, me)` | M15, 15.1 | how many alarms of the page "Servers and GPUs" UAvatar's admin has not acknowledged yet, for his start page (M17); 0 for everybody else. Alarms about rented GPUs and money count only with the second factor. `c` is a connection of `db.platform()` | `0` |
| `safety.keep_days(kind, c=None)` | M14, 14.1 | days until deletion, with `c` (a connection of a school) the number that this school chose; `None` when it has no fixed end (it goes with the person, the contract or the licence). The kinds stand under `keep` in docs/school/security/data.json, e.g. `sign_in_try` 90, `learning_record` 730, `audit` 730 | `365` |
| `safety.keep_decided(kind)` | M14, 14.1 | `True` only when the owner and a lawyer have said yes to this number of days; until then a page says that the number is a proposal | `False` |
| `safety.may(c, what)` | M14, care.py | does this school let the AI do this: `teach` in a lesson, `listen` to the questions of students, `marks` (propose them for texts), `parents` (show them the report of their child). The office switches it on the page `/sm/privacy`; no row: allowed. Read it at each use | `True` |
| `safety.asked(c)` | M14, care.py | how many requests about data (a copy, a correction, a deletion) this school has not answered yet, for the start page and the bell of the office (M17); a deletion that the school has said yes to waits for UAvatar and does not count. `c` is a connection of the school | `0` |
| `camera.on(c, session_id)` | M10, 10.1 | True while a camera counts people and raised hands in this lesson. Never a picture, never a number | `False` |
| `languages.of(c, person_id)` | M07, 7.1 | `"en"`, `"he"` or `"ar"`: the language in which this person reads the pages and the avatar speaks with him (his choice on the page "Languages", else his own, else that of the school) | `"en"` |
| `home.practice_schools()` | M17, 17.3 | the keys of the practice schools that module 17 builds by itself, e.g. `["cedar"]`: their people are `principal@cedar` and so on; only on a PC | `[]` |
| `<module>.export_person(c, person_id)` | every module with data of a person | a dictionary with everything it holds about him | `{}` |
| `classroom.send(c, session_id, kind, data, to="all")` | M02, 2.1 | sends to the screens of a session: `all`, `teacher`, `students` or one person's id | `None` |
| `<Offered name="access.Captions" text lang />` | M08, 8.1 | captions as the student has set them: size, colour, a sign that it is spoken, `who` (optional: the name before the sentence); a screen reader reads them only if he chose so; nothing when he turned them off. The box around it follows `data-place="top"` (the classroom's `.cl-caption` does) | the text in a `<p>` |
| `<Offered name="access.Button" me floating />` | M08, 8.1 | the one button for all this help; it is in the header of the kit's App.tsx and, `floating`, in a corner of a bare page | nothing |
| `<Offered name="learning.Question" question onAnswer />` | M05, 5.1 | one question with all ways to answer | nothing |
| `<Offered name="learning.Board" question />` | M05, 5.1 | the question of a quiz in class for the big screen (`classroom.send(..., "quiz", {"question": ...}, to="board")`), never with its key; `question` null: nothing. A screen that opens later asks `GET /learning/lessons/{session}/now` for the question shown now (`{"question": ... | null}`), since the live line brings only what comes after | nothing |
| `<Offered name="camera.Sign" session turn more big />` | M10, 10.1 | the sign "a camera counts here" for every screen of a lesson; `turn`: a number that grows with each message of the kind `camera`; `more`: with the link to the sheet; `big`: large, for the top of the big screen | nothing |
| `<Offered name="camera.Hands" session turn />` | M10, 10.1 | for the console of the teacher: "3 hands up", how many people, and that it is not certain. Nothing while no camera counts | nothing |
| `<Offered name="classroom.Live" session />` | M02, 2.4 | the running lesson: board, captions, teacher | the text "The lesson is not running" |

### Answers made without a line (M09, used by M05)

`keep(me, { to: "learning", call: "/learning/quizzes/<id>/answers", question, answer })` from `modules/box/offers.tsx`: with `call` the piece goes to that call of the module itself, with `answer` as its body and the `id` that the box made. The box keeps it in the browser until that call has answered with 2xx. No line, 401, 408, 429 and 5xx leave it there, and it is tried again later and later (at most every hour, or with "Send now"); every other 4xx is an answer to show to the person: the piece stays with `refused` (the code) and `say` until he lets it go on "Practice answers". So the call has to take the same `id` twice and count it once. `mine(uid, to)` gives what still waits, `onKept(on)` calls when something was kept, sent or refused, also by another page of this browser. A piece belongs to one person: another student at the same PC neither sees nor sends it.

Module 5 keeps with each answer `made_after` (seconds since the start that the service gave, `started_at` of `/learning/quizzes/{id}/play`, counted with the clock of the service) and `language` (of the page). Its service never drops an answer that comes late: it keeps it with `late` (`time`, `closed`, `handed_in`), `/play` says so to the student, and the teacher decides.

## 3. The avatar

Module 1 lives in `trainer/` with rules, calls and a service of its own (port 8788, `trainer/contract/openapi.json`, `docs/avatar-trainer`). Three doors join it to the school:

- **Out of the school, into the teacher:** `POST /knowledge/teacher/lesson` and `/knowledge/teacher/ask`, in the form of `docs/avatar-trainer/KNOWLEDGE.md`. Module 4 builds them.
- **Out of the class, to the teacher:** start, pause, go on, stop, mute, say, one step back, ask. Module 2 has the interface with two versions: a stand-in, and the service of module 1.
- **Into the pages of the class:** `frontend/src/teacher/offers.ts`: the strokes of the pen on the smart board and his moving hand, the same as in module 1's own player. A page of the school takes nothing else from that folder.

`core.avatar.trainer_id` is the name of the avatar there. Nobody except module 1 changes `trainer/` or `frontend/src/teacher`. A wish goes under "Ready for other modules" and "Waits for" of your status file and, in one line, to the owner.

## 4. Two walls and a door

1. Between schools: the database (`school_app` sees only its school). 2. Inside a school: `rights`. 3. The door: `people.WAYS`, a list of functions that find out who asks. Module 3 (sign-in), module 9 (classroom box) and module 11 (keys for programs) each append one. On a server (`SCHOOL_LIVE=1`) no stand-in works, neither for people nor for missing modules.

## 5. Avatars and their knowledge (the owner's decision, 27 December 2026)

- **Making an avatar:** only UAvatar's own people (UMaster, role `platform_admin`) and teachers (`rights.may_make_avatar`; the owner's decision of 31 December 2026, before that every adult): pictures, a name, a language and a voice, the checks, the training, looking at it, deleting it. Each sees only the own avatars; those of UMaster belong to no school and lie in `studio.ours`. Pictures of a real person need the signed consent form, as module 1 asks; never pictures of children. A training on a rented GPU costs money: it waits in a queue for the owner's yes. In practice mode the whole way runs at once.
- **What an avatar knows and teaches** is decided only by UAvatar's own admin (role `platform_admin`) on the page "Knowledge admin": upload books and papers, approve them, bind them into sets (subject, class level, language, version), attach sets to an avatar, take them away, try the avatar with a question and see book and page of the answer.
- **Nobody else gets in:** no entry in the menu, the page says "no right", and the service refuses every single call, also from the maker of the avatar, the teacher and the school office. The wall is in the service and in the database, not only in the page. The admin signs in with a second factor; each change stands in the log (`events.audit`).
- **The one place that decides:** `rights.may_manage_knowledge(me, school_id=None)` and, for the calls, `me: Person = rights.knowledge_admin()`. The switch `rights.KNOWLEDGE_BY_SCHOOL_OFFICE` gives the right later to the office of each school, for its own school only (PDF 2.3), without building anything again.
- **An avatar answers only from the sets attached to it** (`avatar_id` in `knowledge.search` and `knowledge.answer`, `avatar` in the two doors of KNOWLEDGE.md). Without a set it says that it has no lessons yet, and teaches nothing.
- **A teacher** chooses among the lessons of the attached sets (PDF 2.2) and may hand in material of his own as a proposal, which the admin accepts or refuses (PDF 4.2).


## 6. Parts with numbers of their own (27 December 2026)

| Number | Part | Folders | Prompt |
|---|---|---|---|
| 17 | Home, start pages and the show | `school/modules/home`, `frontend/src/school/modules/home` | [M17](modules/M17.md) |
| 18 | Masters, the lists of a school: tasks 3.3, 3.4 and 3.7 of module 3 | `school/modules/masters`, `frontend/src/school/modules/masters` | [M18](modules/M18.md) |
| 19 | Studio: UMaster and teachers make avatars | `school/modules/studio`, `frontend/src/school/modules/studio` | [M19](modules/M19.md) |
| 20 | Live talk of the teacher (module 1) | `trainer/live`, `frontend/src/teacher` | [M20](modules/M20.md) |
| 21 | Lessons: from a chapter to a lesson (task 4.4 of module 4) | `school/modules/lessons`, `frontend/src/school/modules/lessons` | [M21](modules/M21.md) |
| 22 | The simple design of 31 December 2026: the pages of the four roles, UMaster's own calls, the Knowledge base | `frontend/src/school/modules/um`, `sm`, `te`, `st`, `library`; `school/modules/um`, `library` | [status](status/M22.md) |

Their ports come from the number as for all others (service 8900 + number, pages 5300 + number). A copy of an agent writes its number into the file `.module` of its folder. No folder may be called `avatars`: git ignores that name.

