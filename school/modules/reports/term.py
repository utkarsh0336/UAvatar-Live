"""A practice term: lessons of the past weeks for every class of a practice school, along its timetable, with who came, the answers, hands, questions and homework.

Practice only, and every name and answer in it is invented. The two small practice schools have one lesson with 42 answers; reports need more to count,
so the tests make a term with this, and a practice database gets one at its start (practice.py). Always the same for the same seed.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

import psycopg

from school import events
from school.people import Person

TOPICS = ["equations.balance", "equations.one_step", "equations.two_step"]
MARK = "term-"  # the questions of a practice term begin with this


def term(c: psycopg.Connection, school_id: str, weeks: int = 6, seed: int = 6, until: date | None = None) -> list[str]:
    """Lessons for each slot of the timetable in the `weeks` weeks before `until` (default: two days ago at the school). Returns the ids of the lessons."""
    chance = random.Random(seed)
    zone = c.execute("select time_zone from core.school where id = %s", (school_id,)).fetchone()["time_zone"]
    today = c.execute("select (now() at time zone %s)::date as d", (zone,)).fetchone()["d"]
    until = until or today - timedelta(days=2)
    first = until - timedelta(weeks=weeks)
    slots = c.execute("""select s.class_id::text as class, s.subject_id::text as subject, s.person_id::text as teacher, s.weekday, s.starts, s.minutes, p.shown_name
                         from core.slot s join core.person p on p.id = s.person_id order by s.weekday, s.starts""").fetchall()
    avatar = c.execute("select id::text as id from core.avatar order by name limit 1").fetchone()
    device = c.execute("select id::text as id from core.device order by name limit 1").fetchone()
    lesson = {r["subject"]: r["id"] for r in c.execute("select distinct on (subject_id) subject_id::text as subject, id::text as id from core.lesson where state = 'approved' order by subject_id, approved_at").fetchall()}
    students = {}
    for r in c.execute("select class_id::text as class, person_id::text as person from core.class_student order by seat, person_id").fetchall():
        students.setdefault(r["class"], []).append(r["person"])
    able = {p: chance.uniform(0.45, 0.9) for group in students.values() for p in group}  # how sure each invented student is at the start
    made = []
    day = first
    while day <= until:
        for slot in (s for s in slots if s["weekday"] == day.isoweekday()):
            made.append(_lesson(c, school_id, zone, day, slot, students.get(slot["class"], []), able, chance, (day - first).days / max(1, (until - first).days),
                                avatar and avatar["id"], device and device["id"], lesson.get(slot["subject"]), len(made)))
        if day.isoweekday() == 4:  # homework of the week of each class, handed in on Thursday evening; it names its class
            for klass, group in students.items():
                for p in group:
                    if chance.random() < 0.75:
                        teacher = Person(slots[0]["teacher"], "", "", frozenset({"teacher"}), school_id) if slots else None
                        if teacher:
                            at = c.execute("select (%s::date + time '18:00') at time zone %s as at", (day, zone)).fetchone()["at"]
                            events.record(c, teacher, "homework.done", person=p, data={"homework": f"{MARK}homework-{day.isoformat()}", "class": klass, "minutes": chance.randrange(10, 45)}, at=at.isoformat())
        day += timedelta(days=1)
    return made


def _lesson(c, school_id: str, zone: str, day: date, slot: dict, group: list[str], able: dict, chance: random.Random, progress: float,
            avatar: str | None, device: str | None, lesson: str | None, n: int) -> str:
    teacher = Person(slot["teacher"], "", slot["shown_name"], frozenset({"teacher"}), school_id)
    start = c.execute("select (%s::date + %s::time) at time zone %s as at", (day, slot["starts"], zone)).fetchone()["at"]
    session = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, avatar_id, lesson_id, device_id, state, planned_at, started_at, ended_at)
                               values (%s, %s, %s, %s, %s, %s, %s, 'ended', %s, %s, %s) returning id""",
                            (school_id, slot["class"], slot["subject"], slot["teacher"], avatar, lesson, device, start, start, start + timedelta(minutes=slot["minutes"]))).fetchone()["id"])
    add = lambda kind, minute, person=None, **data: events.record(c, teacher, kind, session=session, device=device, person=person, data=data,  # noqa: E731
                                                                   at=(start + timedelta(minutes=minute)).isoformat())
    add("session.started", 0, mode="online")
    there = [p for p in group if chance.random() < 0.92]
    for p in there:
        add("student.joined", chance.randrange(3), p, way=chance.choice(["qr", "code", "seat"]))
    topics = TOPICS[:2] if progress < 0.35 else TOPICS[1:] if progress < 0.7 else TOPICS
    for q in range(6):
        topic = topics[q % len(topics)]
        hard = {"equations.balance": -0.12, "equations.one_step": 0.0, "equations.two_step": 0.32}[topic]
        for p in there:
            right = chance.random() < min(0.97, able[p] + 0.25 * progress - hard)
            add("answer.given", 10 + q * 5, p, question=f"{MARK}{n}-{q + 1}", topic=topic, right=right, points=int(right), of=1, way=chance.choice(["picture", "text", "voice"]))
    for p in chance.sample(there, min(len(there), chance.randrange(1, 4))):
        add("hand.raised", chance.randrange(5, 40), p, seen_by="student", sure=1)
    for p in chance.sample(there, min(len(there), chance.randrange(0, 3))):
        add("question.asked", chance.randrange(5, 40), p, way=chance.choice(["voice", "text"]), text="Practice question", answered="yes")
    add("session.state", slot["minutes"], **{"from": "running", "to": "ended", "by": "teacher"})
    return session
