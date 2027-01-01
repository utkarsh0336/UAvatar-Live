"""How the AI teacher should explain to this one student: `reports.teach`, for `knowledge.answer`.

It is counted from his marked answers in the subject of the lesson and from nothing else. Without enough answers he gets what everybody gets (0.5), whatever his
class level or his age is. The class level only chooses how long a sentence is; "simple words", which he can switch on for himself, also counts.
His earlier questions go along only if his family said yes to "history"; they stay in this service: no page and no other program gets them from here.
Nobody is told a level: the student only hears an explanation that fits.
"""
from __future__ import annotations

import uuid

import psycopg

from school.offers import ask

from . import count

MIDDLE = 0.5  # nothing is known yet
QUESTIONS = 5  # how many of his last questions go along
DAYS = 60  # older ones do not
AGES = ((3, "6-9"), (6, "9-12"), (8, "12-14"), (10, "14-16"), (13, "16-19"))


def age(grade: int | None) -> str:
    """The usual age of a class level, as a span. Nobody's birthday is known here."""
    return next((span for top, span in AGES if grade is not None and grade <= top), "")


def _lesson(c: psycopg.Connection, lesson_id: object) -> dict | None:
    try:
        uuid.UUID(str(lesson_id))
    except ValueError:
        return None
    return c.execute("""select l.subject_id, l.grade from core.lesson l where l.id = %(id)s
                        union all select s.subject_id, k.grade from core.session s join core.class k on k.id = s.class_id where s.id = %(id)s limit 1""", {"id": str(lesson_id)}).fetchone()


def teach(c: psycopg.Connection, person_id: object, lesson_id: object = None) -> dict:
    """{"level", "grade", "subject_id", "before", "style": {"words", "sentences", "age"}}. `lesson_id`: a lesson, or the class that runs. Somebody who sits in no class gets {}."""
    person = str(person_id)
    sits = c.execute("""select k.grade from core.class_student x join core.class k on k.id = x.class_id join core.person p on p.id = x.person_id
                        left join core.year y on y.id = k.year_id where x.person_id = %s and p.kind = 'student' order by y.starts_on desc nulls last limit 1""", (person,)).fetchone()
    if not sits:
        return {}
    lesson = _lesson(c, lesson_id) or {"subject_id": None, "grade": None}
    subject = str(lesson["subject_id"]) if lesson["subject_id"] else None
    levels = count.levels(c, person, subject)
    level = round(sum(v["level"] for v in levels.values()) / len(levels), 2) if levels else MIDDLE
    simple = level < count.HELP or bool((ask("access.settings", c, person, stand_in={}) or {}).get("simple"))
    grade = lesson["grade"] if lesson["grade"] is not None else sits["grade"]
    return {"level": level, "grade": grade, "subject_id": subject, "before": _before(c, person, subject),
            "style": {"words": "simple" if simple else "normal", "sentences": 2 if level < 0.4 else 4 if level > 0.7 else 3, "age": age(grade)}}


def _before(c: psycopg.Connection, person: str, subject: str | None) -> list[str]:
    """His last questions in this subject, the newest last. Read only after the yes of his family, each time anew."""
    if not ask("people.agreed", c, person, "history", stand_in=False):
        return []
    rows = c.execute("""select e.data->>'text' as text from core.event e join core.session s on s.id = e.session_id
                        where e.kind = 'question.asked' and e.person_id = %s and (%s::uuid is null or s.subject_id = %s::uuid) and e.at > now() - make_interval(days => %s)
                          and coalesce(e.data->>'text', '') <> '' order by e.at desc limit %s""", (person, subject, subject, DAYS, QUESTIONS)).fetchall()
    return [r["text"].strip().rstrip(".!")[:300] for r in reversed(rows)]
