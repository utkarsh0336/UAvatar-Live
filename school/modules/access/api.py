"""Module 8: help for every student to follow and take part (PDF A1.1 to A1.5), first version.

- A person sets the help he needs in a single dialog that the header of each page opens: captions (how large, which pair of colours, at the bottom or the top, a mark while he speaks, for a screen reader or not),
  text size up to double, high contrast, more time (half as much again, double, no limit), slower speech and a simple mode.
- The choice is his: it is kept with him in the database and follows him to every device. Only he changes it. A teacher of his classes of this school year may see it,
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
from school.settings import practice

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
    uid: str = Field(description="Whose settings these are: on a shared computer a page may still be open that belongs to somebody else")
    settings: Settings
    saved: bool = Field(description="False: nothing chosen yet, these are the standard settings")
    kept: Literal["account", "browser"] = Field(description="browser: a person of UAvatar itself, who belongs to no school; the page keeps the choice")


class Group(BaseModel):
    id: UUID
    name: str
    students: int
    practice: bool = Field(description="Invented students of a practice PC: the page says so")


class Student(BaseModel):
    id: UUID
    name: str
    settings: Settings
    saved: bool


def _his(me: Person, who: str) -> None:
    """The page says for whom it changes something (his U Avatar ID). On a shared computer an old page may still be open when the next one signs in:
    what the first chose there must never be written for the second."""
    if who and who != me.uid:
        raise Refused(409, "Another person is signed in on this device now.", "Load the page again.", code="other_person")


def _mine(c, me: Person) -> Mine:
    row = c.execute(f"select {COLUMNS} from access.setting where person_id = %s", (me.id,)).fetchone()
    return Mine(uid=me.uid, settings=Settings(**shaped(row)), saved=bool(row), kept="account")


@router.get("/mine")
def mine(me: Person = need(*EVERYONE)) -> Mine:
    """Everybody may ask, so that the button never meets a "no"."""
    if not me.school_id:
        return Mine(uid=me.uid, settings=Settings(), saved=False, kept="browser")
    with db.school(me) as c:
        return _mine(c, me)


# The word in the audit log, which the office reads: a person changed his own settings. Never that it was help for seeing, hearing, reading or time, and not whether
# he chose something or took it back: that can say something about his health, and the panel promises "only you and your teachers".
CHANGED = "people.settings_changed"
CAPTIONS = {"on": "captions", "size": "caption_size", "colour": "caption_colour", "place": "caption_place", "sounds": "caption_sounds", "read": "caption_read"}


@router.patch("/mine")
def choose(new: Settings, who: str = "", me: Person = need(*IN_A_SCHOOL)) -> Mine:
    """Only what he changed is sent and only that is written: a device that was open for a long time never puts its old choices over his newer ones.
    What was never chosen has the standard. `{"captions": {"size": 1.5}}` changes only the size of the captions."""
    _his(me, who)
    sent = new.model_dump(exclude_unset=True)
    row = {CAPTIONS[k]: v for k, v in sent.pop("captions", {}).items()} | sent  # more_time None is a choice too: no time limit
    with db.school(me) as c:
        if row:  # the names of the columns come from the model above, never from the call
            c.execute(f"""insert into access.setting (school_id, person_id, {", ".join(row)}) values (%s, %s{", %s" * len(row)})
                          on conflict (school_id, person_id) do update set {", ".join(f"{k} = excluded.{k}" for k in row)}""", (me.school_id, me.id, *row.values()))
            events.audit(c, me, CHANGED, str(me.id))
        return _mine(c, me)


@router.delete("/mine")
def standard(who: str = "", me: Person = need(*IN_A_SCHOOL)) -> Mine:
    """Back to the standard settings: his row is deleted, nothing of it stays."""
    _his(me, who)
    with db.school(me) as c:
        if c.execute("delete from access.setting where person_id = %s", (me.id,)).rowcount:
            events.audit(c, me, CHANGED, str(me.id))
        return _mine(c, me)


MY_CLASSES = """select k.id, k.name, (select count(*) from core.class_student s join core.person p on p.id = s.person_id where s.class_id = k.id and p.left_on is null) as students
                from core.class k where access.my_class(k.id)"""  # the same question as in the wall of the database: his class, in the school year of today


@router.get("/classes")
def classes(me: Person = need("teacher")) -> list[Group]:
    """The classes he teaches or is in charge of this school year. Not those of last year, and not all classes of the school: the office does not see this help (M08, 8.2)."""
    with db.school(me) as c:
        return [g | {"practice": practice()} for g in c.execute(f"{MY_CLASSES} order by k.name").fetchall()]


@router.get("/classes/{class_id}")
def students(class_id: UUID, me: Person = need("teacher")) -> list[Student]:
    """The help the students of one of his classes chose, so that he can give them the time and the captions in class. Each look stands in the log."""
    with db.school(me) as c:
        if not c.execute(f"{MY_CLASSES} and k.id = %s", (class_id,)).fetchone():
            raise Refused(404, "There is no such class.", code="no_class")
        # two students of one class with the same first name: the family name tells the teacher which of them chose the help
        rows = c.execute(f"""select p.id, case when count(*) over (partition by p.shown_name) > 1 then p.shown_name || ' ' || p.family_name else p.shown_name end as name,
                                    a.id is not null as saved, {", ".join(f"a.{k.strip()}" for k in COLUMNS.split(","))}
                             from core.class_student s join core.person p on p.id = s.person_id left join access.setting a on a.person_id = p.id
                             where s.class_id = %s and p.left_on is null order by 2""", (class_id,)).fetchall()
        events.audit(c, me, "access.seen", str(class_id))
        return [Student(id=r["id"], name=r["name"], saved=r["saved"], settings=Settings(**shaped(r if r["saved"] else None))) for r in rows]
