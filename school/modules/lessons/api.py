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
from pydantic import BaseModel, Field, field_validator

from school import db, events
from school.offers import ask, there
from school.people import Person, need
from school.problems import Refused
from school.settings import practice
from trainer.live import timeline

from . import book, checks, maker, shown, sources, teacher
from .sample import class8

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
    looked: list[Literal["right", "sums", "level", "facts", "questions"]] = Field(default=[], max_length=5)


LIMITS = {"say": 300, "write": 80, "target": 80, "title": 120}


def _pictures_fit(c: psycopg.Connection, avatar_id: object, body: dict) -> None:
    """A lesson shows only pictures that are approved now and stand in a set of its avatar."""
    if (wanted := shown.pictures(body)) and set(wanted) - {str(p["id"]) for p in sources.pictures(c, str(avatar_id))}:
        raise Refused(409, "A picture of this lesson is not among the approved ones.", "Choose another picture, or ask who looks after the knowledge.", code="picture_gone")


def _steps_fit(steps: list[dict]) -> None:
    """What the page allows, the service allows: words of a step at most 300 letters, a line of the board 80, a wait of 2 to 30 seconds."""
    for n, step in enumerate(steps, 1):
        if not isinstance(step, dict) or not isinstance(step.get("event"), str):
            raise Refused(422, f"Step {n} cannot be read.", code="wrong_lesson")
        for key in ("say", "target"):
            if not isinstance(step.get(key, ""), str) or len(step.get(key, "")) > (shown.MOST if key == "target" and step["event"] == shown.STEP else LIMITS[key]):
                raise Refused(422, f"Step {n}: “{key}” is too long.", code="wrong_lesson")
        wait = step.get("wait", 4)
        if step["event"] == "ask.class" and (not isinstance(wait, (int, float)) or not 2 <= wait <= 30):
            raise Refused(422, f"Step {n}: the class thinks 2 to 30 seconds.", code="wrong_lesson")
        for part in step.get("parts") or []:
            if not isinstance(part, dict) or len(str(part.get("say", ""))) > LIMITS["say"] or len(str(part.get("write", ""))) > LIMITS["write"]:
                raise Refused(422, f"Step {n}: a line of the board has at most 80 signs.", code="wrong_lesson")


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
    unknown: int
    book_here: bool
    maker_kind: str
    words_ok: bool
    changed_at: datetime


LIST = """select l.id, l.title, l.state, l.grade, l.language, m.topic, a.name as avatar, m.set_name, m.book, m.first_page, m.last_page, m.maker, m.practice,
                 m.reviewed, m.checks, l.changed_at, m.plan, m.links, m.version, m.source, m.made_by, m.set_id, m.book_id, m.avatar_id, l.body, l.approved_at, m.seen,
                 (select shown_name from core.person where id = l.approved_by) as approved_by, (select shown_name from core.person where id = m.made_by) as made_by_name
          from core.lesson l join lessons.made m on m.lesson_id = l.id join core.avatar a on a.id = m.avatar_id"""


def _pages(r: dict) -> str:
    return f"{book.printed(r['first_page'])}–{book.printed(r['last_page'])}" if r["book_id"] == book.BOOK["id"] else f"{r['first_page']}–{r['last_page']}"


def _here(c: psycopg.Connection, avatar_id: object, kept: dict | None = None) -> dict[tuple[str, str], dict]:
    """(set, book) -> book (id, title, pages, licence, allowed_by) of every book in a set attached to this avatar now: what UAvatar's knowledge
    admin decided today."""
    kept = {} if kept is None else kept
    key = str(avatar_id)
    if key not in kept:
        kept[key] = {(str(s["id"]), str(b["id"])): b for s in sources.sets(c, key) for b in s.get("books", [])}
    return kept[key]


def _book_of(c: psycopg.Connection, r: dict, kept: dict | None = None) -> dict | None:
    """The book of the lesson as module 4 gives it now; None: it is no longer in a set of the avatar."""
    return _here(c, r["avatar_id"], kept).get((str(r["set_id"]), str(r["book_id"])))


def _book_here(c: psycopg.Connection, r: dict, kept: dict | None = None) -> bool:
    return _book_of(c, r, kept) is not None


def _maker_kind(r: dict) -> str:
    """Who wrote it, for the page in its own language: the ten were written by an AI (Claude) from the book; the practice maker has no model."""
    return "written" if str(r["plan"].get("id", "")).startswith("class8-") else "practice" if r["maker"] == maker.Outline.name else "model"


def _ours(r: dict) -> bool:
    """A section of the free book of book.py, given to module 4 by this module's practice data, or that book itself."""
    return r["book_id"] == book.BOOK["id"] or str(r["book"]).startswith(book.SECTION_TITLE)


def _row(r: dict, here: dict | None) -> dict:
    unknown = sum(1 for x in r["checks"] if x["ok"] is None)
    others = [x for x in r["checks"] if x["name"] != "words"]  # "words" waits for a maths teacher, and the page says so on its own
    return {**r, "pages": _pages(r), "passed": len(r["checks"]) == len(checks.NAMES) and all(x["ok"] is not False for x in others), "unknown": unknown,
            "book_here": here is not None, "maker_kind": _maker_kind(r),
            "words_ok": next((x["ok"] for x in r["checks"] if x["name"] == "words"), None) is not False}


def _one(c: psycopg.Connection, id: UUID) -> dict:
    r = c.execute(f"{LIST} where l.id = %s", (str(id),)).fetchone()
    if not r:
        raise Refused(404, "There is no such lesson.", code="lesson_unknown")
    return r


# --- practice: the ten Class 8 lessons ---
def _pages_of(c: psycopg.Connection, r: dict) -> dict[int, str] | None:
    """The text of the lesson's chapter as module 4 gives it now, page by page; {} when the book is no longer attached; None: the book of book.py."""
    if r["book_id"] == book.BOOK["id"]:
        return {n: t for n, t in enumerate(book.pages(), 1) if r["first_page"] <= n <= r["last_page"]} if book.there() else None
    return sources.text_of(sources.chapter(c, r["book_id"], r["first_page"], r["last_page"], str(r["avatar_id"]))) or {}


def ensure_practice(c: psycopg.Connection, me: Person) -> None:
    """Practice data, once for each practice school: the ten lessons for Eitan, waiting for a maths teacher. Each hangs on its section of the
    free book in Eitan's practice set, which practice.py gives to module 4 as its knowledge admin would; until that section is there, the
    lesson cannot be approved or taught."""
    if not practice() or not me.school_id:
        return
    c.execute("select pg_advisory_xact_lock(hashtextextended('lessons.practice' || %s, 0))", (me.school_id,))
    avatar = c.execute("select id from core.avatar where trainer_id = 'eitan' order by name limit 1").fetchone()
    subject = c.execute("select id from core.subject where code = 'maths'").fetchone()
    if not avatar or not subject:
        return
    attached = sources.sets(c, str(avatar["id"]))
    if not c.execute("select 1 from lessons.made where practice and plan->>'id' like %s limit 1", ("class8-%",)).fetchone():
        kept = next((s for s in attached if s.get("subject") == "maths" and int(s.get("grade") or 0) == 8), None)
        set_id, set_name = (kept["id"], kept["name"]) if kept else (sources.PRACTICE_SET, "Class 8 Maths (practice set)")
        for plan in class8.plans():
            body, links = maker.build(plan)
            found = checks.run(body, plan["facts"], links)
            lesson = c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body, state) values (%s, %s, 8, 'en', %s, %s, %s) returning id",
                               (me.school_id, subject["id"], body["title"], Jsonb(body), "checked" if checks.passed(found) else "draft")).fetchone()["id"]
            section = next((s for s in book.sections() if s["number"] == plan["section"]), None)
            first, last = (section["first"], section["last"]) if section else (min(p for p, _ in plan["facts"]), max(p for p, _ in plan["facts"]))
            c.execute("""insert into lessons.made (school_id, lesson_id, avatar_id, set_id, set_name, book_id, book, first_page, last_page, source, topic, plan, links, checks, maker, practice)
                         values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true)""",
                      (me.school_id, lesson, avatar["id"], set_id, set_name, book.BOOK["id"], book.BOOK["title"], first, last, plan["source"], plan["topic"],
                       Jsonb(plan), Jsonb(links), Jsonb(found), "written by an AI (Claude) from the book, checked by a program"))
            c.execute("insert into lessons.version (school_id, lesson_id, n, body, why) values (%s, %s, 1, %s, 'practice')", (me.school_id, lesson, Jsonb(body)))
    _link_sections(c, str(avatar["id"]), attached)


def _link_sections(c: psycopg.Connection, avatar_id: str, attached: list[dict]) -> None:
    """Each of the ten moves onto its section in module 4 as soon as UAvatar's knowledge admin has put it into a set of Eitan: from then on its
    facts are checked in module 4's text of that section, with its printed pages."""
    found = {}
    for s in attached:
        for b in s.get("books", []):
            if (m := re.match(re.escape(book.SECTION_TITLE) + r" (\d+\.\d+) ", b["title"])):
                found[m[1]] = (s, b)
    if not found:
        return
    for r in c.execute(f"{LIST} where m.book_id = %s and m.plan->>'id' like %s", (book.BOOK["id"], "class8-%")).fetchall():
        if (section := r["plan"].get("section")) not in found:
            continue
        s, b = found[section]
        plan = r["plan"] | {"facts": [[book.printed(p), q] for p, q in r["plan"]["facts"]]}
        first, last = book.printed(r["first_page"]), book.printed(r["last_page"])
        text = sources.text_of(sources.chapter(c, b["id"], first, last, avatar_id)) or {}
        found_checks = checks.run(r["body"], plan["facts"], r["links"], text, set(r["seen"] or []))
        c.execute("""update lessons.made set set_id = %s, set_name = %s, book_id = %s, book = %s, first_page = %s, last_page = %s, plan = %s, checks = %s
                     where lesson_id = %s""", (s["id"], s["name"], b["id"], b["title"], first, last, Jsonb(plan), Jsonb(found_checks), r["id"]))
        c.execute("update core.lesson set state = %s, approved_by = null, approved_at = null where id = %s and state <> 'approved'",
                  ("checked" if checks.passed(found_checks) else "draft", r["id"]))


# --- reading ---
@router.get("/sources")
def where_from(me: Person = need(*STAFF)) -> list[Source]:
    """The avatars of this school, each with the sets that UAvatar's knowledge admin attached to it. An avatar without a set has no lessons yet."""
    with db.school(me) as c:
        avatars = c.execute("select id, name from core.avatar where active order by name").fetchall()
        return [{"id": a["id"], "name": a["name"], "sets": sources.sets(c, a["id"])} for a in avatars]


@router.get("/chapters")
def chapters(book_id: str, avatar_id: UUID | None = None, me: Person = need(*STAFF)) -> list[Chapter]:
    with db.school(me) as c:
        return sources.sections(c, book_id, str(avatar_id) if avatar_id else None)


class Shelf(BaseModel):
    id: UUID
    title: str
    words: str


@router.get("/pictures")
def pictures(avatar_id: UUID, me: Person = need("teacher")) -> list[Shelf]:
    """The approved pictures that this avatar may show in a lesson."""
    with db.school(me) as c:
        return sources.pictures(c, str(avatar_id))


@router.get("")
def lessons(me: Person = need(*STAFF)) -> list[Row]:
    with db.school(me) as c:
        ensure_practice(c, me)
        kept: dict = {}
        return [_row(r, _book_of(c, r, kept)) for r in c.execute(f"{LIST} order by l.changed_at desc limit 200").fetchall()]


def _waits(r: dict) -> bool:
    """For the maths teacher: every lesson, read or not, so that what the other pages call "not read" is counted here too. Only a withdrawn one is no work
    any more, unless he said no to it, or it is one of the ten that an AI wrote."""
    return r["state"] != "withdrawn" or r["reviewed"] == "no" or str(r["plan"].get("id", "")).startswith("class8-")


@router.get("/review")
def for_review(me: Person = need("teacher", "school_admin")) -> list[dict]:
    """The page for the maths teacher: the lessons for his yes or no, with their facts and pages; the ten of the book first."""
    with db.school(me) as c:
        ensure_practice(c, me)
        rows = [r for r in c.execute(f"{LIST} order by coalesce(m.topic, '') = '', m.topic, l.title").fetchall() if _waits(r)]
        said = {str(r["lesson_id"]): r for r in c.execute("""select distinct on (lesson_id) lesson_id, verdict, remark, looked, at, version,
                                                                   (select shown_name from core.person where id = person_id) as who
                                                            from lessons.review order by lesson_id, at desc""").fetchall()}
        kept: dict = {}
        return [_detail(r, _book_of(c, r, kept)) | {"review": said.get(str(r["id"]))} for r in rows]


def _shown_words(r: dict) -> dict[str, str]:
    """What every picture and drawing shows, in words: {"s07": "A number line from −3 to 5."}"""
    out = {}
    for s in r["body"].get("steps", []):
        if s.get("event") == shown.STEP:
            try:
                out[s["id"]] = shown.words(shown.read(s.get("target", "")), r["language"])
            except ValueError:
                out[s["id"]] = ""
    return out


def _detail(r: dict, here: dict | None) -> dict:
    """`here`: the book as module 4 gives it now (with its licence), None when it was taken away. The licence of this module's own sections
    of the first edition is that of book.py; module 4 gives the same."""
    ours = _ours(r)
    facts = [{"n": i + 1, "page": book.printed(p) if r["book_id"] == book.BOOK["id"] else p, "quote": q, "steps": [s for s, n in r["links"].items() if n == i]}
             for i, (p, q) in enumerate(r["plan"].get("facts", []))]
    return {**_row(r, here), "body": r["body"], "goals": r["plan"].get("goals", []), "facts": facts, "checks": r["checks"], "shown": _shown_words(r),
            "source": r["source"] or _credit(r["book"], _pages(r), here),
            "version": r["version"], "approved_by": r["approved_by"], "approved_at": r["approved_at"], "made_by": r["made_by_name"] or "",
            "book_name": f"{book.BOOK['title']} ({book.BOOK['publisher']}, {book.BOOK['edition']})" if ours else r["book"],
            "section": r["plan"].get("section", ""), "licence": book.BOOK["licence"] if ours else (here or {}).get("licence", ""), "allowed_by": (here or {}).get("allowed_by", ""),
            "book_url": book.BOOK["url"] if ours else ""}


def _credit(title: str, pages: str, b: dict | None) -> str:
    """The source line of a lesson from a book of module 4, in the language of the book: title, pages, licence and who allows the use."""
    if not b or not b.get("licence"):
        return ""
    return f"From “{title}”, pages {pages}. Licence: {b['licence']}." + (f" Use allowed by: {b['allowed_by']}." if b.get("allowed_by") else "")


def _shown(c: psycopg.Connection, id: object) -> dict:
    r = _one(c, id)
    return _detail(r, _book_of(c, r))


@router.get("/{id}")
def lesson(id: UUID, me: Person = need(*STAFF)) -> dict:
    with db.school(me) as c:
        r = _one(c, id)
        versions = c.execute("""select n, at, why, (select shown_name from core.person where id = person_id) as who from lessons.version where lesson_id = %s order by n desc limit 20""",
                             (str(id),)).fetchall()
        return _detail(r, _book_of(c, r)) | {"versions": versions}


# --- making, changing, approving ---
def _gone(c: psycopg.Connection, r: dict) -> None:
    if not _book_here(c, r):
        raise Refused(409, "The book of this lesson is no longer in a set of its avatar.", "Only UAvatar's knowledge admin attaches books. Without the book the lesson is not taught.",
                      code="book_gone")


@router.post("", status_code=201)
def make(new: New, me: Person = need("teacher")) -> dict:
    """A lesson from a chapter of a set attached to the avatar. Only from there: a teacher chooses, he never attaches."""
    if new.last_page < new.first_page or new.last_page - new.first_page >= MOST_PAGES:
        raise Refused(422, f"Choose a chapter of at most {MOST_PAGES} pages.", code="too_many_pages")
    with db.school(me) as c:
        avatar = c.execute("select name from core.avatar where id = %s and active", (str(new.avatar_id),)).fetchone()
        if not avatar:
            raise Refused(404, "There is no such avatar.", code="avatar_unknown")
        found = next((s for s in sources.sets(c, new.avatar_id) if str(s["id"]) == new.set_id and any(str(b["id"]) == new.book_id for b in s.get("books", []))), None)
        if not found:
            raise Refused(403, "This book is not in a set of this avatar.", "Only UAvatar's knowledge admin attaches books to an avatar.", code="not_in_set")
        subject = c.execute("select id from core.subject where code = %s or lower(name) = lower(%s) limit 1", (found["subject"], found["subject"])).fetchone()
        if not subject:
            raise Refused(422, "This school does not teach the subject of this set.", code="no_subject")
        passages = sources.chapter(c, new.book_id, new.first_page, new.last_page, new.avatar_id)
        if not passages:
            raise Refused(422, "These pages are not in the book.", code="no_pages")
        title = new.title.strip() or _title(c, new, passages)
        try:
            plan = maker.maker().plan(passages, title, found.get("language", "en"), f"made-{new.book_id[:30]}-{new.first_page}", avatar["name"])
            body, links = maker.build(plan)
        except ValueError as e:
            raise Refused(422, f"No lesson could be made from these pages: {e}", code="not_made") from None
        found_checks = checks.run(body, plan.get("facts"), links, sources.text_of(passages))
        id = c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body, state) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                       (me.school_id, subject["id"], int(found.get("grade") or 8), found.get("language", "en"), title, Jsonb(body),
                        "checked" if checks.passed(found_checks) else "draft")).fetchone()["id"]
        the_book = next(b for b in found.get("books", []) if str(b["id"]) == new.book_id)
        source = book.BOOK["attribution"] if new.book_id == book.BOOK["id"] else _credit(passages[0]["book"], f"{new.first_page}–{new.last_page}", the_book)
        c.execute("""insert into lessons.made (school_id, lesson_id, avatar_id, set_id, set_name, book_id, book, first_page, last_page, source, plan, links, checks, maker, practice, made_by)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                  (me.school_id, id, str(new.avatar_id), str(found["id"]), found["name"], new.book_id, passages[0]["book"], new.first_page, new.last_page, source,
                   Jsonb(plan | {"source": source}), Jsonb(links), Jsonb(found_checks), maker.maker().name, bool(found.get("practice")) or maker.maker().practice, me.id))
        c.execute("insert into lessons.version (school_id, lesson_id, n, body, person_id, why) values (%s, %s, 1, %s, %s, 'made')", (me.school_id, id, Jsonb(body), me.id))
        events.audit(c, me, "lesson.made", str(id), book=new.book_id, pages=f"{new.first_page}-{new.last_page}", set=str(found["id"]))
        return _shown(c, id)


def _title(c: psycopg.Connection, new: New, passages: list[dict]) -> str:
    """The heading of the chapter as the book prints it; else the name of the book."""
    section = next((s for s in sources.sections(c, new.book_id, str(new.avatar_id)) if s["first"] == new.first_page and s["number"]), None)
    return section["title"] if section else passages[0]["book"]


@router.put("/{id}")
def change(id: UUID, changed: Changed, me: Person = need("teacher")) -> dict:
    """The teacher's words. The lesson is built and checked again, and has to be approved again; a maths teacher looks again at every sentence
    that is neither in the book nor among those he said yes to."""
    _steps_fit(changed.steps)
    with db.school(me) as c:
        r = _one(c, id)
        _gone(c, r)
        try:
            plan = maker.plan_of({**r["body"], "title": changed.title, "steps": changed.steps}, {k: v for k, v in r["plan"].items() if k != "steps"}, r["links"])
            body, links = maker.build(plan)
        except (ValueError, KeyError, TypeError, IndexError) as e:
            raise Refused(422, f"The lesson cannot be read: {e}", code="wrong_lesson") from None
        _pictures_fit(c, r["avatar_id"], body)
        found = checks.run(body, plan.get("facts"), links, _pages_of(c, r), set(r["seen"] or []))
        c.execute("update core.lesson set title = %s, body = %s, state = %s, approved_by = null, approved_at = null where id = %s",
                  (changed.title, Jsonb(body), "checked" if checks.passed(found) else "draft", str(id)))
        n = r["version"] + 1
        c.execute("update lessons.made set plan = %s, links = %s, checks = %s, version = %s, reviewed = 'waits' where lesson_id = %s",
                  (Jsonb(plan), Jsonb(links), Jsonb(found), n, str(id)))
        c.execute("insert into lessons.version (school_id, lesson_id, n, body, person_id, why) values (%s, %s, %s, %s, %s, 'changed')", (me.school_id, str(id), n, Jsonb(body), me.id))
        events.audit(c, me, "lesson.changed", str(id), version=n)
        return _shown(c, id)


@router.post("/{id}/approve")
def approve(id: UUID, me: Person = need("teacher")) -> dict:
    """Only a teacher, only when every check is passed and the book is still attached. From now on the lesson can be taught."""
    with db.school(me) as c:
        r = _one(c, id)
        _gone(c, r)
        if r["reviewed"] == "no":
            raise Refused(409, "A teacher said no to this lesson.", "Read the remark, change the lesson, then approve it.", code="said_no")
        if (wrong := next((x for x in r["checks"] if x["ok"] is False and x["name"] != "words"), None)) or len(r["checks"]) != len(checks.NAMES):
            say = f"{wrong['name']}. {wrong['say']}" if wrong else "the lesson was checked before the last checks came"
            raise Refused(409, f"A check is not passed yet: {say}", "Change the lesson, then approve it.", code="not_checked")
        if any(x["name"] == "words" and x["ok"] is False for x in r["checks"]):
            raise Refused(409, "Some sentences are not in the book: a teacher of the subject looks at them first.", code="needs_maths_teacher")
        _pictures_fit(c, r["avatar_id"], r["body"])
        c.execute("update core.lesson set state = 'approved', approved_by = %s, approved_at = now() where id = %s", (me.id, str(id)))
        if there("classroom.speak"):  # his voice for this lesson is made now, not when the class waits
            ask("classroom.speak", c, str(id), stand_in=None)
        events.audit(c, me, "lesson.approved", str(id), version=r["version"])
        return _shown(c, id)


@router.post("/{id}/withdraw")
def withdraw(id: UUID, me: Person = need("teacher")) -> dict:
    with db.school(me) as c:
        _one(c, id)
        c.execute("update core.lesson set state = 'withdrawn', approved_by = null, approved_at = null where id = %s", (str(id),))
        events.audit(c, me, "lesson.withdrawn", str(id))
        return _shown(c, id)


@router.post("/{id}/review", status_code=201)
def review(id: UUID, said: Verdict, me: Person = need("teacher")) -> dict:
    """A teacher's yes or no to this version. Only one who teaches the subject of the lesson in this school. A no needs a remark. A yes makes every
    sentence of this version one he has seen; a later change of a sentence needs his look again."""
    if said.verdict == "no" and not said.remark.strip():
        raise Refused(422, "Write what has to change.", code="remark_needed")
    with db.school(me) as c:
        r = _one(c, id)
        if not c.execute("select 1 from core.teaches t join core.lesson l on l.subject_id = t.subject_id where t.person_id = %s and l.id = %s limit 1", (me.id, str(id))).fetchone():
            raise Refused(403, "Only a teacher of this subject says yes or no here.", code="not_maths_teacher")
        c.execute("insert into lessons.review (school_id, lesson_id, person_id, verdict, remark, looked, version) values (%s, %s, %s, %s, %s, %s, %s)",
                  (me.school_id, str(id), me.id, said.verdict, said.remark.strip(), Jsonb(said.looked), r["version"]))
        if said.verdict == "yes":
            seen = sorted(set(r["seen"] or []) | {x[1] for x in checks.said(r["body"])})
            found = checks.run(r["body"], r["plan"].get("facts"), r["links"], _pages_of(c, r), set(seen))
            c.execute("update lessons.made set reviewed = 'yes', seen = %s, checks = %s where lesson_id = %s", (Jsonb(seen), Jsonb(found), str(id)))
            c.execute("update core.lesson set state = case when state = 'draft' and %s then 'checked' else state end where id = %s", (checks.passed(found), str(id)))
        else:
            c.execute("update lessons.made set reviewed = 'no' where lesson_id = %s", (str(id),))
            c.execute("update core.lesson set state = case when state = 'approved' then 'checked' else state end, approved_by = null, approved_at = null where id = %s", (str(id),))
        events.audit(c, me, "lesson.reviewed", str(id), verdict=said.verdict, version=r["version"])
        return _shown(c, id)


# --- the board ---
@router.get("/{id}/board")
def board(id: UUID, me: Person = need(*STAFF)) -> dict:
    """The lesson with its timeline (the trainer's own), the avatar's stage and poses from the service of module 1, and where it comes from."""
    from trainer.contract import Lesson

    with db.school(me) as c:
        r = _one(c, id)
        avatar = c.execute("select trainer_id, name from core.avatar where id = %s", (str(r["avatar_id"]),)).fetchone()
        here = _book_of(c, r)
    lesson = Lesson.model_validate(r["body"])
    cues = timeline.plan(lesson)
    found, why = teacher.stage(avatar["trainer_id"])
    d = _detail(r, here)
    return {"lesson": r["body"], "cues": [x.model_dump(mode="json") for x in cues], "length": timeline.length(cues), "avatar": str(r["avatar_id"]),
            "avatar_name": avatar["name"], "stage": (found or {}).get("stage") or checks.stage(), "teacher": found, "why": why, "state": r["state"],
            "book_here": here is not None, "book_name": d["book_name"], "section": d["section"], "pages": d["pages"], "licence": d["licence"], "book_url": d["book_url"],
            "language": r["language"], "shown": d["shown"]}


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
