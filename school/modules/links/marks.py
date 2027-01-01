"""Marks that go back to where the school wants them: into the mark book of its own program (OneRoster), into the course in Moodle (LTI), into Classroom or Teams.

Only marks that the teacher gave out (learning.results), of one student each, as points of a quiz. They wait in links.mark and are sent at night, or at once when somebody presses the button.
What does not get through is tried again, later each time, and after some tries it stands on the page with its reason. A mark that was corrected goes once more.
What another program answers never changes a mark here.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel

from school import db, events
from school.offers import ask
from school.people import Person, need

from . import lti, oneroster, out, runs, sealed

router = APIRouter()
log = logging.getLogger("school.links")
TRIES = 6
AT_ONCE = 500
# What sends the marks of a place in Classroom or Teams; courses.py puts itself here: (c, the place, the marks) -> sends each, and raises NoAnswer for what does not work
ROOMS: list[Callable] = []


def collect(c: psycopg.Connection, school_id: str) -> int:
    """Writes down which marks have to go where. Only new ones and corrected ones."""
    rows = ask("learning.results", c, stand_in=[])
    if not rows:
        return 0
    book = c.execute("select 1 from links.source where marks_back and accepted_at is not null").fetchone()
    places: dict[str, list[str]] = {}
    for p in c.execute("select id::text, thing_id::text as quiz from links.place where what = 'quiz' and (marks_to <> '' or course_id is not null)").fetchall():
        places.setdefault(p["quiz"], []).append(p["id"])
    linked = {str(r["id"]) for r in c.execute("select coalesce(person_id, class_id) as id from links.outside where kind in ('person', 'class')").fetchall()}
    want = [(place, r["quiz"], r["person"], round(r["points"], 2), r["out_of"]) for r in rows if r["out_of"] > 0
            for place in [*places.get(r["quiz"], []), *([None] if book and r["person"] in linked and r["class"] in linked else [])]]
    n = 0
    for i in range(0, len(want), 1000):
        n += c.execute("""insert into links.mark (school_id, place_id, quiz_id, person_id, points, out_of) select %s, x.* from unnest(%s::uuid[], %s::uuid[], %s::uuid[], %s::numeric[], %s::numeric[]) as x(place, quiz, person, points, out_of)
                          on conflict (school_id, place_id, quiz_id, person_id) do update set points = excluded.points, out_of = excluded.out_of, state = 'waits', tries = 0, code = '', next_at = now()
                          where (links.mark.points, links.mark.out_of) <> (excluded.points, excluded.out_of)""", (school_id, *[list(x) for x in zip(*want[i:i + 1000])])).rowcount
    return n


def due(c: psycopg.Connection, where: str, *args) -> list[dict]:
    return c.execute(f"""select m.id::text, m.place_id::text, m.quiz_id::text as quiz, m.person_id::text as person, m.points::float8 as points, m.out_of::float8 as out_of from links.mark m join core.person p on p.id = m.person_id
                         where m.state = 'waits' and m.next_at <= now() and p.left_on is null and {where} order by m.next_at limit {AT_ONCE}""", args).fetchall()


def done(school_id: str, ids: list[str], code: str = "") -> None:
    if not ids:
        return
    with db.school_by_id(school_id) as c:
        if code:  # again after 10 minutes, then 20, 40, ...; after the last try it stands on the page
            c.execute("""update links.mark set tries = tries + 1, code = %s, state = case when tries + 1 >= %s then 'failed' else 'waits' end, next_at = now() + interval '10 minutes' * 2 ^ tries where id = any(%s::uuid[])""", (code, TRIES, ids))
        else:
            c.execute("update links.mark set state = 'sent', code = '', tries = 0, sent_at = now() where id = any(%s::uuid[])", (ids,))


def _code(e: Exception) -> str:
    return e.code if isinstance(e, out.NoAnswer) else "secret_locked" if isinstance(e, sealed.Locked) else "mistake"


def each(school_id: str, rows: list[dict], send: Callable[[dict], str | None]) -> None:
    """One after the other. What is wrong with the line or with our right stops all of them; what is wrong with one mark only that one. send may say why one does not go."""
    for n, r in enumerate(rows):
        try:
            done(school_id, [r["id"]], send(r) or "")
        except (out.NoAnswer, sealed.Locked) as e:
            code = _code(e)
            if code in ("said_no", "not_there"):
                done(school_id, [r["id"]], code)
            else:
                done(school_id, [x["id"] for x in rows[n:]], code)
                return


def _book(school_id: str) -> None:
    """Into the mark book of the school's own program: the quiz as a column of the class, each student a row."""
    with db.school_by_id(school_id) as c:
        rows = due(c, "m.place_id is null")
        if not rows or not c.execute("select 1 from links.source where marks_back and accepted_at is not null").fetchone():
            return
        line = runs.source(c).line()
        quizzes = {q["quiz"]: q for q in ask("learning.results", c, stand_in=[])}
        ids = {str(r["id"]): r["sid"] for r in c.execute("select coalesce(person_id, class_id) as id, sourced_id as sid from links.outside where kind in ('person', 'class')").fetchall()}
    made: set[str] = set()

    def send(r: dict) -> str | None:
        q = quizzes.get(r["quiz"])
        if not q or r["person"] not in ids or q["class"] not in ids:
            return "not_linked"
        at = f"uavatar-{r['quiz']}"
        if not made:
            line.put("categories", "uavatar-quiz", "category", {"title": "UAvatar quiz"})
        if r["quiz"] not in made:
            day = q["released_at"].strftime("%Y-%m-%dT%H:%M:%S.000Z")
            line.put("lineItems", at, "lineItem", {"title": q["title"], "assignDate": day, "dueDate": day, "class": {"sourcedId": ids[q["class"]], "type": "class"}, "category": {"sourcedId": "uavatar-quiz", "type": "category"},
                                                   "resultValueMin": 0, "resultValueMax": r["out_of"]})
            made.add(r["quiz"])
        line.put("results", f"{at}-{r['person']}", "result", {"lineItem": {"sourcedId": at, "type": "lineItem"}, "student": {"sourcedId": ids[r["person"]], "type": "user"}, "scoreStatus": "fully graded", "score": r["points"],
                                                              "scoreDate": q["released_at"].strftime("%Y-%m-%d")})
        return None

    each(school_id, rows, send)


def _courses(school_id: str) -> None:
    """Into the courses of Moodle, one pass for each of them."""
    with db.school_by_id(school_id) as c:
        programs = c.execute("select id::text, school_id::text, client_id, auth_url, token_url from links.lti where is_on and token_url <> '' and exists (select from links.place p where p.lti_id = links.lti.id)").fetchall()
    for p in programs:
        with db.school_by_id(school_id) as c:
            rows = due(c, "m.place_id in (select id from links.place where lti_id = %s and marks_to <> '')", p["id"])
            places = {r["id"]: r["marks_to"] for r in c.execute("select id::text, marks_to from links.place where lti_id = %s", (p["id"],)).fetchall()}
            subjects = {r["person"]: r["subject"] for r in c.execute("select person_id::text as person, subject from links.known where lti_id = %s", (p["id"],)).fetchall()}
            if not rows:
                continue
            try:
                token = lti.pass_for(c, p)
            except (out.NoAnswer, sealed.Locked) as e:
                token, why = "", _code(e)
        if not token:
            done(school_id, [r["id"] for r in rows], why)
            continue
        # who never came from that course is not known there by a name that we could write
        each(school_id, rows, lambda r: lti.send_mark(p, token, places[r["place_id"]], subjects[r["person"]], r["points"], r["out_of"]) if r["person"] in subjects else "not_known_there")


def send(school_id: str) -> None:
    with db.school_by_id(school_id) as c:
        collect(c, school_id)
    for part in (_book, _courses, *ROOMS):
        try:
            part(school_id)
        except Exception as e:  # noqa: BLE001 - one of them never stops the others
            log.error("marks could not be sent: %s", type(e).__name__)


def night(at: datetime) -> int:
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active' order by id").fetchall()]
    for sid in schools:
        send(sid)
    return len(schools)


class Marks(BaseModel):
    waits: int
    sent: int
    failed: int
    code: str  # of the newest that did not get through
    last: datetime | None


def _shown(c: psycopg.Connection) -> Marks:
    return Marks(**c.execute("""select count(*) filter (where state = 'waits') as waits, count(*) filter (where state = 'sent') as sent, count(*) filter (where state = 'failed') as failed, max(sent_at) as last,
                                 coalesce((select code from links.mark where code <> '' order by changed_at desc limit 1), '') as code from links.mark""").fetchone())


@router.get("/marks")
def marks(me: Person = need("school_admin")) -> Marks:
    with db.school(me) as c:
        return _shown(c)


@router.post("/marks/send")
def send_now(me: Person = need("school_admin")) -> Marks:
    """Everything that waits, also what was given up before."""
    with db.school(me) as c:
        c.execute("update links.mark set state = 'waits', tries = 0, next_at = now() where state = 'failed' or state = 'waits' and next_at > now()")
        events.audit(c, me, "marks.sent", me.school_id)
    send(me.school_id)
    with db.school(me) as c:
        return _shown(c)
