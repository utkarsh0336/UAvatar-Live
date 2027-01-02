"""What module 2 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg

from school import rights
from school.people import Person

from . import live
from .answers import first_words, of_person  # noqa: F401 - how soon he answers, for the health page
from .offline import take_answer  # noqa: F401 - what a student did in the class while the line was gone (module 9)
from .remind import explains, may_name, remind  # noqa: F401 - one friendly sentence of the AI teacher (module 10)
from .replan import replan  # noqa: F401 - planned lessons follow the timetable of the office (module 18)
from .voice import speak  # noqa: F401 - his voice for an approved lesson


def send(c: psycopg.Connection, session_id: str, kind: str, data: dict, to: str = "all") -> int | None:
    """Sends to the screens of a session: `all`, `teacher`, `students`, `board` or one person's id. In the transaction of the caller; the screens get it
    within half a second after the commit. Returns the number of the message, or None if the session has no running class."""
    if not kind.replace("_", "").isalpha() or not kind.islower():
        raise ValueError("kind: small letters and _ only, for example quiz_open")
    return live.send(c, session_id, kind, data, to)


def waits(c: psycopg.Connection, teacher_id: str) -> int:
    """Hands that are up and questions that wait, in the lessons that this teacher leads now: for the bell and the start page (module 17)."""
    return c.execute("""with mine as (select id from core.session where teacher_id = %s and state in ('running', 'paused', 'taken_over'))
                        select (select count(*) from classroom.participant p join mine on mine.id = p.session_id where p.hand_up)
                             + (select count(*) from classroom.question q join mine on mine.id = q.session_id where q.state in ('waiting', 'not_sure')) as n""", (teacher_id,)).fetchone()["n"]


def left_over(c: psycopg.Connection, me: Person, sessions: list[str]) -> dict[str, dict]:
    """What is left of lessons that are over, for the page of the evening (module 6): {session: {"questions": [{"id", "who", "text"}] that still wait for the teacher, a child in trouble before all others, then the oldest first,
    "steps": how many of the lesson were said, "of": how many it has}}. Only lessons that this teacher led, in classes that are his now; any other is not in it. Only read."""
    from .api import READ, clock, the_script
    from .says import asked_by

    mine, out = rights.classes(c, me), {}
    for row in c.execute(f"{READ} where s.id = any(%s::uuid[]) and s.teacher_id = %s and s.state = 'ended'", (sessions, me.id)).fetchall():
        if str(row["class_id"]) not in mine:
            continue
        waits = c.execute("""select q.id, coalesce(p.shown_name, '') as who, q.text, q.picture from classroom.question q left join core.person p on p.id = q.person_id
                             where q.session_id = %s and q.state in ('waiting', 'not_sure') order by coalesce(q.answer->>'note', '') <> 'danger', q.at limit 50""", (row["id"],)).fetchall()
        language, steps = row["chosen"] or (row["body"] or {}).get("language", "en"), the_script(row)["steps"] if row["body"] else []
        out[str(row["id"])] = {"questions": [{"id": str(q["id"]), "who": q["who"], "text": q["text"] or asked_by(q["picture"], language)} for q in waits],
                               "steps": sum(s["start"] + s["seconds"] <= clock(row).t + 0.3 for s in steps), "of": len(steps)}
    return out


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything that module 2 holds about one person: the lessons taken part in and the questions asked, as text. No sound and no picture is ever kept."""
    joined = c.execute("select session_id, way, named, joined_at from classroom.participant where person_id = %s order by joined_at", (person_id,)).fetchall()
    asked = c.execute("select session_id, way, text, picture, state, at from classroom.question where person_id = %s order by at", (person_id,)).fetchall()
    return {"lessons": [{k: str(v) for k, v in r.items()} for r in joined], "questions": [{k: str(v) for k, v in r.items()} for r in asked],
            "answers": of_person(c, person_id)}


def can() -> dict:
    """What the service of the avatars on this computer can do now: {"voice": "own" | "kokoro" | "windows" | "none", "speaks": [languages], "hears": [languages]}. {}: it is not running."""
    from . import teacher  # noqa: PLC0415
    return teacher.by_kind("module1", "eitan").can()
