"""Two times or two classes side by side, the goals of the curriculum, and an early sign for the office (module 6, more than one number).

    GET /reports/compare?class_id=&days=28          these four weeks and the four before, topic by topic
    GET /reports/compare?class_id=&with_class=      two classes in the same time
    GET /reports/class/{id}/goals                   which topics of the curriculum the class has reached, which it has begun, which not yet
    GET /reports/signs                              classes in which something has changed or is missing, for the office and the principal

Classes are compared by topic, never students. A difference is only called one when enough was answered (MIN_ANSWERS by at least MIN_PEOPLE students) in both halves.
A sign is a number with its reason, never a judgement: what it means, and what is done, people decide.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query

from school import db, rights
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import build, count

router = APIRouter()
MIN_ANSWERS, MIN_PEOPLE = 20, 5
FALLS, HERE, HOMEWORK = 0.15, 0.8, 0.5  # a class that has 15 of 100 fewer right answers; fewer than 8 of 10 there; less than half of the homework done


def _half(c: psycopg.Connection, klass: str, since, until) -> dict:
    """One class in one time: its answers by topic, and how many were there."""
    members = count.members(c, [klass])
    found = count.held(c, [klass], since, until)
    rows = [r for r in count.answers(c, [p["id"] for p in build._people(members, since)], since, until) if r["class"] == klass]
    seats = count.places(found, members, count.present(c, [s["id"] for s in found]))
    return {"rows": rows, "held": len(found), "present": sum(len(t) for _, t in seats.values()), "expected": sum(len(p) for p, _ in seats.values())}


def _side(h: dict) -> dict:
    return {**count.tally(h["rows"]), "held": h["held"], "there": round(h["present"] / h["expected"], 2) if h["expected"] else None}


def _enough(rows: list[dict]) -> bool:
    marked = [r for r in rows if r["right"] is not None]
    return len(marked) >= MIN_ANSWERS and len({r["person"] for r in marked}) >= MIN_PEOPLE


@router.get("/compare")
def compare(class_id: UUID, with_class: UUID | None = None, days: int = Query(28, ge=7, le=180), language: Language = "en", me: Person = need("teacher", "school_admin")) -> dict:
    """{"a", "b", "topics"}. a: the class now. b: the same class in the same number of days before, or the other class now."""
    with db.school(me) as c, count.speaking(language):
        rights.sees_class(c, me, class_id)
        today, one = build.today(c), str(class_id)
        since = today - timedelta(days=days - 1)
        names = {r["id"]: r["name"] for r in c.execute("select id::text as id, name from core.class").fetchall()}
        a = _half(c, one, since, today)
        if with_class:
            if with_class == class_id:
                raise Refused(422, "Choose another class.", code="same_class")
            rights.sees_class(c, me, with_class)
            b, times = _half(c, str(with_class), since, today), [(since, today)] * 2
        else:
            before = since - timedelta(days=days)
            b, times = _half(c, one, before, since - timedelta(days=1)), [(since, today), (before, since - timedelta(days=1))]
        subject_names, topic_names = count.subjects(c), count.topic_names(c, {r["subject"] for r in a["rows"] + b["rows"]})
        by: dict[str, list[list[dict]]] = defaultdict(lambda: [[], []])
        for i, half in enumerate((a, b)):
            for r in half["rows"]:
                if r["topic"]:
                    by[r["topic"]][i].append(r)
        topics = [{"code": t, "name": count.named(t, topic_names), "a": count.tally(x)["share"], "b": count.tally(y)["share"], "enough": _enough(x) and _enough(y),
                   "subject": subject_names.get(next((r["subject"] for r in [*x, *y] if r["subject"]), ""), "")} for t, (x, y) in by.items()]
        head = lambda i, k: {"class": names.get(k, ""), "since": times[i][0].isoformat(), "until": times[i][1].isoformat()}  # noqa: E731
        return {"a": head(0, one) | _side(a), "b": head(1, str(with_class or class_id)) | _side(b), "enough": _enough(a["rows"]) and _enough(b["rows"]), "topics": sorted(topics, key=lambda t: t["name"])}


@router.get("/class/{id}/goals")
def goals(id: UUID, language: Language = "en", me: Person = need("teacher", "school_admin")) -> list[dict]:
    """For each subject of this class the topics of its curriculum in their order: [{"subject", "reached", "topics": [{"code", "name", "state", "share"}]}].
    state: reached (count.REACHED), begun (there are answers), open (nobody has answered anything yet). The curriculum is what the office entered (masters), else the topics of the question bank."""
    with db.school(me) as c, count.speaking(language):
        rights.sees_class(c, me, id)
        return goals_of(c, str(id), me if me.is_a("teacher") and not me.is_a("school_admin") else None, language)


def goals_of(c: psycopg.Connection, klass: str, me: Person | None = None, language: str = "en") -> list[dict]:
    grade = c.execute("select grade from core.class where id = %s", (klass,)).fetchone()["grade"]
    subjects = c.execute("""select distinct s.id::text as id, s.name, exists (select from core.teaches x where x.class_id = t.class_id and x.subject_id = s.id and x.person_id = %s) as own
                            from core.teaches t join core.subject s on s.id = t.subject_id where t.class_id = %s order by s.name""", (me.id if me else None, klass)).fetchall()
    if me and any(s["own"] for s in subjects):
        subjects = [s for s in subjects if s["own"]]
    members = count.members(c, [klass])
    rows = [r for r in count.answers(c, [m["person"] for m in members if m["left_on"] is None]) if r["class"] == klass]
    out = []
    for s in subjects:
        mine = [r for r in rows if r["subject"] == s["id"]]
        names, counted = count.topic_names(c, {s["id"]}), {t["code"]: t for t in count.topics_of_class(mine, count.topic_names(c, {s["id"]}), {s["id"]: s["name"]})}
        wanted = ask("masters.curriculum", c, s["id"], grade, stand_in=[]) or ask("learning.topics", c, s["id"], grade, language, stand_in=[])
        topics = [{"code": w["code"], "name": names.get(w["code"]) or w["name"], "share": (x := counted.get(w["code"])) and x["share"], "state": "reached" if x and x["reached"] else "begun" if x else "open"} for w in wanted]
        if topics:
            out.append({"id": s["id"], "subject": count.subject_name(s["name"]), "reached": sum(t["state"] == "reached" for t in topics), "topics": topics})
    return out


def signs(c: psycopg.Connection, classes: list[str]) -> list[dict]:
    """What the office may want to look at, class by class: [{"kind", "class_id", "class", "now", "before", "n"}], the most lessons behind it first.
    falls: fewer right answers than in the four weeks before. away: fewer than 8 of 10 were there in the last two weeks. homework: less than half of it done.
    again: a topic that still needs another explanation after four weeks. Only where there is enough to say anything."""
    today = build.today(c)
    names = {r["id"]: r["name"] for r in c.execute("select id::text as id, name from core.class where id = any(%s::uuid[]) order by grade, name", (classes,)).fetchall()}
    out = []
    for klass, name in names.items():
        late, early = _half(c, klass, today - timedelta(days=13), today), _half(c, klass, today - timedelta(days=41), today - timedelta(days=14))

        def sign(kind: str, **more) -> None:
            out.append({"kind": kind, "class_id": klass, "class": name, "now": None, "before": None, "n": 0, "topic": ""} | more)

        now, then = count.tally(late["rows"])["share"], count.tally(early["rows"])["share"]
        if _enough(late["rows"]) and _enough(early["rows"]) and then - now >= FALLS:
            sign("falls", now=now, before=then, n=late["held"])
        if late["held"] >= 3 and late["expected"] and late["present"] / late["expected"] < HERE:
            sign("away", now=round(late["present"] / late["expected"], 2), before=round(early["present"] / early["expected"], 2) if early["expected"] else None, n=late["held"])
        people = [m["person"] for m in count.members(c, [klass]) if m["left_on"] is None]
        work = (ask("learning.homework", c, people, today - timedelta(days=27), today, klass, stand_in={}) or {}).values()
        given, done = sum(w["given"] for w in work), sum(w["done"] for w in work)
        if given >= MIN_ANSWERS and done / given < HOMEWORK:
            sign("homework", now=round(done / given, 2), n=given)
        both = [count.topics_of_class([r for r in h["rows"] if r["topic"]], count.topic_names(c, {r["subject"] for r in h["rows"]}), count.subjects(c)) for h in (late, early)]
        still = {t["code"] for t in both[1] if t["explain_again"]}
        for t in both[0]:
            if t["explain_again"] and t["code"] in still and _enough([r for r in late["rows"] if r["topic"] == t["code"]]):
                sign("again", topic=t["name"], now=t["share"], n=t["right"] + t["wrong"])
                break
    return out


@router.get("/signs")
def early_signs(language: Language = "en", me: Person = need("school_admin")) -> list[dict]:
    with db.school(me) as c, count.speaking(language):
        return signs(c, sorted(rights.classes(c, me)))
