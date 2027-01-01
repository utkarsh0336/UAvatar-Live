"""Which rows a classroom box gets from the centre, and which it brings back (module 9, tasks 9.1 and 9.2).

There are no conflicts to solve, because every row has one place where it changes:
- down: classes, people, lessons, settings change only in the centre. The box gets the rows of the classes of its room, and nothing of anybody else.
- up: what happens in a class changes only where the class is held. What happened is added and never changed (events, answers, marks); how a class stands (its state, who is in it,
  whose hand is up) is the word of the box from the moment the class begins there.

DOWN and UP are the whole list; a table that is not in them never leaves its place. The same file is used on both sides: the centre reads with `down` and stores with `up`
(centre.py), the box stores with `put` and reads with `waiting` (school/boxed/sync.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb

# ---- down: from the centre to the box


@dataclass(frozen=True)
class Down:
    """One table as a box gets it. `where`: which rows, with x for the row and %(classes)s, %(people)s, %(grades)s, %(lessons)s, %(devices)s.
    hide: what is left out, as a jsonb that is laid over the row. by: the time of its last change; "": the table has none, and a row in it never changes.
    own: on the box, a row that the box itself answers for: what comes down never changes it and never takes it away.
    only: a row that is there already gets only these columns anew. door: the school cannot read it, only the door of the sign-in."""
    table: str
    where: str
    hide: str = ""
    by: str = "changed_at"
    key: str = "x.id"
    own: str = ""
    only: tuple[str, ...] = ()
    door: bool = False


_STARTED = "exists (select from core.session o where o.id = {} and o.state <> 'planned')"
_QUIZ = "exists (select from learning.quiz o where o.id = {} and o.place = 'class' and o.state <> 'ready')"
_HERS = "x.person_id = any(%(people)s)"
_CLASS = "x.class_id = any(%(classes)s)"
_QUIZZES = "select q.id from learning.quiz q where q.class_id = any(%(classes)s) and q.place = 'class' and q.state in ('ready', 'open')"

DOWN = (
    Down("core.school", "true"),
    Down("core.year", "x.id in (select k.year_id from core.class k where k.id = any(%(classes)s))"),
    Down("core.subject", "true"),
    Down("core.person", "x.id = any(%(people)s)", hide="case when x.kind = 'student' then '{\"email\": null}'::jsonb else '{}'::jsonb end"),  # a student signs in with the card
    Down("core.role", f"{_HERS} and x.role in ('student', 'teacher')", hide="'{\"position\": \"\"}'::jsonb"),  # nobody runs the school from a box
    Down("core.class", "x.id = any(%(classes)s)"),
    Down("core.class_student", _CLASS),
    Down("core.teaches", _CLASS),
    Down("core.slot", _CLASS),
    Down("masters.free", "true"), Down("masters.term", "x.year_id in (select k.year_id from core.class k where k.id = any(%(classes)s))"),
    Down("masters.change", "x.slot_id in (select s.id from core.slot s where s.class_id = any(%(classes)s))"),
    Down("core.avatar", "x.active"),
    Down("core.device", "x.id = any(%(devices)s)", hide="'{\"key_hash\": null}'::jsonb"),
    Down("core.lesson", "x.state = 'approved' and x.id = any(%(lessons)s)", hide="'{\"approved_by\": null}'::jsonb"),
    Down("languages.lesson", "x.lesson_id = any(%(lessons)s)", hide="'{\"read_by\": null}'::jsonb"),  # the words of the lesson in the language of the class
    Down("core.session", f"{_CLASS} and x.state = 'planned' and x.planned_at between now() - interval '1 day' and now() + interval '21 days'", own="x.state <> 'planned'"),
    Down("classroom.run", f"x.session_id in (select s.id from core.session s where s.class_id = any(%(classes)s) and s.state = 'planned' and s.planned_at between now() - interval '1 day' and now() + interval '21 days')",
         own=_STARTED.format("x.session_id")),
    Down("classroom.talk", f"x.session_id in (select s.id from core.session s where s.class_id = any(%(classes)s) and s.state = 'planned' and s.planned_at between now() - interval '1 day' and now() + interval '21 days')",
         own=_STARTED.format("x.session_id")),
    Down("classroom.manner", "true"),
    # Never the second factor and never a start code: they stay in the centre. And nothing of somebody who also runs the school: he signs in only there
    Down("people.secret", f"{_HERS} and x.person_id not in (select o.person_id from core.role o where o.role = 'school_admin')", door=True, only=("password", "password_at")),
    Down("people.agreed", _HERS, hide="'{\"by_name\": \"\"}'::jsonb"),
    Down("access.setting", _HERS),
    Down("languages.choice", _HERS),
    Down("safety.may", "true"),
    Down("camera.class_yes", _CLASS),
    Down("camera.attention_yes", _CLASS),
    Down("licences.plan", "true", hide="'{\"price\": 0}'::jsonb"),
    Down("licences.licence", "true", hide="'{\"note\": \"\"}'::jsonb"),
    Down("licences.switch", "true"),
    Down("learning.topic", "x.id in (select i.topic_id from learning.question i join learning.quiz_question z on z.question_id = i.id where z.quiz_id in (" + _QUIZZES + "))"),
    Down("learning.question", "x.id in (select z.question_id from learning.quiz_question z where z.quiz_id in (" + _QUIZZES + "))",
         own="exists (select from learning.quiz_question z where z.question_id = x.id and " + _QUIZ.format("z.quiz_id") + ")"),
    Down("learning.quiz", f"{_CLASS} and x.place = 'class' and x.state in ('ready', 'open')", own="x.state <> 'ready'"),  # a quiz for home is done at home
    Down("learning.quiz_question", "x.quiz_id in (" + _QUIZZES + ")", own=_QUIZ.format("x.quiz_id")),
    # what the avatar of this school knows: the approved books of the sets that are attached to it, for the grades of these classes
    Down("knowledge.kset", "(x.grade = any(%(grades)s) or x.grade = 0) and x.id in (select a.set_id from knowledge.attached a join core.avatar v on v.trainer_id = a.avatar)", by=""),
    Down("knowledge.attached", "x.avatar in (select v.trainer_id from core.avatar v) and x.set_id in (select s.id from knowledge.kset s where s.grade = any(%(grades)s) or s.grade = 0)",
         by="", key="md5(x.avatar || x.set_id)::uuid"),
    Down("knowledge.book", "x.id in (select z.book_id from knowledge.set_book z join knowledge.kset s on s.id = z.set_id join knowledge.attached a on a.set_id = s.id join core.avatar v on v.trainer_id = a.avatar where s.grade = any(%(grades)s) or s.grade = 0)", by=""),
    Down("knowledge.set_book", "x.set_id in (select a.set_id from knowledge.attached a join core.avatar v on v.trainer_id = a.avatar join knowledge.kset s on s.id = a.set_id where s.grade = any(%(grades)s) or s.grade = 0)",
         by="", key="md5(x.set_id::text || x.book_id)::uuid"),
    Down("knowledge.passage", "x.book_id in (select z.book_id from knowledge.set_book z join knowledge.kset s on s.id = z.set_id join knowledge.attached a on a.set_id = s.id join core.avatar v on v.trainer_id = a.avatar where s.grade = any(%(grades)s) or s.grade = 0)", by=""),
)
TABLES = {d.table: d for d in DOWN}
AGAIN = timedelta(minutes=5)  # asked for once more each time: a change that was written while the last round was read has an earlier time than what was read


def scope(c: psycopg.Connection, classes: list[str], devices: list[str]) -> dict:
    """What belongs to these classes: their students and teachers, their grades, and the approved lessons of their subjects."""
    people = c.execute("""select person_id as id from core.class_student where class_id = any(%(k)s) union select person_id from core.teaches where class_id = any(%(k)s)
                          union select in_charge from core.class where id = any(%(k)s) and in_charge is not null
                          union select teacher_id from core.session where class_id = any(%(k)s) and state = 'planned' and teacher_id is not null""", {"k": classes}).fetchall()
    lessons = c.execute("""select distinct l.id from core.lesson l join core.class k on k.grade = l.grade and k.id = any(%(k)s) join core.teaches t on t.class_id = k.id and t.subject_id = l.subject_id
                           where l.state = 'approved' union select lesson_id from core.session where class_id = any(%(k)s) and state = 'planned' and lesson_id is not null""", {"k": classes}).fetchall()
    grades = c.execute("select distinct grade from core.class where id = any(%s)", (classes,)).fetchall()
    return {"classes": classes, "devices": devices, "people": [r["id"] for r in people], "lessons": [r["id"] for r in lessons], "grades": [r["grade"] for r in grades]}


def _row(d: Down) -> str:
    plain = "jsonb_build_object('id', x.id, 'school_id', x.school_id, 'person_id', x.person_id, 'password', x.password, 'password_at', x.password_at, 'changed_at', x.changed_at)" if d.door \
        else "to_jsonb(x)" + (" - 'words'" if d.table == "knowledge.passage" else "")  # words: the database of the box makes them itself
    return f"{plain} || {d.hide}" if d.hide else plain


def changed(c: psycopg.Connection, d: Down, inside: dict, at: str | None, after: str | None, most: int) -> list[dict]:
    """The rows of this table that changed since then, the oldest change first: at most `most`, and the next call goes on behind the last one."""
    if not d.by:
        return []
    return c.execute(f"""select {d.key}::text as id, x.{d.by} as at, ({_row(d)}) as row from {d.table} x where ({d.where})
                         and (%(at)s::timestamptz is null or (x.{d.by}, {d.key}) > (%(at)s::timestamptz, coalesce(%(after)s::uuid, '00000000-0000-0000-0000-000000000000'::uuid)))
                         order by x.{d.by}, {d.key} limit %(most)s""", inside | {"at": at, "after": after, "most": most}).fetchall()


def wanted(c: psycopg.Connection, d: Down, inside: dict, ids: list[str]) -> list[dict]:
    """Rows that the box has not got although it should, such as a student who moved into the class: the row itself did not change."""
    return c.execute(f"select {d.key}::text as id, ({_row(d)}) as row from {d.table} x where ({d.where}) and {d.key} = any(%(ids)s::uuid[])", inside | {"ids": ids}).fetchall()


def ids(c: psycopg.Connection, d: Down, inside: dict | None = None) -> tuple[str, list[str]]:
    """All rows that belong on the box, and one short mark for the whole list. On the box itself (inside is None): all that lie there and are not its own."""
    where = f"({d.where})" if inside is not None else f"not ({d.own})" if d.own else "true"
    row = c.execute(f"select md5(coalesce(string_agg(i, ',' order by i), '')) as mark, coalesce(array_agg(i order by i), '{{}}') as ids from (select {d.key}::text as i from {d.table} x where {where}) l",
                    inside or {}).fetchone()
    return row["mark"], row["ids"]


def put(c: psycopg.Connection, d: Down, rows: list[dict]) -> int:
    """On the box: these rows as the centre has them, with their own times. The connection is the owner of the database, and its triggers are off (session_replication_role), so that no
    row gets a new name or a new time. A row that the box answers for stays as it is."""
    if not rows:
        return 0
    has = _columns(c, d.table)
    columns = [k for k in rows[0] if k in has]  # a box that is one version behind leaves out what it does not know
    key = {"knowledge.attached": "avatar, set_id", "knowledge.set_book": "set_id, book_id"}.get(d.table, "id")
    new = [k for k in (d.only or columns) if k in columns and k not in key.split(", ")] + (["changed_at"] if d.only else [])
    sets = ", ".join(f"{k} = excluded.{k}" for k in new)
    own = f"where not ({d.own})" if d.own else ""
    done = c.execute(f"""insert into {d.table} as x ({', '.join(columns)}) select {', '.join(columns)} from jsonb_populate_recordset(null::{d.table}, %s)
                         on conflict ({key}) do {f'update set {sets} {own}' if sets else 'nothing'}""", (Jsonb(rows),)).rowcount
    return done


def _columns(c: psycopg.Connection, table: str) -> dict[str, str]:
    """The columns of a table that can be written, with their type."""
    return {r["name"]: r["type"] for r in c.execute("select attname as name, format_type(atttypid, null) as type from pg_attribute where attrelid = %s::regclass and attnum > 0 and not attisdropped and attgenerated = ''",
                                                    (table,)).fetchall()}


# ---- up: from the box to the centre


@dataclass(frozen=True)
class Up:
    """One table as a box brings it back. twice: the columns that name the same thing even if its id is another (a student joins a class once).
    sets: what may change afterwards, and then the newer word of the box counts; empty: what happened never changes. times: what the clock of the box wrote (see `by_our_clock`).
    session, person: the columns that say in which class and about whom."""
    table: str
    times: tuple[str, ...]
    twice: tuple[str, ...] = ()
    sets: tuple[str, ...] = ()
    session: str = "session_id"
    person: str = "person_id"
    old: str = ""  # on the box: when a row is old enough to go, if it does not go with its class


UP = (
    Up("core.session", ("started_at", "ended_at"), sets=("state", "mode", "lesson_id", "avatar_id", "teacher_id", "started_at", "ended_at"), session="", person=""),
    Up("classroom.run", ("since",), twice=("session_id",), sets=("position", "since", "muted", "approval", "skipped", "seq"), person=""),
    Up("classroom.participant", ("joined_at", "hand_at"), twice=("session_id", "person_id"), sets=("hand_up", "hand_at", "named")),
    Up("classroom.question", ("at",), sets=("state", "answer", "text")),
    Up("classroom.talk", (), twice=("session_id",), sets=("spoken", "rate", "held", "praised"), person=""),
    Up("classroom.answer", ("at",), twice=("session_id", "person_id", "step"), sets=("way", "text", "right_", "tries", "at")),  # a second try takes the place of the first
    Up("learning.quiz", ("opened_at", "closed_at"), sets=("state", "session_id", "shown", "opened_at", "closed_at"), person=""),
    Up("learning.attempt", ("started_at", "until", "sent_at"), twice=("quiz_id", "person_id"), sets=("sent_at", "until", "free"), session=""),
    Up("learning.answer", ("at",), twice=("quiz_id", "question_id", "person_id")),
    Up("learning.mark", ("at",), session="", person=""),
    Up("core.event", ("at",), old="at"),
    Up("safety.refused", (), sets=("n",), session="", old="hour"),  # how often somebody asked for what they may not see
    Up("box.answer", ("made_at",), old="came_at"),
    Up("box.line", ("made_at",), old="came_at"),
    Up("box.round", ("at",), session="", old="at"),
    Up("core.audit", (), session="", person="", old="at"),
)
UPS = {u.table: u for u in UP}
# What a class does, as an event; and what is done on a box, for the log of the school. Everything else is refused: with the key of a stolen box nobody writes another word into them.
HAPPENS = frozenset({"session.started", "session.state", "session.mode", "student.joined", "student.left", "hand.raised", "question.asked", "answer.given", "answer.marked"})
LOGGED = frozenset({"session.planned", "session.approval", "session.skipped", "session.muted", "session.unmuted", "camera.started", "camera.stopped", "camera.not_opened", "language.chosen",
                    "people.signed_in", "people.sign_in_failed", "people.signed_out", "people.factor_on", "people.spare_codes_made",
                    "report.read", "report.exported", "access.seen", "safety.seen", "roster.exported"})  # the last ones: who looked at what of a student, also without internet


def by_our_clock(row: dict, u: Up, off: float) -> dict:
    """The clock of a school PC can be wrong. With every round the box says what its clock shows, and its times are moved by the difference."""
    if not off:
        return row
    moved = lambda t: (datetime.fromisoformat(t) + timedelta(seconds=off)).isoformat()
    return row | {k: moved(row[k]) for k in u.times if row.get(k)}


def waiting(c: psycopg.Connection, u: Up, most: int) -> list[dict]:
    """On the box: rows that the centre has not named yet in the state that they have now, the oldest first. boxed.sent: school/boxed/box.sql."""
    return c.execute(f"""select x.id::text as id, x.changed_at as at, to_jsonb(x) as row from {u.table} x left join boxed.sent s on s.of_table = %s and s.row_id = x.id
                         where s.changed_at is distinct from x.changed_at order by x.changed_at, x.id limit %s""", (u.table, most)).fetchall()


def size(row: dict) -> int:
    return len(json.dumps(row, default=str))
