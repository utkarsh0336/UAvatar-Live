"""What was really learned, counted from core.event and from nothing else (PDF 8.1 and 8.2, tasks 6.1 and 6.2).

The rules, in the words that a parent reads on the page:
- One answer counts once. The same event twice is stored once (its id), and a student who answers the same question in the same lesson more
  than once (a retry, or a classroom box that sends again after a broken line) counts with his last answer only.
- The level of a topic: how many of the student's last ten marked answers in it were right. Fewer than five answers: "too few to say".
- A topic that a class answers right less than 6 times in 10 needs another explanation; 8 in 10 or more: the goal is reached.
- The trustee never sees a number that stands for fewer than ten students.

Counting everything again from zero gives the same numbers: nothing here is kept, every report is counted from the events when it is asked for.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

import psycopg

from school import offers

LAST = 10  # the level counts the last ten marked answers of a topic
TOO_FEW = 5  # fewer marked answers: "too few to say"
EXPLAIN = 0.6  # a class below this share in a topic: it needs another explanation
REACHED = 0.8  # a class at or above this share: the goal of the topic is reached
SURE = 0.8  # a student at or above this level: sure; below HELP: more practice
HELP = 0.5
SMALLEST_GROUP = 10  # the trustee sees no number behind fewer students
RULES = {"last": LAST, "too_few": TOO_FEW, "explain": EXPLAIN, "reached": REACHED, "sure": SURE, "help": HELP, "smallest_group": SMALLEST_GROUP}

# The three topics of the practice lesson (school/demo.py), until module 5 offers learning.topics.
PRACTICE_TOPICS = [{"code": "equations.balance", "name": "Keeping an equation balanced", "grade": 8},
                   {"code": "equations.one_step", "name": "One-step equations", "grade": 8},
                   {"code": "equations.two_step", "name": "Two-step equations", "grade": 8}]


def zone(c: psycopg.Connection) -> str:
    """The time zone of the school: a day of the school begins and ends at its own midnight."""
    row = c.execute("select time_zone from core.school where id = core.this_school()").fetchone()
    return row["time_zone"] if row else "UTC"


def answers(c: psycopg.Connection, people: list[str], since: date | None = None, until: date | None = None) -> list[dict]:
    """Every answer of these students, once: the last one of each question in each lesson (or each day, for an answer outside a lesson)."""
    if not people:
        return []
    once = "e.person_id, coalesce(e.session_id::text, ((e.at at time zone %(zone)s)::date)::text), coalesce(e.data->>'question', e.id::text)"
    return c.execute(f"""select distinct on ({once}) e.id::text as id, e.person_id::text as person, e.session_id::text as session, e.at,
                                (e.at at time zone %(zone)s)::date as day, coalesce(e.data->>'topic', '') as topic,
                                case e.data->>'right' when 'true' then true when 'false' then false end as right,
                                s.subject_id::text as subject, s.class_id::text as class
                         from core.event e left join core.session s on s.id = e.session_id
                         where e.kind = 'answer.given' and e.person_id = any(%(people)s::uuid[])
                           and (%(since)s::date is null or (e.at at time zone %(zone)s)::date >= %(since)s::date)
                           and (%(until)s::date is null or (e.at at time zone %(zone)s)::date <= %(until)s::date)
                         order by {once}, e.at desc, e.id desc""",
                     {"zone": zone(c), "people": people, "since": since, "until": until}).fetchall()


def tally(rows: list[dict]) -> dict:
    """answers, right, wrong, waiting (not marked yet) and the share of right ones among the marked, or None without one."""
    right, wrong = sum(r["right"] is True for r in rows), sum(r["right"] is False for r in rows)
    return {"answers": len(rows), "right": right, "wrong": wrong, "waiting": len(rows) - right - wrong, "share": round(right / (right + wrong), 2) if right + wrong else None}


def level(rows: list[dict]) -> float | None:
    """The level of one student in one topic: the share of right ones among his last ten marked answers. None: fewer than five."""
    marked = [r for r in sorted(rows, key=lambda r: (r["at"], r["id"])) if r["right"] is not None]
    if len(marked) < TOO_FEW:
        return None
    last = marked[-LAST:]
    return round(sum(r["right"] for r in last) / len(last), 2)


def word(value: float | None) -> str:
    """sure, on_the_way, more_practice, or too_few: the page says it in its language. Never a judgement of the child, only of a topic."""
    if value is None:
        return "too_few"
    return "sure" if value >= SURE else "on_the_way" if value >= HELP else "more_practice"


def levels(c: psycopg.Connection, student_id: str) -> dict:
    """The offer reports.levels: {topic code: {"level": 0 to 1, "answers": n}}; a topic with fewer than five marked answers is missing."""
    by_topic = defaultdict(list)
    for r in answers(c, [str(student_id)]):
        if r["topic"]:
            by_topic[r["topic"]].append(r)
    found = {}
    for topic, rows in sorted(by_topic.items()):
        if (value := level(rows)) is not None:
            found[topic] = {"level": value, "answers": sum(r["right"] is not None for r in rows)}
    return found


def week(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weeks(rows: list[dict]) -> list[dict]:
    """Answers and right ones for each week (from Monday), oldest first: progress over time."""
    by = defaultdict(list)
    for r in rows:
        by[week(r["day"])].append(r)
    return [{"week": w.isoformat(), **tally(by[w]), "students": len({r["person"] for r in by[w]})} for w in sorted(by)]


def topic_names(c: psycopg.Connection, subjects: set[str | None]) -> dict[str, str]:
    """The names of the topics from module 5, or those of the practice lesson until it is there."""
    names = {t["code"]: t["name"] for t in PRACTICE_TOPICS}
    for subject in sorted(s for s in subjects if s):
        for t in offers.ask("learning.topics", c, subject, stand_in=PRACTICE_TOPICS) or []:
            names[t["code"]] = t["name"]
    return names


def named(code: str, names: dict[str, str]) -> str:
    """A topic without a name gets one from its code, so that a page never shows a bare code: equations.two_step -> Equations: two step."""
    if code in names:
        return names[code]
    if not code:
        return "-"
    head, _, rest = code.partition(".")
    return f"{head.replace('_', ' ').capitalize()}: {rest.replace('_', ' ').replace('.', ', ')}" if rest else head.replace("_", " ").capitalize()


def subjects(c: psycopg.Connection) -> dict[str, str]:
    return {str(r["id"]): r["name"] for r in c.execute("select id, name from core.subject").fetchall()}


def topics_of_class(rows: list[dict], names: dict[str, str], subject_names: dict[str, str]) -> list[dict]:
    """For each topic: what the class answered, how many students are sure, on the way, need more practice, or have too few answers;
    whether it needs another explanation (PDF 8.2) or its goal is reached."""
    by = defaultdict(list)
    for r in rows:
        by[(r["subject"], r["topic"])].append(r)
    out = []
    for (subject, topic), found in by.items():
        per = defaultdict(list)
        for r in found:
            per[r["person"]].append(r)
        words = [word(level(x)) for x in per.values()]
        t = tally(found)
        enough = t["right"] + t["wrong"] >= TOO_FEW
        out.append({"code": topic, "name": named(topic, names), "subject": subject_names.get(subject or "", ""), **t, "students": len(per),
                    "sure": words.count("sure"), "on_the_way": words.count("on_the_way"), "more_practice": words.count("more_practice"), "too_few": words.count("too_few"),
                    "explain_again": enough and t["share"] < EXPLAIN, "reached": enough and t["share"] >= REACHED})
    return sorted(out, key=lambda x: (x["subject"], x["name"]))


def held(c: psycopg.Connection, classes: list[str], since: date | None = None, until: date | None = None) -> list[dict]:
    """The lessons that took place in these classes: begun, so ended or still running."""
    if not classes:
        return []
    return c.execute("""select s.id::text as id, s.class_id::text as class, s.subject_id::text as subject, s.teacher_id::text as teacher, k.name as class_name,
                               j.name as subject_name, coalesce(l.title, '') as lesson, s.started_at, s.ended_at, (s.started_at at time zone %(zone)s)::date as day,
                               to_char(s.started_at at time zone %(zone)s, 'HH24:MI') as starts,
                               coalesce(p.shown_name, '') as teacher_name
                        from core.session s join core.class k on k.id = s.class_id join core.subject j on j.id = s.subject_id
                        left join core.lesson l on l.id = s.lesson_id left join core.person p on p.id = s.teacher_id
                        where s.class_id = any(%(classes)s::uuid[]) and s.started_at is not null
                          and (%(since)s::date is null or (s.started_at at time zone %(zone)s)::date >= %(since)s::date)
                          and (%(until)s::date is null or (s.started_at at time zone %(zone)s)::date <= %(until)s::date)
                        order by s.started_at""", {"zone": zone(c), "classes": classes, "since": since, "until": until}).fetchall()


def present(c: psycopg.Connection, sessions: list[str]) -> dict[str, set[str]]:
    """Who was there: a student who joined a lesson (code, QR, seat, sign-in or the teacher's yes, module 2)."""
    there = defaultdict(set)
    for r in c.execute("select distinct session_id::text as session, person_id::text as person from core.event where kind = 'student.joined' and session_id = any(%s::uuid[])",
                       (sessions,)).fetchall():
        there[r["session"]].add(r["person"])
    return there


def doings(c: psycopg.Connection, people: list[str], since: date | None = None, until: date | None = None, sessions: list[str] | None = None) -> dict[str, dict[str, int]]:
    """For each student: hands raised, questions asked, homework done. With sessions: only in these lessons."""
    rows = c.execute("""select person_id::text as person, kind, count(*) as n from core.event
                        where kind in ('hand.raised', 'question.asked', 'homework.done') and person_id = any(%(people)s::uuid[])
                          and (%(since)s::date is null or (at at time zone %(zone)s)::date >= %(since)s::date)
                          and (%(until)s::date is null or (at at time zone %(zone)s)::date <= %(until)s::date)
                          and (%(sessions)s::uuid[] is null or session_id = any(%(sessions)s::uuid[]))
                        group by 1, 2""", {"zone": zone(c), "people": people, "since": since, "until": until, "sessions": sessions}).fetchall()
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"hands": 0, "questions": 0, "homework": 0})
    key = {"hand.raised": "hands", "question.asked": "questions", "homework.done": "homework"}
    for r in rows:
        out[r["person"]][key[r["kind"]]] = r["n"]
    return out


def lessons(found: list[dict], rows: list[dict], there: dict[str, set[str]], enrolled: dict[str, int]) -> list[dict]:
    """Each lesson with its results: who was there and what was answered (the quiz results of PDF 8.1)."""
    by = defaultdict(list)
    for r in rows:
        by[r["session"]].append(r)
    return [{"id": s["id"], "day": s["day"].isoformat(), "class": s["class_name"], "subject": s["subject_name"], "lesson": s["lesson"], "teacher": s["teacher_name"],
             "present": len(there.get(s["id"], ())), "enrolled": enrolled.get(s["class"], 0), **tally(by.get(s["id"], []))} for s in found]
