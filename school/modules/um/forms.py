"""What the calls of UMaster share: the forms, who may use them, and the school of an address."""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import Depends
from pydantic import BaseModel, StringConstraints, field_validator

from school.people import Person, signed_in
from school.problems import Refused
from school.settings import practice

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=120, pattern=r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+$")]


class In(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _no_nul(cls, v: object) -> object:
        if "\x00" in str(v):
            raise ValueError("a sign that no text has")
        return v


def admin(me: Person = Depends(signed_in)) -> Person:
    """UAvatar's own people, on a server only with the second factor (PDF 9.1). Which of them: gate.py."""
    if not me.is_a("platform_admin") or not (me.factors >= 2 or practice()):
        raise Refused(403, "You do not have the right for this.", "Only the people of UAvatar, signed in with the second factor.", code="no_right")
    return me


def our_school(c: psycopg.Connection, id: UUID) -> dict:
    """The school from our own database: only its id may go into db.school_by_id."""
    row = c.execute("select id, uid, name, country, language, time_zone from core.school where id = %s and state <> 'closed'", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such school.", code="no_school")
    return row | {"id": str(row["id"])}
