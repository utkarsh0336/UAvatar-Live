"""A learning plan for one student in one subject (task 6.3), and another explanation of a topic for a class.

    GET    /reports/student/{id}/plan           the plan as it was approved, with the numbers of today beside those of then; for a teacher also a draft
    PUT    /reports/student/{id}/plan           the teacher changes and approves it: from then on the student and the parents read it
    DELETE /reports/student/{id}/plan           taken away
    GET    /reports/plans                       the plans of a class that the teacher wanted to look at again by today
    GET/POST /reports/explanation               another explanation of a topic out of an approved book; the teacher reads it, may change it, and approves it

The draft is counted from the answers and lessons of this student. Every step has its reason in numbers. It names topics, never the person: no page and no plan says
"weak", "slow" or "gifted". Nobody but the teacher sees a draft, and nothing of it is kept before the yes.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import build, count

router = APIRouter()
MOST = 4  # steps of a draft: more is no plan
OLD = timedelta(days=14)  # a topic that was not touched for so long is an older one
LOOK_AGAIN = timedelta(days=14)
Kind = Literal["practise", "revise", "catch_up", "go_on", "own"]


class Step(BaseModel):
    kind: Kind
    topic: str = Field("", max_length=100)
    right: int = Field(0, ge=0, le=1000)
    of: int = Field(0, ge=0, le=1000)
    text: str = Field("", max_length=200)  # what the teacher wrote; of a step of kind "own" everything


class NewPlan(BaseModel):
    subject_id: UUID
    steps: list[Step] = Field(min_length=1, max_length=6)
    look_at: date


class Explanation(BaseModel):
    class_id: UUID
    topic: str = Field(min_length=1, max_length=100)
    language: Language = "en"
    text: str = Field(min_length=1, max_length=1200)


def _topics(rows: list[dict]) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {}
    for r in rows:
        if r["topic"]:
            by.setdefault(r["topic"], []).append(r)
    return by


def _last(rows: list[dict]) -> tuple[int, int]:
    """(right, of) of his last ten marked answers in a topic: the same ones as his level (count.LAST)."""
    marked = [r for r in sorted(rows, key=lambda r: r["at"]) if r["right"] is not None][-count.LAST:]
    return sum(bool(r["right"]) for r in marked), len(marked)


def draft(c: psycopg.Connection, student: str, subject: str) -> list[dict]:
    """The steps the numbers speak for, the most needed first: practise a topic below count.HELP, take up again an older one that was not sure, catch up on missed
    lessons, and one topic to go on with. Empty: too few answers to say anything."""
    rows = [r for r in count.answers(c, [student]) if r["subject"] == subject]
    now = max((r["at"] for r in rows), default=None)
    steps, sure = [], []
    for topic, found in _topics(rows).items():
        level, (right, of) = count.level(found), _last(found)
        if level is None:
            continue
        old = now - max(r["at"] for r in found) > OLD
        if level < count.HELP:
            steps.append((0, level, {"kind": "practise", "topic": topic, "right": right, "of": of, "text": ""}))
        elif level < count.SURE and old:
            steps.append((1, level, {"kind": "revise", "topic": topic, "right": right, "of": of, "text": ""}))
        elif level >= count.SURE:
            sure.append((3, -level, {"kind": "go_on", "topic": topic, "right": right, "of": of, "text": ""}))
    classes = [r["id"] for r in c.execute("""select x.class_id::text as id from core.class_student x join core.class k on k.id = x.class_id join core.year y on y.id = k.year_id
                                             where x.person_id = %s and current_date between y.starts_on and y.ends_on""", (student,)).fetchall()]
    held = [s for s in count.held(c, classes, build.today(c) - timedelta(weeks=4)) if s["subject"] == subject][-5:]
    there = count.present(c, [s["id"] for s in held])
    missed = sum(student not in there.get(s["id"], ()) for s in held)
    if missed >= 3:
        steps.append((2, 0, {"kind": "catch_up", "topic": "", "right": missed, "of": len(held), "text": ""}))
    steps += sorted(sure, key=lambda x: x[1])[:1]
    return [s for _, _, s in sorted(steps, key=lambda x: x[:2])][:MOST]


def _named(steps: list[dict], names: dict[str, str]) -> list[dict]:
    return [s | {"name": count.named(s["topic"], names) if s["topic"] else ""} for s in steps]


def _plans(c: psycopg.Connection, student: str, subject: str | None) -> list[dict]:
    rows = c.execute("""select p.subject_id::text as subject_id, s.name as subject, p.steps, p.look_at, p.at, coalesce(t.shown_name, '') as teacher, p.look_at <= (now() at time zone %s)::date as due
                        from reports.plan p join core.subject s on s.id = p.subject_id left join core.person t on t.id = p.by_id
                        where p.person_id = %s and (%s::uuid is null or p.subject_id = %s::uuid) order by s.name""", (count.zone(c), student, subject, subject)).fetchall()
    if not rows:
        return []
    answers = count.answers(c, [student])
    out = []
    for r in rows:
        now = {t: _last(found) for t, found in _topics([a for a in answers if a["subject"] == r["subject_id"]]).items()}
        steps = [s | {"now_right": now.get(s["topic"], (0, 0))[0], "now_of": now.get(s["topic"], (0, 0))[1]} for s in r["steps"]]
        out.append({**r, "subject": count.subject_name(r["subject"]), "steps": _named(steps, count.topic_names(c, {r["subject_id"]})), "look_at": r["look_at"].isoformat(), "at": r["at"].isoformat()})
    return out


def _own_subjects(c: psycopg.Connection, me: Person, student: str) -> list[dict]:
    """What this teacher teaches this student."""
    return c.execute("""select distinct s.id::text as id, s.name from core.teaches t join core.subject s on s.id = t.subject_id join core.class_student x on x.class_id = t.class_id
                        where x.person_id = %s and t.person_id = %s order by s.name""", (student, me.id)).fetchall()


def _the_plan(c: psycopg.Connection, me: Person, student: str, subject: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {"plans": _plans(c, student, subject), "subjects": [], "subject_id": None, "draft": [], "look_at": None}
    if me.is_a("teacher") and student != me.id:
        mine = _own_subjects(c, me, student)
        chosen = next((s for s in mine if subject in (None, s["id"])), None)
        out["subjects"] = [{"id": s["id"], "name": count.subject_name(s["name"])} for s in mine]
        if chosen:
            out |= {"subject_id": chosen["id"], "draft": _named(draft(c, student, chosen["id"]), count.topic_names(c, {chosen["id"]})), "look_at": (build.today(c) + LOOK_AGAIN).isoformat()}
    return out


@router.get("/student/{id}/plan")
def plan(id: UUID, subject_id: UUID | None = None, language: Language = "en", me: Person = need("student", "guardian", "teacher", "school_admin")) -> dict:
    with db.school(me) as c, count.speaking(language):
        rights.sees_student(c, me, id)
        if me.is_a("guardian") and not ask("safety.may", c, "parents", stand_in=True):
            raise Refused(403, "Your school does not show this page to parents.", "Ask the teacher of your child.", code="school_off")
        if str(id) != me.id:
            build.looked(c, me, str(id), "plan")
        return _the_plan(c, me, str(id), str(subject_id) if subject_id else None)


@router.put("/student/{id}/plan")
def approve(id: UUID, new: NewPlan, language: Language = "en", me: Person = need("teacher")) -> dict:
    """The teacher's yes. The numbers of each step are counted again here: nobody can write a number into a plan."""
    with db.school(me) as c, count.speaking(language):
        rights.sees_student(c, me, id)
        subject = str(new.subject_id)
        if subject not in {s["id"] for s in _own_subjects(c, me, str(id))}:
            raise Refused(403, "Only a teacher of this subject writes the plan.", code="no_right")
        today = build.today(c)
        if not today < new.look_at <= today + timedelta(days=200):
            raise Refused(422, "The day to look again lies within the next months.", code="wrong_period")
        known, found = count.topic_names(c, {subject}), _topics([r for r in count.answers(c, [str(id)]) if r["subject"] == subject])
        counted = {s["topic"]: s for s in draft(c, str(id), subject) if s["kind"] == "catch_up"}
        steps = []
        for s in new.steps:
            text = s.text.strip()
            if s.kind == "own":
                if not text:
                    continue
                steps.append({"kind": "own", "topic": "", "right": 0, "of": 0, "text": text})
            elif s.kind == "catch_up":
                was = counted.get("", {"right": 0, "of": 0})
                steps.append({"kind": "catch_up", "topic": "", "right": was["right"], "of": was["of"], "text": text})
            else:
                if s.topic not in known and s.topic not in found:
                    raise Refused(404, "There is no such topic.", code="no_topic")
                right, of = _last(found.get(s.topic, []))
                steps.append({"kind": s.kind, "topic": s.topic, "right": right, "of": of, "text": text})
        if not steps:
            raise Refused(422, "A plan has at least one step.", code="no_steps")
        c.execute("""insert into reports.plan (school_id, person_id, subject_id, steps, look_at, by_id) values (%s, %s, %s, %s, %s, %s)
                     on conflict (school_id, person_id, subject_id) do update set steps = excluded.steps, look_at = excluded.look_at, by_id = excluded.by_id, at = clock_timestamp()""",
                  (me.school_id, str(id), subject, Jsonb(steps), new.look_at, me.id))
        events.audit(c, me, "report.plan_approved", str(id), number=len(steps))
        return _the_plan(c, me, str(id), subject)


@router.delete("/student/{id}/plan")
def take_away(id: UUID, subject_id: UUID, language: Language = "en", me: Person = need("teacher")) -> dict:
    with db.school(me) as c, count.speaking(language):
        rights.sees_student(c, me, id)
        if str(subject_id) not in {s["id"] for s in _own_subjects(c, me, str(id))}:
            raise Refused(403, "Only a teacher of this subject writes the plan.", code="no_right")
        if c.execute("delete from reports.plan where person_id = %s and subject_id = %s", (str(id), str(subject_id))).rowcount:
            events.audit(c, me, "report.plan_deleted", str(id))
        return _the_plan(c, me, str(id), str(subject_id))


@router.get("/plans")
def due(class_id: UUID | None = None, me: Person = need("teacher")) -> list[dict]:
    """The plans of his students that he wanted to look at again by today."""
    with db.school(me) as c:
        mine = rights.classes(c, me)
        if class_id:
            rights.sees_class(c, me, class_id)
            mine = {str(class_id)}
        if found := due_plans(c, me, mine):
            build.looked(c, me, str(class_id or "plans"), "plan")
        return found


def due_plans(c: psycopg.Connection, me: Person, classes: set[str]) -> list[dict]:
    return c.execute("""select distinct on (p.person_id, p.subject_id) p.person_id::text as person_id, p.subject_id::text as subject_id, p.look_at::text as look_at, x.class_id::text as class_id
                        from reports.plan p join core.class_student x on x.person_id = p.person_id join core.teaches t on t.class_id = x.class_id and t.subject_id = p.subject_id and t.person_id = %s
                        where x.class_id = any(%s::uuid[]) and p.look_at <= (now() at time zone %s)::date order by p.person_id, p.subject_id, p.look_at""", (me.id, sorted(classes), count.zone(c))).fetchall()


# --- another explanation ---------------------------------------------------------------------------------------------------------------------------------

def proposed(c: psycopg.Connection, class_id: str, topic: str, language: str) -> dict | None:
    """Simpler sentences of an approved book about this topic, then an example of it, with their pages. None: the books have nothing else to say."""
    klass = c.execute("select grade from core.class where id = %s", (class_id,)).fetchone()
    found = c.execute("""select coalesce(t.names->>%s, t.names->>'en') as name, t.subject_id from learning.topic t where t.code = %s limit 1""", (language, topic)).fetchone() if _has_topics(c) else None
    name = found["name"] if found else topic.split(".")[-1].replace("_", " ")
    subject = str(found["subject_id"]) if found else None
    texts, source = [], []
    first = ask("knowledge.answer", c, name, language=language, grade=klass["grade"], subject_id=subject, stand_in=None)
    words = lambda r: " ".join(r.get("sentences") or []) if r and r.get("sure") else ""  # noqa: E731
    said = words(first)
    for way in ("simpler", "example"):
        r = ask("knowledge.answer", c, name, language=language, grade=klass["grade"], subject_id=subject, way=way, about=said or name, level=0.3, stand_in=None)
        if (text := words(r)) and text not in texts:
            texts.append(text)
            source += [s for s in r.get("sources", []) if s not in source]
            said += " " + text
    return {"text": " ".join(texts)[:1200], "source": source[:3], "name": name} if texts else None


def _has_topics(c: psycopg.Connection) -> bool:
    return bool(c.execute("select to_regclass('learning.topic') is not null as there").fetchone()["there"])


def explanation(c: psycopg.Connection, class_id: object, topic: str, language: str = "en") -> dict | None:
    row = c.execute("""select e.text, e.source, e.at, coalesce(p.shown_name, '') as teacher from reports.explanation e left join core.person p on p.id = e.by_id
                       where e.class_id = %s and e.topic = %s and e.language = %s""", (str(class_id), topic, language)).fetchone()
    return {**row, "at": row["at"].isoformat()} if row else None


@router.get("/explanation")
def read_explanation(topic: str, class_id: UUID | None = None, language: Language = "en", me: Person = need("teacher", "student")) -> dict:
    """{"approved": as the teacher approved it, or None, "proposed": only for the teacher}. A student may leave out the class: then it is his own."""
    with db.school(me) as c:
        if class_id is None:
            if not me.is_a("student"):
                raise Refused(422, "Which class? The id is missing.", code="wrong_input")
            found = [x for k in sorted(rights.classes(c, me)) if (x := explanation(c, k, topic, language))]
            return {"approved": found[0] if found else None, "proposed": None}
        rights.sees_class(c, me, class_id)
        approved = explanation(c, class_id, topic, language)
        return {"approved": approved, "proposed": proposed(c, str(class_id), topic, language) if me.is_a("teacher") and not approved else None}


@router.post("/explanation")
def approve_explanation(new: Explanation, me: Person = need("teacher")) -> dict:
    """He read it, changed it if he liked, and says yes: now the class reads it with this topic. The pages are those of the proposal of this moment, never what a page sends."""
    with db.school(me) as c:
        rights.sees_class(c, me, new.class_id)
        found = proposed(c, str(new.class_id), new.topic, new.language)
        c.execute("""insert into reports.explanation (school_id, class_id, topic, language, text, source, by_id) values (%s, %s, %s, %s, %s, %s, %s)
                     on conflict (school_id, class_id, topic, language) do update set text = excluded.text, source = excluded.source, by_id = excluded.by_id, at = clock_timestamp()""",
                  (me.school_id, str(new.class_id), new.topic, new.language, new.text.strip(), Jsonb(found["source"] if found else []), me.id))
        events.audit(c, me, "report.explanation_approved", new.topic)
        return {"approved": explanation(c, new.class_id, new.topic, new.language), "proposed": None}
