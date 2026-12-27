"""Two invented schools to try things out: classes, people, a timetable, an approved lesson and one lesson that was given. Every name is made up.

Stand-ins for the header X-Stand-In: admin@haifa, principal@haifa, trustee@haifa, teacher@haifa, teacher2@haifa, parent@haifa, student1@haifa to student12@haifa,
the same with @bergen, and platform@uavatar.
"""
from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta

from psycopg.types.json import Jsonb

from . import db, events
from .people import Person, by_email
from .settings import REPO

SCHOOLS = {"haifa": ("Haifa Practice School", "IL", "he", "Asia/Jerusalem"), "bergen": ("Bergen Practice School", "NO", "en", "Europe/Oslo")}
STUDENTS = ["Noam Peretz", "Tamar Katz", "Yusuf Haddad", "Lina Khoury", "Ariel Mizrahi", "Maya Shalev", "Omar Nasser", "Rania Saad", "Eli Baruch", "Shira Dahan", "Adam Zoabi", "Nour Tannous"]
STAFF = [("admin", "Ruth Halevi", "school_admin", "office"), ("principal", "Samir Awad", "school_admin", "principal"), ("trustee", "Edna Tal", "guardian", "trustee"),
         ("teacher", "Dana Levi", "teacher", "class_in_charge"), ("teacher2", "Karim Mansour", "teacher", "")]
TOPICS = ["equations.balance", "equations.one_step", "equations.two_step"]


def there() -> bool:
    return by_email("platform@uavatar.example") is not None


def modules() -> list[str]:
    """At every start of the app, after build(), never in the tests: each module with a practice.py puts its own practice data in, once.
    Module 17 (home) goes first: it builds Cedar Hill, the school of the show, and the others have something for its people too."""
    import importlib

    done = []
    for found in sorted((REPO / "school" / "modules").glob("*/practice.py"), key=lambda f: (f.parent.name != "home", f.parent.name)):
        try:
            if importlib.import_module(f"school.modules.{found.parent.name}.practice").build():
                done.append(found.parent.name)
        except Exception as e:  # noqa: BLE001 - the practice data of one module never stops the app
            print(f"The practice data of module {found.parent.name} could not be loaded: {type(e).__name__}: {e}", flush=True)
    return done


def build() -> None:
    """Once. A second call changes nothing."""
    if there():
        return
    with db.pool().connection() as c:
        c.execute("insert into core.platform_person (shown_name, email) values ('Platform Practice', 'platform@uavatar.example')")
    for key, (name, country, language, zone) in SCHOOLS.items():
        with db.platform() as c:
            school = c.execute("insert into core.school (name, country, language, time_zone) values (%s, %s, %s, %s) returning id", (name, country, language, zone)).fetchone()["id"]
        with db.school_by_id(school) as c:
            _school(c, str(school), key)


def _person(c, school: str, kind: str, name: str, email: str, role: str, position: str = "") -> str:
    given, _, family = name.partition(" ")
    who = c.execute("insert into core.person (school_id, kind, given_name, family_name, shown_name, email) values (%s, %s, %s, %s, %s, %s) returning id",
                    (school, kind, given, family, given if kind == "student" else name, email)).fetchone()["id"]
    c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, %s, %s)", (who, school, role, position))
    return str(who)


def _school(c, school: str, key: str) -> None:
    one = lambda sql, *values: str(c.execute(f"{sql} returning id", values).fetchone()["id"])
    staff = {who: _person(c, school, "guardian" if role == "guardian" else "staff", name, f"{who}@{key}.example", role, position) for who, name, role, position in STAFF}
    students = [_person(c, school, "student", name, f"student{i}@{key}.example", "student") for i, name in enumerate(STUDENTS, 1)]
    parent = _person(c, school, "guardian", "Miriam Peretz", f"parent@{key}.example", "guardian")
    c.execute("insert into core.guardian_of (guardian_id, student_id, school_id) values (%s, %s, %s)", (parent, students[0], school))
    year = one("insert into core.year (school_id, name, starts_on, ends_on) values (%s, '2026-2027', '2026-09-01', '2027-06-30')", school)
    maths = one("insert into core.subject (school_id, code, name) values (%s, 'maths', 'Mathematics')", school)
    one("insert into core.subject (school_id, code, name) values (%s, 'science', 'Science')", school)
    classes = [one("insert into core.class (school_id, year_id, grade, name, in_charge) values (%s, %s, 8, %s, %s)", school, year, name, staff["teacher"]) for name in ("8A", "8B")]
    for i, student in enumerate(students):
        c.execute("insert into core.class_student (class_id, person_id, school_id, seat) values (%s, %s, %s, %s)", (classes[i // 8], student, school, f"{'ABCD'[i % 4]}{i % 8 // 4 + 1}"))
    for group, teacher in zip(classes, ("teacher", "teacher2")):
        c.execute("insert into core.teaches (class_id, subject_id, person_id, school_id) values (%s, %s, %s, %s)", (group, maths, staff[teacher], school))
        for weekday, starts in ((1, "09:00"), (3, "10:00")):
            one("insert into core.slot (school_id, class_id, subject_id, person_id, weekday, starts, minutes) values (%s, %s, %s, %s, %s, %s, 45)", school, group, maths, staff[teacher], weekday, starts)
    avatar = one("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Eitan', 'eitan')", school)
    device = one("insert into core.device (school_id, name) values (%s, 'Room 12')", school)
    body = json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8"))
    lesson = one("insert into core.lesson (school_id, subject_id, grade, language, title, body, state, approved_by, approved_at) values (%s, %s, 8, 'en', %s, %s, 'approved', %s, now())",
                 school, maths, body["title"], Jsonb(body), staff["teacher"])
    _given(c, Person(staff["teacher"], "", "Dana Levi", frozenset({"teacher"}), school), students[:8], classes[0], maths, avatar, lesson, device)


def _given(c, teacher: Person, students: list[str], group: str, subject: str, avatar: str, lesson: str, device: str) -> None:
    """One lesson of yesterday with its events, always the same ones: reports have something to count. 8 students, 3 topics, 6 questions."""
    chance, start = random.Random(8), datetime.now(UTC).replace(hour=7, minute=0, second=0, microsecond=0) - timedelta(days=1)
    session = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, avatar_id, lesson_id, device_id, state, planned_at, started_at, ended_at)
                               values (%s, %s, %s, %s, %s, %s, %s, 'ended', %s, %s, %s) returning id""",
                            (teacher.school_id, group, subject, teacher.id, avatar, lesson, device, start, start, start + timedelta(minutes=45))).fetchone()["id"])
    add = lambda kind, minute, person=None, **data: events.record(c, teacher, kind, session=session, device=device, person=person, data=data, at=(start + timedelta(minutes=minute)).isoformat())
    add("session.started", 0, mode="online")
    for student in students[:7]:  # one is absent
        add("student.joined", chance.randrange(3), student, way="qr")
    add("question.asked", 12, students[1], way="voice", text="What does three x mean?", answered="yes")
    for n in range(6):
        for i, student in enumerate(students[:7]):
            right = chance.random() < (0.9 - 0.12 * (n // 2) - 0.05 * i)
            add("answer.given", 15 + n * 4, student, question=f"practice-{n + 1}", topic=TOPICS[n // 2], right=right, points=int(right), of=1, way="picture")
    add("session.state", 45, **{"from": "running", "to": "ended", "by": "teacher"})
