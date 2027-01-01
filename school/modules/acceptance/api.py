"""Module 16, first version: what is done of the requirements, and three short guides.

- `GET /acceptance/lines`: the table of all 83 lines of the requirements, read at this moment from the private folder of this PC
  (`lines.md`, kept by the lead). Where the folder or the file is missing (GitHub, another PC, a server) it says so and shows nothing invented.
- `GET /acceptance/guides/{who}`: the short guide for teachers, the school office or UAvatar's own admin, in the language asked,
  from `docs/school/papers/guides`; English where a language is still missing, and the answer says so. A part of a module that is not in this app
  is left out and stands under "Not there yet" (guide.py).

Who may read the table: only UAvatar's admin, on a PC in practice mode too (the owner's decision of 27 December 2026): it is the owner's
private list. The guides are for the people they are written for: teachers, the school office and UAvatar's admin. Students, parents and trustees
have none yet, and the service refuses them.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from school import settings
from school.languages import CODES, FIRST, Language
from school.people import Person, need
from school.problems import Refused
from school.settings import REPO

from . import guide as guides
from . import table

router = APIRouter()

GUIDES = REPO / "docs/school/papers/guides"
Who = Literal["teacher", "office", "admin"]
State = Literal["works", "first", "practice", "open", "unknown"]


def private():
    """The private folder of this PC. Tests put a folder of their own here."""
    return settings.home()


def may_read_lines(me: Person) -> bool:
    """The one place that decides who sees the table of the requirements: UAvatar's own admin, nobody of a school."""
    return me.is_a("platform_admin")


class Line(BaseModel):
    no: int
    section: str  # of the requirements, e.g. "4.2" or "A7"
    wanted: str  # the lead's own short words, English
    before: str  # the state in the list of 26 December
    tasks: list[str]  # "4.1": task 1 of module 4
    modules: list[int]
    plan: str  # which line of the owner's plan builds it
    state: State
    said: str  # the word in the table itself
    evidence: str


class Lines(BaseModel):
    there: bool
    fault: Literal["missing", "unreadable", "no_table"] | None
    folder: str  # only the name of the private folder: the name of the user stays out of the page
    file: str
    changed_at: datetime | None
    total: int
    expected: int  # the lines of the owner's list: 83
    missing: list[int]  # numbers of the owner's list that the table does not have
    strange: list[int]  # numbers of the table that the owner's list does not have
    skipped: int  # rows that could not be read
    counts: dict[State, int]
    lines: list[Line]


class Guide(BaseModel):
    who: Who
    asked: Language
    language: Language  # the language of `text`: "en" where the one asked is not written yet
    text: str  # Markdown: headings, numbered steps, points, [names of pages](#/address), only what this app has


@router.get("/lines")
def lines(me: Person = need("platform_admin")) -> Lines:
    if not may_read_lines(me):
        raise Refused(403, "Only UAvatar's admin sees the list of the requirements here.", code="no_right")
    return table.read(private())


@router.get("/guides/{who}")
def guide(who: Who, language: Language | None = None, me: Person = need("platform_admin", "school_admin", "teacher")) -> Guide:
    asked = language or (me.language if me.language in CODES else FIRST)
    for code in dict.fromkeys([asked, "en"]):
        path = GUIDES / f"{who}.{code}.md"
        if path.is_file():
            return Guide(who=who, asked=asked, language=code, text=guides.cut(path.read_text(encoding="utf-8"), guides.modules()))
    raise Refused(404, "This guide is not written yet.", code="no_guide")
