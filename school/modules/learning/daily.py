"""Own exercises go on by themselves: a student whose teacher said yes once gets new ones a week after the last ones, until the teacher switches it off.

Every hour between 15 and 20 o'clock of the school the service looks. New ones are given only if the last ones are over and their marks were given out by the
teacher: without them nothing new is known, and nothing may pile up. The day it is due has never more minutes than the school allows (own.py).
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from school import db
from school.offers import ask
from school.people import Person

log = logging.getLogger("school")
EVERY = 3600  # seconds between two looks
HOURS = range(15, 21)  # after school and before the night
PAUSE = timedelta(days=7)
_end = threading.Event()


def school(school_id: str, now: datetime) -> int:
    """Gives what is due in one school; the number of sets of exercises."""
    from . import own

    given = 0
    with db.school_by_id(school_id) as c:
        where = own.zone(c)
        if now.astimezone(where).hour not in HOURS or not ask("licences.allows", c, school_id, "quizzes", stand_in=True):
            return 0
        if ask("masters.no_school", c, now.astimezone(where).date(), stand_in=None) is not None:  # holidays: nobody gets exercises
            return 0
        # one look at a time, also with two services on one database
        if not c.execute("select pg_try_advisory_xact_lock(hashtext('learning.own'), hashtext(%s)) as mine", (school_id,)).fetchone()["mine"]:
            return 0
        groups = c.execute("""select o.class_id::text as class, o.subject_id::text as subject, array_agg(o.person_id::text) as people, (array_agg(o.by_id::text order by o.at desc))[1] as teacher
                              from learning.own_homework o join core.class k on k.id = o.class_id join core.year y on y.id = k.year_id
                              where o.is_on and o.by_id is not null and %s between y.starts_on and y.ends_on group by 1, 2""", (now.astimezone(where).date(),)).fetchall()
        for g in groups:
            last = c.execute("""select z.id, z.language, z.opened_at, z.state, z.released_at, z.due_at, exists (select from learning.answer a where a.quiz_id = z.id) as answered from learning.quiz z
                                where z.class_id = %s and z.subject_id = %s and z.kind = 'own' order by z.opened_at desc limit 1""", (g["class"], g["subject"])).fetchone()
            if last and (last["opened_at"] > now - PAUSE or (last["answered"] and not last["released_at"]) or (last["due_at"] and last["due_at"] > now and last["state"] == "open")):
                continue
            teacher = c.execute("""select p.id::text as id, p.shown_name from core.person p where p.id = %s and p.left_on is null
                                   and exists (select from core.class k where k.id = %s and (k.in_charge = p.id or exists (select from core.teaches t where t.class_id = k.id and t.person_id = p.id)))""",
                                (g["teacher"], g["class"])).fetchone()
            if not teacher:  # who said yes does not teach here any more: his follower decides anew
                continue
            day = own.next_day(c, g["class"], g["subject"])
            _, parts, _ = own.proposals(c, g["class"], g["subject"], day, last["language"] if last else None)
            chosen = {p: part for p, part in parts.items() if p in g["people"]}
            if chosen:
                me = Person(teacher["id"], "", teacher["shown_name"], frozenset({"teacher"}), school_id)
                own.make(c, me, g["class"], g["subject"], chosen, own.end_of(day, where), last["language"] if last else own.spoken(c, g["class"], g["subject"], None), "own")
                given += 1
    return given


def look(now: datetime | None = None) -> int:
    """All schools, one after the other; a fault in one never stops the others."""
    now, given = now or datetime.now(UTC), 0
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active'").fetchall()]
    for id in schools:
        try:
            given += school(id, now)
        except Exception:
            log.exception("learning: own exercises of a school could not be given")
    return given


def _run() -> None:
    while not _end.wait(EVERY if _run.looked else 120):  # the first look two minutes after the start, when the practice data is there
        _run.looked = True
        try:
            look()
        except Exception:
            log.exception("learning: the look for own exercises failed")


_run.looked = False


@asynccontextmanager
async def start(_):
    """SCHOOL_DAILY=0 leaves it out (the tests call `look` themselves)."""
    thread = None
    if os.environ.get("SCHOOL_DAILY", "1") != "0":
        _end.clear()
        thread = threading.Thread(target=_run, name="learning-daily", daemon=True)
        thread.start()
    yield
    _end.set()
    if thread:
        await asyncio.to_thread(thread.join, 5)
