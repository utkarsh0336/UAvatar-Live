"""One lesson in several languages (docs/school/papers/LANGUAGES.md): the same steps and the same board, other words.

- The ten lessons of the free book have their words in Hebrew and Arabic from school/modules/lessons/sample/words. A lesson that a teacher has changed since keeps its own language only.
- The teacher chooses the language of the class when a lesson is planned (module 2); a student whose pages are in another language reads what is said in the own one.
- Nobody who speaks these languages as a mother tongue has read them yet. The mark stays until a person of the school has read every sentence and says so with the name; a sentence that
  is changed afterwards brings it back.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events
from school.languages import CODES, Language
from school.people import Person, need
from school.problems import Refused

router = APIRouter()
BY_AI = "written by an AI (Claude), checked by a program"
NO_LESSON = "This lesson has no words in this language."


class InLanguage(BaseModel):
    language: Language
    title: str
    own: bool = Field(description="The language in which the lesson was written.")
    read_by: str = Field("", description="Who speaks it as a mother tongue and has read every sentence. Empty: nobody yet.")
    read_at: datetime | None = None
    remark: str = Field("", description="What this person wrote about it.")
    changed: bool = Field(False, description="The lesson was changed after these words were written: they are not offered to a class.")


class LessonIn(BaseModel):
    id: UUID
    title: str
    subject: str
    grade: int
    state: str
    languages: list[InLanguage]


class Line(BaseModel):
    place: str = Field(description="title, s04, s05.2 (the second part of a line on the board), q1.question, q1.answer.1 or q1.help")
    board: str = ""
    original: str
    words: str


class ToRead(BaseModel):
    lesson: LessonIn
    language: Language
    lines: list[Line]


class Read(BaseModel):
    right: bool
    mother_tongue: Literal[True] = Field(description="I speak this language as a mother tongue and have read every sentence.")
    remark: str = Field("", max_length=1000)


class Change(BaseModel):
    place: str = Field(max_length=40)
    words: str = Field(min_length=1, max_length=400)


def print_of(body: dict) -> str:
    """Changes when a word or a line of the board changes."""
    steps = [[s.get("id"), s.get("event"), s.get("say") or "", [[p.get("say", ""), p.get("write", "")] for p in s.get("parts") or []]] for s in body.get("steps", [])]
    return hashlib.sha256(json.dumps([body.get("title", ""), steps], ensure_ascii=False).encode()).hexdigest()[:24]


def ready(c: psycopg.Connection, school_id: str) -> None:
    """The words of the ten lessons come to the lessons of this school that still say what the book version says. Once for each lesson and language."""
    from school.modules.lessons.sample import class8_words as ten  # content only
    missing = c.execute("""select l.id, l.body from core.lesson l where l.language = 'en' and l.body->>'id' = any(%s)
                           and (select count(*) from languages.lesson x where x.lesson_id = l.id) < %s""", (ten.ids(), len(ten.languages()))).fetchall()
    for row in missing:
        original, _ = ten.body(row["body"]["id"], "en")
        if (mark := print_of(row["body"])) != print_of(original):
            continue
        for language in ten.languages():
            body, _ = ten.body(row["body"]["id"], language)
            c.execute("""insert into languages.lesson (school_id, lesson_id, language, title, body, of_words, written_by) values (%s, %s, %s, %s, %s, %s, %s)
                         on conflict (school_id, lesson_id, language) do nothing""", (school_id, row["id"], language, body["title"], Jsonb(body), mark, BY_AI))


def of_lesson(c: psycopg.Connection, lesson_id: object, row: dict | None = None) -> list[InLanguage]:
    """The own language first. A row in the own language holds only the questions that are ready, for a question that comes in another language: it is no translation."""
    row = row or c.execute("select language, title, body from core.lesson where id = %s", (lesson_id,)).fetchone()
    if not row:
        return []
    mark = print_of(row["body"] or {})
    others = c.execute("select language, title, read_name, read_at, remark, of_words from languages.lesson where lesson_id = %s and language <> %s", (lesson_id, row["language"])).fetchall()
    return [InLanguage(language=row["language"], title=row["title"], own=True)] + [
        InLanguage(language=o["language"], title=o["title"], own=False, read_by=o["read_name"], read_at=o["read_at"], remark=o["remark"], changed=o["of_words"] != mark)
        for o in sorted(others, key=lambda o: CODES.index(o["language"]) if o["language"] in CODES else 99)]


def _row(c: psycopg.Connection, r: dict) -> LessonIn:
    return LessonIn(id=r["id"], title=r["title"], subject=r["subject"], grade=r["grade"], state=r["state"], languages=of_lesson(c, r["id"], r))


LIST = "select l.id, l.title, l.language, l.grade, l.state, l.body, s.name as subject from core.lesson l join core.subject s on s.id = l.subject_id"


@router.get("/lessons")
def lessons(me: Person = need("teacher", "school_admin")) -> list[LessonIn]:
    """Every lesson of the school that has words in more than one language, and whether somebody has read them."""
    with db.school(me) as c:
        ready(c, me.school_id)
        rows = c.execute(f"""{LIST} where l.state <> 'withdrawn' and exists (select from languages.lesson x where x.lesson_id = l.id and x.language <> l.language)
                             order by l.grade, l.body->>'id', l.title limit 300""").fetchall()
        return [_row(c, r) for r in rows]


def _both(c: psycopg.Connection, id: UUID, language: str) -> tuple[dict, dict]:
    row = c.execute(f"{LIST} where l.id = %s", (id,)).fetchone()
    other = row and c.execute("select * from languages.lesson where lesson_id = %s and language = %s and language <> %s", (id, language, row["language"])).fetchone()
    if not other:
        raise Refused(404, NO_LESSON, "Choose another language.", code="no_words")
    return row, other


def places(body: dict) -> dict[str, str]:
    """Every text of a lesson by its place."""
    out = {"title": body.get("title", "")}
    for s in body.get("steps", []):
        if s.get("parts"):
            out |= {f"{s['id']}.{n}": p.get("say", "") for n, p in enumerate(s["parts"], 1)}
        elif s.get("say"):
            out[s["id"]] = s["say"]
    for q in body.get("questions", []):
        out |= {f"{q['id']}.question": q["question"]} | {f"{q['id']}.answer.{n}": a for n, a in enumerate(q["answer"], 1)} | ({f"{q['id']}.help": q["note"]} if q.get("note") else {})
    return out


def _lines(c: psycopg.Connection, row: dict, other: dict) -> list[Line]:
    questions = c.execute("select body->'questions' as q from languages.lesson where lesson_id = %s and language = %s", (row["id"], row["language"])).fetchone()
    original = places(row["body"] | ({"questions": questions["q"]} if questions and not row["body"].get("questions") else {}))
    board = {f"{s['id']}.{n}": p["write"] for s in other["body"]["steps"] for n, p in enumerate(s.get("parts") or [], 1)}
    return [Line(place=p, board=board.get(p, "").strip(" ,"), original=original.get(p, ""), words=w) for p, w in places(other["body"]).items()]


@router.get("/lessons/{id}/{language}")
def to_read(id: UUID, language: Language, me: Person = need("teacher", "school_admin")) -> ToRead:
    """Sentence by sentence beside the original, for the person who reads it."""
    with db.school(me) as c:
        row, other = _both(c, id, language)
        return ToRead(lesson=_row(c, row), language=language, lines=_lines(c, row, other))


@router.post("/lessons/{id}/{language}/read")
def read(id: UUID, language: Language, said: Read, me: Person = need("teacher", "school_admin")) -> ToRead:
    """“I speak this language and have read every sentence.” Right: the mark goes, with the name. Not right: the remark stands beside it, and the mark stays."""
    if not said.right and not said.remark.strip():
        raise Refused(422, "Write what is not right.", code="no_remark", field="remark")
    with db.school(me) as c:
        row, other = _both(c, id, language)
        if said.right:
            c.execute("update languages.lesson set read_by = %s, read_name = %s, read_at = now(), remark = %s where id = %s", (me.id, me.name, said.remark.strip(), other["id"]))
        else:
            c.execute("update languages.lesson set read_by = null, read_name = '', read_at = null, remark = %s where id = %s", (said.remark.strip(), other["id"]))
        events.audit(c, me, "lesson.words_read", str(id), language=language, right=said.right)
        row, other = _both(c, id, language)
        return ToRead(lesson=_row(c, row), language=language, lines=_lines(c, row, other))


@router.put("/lessons/{id}/{language}")
def change(id: UUID, language: Language, new: Change, me: Person = need("teacher", "school_admin")) -> ToRead:
    """One sentence in better words. The board stays as it is, and beside a line of the board its numbers have to stay too. The mark comes back: somebody reads it again."""
    with db.school(me) as c:
        row, other = _both(c, id, language)
        body, text = other["body"], " ".join(new.words.split())
        if new.place not in places(body):
            raise Refused(404, "This sentence does not exist.", code="no_words")
        if (wrong := other_numbers(places(body)[new.place], text, language)) is not None:
            raise Refused(422, "The numbers are not the same as before.", wrong, code="other_numbers", field="words")
        put(body, new.place, text)
        c.execute("update languages.lesson set body = %s, title = %s, read_by = null, read_name = '', read_at = null where id = %s", (Jsonb(body), body["title"], other["id"]))
        events.audit(c, me, "lesson.words_changed", str(id), language=language)
        row, other = _both(c, id, language)
        return ToRead(lesson=_row(c, row), language=language, lines=_lines(c, row, other))


def other_numbers(before: str, after: str, language: str) -> str | None:
    """What was counted or calculated before and is not said now, or the other way round. None: the same numbers."""
    from trainer.checks.voice import words
    was, now = (sorted(w for w in words(t, of=language) if w.isdigit()) for t in (before, after))
    return None if was == now else f"{', '.join(was) or '–'} → {', '.join(now) or '–'}"


def put(body: dict, place: str, text: str) -> None:
    head, _, rest = place.partition(".")
    if place == "title":
        body["title"] = text
    elif head.startswith("s"):
        step = next(s for s in body["steps"] if s["id"] == head)
        if rest:
            step["parts"][int(rest) - 1]["say"] = text
            step["say"] = " ".join(p["say"] for p in step["parts"])
        else:
            step["say"] = text
    else:
        q = next(q for q in body["questions"] if q["id"] == head)
        what, _, n = rest.partition(".")
        if what == "answer":
            q["answer"][int(n) - 1] = text
        else:
            q["note" if what == "help" else "question"] = text


# --- for the class (module 2) --------------------------------------------------------------------------------------------------------------------------------------

def words_of(c: psycopg.Connection, lesson_id: object, language: str) -> dict | None:
    """The body of this lesson in this language, or None. In its own language: only its ready questions."""
    row = c.execute("select body from languages.lesson where lesson_id = %s and language = %s", (str(lesson_id), language)).fetchone() if lesson_id else None
    return row["body"] if row else None


def subtitles(c: psycopg.Connection, lesson_id: object, language: str) -> dict[str, str]:
    """What he says at each step, in this language: {"s04": "…"}. {}: the lesson has no words in it, or they no longer fit."""
    row = c.execute("""select l.language, l.body, x.body as other, x.of_words from core.lesson l left join languages.lesson x on x.lesson_id = l.id and x.language = %s
                       where l.id = %s""", (language, str(lesson_id))).fetchone() if lesson_id else None
    if not row:
        return {}
    body = row["body"] if row["language"] == language else row["other"] if row["other"] and row["of_words"] == print_of(row["body"] or {}) else None
    return {s["id"]: re.sub(r"\s+", " ", s["say"]) for s in (body or {}).get("steps", []) if s.get("say")}
