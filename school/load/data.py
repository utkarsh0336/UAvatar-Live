"""The invented schools of a load run, in a database of its own that is thrown away: classes of 30, each with a teacher, an approved lesson and the practice questions.
Started as a program of its own with the login of the owner; the service and the invented people never have it."""
from __future__ import annotations

import json
import os
import sys

SIZE = 30  # students in a class
CLASSES = 12  # classes in one school
PASSWORD = "Seven quiet lamps 41"  # of people who do not exist, in a database that is deleted at the end


def longer(body: dict, minutes: float) -> dict:
    """The practice lesson again and again, until it is not over before the class is: it lasts about two minutes, and a clock that stands at its end says nothing."""
    once, times = body["steps"], int(minutes / 2) + 1
    return body | {"steps": [s | ({"id": f"{s['id']}r{n}"} if n else {}) for n in range(times) for s in once]}


def build(students: int, then: int = 0, minutes: float = 0) -> dict:
    """`then`: so many more, in classes of their own behind the others. {"classes": [{"class", "teacher", "lesson", "topics", "students": [login, ...]}, ...]}"""
    from psycopg.types.json import Jsonb

    from school import db, demo
    from school.modules.learning import bank
    from school.modules.licences import practice as licences
    from school.modules.people import guard
    from school.settings import REPO
    demo.build()
    if os.environ.get("LOAD_FULL_WORK"):  # for a run with the settings of a server: the password costs there four times as much work as on a PC
        guard.cost = lambda: guard.LIVE_COST
    kept, out = guard.hash_password(PASSWORD), []
    body = longer(json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8")), minutes)
    groups = [min(SIZE, many - n) for many in (students, then) for n in range(0, many, SIZE)]
    for nr in range(0, len(groups), CLASSES):
        name = f"Load Practice School {nr // CLASSES + 1}"
        with db.platform() as c:
            school = str(c.execute("insert into core.school (name, country, language, time_zone) values (%s, 'NO', 'en', 'Europe/Oslo') returning id", (name,)).fetchone()["id"])
        with db.school_by_id(school) as c:
            one = lambda sql, *values, c=c: str(c.execute(f"{sql} returning id", values).fetchone()["id"])
            year = one("insert into core.year (school_id, name, starts_on, ends_on) values (%s, 'Practice', current_date - 100, current_date + 200)", school)
            maths = one("insert into core.subject (school_id, code, name) values (%s, 'maths', 'Mathematics')", school)
            one("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Eitan', 'eitan')", school)
            first = ""
            for i, size in enumerate(groups[nr:nr + CLASSES]):
                n = nr + i
                teacher = one("insert into core.person (school_id, kind, given_name, family_name, shown_name, email) values (%s, 'staff', 'Teacher', %s, %s, %s)", school, str(n), f"Teacher {n}", f"teacher{n}@load.example")
                c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, 'teacher', 'class_in_charge')", (teacher, school))
                if not first:
                    first, topics = teacher, [str(t) for t in bank.seed(c, school, maths, teacher).values()]
                    lesson = one("""insert into core.lesson (school_id, subject_id, grade, language, title, body, state, approved_by, approved_at)
                                    values (%s, %s, 8, 'en', %s, %s, 'approved', %s, now())""", school, maths, body["title"], Jsonb(body), teacher)
                group = one("insert into core.class (school_id, year_id, grade, name, in_charge) values (%s, %s, 8, %s, %s)", school, year, f"8-{n}", teacher)
                c.execute("insert into core.teaches (class_id, subject_id, person_id, school_id) values (%s, %s, %s, %s)", (group, maths, teacher, school))
                logins = [f"s{n}-{k}@load.example" for k in range(size)]
                c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, email)
                             select %s, 'student', 'Student', x.n::text, 'Student ' || x.n, x.mail from unnest(%s::text[]) with ordinality x(mail, n)""", (school, logins))
                c.execute("""with p as (select id from core.person where email = any(%(mails)s)), r as (insert into core.role (person_id, school_id, role) select id, %(school)s, 'student' from p)
                             insert into core.class_student (class_id, person_id, school_id) select %(class)s, id, %(school)s from p""", {"mails": logins, "school": school, "class": group})
                out.append({"class": group, "teacher": f"teacher{n}@load.example", "lesson": lesson, "topics": topics, "students": logins})
        with db.pool().connection() as c:
            c.execute("insert into people.secret (school_id, person_id, password, password_at) select school_id, id, %s, now() from core.person where school_id = %s", (kept, school))
    licences.build()
    with db.pool().connection() as c:
        c.autocommit = True
        c.execute("analyze")
    return {"classes": out}


if __name__ == "__main__":
    print("\n" + json.dumps(build(int(sys.argv[1]), int((sys.argv[2:] or [0])[0]), float((sys.argv[3:] or [0])[0]))), flush=True)
