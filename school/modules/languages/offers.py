"""What module 7 does for the others: ask("languages.of", c, person_id, stand_in="en")"""
from __future__ import annotations

import psycopg

from school.languages import CODES, FIRST


def of(c: psycopg.Connection, person_id: object) -> str:
    """The language in which this person reads the pages and the avatar speaks to him: one of school/languages.py.
    What he chose on the page "Languages"; else the language of the person, if it is one of ours; else that of the school; else English.
    `c` is a connection of his school: a person of another school is not found, and gets English."""
    row = c.execute("""select (select language from languages.choice where person_id = p.id) as chosen, p.language as own, s.language as school
                       from core.person p join core.school s on s.id = p.school_id where p.id = %s""", (person_id,)).fetchone()
    return next((v for v in (row or {}).values() if v in CODES), FIRST)


def of_lesson(c: psycopg.Connection, lesson_id: object) -> list[dict]:
    """The languages in which this lesson can be given, its own first: [{"language", "title", "own", "read_by", "read_at", "remark", "changed"}]. read_by "": nobody who speaks
    it as a mother tongue has read it yet, and the page says so. changed: the lesson was changed since, so these words are not offered."""
    from . import lessons  # noqa: PLC0415
    school = c.execute("select core.this_school() as id").fetchone()["id"]
    if school:
        lessons.ready(c, str(school))
    return [x.model_dump(mode="json") for x in lessons.of_lesson(c, lesson_id)]


def words_of(c: psycopg.Connection, lesson_id: object, language: str) -> dict | None:
    """The lesson in this language, in the form of core.lesson.body, or None. In its own language: only the questions that are ready."""
    from . import lessons  # noqa: PLC0415
    return lessons.words_of(c, lesson_id, language)


def subtitles(c: psycopg.Connection, lesson_id: object, language: str) -> dict[str, str]:
    """What the AI teacher says at each step, in another language, for who reads along in the own one: {"s04": "…"}. {}: the lesson has no words in it."""
    from . import lessons  # noqa: PLC0415
    return lessons.subtitles(c, lesson_id, language)


def given(c: psycopg.Connection) -> dict[str, int]:
    """In how many approved lessons of this school the AI teacher can speak each language: {"en": 10, "he": 4}. `c` is a connection of the school."""
    from . import lessons  # noqa: PLC0415
    found: dict[str, int] = {}
    for row in c.execute("select id, language, title, body from core.lesson where state = 'approved'").fetchall():
        for x in lessons.of_lesson(c, row["id"], row):
            if not x.changed:
                found[x.language] = found.get(x.language, 0) + 1
    return found


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """Everything module 7 holds about a person: the language he chose, and when; and the lessons he has read as a speaker of their language."""
    row = c.execute("select language, at from languages.choice where person_id = %s", (person_id,)).fetchone()
    read = c.execute("select lesson_id, language, read_at, remark from languages.lesson where read_by = %s order by read_at", (person_id,)).fetchall()
    return ({"language": row["language"], "chosen_at": row["at"].isoformat()} if row else {}) | (
        {"lessons_read": [{"lesson": str(r["lesson_id"]), "language": r["language"], "at": r["read_at"].isoformat() if r["read_at"] else "", "remark": r["remark"]} for r in read]} if read else {})
