"""Module 8: help for every student to follow and take part (PDF A1.1 to A1.5), first version.

- A person sets the help he needs in a single dialog that the header of each page opens: captions (how large, which pair of colours, at the bottom or the top, a mark while he speaks, for a screen reader or not),
  text size up to double, high contrast, more time (half as much again, double, no limit), slower speech and a simple mode.
- The choice is his: it is kept with him in the database and follows him to every device. Only he changes it. A teacher of his classes may see it,
  so that he can give the time in class; nobody else, and no reason is asked or stored. The people of UAvatar belong to no school: their choice stays in the browser.
- Other modules ask `access.settings` and `access.time_for` (offers.py), and the pages show captions with <Offered name="access.Captions">.
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from school import db, events
from school.people import Person, need
from school.problems import Refused

from .offers import COLUMNS, shaped

router = APIRouter()
EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
IN_A_SCHOOL = ("student", "teacher", "school_admin", "guardian")


def one_of(*allowed: float):
    def check(value: float) -> float:
        if value not in allowed:
            raise ValueError(f"one of {', '.join(str(a) for a in allowed)}")
        return float(value)
    return AfterValidator(check)


Size = Annotated[float, one_of(1, 1.25, 1.5, 2)]


class Captions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool = True
    size: Size = 1.0
    colour: Literal["light", "yellow", "dark"] = "light"
    place: Literal["bottom", "top"] = "bottom"
    sounds: bool = Field(True, description="A visible sign for each sound that matters")
    read: bool = Field(False, description="A screen reader reads the captions too. Off: it never speaks over the teacher")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    captions: Captions = Captions()
    text_size: Size = 1.0
    contrast: bool = False
    more_time: Annotated[float, one_of(1, 1.5, 2)] | None = Field(1.0, description="Time for every task with a limit, times this. None: no limit")
    speech: Annotated[float, one_of(0.7, 0.85, 1)] = 1.0
    simple: bool = False
    answer_by: Annotated[list[Literal["voice", "text", "picture"]], AfterValidator(lambda ways: list(dict.fromkeys(ways)))] = Field(["voice", "text", "picture"], min_length=1, max_length=3)


class Mine(BaseModel):
    settings: Settings
    saved: bool = Field(description="False: nothing chosen yet, these are the standard settings")
    kept: Literal["account", "browser"] = Field(description="browser: a person of UAvatar itself, who belongs to no school; the page keeps the choice")


class Group(BaseModel):
    id: UUID
    name: str
    students: int


class Student(BaseModel):
    id: UUID
    name: str
    settings: Settings
    saved: bool


def _mine(c, me: Person) -> Mine:
    row = c.execute(f"select {COLUMNS} from access.setting where person_id = %s", (me.id,)).fetchone()
    return Mine(settings=Settings(**shaped(row)), saved=bool(row), kept="account")


@router.get("/mine")
def mine(me: Person = need(*EVERYONE)) -> Mine:
    """Everybody may ask, so that the button never meets a "no"."""
    if not me.school_id:
        return Mine(settings=Settings(), saved=False, kept="browser")
    with db.school(me) as c:
        return _mine(c, me)


@router.put("/mine")
def choose(new: Settings, me: Person = need(*IN_A_SCHOOL)) -> Mine:
    s, cap = new, new.captions
    with db.school(me) as c:
        c.execute(f"""insert into access.setting (school_id, person_id, {COLUMNS}) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                      on conflict (school_id, person_id) do update set {", ".join(f"{k.strip()} = excluded.{k.strip()}" for k in COLUMNS.split(","))}""",
                  (me.school_id, me.id, cap.on, cap.size, cap.colour, cap.place, cap.sounds, cap.read, s.text_size, s.contrast, s.more_time, s.speech, s.simple, s.answer_by))
        events.audit(c, me, "access.chosen", str(me.id))  # that he changed it, never what: it can say something about his health
        return _mine(c, me)


@router.delete("/mine")
def standard(me: Person = need(*IN_A_SCHOOL)) -> Mine:
    """Back to the standard settings: his row is deleted, nothing of it stays."""
    with db.school(me) as c:
        if c.execute("delete from access.setting where person_id = %s", (me.id,)).rowcount:
            events.audit(c, me, "access.standard", str(me.id))
        return _mine(c, me)


MY_CLASSES = """select k.id, k.name, (select count(*) from core.class_student s where s.class_id = k.id) as students from core.class k
                where (k.in_charge = %(me)s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s))"""


@router.get("/classes")
def classes(me: Person = need("teacher")) -> list[Group]:
    """The classes he teaches or is in charge of. Not all classes of the school: the office does not see this help (M08, 8.2)."""
    with db.school(me) as c:
        return c.execute(f"{MY_CLASSES} order by k.name", {"me": me.id}).fetchall()


@router.get("/classes/{class_id}")
def students(class_id: UUID, me: Person = need("teacher")) -> list[Student]:
    """The help the students of one of his classes chose, so that he can give them the time and the captions in class. Each look stands in the log."""
    with db.school(me) as c:
        if not c.execute(f"{MY_CLASSES} and k.id = %(k)s", {"me": me.id, "k": class_id}).fetchone():
            raise Refused(404, "There is no such class.", code="no_class")
        # two students of one class with the same first name: the family name tells the teacher which of them chose the help
        rows = c.execute(f"""select p.id, case when count(*) over (partition by p.shown_name) > 1 then p.shown_name || ' ' || p.family_name else p.shown_name end as name,
                                    a.id is not null as saved, {", ".join(f"a.{k.strip()}" for k in COLUMNS.split(","))}
                             from core.class_student s join core.person p on p.id = s.person_id left join access.setting a on a.person_id = p.id
                             where s.class_id = %s and p.left_on is null order by 2""", (class_id,)).fetchall()
        events.audit(c, me, "access.seen", str(class_id))
        return [Student(id=r["id"], name=r["name"], saved=r["saved"], settings=Settings(**shaped(r if r["saved"] else None))) for r in rows]
