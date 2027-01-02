"""Module 17, the front door: a start page for each person, the page of all modules, the AI teacher of the school, and the show in ten steps.

    GET /home/start            what matters today for the person who asks, with real numbers, and the next steps
    GET /home/modules          the sixteen modules, each with its word from its own status file: works, practice data or being built
    GET /home/show             the ten steps of the show and the modules that each one needs (practice only)
    GET /home/teacher          the AI teacher of this school with his pictures, clips and voice, from the service of module 1
    GET /home/teacher/file     one of these files, passed on from the service of module 1
    GET /home/scene/{name}     the AI teacher at the smart board, for the cards of the classes and the sign-in page (open: he is nobody, an AI made him)
    GET /home/look             the private page "His look", only for UAvatar's own admin and only in practice mode: look.py

On a PC the service builds the third practice school, Cedar Hill, when it starts (practice.py). The tests do not: they keep Haifa and Bergen alone.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header
from fastapi.responses import Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from school import db, offers, rights
from school.people import Person, need
from school.problems import Refused
from school.settings import REPO, practice

from . import look
from . import practice as cedar

EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
# "The last three weeks" on every page: today and the 21 whole days before it in the school's own time zone, so a number never changes with the hour.
SINCE = "(select (date_trunc('day', now() at time zone z.time_zone) - interval '21 days') at time zone z.time_zone from core.school z where z.id = core.this_school())"
SMALLEST = 10  # a group of fewer students is not shown to the trustee: its numbers would be those of a child
log = logging.getLogger("school.home")


@asynccontextmanager
async def _start(_):
    """On a PC: the third practice school, once. HOME_PRACTICE_SCHOOL=0 leaves it out. A mistake here never stops the service."""
    if practice() and os.environ.get("HOME_PRACTICE_SCHOOL", "1") != "0":
        try:
            if made := await run_in_threadpool(cedar.build):
                log.warning("home: the practice school %s was built: %s", cedar.NAME, made)
        except Exception:
            log.exception("home: the practice school could not be built")
    yield


router = APIRouter(lifespan=_start)
router.include_router(look.router, prefix="/look")


# ---------------------------------------------------------------- the start page
class Number(BaseModel):
    key: str
    n: int
    of: int | None = None  # "n of of"; with unit "%" n is a percentage and `of` the count behind it


class Lesson(BaseModel):
    day: date
    at: str
    minutes: int
    class_name: str
    subject: str
    teacher: str
    now: str  # done, now, later
    title: str | None = None  # of the prepared lesson, if one is held or planned at this hour
    live: bool = False  # the AI teacher is teaching it at this moment


class Step(BaseModel):
    key: str
    path: str
    module: int
    n: int | None = None


class Table(BaseModel):
    kind: str
    rows: list[dict[str, Any]]


class Start(BaseModel):
    who: str  # platform, office, principal, teacher, student, parent, trustee
    name: str
    school: str
    practice: bool
    today: date
    clock: str
    numbers: list[Number]
    lessons: list[Lesson]  # today
    next: Lesson | None  # the next one after today, when today has none left
    steps: list[Step]
    tables: list[Table]
    hidden: int = 0  # groups left out because they are smaller than SMALLEST (the trustee)
    around: list[Lesson] = []  # the office and the principal: what the AI teacher teaches at this moment in the school, or else the next period of another day
    may_use: bool = True  # a student: may he use the AI himself (rights.students_may_use)


def who_is(me: Person) -> str:
    if me.is_a("platform_admin"):
        return "platform"
    if me.is_a("school_admin"):
        return "principal" if "principal" in me.positions else "office"
    if me.is_a("teacher"):
        return "teacher"
    if me.is_a("guardian"):
        return "trustee" if "trustee" in me.positions else "parent"
    return "student"


@router.get("/start")
def start(me: Person = need(*EVERYONE)) -> Start:
    who = who_is(me)
    if who == "platform":
        return _platform(me)
    with db.school(me) as c:
        school = c.execute("""select name, (now() at time zone time_zone)::date as today, extract(isodow from now() at time zone time_zone)::int as weekday,
                                     to_char(now() at time zone time_zone, 'HH24:MI') as clock from core.school""").fetchone()
        page = Start(who=who, name=me.name, school=school["name"], practice=practice(), today=school["today"], clock=school["clock"], numbers=[], lessons=[], next=None, steps=[], tables=[])
        {"office": _office, "principal": _principal, "teacher": _teacher, "student": _student, "parent": _parent, "trustee": _trustee}[who](c, me, page, school)
        if answers := offers.ask("um.help_new", c, me.id, stand_in=0):
            page.steps = [Step(key="help_new", path="/home/help", module=12, n=answers), *page.steps]
        if who in ("office", "principal") and not offers.ask("um.whole", me, stand_in=True):
            _only_named(me, page)
        return page


def _right(e: str = "e") -> str:
    """Right, wrong or waiting (null) for one answer.given event e: the one place of this page that decides it, by the rule of module 5 (learning.right_sql),
    as the reports do: an answer to a quiz only by the mark the teacher gave out, his word; before that it waits; an answer without a quiz as it came."""
    return offers.ask("learning.right_sql", e, stand_in=f"(case {e}.data->>'right' when 'true' then true when 'false' then false end)")


def _waits(e: str = "e") -> str:
    """Whether an answer without a mark waits for one that a teacher can give in this app, as the reports and the teacher's own number count it."""
    return offers.ask("learning.waits_sql", e, stand_in=f"(jsonb_typeof({e}.data->'right') = 'null')")


def _classes(c, classes: list[str], teacher: str | None = None) -> list[dict]:
    """Each class with its lessons with the AI teacher in the last three weeks: how many students came of those who could, and how many answers were right of
    those that were marked. All counts stay in the rows, so that the totals of a page are the sums of its rows."""
    rows = c.execute(f"""
        with s as (select id, class_id from core.session where state = 'ended' and started_at >= {SINCE} and class_id = any(%(classes)s::uuid[])
                   and (%(teacher)s::uuid is null or teacher_id = %(teacher)s::uuid)),
             came as (select s.class_id, count(distinct (e.session_id, e.person_id)) as n from core.event e join s on s.id = e.session_id where e.kind = 'student.joined' group by 1),
             answers as (select s.class_id, count(*) filter (where {_right()} is not null) as marked, count(*) filter (where {_right()}) as right_n
                         from core.event e join s on s.id = e.session_id where e.kind = 'answer.given' group by 1)
        select k.id, k.name, k.grade, coalesce(p.shown_name, '') as in_charge, k.in_charge = %(me)s::uuid as mine,
               (select count(*) from core.class_student x where x.class_id = k.id) as students,
               (select count(*) from s where s.class_id = k.id) as sessions,
               (select count(*) from s join core.class_student x on x.class_id = s.class_id where s.class_id = k.id) as expected,
               coalesce(came.n, 0) as came, coalesce(answers.marked, 0) as marked, coalesce(answers.right_n, 0) as right_n,
               (select max(started_at) from core.session x where x.class_id = k.id and x.state = 'ended') as last
        from core.class k left join core.person p on p.id = k.in_charge left join came on came.class_id = k.id left join answers on answers.class_id = k.id
        where k.id = any(%(classes)s::uuid[]) and k.year_id = masters.this_year() order by k.grade, k.name""", {"classes": classes, "teacher": teacher, "me": teacher}).fetchall()
    for r in rows:
        r["id"], r["attendance"], r["right"] = str(r["id"]), _percent(r["came"], r["expected"]), _percent(r["right_n"], r["marked"])
    return rows


def _percent(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def _sum(rows: list[dict], *keys: str) -> dict[str, int]:
    return {k: sum(r[k] for r in rows) for k in keys}


NEXT = 30  # days


def _today(c, school: dict, where: str, values: dict) -> list[Lesson]:
    rows = c.execute(f"""select to_char(t.starts, 'HH24:MI') as at, t.minutes, k.name as class_name, s.name as subject, coalesce(p.shown_name, '') as teacher,
                                case when t.starts + make_interval(mins => t.minutes) <= %(clock)s::time then 'done' when t.starts <= %(clock)s::time then 'now' else 'later' end as now,
                                held.title, coalesce(held.live, false) as live
                         from masters.planned(%(today)s, %(today)s) t join core.class k on k.id = t.class_id join core.subject s on s.id = t.subject_id left join core.person p on p.id = t.person_id
                         join core.school z on z.id = k.school_id left join lateral (
                             select l.title, x.state in ('running', 'paused', 'taken_over') as live, abs(extract(epoch from (coalesce(x.started_at, x.planned_at) at time zone z.time_zone) - (%(today)s::date + t.starts))) as off
                             from core.session x left join core.lesson l on l.id = x.lesson_id where x.class_id = t.class_id and x.subject_id = t.subject_id order by off limit 1) held on held.off < 45 * 60
                         where t.happens and {where} order by t.starts, k.grade, k.name""",
                     values | {"clock": school["clock"], "today": school["today"]}).fetchall()
    return [Lesson(day=school["today"], **r) for r in rows]


def _next(c, school: dict, where: str, values: dict) -> Lesson | None:
    """The first lesson after today as it really takes place (masters.planned), at most NEXT days ahead: after the holidays too."""
    row = c.execute(f"""select t.day, to_char(t.starts, 'HH24:MI') as at, t.minutes, k.name as class_name, s.name as subject, coalesce(p.shown_name, '') as teacher, 'later' as now
                        from masters.planned(%(today)s::date + 1, %(today)s::date + %(most)s) t join core.class k on k.id = t.class_id join core.subject s on s.id = t.subject_id left join core.person p on p.id = t.person_id
                        where t.happens and {where} order by t.day, t.starts, k.grade, k.name limit 1""", values | {"today": school["today"], "most": NEXT}).fetchone()
    return Lesson(**row) if row else None


def _lessons_of(page: Start, c, school: dict, where: str, values: dict) -> None:
    page.lessons = _today(c, school, where, values)
    if not any(x.now != "done" for x in page.lessons):
        page.next = _next(c, school, where, values)


def _period(page: Start, c, school: dict) -> None:
    """The office and the principal: the lessons of the whole school that run now or come next today, one period, not the whole day."""
    _lessons_of(page, c, school, "true", {})
    left = [x for x in page.lessons if x.now != "done"]
    # one period: the one now or next; after the last one, the last one (done), so that "no lessons today" is said only when there were none
    page.lessons = [x for x in left if x.at == left[0].at] if left else [x for x in page.lessons if x.at == page.lessons[-1].at]


def _to_mark(c, me: Person) -> int:
    """Answers that wait for this teacher's mark: of his classes, in the subjects he teaches there. Module 5 counts them, as its own list shows them:
    a quiz on paper that has no page to mark it on is not a thing to do. Without module 5: the answers without a mark."""
    counted = offers.ask("learning.to_mark", c, me.id, stand_in=None)
    if counted is not None:
        return counted
    return c.execute("""select count(*) as n from core.event e join core.class_student x on x.person_id = e.person_id
                        join core.teaches t on t.class_id = x.class_id and t.person_id = %s join core.subject s on s.id = t.subject_id and s.code = e.data->>'subject'
                        where e.kind = 'answer.given' and jsonb_typeof(e.data->'right') = 'null'""", (me.id,)).fetchone()["n"]


def _topics(c, students: list[str], sessions_of: str | None = None) -> list[dict]:
    rows = c.execute(f"""select e.data->>'topic' as topic, count(*) filter (where {_right()} is not null) as marked,
                                count(*) filter (where {_right()}) as right_n
                         from core.event e left join core.session s on s.id = e.session_id
                         where e.kind = 'answer.given' and e.at >= {SINCE} and e.person_id = any(%(students)s::uuid[])
                           and (%(teacher)s::uuid is null or s.teacher_id = %(teacher)s::uuid) group by 1 order by 1""", {"students": students, "teacher": sessions_of}).fetchall()
    return [r | {"right": _percent(r["right_n"], r["marked"])} for r in rows if r["topic"]]


def _teacher(c, me: Person, page: Start, school: dict) -> None:
    mine = sorted(rights.classes(c, me))
    rows = _classes(c, mine, me.id)
    total = _sum(rows, "sessions", "came", "expected", "right_n", "marked")
    mark = _to_mark(c, me)
    waiting = c.execute("""select count(*) as n from core.lesson l where l.state in ('draft', 'checked')
                           and exists (select from core.teaches t join core.class k on k.id = t.class_id where t.person_id = %s and t.subject_id = l.subject_id and k.grade = l.grade)""",
                        (me.id,)).fetchone()["n"]
    students = sorted(rights.students(c, me))
    page.numbers = [Number(key="my_classes", n=len(rows)), Number(key="my_students", n=len(students)), Number(key="lessons_3w", n=total["sessions"]),
                    Number(key="attendance", n=_percent(total["came"], total["expected"]) or 0, of=total["expected"]),
                    Number(key="right", n=_percent(total["right_n"], total["marked"]) or 0, of=total["marked"]), Number(key="to_mark", n=mark)]
    _lessons_of(page, c, school, "t.person_id = %(me)s", {"me": me.id})
    # what waits for the teacher, with a number: it stands in the bell too. First a class that runs now, then the marks, then the ideas of module 6.
    hands, ideas, plans = offers.ask("classroom.waits", c, me.id, stand_in=0), offers.ask("reports.ideas", c, me, stand_in=0), offers.ask("reports.plans_due", c, me, stand_in=0)
    evening = offers.ask("reports.evening_page", c, me, stand_in=0)
    calls = offers.ask("learning.calls", c, me.id, stand_in=0)  # a student may have asked for help in an answer: before everything else
    page.steps = [s for s in (Step(key="calls", path="/te/quizzes", module=5, n=calls) if calls else None,
                              Step(key="hands", path="/te/live", module=2, n=hands) if hands else None,
                              Step(key="evening", path="/reports/evening", module=6, n=evening) if evening else None,
                              Step(key="mark", path="/te/quizzes", module=5, n=mark) if mark else None,
                              Step(key="start_lesson", path="/te/setup", module=2),
                              Step(key="ideas", path="/te/tips", module=6, n=ideas) if ideas else None,
                              Step(key="plans", path="/te/students", module=6, n=plans) if plans else None,
                              Step(key="approve", path="/lessons", module=21, n=waiting) if waiting else None,
                              Step(key="reports", path="/reports", module=6), Step(key="meet", path="/home/teacher", module=17),
                              Step(key="studio", path="/studio", module=19)) if s]
    page.tables = [Table(kind="classes", rows=rows), Table(kind="topics", rows=_topics(c, students, me.id))]


def _student(c, me: Person, page: Start, school: dict) -> None:
    mine = sorted(rights.classes(c, me))
    rows = _classes(c, mine)
    held = sum(r["sessions"] for r in rows)
    came = c.execute(f"""select count(distinct e.session_id) as n from core.event e join core.session s on s.id = e.session_id
                         where e.kind = 'student.joined' and e.person_id = %s and s.state = 'ended' and s.started_at >= {SINCE}""", (me.id,)).fetchone()["n"]
    mine_now = c.execute(f"""select count(*) filter (where e.kind = 'question.asked') as asked,
                                    count(*) filter (where e.kind = 'answer.given' and {_right()} is not null) as marked,
                                    count(*) filter (where e.kind = 'answer.given' and {_right()}) as right_n,
                                    count(*) filter (where e.kind = 'answer.given' and {_waits()}) as waiting
                             from core.event e where e.person_id = %s and e.at >= {SINCE}""", (me.id,)).fetchone()
    page.numbers = [Number(key="came", n=came, of=held), Number(key="asked", n=mine_now["asked"]),
                    Number(key="my_right", n=_percent(mine_now["right_n"], mine_now["marked"]) or 0, of=mine_now["marked"]), Number(key="waiting", n=mine_now["waiting"])]
    may = [k for k in mine if rights.students_may_use(c, k)]
    page.may_use = bool(may)
    _lessons_of(page, c, school, "t.class_id = any(%(classes)s::uuid[])", {"classes": mine})
    runs = c.execute("select count(*) as n from core.session where state in ('running', 'paused', 'taken_over') and class_id = any(%s::uuid[])", (may,)).fetchone()["n"]
    # with a number a step waits for the student and stands in the bell. How many quizzes are open only module 5 knows.
    page.steps = [Step(key="join", path="/st", module=2, n=runs or None), Step(key="quiz", path="/st/quizzes", module=5, n=offers.ask("learning.to_answer", c, me.id, stand_in=0) or None), Step(key="progress", path="/st/progress", module=6),
                  Step(key="meet", path="/home/teacher", module=17)]
    page.tables = [Table(kind="my_topics", rows=_topics(c, [me.id]))]


def _parent(c, me: Person, page: Start, school: dict) -> None:
    """One row for each child, also when a child is in two classes: the lessons of all its classes, each counted once."""
    children = sorted(rights.students(c, me))
    rows = c.execute(f"""with mine as (select x.person_id, x.class_id from core.class_student x where x.person_id = any(%(children)s::uuid[]))
        select p.id, p.shown_name as name,
               (select string_agg(k.name, ', ' order by k.grade, k.name) from mine m join core.class k on k.id = m.class_id where m.person_id = p.id) as class_name,
               (select count(*) from core.session s where s.class_id in (select m.class_id from mine m where m.person_id = p.id) and s.state = 'ended' and s.started_at >= {SINCE}) as held,
               (select count(distinct e.session_id) from core.event e join core.session s on s.id = e.session_id
                 where e.kind = 'student.joined' and e.person_id = p.id and s.state = 'ended' and s.started_at >= {SINCE}) as came,
               (select count(*) from core.event e where e.person_id = p.id and e.kind = 'answer.given' and {_right()} is not null and e.at >= {SINCE}) as marked,
               (select count(*) from core.event e where e.person_id = p.id and e.kind = 'answer.given' and {_right()} and e.at >= {SINCE}) as right_n,
               (select count(*) from core.event e where e.person_id = p.id and e.kind = 'question.asked' and e.at >= {SINCE}) as asked
        from core.person p where p.id = any(%(children)s::uuid[]) order by p.shown_name""", {"children": children}).fetchall()
    for r in rows:
        r["id"], r["class_name"], r["attendance"], r["right"] = str(r["id"]), r["class_name"] or "", _percent(r["came"], r["held"]), _percent(r["right_n"], r["marked"])
    total = _sum(rows, "held", "came", "right_n", "marked")
    page.numbers = [Number(key="children", n=len(rows)), Number(key="came", n=total["came"], of=total["held"]),
                    Number(key="their_right", n=_percent(total["right_n"], total["marked"]) or 0, of=total["marked"])]
    classes = sorted({str(r["class_id"]) for r in c.execute("select class_id from core.class_student where person_id = any(%s::uuid[])", (children,)).fetchall()})
    _lessons_of(page, c, school, "t.class_id = any(%(classes)s::uuid[])", {"classes": classes})
    # Agreements for a child are task 3.5 of module 3: the step comes with its page; until then a parent is not sent to something that opens nothing.
    page.steps = [Step(key="child_reports", path="/reports", module=6), Step(key="camera", path="/camera/sheet", module=10), Step(key="meet", path="/home/teacher", module=17)]
    page.tables = [Table(kind="children", rows=rows)]
    if not offers.ask("safety.may", c, "parents", stand_in=True):  # the school does not show parents how their child is doing: neither the report nor its numbers here
        page.numbers, page.tables, page.steps = page.numbers[:1], [], [s for s in page.steps if s.key != "child_reports"]


def _school_numbers(c) -> dict:
    return c.execute("""select (select count(*) from core.person where kind = 'student' and left_on is null) as students,
                               (select count(distinct r.person_id) from core.role r join core.person p on p.id = r.person_id where r.role = 'teacher' and p.left_on is null) as teachers,
                               (select count(*) from core.class where year_id = masters.this_year()) as classes,
                               (select count(distinct guardian_id) from core.guardian_of) as parents,
                               (select count(*) from core.device) as devices,
                               (select count(*) from core.device where last_seen > now() - interval '1 day' and not blocked) as devices_seen,
                               (select count(*) from core.avatar where active) as avatars,
                               (select count(*) from core.person p where p.kind = 'student' and p.left_on is null and not exists (select from core.class_student x where x.person_id = p.id)) as without_class,
                               (select count(*) from core.class where in_charge is null and year_id = masters.this_year()) as without_charge""").fetchone()


def _waiting(c, me: Person, n: dict) -> list[Step]:
    """What waits for the office or the principal. Each has a real number: it stands on the start page and in the bell until it is done."""
    off = c.execute("select count(*) as n from core.device where kind = 'classroom' and not blocked and last_seen <= now() - interval '1 day'").fetchone()["n"]
    documents, asked, locked = offers.ask("library.waiting", c, me, stand_in=0), offers.ask("safety.asked", c, stand_in=0), offers.ask("people.locked", me, stand_in=0)
    plan = offers.ask("licences.state", c, me.school_id, stand_in={"state": "none"})
    return [s for s in (Step(key="licence_ends", path="/sm/roles", module=12, n=1) if plan["state"] == "ending" else Step(key="licence_over", path="/sm/roles", module=12, n=1 if plan["state"] == "ended" else 0),
                        Step(key="documents", path="/sm/books", module=4, n=documents), Step(key="rooms_off", path="/sm/rooms", module=18, n=off),
                        Step(key="asked", path="/sm/privacy", module=14, n=asked), Step(key="look_asked", path="/sm/privacy", module=14, n=offers.ask("um.look_asked", c, stand_in=0)), Step(key="locked", path="/sm", module=3, n=locked),
                        Step(key="without_class", path="/sm/students", module=18, n=n["without_class"]), Step(key="without_charge", path="/masters", module=18, n=n["without_charge"])) if s.n]


def _around(c, page: Start, school: dict) -> list[Lesson]:
    """For the pictures of the start page: every lesson that the AI teacher gives at this moment, also one that is on no timetable, and the next period with all its lessons."""
    live = c.execute("""select to_char(x.started_at at time zone z.time_zone, 'HH24:MI') as at, k.name as class_name, s.name as subject, coalesce(p.shown_name, '') as teacher, l.title
                        from core.session x join core.school z on z.id = x.school_id join core.class k on k.id = x.class_id join core.subject s on s.id = x.subject_id
                        left join core.person p on p.id = x.teacher_id left join core.lesson l on l.id = x.lesson_id
                        where x.state in ('running', 'paused', 'taken_over') and x.started_at > now() - interval '6 hours' order by k.grade, k.name""").fetchall()
    rows = [Lesson(day=school["today"], minutes=45, now="now", live=True, **r) for r in live]
    if not rows and page.next:
        return _today(c, school | {"clock": "00:00", "today": page.next.day}, "t.starts = %(at)s::time", {"at": page.next.at})
    return rows


def _of_today(c, n: dict, school: dict) -> list[Number]:
    """The same two for the office and the principal: they stand on one and the same start page."""
    lessons = c.execute("select count(*) as n from masters.planned(%(d)s, %(d)s) where happens", {"d": school["today"]}).fetchone()["n"]
    return [Number(key="devices_seen", n=n["devices_seen"], of=n["devices"]), Number(key="today_lessons", n=lessons)]


def _office(c, me: Person, page: Start, school: dict) -> None:
    n = _school_numbers(c)
    rows = _classes(c, sorted(rights.classes(c, me)))
    page.numbers = [Number(key="students", n=n["students"]), Number(key="teachers", n=n["teachers"]), Number(key="classes", n=n["classes"]),
                    Number(key="parents", n=n["parents"]), *_of_today(c, n, school)]
    _period(page, c, school)
    page.steps = [*_waiting(c, me, n), Step(key="add", path="/masters", module=18), Step(key="timetable", path="/masters", module=18), Step(key="people", path="/people/accounts", module=3),
                  Step(key="licences", path="/licences", module=12), Step(key="studio", path="/studio", module=19)]
    devices = c.execute("""select k.id, d.name, d.last_seen > now() - interval '1 day' and not d.blocked as seen, d.last_seen from core.device d
                           left join core.session s on s.device_id = d.id left join core.class k on k.id = s.class_id group by k.id, d.id order by d.name""").fetchall()
    seen = {str(d["id"]): d for d in devices if d["id"]}
    for r in rows:
        d = seen.get(r["id"])
        r["room"], r["room_seen"] = (d["name"], d["seen"]) if d else ("", None)
    page.tables = [Table(kind="office_classes", rows=rows)]
    page.around = _around(c, page, school)


def _principal(c, me: Person, page: Start, school: dict) -> None:
    n = _school_numbers(c)
    rows = _classes(c, sorted(rights.classes(c, me)))
    total = _sum(rows, "sessions", "came", "expected", "right_n", "marked")
    page.numbers = [Number(key="students", n=n["students"]), Number(key="teachers", n=n["teachers"]), Number(key="classes", n=n["classes"]),
                    Number(key="lessons_3w", n=total["sessions"]), Number(key="attendance", n=_percent(total["came"], total["expected"]) or 0, of=total["expected"]),
                    Number(key="right", n=_percent(total["right_n"], total["marked"]) or 0, of=total["marked"]), *_of_today(c, n, school)]
    _period(page, c, school)
    subjects = c.execute(f"""with s as (select id, subject_id from core.session where state = 'ended' and started_at >= {SINCE})
        select j.name, (select count(*) from s where s.subject_id = j.id) as sessions,
               count(*) filter (where {_right()} is not null) as marked, count(*) filter (where {_right()}) as right_n
        from core.subject j left join s on s.subject_id = j.id left join core.event e on e.session_id = s.id and e.kind = 'answer.given' group by j.id order by j.name""").fetchall()
    page.steps = [*_waiting(c, me, n), Step(key="school_reports", path="/reports", module=6), Step(key="people", path="/people/accounts", module=3), Step(key="safety", path="/safety", module=14),
                  Step(key="licences", path="/licences", module=12), Step(key="meet", path="/home/teacher", module=17)]
    page.tables = [Table(kind="classes", rows=rows), Table(kind="subjects", rows=[r | {"right": _percent(r["right_n"], r["marked"])} for r in subjects])]
    page.around = _around(c, page, school)


def _only_named(me: Person, page: Start) -> None:
    """Somebody with a role of the school's own (um.duties): only what waits on the pages that it names, and no result without the reports."""
    page.steps = [s for s in page.steps if s.key == "help_new" or s.path.startswith("/sm") and (s.key != "locked" or offers.ask("um.may_call", me, "GET", "/people/locked", stand_in=True)) and offers.ask("um.may_open", me, s.path, stand_in=True)]
    if not offers.ask("um.may_open", me, "/sm/reports", stand_in=True):
        page.numbers, page.tables = [n for n in page.numbers if n.key not in ("attendance", "right", "lessons_3w")], []


def _trustee(c, me: Person, page: Start, school: dict) -> None:
    """Totals only: no name of a child, a teacher or a class, as the trustee sees nobody (school/rights.py). A grade with fewer than SMALLEST students is left out,
    and so is everything of it: its students, classes, lessons, attendance and answers are in no number of the page, which says only how many students are
    not counted. The totals are the sums of the grades shown, so that no subtraction gives the numbers of one or two children.
    Lessons, attendance and answers come from module 6 (reports.trustee_classes): only days that are over, as they were kept the first time, and only lessons
    with ten students or more. A late mark or a late answer from a classroom box reaches the principal and the teacher, never this page."""
    n = _school_numbers(c)
    rows = c.execute("select id::text as id, grade from core.class order by grade, name").fetchall()
    kept = offers.ask("reports.trustee_classes", c, school["today"] - timedelta(days=21), stand_in={})
    size = {r["grade"]: r["n"] for r in c.execute("""select k.grade, count(distinct x.person_id) as n from core.class k join core.class_student x on x.class_id = k.id
                                                     group by k.grade""").fetchall()}
    grades: dict[int, dict] = {}
    for r in rows:
        g = grades.setdefault(r["grade"], {"grade": r["grade"], "classes": 0, "students": size.get(r["grade"], 0), "sessions": 0, "came": 0, "expected": 0, "right_n": 0, "marked": 0})
        g["classes"] += 1
        x = kept.get(r["id"]) or {}
        for k, v in (("sessions", x.get("lessons", 0)), ("came", x.get("present", 0)), ("expected", x.get("expected", 0)), ("right_n", x.get("right", 0)),
                     ("marked", x.get("right", 0) + x.get("wrong", 0))):
            g[k] += v
    for g in grades.values():
        g["attendance"], g["right"] = _percent(g["came"], g["expected"]), _percent(g["right_n"], g["marked"])
    shown = [g for g in sorted(grades.values(), key=lambda g: g["grade"]) if g["students"] >= SMALLEST]
    seen = [g["grade"] for g in shown]
    counted = c.execute("""select count(distinct x.person_id) filter (where k.grade = any(%(seen)s)) as shown,
                                  count(distinct x.person_id) filter (where not k.grade = any(%(seen)s) and not exists (
                                      select 1 from core.class_student y join core.class j on j.id = y.class_id where y.person_id = x.person_id and j.grade = any(%(seen)s))) as left_out
                           from core.class k join core.class_student x on x.class_id = k.id""", {"seen": seen}).fetchone()
    page.hidden = counted["left_out"]
    total = _sum(shown, "classes", "sessions", "came", "expected", "right_n", "marked")
    page.numbers = [Number(key="students", n=counted["shown"]), Number(key="classes", n=total["classes"]), Number(key="teachers", n=n["teachers"]),
                    Number(key="lessons_3w", n=total["sessions"]),
                    Number(key="attendance", n=_percent(total["came"], total["expected"]) or 0, of=total["expected"]),
                    Number(key="right", n=_percent(total["right_n"], total["marked"]) or 0, of=total["marked"])]
    page.steps = [Step(key="school_reports", path="/reports", module=6), Step(key="meet", path="/home/teacher", module=17)]
    page.tables = [Table(kind="grades", rows=shown)]


def _platform(me: Person) -> Start:
    """UAvatar's own admin: every school with its totals. No name of a person leaves a school here."""
    with db.platform() as c:
        schools = c.execute("select id, uid, name, country, state, created_at from core.school where state <> 'closed' order by name").fetchall()
        clock = c.execute("select current_date as today, to_char(now(), 'HH24:MI') as clock").fetchone()
        helps = offers.ask("um.help_open", c, stand_in=0)
        alarms = offers.ask("machines.alarms", c, me, stand_in=0)  # how many wait for him; without one nothing of it stands here
    rows, ends, invited = [], 0, 0  # licences that end soon or have ended; School Admins who have not opened their invitation
    for s in schools:
        with db.school_by_id(s["id"]) as c:
            n = _school_numbers(c)
            used = c.execute(f"""select count(*) filter (where started_at >= {SINCE}) as sessions,
                                        count(*) filter (where started_at > now() - interval '7 days') as week, max(started_at) as last
                                 from core.session where state = 'ended'""").fetchone()
            practice_school = c.execute("select key from home.practice").fetchone()
            ends += offers.ask("licences.state", c, s["id"], stand_in={}).get("state") in ("ending", "ended")
            invited += c.execute("select count(*) as n from people.secret x join core.role r on r.person_id = x.person_id and r.role = 'school_admin' where x.password_at is null and x.start_until is not null").fetchone()["n"]
        rows.append({"id": str(s["id"]), "uid": s["uid"], "name": s["name"], "country": s["country"], "state": s["state"], "students": n["students"], "teachers": n["teachers"],
                     "classes": n["classes"], "avatars": n["avatars"], "sessions": used["sessions"], "week": used["week"], "last": used["last"], "built_here": bool(practice_school)})
    total = _sum(rows, "students", "teachers", "sessions", "avatars")
    page = Start(who="platform", name=me.name, school="UAvatar", practice=practice(), today=clock["today"], clock=clock["clock"], lessons=[], next=None,
                 numbers=[Number(key="schools", n=len(rows)), Number(key="students", n=total["students"]), Number(key="teachers", n=total["teachers"]),
                          Number(key="lessons_3w", n=total["sessions"]), Number(key="avatars", n=total["avatars"])],
                 steps=[Step(key="knowledge", path="/knowledge", module=4), Step(key="studio", path="/studio", module=19), Step(key="licences", path="/licences", module=12),
                        Step(key="machines", path="/machines", module=15), Step(key="safety", path="/safety", module=14), Step(key="modules", path="/home/modules", module=17),
                        Step(key="show", path="/home/show", module=17)],
                 tables=[Table(kind="schools", rows=rows)])
    if alarms:  # then the way to the servers comes first, with the number
        page.steps = [Step(key="alarms", path="/machines?tab=alarms", module=15, n=alarms), *(s for s in page.steps if s.path != "/machines")]
    # what waits for UMaster, with a number: it stands in the bell too
    page.steps = [s for s in (Step(key="helps", path="/um/help", module=12, n=helps) if helps else None, Step(key="renew", path="/um/plans", module=12, n=ends) if ends else None, Step(key="invites", path="/um/schools", module=3, n=invited) if invited else None) if s] + page.steps
    return page


# ---------------------------------------------------------------- all modules
class Part(BaseModel):
    number: int
    state: str  # works, practice, building
    done: int
    total: int
    there: bool  # its folders are in this copy of the code
    paths: list[str]  # the beginnings of its pages


class Card(Part):
    parts: list[Part] = []


# number, the folders of its service and pages, the beginnings of its pages, the parts with numbers of their own
CARDS: list[tuple[int, list[str], list[str], list[int]]] = [
    (1, ["trainer"], ["/home/teacher"], [19, 20]), (2, ["classroom"], ["/classroom"], []), (3, ["people"], ["/people/accounts", "/people/schools", "/people/mine"], [18]), (4, ["knowledge"], ["/knowledge"], [21]),
    (5, ["learning"], ["/learning"], []), (6, ["reports"], ["/reports"], []), (7, ["languages"], ["/languages"], []), (8, ["access"], ["/access"], []),
    (9, ["box"], ["/box"], []), (10, ["camera"], ["/camera"], []), (11, ["links"], ["/links"], []), (12, ["licences"], ["/licences"], []),
    (13, ["professions"], ["/professions"], []), (14, ["safety"], ["/safety"], []), (15, ["machines"], ["/machines"], []), (16, ["acceptance"], ["/acceptance"], [])]
PARTS = {17: (["home"], ["/home"]), 18: (["masters"], ["/masters"]), 19: (["studio"], ["/studio"]), 20: (["live"], []), 21: (["lessons"], ["/lessons"])}
STATUS = REPO / "docs/school/status"


def _there(folders: list[str]) -> bool:
    if folders == ["trainer"]:
        return (REPO / "trainer/service").is_dir()
    if folders == ["live"]:
        return (REPO / "trainer/live").is_dir()
    return any((REPO / "school/modules" / f / "api.py").is_file() or (REPO / "frontend/src/school/modules" / f / "pages.tsx").is_file() for f in folders)


def read_status(text: str) -> tuple[str, int, int]:
    """The word of a status file, and how many of its tasks are done. A line `Card: works`, `Card: practice data` or `Card: being built` says it directly.
    Otherwise: no task done is being built; done tasks with nothing under "Waits for" work; done tasks that still wait for something run on practice data."""
    done, total = len(re.findall(r"^- \[[xX]\]", text, re.M)), len(re.findall(r"^- \[[ xX]\]", text, re.M))
    if said := re.search(r"^Card: *(works|practice data|being built) *$", text, re.M | re.I):
        return {"works": "works", "practice data": "practice", "being built": "building"}[said[1].lower()], done, total
    if not done:
        return "building", done, total
    waits = re.search(r"^## Waits for\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return ("works" if not waits or waits[1].strip().rstrip(".").lower() in ("", "nothing") else "practice"), done, total


def _trainer_status() -> tuple[str, int, int]:
    """Module 1 keeps its own status, a table of 18 prompts."""
    file = REPO / "docs/avatar-trainer/STATUS.md"
    text = file.read_text("utf-8") if file.is_file() else ""
    prompts = re.findall(r"^\| (\d+) [^|]*\|([^|]*)\|", text, re.M)[:18]
    done = sum("done" in state and "not done" not in state for _, state in prompts)
    waits = re.search(r"wait", " ".join(state for _, state in prompts), re.I)
    return ("works" if prompts and done == len(prompts) and not waits else "practice" if done else "building"), done, len(prompts)


def _part(number: int, folders: list[str], paths: list[str]) -> Part:
    file = STATUS / f"M{number:02d}.md"
    state, done, total = _trainer_status() if number == 1 else read_status(file.read_text("utf-8") if file.is_file() else "")
    there = _there(folders)
    return Part(number=number, state=state if there else "building", done=done, total=total, there=there, paths=paths)


def cards() -> list[Card]:
    return [Card(**_part(number, folders, paths).model_dump(), parts=[_part(p, *PARTS[p]) for p in parts]) for number, folders, paths, parts in CARDS]


@router.get("/modules")
def modules(me: Person = need(*EVERYONE)) -> list[Card]:
    return cards()


# ---------------------------------------------------------------- the show
class ShowLink(BaseModel):
    module: int
    path: str
    person: str  # the stand-in who opens it
    state: str


class ShowStep(BaseModel):
    n: int
    key: str
    links: list[ShowLink]


# step, then (module, page, who opens it). Cedar Hill is the school of the show; Haifa and Bergen stay for the tests.
SHOW = [("today", [(17, "/home/start", "principal"), (17, "/home/start", "teacher"), (17, "/home/start", "student1"), (17, "/home/start", "parent"), (17, "/home/start", "admin")]),
        ("avatar", [(19, "/studio", "teacher")]),
        ("knowledge", [(4, "/knowledge", "platform@uavatar"), (4, "/knowledge", "teacher")]),
        ("class", [(18, "/masters", "admin")]),  # adding a class and a student is module 18 (masters); module 3's pages are for sign-in
        ("lesson", [(21, "/lessons", "teacher")]),
        ("start", [(1, "/home/teacher", "teacher"), (2, "/classroom", "teacher")]),
        ("join", [(2, "/classroom/lessons", "student1"), (20, "/classroom/lessons", "student1")]),
        ("results", [(5, "/learning", "teacher"), (6, "/reports", "teacher"), (17, "/home/start", "trustee")]),
        ("languages", [(7, "/languages", "principal"), (8, "/access", "student1"), (9, "/box/answers", "student1"), (9, "/box", "teacher")]),
        ("platform", [(12, "/licences", "platform@uavatar"), (11, "/links", "platform@uavatar"), (10, "/camera", "admin"), (14, "/safety", "platform@uavatar"),
                      (15, "/machines", "platform@uavatar"), (17, "/home/modules", "platform@uavatar")])]


@router.get("/show")
def show(me: Person = need(*EVERYONE)) -> list[ShowStep]:
    if not practice():
        raise Refused(404, "The show exists only in practice mode.", code="no_show")
    states = {p.number: p.state for card in cards() for p in [card, *card.parts]} | {17: "works" if _there(["home"]) else "building"}
    who = lambda person: person if "@" in person else f"{person}@{cedar.KEY}"
    return [ShowStep(n=i, key=key, links=[ShowLink(module=m, path=path, person=who(person), state=states.get(m, "building")) for m, path, person in links])
            for i, (key, links) in enumerate(SHOW, 1)]


# ---------------------------------------------------------------- the AI teacher, from module 1
class File(BaseModel):
    id: str
    name: str
    file: str
    preview: str = ""
    seconds: float = 0


class Teacher(BaseModel):
    trainer_id: str
    name: str
    about: str
    source: str  # service: from the service of module 1; folder: its service does not run, so from its folder on this PC; none: not on this PC
    face: str
    pictures: list[File]
    clips: list[File]
    voice: File | None
    says: str = ""


def trainer_address() -> str:
    return os.environ.get("TRAINER_ADDRESS") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}"


def trainer_folder() -> Path:
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


_kept: dict[str, tuple[float, str, dict]] = {}


def _avatar(trainer_id: str) -> tuple[str, dict]:
    """The avatar in the form of module 1's contract (trainer/contract/openapi.json, GET /avatars/{id}): first from its service, else from its folder."""
    if (kept := _kept.get(trainer_id)) and time.monotonic() - kept[0] < 30:
        return kept[1], kept[2]
    source, found = "none", {}
    try:
        with urllib.request.urlopen(f"{trainer_address()}/avatars/{urllib.parse.quote(trainer_id)}", timeout=3) as answer:
            source, found = "service", json.loads(answer.read())
    except (OSError, ValueError):
        file = trainer_folder() / "avatars" / trainer_id / "avatar.json"
        if re.fullmatch(r"[\w-]+", trainer_id) and file.is_file():
            source, found = "folder", json.loads(file.read_text("utf-8"))
    _kept[trainer_id] = (time.monotonic(), source, found)
    return source, found


def accepted(clip: dict) -> bool:
    """A clip of module 1 that is shown: finished, passed and taken by the owner ("good"), never refused, never a practice drawing. What does not pass is not shown."""
    return clip.get("state") == "done" and clip.get("word") == "good" and not clip.get("refused") and not clip.get("practice") and bool(clip.get("file"))


def _files(a: dict) -> set[str]:
    """Only what the avatar lists as its pictures, poses, accepted clips and voices may be passed on: never the signed form, never a path of one's own."""
    out = set()
    for group in ("pictures", "poses", "movements", "voices"):
        for item in a.get(group) or []:
            if group == "movements" and not accepted(item):
                continue
            out |= {f for f in (item.get("file"), item.get("preview")) if f and not f.lower().startswith("consent")}
    return out


def _school_avatar(me: Person) -> str:
    if me.is_a("platform_admin") and not me.school_id:
        return "eitan"  # the example of module 1
    with db.school(me) as c:
        row = c.execute("select trainer_id from core.avatar where active order by id limit 1").fetchone()
    if not row:
        raise Refused(404, "This school has no AI teacher yet.", code="no_teacher")
    return row["trainer_id"]


@router.get("/teacher")
def teacher(me: Person = need(*EVERYONE)) -> Teacher:
    trainer_id = _school_avatar(me)
    source, a = _avatar(trainer_id)
    pick = lambda group: [File(id=x["id"], name=x.get("name") or x["id"], file=x["file"], preview=x.get("preview") or "", seconds=x.get("seconds") or 0)
                          for x in a.get(group) or [] if x.get("file") and not x.get("practice")]
    voices = pick("voices")
    voice = next((v for v in voices if v.id == a.get("voice")), voices[0] if voices else None)
    says = next((x.get("says", "") for x in a.get("voices") or [] if voice and x.get("id") == voice.id), "")
    clips = [c for c in pick("movements") if accepted(next(x for x in a["movements"] if x.get("id") == c.id))]
    return Teacher(trainer_id=trainer_id, name=a.get("name") or "", about=a.get("about") or "", source=source, face=a.get("face") or "",
                   pictures=pick("pictures"), clips=clips, voice=voice, says=says)


@router.get("/teacher/file")
def teacher_file(path: str, me: Person = need(*EVERYONE), range: str | None = Header(default=None)) -> Response:
    trainer_id = _school_avatar(me)
    source, a = _avatar(trainer_id)
    if path not in _files(a):
        raise Refused(404, "There is no such file.", code="no_file")
    keep = {"Cache-Control": "private, max-age=3600"}
    if source == "service":
        asked = urllib.request.Request(f"{trainer_address()}/avatars/{urllib.parse.quote(trainer_id)}/files/{urllib.parse.quote(path)}", headers={"Range": range} if range else {})
        try:
            with urllib.request.urlopen(asked, timeout=10) as answer:
                body, status = answer.read(), answer.status
                headers = keep | {k: v for k, v in answer.headers.items() if k in ("Content-Range", "Accept-Ranges")}
                return Response(body, status, headers, answer.headers.get("Content-Type"))
        except urllib.error.HTTPError as e:
            raise Refused(404 if e.code == 404 else 502, "The teacher's file cannot be fetched.", code="no_file") from None
        except OSError:
            pass  # the service stopped in between: the folder below
    file = trainer_folder() / "avatars" / trainer_id / path
    if not file.is_file() or (trainer_folder() / "avatars" / trainer_id).resolve() not in file.resolve().parents:
        raise Refused(404, "There is no such file.", code="no_file")
    kind = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg"}.get(file.suffix.lower())
    if not kind:
        raise Refused(404, "There is no such file.", code="no_file")
    body = file.read_bytes()
    if range and (m := re.fullmatch(r"bytes=(\d*)-(\d*)", range.strip())) and (m[1] or m[2]):
        first = int(m[1]) if m[1] else max(0, len(body) - int(m[2]))
        last = min(int(m[2]), len(body) - 1) if m[1] and m[2] else len(body) - 1
        return Response(body[first:last + 1], 206, keep | {"Content-Range": f"bytes {first}-{last}/{len(body)}", "Accept-Ranges": "bytes"}, kind)
    return Response(body, 200, keep | {"Accept-Ranges": "bytes"}, kind)


SCENES = {"board.jpg": "image/jpeg", "face.jpg": "image/jpeg", "explains.webp": "image/webp", "points.webp": "image/webp", "listens.webp": "image/webp", "writes.webp": "image/webp"}
# Without the private folder of module 1 (a new PC, GitHub): the wall and the empty board, drawn. The words on the board are written by the page, so they are always there.
DRAWN = b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" preserveAspectRatio="xMidYMid slice"><rect width="960" height="540" fill="#dedcd8"/><rect x="286" y="34" width="650" height="372" rx="6" fill="#2a2c33"/><rect x="294" y="42" width="634" height="356" rx="3" fill="#14151a"/></svg>'''


@router.get("/scene/{name}", openapi_extra={"x-open": True})  # open: the sign-in page shows him too; six names, all of the AI-made example, nothing of a school
def scene(name: str) -> Response:
    if name not in SCENES:
        raise Refused(404, "There is no such picture.", code="no_file")
    file = trainer_folder() / "avatars" / "eitan" / "scenes" / name
    if not file.is_file():
        return Response(DRAWN, headers={"Cache-Control": "no-store"}, media_type="image/svg+xml")
    return Response(file.read_bytes(), headers={"Cache-Control": "public, max-age=86400"}, media_type=SCENES[name])
