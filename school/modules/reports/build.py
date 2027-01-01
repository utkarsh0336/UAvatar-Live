"""The reports themselves (tasks 6.2 and 6.4): a student, a class, a subject, the school, the totals for the trustee, and the report of the day.

Who sees what comes from `rights` and nowhere else: a student himself, a parent his own child, a teacher his classes, the school office and the principal the whole
school. Each report counts exactly what it names: a class report the lessons of that class and the quizzes its teachers gave it at home, a subject report
the same of that subject in the classes this person sees. Practice a student does for himself, without a class, stands only in his own report, named.
The trustee and the report of the day count lessons only. A student who left the school counts for the time he was there (count.belongs).

The trustee sees totals only, and no number of his, nor the difference of any two of them on any two pages or for any two times, stands for fewer than ten
students. That holds because every number he sees is a sum of whole blocks, and each block stands for at least ten students (or for none):
- only days that are over (a day still running would change under his eyes, one answer at a time), and only answers given in lessons;
- a day is kept as it was when a figure of it was first asked for (reports.trustee_day): a late mark, a late answer from a classroom box, a student
  who joins or leaves a class later counts for the principal and the teacher, never again for the trustee, so the same figure read twice is the same;
- a block is one lesson with at least ten students there and at least ten who answered (or none);
- the smaller lessons of a day are put together into one block of that day; if that block is still under ten, the next smallest lesson joins it;
  if all lessons of a day together are still under ten, the day is left out;
- a class, a subject: the sum of its own whole-lesson blocks; the school, a week: the sum of all blocks of its days;
- a topic: the sum of its groups of one day that at least ten students answered;
- the kept day holds counts only, no id of an answer, a lesson or a student and no mark of one: the school cannot link a row back to a child either.
So a period's total minus another period's, the school minus its classes, or the day minus one class, is again a sum of blocks.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

import psycopg
from psycopg.types.json import Jsonb

from school import events, rights
from school.offers import ask
from school.people import Person
from school.problems import Refused
from school.settings import practice

from . import count
from .count import RULES, tally


def _name(row: dict) -> str:
    return f"{row['given_name']} {row['family_name']}".strip() or row["shown_name"]


def _people(members: list[dict], since: date | None = None) -> list[dict]:
    """Each student once, by name: who belongs to these classes now, and who left the school during or after the period."""
    seen: dict[str, dict] = {}
    for m in members:
        if m["left_on"] is None or since is None or m["left_on"] > since:
            seen[m["person"]] = {"id": m["person"], "uid": m["uid"], "name": _name(m), "left_on": m["left_on"].isoformat() if m["left_on"] else None}
    return sorted(seen.values(), key=lambda p: p["name"].casefold())


def _now_in(members: list[dict], klass: str | None = None) -> int:
    """How many students sit in the class (or in all these classes) now."""
    return len({m["person"] for m in members if m["left_on"] is None and klass in (None, m["class"])})


def stamp(c: psycopg.Connection, since: date | None, until: date | None) -> dict:
    """What a print and a file say about themselves: the time zone of the school, when it was made (also at the school's clock), and the period."""
    zone = count.zone(c)
    row = c.execute("""select now() as at, to_char(now() at time zone %(z)s, 'YYYY-MM-DD HH24:MI') as local,
                              (extract(epoch from (now() at time zone %(z)s) - (now() at time zone 'UTC')) / 60)::int as gap""", {"z": zone}).fetchone()
    gap = row["gap"]  # minutes ahead of UTC, from the database: no time zone files needed on this computer
    offset = f"UTC{'+' if gap >= 0 else '-'}{abs(gap) // 60}" + (f":{abs(gap) % 60:02d}" if gap % 60 else "")
    return {"zone": zone, "offset": offset, "made": row["at"].isoformat(), "made_local": row["local"], "since": since.isoformat() if since else None, "until": until.isoformat() if until else None}


def looked(c: psycopg.Connection, me: Person, target: str, kind: str) -> None:
    """Who looked at what belongs to students goes into the log (point of the data protection page), once in ten minutes for the same page."""
    if not c.execute("""select 1 from core.audit where person_id = %s and what = 'report.read' and target = %s and detail->>'kind' = %s and at > clock_timestamp() - interval '10 minutes' limit 1""",
                     (me.id, target, kind)).fetchone():
        events.audit(c, me, "report.read", target, kind=kind)


def is_trustee(me: Person) -> bool:
    return me.is_a("guardian") and "trustee" in me.positions


def mine(c: psycopg.Connection, me: Person) -> dict:
    """What this person may open: his own report, his children's, his classes and subjects, the school, the totals of the trustee, the levels of the day."""
    classes = sorted(rights.classes(c, me)) if me.is_a("teacher", "school_admin") else []
    groups = c.execute("""select k.id::text as id, k.name, k.grade, k.in_charge = %(me)s as in_charge,
                                 (select count(*) from core.class_student x join core.person p on p.id = x.person_id where x.class_id = k.id and p.left_on is null) as students
                          from core.class k where k.id = any(%(ids)s::uuid[]) order by k.grade, k.name""", {"me": me.id, "ids": classes}).fetchall()
    subjects = c.execute("""select distinct j.id::text as id, j.name from core.subject j
                            where exists (select from core.teaches t where t.subject_id = j.id and t.class_id = any(%(ids)s::uuid[]))
                               or exists (select from core.session s where s.subject_id = j.id and s.class_id = any(%(ids)s::uuid[])) order by j.name""", {"ids": classes}).fetchall()
    subjects = [{**j, "name": count.subject_name(j["name"])} for j in subjects]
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
    """One student: his topics with their level, the lessons of his classes with his results, taking part, homework, and the weeks."""
    rights.sees_student(c, me, student_id)
    if me.is_a("guardian") and not ask("safety.may", c, "parents", stand_in=True):
        raise Refused(403, "Your school does not show this page to parents.", "Ask the teacher of your child.", code="school_off")
    row = c.execute("""select p.id::text as id, p.uid, p.given_name, p.family_name, p.shown_name, p.left_on from core.person p where p.id = %s and p.kind = 'student'""",
                    (student_id,)).fetchone()
    if not row:
        raise Refused(404, "There is no such student.", code="no_student")
    classes = [r["id"] for r in c.execute("select class_id::text as id from core.class_student where person_id = %s", (student_id,)).fetchall()]
    names = c.execute("select string_agg(name, ', ' order by name) as n from core.class where id = any(%s::uuid[])", (classes,)).fetchone()["n"] or ""
    rows = count.answers(c, [student_id], since, until)
    found = [s for s in count.held(c, classes, since, until) if count.belongs(row, s["day"])]
    there = count.present(c, [s["id"] for s in found])
    did = count.doings(c, [student_id], since, until)[student_id]
    if not did["homework"] and not count.homework_given(c, classes, since, until):
        did["homework"] = None  # nothing was given: no number
    given = ask("learning.homework", c, [student_id], since, until, stand_in={}).get(student_id)  # of the quizzes at home: "3 of 4 done"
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
    own = tally([r for r in rows if r["class"] is None])  # practice he does for himself: only here, and named
    return {"practice": practice(), "rules": RULES, "period": stamp(c, since, until), "home": count.at_home(rows), "own": own,
            "student": {"id": row["id"], "uid": row["uid"], "name": _name(row), "classes": names, "left_on": row["left_on"].isoformat() if row["left_on"] else None},
            "totals": {**tally(rows), "held": len(found), "present": present, **did, "homework_given": given["given"] if given else None, "homework_done": given["done"] if given else None},
            "subjects": sorted(subjects, key=lambda s: s["name"]), "lessons": lessons[::-1], "weeks": count.weeks(rows)}


def klass(c: psycopg.Connection, me: Person, class_id: str, since: date | None = None, until: date | None = None) -> dict:
    """One class, counted from its own lessons only: its topics, goals reached, topics that need another explanation, every student by name, its lessons, the weeks."""
    rights.sees_class(c, me, class_id)
    info = c.execute("""select k.id::text as id, k.name, k.grade, coalesce(p.shown_name, '') as in_charge from core.class k left join core.person p on p.id = k.in_charge
                        where k.id = %s""", (class_id,)).fetchone()
    members = count.members(c, [class_id])
    people = _people(members, since)
    ids = [p["id"] for p in people]
    found = count.held(c, [class_id], since, until)
    rows = [r for r in count.answers(c, ids, since, until) if r["class"] == class_id]
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    did = count.doings(c, ids, since, until, classes=[class_id])
    homework = sum(did[i]["homework"] for i in ids) if count.homework_given(c, [class_id], since, until) else None  # nothing was given: no number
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
        students.append({**p, **tally(mine), "present": sum(p["id"] in seats[s["id"]][1] for s in found), "held": sum(p["id"] in seats[s["id"]][0] for s in found),
                         **did[p["id"]], "sure": words.count("sure"), "more_practice": words.count("more_practice")})
    lessons = count.lessons(found, rows, seats)
    return {"practice": practice(), "rules": RULES, "period": stamp(c, since, until), "class": {**info, "students": _now_in(members)}, "home": count.at_home(rows),
            "totals": {**tally(rows), "held": len(found), "present": sum(x["present"] for x in lessons), "expected": sum(x["enrolled"] for x in lessons),
                       "hands": sum(did[i]["hands"] for i in ids), "questions": sum(did[i]["questions"] for i in ids), "homework": homework},
            "topics": count.topics_of_class(rows, topic_names, subject_names), "students": students, "lessons": lessons[::-1], "weeks": count.weeks(rows)}


def subject(c: psycopg.Connection, me: Person, subject_id: str, since: date | None = None, until: date | None = None) -> dict:
    """One subject, counted from its lessons in the classes that this person sees, and from nothing else."""
    row = c.execute("select id::text as id, name from core.subject where id = %s", (subject_id,)).fetchone()
    mine = sorted(rights.classes(c, me))
    classes = [r["id"] for r in c.execute("""select k.id::text as id from core.class k where k.id = any(%(mine)s::uuid[]) and
                                              (exists (select from core.teaches t where t.class_id = k.id and t.subject_id = %(s)s)
                                               or exists (select from core.session s where s.class_id = k.id and s.subject_id = %(s)s))""",
                                           {"mine": mine, "s": subject_id}).fetchall()] if row else []
    if not row or not classes:
        raise Refused(404, "There is no such subject.", code="no_subject")
    members = count.members(c, classes)
    rows = [r for r in count.answers(c, [p["id"] for p in _people(members, since)], since, until) if r["subject"] == subject_id and r["class"] in classes]
    found = [s for s in count.held(c, classes, since, until) if s["subject"] == subject_id]
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    names = {r["id"]: (r["name"], r["grade"]) for r in c.execute("select id::text as id, name, grade from core.class where id = any(%s::uuid[])", (classes,)).fetchall()}
    by_class = defaultdict(list)
    for r in rows:
        by_class[r["class"]].append(r)
    groups = []
    for k in sorted(classes, key=lambda k: (names[k][1], names[k][0])):
        lessons = [s for s in found if s["class"] == k]
        groups.append({"id": k, "name": names[k][0], "students": _now_in(members, k), **tally(by_class.get(k, [])), "held": len(lessons),
                       "present": sum(len(seats[s["id"]][1]) for s in lessons), "expected": sum(len(seats[s["id"]][0]) for s in lessons)})
    topic_names = count.topic_names(c, {subject_id})
    row = {**row, "name": count.subject_name(row["name"])}
    return {"practice": practice(), "rules": RULES, "period": stamp(c, since, until), "subject": row, "totals": {**tally(rows), "held": len(found)},
            "classes": groups, "topics": count.topics_of_class(rows, topic_names, {subject_id: row["name"]}), "weeks": count.weeks(rows)}


def school(c: psycopg.Connection, me: Person, since: date | None = None, until: date | None = None) -> dict:
    """The whole school, for the office and the principal: each class and each subject, the topics, the weeks. No student by name here."""
    classes = sorted(rights.classes(c, me))
    info = c.execute("select name, language, time_zone from core.school where id = core.this_school()").fetchone()
    members = count.members(c, classes)
    rows = [r for r in count.answers(c, [p["id"] for p in _people(members, since)], since, until) if r["class"] in classes]
    found = count.held(c, classes, since, until)
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    groups = []
    for k in c.execute("select id::text as id, name, grade from core.class where id = any(%s::uuid[]) order by grade, name", (classes,)).fetchall():
        mine = [r for r in rows if r["class"] == k["id"]]
        lessons = [s for s in found if s["class"] == k["id"]]
        topics = count.topics_of_class(mine, topic_names, subject_names)
        groups.append({**k, "students": _now_in(members, k["id"]), **tally(mine), "held": len(lessons), "present": sum(len(seats[s["id"]][1]) for s in lessons),
                       "expected": sum(len(seats[s["id"]][0]) for s in lessons), "explain_again": sum(t["explain_again"] for t in topics), "reached": sum(t["reached"] for t in topics)})
    by_subject = defaultdict(list)
    for r in rows:
        by_subject[r["subject"]].append(r)
    subjects = sorted(({"id": s, "name": subject_names.get(s or "", ""), **tally(x), "students": len({r["person"] for r in x})} for s, x in by_subject.items()), key=lambda s: s["name"])
    return {"practice": practice(), "rules": RULES, "period": stamp(c, since, until), "school": info["name"],
            "totals": {**tally(rows), "students": _now_in(members), "held": len(found), "present": sum(g["present"] for g in groups), "expected": sum(g["expected"] for g in groups)},
            "classes": groups, "subjects": subjects, "topics": count.topics_of_class(rows, topic_names, subject_names), "weeks": count.weeks(rows)}


# The trustee: totals of whole blocks, each of at least ten students (see the top of this file).

def _enough(group: set[str]) -> bool:
    return not group or len(group) >= count.SMALLEST_GROUP


def last_ended(c: psycopg.Connection) -> date:
    """The last day at the school that is over: yesterday."""
    return today(c) - timedelta(days=1)


def kept_days(c: psycopg.Connection, since: date | None, until: date | None) -> list[dict]:
    """The ended days of this period as the trustee may count them, oldest first: {"day", "lessons", "topics"}, counts only (see _keep).
    A day whose lessons together stand for fewer than ten students counts nothing. Each day comes as it was kept the first time (see the top of this file)."""
    until = min(until, last_ended(c)) if until else last_ended(c)
    if since and since > until:
        return []
    window = {"since": since, "until": until}
    read = "select day, lessons, topics from reports.trustee_day where (%(since)s::date is null or day >= %(since)s::date) and day <= %(until)s::date"
    kept = {r["day"]: r for r in c.execute(read, window).fetchall()}
    classes = [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
    new = [s for s in count.held(c, classes, since, until) if s["day"] not in kept]
    if new:
        for day, items in _count_days(c, classes, new).items():
            lessons, topics = _keep(items)
            c.execute("""insert into reports.trustee_day (school_id, day, lessons, topics) values (core.this_school(), %s, %s, %s)
                         on conflict (school_id, day) do nothing""", (day, Jsonb(lessons), Jsonb(topics)))
        kept = {r["day"]: r for r in c.execute(read, window).fetchall()}  # another request may have kept the same day first: its version counts
    return [{"day": day, "lessons": [{**x, "day": day} for x in kept[day]["lessons"]], "topics": kept[day]["topics"]} for day in sorted(kept)]


def blocks(c: psycopg.Connection, since: date | None, until: date | None) -> list[dict]:
    """The lessons of ended days as the trustee may count them. Each has "alone": a block of its own (True), or part of the block of its day (False)."""
    return [x for d in kept_days(c, since, until) for x in d["lessons"]]


def _count_days(c: psycopg.Connection, classes: list[str], found: list[dict]) -> dict[date, list[dict]]:
    """The blocks of these lessons, day by day, from what is recorded now; a day under ten students gets an empty list."""
    members = count.members(c, classes)
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    ids = {s["id"] for s in found}
    by_session = defaultdict(list)
    for r in count.answers(c, sorted({m["person"] for m in members}), min(s["day"] for s in found)):
        if r["session"] in ids:
            by_session[r["session"]].append(r)
    by_day = defaultdict(list)
    for s in found:
        mine = by_session.get(s["id"], [])
        by_day[s["day"]].append({**s, "places": len(seats[s["id"]][0]), "there": seats[s["id"]][1], "answered": {r["person"] for r in mine}, "rows": mine})
    out = {}
    for day, items in sorted(by_day.items()):
        alone = sorted((x for x in items if _enough(x["there"]) and _enough(x["answered"])), key=lambda x: (len(x["there"] | x["answered"]), x["id"]))
        together = [x for x in items if not (_enough(x["there"]) and _enough(x["answered"]))]
        while together and not (_enough(set().union(*(x["there"] for x in together))) and _enough(set().union(*(x["answered"] for x in together)))):
            if not alone:
                break
            together.append(alone.pop(0))
        if together and not (_enough(set().union(*(x["there"] for x in together))) and _enough(set().union(*(x["answered"] for x in together)))):
            out[day] = []  # all lessons of this day together are still under ten students: the day counts nothing
            continue
        for x in alone:
            x["alone"] = True
        for x in together:
            x["alone"] = False
        out[day] = alone + together
    return out


def _keep(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """What the trustee's numbers need of one day, and no more: counts per lesson, and per topic its answers and how many students answered it that day.
    No id of an answer, a lesson or a student, and no mark of one: no row can be joined to a child or an event (review of module 6)."""
    lessons = [{"class": x["class"], "subject": x["subject"], "alone": x["alone"], "places": x["places"], "present": len(x["there"]),
                **{k: v for k, v in tally(x["rows"]).items() if k in ("answers", "right", "wrong")}} for x in items]
    by = defaultdict(list)
    for r in (r for x in items for r in x["rows"]):
        by[(r["subject"], r["topic"])].append(r)
    topics = [{"subject": subject, "topic": topic, "students": len({r["person"] for r in rows}), **{k: v for k, v in tally(rows).items() if k in ("answers", "right", "wrong")}}
              for (subject, topic), rows in sorted(by.items(), key=lambda kv: (kv[0][0] or "", kv[0][1]))]
    return lessons, topics


def _share(right: int, wrong: int) -> float | None:
    return round(right / (right + wrong), 2) if right + wrong else None


def _block(items: list[dict]) -> dict:
    """The numbers of some whole blocks, or only "not shown" without one."""
    if not items:
        return {"shown": False}
    right, wrong = sum(x["right"] for x in items), sum(x["wrong"] for x in items)
    present, places = sum(x["present"] for x in items), sum(x["places"] for x in items)
    return {"shown": True, "counted": len(items), "answers": sum(x["answers"] for x in items), "right": right, "wrong": wrong, "share": _share(right, wrong),
            "present": present, "expected": places, "attendance": round(present / places, 2) if places else None}


def _weeks(lessons: list[dict]) -> list[dict]:
    """Answers and right ones for each week (from Monday) of these blocks, oldest first."""
    by = defaultdict(list)
    for x in lessons:
        by[count.week(x["day"])].append(x)
    out = []
    for w in sorted(by):
        right, wrong, answers = sum(x["right"] for x in by[w]), sum(x["wrong"] for x in by[w]), sum(x["answers"] for x in by[w])
        if answers:
            out.append({"week": w.isoformat(), "answers": answers, "right": right, "wrong": wrong, "share": _share(right, wrong)})
    return out


def _topics(days: list[dict], topic_names: dict[str, str], subject_names: dict[str, str]) -> list[dict]:
    """The topics of these days: a topic of a day counts only when at least ten students answered it that day, so that each topic is a sum of groups of ten."""
    by: dict[tuple, dict] = defaultdict(lambda: {"right": 0, "wrong": 0})
    for d in days:
        for t in d["topics"]:
            if t["students"] >= count.SMALLEST_GROUP:
                by[(t["subject"], t["topic"])]["right"] += t["right"]
                by[(t["subject"], t["topic"])]["wrong"] += t["wrong"]
    out = []
    for (subject, topic), t in by.items():
        share, enough = _share(t["right"], t["wrong"]), t["right"] + t["wrong"] >= count.TOO_FEW
        out.append({"code": topic, "name": count.named(topic, topic_names), "subject": subject_names.get(subject or "", ""), "share": share,
                    "explain_again": enough and share < count.EXPLAIN, "reached": enough and share >= count.REACHED})
    return sorted(out, key=lambda x: (x["subject"], x["name"]))


def trustee(c: psycopg.Connection, me: Person, since: date | None = None, until: date | None = None) -> dict:
    """Totals only (task 6.4): the school, each class and each subject, each week, and the topics that need another explanation. No name, no id of a
    student, no mark of one child, and no number behind fewer than ten students goes out of here, also not as the difference of two numbers."""
    if not (me.is_a("school_admin") or is_trustee(me)):
        raise Refused(403, "You do not have the right for this.", "Only the trustee and the school's administration see these totals.", code="no_right")
    until = min(until, last_ended(c)) if until else last_ended(c)
    info = c.execute("select name from core.school where id = core.this_school()").fetchone()
    classes = c.execute("select id::text as id, name, grade from core.class order by grade, name").fetchall()
    members = count.members(c, [k["id"] for k in classes])
    days = kept_days(c, since, until)
    counted = [x for d in days for x in d["lessons"]]
    held = count.held(c, [k["id"] for k in classes], since, until) if not since or since <= until else []
    groups = [{"name": k["name"], "grade": k["grade"], "students": _now_in(members, k["id"]), "held": sum(s["class"] == k["id"] for s in held),
               **_block([x for x in counted if x["class"] == k["id"] and x["alone"]])} for k in classes]
    subject_names = count.subjects(c)
    subjects = sorted(({"name": subject_names.get(j, ""), "held": sum(s["subject"] == j for s in held), **_block([x for x in counted if x["subject"] == j and x["alone"]])}
                       for j in sorted({s["subject"] for s in held})), key=lambda s: s["name"])
    topics = _topics(days, count.topic_names(c, {t["subject"] for d in days for t in d["topics"]}), subject_names)
    return {"practice": practice(), "rules": RULES, "period": stamp(c, since, until), "school": info["name"],
            "totals": {"students": _now_in(members), "held": len(held), **_block(counted)}, "classes": groups, "subjects": subjects, "weeks": _weeks(counted), "topics": topics}


def trustee_classes(c: psycopg.Connection, since: date | None, until: date | None = None) -> dict[str, dict]:
    """The offer reports.trustee_classes, for the trustee's start page (module 17): for each class the lessons held on the ended days of this period, and the
    counts of those of them that are a block of their own, as the days were kept the first time. A late mark or answer never changes them."""
    until = min(until, last_ended(c)) if until else last_ended(c)
    classes = [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
    out = {k: {"lessons": 0, "present": 0, "expected": 0, "answers": 0, "right": 0, "wrong": 0} for k in classes}
    if since and since > until:
        return out
    for s in count.held(c, classes, since, until):
        out[s["class"]]["lessons"] += 1
    for x in blocks(c, since, until):
        if x["alone"] and x["class"] in out:
            mine = out[x["class"]]
            mine["present"], mine["expected"] = mine["present"] + x["present"], mine["expected"] + x["places"]
            for k in ("answers", "right", "wrong"):
                mine[k] += x[k]
    return out


# The report of the day (UTemplates, task 6.4): the teacher, the class in charge, the principal, the trustee. Each level adds up the one below.
LEVELS = ("teacher", "class", "school", "trustee")


def today(c: psycopg.Connection) -> date:
    """The date at the school now."""
    return c.execute("select (now() at time zone %s)::date as d", (count.zone(c),)).fetchone()["d"]


def latest(c: psycopg.Connection, level: str) -> date:
    """The last day this level may open: today, for the trustee yesterday (a day that is over)."""
    return last_ended(c) if level == "trustee" else today(c)


def last_day(c: psycopg.Connection, me: Person, level: str, classes: list[str]) -> date:
    """The last day with a lesson that this person sees on this level (for a teacher his own lessons), up to latest(); without one, latest()."""
    zone, end = count.zone(c), latest(c, level)
    row = c.execute("""select max((started_at at time zone %(z)s)::date) as last from core.session
                       where started_at is not null and state = 'ended' and class_id = any(%(classes)s::uuid[]) and (%(teacher)s::uuid is null or teacher_id = %(teacher)s::uuid)
                         and (started_at at time zone %(z)s)::date <= %(end)s""",
                    {"z": zone, "classes": classes, "teacher": me.id if level == "teacher" else None, "end": end}).fetchone()
    return row["last"] or end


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
    the class in charge every lesson of his class; the principal each class; the trustee totals of whole blocks only, and only of a day that is over."""
    classes = may_see_day(c, me, level)
    on = on or last_day(c, me, level, classes)
    if level == "trustee" and on > last_ended(c):
        raise Refused(422, "This day is not over yet.", "The trustee sees a day when it has ended.", code="day_not_ended")
    found = count.held(c, classes, on, on)
    if level == "teacher":
        found = [s for s in found if s["teacher"] == me.id]
    head = {"practice": practice(), "rules": RULES, "period": stamp(c, on, on), "school": c.execute("select name from core.school where id = core.this_school()").fetchone()["name"],
            "day": on.isoformat(), "latest": latest(c, level).isoformat(), "level": level,
            "levels": [x for x in LEVELS if _allowed(c, me, x)]}
    names = {k["id"]: k["name"] for k in c.execute("select id::text as id, name from core.class where id = any(%s::uuid[])", (classes,)).fetchall()}
    if level == "trustee":
        # totals of whole blocks only: no lesson, no teacher, no name
        counted = blocks(c, on, on)
        return {**head, "totals": {"lessons": len(found), **_block(counted)}, "sent": _sent(c, me, on, level, []),
                "classes": [{"name": names[k], "lessons": sum(s["class"] == k for s in found), **_block([x for x in counted if x["class"] == k and x["alone"]])}
                            for k in sorted({s["class"] for s in found}, key=lambda k: names[k])]}
    members = count.members(c, sorted({s["class"] for s in found}))
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    who = {m["person"]: _name(m) for m in members}
    ids = {s["id"] for s in found}
    rows = [r for r in count.answers(c, sorted(who), on, on) if r["session"] in ids]
    did = defaultdict(lambda: {"hands": 0, "questions": 0})
    for r in c.execute("""select session_id::text as session, kind, count(*) as n from core.event where kind in ('hand.raised', 'question.asked') and session_id = any(%s::uuid[])
                          group by 1, 2""", (sorted(ids),)).fetchall():
        did[r["session"]]["questions" if r["kind"].startswith("question") else "hands"] = r["n"]
    subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in rows})
    by_session = defaultdict(list)
    for r in rows:
        by_session[r["session"]].append(r)
    lessons = []
    for s in found:
        mine = by_session.get(s["id"], [])
        places, there = seats[s["id"]]
        explain = [{"code": t["code"], "name": t["name"]} for t in count.topics_of_class(mine, topic_names, subject_names) if t["explain_again"]]
        lessons.append({"id": s["id"], "class_id": s["class"], "class": s["class_name"], "subject": s["subject_name"], "lesson": s["lesson"], "teacher": s["teacher_name"],
                        "teacher_id": s["teacher"], "starts": s["starts"], "minutes": _minutes(s), "enrolled": len(places), "present": len(there), **tally(mine),
                        **did[s["id"]], "explain_again": explain, "missing": sorted((who[p] for p in places - there), key=str.casefold)})

    def add(items: list[dict]) -> dict:
        right, wrong = sum(x["right"] for x in items), sum(x["wrong"] for x in items)
        return {"lessons": len(items), "enrolled": sum(x["enrolled"] for x in items), "present": sum(x["present"] for x in items), "answers": sum(x["answers"] for x in items),
                "right": right, "wrong": wrong, "waiting": sum(x["waiting"] for x in items), "paper": sum(x["paper"] for x in items), "share": round(right / (right + wrong), 2) if right + wrong else None,
                "hands": sum(x["hands"] for x in items), "questions": sum(x["questions"] for x in items)}

    groups = []
    for k in sorted({s["class"] for s in found}, key=lambda k: names[k]):
        mine = [x for x in lessons if x["class_id"] == k]
        groups.append({"id": k, "name": names[k], **add(mine),
                       "explain_again": [{"code": c, "name": n} for c, n in sorted({(e["code"], e["name"]) for x in mine for e in x["explain_again"]})]})
    if level == "school":
        for x in lessons:  # the principal sees the lessons without the names of the students
            x.pop("missing")
    return {**head, "totals": add(lessons), "sent": _sent(c, me, on, level, lessons), "classes": groups, "lessons": lessons}


def _allowed(c: psycopg.Connection, me: Person, level: str) -> bool:
    try:
        may_see_day(c, me, level)
        return True
    except Refused:
        return False


def _minutes(s: dict) -> int:
    return int((s["ended_at"] - s["started_at"]).total_seconds() // 60) if s["ended_at"] and s["started_at"] else 0


def _sent(c: psycopg.Connection, me: Person, on: date, level: str, lessons: list[dict]) -> dict:
    """Who has sent his report of this day one level up, and who not yet: for the class in charge the teachers of the lessons, for the principal
    the class teachers in charge of the classes that had lessons. The trustee sees only that and when the principal sent, never a note."""
    rows = c.execute("""select r.level, r.person_id::text as person, coalesce(p.shown_name, '') as name, r.note, r.at, r.by_itself from reports.sent r left join core.person p on p.id = r.person_id
                        where r.day = %s order by r.at""", (on,)).fetchall()
    mine = next((r for r in rows if r["level"] == level and r["person"] == me.id), None)
    sent_by = lambda at_level: {r["person"] for r in rows if r["level"] == at_level}  # noqa: E731
    below: list[dict] = []
    waiting: list[str] = []
    if level == "class":
        teachers = {x["teacher_id"]: x["teacher"] for x in lessons}
        below = [r for r in rows if r["level"] == "teacher" and r["person"] in teachers]
        waiting = sorted(name for person, name in teachers.items() if person not in sent_by("teacher"))
    elif level == "school":
        below = [r for r in rows if r["level"] == "class"]
        in_charge = {r["person"]: r["name"] for r in c.execute("""select distinct k.in_charge::text as person, coalesce(p.shown_name, '') as name from core.class k
                                                                  join core.person p on p.id = k.in_charge where k.id = any(%s::uuid[])""",
                                                               (sorted({x["class_id"] for x in lessons}),)).fetchall()}
        waiting = sorted(name for person, name in in_charge.items() if person not in sent_by("class"))
    elif level == "trustee":
        below = [r for r in rows if r["level"] == "school"]
    show_notes = level in ("class", "school")
    return {"mine": {"at": mine["at"].isoformat(), "note": mine["note"], "by_itself": mine["by_itself"]} if mine else None,
            "below": [{"name": r["name"], "at": r["at"].isoformat(), **({"by_itself": True} if r["by_itself"] else {}), **({"note": r["note"]} if show_notes else {})} for r in below], "waiting_for": waiting}
