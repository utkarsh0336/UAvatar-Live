"""Module 6, reports and progress (tasks 6.1, 6.2 and the report of the day of 6.4).

Every number is counted from core.event when it is asked for (count.py), so that counting again from zero always gives the same numbers.
Who sees what comes from `rights`: a student himself, a parent his own child, a teacher his classes, the office and the principal the whole school,
the trustee totals only (build.py). Reading a student's or a class's report or a report of the day, and every file for Excel go into the audit log.
"""
from __future__ import annotations

from datetime import date
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import Language
from school.people import Person, need
from school.problems import Refused

from . import build, compare, count, evening, excel, ideas, plan

router = APIRouter(lifespan=evening.start)
for part in (plan, compare, evening):
    router.include_router(part.router)
READERS = ("student", "guardian", "teacher", "school_admin")
Kind = Literal["student", "class", "subject", "school", "trustee", "day"]
Level = Literal["teacher", "class", "school", "trustee"]


def _period(since: date | None, until: date | None) -> None:
    if since and until and until < since:
        raise Refused(422, "The end of the time comes before its beginning.", code="wrong_period")


@router.get("/mine")
def mine(language: Language = "en", me: Person = need(*READERS)) -> dict:
    """What this person may open: the start of the page "Reports"."""
    with db.school(me) as c, count.speaking(language):
        return build.mine(c, me)


@router.get("/student/{id}")
def student(id: UUID, since: date | None = None, until: date | None = None, language: Language = "en", me: Person = need("student", "guardian", "teacher", "school_admin")) -> dict:
    _period(since, until)
    with db.school(me) as c, count.speaking(language):
        report = build.student(c, me, str(id), since, until)
        if str(id) != me.id:
            events.audit(c, me, "report.read", report["student"]["uid"], kind="student")
        return report


@router.get("/class/{id}")
def klass(id: UUID, since: date | None = None, until: date | None = None, language: Language = "en", me: Person = need("teacher", "school_admin")) -> dict:
    _period(since, until)
    with db.school(me) as c, count.speaking(language):
        report = build.klass(c, me, str(id), since, until)
        events.audit(c, me, "report.read", str(id), kind="class")
        return report


@router.get("/class/{id}/last")
def last_lesson(id: UUID, language: Language = "en", me: Person = need("teacher")) -> dict:
    """How the last lesson went, by name: each reading goes into the audit log, as with the whole report of the class."""
    with db.school(me) as c, count.speaking(language):
        report = ideas.last_lesson(c, me, str(id))
        events.audit(c, me, "report.read", str(id), kind="lesson")
        return report


@router.get("/subject/{id}")
def subject(id: UUID, since: date | None = None, until: date | None = None, language: Language = "en", me: Person = need("teacher", "school_admin")) -> dict:
    _period(since, until)
    with db.school(me) as c, count.speaking(language):
        return build.subject(c, me, str(id), since, until)


@router.get("/school")
def school(since: date | None = None, until: date | None = None, language: Language = "en", me: Person = need("school_admin")) -> dict:
    _period(since, until)
    with db.school(me) as c, count.speaking(language):
        return build.school(c, me, since, until)


@router.get("/trustee")
def trustee(since: date | None = None, until: date | None = None, language: Language = "en", me: Person = need("guardian", "school_admin")) -> dict:
    """Only days that are over count; a later `until` means yesterday. Any period is safe: every number is a sum of blocks of ten students or more."""
    _period(since, until)
    with db.school(me) as c, count.speaking(language):
        return build.trustee(c, me, since, until)


@router.get("/day")
def day(on: date | None = None, level: Level = "teacher", language: Language = "en", me: Person = need("teacher", "school_admin", "guardian")) -> dict:
    """The teacher's and the class teacher's levels name who was not there: each reading goes into the audit log."""
    with db.school(me) as c, count.speaking(language):
        report = build.day(c, me, on, level)
        events.audit(c, me, "report.read", f"day {level} {report['day']}", kind="day")
        return report


class Sent(BaseModel):
    on: date
    level: Literal["teacher", "class", "school"]
    note: str = Field("", max_length=1000)


@router.post("/day/send")
def send(sent: Sent, language: Language = "en", me: Person = need("teacher", "school_admin")) -> dict:
    """The report of this day goes one level up. Sent again: the new note replaces the old one. A day that has not come yet, or a day without
    a lesson on this level, cannot be sent."""
    with db.school(me) as c, count.speaking(language):
        build.may_see_day(c, me, sent.level)
        if sent.on > build.today(c):
            raise Refused(422, "This day has not come yet.", code="future_day")
        if not build.day(c, me, sent.on, sent.level)["totals"]["lessons"]:
            raise Refused(422, "There was no lesson on this day.", "Choose a day with lessons.", code="no_lessons")
        c.execute("""insert into reports.sent (school_id, day, level, person_id, note) values (%s, %s, %s, %s, %s)
                     on conflict (school_id, day, level, person_id) do update set note = excluded.note, at = now(), by_itself = false""",
                  (me.school_id, sent.on, sent.level, me.id, sent.note.strip() if sent.level != "school" else ""))
        events.audit(c, me, "report.sent", f"{sent.level} {sent.on.isoformat()}")
        return build.day(c, me, sent.on, sent.level)


class Decided(BaseModel):
    kind: Literal["explain", "practise", "catch_up", "go_on", "revise"]
    class_id: UUID
    topic: str = Field("", max_length=100)
    decided: Literal["do", "away"]
    reason: Literal["", "know", "time", "own", "fit"] = ""
    note: str = Field("", max_length=300)


@router.get("/ideas")
def the_ideas(language: Language = "en", me: Person = need("teacher")) -> dict:
    """What the answers of his classes say about the next lesson (ideas.py): counted, each with its numbers. The teacher decides."""
    with db.school(me) as c, count.speaking(language):
        found = ideas.ideas(c, me)
        if any(i["names"] for i in found["ideas"]):
            build.looked(c, me, "ideas", "ideas")
        return found


@router.post("/ideas")
def decide(what: Decided, language: Language = "en", me: Person = need("teacher")) -> dict:
    """He does it, or puts it away. Decided again: the new word replaces the old one. His yes to a revision gives it, in the same step: {"given": the quiz}."""
    with db.school(me) as c, count.speaking(language):
        rights.sees_class(c, me, what.class_id)
        given = ideas.give_revision(c, me, str(what.class_id)) if what.kind == "revise" and what.decided == "do" else None
        if what.kind == "revise" and what.decided == "do" and not given:
            raise Refused(409, "There is nothing to give to these students now.", "No approved questions, or the day is full.", code="nothing_for_them")
        c.execute("""insert into reports.idea (school_id, person_id, kind, class_id, topic, decided, reason, note) values (%s, %s, %s, %s, %s, %s, %s, %s)
                     on conflict (school_id, person_id, kind, class_id, topic) do update
                     set decided = excluded.decided, reason = excluded.reason, note = excluded.note, at = clock_timestamp()""",
                  (me.school_id, me.id, what.kind, what.class_id, what.topic, what.decided, what.reason, what.note.strip()))
        return ideas.ideas(c, me) | ({"given": given} if given else {})


@router.delete("/ideas")
def all_again(language: Language = "en", me: Person = need("teacher")) -> dict:
    """He wants to see them all again: his decisions are forgotten."""
    with db.school(me) as c, count.speaking(language):
        c.execute("delete from reports.idea where person_id = %s", (me.id,))
        return ideas.ideas(c, me)


class Note(BaseModel):
    text: str = Field("", max_length=500)


@router.get("/student/{id}/note")
def note(id: UUID, me: Person = need("teacher")) -> Note:
    """His own note about a student of his classes. Nobody else reads it: the database itself sees to that."""
    with db.school(me) as c:
        rights.sees_student(c, me, id)
        row = c.execute("select text from reports.note where person_id = %s and author_id = %s", (id, me.id)).fetchone()
        return Note(text=row["text"] if row else "")


@router.put("/student/{id}/note")
def write_note(id: UUID, new: Note, me: Person = need("teacher")) -> Note:
    """Without a word the note is gone."""
    with db.school(me) as c:
        rights.sees_student(c, me, id)
        text = new.text.strip()
        if text:
            c.execute("""insert into reports.note (school_id, person_id, author_id, text) values (%s, %s, %s, %s)
                         on conflict (school_id, person_id, author_id) do update set text = excluded.text, at = clock_timestamp()""", (me.school_id, id, me.id, text))
        else:
            c.execute("delete from reports.note where person_id = %s and author_id = %s", (id, me.id))
        return Note(text=text)


@router.get("/excel/{kind}")
def to_excel(kind: Kind, id: UUID | None = None, on: date | None = None, level: Level = "teacher", since: date | None = None, until: date | None = None,
             language: Language = "en", me: Person = need(*READERS)) -> Response:
    """The same report as on the page, as a file for Excel in the language of the page. Each file goes into the audit log."""
    _period(since, until)
    if kind in ("student", "class", "subject") and id is None:
        raise Refused(422, "Which one? The id is missing.", code="wrong_input")
    with db.school(me) as c, count.speaking(language):
        if kind == "student":
            report = build.student(c, me, str(id), since, until)
            target = report["student"]["uid"]
        elif kind == "class":
            if not me.is_a("teacher", "school_admin"):
                raise Refused(403, "You do not have the right for this.", code="no_right")
            report, target = build.klass(c, me, str(id), since, until), str(id)
        elif kind == "subject":
            if not me.is_a("teacher", "school_admin"):
                raise Refused(403, "You do not have the right for this.", code="no_right")
            report, target = build.subject(c, me, str(id), since, until), str(id)
        elif kind == "school":
            if not me.is_a("school_admin"):
                raise Refused(403, "You do not have the right for this.", code="no_right")
            report, target = build.school(c, me, since, until), "school"
        elif kind == "trustee":
            report, target = build.trustee(c, me, since, until), "trustee"
        else:
            if not me.is_a("teacher", "school_admin", "guardian"):
                raise Refused(403, "You do not have the right for this.", code="no_right")
            report = build.day(c, me, on, level)
            target = f"day {level} {report['day']}"
        name, content = excel.sheets(kind, report, language, who=me.name)
        events.audit(c, me, "report.exported", target, kind=kind)
    plain = "".join(ch if ch.isascii() and (ch.isalnum() or ch in " -._") else "_" for ch in name)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"})
