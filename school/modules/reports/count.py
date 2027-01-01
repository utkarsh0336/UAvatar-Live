"""What was really learned, counted from core.event and from nothing else (tasks 6.1 and 6.2).

The rules, in the words that a parent reads on the page:
- One answer counts once. The same event twice is stored once (its id), and a student who answers the same question in the same lesson more
  than once (a retry, or a classroom box that sends again after a broken line) counts with his last answer only.
- The level of a topic: how many of the student's last ten marked answers in it were right. Fewer than five answers: "too few to say".
- A topic that a class answers right less than 6 times in 10 needs another explanation; 8 in 10 or more: the goal is reached.
- The trustee never sees a number that stands for fewer than ten students (build.py says how).
- A student belongs to a class from the start until the day he left the school (core.person.left_on): his answers, his lessons and his
  place in a lesson count for that time and never after. Who was there in a lesson is only counted among those who belonged to its class then.
- A lesson counts when it has ended, as on the start pages of module 17: while it runs, neither who is there nor what is answered, raised or asked in it.

Counting everything again from zero gives the same numbers: nothing here is kept, every report is counted from the events when it is asked for.
"""
from __future__ import annotations

import re
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, timedelta
from typing import Iterator

import psycopg

from school import offers

QUIZ_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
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
    """Every answer of these students, once: the last one of each question in each lesson (outside a lesson: in each quiz, or else each day).
    Subject and class come from the lesson; an answer outside a lesson (a quiz at home) names them itself (module 5), and one without a class
    (practice a student does for himself) has class None: it counts only in the student's own report.
    An answer to a quiz of module 5 is right or wrong only by the mark the teacher gave out (learning.marks: his word, also a later correction);
    until the marks of its quiz are given out it counts as answered and waiting, in every report."""
    if not people:
        return []
    once = "e.person_id, coalesce(e.session_id::text, e.data->>'quiz', ((e.at at time zone %(zone)s)::date)::text), coalesce(e.data->>'question', e.id::text)"
    rows = c.execute(f"""select distinct on ({once}) e.id::text as id, e.person_id::text as person, e.session_id::text as session, e.at,
                                (e.at at time zone %(zone)s)::date as day, coalesce(e.data->>'topic', '') as topic,
                                case e.data->>'right' when 'true' then true when 'false' then false end as right,
                                coalesce(s.subject_id::text, j.id::text, e.data->>'subject') as subject, coalesce(s.class_id::text, e.data->>'class') as class,
                                e.data->>'quiz' as quiz, e.data->>'question' as question
                         from core.event e left join core.session s on s.id = e.session_id join core.person p on p.id = e.person_id
                         left join core.subject j on j.school_id = e.school_id and j.code = e.data->>'subject'
                         where e.kind = 'answer.given' and e.person_id = any(%(people)s::uuid[])
                           and (p.left_on is null or (e.at at time zone %(zone)s)::date < p.left_on)
                           and (%(since)s::date is null or (e.at at time zone %(zone)s)::date >= %(since)s::date)
                           and (%(until)s::date is null or (e.at at time zone %(zone)s)::date <= %(until)s::date)
                           and (s.id is null or s.state = 'ended')
                         order by {once}, e.at desc, e.id desc""",
                     {"zone": zone(c), "people": people, "since": since, "until": until}).fetchall()
    # An answer that names no subject belongs to the subject whose answers ask about the same topic, if there is only one: not to a list "without a subject"
    # that repeats topics which stand under Mathematics again.
    known: dict[str, set] = {}
    for r in rows:
        if r["topic"] and r["subject"]:
            known.setdefault(r["topic"], set()).add(r["subject"])
    for r in rows:
        if not r["subject"] and len(known.get(r["topic"], ())) == 1:
            r["subject"] = next(iter(known[r["topic"]]))
    return given_out(c, people, rows)


def given_out(c: psycopg.Connection, people: list[str], rows: list[dict]) -> list[dict]:
    """The mark of an answer to a quiz: the one the teacher gave out, or none yet (waiting). Answers without a quiz keep the right of their event."""
    if not any(QUIZ_ID.match(r["quiz"] or "") for r in rows):
        return rows
    marks = {(m["person"], m["quiz"], m["question"]): m["right"] for m in offers.ask("learning.marks", c, people, stand_in=[]) or []}
    for r in rows:
        if QUIZ_ID.match(r["quiz"] or ""):  # a quiz of module 5 (by its id); one named by a title (practice of module 1) keeps the right of its event
            r["right"] = marks.get((r["person"], r["quiz"], r["question"]))
    return rows


def tally(rows: list[dict]) -> dict:
    """answers, right, wrong, waiting (for the teacher's mark in this app), paper (without a mark, and no page here to give one: a quiz on paper) and the
    share of right ones among the marked, or None without one. So an answer waits here only if it can also wait on the pages of the teacher (learning.to_mark)."""
    right, wrong = sum(r["right"] is True for r in rows), sum(r["right"] is False for r in rows)
    paper = sum(r["right"] is None and not QUIZ_ID.match(r.get("quiz") or "") for r in rows)
    return {"answers": len(rows), "right": right, "wrong": wrong, "waiting": len(rows) - right - wrong - paper, "paper": paper, "share": round(right / (right + wrong), 2) if right + wrong else None}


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


def levels(c: psycopg.Connection, student_id: str, subject: str | None = None) -> dict:
    """The offer reports.levels: {topic code: {"level": 0 to 1, "answers": n}}; a topic with fewer than five marked answers is missing. With `subject` (an id) only its topics."""
    by_topic = defaultdict(list)
    for r in answers(c, [str(student_id)]):
        if r["topic"] and (subject is None or r["subject"] == subject):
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


# The language of the page (or of the file for Excel) that asked for a report: the names of subjects and topics are said in it, as on the pages of module 5.
LANGUAGE: ContextVar[str] = ContextVar("reports_language", default="en")
SUBJECT_NAMES = {"Mathematics": {"he": "מתמטיקה", "ar": "الرياضيات"}, "Science": {"he": "מדעים", "ar": "العلوم"},
                 "English": {"he": "אנגלית", "ar": "الإنجليزية"}, "History": {"he": "היסטוריה", "ar": "التاريخ"}}  # the same as learning.subject.* of module 5


@contextmanager
def speaking(language: str) -> Iterator[None]:
    """with count.speaking("he"): the report built inside names its subjects and topics in Hebrew."""
    token = LANGUAGE.set(language)
    try:
        yield
    finally:
        LANGUAGE.reset(token)


def subject_name(name: str) -> str:
    return SUBJECT_NAMES.get(name, {}).get(LANGUAGE.get(), name)


def topic_names(c: psycopg.Connection, subjects: set[str | None]) -> dict[str, str]:
    """The names of the topics from module 5 in the language of the page, or those of the practice lesson until it is there."""
    names = {t["code"]: t["name"] for t in PRACTICE_TOPICS}
    for subject in sorted(s for s in subjects if s):
        for t in offers.ask("learning.topics", c, subject, language=LANGUAGE.get(), stand_in=PRACTICE_TOPICS) or []:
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
    return {str(r["id"]): subject_name(r["name"]) for r in c.execute("select id, name from core.subject").fetchall()}


def topics_of_class(rows: list[dict], names: dict[str, str], subject_names: dict[str, str]) -> list[dict]:
    """For each topic: what the class answered, how many students are sure, on the way, need more practice, or have too few answers;
    whether it needs another explanation or its goal is reached."""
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
    """The lessons that took place in these classes: begun and ended. One that still runs is not there yet. A class belongs to one school year: what is older is not a lesson of it."""
    if not classes:
        return []
    found = c.execute("""select s.id::text as id, s.class_id::text as class, s.subject_id::text as subject, s.teacher_id::text as teacher, k.name as class_name,
                               j.name as subject_name, coalesce(l.title, '') as lesson, s.started_at, s.ended_at, (s.started_at at time zone %(zone)s)::date as day,
                               to_char(s.started_at at time zone %(zone)s, 'HH24:MI') as starts,
                               coalesce(p.shown_name, '') as teacher_name
                        from core.session s join core.class k on k.id = s.class_id join core.subject j on j.id = s.subject_id
                        left join core.lesson l on l.id = s.lesson_id left join core.person p on p.id = s.teacher_id left join core.year y on y.id = k.year_id
                        where s.class_id = any(%(classes)s::uuid[]) and s.started_at is not null and s.state = 'ended'
                          and (y.starts_on is null or (s.started_at at time zone %(zone)s)::date >= y.starts_on)
                          and (%(since)s::date is null or (s.started_at at time zone %(zone)s)::date >= %(since)s::date)
                          and (%(until)s::date is null or (s.started_at at time zone %(zone)s)::date <= %(until)s::date)
                        order by s.started_at""", {"zone": zone(c), "classes": classes, "since": since, "until": until}).fetchall()
    return [{**s, "subject_name": subject_name(s["subject_name"])} for s in found]


def members(c: psycopg.Connection, classes: list[str]) -> list[dict]:
    """Everybody who sits or sat in these classes, also who has left the school since: class, person, name, uid, left_on."""
    if not classes:
        return []
    return c.execute("""select x.class_id::text as class, p.id::text as person, p.uid, p.given_name, p.family_name, p.shown_name, p.left_on
                        from core.class_student x join core.person p on p.id = x.person_id
                        where x.class_id = any(%s::uuid[]) and p.kind = 'student'""", (classes,)).fetchall()


def belongs(member: dict, day: date) -> bool:
    """In the class on this day: he has not left the school before it, or not at all."""
    return member["left_on"] is None or day < member["left_on"]


def expected(lesson: dict, people: list[dict]) -> set[str]:
    """The students who belonged to the class of this lesson on its day: the places of the lesson."""
    return {m["person"] for m in people if m["class"] == lesson["class"] and belongs(m, lesson["day"])}


def present(c: psycopg.Connection, sessions: list[str]) -> dict[str, set[str]]:
    """Who joined a lesson (code, QR, seat, sign-in or the teacher's yes, module 2). Count it only together with expected():
    who was there is who joined among those who belonged to the class then, so that there are never more than places."""
    there = defaultdict(set)
    for r in c.execute("select distinct session_id::text as session, person_id::text as person from core.event where kind = 'student.joined' and session_id = any(%s::uuid[])",
                       (sessions,)).fetchall():
        there[r["session"]].add(r["person"])
    return there


def places(found: list[dict], people: list[dict], there: dict[str, set[str]]) -> dict[str, tuple[set[str], set[str]]]:
    """For each lesson: (the students expected, those of them who were there)."""
    out = {}
    for s in found:
        places_ = expected(s, people)
        out[s["id"]] = (places_, there.get(s["id"], set()) & places_)
    return out


def doings(c: psycopg.Connection, people: list[str], since: date | None = None, until: date | None = None, classes: list[str] | None = None) -> dict[str, dict[str, int]]:
    """For each student: hands raised, questions asked, homework done. With classes: only hands and questions in the lessons of these classes,
    and only homework that names one of them (data.class, or the lesson it came from); without: everything of the student."""
    rows = c.execute("""select e.person_id::text as person, e.kind, count(*) as n from core.event e left join core.session s on s.id = e.session_id
                        join core.person p on p.id = e.person_id
                        where e.kind in ('hand.raised', 'question.asked', 'homework.done') and e.person_id = any(%(people)s::uuid[])
                          and (%(since)s::date is null or (e.at at time zone %(zone)s)::date >= %(since)s::date)
                          and (%(until)s::date is null or (e.at at time zone %(zone)s)::date <= %(until)s::date)
                          and (p.left_on is null or (e.at at time zone %(zone)s)::date < p.left_on) and (s.id is null or s.state = 'ended')
                          and (%(classes)s::uuid[] is null or s.class_id = any(%(classes)s::uuid[])
                               or (e.kind = 'homework.done' and e.data->>'class' = any(%(classes)s::text[])))
                        group by 1, 2""", {"zone": zone(c), "people": people, "since": since, "until": until, "classes": classes}).fetchall()
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"hands": 0, "questions": 0, "homework": 0})
    key = {"hand.raised": "hands", "question.asked": "questions", "homework.done": "homework"}
    for r in rows:
        out[r["person"]][key[r["kind"]]] = r["n"]
    return out


def homework_given(c: psycopg.Connection, classes: list[str], since: date | None = None, until: date | None = None) -> bool:
    """Whether these classes had any homework in this time. Without it a report leaves the number out: "0 done" would say that a child did not do what nobody gave."""
    return c.execute("""select exists (select from core.event e left join core.session s on s.id = e.session_id where e.kind = 'homework.done'
                          and (s.class_id = any(%(classes)s::uuid[]) or e.data->>'class' = any(%(classes)s::text[]))
                          and (%(since)s::date is null or (e.at at time zone %(zone)s)::date >= %(since)s::date)
                          and (%(until)s::date is null or (e.at at time zone %(zone)s)::date <= %(until)s::date)) as given""",
                     {"zone": zone(c), "classes": classes, "since": since, "until": until}).fetchone()["given"]


def at_home(rows: list[dict]) -> dict:
    """The answers outside a lesson that belong to a class (quizzes at home): one more line under the lessons, so that lessons and home add up to the total."""
    return tally([r for r in rows if r["session"] is None and r["class"] is not None])


def lessons(found: list[dict], rows: list[dict], seats: dict[str, tuple[set[str], set[str]]]) -> list[dict]:
    """Each lesson with its results: who was there and what was answered (the results of its quiz questions)."""
    by = defaultdict(list)
    for r in rows:
        by[r["session"]].append(r)
    return [{"id": s["id"], "day": s["day"].isoformat(), "class": s["class_name"], "subject": s["subject_name"], "lesson": s["lesson"], "teacher": s["teacher_name"],
             "present": len(seats[s["id"]][1]), "enrolled": len(seats[s["id"]][0]), **tally(by.get(s["id"], []))} for s in found]
