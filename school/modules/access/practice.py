"""Practice data of module 8: once in a new practice database, never on a server.

Some invented students of the practice schools chose some help, so that the teacher's page "Help in my classes" has something to show:
four in Haifa (8A and 8B of teacher@haifa) and four in 8A of Cedar Hill, the school of the show (teacher@cedar). Student 1 and 2 of each school stay
without help: the tests of others count on them, and student1@cedar chooses his own help in the show.
Each row is written by the student himself (db.school(student)): the database lets nobody else write it.

School by school and once. Cedar Hill is built by module 17, whose practice data school/demo.py loads first: its students have their help at the very first start.
A school where one of them has a row already is left alone, also when he went back to the standard."""
from __future__ import annotations

from school import db
from school.people import by_email
from school.settings import practice

from .offers import COLUMNS

CAPTIONS = (True, 1, "light", "bottom", True, False)
CHOSEN = {  # school: student: captions (on, size, colour, place, sounds, read), text size, contrast, more time, speech, simple, answer by
    "haifa": {
        "student3": ((True, 1.5, "yellow", "bottom", True, False), 1.25, False, 1, 1, False, ["voice", "text", "picture"]),
        "student5": (CAPTIONS, 1, False, 1.5, 0.85, False, ["text", "picture"]),
        "student6": ((True, 1.25, "light", "top", True, False), 1.25, False, 2, 0.7, True, ["picture", "text"]),
        "student10": ((True, 2, "dark", "bottom", True, True), 1.5, True, None, 1, False, ["text"]),
    },
    "cedar": {
        "student3": ((True, 1.5, "yellow", "bottom", True, False), 1.25, False, 1, 1, False, ["voice", "text", "picture"]),
        "student5": (CAPTIONS, 1, False, 1.5, 0.85, False, ["text", "picture"]),
        "student6": ((True, 1.25, "light", "top", True, False), 1.25, False, 2, 0.7, True, ["picture", "text"]),
        "student12": ((True, 2, "dark", "bottom", True, True), 1.5, True, None, 1, False, ["text"]),
    },
}


def build() -> list[str]:
    """Returns who got help now; a server gets nothing."""
    if not practice():
        return []
    done = []
    for school, chosen in CHOSEN.items():
        people = {name: by_email(f"{name}@{school}.example") for name in chosen}
        if None in people.values():
            continue  # this school is not built yet
        if any(_has_row(me) for me in people.values()):
            continue  # done before
        for name, (cap, size, contrast, more, speech, simple, answer_by) in chosen.items():
            me = people[name]
            with db.school(me) as c:
                c.execute(f"insert into access.setting (school_id, person_id, {COLUMNS}) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                          (me.school_id, me.id, *cap, size, contrast, more, speech, simple, answer_by))
            done.append(f"{name}@{school}")
    return done


def _has_row(me) -> bool:
    with db.school(me) as c:
        return c.execute("select 1 from access.setting where person_id = %s", (me.id,)).fetchone() is not None
