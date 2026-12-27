"""The reports themselves (PDF 8.2, tasks 6.2 and 6.4): a student, a class, a subject, the school, the totals for the trustee, and the report of the day.

Who sees what comes from `rights` and nowhere else: a student himself, a parent his own child, a teacher his classes, the school office and the principal the whole
school. The trustee sees totals only, and never a number behind fewer than ten students, so that nobody can work out one child.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

import psycopg

from school import rights
from school.people import Person
from school.problems import Refused
from school.settings import practice

from . import count
from .count import RULES, tally


def _name(row: dict) -> str:
    return f"{row['given_name']} {row['family_name']}".strip() or row["shown_name"]


def _students_of(c: psycopg.Connection, classes: list[str]) -> list[dict]:
    rows = c.execute("""select distinct p.id::text as id, p.uid, p.given_name, p.family_name, p.shown_name from core.class_student x join core.person p on p.id = x.person_id
                        where x.class_id = any(%s::uuid[]) and p.kind = 'student' and p.left_on is null""", (classes,)).fetchall()
    return sorted(({"id": r["id"], "uid": r["uid"], "name": _name(r)} for r in rows), key=lambda r: r["name"].casefold())


def _enrolled(c: psycopg.Connection, classes: list[str]) -> dict[str, int]:
    rows = c.execute("""select x.class_id::text as class, count(*) as n from core.class_student x join core.person p on p.id = x.person_id
                        where x.class_id = any(%s::uuid[]) and p.left_on is null group by 1""", (classes,)).fetchall()
    return {r["class"]: r["n"] for r in rows}


def is_trustee(me: Person) -> bool:
    return me.is_a("guardian") and "trustee" in me.positions


def mine(c: psycopg.Connection, me: Person) -> dict:
    """What this person may open: his own report, his children's, his classes and subjects, the school, the totals of the trustee, the levels of the day."""
    classes = sorted(rights.classes(c, me)) if me.is_a("teacher", "school_admin") else []
    groups = c.execute("""select k.id::text as id, k.name, k.grade, k.in_charge = %(me)s as in_charge, (select count(*) from core.class_student x where x.class_id = k.id) as students
                          from core.class k where k.id = any(%(ids)s::uuid[]) order by k.grade, k.name""", {"me": me.id, "ids": classes}).fetchall()
    subjects = c.execute("""select distinct j.id::text as id, j.name from core.subject j
                            where exists (select from core.teaches t where t.subject_id = j.id and t.class_id = any(%(ids)s::uuid[]))
                               or exists (select from core.session s where s.subject_id = j.id and s.class_id = any(%(ids)s::uuid[])) order by j.name""", {"ids": classes}).fetchall()
    students: list[dict] = []
    if me.is_a("student", "guardian") and not is_trustee(me):
        own = sorted(rights.students(c, me))
        students = [{"id": r["id"], "uid": r["uid"], "name": _name(r),
                     "classes": r["classes"] or ""} for r in c.execute("""select p.id::text as id, p.uid, p.given_name, p.family_name, p.shown_name,
                         (select string_agg(k.name, ', ' order by k.name) from core.class_student x join core.class k on k.id = x.class_id where x.person_id = p.id) as classes
                         from core.person p where p.id = any(%s::uuid[]) and p.kind = 'student' order by p.given_name""", (own,)).fetchall()]
    days = [*(["teacher"] if me.is_a("teacher") else []), *(["class"] if any(g["in_charge"] for g in groups) else []),
            *(["school"] if me.is_a("school_admin") else []), *(["trustee"] if me.is_a("school_admin") or is_trustee(me) else [])]
    return {"practice": practice(), "rules": RULES, "students": students, "classes": groups, "subjects": subjects,
            "school": me.is_a("school_admin"), "trustee": me.is_a("school_admin") or is_trustee(me), "days": days}


def student(c: psycopg.Connection, me: Person, student_id: str, since: date | None = None, until: date | None = None) -> dict:
    """One student (PDF 8.2 "individual student reports"): topics with their level, the lessons with their results, taking part, and the weeks."""
    rights.sees_student(c, me, student_id)
    row = c.execute("""select p.id::text as id, p.uid, p.given_name, p.family_name, p.shown_name from core.person p where p.id = %s and p.kind = 'student'""", (student_id,)).fetchone()
    if not row:
        raise Refused(404, "There is no such student.", code="no_student")
    classes = [r["id"] for r in c.execute("select class_id::text as id from core.class_student where person_id = %s", (student_id,)).fetchall()]
    names = c.execute("select string_agg(name, ', ' order by name) as n from core.class where id = any(%s::uuid[])", (classes,)).fetchone()["n"] or ""
    rows = count.answers(c, [student_id], since, until)
    found = count.held(c, classes, since, until)
    there = count.present(c, [s["id"] for s in found])
    did = count.doings(c, [student_id], since, until)[student_id]
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    by_subject: dict[str | None, list[dict]] = defaultdict(list)
    for r in rows:
        by_subject[r["subject"]].append(r)
    subjects = []
    for subject, found_rows in by_subject.items():
        topics = defaultdict(list)
        for r in found_rows:
            topics[r["topic"]].append(r)
        subjects.append({"id": subject, "name": subject_names.get(subject or "", ""), **tally(found_rows),
                         "topics": sorted(({"code": t, "name": count.named(t, topic_names), **tally(x), "level": count.level(x), "word": count.word(count.level(x))}
                                           for t, x in topics.items()), key=lambda t: t["name"])})
    by_session = defaultdict(list)
    for r in rows:
        by_session[r["session"]].append(r)
    lessons = [{"id": s["id"], "day": s["day"].isoformat(), "class": s["class_name"], "subject": s["subject_name"], "lesson": s["lesson"],
                "present": student_id in there.get(s["id"], ()), **tally(by_session.get(s["id"], []))} for s in found]
    present = sum(x["present"] for x in lessons)
    return {"practice": practice(), "rules": RULES, "student": {"id": row["id"], "uid": row["uid"], "name": _name(row), "classes": names},
            "totals": {**tally(rows), "held": len(found), "present": present, **did},
            "subjects": sorted(subjects, key=lambda s: s["name"]), "lessons": lessons[::-1], "weeks": count.weeks(rows)}


def klass(c: psycopg.Connection, me: Person, class_id: str, since: date | None = None, until: date | None = None) -> dict:
    """One class (PDF 8.2 "classroom performance reports"): its topics, goals reached, topics that need another explanation, every student by name, its lessons, the weeks."""
    rights.sees_class(c, me, class_id)
    info = c.execute("""select k.id::text as id, k.name, k.grade, coalesce(p.shown_name, '') as in_charge from core.class k left join core.person p on p.id = k.in_charge
                        where k.id = %s""", (class_id,)).fetchone()
    people = _students_of(c, [class_id])
    ids = [p["id"] for p in people]
    rows = [r for r in count.answers(c, ids, since, until) if r["class"] in (class_id, None)]
    found = count.held(c, [class_id], since, until)
    there = count.present(c, [s["id"] for s in found])
    did = count.doings(c, ids, since, until)
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    by_person = defaultdict(list)
    for r in rows:
        by_person[r["person"]].append(r)
    students = []
    for p in people:
        mine = by_person.get(p["id"], [])
        per_topic = defaultdict(list)
        for r in mine:
            per_topic[r["topic"]].append(r)
        words = [count.word(count.level(x)) for x in per_topic.values()]
        students.append({**p, **tally(mine), "present": sum(p["id"] in there.get(s["id"], ()) for s in found), "held": len(found), **did[p["id"]],
                         "sure": words.count("sure"), "more_practice": words.count("more_practice")})
    topics = count.topics_of_class(rows, topic_names, subject_names)
    enrolled = {class_id: len(people)}
    lessons = count.lessons(found, rows, there, enrolled)
    present = sum(x["present"] for x in lessons)
    return {"practice": practice(), "rules": RULES, "class": {**info, "students": len(people)},
            "totals": {**tally(rows), "held": len(found), "present": present, "expected": len(found) * len(people),
                       "hands": sum(did[i]["hands"] for i in ids), "questions": sum(did[i]["questions"] for i in ids), "homework": sum(did[i]["homework"] for i in ids)},
            "topics": topics, "students": students, "lessons": lessons[::-1], "weeks": count.weeks(rows)}


def subject(c: psycopg.Connection, me: Person, subject_id: str, since: date | None = None, until: date | None = None) -> dict:
    """One subject in the classes that this person sees (PDF 8.2 "subject-level analysis")."""
    row = c.execute("select id::text as id, name from core.subject where id = %s", (subject_id,)).fetchone()
    mine = sorted(rights.classes(c, me))
    classes = [r["id"] for r in c.execute("""select k.id::text as id from core.class k where k.id = any(%(mine)s::uuid[]) and
                                              (exists (select from core.teaches t where t.class_id = k.id and t.subject_id = %(s)s)
                                               or exists (select from core.session s where s.class_id = k.id and s.subject_id = %(s)s))""",
                                           {"mine": mine, "s": subject_id}).fetchall()] if row else []
    if not row or not classes:
        raise Refused(404, "There is no such subject.", code="no_subject")
    people = _students_of(c, classes)
    rows = [r for r in count.answers(c, [p["id"] for p in people], since, until) if r["subject"] == subject_id]
    found = [s for s in count.held(c, classes, since, until) if s["subject"] == subject_id]
    there = count.present(c, [s["id"] for s in found])
    enrolled = _enrolled(c, classes)
    names = {r["id"]: (r["name"], r["grade"]) for r in c.execute("select id::text as id, name, grade from core.class where id = any(%s::uuid[])", (classes,)).fetchall()}
    by_class = defaultdict(list)
    for r in rows:
        by_class[r["class"]].append(r)
    groups = []
    for k in sorted(classes, key=lambda k: (names[k][1], names[k][0])):
        lessons = [s for s in found if s["class"] == k]
        groups.append({"id": k, "name": names[k][0], "students": enrolled.get(k, 0), **tally(by_class.get(k, [])), "held": len(lessons),
                       "present": sum(len(there.get(s["id"], ())) for s in lessons), "expected": len(lessons) * enrolled.get(k, 0)})
    topic_names = count.topic_names(c, {subject_id})
    return {"practice": practice(), "rules": RULES, "subject": row, "totals": {**tally(rows), "held": len(found)},
            "classes": groups, "topics": count.topics_of_class(rows, topic_names, {subject_id: row["name"]}), "weeks": count.weeks(rows)}


def school(c: psycopg.Connection, me: Person, since: date | None = None, until: date | None = None) -> dict:
    """The whole school, for the office and the principal: each class and each subject, the topics, the weeks. No student by name here."""
    classes = sorted(rights.classes(c, me))
    info = c.execute("select name, language, time_zone from core.school where id = core.this_school()").fetchone()
    people = _students_of(c, classes)
    rows = count.answers(c, [p["id"] for p in people], since, until)
    found = count.held(c, classes, since, until)
    there = count.present(c, [s["id"] for s in found])
    enrolled = _enrolled(c, classes)
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    groups = []
    for k in c.execute("select id::text as id, name, grade from core.class where id = any(%s::uuid[]) order by grade, name", (classes,)).fetchall():
        mine = [r for r in rows if r["class"] == k["id"]]
        lessons = [s for s in found if s["class"] == k["id"]]
        topics = count.topics_of_class(mine, topic_names, subject_names)
        groups.append({**k, "students": enrolled.get(k["id"], 0), **tally(mine), "held": len(lessons), "present": sum(len(there.get(s["id"], ())) for s in lessons),
                       "expected": len(lessons) * enrolled.get(k["id"], 0), "explain_again": sum(t["explain_again"] for t in topics), "reached": sum(t["reached"] for t in topics)})
    by_subject = defaultdict(list)
    for r in rows:
        by_subject[r["subject"]].append(r)
    subjects = sorted(({"id": s, "name": subject_names.get(s or "", ""), **tally(x), "students": len({r["person"] for r in x})} for s, x in by_subject.items()), key=lambda s: s["name"])
    return {"practice": practice(), "rules": RULES, "school": info["name"], "totals": {**tally(rows), "students": len(people), "held": len(found),
            "present": sum(g["present"] for g in groups), "expected": sum(g["expected"] for g in groups)},
            "classes": groups, "subjects": subjects, "topics": count.topics_of_class(rows, topic_names, subject_names), "weeks": count.weeks(rows)}


def _small(n: int) -> bool:
    return n < count.SMALLEST_GROUP


def trustee(c: psycopg.Connection, me: Person, since: date | None = None, until: date | None = None) -> dict:
    """Totals only (task 6.4): the school, each class and each subject, each week, and the topics that need another explanation, but never a number
    behind fewer than ten students. No name, no id of a student, no mark of one child goes out of here."""
    if not (me.is_a("school_admin") or is_trustee(me)):
        raise Refused(403, "You do not have the right for this.", "Only the trustee and the school's administration see these totals.", code="no_right")
    info = c.execute("select name from core.school where id = core.this_school()").fetchone()
    classes = [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
    people = [p["id"] for p in _students_of(c, classes)]
    rows = count.answers(c, people, since, until)
    found = count.held(c, classes, since, until)
    there = count.present(c, [s["id"] for s in found])
    enrolled = _enrolled(c, classes)
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})

    def block(found_rows: list[dict], lessons: list[dict], students: int) -> dict:
        """A total, or only the word "fewer than ten" when fewer students stand behind it."""
        answered = len({r["person"] for r in found_rows})
        attended = {p for s in lessons for p in there.get(s["id"], ())}
        if _small(students) or _small(answered):
            return {"shown": False, "held": len(lessons)}
        t = tally(found_rows)
        expected = sum(enrolled.get(s["class"], 0) for s in lessons)
        present = sum(len(there.get(s["id"], ())) for s in lessons)
        return {"shown": True, **t, "held": len(lessons), "attendance": round(present / expected, 2) if expected and not _small(len(attended)) else None}

    groups = []
    for k in c.execute("select id::text as id, name, grade from core.class order by grade, name").fetchall():
        groups.append({"name": k["name"], "grade": k["grade"], "students": enrolled.get(k["id"], 0),
                       **block([r for r in rows if r["class"] == k["id"]], [s for s in found if s["class"] == k["id"]], enrolled.get(k["id"], 0))})
    by_subject = defaultdict(list)
    for r in rows:
        by_subject[r["subject"]].append(r)
    subjects = sorted(({"name": subject_names.get(s or "", ""), **block(x, [f for f in found if f["subject"] == s], len({r["person"] for r in x}))}
                       for s, x in by_subject.items()), key=lambda s: s["name"])
    weeks = [w for w in count.weeks(rows) if not _small(w["students"])]
    topics = [{"code": t["code"], "name": t["name"], "subject": t["subject"], "share": t["share"], "explain_again": t["explain_again"], "reached": t["reached"]}
              for t in count.topics_of_class(rows, topic_names, subject_names) if not _small(t["students"])]
    return {"practice": practice(), "rules": RULES, "school": info["name"], "totals": {"students": len(people), **block(rows, found, len(people))},
            "classes": groups, "subjects": subjects, "weeks": [{k: w[k] for k in ("week", "answers", "right", "wrong", "share")} for w in weeks], "topics": topics}


# The report of the day (UTemplates, task 6.4): the teacher, the class in charge, the principal, the trustee. Each level adds up the one below.
LEVELS = ("teacher", "class", "school", "trustee")


def today(c: psycopg.Connection) -> date:
    """The date at the school now."""
    return c.execute("select (now() at time zone %s)::date as d", (count.zone(c),)).fetchone()["d"]


def last_day(c: psycopg.Connection) -> date:
    """Today at the school; if no lesson took place today, the last day with a lesson."""
    zone = count.zone(c)
    row = c.execute("""select (now() at time zone %(z)s)::date as today,
                              (select max((started_at at time zone %(z)s)::date) from core.session where started_at is not null and (started_at at time zone %(z)s)::date <= (now() at time zone %(z)s)::date) as last""",
                    {"z": zone}).fetchone()
    return row["last"] or row["today"]


def may_see_day(c: psycopg.Connection, me: Person, level: str) -> list[str]:
    """The classes whose lessons this person sees on this level, or Refused."""
    if level == "teacher" and me.is_a("teacher"):
        return [r["id"] for r in c.execute("select distinct class_id::text as id from core.session where teacher_id = %s", (me.id,)).fetchall()]
    if level == "class" and me.is_a("teacher", "school_admin"):
        found = [r["id"] for r in c.execute("select id::text as id from core.class where in_charge = %s", (me.id,)).fetchall()]
        if found:
            return found
    if level == "school" and me.is_a("school_admin"):
        return [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
    if level == "trustee" and (me.is_a("school_admin") or is_trustee(me)):
        return [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
    raise Refused(403, "You do not have the right for this.", "Each person sees the report of the day of his own level.", code="no_right")


def day(c: psycopg.Connection, me: Person, on: date | None, level: str) -> dict:
    """One school day, counted from the events of that day at the school's own time. The teacher sees his lessons with the names of who was missing;
    the class in charge every lesson of his class; the principal each class; the trustee totals only."""
    classes = may_see_day(c, me, level)
    on = on or last_day(c)
    found = count.held(c, classes, on, on)
    if level == "teacher":
        found = [s for s in found if s["teacher"] == me.id]
    there = count.present(c, [s["id"] for s in found])
    enrolled = _enrolled(c, classes)
    people = _students_of(c, sorted({s["class"] for s in found}))
    rows = [r for r in count.answers(c, [p["id"] for p in people], on, on) if r["session"] in {s["id"] for s in found}]
    did = defaultdict(lambda: {"hands": 0, "questions": 0})
    for r in c.execute("""select session_id::text as session, kind, count(*) as n from core.event where kind in ('hand.raised', 'question.asked') and session_id = any(%s::uuid[])
                          group by 1, 2""", ([s["id"] for s in found],)).fetchall():
        did[r["session"]]["hands" if r["kind"] == "hand.raised" else "questions"] = r["n"]
    names = {p["id"]: p["name"] for p in people}
    by_class = defaultdict(list)
    for p in c.execute("select class_id::text as class, person_id::text as person from core.class_student where class_id = any(%s::uuid[])", (sorted({s["class"] for s in found}),)).fetchall():
        by_class[p["class"]].append(p["person"])
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    by_session = defaultdict(list)
    for r in rows:
        by_session[r["session"]].append(r)
    lessons = []
    for s in found:
        mine = by_session.get(s["id"], [])
        explain = [{"code": t["code"], "name": t["name"]} for t in count.topics_of_class(mine, topic_names, subject_names) if t["explain_again"]]
        lessons.append({"id": s["id"], "class_id": s["class"], "class": s["class_name"], "subject": s["subject_name"], "lesson": s["lesson"], "teacher": s["teacher_name"],
                        "teacher_id": s["teacher"], "starts": s["starts"], "minutes": _minutes(s), "enrolled": enrolled.get(s["class"], 0),
                        "present": len(there.get(s["id"], ())), **tally(mine), **did[s["id"]], "explain_again": explain,
                        "missing": sorted((names.get(p, "") for p in by_class[s["class"]] if p not in there.get(s["id"], ())), key=str.casefold)})

    def add(items: list[dict]) -> dict:
        right, wrong = sum(x["right"] for x in items), sum(x["wrong"] for x in items)
        return {"lessons": len(items), "enrolled": sum(x["enrolled"] for x in items), "present": sum(x["present"] for x in items), "answers": sum(x["answers"] for x in items),
                "right": right, "wrong": wrong, "waiting": sum(x["waiting"] for x in items), "share": round(right / (right + wrong), 2) if right + wrong else None,
                "hands": sum(x["hands"] for x in items), "questions": sum(x["questions"] for x in items)}

    groups = []
    for k in sorted({s["class"] for s in found}, key=lambda k: next(x["class"] for x in lessons if x["class_id"] == k)):
        mine = [x for x in lessons if x["class_id"] == k]
        groups.append({"id": k, "name": mine[0]["class"], **add(mine), "students": len({p for s in found if s["class"] == k for p in there.get(s["id"], ())}),
                       "explain_again": [{"code": c, "name": n} for c, n in sorted({(e["code"], e["name"]) for x in mine for e in x["explain_again"]})]})
    sent = _sent(c, me, on, level, lessons)
    out = {"practice": practice(), "rules": RULES, "day": on.isoformat(), "level": level, "levels": [x for x in LEVELS if _allowed(c, me, x)], "totals": add(lessons), "sent": sent}
    if level == "trustee":
        # totals only: no lesson, no teacher, no name; a class or the school only with ten students or more who were there
        students = len({p for s in found for p in there.get(s["id"], ())})
        shown = not _small(students)
        out["totals"] = {**(out["totals"] if shown else {"lessons": len(lessons)}), "shown": shown}
        out["classes"] = [{"name": g["name"], "shown": not _small(g["students"]), **({k: g[k] for k in ("lessons", "enrolled", "present", "answers", "right", "wrong", "waiting", "share")}
                                                                                     if not _small(g["students"]) else {"lessons": g["lessons"]})} for g in groups]
        return out
    out["classes"] = groups
    out["lessons"] = lessons if level != "school" else []
    if level == "school":
        for x in lessons:  # the principal sees the lessons without the names of the students
            x.pop("missing")
        out["lessons"] = lessons
    return out


def _allowed(c: psycopg.Connection, me: Person, level: str) -> bool:
    try:
        may_see_day(c, me, level)
        return True
    except Refused:
        return False


def _minutes(s: dict) -> int:
    return int((s["ended_at"] - s["started_at"]).total_seconds() // 60) if s["ended_at"] and s["started_at"] else 0


def _sent(c: psycopg.Connection, me: Person, on: date, level: str, lessons: list[dict]) -> dict:
    """Who has sent his report of this day one level up. The trustee sees only that and when the principal sent, never a note."""
    rows = c.execute("""select r.level, r.person_id::text as person, coalesce(p.shown_name, '') as name, r.note, r.at from reports.sent r left join core.person p on p.id = r.person_id
                        where r.day = %s order by r.at""", (on,)).fetchall()
    mine = next((r for r in rows if r["level"] == level and r["person"] == me.id), None)
    below = {"teacher": None, "class": "teacher", "school": "class", "trustee": "school"}[level]
    teachers = {x["teacher_id"] for x in lessons}
    if level == "class":
        rows_below = [r for r in rows if r["level"] == "teacher" and r["person"] in teachers]
    else:
        rows_below = [r for r in rows if r["level"] == below]
    show_notes = level in ("class", "school")
    return {"mine": {"at": mine["at"].isoformat(), "note": mine["note"]} if mine else None,
            "below": [{"name": r["name"], "at": r["at"].isoformat(), **({"note": r["note"]} if show_notes else {})} for r in rows_below],
            "waiting_for": sorted({x["teacher"] for x in lessons if x["teacher_id"] not in {r["person"] for r in rows if r["level"] == "teacher"}}) if level in ("class", "school") else []}
