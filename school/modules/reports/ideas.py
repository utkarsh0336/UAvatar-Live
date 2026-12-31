"""The page "AI Recommendations" of a teacher: what the answers of his classes say about the next lesson, counted and never invented.

Four kinds, each from the last four weeks of the lessons and quizzes he gives in a class, each with the numbers behind it:
- explain: a topic that the class answers right less than 6 times in 10 (count.EXPLAIN);
- practise: a topic that goes well for the class, but not yet for some of its students (their level is below count.HELP);
- catch_up: students who missed three or more of the last five lessons;
- go_on: a topic whose goal is reached.
At most four ideas at a time: the strongest of each kind first. The teacher decides about each; it comes back only when the class has answered or had a lesson since.
Never a mark, never a judgement of a person: only counts, and a name only where the teacher needs it to help.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

import psycopg

from school import rights
from school.people import Person

from . import build, count

WEEKS = 4
MOST = 4
LAST_LESSONS, MISSED = 5, 3
KINDS = ("explain", "catch_up", "practise", "go_on")


def _of_class(c: psycopg.Connection, klass: dict, subjects: set[str]) -> list[dict]:
    """Every idea about one class, in no order."""
    members = [m for m in count.members(c, [klass["id"]]) if m["left_on"] is None]
    names = {p["id"]: p["name"] for p in build._people(members)}
    since = build.today(c) - timedelta(weeks=WEEKS)
    rows = [r for r in count.answers(c, list(names), since) if r["class"] == klass["id"] and r["subject"] in subjects]
    subject_names, topic_names = count.subjects(c), count.topic_names(c, subjects)
    out = []

    def idea(kind: str, strength: float, last: datetime, **more) -> None:
        out.append({"kind": kind, "class_id": klass["id"], "class_name": klass["name"], "topic": "", "name": "", "subject": "", "right": 0, "of": 0, "share": None, "names": [], "lessons": 0,
                    "since": since.isoformat(), "strength": strength, "last": last} | more)

    by_topic = defaultdict(list)
    for r in rows:
        by_topic[(r["subject"], r["topic"])].append(r)
    for (subject, topic), found in by_topic.items():
        if not topic:
            continue
        [t] = count.topics_of_class(found, topic_names, subject_names)
        base = {"topic": topic, "name": t["name"], "subject": t["subject"], "right": t["right"], "of": t["right"] + t["wrong"], "share": t["share"], "last": max(r["at"] for r in found)}
        per = defaultdict(list)
        for r in found:
            per[r["person"]].append(r)
        weak = sorted((names[p] for p, x in per.items() if count.word(count.level(x)) == "more_practice"), key=str.casefold)
        if t["explain_again"]:
            idea("explain", 1 - t["share"], names=weak, **base)
        elif weak:
            idea("practise", len(weak), names=weak, **base)
        if t["reached"]:
            idea("go_on", t["share"], **base)

    held = [s for s in count.held(c, [klass["id"]], since) if s["subject"] in subjects][-LAST_LESSONS:]
    if len(held) >= MISSED:
        there = count.present(c, [s["id"] for s in held])
        away = {p: sum(p not in there.get(s["id"], ()) for s in held) for p in names}
        often = sorted((names[p] for p, n in away.items() if n >= MISSED), key=str.casefold)
        if often:
            idea("catch_up", len(often), max(s["ended_at"] for s in held), names=often, lessons=len(held))
    return out


def last_lesson(c: psycopg.Connection, me: Person, class_id: str) -> dict:
    """The last lesson of this teacher's subjects in a class that is over and in which enough students answered: every student with his answers of this one lesson,
    "got_it" from count.SURE on, "not_yet" below count.HELP, "nearly" between them, and "" for who has no marked answer in it."""
    rights.sees_class(c, me, class_id)
    subjects = {r["subject"] for r in c.execute("select subject_id::text as subject from core.teaches where person_id = %s and class_id = %s", (me.id, class_id)).fetchall()}
    members = count.members(c, [class_id])
    names = {p["id"]: p["name"] for p in build._people(members)}
    found = [s for s in count.held(c, [class_id]) if not subjects or s["subject"] in subjects]
    by_session = defaultdict(list)
    for r in count.answers(c, list(names)):
        by_session[r["session"]].append(r)
    for s in reversed(found):
        rows = by_session.get(s["id"], [])
        if len({r["person"] for r in rows}) < count.TOO_FEW:
            continue
        _, there = count.places([s], members, count.present(c, [s["id"]]))[s["id"]]
        students = []
        for person, name in sorted(names.items(), key=lambda x: x[1].casefold()):
            t = count.tally([r for r in rows if r["person"] == person])
            share = t["share"]
            students.append({"id": person, "name": name, "present": person in there, "right": t["right"], "wrong": t["wrong"], "share": share,
                             "group": "" if share is None else "got_it" if share >= count.SURE else "not_yet" if share < count.HELP else "nearly"})
        topics = [t["name"] for t in count.topics_of_class(rows, count.topic_names(c, {s["subject"]}), count.subjects(c))]
        return {"lesson": {"id": s["id"], "day": s["day"].isoformat(), "title": s["lesson"], "subject": s["subject_name"], "topics": topics, **count.tally(rows)}, "students": students}
    return {"lesson": None, "students": []}


def ideas(c: psycopg.Connection, me: Person) -> dict:
    """{"ideas": the open ones, "all": how many there are with those he has decided about}."""
    teaches = defaultdict(set)
    for r in c.execute("select class_id::text as class, subject_id::text as subject from core.teaches where person_id = %s", (me.id,)).fetchall():
        teaches[r["class"]].add(r["subject"])
    mine = rights.classes(c, me) & set(teaches)
    found = []
    for klass in c.execute("select id::text as id, name from core.class where id = any(%s::uuid[]) order by grade, name", (sorted(mine),)).fetchall():
        of_class = _of_class(c, klass, teaches[klass["id"]])
        found += [max(same, key=lambda i: i["strength"]) for kind in KINDS if (same := [i for i in of_class if i["kind"] == kind])]  # one of each kind for a class
    ranked = []
    for kind in KINDS:
        ranked += [(n, KINDS.index(kind), i) for n, i in enumerate(sorted((i for i in found if i["kind"] == kind), key=lambda i: -i["strength"]))]
    best = [i for _, _, i in sorted(ranked, key=lambda x: x[:2])][:MOST]
    decided = {(r["kind"], r["class"], r["topic"]): r["at"] for r in c.execute("select kind, class_id::text as class, topic, at from reports.idea where person_id = %s", (me.id,)).fetchall()}
    left = [i for i in best if (at := decided.get((i["kind"], i["class_id"], i["topic"]))) is None or at < i["last"]]
    return {"ideas": [{k: v for k, v in i.items() if k not in ("strength", "last")} for i in left], "all": len(best)}
