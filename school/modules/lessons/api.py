"""Lessons: from a chapter to a lesson on the board (task 4.4), and the ten Class 8 Maths lessons with the page for a maths teacher (21.2).

A teacher chooses an avatar of the school and one of the sets that UAvatar's knowledge admin attached to it, then a chapter of a book in it.
The maker writes the lesson, the checks of the trainer and of this part look at it, and the teacher reads it, changes it, sees it on the board
and approves it. Only an approved lesson can be taught: the door to the teacher gives no other, and the database lets no class run with another.
A teacher never attaches or removes knowledge (CONTRACTS.md, section 5).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events
from school.people import Person, need
from school.problems import Refused
from school.settings import practice
from trainer.live import timeline

from . import book, checks, maker, sources, teacher
from .practice import class8

router = APIRouter()
STAFF = ("teacher", "school_admin")
MOST_PAGES = 40
STATES = ("draft", "checked", "approved", "withdrawn")


class Source(BaseModel):
    id: UUID
    name: str
    sets: list[dict]


class Chapter(BaseModel):
    number: str
    title: str
    first: int
    last: int
    first_printed: int
    last_printed: int


class New(BaseModel):
    avatar_id: UUID
    set_id: str = Field(min_length=1, max_length=200)
    book_id: str = Field(min_length=1, max_length=200)
    first_page: int = Field(ge=1, le=100000)
    last_page: int = Field(ge=1, le=100000)
    title: str = Field(default="", max_length=120)


class Part(BaseModel):
    say: str = Field(max_length=300)
    write: str = Field(max_length=80)


class Changed(BaseModel):
    """What the page may change: the title and the words of every step. Times, lines and heights are worked out anew."""

    title: str = Field(min_length=1, max_length=120)
    steps: list[dict] = Field(min_length=2, max_length=120)


class Verdict(BaseModel):
    verdict: Literal["yes", "no"]
    remark: str = Field(default="", max_length=2000)
    looked: list[str] = Field(default=[], max_length=20)


class Row(BaseModel):
    id: UUID
    title: str
    state: str
    grade: int
    language: str
    topic: str
    avatar: str
    set_name: str
    book: str
    pages: str
    maker: str
    practice: bool
    reviewed: str
    passed: bool
    changed_at: datetime


LIST = """select l.id, l.title, l.state, l.grade, l.language, m.topic, a.name as avatar, m.set_name, m.book, m.first_page, m.last_page, m.maker, m.practice,
                 m.reviewed, m.checks, l.changed_at, m.plan, m.links, m.version, m.source, m.made_by, m.set_id, m.book_id, m.avatar_id, l.body, l.approved_at,
                 (select shown_name from core.person where id = l.approved_by) as approved_by, (select shown_name from core.person where id = m.made_by) as made_by_name
          from core.lesson l join lessons.made m on m.lesson_id = l.id join core.avatar a on a.id = m.avatar_id"""


def _pages(r: dict) -> str:
    return f"{book.printed(r['first_page'])}–{book.printed(r['last_page'])}" if r["book_id"] == book.BOOK["id"] else f"{r['first_page']}–{r['last_page']}"


def _row(r: dict) -> dict:
    return {**r, "pages": _pages(r), "passed": checks.passed(r["checks"])}


def _one(c: psycopg.Connection, id: UUID) -> dict:
    r = c.execute(f"{LIST} where l.id = %s", (str(id),)).fetchone()
    if not r:
        raise Refused(404, "There is no such lesson.", code="lesson_unknown")
    return r


# --- practice: the ten Class 8 lessons ---
def ensure_practice(c: psycopg.Connection, me: Person) -> None:
    """Practice data, once for each practice school: the ten lessons, made from the practice set attached to Eitan, waiting for a maths teacher."""
    if not practice() or not me.school_id:
        return
    c.execute("select pg_advisory_xact_lock(hashtextextended('lessons.practice' || %s, 0))", (me.school_id,))
    if c.execute("select 1 from lessons.made where practice and plan->>'id' like %s limit 1", ("class8-%",)).fetchone():
        return
    avatar = c.execute("select id from core.avatar where trainer_id = 'eitan' order by name limit 1").fetchone()
    subject = c.execute("select id from core.subject where code = 'maths'").fetchone()
    if not avatar or not subject:
        return
    # The set that UAvatar's knowledge admin attached to Eitan for Class 8 maths (module 4), so that the door finds the ten once a teacher approves
    # them. The book itself lies in this module's practice folder until the knowledge admin adds it to that set (docs/school/status/M21.md).
    kept = next((s for s in sources.sets(c, str(avatar["id"])) if s.get("subject") == "maths" and int(s.get("grade") or 0) == 8), None)
    set_id, set_name = (kept["id"], kept["name"]) if kept else (sources.PRACTICE_SET, "Class 8 Maths (practice set)")
    for plan in class8.plans():
        body, links = maker.build(plan)
        found = checks.run(body, plan["facts"], links)
        lesson = c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body, state) values (%s, %s, 8, 'en', %s, %s, %s) returning id",
                           (me.school_id, subject["id"], body["title"], Jsonb(body), "checked" if checks.passed(found) else "draft")).fetchone()["id"]
        first, last = min(p for p, _ in plan["facts"]), max(p for p, _ in plan["facts"])
        section = next((s for s in book.sections() if s["number"] == plan["section"]), None)
        first, last = (section["first"], section["last"]) if section else (first, last)
        c.execute("""insert into lessons.made (school_id, lesson_id, avatar_id, set_id, set_name, book_id, book, first_page, last_page, source, topic, plan, links, checks, maker, practice)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true)""",
                  (me.school_id, lesson, avatar["id"], set_id, set_name, book.BOOK["id"], book.BOOK["title"], first, last, plan["source"], plan["topic"],
                   Jsonb(plan), Jsonb(links), Jsonb(found), "written by an AI from the book, checked by a program; waits for a maths teacher"))
        c.execute("insert into lessons.version (school_id, lesson_id, n, body, why) values (%s, %s, 1, %s, 'practice lesson')", (me.school_id, lesson, Jsonb(body)))


# --- reading ---
@router.get("/sources")
def where_from(me: Person = need(*STAFF)) -> list[Source]:
    """The avatars of this school, each with the sets that UAvatar's knowledge admin attached to it. An avatar without a set has no lessons yet."""
    with db.school(me) as c:
        avatars = c.execute("select id, name from core.avatar where active order by name").fetchall()
        return [{"id": a["id"], "name": a["name"], "sets": sources.sets(c, a["id"])} for a in avatars]


@router.get("/chapters")
def chapters(book_id: str, me: Person = need(*STAFF)) -> list[Chapter]:
    return sources.sections(book_id)


@router.get("")
def lessons(me: Person = need(*STAFF)) -> list[Row]:
    with db.school(me) as c:
        ensure_practice(c, me)
        return [_row(r) for r in c.execute(f"{LIST} order by l.changed_at desc limit 200").fetchall()]


@router.get("/review")
def for_review(me: Person = need("teacher", "school_admin")) -> list[dict]:
    """The page for the maths teacher: every lesson that an AI wrote and that waits for his yes or no, with its facts and pages."""
    with db.school(me) as c:
        ensure_practice(c, me)
        rows = c.execute(f"{LIST} where m.practice order by coalesce(m.topic, '') = '', m.topic, l.title").fetchall()  # the ten of the book first
        said = {str(r["lesson_id"]): r for r in c.execute("""select distinct on (lesson_id) lesson_id, verdict, remark, looked, at, (select shown_name from core.person where id = person_id) as who
                                                            from lessons.review order by lesson_id, at desc""").fetchall()}
        return [_detail(r) | {"review": said.get(str(r["id"]))} for r in rows]


def _detail(r: dict) -> dict:
    facts = [{"n": i + 1, "page": book.printed(p) if r["book_id"] == book.BOOK["id"] else p, "quote": q, "steps": [s for s, n in r["links"].items() if n == i]}
             for i, (p, q) in enumerate(r["plan"].get("facts", []))]
    return {**_row(r), "body": r["body"], "goals": r["plan"].get("goals", []), "facts": facts, "checks": r["checks"], "source": r["source"],
            "version": r["version"], "approved_by": r["approved_by"], "approved_at": r["approved_at"], "made_by": r["made_by_name"] or "",
            "licence": book.BOOK["licence"] if r["book_id"] == book.BOOK["id"] else "", "book_url": book.BOOK["url"] if r["book_id"] == book.BOOK["id"] else ""}


@router.get("/{id}")
def lesson(id: UUID, me: Person = need(*STAFF)) -> dict:
    with db.school(me) as c:
        r = _one(c, id)
        versions = c.execute("""select n, at, why, (select shown_name from core.person where id = person_id) as who from lessons.version where lesson_id = %s order by n desc limit 20""",
                             (str(id),)).fetchall()
        return _detail(r) | {"versions": versions}


# --- making, changing, approving ---
@router.post("", status_code=201)
def make(new: New, me: Person = need("teacher")) -> dict:
    """A lesson from a chapter of a set attached to the avatar. Only from there: a teacher chooses, he never attaches."""
    if new.last_page < new.first_page or new.last_page - new.first_page >= MOST_PAGES:
        raise Refused(422, f"Choose a chapter of at most {MOST_PAGES} pages.", code="too_many_pages")
    with db.school(me) as c:
        if not c.execute("select 1 from core.avatar where id = %s and active", (str(new.avatar_id),)).fetchone():
            raise Refused(404, "There is no such avatar.", code="avatar_unknown")
        found = next((s for s in sources.sets(c, new.avatar_id) if s["id"] == new.set_id and any(b["id"] == new.book_id for b in s.get("books", []))), None)
        if not found:
            raise Refused(403, "This book is not in a set of this avatar.", "Only UAvatar's knowledge admin attaches books to an avatar.", code="not_in_set")
        subject = c.execute("select id from core.subject where code = %s or lower(name) = lower(%s) limit 1", (found["subject"], found["subject"])).fetchone()
        if not subject:
            raise Refused(422, "This school does not teach the subject of this set.", code="no_subject")
        passages = sources.chapter(c, new.book_id, new.first_page, new.last_page, new.avatar_id)
        title = new.title.strip() or _title(new, passages)
        try:
            plan = maker.maker().plan(passages, title, found.get("language", "en"), f"made-{new.book_id[:30]}-{new.first_page}")
            body, links = maker.build(plan)
        except ValueError as e:
            raise Refused(422, f"No lesson could be made from these pages: {e}", code="not_made") from None
        found_checks = checks.run(body, plan.get("facts"), links, sources.text_of(passages))
        id = c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body, state) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                       (me.school_id, subject["id"], int(found.get("grade") or 8), found.get("language", "en"), title, Jsonb(body),
                        "checked" if checks.passed(found_checks) else "draft")).fetchone()["id"]
        source = book.BOOK["attribution"] if new.book_id == book.BOOK["id"] else f"From {passages[0]['book']}, pages {new.first_page} to {new.last_page}."
        c.execute("""insert into lessons.made (school_id, lesson_id, avatar_id, set_id, set_name, book_id, book, first_page, last_page, source, plan, links, checks, maker, practice, made_by)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                  (me.school_id, id, str(new.avatar_id), found["id"], found["name"], new.book_id, passages[0]["book"], new.first_page, new.last_page, source,
                   Jsonb(plan | {"source": source}), Jsonb(links), Jsonb(found_checks), maker.maker().name, bool(found.get("practice")) or maker.maker().practice, me.id))
        c.execute("insert into lessons.version (school_id, lesson_id, n, body, person_id, why) values (%s, %s, 1, %s, %s, 'made from the chapter')", (me.school_id, id, Jsonb(body), me.id))
        events.audit(c, me, "lesson.made", str(id), book=new.book_id, pages=f"{new.first_page}-{new.last_page}", set=found["id"])
        return _detail(_one(c, id))


def _title(new: New, passages: list[dict]) -> str:
    section = next((s for s in sources.sections(new.book_id) if s["first"] == new.first_page), None)
    return section["title"] if section else f"{passages[0]['book']}, pages {passages[0]['page']} to {passages[-1]['page']}" if passages else "A new lesson"


@router.put("/{id}")
def change(id: UUID, changed: Changed, me: Person = need("teacher")) -> dict:
    """The teacher's words. The lesson is built and checked again, and has to be approved again."""
    with db.school(me) as c:
        r = _one(c, id)
        try:
            plan = maker.plan_of({**r["body"], "title": changed.title, "steps": changed.steps}, {k: v for k, v in r["plan"].items() if k != "steps"}, r["links"])
            body, links = maker.build(plan)
        except (ValueError, KeyError, TypeError, IndexError) as e:
            raise Refused(422, f"The lesson cannot be read: {e}", code="wrong_lesson") from None
        pages = None
        if r["book_id"] != book.BOOK["id"]:
            pages = sources.text_of(sources.chapter(c, r["book_id"], r["first_page"], r["last_page"], str(r["avatar_id"]))) or {}
        found = checks.run(body, plan.get("facts"), links, pages)
        c.execute("update core.lesson set title = %s, body = %s, state = %s, approved_by = null, approved_at = null where id = %s",
                  (changed.title, Jsonb(body), "checked" if checks.passed(found) else "draft", str(id)))
        n = r["version"] + 1
        c.execute("update lessons.made set plan = %s, links = %s, checks = %s, version = %s, reviewed = case when reviewed = 'no' then 'waits' else reviewed end where lesson_id = %s",
                  (Jsonb(plan), Jsonb(links), Jsonb(found), n, str(id)))
        c.execute("insert into lessons.version (school_id, lesson_id, n, body, person_id, why) values (%s, %s, %s, %s, %s, 'changed by a teacher')", (me.school_id, str(id), n, Jsonb(body), me.id))
        events.audit(c, me, "lesson.changed", str(id), version=n)
        return _detail(_one(c, id))


@router.post("/{id}/approve")
def approve(id: UUID, me: Person = need("teacher")) -> dict:
    """Only a teacher, only when every check is passed. From now on the lesson can be taught."""
    with db.school(me) as c:
        r = _one(c, id)
        if not checks.passed(r["checks"]):
            wrong = next(x for x in r["checks"] if x["ok"] is False)
            raise Refused(409, f"A check is not passed yet: {wrong['name']}. {wrong['say']}", "Change the lesson, then approve it.", code="not_checked")
        if r["reviewed"] == "no":
            raise Refused(409, "A maths teacher said no to this lesson.", "Read the remark, change the lesson, then approve it.", code="said_no")
        c.execute("update core.lesson set state = 'approved', approved_by = %s, approved_at = now() where id = %s", (me.id, str(id)))
        events.audit(c, me, "lesson.approved", str(id), version=r["version"])
        return _detail(_one(c, id))


@router.post("/{id}/withdraw")
def withdraw(id: UUID, me: Person = need("teacher")) -> dict:
    with db.school(me) as c:
        _one(c, id)
        c.execute("update core.lesson set state = 'withdrawn', approved_by = null, approved_at = null where id = %s", (str(id),))
        events.audit(c, me, "lesson.withdrawn", str(id))
        return _detail(_one(c, id))


@router.post("/{id}/review", status_code=201)
def review(id: UUID, said: Verdict, me: Person = need("teacher")) -> dict:
    """The maths teacher's yes or no. Only a teacher who teaches maths in this school."""
    with db.school(me) as c:
        if not c.execute("select 1 from core.teaches t join core.subject s on s.id = t.subject_id where t.person_id = %s and s.code = 'maths' limit 1", (me.id,)).fetchone():
            raise Refused(403, "Only a teacher of maths says yes or no here.", code="not_maths_teacher")
        _one(c, id)
        c.execute("insert into lessons.review (school_id, lesson_id, person_id, verdict, remark, looked) values (%s, %s, %s, %s, %s, %s)",
                  (me.school_id, str(id), me.id, said.verdict, said.remark.strip(), Jsonb(said.looked)))
        c.execute("update lessons.made set reviewed = %s where lesson_id = %s", (said.verdict, str(id)))
        if said.verdict == "no":
            c.execute("update core.lesson set state = case when state = 'approved' then 'checked' else state end, approved_by = null, approved_at = null where id = %s", (str(id),))
        events.audit(c, me, "lesson.reviewed", str(id), verdict=said.verdict)
        return _detail(_one(c, id))


# --- the board ---
@router.get("/{id}/board")
def board(id: UUID, me: Person = need(*STAFF)) -> dict:
    """The lesson with its timeline (the trainer's own), and Eitan's stage and poses from the service of module 1."""
    from trainer.contract import Lesson

    with db.school(me) as c:
        r = _one(c, id)
        trainer_id = c.execute("select trainer_id from core.avatar where id = %s", (str(r["avatar_id"]),)).fetchone()["trainer_id"]
    lesson = Lesson.model_validate(r["body"])
    cues = timeline.plan(lesson)
    found, why = teacher.stage(trainer_id)
    return {"lesson": r["body"], "cues": [x.model_dump(mode="json") for x in cues], "length": timeline.length(cues), "avatar": str(r["avatar_id"]), "stage": (found or {}).get("stage") or checks.stage(),
            "teacher": found, "why": why, "state": r["state"]}


@router.get("/board/{avatar_id}/{pose}")
def pose(avatar_id: UUID, pose: str, me: Person = need(*STAFF)) -> Response:
    """One picture of the avatar, as the service of module 1 gives it."""
    if not re.fullmatch(r"[a-z0-9_]{1,20}", pose):
        raise Refused(404, "There is no such picture.", code="no_picture")
    with db.school(me) as c:
        row = c.execute("select trainer_id from core.avatar where id = %s", (str(avatar_id),)).fetchone()
    data = teacher.picture(row["trainer_id"], pose) if row else None
    if not data:
        raise Refused(404, "There is no such picture.", code="no_picture")
    return Response(data, media_type="image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
