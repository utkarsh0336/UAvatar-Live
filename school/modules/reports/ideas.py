"""The page "AI Recommendations" of a teacher: what the answers of his classes say about the next lesson, counted and never invented.

Five kinds, each from the last four weeks of the lessons and quizzes he gives in a class, each with the numbers behind it:
- explain: a topic that the class answers right less than 6 times in 10 (count.EXPLAIN);
- practise: a topic that goes well for the class, but not yet for some of its students (their level is below count.HELP);
- catch_up: students who missed three or more of the last five lessons;
- go_on: a topic whose goal is reached;
- revise: topics that were not touched for two weeks and were not sure for some students then (the last twelve weeks): a mixed set of exercises for just these students.
  The teacher's yes gives it (module 5, learning.give). Two weeks later what is still not sure comes back as a new idea: a revision over weeks, each time with a yes.
At most four ideas at a time: the strongest of each kind first. The teacher decides about each; it comes back only when the class has answered or had a lesson since.
Never a mark, never a judgement of a person: only counts, and a name only where the teacher needs it to help.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

import psycopg

from school import rights
from school.offers import ask
from school.people import Person

from . import build, count

WEEKS = 4
MOST = 4
LAST_LESSONS, MISSED = 5, 3
KINDS = ("explain", "catch_up", "practise", "revise", "go_on")
OLD, REVISE_WEEKS, REVISE_TOPICS = timedelta(days=14), 12, 4


def _of_class(c: psycopg.Connection, klass: dict, subjects: set[str]) -> list[dict]:
    """Every idea about one class, in no order."""
    members = [m for m in count.members(c, [klass["id"]]) if m["left_on"] is None]
    names = {p["id"]: p["name"] for p in build._people(members)}
    since = build.today(c) - timedelta(weeks=WEEKS)
    rows = [r for r in count.answers(c, list(names), since) if r["class"] == klass["id"] and r["subject"] in subjects]
    subject_names, topic_names = count.subjects(c), count.topic_names(c, subjects)
    out = []

    def idea(kind: str, strength: float, last: datetime, **more) -> None:
        out.append({"kind": kind, "class_id": klass["id"], "class_name": klass["name"], "topic": "", "name": "", "subject": "", "right": 0, "of": 0, "share": None, "names": [], "people": [], "lessons": 0,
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
        people = sorted((p for p, x in per.items() if count.word(count.level(x)) == "more_practice"), key=lambda p: names[p].casefold())
        weak = [names[p] for p in people]
        if t["explain_again"]:
            idea("explain", 1 - t["share"], names=weak, **base)
        elif weak:
            idea("practise", len(weak), names=weak, people=people, **base)
        if t["reached"]:
            idea("go_on", t["share"], **base)

    held = [s for s in count.held(c, [klass["id"]], since) if s["subject"] in subjects][-LAST_LESSONS:]
    if len(held) >= MISSED:
        there = count.present(c, [s["id"] for s in held])
        away = {p: sum(p not in there.get(s["id"], ()) for s in held) for p in names}
        often = sorted((names[p] for p, n in away.items() if n >= MISSED), key=str.casefold)
        if often:
            idea("catch_up", len(often), max(s["ended_at"] for s in held), names=often, lessons=len(held))

    for subject in subjects:
        older = revision(c, klass["id"], list(names), subject)
        if older["people"]:
            topics = older["topics"]
            idea("revise", len(older["people"]), older["since"], topic="", name=", ".join(count.named(t, topic_names) for t in topics), subject=subject_names.get(subject, ""), subject_id=subject,
                 names=sorted((names[p] for p in older["people"]), key=str.casefold), right=older["right"], of=older["of"], share=round(older["right"] / older["of"], 2))
    return out


def revision(c: psycopg.Connection, class_id: str, people: list[str], subject: str) -> dict:
    """Who should take up which older topics again: {"people": {student: [topic codes]}, "topics", "right", "of", "since": the moment the newest of them became an older one}."""
    rows = [r for r in count.answers(c, people, build.today(c) - timedelta(weeks=REVISE_WEEKS)) if r["class"] == class_id and r["subject"] == subject and r["topic"]]
    now = c.execute("select now() as at").fetchone()["at"]
    per = defaultdict(list)
    for r in rows:
        per[(r["person"], r["topic"])].append(r)
    wanted, much, right, of, since = defaultdict(list), defaultdict(int), 0, 0, None
    for (person, topic), found in per.items():
        last, level = max(r["at"] for r in found), count.level(found)
        if level is not None and level < count.SURE and now - last > OLD:
            wanted[person].append((level, topic))
            much[topic] += 1
            t = count.tally(found)
            right, of, since = right + t["right"], of + t["right"] + t["wrong"], max(since or last + OLD, last + OLD)
    topics = [t for t, _ in sorted(much.items(), key=lambda x: (-x[1], x[0]))][:REVISE_TOPICS]
    chosen = {p: [t for _, t in sorted(found) if t in topics] for p, found in wanted.items()}
    return {"people": {p: t for p, t in chosen.items() if t}, "topics": topics, "right": right, "of": of, "since": since}


def last_lesson(c: psycopg.Connection, me: Person, class_id: str) -> dict:
    """The last lesson of this teacher's subjects in a class that is over and in which enough students answered: every student with his answers of this one lesson,
    "got_it" from count.SURE on, "not_yet" below count.HELP, "nearly" between them, and "" for who has no marked answer in it.
    "few": a later lesson in which too few answered for a report: only how many, no name and no mark."""
    rights.sees_class(c, me, class_id)
    subjects = {r["subject"] for r in c.execute("select subject_id::text as subject from core.teaches where person_id = %s and class_id = %s", (me.id, class_id)).fetchall()}
    members = count.members(c, [class_id])
    names = {p["id"]: p["name"] for p in build._people(members)}
    found = [s for s in count.held(c, [class_id]) if not subjects or s["subject"] in subjects]
    by_session = defaultdict(list)
    for r in count.answers(c, list(names)):
        by_session[r["session"]].append(r)
    few = None
    for s in reversed(found):
        rows = by_session.get(s["id"], [])
        if (answered := len({r["person"] for r in rows})) < count.TOO_FEW:
            few = few or {"id": s["id"], "day": s["day"].isoformat(), "title": s["lesson"], "subject": s["subject_name"], "answered": answered, "needed": count.TOO_FEW}
            continue
        _, there = count.places([s], members, count.present(c, [s["id"]]))[s["id"]]
        students = []
        for person, name in sorted(names.items(), key=lambda x: x[1].casefold()):
            t = count.tally([r for r in rows if r["person"] == person])
            share = t["share"]
            students.append({"id": person, "name": name, "present": person in there, "right": t["right"], "wrong": t["wrong"], "share": share,
                             "group": "" if share is None else "got_it" if share >= count.SURE else "not_yet" if share < count.HELP else "nearly"})
        topics = [t["name"] for t in count.topics_of_class(rows, count.topic_names(c, {s["subject"]}), count.subjects(c))]
        return {"lesson": {"id": s["id"], "day": s["day"].isoformat(), "title": s["lesson"], "subject": s["subject_name"], "topics": topics, **count.tally(rows)}, "students": students, "few": few}
    return {"lesson": None, "students": [], "few": few}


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


def give_revision(c: psycopg.Connection, me: Person, class_id: str) -> str | None:
    """The teacher said yes to a revision: every student named in it gets his own mixed set (module 5). The id of the quiz, or None: nothing to give."""
    subjects = [r["subject"] for r in c.execute("select subject_id::text as subject from core.teaches where person_id = %s and class_id = %s", (me.id, class_id)).fetchall()]
    people = [m["person"] for m in count.members(c, [class_id]) if m["left_on"] is None]
    made = None
    for subject in subjects:
        if older := revision(c, class_id, people, subject)["people"]:
            made = ask("learning.give", c, me, class_id, subject, older, stand_in=None) or made
    return made
