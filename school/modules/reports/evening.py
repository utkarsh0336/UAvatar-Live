"""The report of the day goes up by itself (task 6.4): in the evening, at the time of the school, from every teacher to the class in charge and from there to the principal.

Until now somebody had to press a button for it; who wants to add a note still does, before or after. The report itself is never kept: it is counted whenever it is opened
(build.day), so a lesson that ends later is in it too. What is kept is that it went up, with the mark that nobody pressed the button (`by_itself`). The trustee reads the totals of a
day when it is over, as before, and no group under ten.

With it every teacher has one short page of his own day: what was taught, which questions wait for him, who was not there, what was not finished, and what needs a look before the
next lesson. It is there when his report is up, and like the report it is never kept: what has been answered meanwhile does not wait any more. It stays inside the school.

A day is not lost when this service was off in the evening: it is made up for at the next look, before the next school day begins. A day off in the calendar of the school stays quiet.

    GET/PUT /reports/evening        at what time, or not at all (the office)
    GET     /reports/evening/page   my short page of the last day, or of another one that I taught on
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time, timedelta

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel

from school import db, events
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import build, count

router = APIRouter()
log = logging.getLogger("school")
EVERY = 600  # seconds between two looks
USUAL = time(18, 0)
LATE = 4  # days: for longer a day that was missed is not made up for (days off do not count), and its page does not wait in the bell
ITSELF = "00000000-0000-0000-0000-000000000000"  # the log says "by itself"
_end = threading.Event()


class Evening(BaseModel):
    at: str = USUAL.strftime("%H:%M")
    on: bool = True


def setting(c: psycopg.Connection) -> Evening:
    row = c.execute("select starts, is_on from reports.evening").fetchone()
    return Evening(at=row["starts"].strftime("%H:%M"), on=row["is_on"]) if row else Evening()


@router.get("/evening")
def read(me: Person = need("teacher", "school_admin")) -> Evening:
    with db.school(me) as c:
        return setting(c)


@router.put("/evening")
def choose(new: Evening, me: Person = need("school_admin")) -> Evening:
    try:
        at = time.fromisoformat(new.at)
    except ValueError:
        at = time(0)
    if not time(12, 0) <= at <= time(23, 0):
        raise Refused(422, "Choose a time between 12:00 and 23:00.", code="wrong_hour")
    with db.school(me) as c:
        c.execute("insert into reports.evening (school_id, starts, is_on) values (%s, %s, %s) on conflict (school_id) do update set starts = excluded.starts, is_on = excluded.is_on", (me.school_id, at, new.on))
        events.audit(c, me, "report.evening", "", at=at.strftime("%H:%M"), kind="on" if new.on else "off")
        return setting(c)


def school(school_id: str, now: datetime) -> int:
    """Lets the reports of this day go up in one school, and those of the day before if nobody was there to do it; how many. Who sent his own by hand keeps it, with its note."""
    with db.school_by_id(school_id) as c:
        want = setting(c)
        clock = c.execute("select %s::timestamptz at time zone %s as at", (now, count.zone(c))).fetchone()["at"]
        if not want.on or not ask("licences.allows", c, school_id, "reports", stand_in=True) or ask("masters.no_school", c, clock.date(), stand_in=None) is not None:
            return 0
        classes = [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
        days = [_missed(c, clock.date(), want), clock.date() if clock.time() >= time.fromisoformat(want.at) else None]
        return sum(_up(c, school_id, day, count.held(c, classes, day, day)) for day in days if day)


def _missed(c: psycopg.Connection, today: date, want: Evening) -> date | None:
    """The last day with lessons before today, as long as no other school day lies between them (a weekend, the holidays), and only if the office had it on by then."""
    day = c.execute("""select max((started_at at time zone %(z)s)::date) as last from core.session where state = 'ended'
                       and started_at < %(today)s::timestamp at time zone %(z)s and started_at > %(today)s::timestamp - interval '60 days'""", {"z": count.zone(c), "today": today}).fetchone()["last"]
    between = [day + timedelta(days=n) for n in range(1, (today - day).days)] if day else []
    if not day or (between and ask("masters.planned", c, between[0], between[-1], stand_in=[])) or sum(ask("masters.no_school", c, d, stand_in=None) is None for d in between) > LATE:
        return None
    changed = c.execute("select changed_at > (%s::date + %s::time) at time zone %s as later from reports.evening", (day, want.at, count.zone(c))).fetchone()
    return None if changed and changed["later"] else day


def _up(c: psycopg.Connection, school_id: str, day: date, held: list[dict]) -> int:
    if not held:
        return 0
    teachers = {s["teacher"] for s in held if s["teacher"]}
    in_charge = {r["person"] for r in c.execute("select distinct in_charge::text as person from core.class where id = any(%s::uuid[]) and in_charge is not null", (sorted({s["class"] for s in held}),)).fetchall()}
    principal = c.execute("""select p.id::text as person from core.person p join core.role r on r.person_id = p.id where r.role = 'school_admin' and p.left_on is null
                             order by r.position = 'principal' desc, p.id limit 1""").fetchone()
    rows = [("teacher", p) for p in teachers] + [("class", p) for p in in_charge] + ([("school", principal["person"])] if principal else [])
    new = [level for level, p in rows if c.execute("""insert into reports.sent (school_id, day, level, person_id, by_itself) select %(s)s, %(day)s, %(level)s, %(p)s, true
                                                      where %(level)s <> 'school' or not exists (select from reports.sent x where x.day = %(day)s and x.level = 'school')
                                                      on conflict (school_id, day, level, person_id) do nothing""", {"s": school_id, "day": day, "level": level, "p": p}).rowcount]
    if new:
        events.audit(c, Person(ITSELF, "", "", frozenset(), school_id), "report.evening_made", day.isoformat(), n=new.count("teacher"))
    return len(new)


def page(c: psycopg.Connection, me: Person, on: date | None = None) -> dict | None:
    """My day in three to seven lines, counted now: None before the report of that day is up. What is not known (nobody joined, no timetable) is left out, never guessed."""
    made = c.execute("""select day, at, by_itself from reports.sent where level = 'teacher' and person_id = %s and (%s::date is null or day = %s::date) order by day desc limit 1""",
                     (me.id, on, on)).fetchone()
    if not made:
        return None
    day = made["day"]
    report = build.day(c, me, day, "teacher")
    if not report["lessons"]:
        return None
    lessons, left = report["lessons"], ask("classroom.left_over", c, me, [x["id"] for x in report["lessons"]], stand_in={})
    away: dict[str, set[str]] = {}  # for each class who was in none of its lessons of this day. Nobody joined a lesson: then nobody knows who was not there
    for x in lessons:
        if x["present"]:
            away[x["class"]] = away.get(x["class"], set(x["missing"])) & set(x["missing"])
    stopped = [{"class": x["class"], "subject": x["subject"], "lesson": x["lesson"], "starts": x["starts"], "why": "stopped", "steps": left[x["id"]]["steps"], "of": left[x["id"]]["of"]}
               for x in lessons if x["id"] in left and left[x["id"]]["steps"] < left[x["id"]]["of"]]
    not_over = c.execute("""select k.name as class, j.name as subject, coalesce(l.title, '') as lesson, to_char(coalesce(s.started_at, s.planned_at) at time zone %(z)s, 'HH24:MI') as starts,
                                   case when s.started_at is null then 'not_begun' else 'not_ended' end as why, 0 as steps, 0 as of
                            from core.session s join core.class k on k.id = s.class_id join core.subject j on j.id = s.subject_id left join core.lesson l on l.id = s.lesson_id
                            where s.teacher_id = %(me)s and s.state <> 'ended' and (coalesce(s.started_at, s.planned_at) at time zone %(z)s)::date = %(day)s
                              and coalesce(s.started_at, s.planned_at) < now() order by 4, 1""", {"z": report["period"]["zone"], "me": me.id, "day": day}).fetchall()
    again = {(x["class"], e["code"]): {"class": x["class"], "class_id": x["class_id"], "topic": e["code"], "name": e["name"]} for x in lessons for e in x["explain_again"]}
    return {"practice": report["practice"], "day": day.isoformat(), "at": made["at"].isoformat(), "zone": report["period"]["zone"], "by_itself": made["by_itself"],
            "taught": [{k: x[k] for k in ("class", "subject", "lesson", "starts", "present", "enrolled")} for x in lessons],
            "questions": [{"session": x["id"], "class": x["class"], **q} for x in lessons for q in left.get(x["id"], {"questions": []})["questions"]],
            "missing": [{"name": name, "class": k} for k in sorted(away) for name in sorted(away[k], key=str.casefold)],
            "unknown": sorted({x["class"] for x in lessons if x["enrolled"]} - set(away)),
            "unfinished": stopped + [{**r, "subject": count.subject_name(r["subject"])} for r in not_over], "to_mark": ask("learning.to_mark", c, me.id, stand_in=0),
            "again": list(again.values()), "next": _next(c, me, day)}


def _next(c: psycopg.Connection, me: Person, day: date) -> dict | None:
    """My first lesson after this day as it really takes place: after the weekend, after the holidays. "lesson": what is prepared for it, or ""."""
    found = next(iter(ask("masters.planned", c, day + timedelta(days=1), day + timedelta(days=21), person_id=me.id, stand_in=[])), None)
    if not found:
        return None
    ready = c.execute("""select coalesce(l.title, '') as title from core.session s left join core.lesson l on l.id = s.lesson_id
                         where s.teacher_id = %s and s.class_id = %s and s.state = 'planned' and s.planned_at = (%s::date + %s::time) at time zone %s limit 1""",
                      (me.id, found["class_id"], found["day"], found["at"], count.zone(c))).fetchone()
    return {"day": found["day"].isoformat(), "at": found["at"], "class": found["class_name"], "subject": count.subject_name(found["subject"]), "lesson": ready["title"] if ready else ""}


@router.get("/evening/page")
def my_page(on: date | None = None, language: Language = "en", me: Person = need("teacher")) -> dict:
    """{"page": my short page, or null while there is none, "evening": when it comes}. It names who was not there: each reading goes into the log, and takes it out of the bell."""
    with db.school(me) as c, count.speaking(language):
        mine = page(c, me, on)
        if mine:
            build.looked(c, me, f"evening {mine['day']}", "day")
        return {"page": mine, "evening": setting(c).model_dump()}


def waiting(c: psycopg.Connection, me: Person) -> int:
    """1: the newest page is there since the last days and was not opened yet. Who sent his report by hand hears of it at the hour of the office, like everybody."""
    want = setting(c)
    return c.execute("""select count(*) as n from (select day, at, by_itself from reports.sent where level = 'teacher' and person_id = %(me)s order by day desc limit 1) m
                        where (m.by_itself or (%(on)s and now() >= (m.day + %(hour)s::time) at time zone %(zone)s)) and m.at > now() - %(late)s * interval '1 day' and not exists
                          (select from core.audit a where a.person_id = %(me)s and a.what = 'report.read' and a.target = 'evening ' || m.day)""",
                     {"me": me.id, "late": LATE, "on": want.on, "hour": want.at, "zone": count.zone(c)}).fetchone()["n"]


def look(now: datetime | None = None) -> int:
    """All schools, one after the other; a fault in one never stops the others."""
    now, sent = now or datetime.now(UTC), 0
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active'").fetchall()]
    for id in schools:
        try:
            sent += school(id, now)
        except Exception:
            log.exception("reports: the reports of the day of a school could not go up")
    return sent


def _run() -> None:
    while not _end.wait(EVERY if _run.looked else 120):  # soon after the start: the evening before may be missing
        _run.looked = True
        try:
            look()
        except Exception:
            log.exception("reports: the look for the reports of the day failed")


_run.looked = False


@asynccontextmanager
async def start(_):
    """SCHOOL_DAILY=0 leaves it out (the tests call `look` themselves)."""
    thread = None
    if os.environ.get("SCHOOL_DAILY", "1") != "0":
        _end.clear()
        thread = threading.Thread(target=_run, name="reports-evening", daemon=True)
        thread.start()
    yield
    _end.set()
    if thread:
        await asyncio.to_thread(thread.join, 5)
