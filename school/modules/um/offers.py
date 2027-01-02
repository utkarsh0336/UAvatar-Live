"""What module um offers the others: ask("um.sign_rule", school_id, stand_in=None)."""
from __future__ import annotations

import psycopg

from school import db

from . import gate


def sign_rule(school_id: object) -> dict | None:
    """How much stricter a school wants the sign-in: {"shortest", "idle_minutes", "longest_hours"}; None: as UAvatar does it everywhere. At most five seconds old."""
    def look() -> dict:
        with db.door() as c:
            return c.execute("select shortest, idle_minutes, longest_hours from um.sign_rule where school_id = %s", (str(school_id),)).fetchone() or {}
    return gate.once(f"sign {school_id}", look) or None


def models() -> dict[str, str]:
    """Which models answer, speak, draw and recognise, by what they do: {"answers", "search", "ear en", "voice en", ..., "face", "pictures", "drawings", "camera"}. "none": nothing is set.
    safety/starts.py asks at every start and writes into the log which of them are others than the last time. Never a key and never an address."""
    from . import engines
    return engines.chosen()


def drop_duty(c: psycopg.Connection, person_id: object) -> None:
    """Somebody is no longer of the office: a role of the school's own goes with the rights."""
    c.execute("delete from um.duty_of where person_id = %s", (str(person_id),))


def whole_office(c: psycopg.Connection) -> bool:
    """Is there still somebody with all the rights of the office? Who has a role of the school's own does not count."""
    return bool(c.execute("""select 1 from core.role r join core.person p on p.id = r.person_id where r.role = 'school_admin' and p.left_on is null
                             and not exists (select from um.duty_of o where o.person_id = p.id) limit 1""").fetchone())


def whole(me) -> bool:
    """Has this person all the rights of the office (no role of the school's own)?"""
    return gate.duty_of(me) is None


def may_call(me, method: str, address: str) -> bool:
    duty = gate.duty_of(me)
    return duty is None or gate.duty_may(duty, method, address)


def may_open(me, path: str) -> bool:
    """Does a page of the School Master open for this person of the office? "/sm/plan"; the start page always."""
    duty = gate.duty_of(me)
    return duty is None or path.split("?")[0] == "/sm" or gate.SM_PAGES.get(path.split("?")[0]) in {*duty["sees"], *duty["changes"]}


def help_new(c: psycopg.Connection, person_id: object) -> int:
    """How many reports of this person have an answer of UAvatar that was not read yet."""
    return c.execute("select count(*) as n from um.ticket where person_id = %s and state = 'answered' and changed_at > seen_at", (str(person_id),)).fetchone()["n"]


def help_open(c: psycopg.Connection) -> int:
    """For UMaster (db.platform): how many reports of schools wait for an answer."""
    return c.execute("select count(*) as n from um.ticket where state = 'open'").fetchone()["n"]


def look_asked(c: psycopg.Connection) -> int:
    """How many questions of UAvatar for a closer look wait for the answer of this school."""
    return c.execute("select count(*) as n from um.asked where answer is null").fetchone()["n"]
