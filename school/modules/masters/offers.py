"""What the masters (module 18, for module 3) offer the other modules: ask("masters.curriculum", c, subject_id, grade, stand_in=[])."""
from __future__ import annotations

from datetime import date, timedelta

import psycopg

from school.offers import ask


def allowed(c: psycopg.Connection, avatar_id: object, text: str, language: str = "en", class_id: object = None, limits: dict | None = None) -> dict:
    """May this AI teacher answer that? Asked before every answer, here and nowhere else (guard.py): {"ok", "say", "why"}. Not ok: `say` is the friendly sentence in `language`
    that sends the student to the human teacher, and `why` the kind of it; "danger": the teacher has to hear of it at once.
    `avatar_id`: its row in core.avatar or its name in module 1; None: only what no avatar ever does. class_id: also no question of a test that this class writes at the moment.
    limits: the same lists as in masters.guard, for an avatar that works in no school (professions, 13.7); then `c` may be None."""
    from . import guard

    said = guard.check(text, language, guard.settings(c, avatar_id) if limits is None else limits)
    if said.ok and class_id and ask("learning.asks_running_test", c, text, class_id, stand_in=False):
        said = guard.Said(False, guard.sentence("test", language), "test")
    return said._asdict()


def plain_words(text: str) -> list[str]:
    """The words of a text as guard.py compares them: small letters, without points and vowels, Arabic letters made alike."""
    from . import guard

    return guard.plain(text).split()


def teaches(c: psycopg.Connection, avatar_id: object, subject_id: object, grade: int | None) -> bool:
    """May this avatar give a lesson of this subject in this grade? As the school's office set it; no limit: yes."""
    from . import guard

    limits = guard.settings(c, avatar_id)
    subjects, grades = limits.get("subjects") or [], limits.get("grades") or []
    code = (c.execute("select code from core.subject where id = %s", (str(subject_id),)).fetchone() or {}).get("code") if subjects and subject_id else None
    return (not subjects or code is None or code in subjects) and (not grades or grade is None or grade in grades)


def curriculum(c: psycopg.Connection, subject_id: object, grade: int | None = None) -> list[dict]:
    """The topics of a subject that the school office entered, in their order: [{"code", "name", "grade"}], the same form as learning.topics."""
    return c.execute("""select code, name, grade from masters.topic where subject_id = %s and (%s::int is null or grade = %s::int) order by grade, place, code""",
                     (str(subject_id), grade, grade)).fetchall()


def planned(c: psycopg.Connection, since: date, until: date, *, person_id: object = None, class_id: object = None, subject_id: object = None, happens: bool = True) -> list[dict]:
    """The lessons of the timetable on these dates as they really take place: [{"day", "at", "minutes", "slot_id", "class_id", "class_name", "subject_id", "subject", "person_id",
    "teacher", "instead_of", "state", "why", "other_day", "other_at"}]. Moved and cancelled lessons, who stands in, holidays, terms and the school year are in it.
    person_id: only what this person teaches on that day. happens=False: also those that do not take place (gone, cancelled, away, free)."""
    from .days import lessons

    return lessons(c, since, until, person_id=person_id, class_id=class_id, subject_id=subject_id, happens=happens)


def next_lesson(c: psycopg.Connection, class_id: object, subject_id: object, after: date, within: int = 60) -> date | None:
    """The day of the first lesson of this class in this subject that takes place after that day; None: none within so many days."""
    row = c.execute("select min(day) as day from masters.planned(%s, %s) where happens and class_id = %s and subject_id = %s",
                    (after + timedelta(days=1), after + timedelta(days=within), str(class_id), str(subject_id))).fetchone()
    return row["day"]


def no_school(c: psycopg.Connection, day: date) -> str | None:
    """None: a day as always. Else there is no school: the name of the holiday, or "" between two terms."""
    from .days import free_days

    return next((d["name"] for d in free_days(c, day, day)), None)


def term(c: psycopg.Connection, day: date) -> dict | None:
    """The term that runs on this day: {"name", "starts_on", "ends_on"}; None: the school wrote down none."""
    return c.execute("select name, starts_on, ends_on from masters.term where %s between starts_on and ends_on order by starts_on limit 1", (day,)).fetchone()


def set_roles(c: psycopg.Connection, me, person_id: str, wanted: dict[str, str]) -> bool:
    """Sets the roles of somebody exactly ({role: position}), with the line in the log and the rule that one administrator always stays. For the roles of a school's own (um.duties)."""
    from .store import _role

    return _role(c, me, person_id, wanted)
