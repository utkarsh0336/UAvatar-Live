"""The third practice school, Cedar Hill: 8 classes, 160 students, 12 teachers, 160 parents, a timetable from Sunday to Thursday, and three weeks of lessons with
the AI teacher Eitan, with quizzes and marks. Every name is invented; it is practice and says so.

The service builds it by itself when it starts on a PC whose database does not have it yet (see api.py), once and in one transaction: it is there completely
or not at all. Haifa and Bergen of school/demo.py stay as they are, because all tests count on them. The tests build Cedar Hill only in a database of their own.

Stand-ins for the header X-Stand-In:
    admin@cedar (school office), principal@cedar, trustee@cedar
    teacher@cedar (Maths in 8A and 8B, in charge of 8A), teacher2@cedar to teacher12@cedar
    student1@cedar to student160@cedar (1 to 20 sit in 8A, 21 to 40 in 8B, ...)
    parent@cedar (of student1), parent2@cedar to parent160@cedar (of student2 to student160)
"""
from __future__ import annotations

import json
import random
from datetime import UTC, datetime, time, timedelta

from psycopg.types.json import Jsonb

from school import db, events
from school.people import by_email
from school.settings import REPO

KEY, NAME, COUNTRY, LANGUAGE, ZONE = "cedar", "Cedar Hill", "IL", "he", "Asia/Jerusalem"
CLASSES = ["8A", "8B", "7A", "7B", "9A", "9B", "10A", "10B"]  # 20 students each, in this order: student1 to student20 in 8A
PER_CLASS = 20
SUBJECTS = [("maths", "Mathematics"), ("science", "Science"), ("english", "English"), ("history", "History")]
TOPICS = {"maths": ["equations.balance", "equations.one_step", "equations.two_step", "fractions.compare"], "science": ["science.cells", "science.forces", "science.energy"],
          "english": ["english.past_tense", "english.reading", "english.vocabulary"], "history": ["history.sources", "history.timelines"]}
# Three teachers for each subject. Of each subject the first one teaches 8A and 8B, the second 7A, 7B and 9A, the third 9B, 10A and 10B.
TEACHERS = [("teacher", "Michal Avrahami", "maths"), ("teacher2", "Hani Shalabi", "maths"), ("teacher3", "Amir Gabay", "maths"),
            ("teacher4", "Ofer Levinson", "science"), ("teacher5", "Rasha Darwish", "science"), ("teacher6", "Salma Jaber", "science"),
            ("teacher7", "Daniel Sasson", "english"), ("teacher8", "Lea Rosenthal", "english"), ("teacher9", "Gil Amsalem", "english"),
            ("teacher10", "Wael Khatib", "history"), ("teacher11", "Tali Ezra", "history"), ("teacher12", "Rina Weiss", "history")]
IN_CHARGE = {"8A": "teacher", "8B": "teacher4", "7A": "teacher2", "7B": "teacher7", "9A": "teacher5", "9B": "teacher10", "10A": "teacher8", "10B": "teacher11"}
STAFF = [("admin", "Orly Hadad", "school_admin", "office"), ("principal", "Ziv Carmeli", "school_admin", "principal"), ("trustee", "Hagit Peleg", "guardian", "trustee")]
PERIODS = [("08:15", 45), ("09:10", 45), ("10:15", 45), ("11:10", 45)]
SCHOOL_DAYS = {6: 7, 0: 1, 1: 2, 2: 3, 3: 4}  # Python's weekday -> the weekday of core.slot (1 Monday, 7 Sunday): Sunday to Thursday
DAYS = 15  # three weeks of five school days

GIVEN = ["Noam", "Tamar", "Yonatan", "Shira", "Itai", "Maya", "Omer", "Yael", "Ido", "Lior", "Roni", "Eyal", "Hila", "Amit", "Gal", "Dvir", "Talia", "Ariel",
         "Neta", "Ahmad", "Lina", "Yousef", "Rana", "Karim", "Nour", "Samir", "Dalia", "Hadi", "Salma", "Majd", "Aya", "Fadi", "Reem", "Tareq", "Jana", "Elias",
         "Mira", "Adam", "Leen", "Daniel", "Sara", "David", "Hannah", "Ethan", "Emma", "Zoe", "Mateo", "Alma", "Uri", "Inbar", "Rami", "Yara", "Bashir", "Dana"]
FAMILY = ["Levi", "Mizrahi", "Peretz", "Biton", "Dahan", "Avraham", "Azulai", "Malka", "Ohana", "Shapiro", "Halabi", "Khoury", "Nassar", "Saleh", "Abboud",
          "Jabbour", "Hamdan", "Zidan", "Sabbagh", "Bishara", "Elkayam", "Golan", "Segal", "Kaplan", "Amar", "Vaknin", "Shalom", "Harel", "Sharabi", "Naim",
          "Toledano", "Marzouk", "Haddad", "Ben-Ari", "Rosen", "Danino", "Kassis", "Yamin", "Oren", "Shaked"]
ADULTS = ["Ronit", "Moshe", "Iris", "Avi", "Sigal", "Eli", "Michal", "Yossi", "Orna", "Hassan", "Maha", "Nabil", "Suha", "Walid", "Mona", "George", "Rula",
          "Anat", "Ilan", "Galit", "Khalil", "Hiba", "Boaz", "Limor"]
ASKED = {"maths": ["Why do we do the same on both sides?", "What does 3x mean?", "Can x be a negative number?", "How do I check my answer?"],
         "science": ["Why does a cell need a wall?", "Is gravity a force?", "Where does the energy go?"],
         "english": ["When do I use 'did'?", "What does 'brave' mean?", "Is 'went' the past of 'go'?"],
         "history": ["How do we know a source is true?", "Why is this date important?"]}


def there() -> bool:
    return by_email(f"principal@{KEY}.example") is not None


def build() -> dict | None:
    """Once. A second call, also from a second service at the same moment, changes nothing. Returns what was built, or None."""
    if there():
        return None
    with db.pool().connection() as c, c.transaction():
        c.execute("select pg_advisory_xact_lock(1717)")  # two services that start together: the second one waits and then finds the school
        c.execute("select set_config('role', 'school_door', true)")
        if c.execute("select 1 from core.person where lower(email) = %s", (f"principal@{KEY}.example",)).fetchone():
            return None
        c.execute("select set_config('role', 'school_platform', true)")
        school = str(c.execute("insert into core.school (name, country, language, time_zone) values (%s, %s, %s, %s) returning id", (NAME, COUNTRY, LANGUAGE, ZONE)).fetchone()["id"])
        c.execute("select set_config('role', 'school_app', true), set_config('app.school', %s, true)", (school,))
        made = _school(c, school)
        c.execute("insert into home.practice (school_id, key, made) values (%s, %s, %s)", (school, KEY, Jsonb(made)))
    # The tables were empty a moment ago. Until the database has counted them again (it does so by itself about once a minute), the first report of the school
    # could choose a way through 15,000 events that takes minutes: seen on a full laptop on 27 December 2026.
    with db.pool().connection() as c:
        c.execute("analyze")
    return made


def _school(c, school: str) -> dict:
    chance = random.Random(17)
    one = lambda sql, *values: str(c.execute(f"{sql} returning id", values).fetchone()["id"])

    def person(kind: str, name: str, email: str, role: str, position: str = "", shown: str = "") -> str:
        given, _, family = name.partition(" ")
        who = one("insert into core.person (school_id, kind, given_name, family_name, shown_name, email, language) values (%s, %s, %s, %s, %s, %s, 'he')",
                  school, kind, given, family, shown or name, email)
        c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, %s, %s)", (who, school, role, position))
        return who

    staff = {key: person("guardian" if role == "guardian" else "staff", name, f"{key}@{KEY}.example", role, position) for key, name, role, position in STAFF}
    teachers = {key: person("staff", name, f"{key}@{KEY}.example", "teacher", "class_in_charge" if key in IN_CHARGE.values() else "") for key, name, _ in TEACHERS}
    names = _names(chance)
    students = [person("student", name, f"student{i}@{KEY}.example", "student", shown=name.split(" ")[0]) for i, name in enumerate(names, 1)]
    for i, (student, name) in enumerate(zip(students, names), 1):
        parent = person("guardian", f"{chance.choice(ADULTS)} {name.split(' ', 1)[1]}", f"parent{'' if i == 1 else i}@{KEY}.example", "guardian")
        c.execute("insert into core.guardian_of (guardian_id, student_id, school_id) values (%s, %s, %s)", (parent, student, school))

    year = one("insert into core.year (school_id, name, starts_on, ends_on) values (%s, '2026-2027', '2026-09-01', '2027-06-30')", school)
    subjects = {code: one("insert into core.subject (school_id, code, name) values (%s, %s, %s)", school, code, name) for code, name in SUBJECTS}
    classes = {name: one("insert into core.class (school_id, year_id, grade, name, in_charge) values (%s, %s, %s, %s, %s)",
                         school, year, int(name[:-1]), name, teachers[IN_CHARGE[name]]) for name in CLASSES}
    sits: dict[str, list[str]] = {}
    for n, name in enumerate(CLASSES):
        sits[name] = students[n * PER_CLASS:(n + 1) * PER_CLASS]
        for i, student in enumerate(sits[name]):
            c.execute("insert into core.class_student (class_id, person_id, school_id, seat) values (%s, %s, %s, %s)", (classes[name], student, school, f"{'ABCDE'[i // 4]}{i % 4 + 1}"))
    teacher_of = {}
    for n, name in enumerate(CLASSES):
        for code, _ in SUBJECTS:
            three = [key for key, _, subject in TEACHERS if subject == code]
            teacher_of[name, code] = teachers[three[0 if n < 2 else 1 if n < 5 else 2]]
            c.execute("insert into core.teaches (class_id, subject_id, person_id, school_id) values (%s, %s, %s, %s)", (classes[name], subjects[code], teacher_of[name, code], school))
    timetable = {}  # (class, weekday, period) -> subject code
    for n, name in enumerate(CLASSES):
        for d, weekday in enumerate(SCHOOL_DAYS.values()):
            for p, (starts, minutes) in enumerate(PERIODS):
                code = SUBJECTS[(n + d + p) % len(SUBJECTS)][0]
                timetable[name, weekday, p] = code
                c.execute("insert into core.slot (school_id, class_id, subject_id, person_id, weekday, starts, minutes) values (%s, %s, %s, %s, %s, %s, %s)",
                          (school, classes[name], subjects[code], teacher_of[name, code], weekday, starts, minutes))

    avatar = one("insert into core.avatar (school_id, name, trainer_id, languages) values (%s, 'Eitan', 'eitan', '{en}')", school)
    seen = c.execute("select now() as now").fetchone()["now"]
    devices = {}
    for n, name in enumerate(CLASSES):
        last = seen - (timedelta(days=2, hours=3) if name == "9B" else timedelta(minutes=3 + n))  # one classroom computer has not been seen for two days
        devices[name] = one("insert into core.device (school_id, name, kind, last_seen) values (%s, %s, 'classroom', %s)", school, f"{101 + n} · {name}", last)

    body = json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8"))
    lessons = {}
    for topic, title, state in (("equations.balance", "Keeping an equation in balance", "approved"), ("equations.one_step", "Equations in one step", "approved"),
                                ("equations.two_step", "Find the value of x", "approved"), ("fractions.compare", "Comparing fractions", "checked")):
        approved = state == "approved"
        lessons[topic] = one("insert into core.lesson (school_id, subject_id, grade, language, title, body, state, approved_by, approved_at) values (%s, %s, 8, 'en', %s, %s, %s, %s, %s)",
                             school, subjects["maths"], title, Jsonb(body | {"title": title}), state, teachers["teacher"] if approved else None, seen if approved else None)

    today = c.execute("select (now() at time zone %s)::date as d, (now() at time zone %s) - (now() at time zone 'UTC') as shift", (ZONE, ZONE)).fetchone()
    shift = today["shift"]
    at = lambda day, clock: (datetime.combine(day, time.fromisoformat(clock)) - shift).replace(tzinfo=UTC)  # local time of the school -> UTC
    days, day = [], today["d"]
    while len(days) < DAYS:
        day -= timedelta(days=1)
        if day.weekday() in SCHOOL_DAYS:
            days.append(day)
    days.reverse()

    kinds = events.kinds()
    rows: list[tuple] = []

    def add(kind: str, when: datetime, person: str | None = None, session: str | None = None, device: str | None = None, **data) -> None:
        if missing := [f for f in kinds[kind]["fields"] if f not in data and not kinds[kind]["fields"][f].startswith("(")]:
            raise ValueError(f"{kind} needs {', '.join(missing)}")
        rows.append((school, when, kind, session, person, device, Jsonb(data)))

    skill = {s: chance.uniform(0.45, 0.93) for s in students}
    away = {students[6]: 0.55, students[45]: 0.6}  # two students who miss many lessons: the teacher and the parents should notice it
    hard = {topic: chance.uniform(-0.12, 0.08) for codes in TOPICS.values() for topic in codes}
    sessions = quizzes = 0
    for k, day in enumerate(days):
        weekday, week = SCHOOL_DAYS[day.weekday()], k // 5
        for n, name in enumerate(CLASSES):
            p = (k + n) % len(PERIODS)  # one lesson a day with the AI teacher, at another hour each day
            code = timetable[name, weekday, p]
            starts, minutes = PERIODS[p]
            begin = at(day, starts)
            topic = TOPICS[code][(k // 2 + n) % len(TOPICS[code])]
            lesson = lessons.get(topic) if code == "maths" and int(name[:-1]) == 8 and topic != "fractions.compare" else None
            session = one("""insert into core.session (school_id, class_id, subject_id, teacher_id, avatar_id, lesson_id, device_id, mode, state, planned_at, started_at, ended_at)
                             values (%s, %s, %s, %s, %s, %s, %s, %s, 'ended', %s, %s, %s)""", school, classes[name], subjects[code], teacher_of[name, code], avatar, lesson,
                          devices[name], "weak" if chance.random() < 0.05 else "online", begin, begin, begin + timedelta(minutes=minutes))
            sessions += 1
            add("session.started", begin, session=session, device=devices[name], mode="online")
            present = [s for s in sits[name] if chance.random() < away.get(s, 0.94)]
            for s in present:
                add("student.joined", begin + timedelta(minutes=chance.randrange(4)), s, session, devices[name], way=chance.choice(["qr", "qr", "code", "seat"]))
            for s in chance.sample(present, min(len(present), chance.randrange(1, 4))):
                add("hand.raised", begin + timedelta(minutes=chance.randrange(8, 30)), s, session, devices[name], seen_by="student", sure=1)
            for s in chance.sample(present, min(len(present), chance.randrange(0, 4))):
                add("question.asked", begin + timedelta(minutes=chance.randrange(8, 35)), s, session, devices[name], way=chance.choice(["voice", "voice", "text"]),
                    text=chance.choice(ASKED[code]), answered=chance.choice(["yes"] * 8 + ["not_sure", "passed_on"]))
            for q in range(4):
                for s in present:
                    right = chance.random() < min(0.97, max(0.05, skill[s] + hard[topic] + 0.04 * week))
                    add("answer.given", begin + timedelta(minutes=12 + 6 * q), s, session, devices[name], question=f"{code}-{name}-{k + 1}-{q + 1}", topic=topic, subject=code,
                        right=right, points=int(right), of=1, way=chance.choice(["voice", "text", "picture"]))
            add("session.state", begin + timedelta(minutes=minutes), session=session, device=devices[name], **{"from": "running", "to": "ended", "by": "teacher"})
        if weekday == 4:  # Thursday: a maths quiz on paper in every class, marked by the teacher. The last one of 8A still waits for the marks
            for n, name in enumerate(CLASSES):
                quizzes += 1
                last = k == max(i for i, d in enumerate(days) if d.weekday() == 3)
                for s in sits[name]:
                    if chance.random() > away.get(s, 0.96):
                        continue
                    for q in range(8):
                        topic = TOPICS["maths"][q % 4]
                        right = chance.random() < min(0.97, max(0.05, skill[s] + hard[topic] + 0.04 * week))
                        waits = last and name == "8A"
                        add("answer.given", at(day, "12:30") + timedelta(minutes=q), s, quiz=f"Maths quiz, week {week + 1}", question=f"quiz-{name}-{week + 1}-{q + 1}",
                            topic=topic, subject="maths", right=None if waits else right, points=None if waits else int(right), of=1, way="paper")
    c.cursor().executemany("insert into core.event (school_id, at, kind, session_id, person_id, device_id, data) values (%s, %s, %s, %s, %s, %s, %s)", rows)
    return {"classes": len(CLASSES), "students": len(students), "teachers": len(TEACHERS), "parents": len(students), "subjects": len(SUBJECTS),
            "sessions": sessions, "quizzes": quizzes, "events": len(rows), "days": [days[0].isoformat(), days[-1].isoformat()]}


def _names(chance: random.Random) -> list[str]:
    """160 different invented names, given name and family name."""
    found: list[str] = []
    while len(found) < len(CLASSES) * PER_CLASS:
        name = f"{chance.choice(GIVEN)} {chance.choice(FAMILY)}"
        if name not in found:
            found.append(name)
    return found

