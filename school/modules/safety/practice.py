"""Practice data of module 14: once in a practice database, never on a server. Every line of the log says that it is practice; all names are invented.

For each practice school and for UAvatar itself: a few lines as an office sees them after a week, some of them unusual (many wrong sign-ins, many refused calls, a changed
right, a changed knowledge set), and something that is over its time: a lesson of more than two years ago with its questions, and a parent who left long ago."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from school import db, events
from school.offers import ask
from school.people import Person, by_email
from school.settings import practice

LINES = (  # who, what, whom (an e-mail of the practice school or a text), detail
    ("admin", "people.signed_in", "admin", {"step": "factor"}),
    ("admin", "people.start_code_made", "student3", {"kind": "student"}),
    ("teacher", "people.signed_in", "teacher", {"step": "factor"}),
    ("teacher2", "people.sign_in_failed", "teacher2", {"step": "password", "address": "203.0.113.24"}),  # 203.0.113.x: addresses that exist only for examples (RFC 5737)
    ("student1", "people.signed_in", "student1", {"step": "password"}),
    ("parent", "language.chosen", "parent", {"language": "he"}),
    ("principal", "people.signed_in", "principal", {"step": "factor"}),
    ("admin", "masters.rights_changed", "teacher2", {"before": {"roles": ["teacher"]}, "after": {"roles": ["teacher", "school_admin"]}}),
    ("teacher", "report.read", "student1", {"kind": "student"}),
)
WRONG = 7  # wrong sign-ins of teacher2, one after the other
OWN = (  # UAvatar itself
    ("people.signed_in", "", {"step": "factor"}),
    ("knowledge.set_book_added", "", {"set": "Maths 8, Hebrew", "version": 2, "book": "Practice paper: equations"}),
    ("knowledge.attached", "eitan", {"set": "Maths 8, Hebrew", "version": 2}),
    ("licence.changed", "", {"school": "Haifa Practice School", "plan": "practice"}),
)


def build() -> list[str]:
    """Once for each: what has its practice lines already, or a server, gets nothing."""
    if not practice() or by_email("platform@uavatar.example") is None:
        return []
    done = []
    for key in ("haifa", "bergen", *ask("home.practice_schools", stand_in=[])):
        admin = by_email(f"admin@{key}.example")
        if admin and any([_school(key, admin), _asked(key, admin)]):
            done.append(key)
    if any([_uavatar(by_email("platform@uavatar.example")), _went_wrong()]):
        done.append("uavatar")
    return done


def _school(key: str, admin: Person) -> bool:
    now = datetime.now(UTC)
    with db.school(admin) as c:
        c.execute("select pg_advisory_xact_lock(hashtextextended('safety-practice', 0))")  # two services that start together
        if c.execute("select from core.audit where what = 'safety.practice_made' limit 1").fetchone() is not None:
            return False
        for who, what, whom, detail in LINES:
            me, target = by_email(f"{who}@{key}.example"), by_email(f"{whom}@{key}.example")
            for _ in range(WRONG if what == "people.sign_in_failed" else 1):
                events.audit(c, me, what, target.uid if target else whom, practice="yes", **detail)
        student = by_email(f"student2@{key}.example")
        for hours, call, n in ((20, "GET /reports/students/{student_id}", 14), (20, "GET /reports/classes/{class_id}", 6), (19, "GET /safety/log", 3), (24 * 380, "GET /reports/day", 12)):
            c.execute("""insert into safety.refused (school_id, person_id, hour, call, n, practice) values (%s, %s, date_trunc('hour', %s::timestamptz), %s, %s, true)""",
                      (admin.school_id, student.id, now - timedelta(hours=hours), call, n))
        _old_lesson(c, by_email(f"teacher@{key}.example"), now - timedelta(days=800))
        c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, since, left_on) values (%s, 'guardian', 'Alon', 'Practice', 'Alon', %s, %s)""",  # not a student: a student without a class does not come in again with the school's own Excel file
                  (admin.school_id, (now - timedelta(days=1100)).date(), (now - timedelta(days=500)).date()))
        events.audit(c, admin, "safety.practice_made", "", practice="yes")
    return True


def _asked(key: str, admin: Person) -> bool:
    """What parents asked for. The student who shall be deleted is a person of their own who left: whoever tries the second yes takes nobody else away."""
    with db.school(admin) as c:
        c.execute("select pg_advisory_xact_lock(hashtextextended('safety-practice', 0))")
        if c.execute("select from safety.request limit 1").fetchone() is not None:
            return False
        today = datetime.now(UTC).date()
        gone = c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, since, left_on) values (%s, 'student', 'Noa', 'Practice', 'Noa', %s, %s) returning id, uid""",
                         (admin.school_id, today - timedelta(days=200), today - timedelta(days=12))).fetchone()
        for who, kind, days in ((by_email(f"student5@{key}.example"), "copy", 6), (by_email(f"student9@{key}.example"), "correct", 11)):
            if who:
                c.execute("insert into safety.request (school_id, person_id, uid, kind, asked_on, by_name, practice) values (%s, %s, %s, %s, %s, %s, true)",
                          (admin.school_id, who.id, who.uid, kind, today - timedelta(days=days), admin.name))
        c.execute("""insert into safety.request (school_id, person_id, uid, kind, state, asked_on, by_name, agreed_by, agreed_at, practice)
                     values (%s, %s, %s, 'delete', 'agreed', %s, %s, %s, now(), true)""", (admin.school_id, gone["id"], gone["uid"], today - timedelta(days=9), admin.name, admin.name))
    return True


def _went_wrong() -> bool:
    now = datetime.now(UTC)
    with db.platform() as c:
        c.execute("select pg_advisory_xact_lock(hashtextextended('safety-practice', 0))")
        if c.execute("select from safety.incident limit 1").fetchone() is not None:
            return False
        c.execute("""insert into safety.incident (kind, words, found_at, by_name, stopped_at, practice) values ('seen', 'Practice: a report was open on the big screen after the lesson.', %s, 'Practice', %s, true)""",
                  (now - timedelta(days=2), now - timedelta(days=2, minutes=-12)))
        c.execute("""insert into safety.incident (kind, words, found_at, by_name, stopped_at, told_at, closed_at, lesson, practice) values ('lost', 'Practice: a laptop of the office was lost.', %s, 'Practice', %s, %s, %s,
                     'Practice: every laptop now locks by itself after five minutes.', true)""", (now - timedelta(days=40), now - timedelta(days=40, minutes=-8), now - timedelta(days=39), now - timedelta(days=36)))
    return True


def _old_lesson(c, teacher: Person, at: datetime) -> None:
    """A lesson of more than two years ago: over its time, so that the clean-up has something to show."""
    group = c.execute("select t.class_id, t.subject_id from core.teaches t join core.class k on k.id = t.class_id where t.person_id = %s order by k.name limit 1", (teacher.id,)).fetchone()
    if not group:
        return
    session = c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at, ended_at) values (%s, %s, %s, %s, 'ended', %s, %s, %s) returning id""",
                        (teacher.school_id, group["class_id"], group["subject_id"], teacher.id, at, at, at + timedelta(minutes=45))).fetchone()["id"]
    here = c.execute("select person_id from core.class_student where class_id = %s order by seat, person_id limit 6", (group["class_id"],)).fetchall()
    for i, r in enumerate(here):
        when = (at + timedelta(minutes=1 + i)).isoformat()
        events.record(c, teacher, "student.joined", session=str(session), person=str(r["person_id"]), at=when, data={"way": "qr"})
        c.execute("insert into classroom.participant (school_id, session_id, person_id, way, named, joined_at) values (%s, %s, %s, 'qr', true, %s)", (teacher.school_id, session, r["person_id"], when))
    for i, r in enumerate(here[:3]):
        c.execute("insert into classroom.question (school_id, session_id, person_id, way, text, state, answer, at) values (%s, %s, %s, 'text', 'A practice question', 'answered', '{}', %s)",
                  (teacher.school_id, session, r["person_id"], at + timedelta(minutes=10 + i)))


def _uavatar(me: Person) -> bool:
    now = datetime.now(UTC)
    with db.platform() as c:
        c.execute("select pg_advisory_xact_lock(hashtextextended('safety-practice', 0))")
        if c.execute("select from core.platform_audit where what = 'safety.practice_made' limit 1").fetchone() is not None:
            return False
        for what, target, detail in OWN:
            events.audit(c, me, what, target, practice="yes", **detail)
        # No invented refused calls here, as the schools have them: UAvatar has one practice person, the one who shows the app, and the log would name him.
        events.audit(c, me, "safety.practice_made", "", practice="yes")
    with db.door() as c:
        for i in range(34):  # somebody tries names from one address; the names are only a keyed hash, as always
            c.execute("insert into people.attempt (at, address, login, step, ok) values (%s, '203.0.113.7', %s, 'password', false)", (now - timedelta(hours=30, seconds=20 * i), f"practice-{i}"))
        for i in range(25):  # over their time
            c.execute("insert into people.attempt (at, address, login, step, ok) values (%s, '203.0.113.9', %s, 'password', %s)", (now - timedelta(days=120 + i), f"practice-old-{i}", i % 5 > 0))
        for i in range(6):
            c.execute("insert into people.session (token, person_id, factors, step, started, seen, ends, address) values (%s, %s, 2, 'in', %s, %s, %s, '203.0.113.9')",
                      (f"practice-old-{i}", me.id, *(now - timedelta(days=40 + i, hours=h) for h in (12, 2, 0))))
    return True
