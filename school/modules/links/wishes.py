"""Which school asked for which link that is not there yet: Google, Microsoft, digital books, one sign-in, Moodle, other learning programs. Written down here, sent nowhere.

    GET    /links/wishes          UAvatar: of all schools; the office of a school: its own
    PUT    /links/wishes/{kind}   on the list; DELETE takes it off
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from school import db, events
from school.people import Person, need

router = APIRouter()
Kind = Literal["google", "teams", "books", "signin", "moodle", "lti"]


class Wish(BaseModel):
    kind: Kind
    school_id: UUID
    school: str
    at: datetime


@router.get("/wishes")
def wishes(me: Person = need("school_admin", "platform_admin")) -> list[Wish]:
    from .api import _admin_ok
    _admin_ok(me)
    ids = [me.school_id]
    if not me.is_a("school_admin"):
        with db.platform() as c:
            ids = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active' order by name").fetchall()]
    found: list[Wish] = []
    for id in ids:
        with db.school_by_id(id) as c:
            found += c.execute("select w.kind, w.school_id, s.name as school, w.at from links.wish w join core.school s on s.id = w.school_id order by w.at").fetchall()
    return found


@router.put("/wishes/{kind}")
def wish(kind: Kind, school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> list[Wish]:
    from .api import office
    with office(me, school) as (c, who):
        if c.execute("insert into links.wish (school_id, kind, by_name) values (%s, %s, %s) on conflict do nothing returning id", (who.school_id, kind, me.name)).fetchone():
            events.audit(c, who, "account.wished", kind)
    return wishes(me)


@router.delete("/wishes/{kind}")
def forget(kind: Kind, school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> list[Wish]:
    from .api import office
    with office(me, school) as (c, who):
        if c.execute("delete from links.wish where kind = %s returning id", (kind,)).fetchone():
            events.audit(c, who, "account.wish_gone", kind)
    return wishes(me)
