"""What a licence allows. The one place that decides it: the service of module 12 and its offers both ask here.

- A school with a current licence may start lessons with the avatar, up to the hours of its plan this month, and add students up to its seats.
- A licence that has ended closes new lessons and new students. Old data, reports and the export stay open: nothing here ever closes them.
- A function of the switch list works only when the plan has it (where a plan decides) and UAvatar switched it on for the school. No row: off.
- Practice only: a school that never had a licence (the practice schools of the tests) may work, except for what stays off until it is switched on, and for what UAvatar
  switched off by hand. A server refuses it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import psycopg

from school.offers import ask
from school.settings import practice


@dataclass(frozen=True)
class Function:
    module: int  # the module that asks for it
    in_plan: bool  # a plan says whether it is in it
    guarded: bool  # off until switched on, also in practice: it costs money, sees the class, opens a door, or moves a right


# Every switch of a school, all off until somebody switches them on (task 12.2).
SWITCHES: dict[str, Function] = {
    "quizzes": Function(5, True, False),
    "reports": Function(6, True, False),
    "offline": Function(9, True, False),
    "assistant": Function(2, True, False),  # the AI teacher answers the questions of a class (module 2). Off: every question goes to the human teacher, and the lesson goes on
    "camera": Function(10, True, True),  # counts people and raised hands; the school itself switches it on as well (module 10)
    "api": Function(11, True, True),  # keys for other programs (module 11)
    "avatars": Function(19, True, False),  # teachers and the office make avatars of their own (module 19)
    "knowledge_office": Function(4, False, True),  # the office of the school decides what its avatars know (PDF 2.3); the owner's decision: later
}
IN_PLAN = [k for k, f in SWITCHES.items() if f.in_plan]
# The owner's decision of 27 December 2026: only UAvatar decides what an avatar knows. This switch cannot be switched on until he gives the right to the school office;
# then module 4 asks licences.switched(c, school_id, "knowledge_office") in rights.may_manage_knowledge, and this line goes.
WAITS_FOR_OWNER = {"knowledge_office"}
WHATS = ("session", "student", *SWITCHES)
ENDING_DAYS = 30  # "ends soon" this many days before the end


KEEP_DAYS_STAND_IN = 365


def keep_days() -> int:
    """How long old data stays open after a licence has ended: the owner decides it (module 14 keeps the number). Until then its stand-in."""
    return int(ask("safety.keep_days", "licence_ended", stand_in=KEEP_DAYS_STAND_IN))


def keep_days_decided() -> bool:
    """False as long as the number is only a proposal (module 14, until the owner and a lawyer have said yes): the pages then say so, and never show 365 days as a fact."""
    return ask("safety.keep_decided", "licence_ended", stand_in=False)


def state_of(starts_on: date | None, ends_on: date | None, ended_on: date | None, today: date) -> str:
    """none, future, active, ending or ended."""
    if starts_on is None or ends_on is None:
        return "none"
    end = ended_on or ends_on
    if today < starts_on:
        return "future"
    if today > end:
        return "ended"
    return "ending" if (end - today).days < ENDING_DAYS else "active"


def open_until(ends_on: date, ended_on: date | None) -> date:
    return (ended_on or ends_on) + timedelta(days=keep_days())


# "Today" is the day of the school, in its own time zone: a licence that ends on 26 December runs in New York until midnight in New York, wherever the database is.
LICENCE = """select l.id, l.school_id, l.plan_id, p.code as plan_code, p.name as plan_name, p.functions, p.hours_month, l.starts_on, l.ends_on, l.ended_on, l.seats, l.note,
                    d.today, (l.starts_on <= d.today and d.today <= coalesce(l.ended_on, l.ends_on)) as now_
             from licences.licence l join licences.plan p on p.id = l.plan_id join core.school s on s.id = l.school_id
             cross join lateral (select (now() at time zone s.time_zone)::date as today) d"""
# The first moment of this month of the school, as a point in time.
MONTH_START = "date_trunc('month', now() at time zone s.time_zone) at time zone s.time_zone"


def licence(c: psycopg.Connection, school_id: object) -> dict[str, Any] | None:
    """The licence that counts today: the current one, otherwise the newest that has begun, otherwise the next one."""
    return c.execute(f"""{LICENCE} where l.school_id = %s
                         order by (l.starts_on <= d.today and d.today <= coalesce(l.ended_on, l.ends_on)) desc, (l.starts_on <= d.today) desc, l.starts_on desc limit 1""",
                     (str(school_id),)).fetchone()


def today(c: psycopg.Connection, school_id: object) -> Any:
    """The day of the school, in its own time zone."""
    return c.execute("select (now() at time zone s.time_zone)::date as d from core.school s where s.id = %s", (str(school_id),)).fetchone()["d"]


def switched(c: psycopg.Connection, school_id: object, key: str) -> bool:
    if key not in SWITCHES:
        raise ValueError(f"There is no switch {key}. Known: {', '.join(SWITCHES)}")
    return bool(_said(c, school_id, key))


def _said(c: psycopg.Connection, school_id: object, key: str) -> bool | None:
    """What UAvatar has said about this switch: on, off, or nothing yet (None)."""
    row = c.execute("select is_on from licences.switch where school_id = %s and key = %s", (str(school_id), key)).fetchone()
    return row["is_on"] if row else None


def students(c: psycopg.Connection, school_id: object) -> int:
    """Only with a connection of the school itself: UAvatar's own role sees no person."""
    return c.execute("select count(*) as n from core.person where school_id = %s and kind = 'student' and left_on is null", (str(school_id),)).fetchone()["n"]


def minutes_this_month(c: psycopg.Connection, school_id: object) -> int:
    """Minutes of lessons with the avatar in this month of the school (its own time zone)."""
    return c.execute(f"""select coalesce(round(sum(extract(epoch from (coalesce(x.ended_at, least(now(), x.started_at + interval '4 hours')) - x.started_at)) / 60)), 0)::int as n
                         from core.session x join core.school s on s.id = x.school_id where x.school_id = %s and x.started_at >= {MONTH_START}""", (str(school_id),)).fetchone()["n"]


def allows(c: psycopg.Connection, school_id: object, what: str) -> bool:
    """`c` is a connection of that school (db.school or db.school_by_id). True for session, student and each key of SWITCHES."""
    if what not in WHATS:
        raise ValueError(f"licences.allows knows {', '.join(WHATS)}, not {what}")
    function = SWITCHES.get(what)
    if function and function.guarded and not switched(c, school_id, what):
        return False
    found = licence(c, school_id)
    if found is None:
        return practice() and not (function and _said(c, school_id, what) is False)  # a practice school without any licence; a server never lets it in
    if not found["now_"]:
        return False  # ended, or not begun yet: no new lesson, no new student, no function. Old data stays open.
    if function:
        return (not function.in_plan or what in found["functions"]) and switched(c, school_id, what)
    if what == "student":
        return students(c, school_id) < found["seats"]
    return found["hours_month"] is None or minutes_this_month(c, school_id) < found["hours_month"] * 60


# The common way to ask: which calls belong to a function of the plan. The door of the service (um/gate.py) asks it before every call of a school, so that no module forgets it.
# (beginning of the address, the function, the kinds of call that are closed without it). A module that asks by itself, closer to its work, does not stand here: quizzes (5), camera (10), api (11),
# the lesson itself and the answers of the AI teacher (2). `/reports/excel` is the school's own data on its way out: it stays open whatever the plan says.
# An ended licence closes no reading of what is there. NEW: what is read there is something new for the school (a package for a class without internet), so it closes that too.
# Of a classroom box only the packages stand here. What happened in its classes always comes up (/box/centre/up), and what it may no longer hold always goes down (/box/centre/down).
READS, WRITES, ALL, NEW = ("GET", "HEAD"), ("POST", "PUT", "PATCH", "DELETE"), ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"), ("GET", "HEAD", "new")
CALLS: list[tuple[str, str, tuple[str, ...]]] = [("/reports", "reports", ALL), ("/reports/excel", "", ()), ("/box/boxes", "offline", ("POST",)), ("/box/centre/lessons", "offline", NEW),
                                                 ("/box/centre/file", "offline", NEW), ("/studio", "avatars", WRITES)]
ALWAYS = re.compile(r"/box/boxes/[^/]+/block")  # a stolen box can be blocked whatever the plan says
# The pages of a menu that show nothing without the function (menu.ts).
PAGES: dict[str, dict[str, tuple[str, ...]]] = {"reports": {"sm": ("reports",), "te": ("reports", "tips"), "st": ("progress",)}, "quizzes": {"te": ("quiz",), "st": ("quiz",)}}


def closed(c: psycopg.Connection, school_id: object, key: str) -> bool:
    """Is this function missing in the plan that runs, or switched off? A licence that has ended closes nothing that is there already: what somebody reads stays open, and `no_new` asks for the rest."""
    if allows(c, school_id, key):
        return False
    found = licence(c, school_id)
    return found is None or found["now_"] or found["starts_on"] > found["today"]


def call_of(method: str, address: str) -> tuple[str, bool] | None:
    """(the function of the plan that this call belongs to, whether an ended licence closes it); None: to none, and it is open. It asks no database."""
    fits = [x for x in CALLS if address == x[0] or address.startswith(x[0] + "/")]
    _, key, kinds = max(fits, key=lambda x: len(x[0]), default=("", "", ()))
    if not key or method not in kinds or ALWAYS.fullmatch(address):
        return None
    return key, method not in READS or "new" in kinds


def refusal(c: psycopg.Connection, school_id: object, method: str, address: str) -> tuple[str, str] | None:
    """(code, function) when this call is closed for the school; None: go on."""
    if not (call := call_of(method, address)) or allows(c, school_id, call[0]):
        return None
    if closed(c, school_id, call[0]):
        return "not_in_plan", call[0]
    return ("licence_over", call[0]) if call[1] else None


def no_new_student(c: psycopg.Connection, school_id: object) -> str:
    """Why one more student cannot be added now: "" (there is room), "no_seats" or "licence_over". Two who add somebody at the same moment wait for each other."""
    c.execute("select pg_advisory_xact_lock(hashtextextended('licences.seats' || %s, 0))", (str(school_id),))
    if allows(c, school_id, "student"):
        return ""
    found = licence(c, school_id)
    return "no_seats" if found and found["now_"] else "licence_over"


def summary(c: psycopg.Connection, school_id: object) -> dict[str, Any]:
    """For the start pages of other modules: the state of the licence of this school, without a price."""
    found = licence(c, school_id)
    if found is None:
        return {"state": "none", "plan": "", "until": None, "seats": 0, "students": students(c, school_id), "open_until": None, "days": None, "practice": practice()}
    return {"state": state_of(found["starts_on"], found["ends_on"], found["ended_on"], found["today"]), "plan": found["plan_name"], "until": found["ended_on"] or found["ends_on"],
            "seats": found["seats"], "students": students(c, school_id), "open_until": open_until(found["ends_on"], found["ended_on"]), "days": ((found["ended_on"] or found["ends_on"]) - found["today"]).days, "practice": practice()}
