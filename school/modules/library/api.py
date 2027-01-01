"""The knowledge base as people know it from a drive: folders in folders, files, and one switch at a document: this avatar teaches from it (the owner's words of 31 December 2026).

- /library/folders/{at}    what lies in a folder. `at` is the id of a folder, or a place: top, mine (a teacher's own), uavatar (shared by UAvatar), drafts (UAvatar: not shared
                           yet), bin, teachers and of-<person> (the office looks at what its teachers have).
- /library/files, /links   something new; /library/items/{id} rename, move, into the bin, out of it, for good.
- /library/items/{id}/avatars   this document, or a whole folder, for an avatar. A teacher's waits for the school's office (/library/waiting); then UAvatar's
                           knowledge admin has the last word, as the owner decided on 27 December 2026 (module knowledge). An avatar never knows it before.

Who sees what: a school its own and what UAvatar shares; a teacher the school's and the own, never another teacher's; the office everything of its school, and it changes
only the school's. The files lie in the data folder of this session (settings.data()/library), never in git.
"""
from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events, rights, vault
from school.languages import CODES
from school.limits import takes_files
from school.modules.knowledge import offers as knowledge
from school.people import Person, need
from school.problems import Refused
from school.settings import data

router = APIRouter()
MOST_MB, MOST_DEEP, MOST_ROWS, BIN_DAYS = 60, 12, 500, 30
SUBJECTS = [{"code": c, "name": n} for c, n in (("maths", "Mathematics"), ("science", "Science"), ("english", "English"), ("history", "History"))]  # UAvatar's own, as Cedar Hill has them
WHY = {"name": "A student's name is on it.", "copy": "We may not copy it.", "class": "Not right for this class.", "wrong": "Something is wrong."}
Language = Literal["", *CODES]


def _allowed(me: Person = need("teacher", "school_admin", "platform_admin")) -> Person:
    """UAvatar's own people as on the page "Knowledge admin": with a second factor on a server."""
    if not me.school_id and not rights.may_manage_knowledge(me):
        raise Refused(403, "You do not have the right for this.", "Sign in with your second factor.", code="no_right")
    return me


Somebody = Depends(_allowed)


# --- what goes out ---------------------------------------------------------------------------------------------------------------------------
class Given(BaseModel):
    avatar: str
    name: str
    state: str  # on; reading; office, uavatar: waits for their yes; no: sent back; off: UAvatar took it away
    reason: str = ""
    answer: str = ""


class Thing(BaseModel):
    id: str  # of a row, or the word of a place
    kind: str  # folder, file, link
    name: str
    whose: str  # school, own, uavatar
    subject: str = ""  # its own, or that of the folder around it
    grade: int | None = None
    language: str = ""
    format: str = ""
    size: int = 0
    pages: int = 0
    files: int = 0  # in a folder and everything under it
    reading: str = ""
    url: str = ""
    by_name: str = ""
    made_at: datetime | None = None
    binned_at: datetime | None = None
    shared: bool = True  # of UAvatar's: whether the schools see it
    mine: bool = False  # may I change it
    given: list[Given] = []


class Step(BaseModel):
    id: str
    name: str


class Folder(BaseModel):
    at: str
    path: list[Step]
    subject: str = ""
    grade: int | None = None
    language: str = ""
    may_add: bool
    things: list[Thing]
    waiting: int
    bin: int


class Detail(Thing):
    file_name: str = ""
    about: str = ""
    begins: str = ""
    outline: list[dict] = []
    empty_pages: list[int] = []
    path: list[Step] = []
    licence: str = ""
    allowed_by: str = ""


class Waits(BaseModel):
    id: UUID
    school: str
    avatar: str
    avatar_name: str
    asked_name: str
    asked_at: datetime
    office_name: str  # who of the school's office said yes; empty while it waits there
    name: str
    format: str
    subject: str
    grade: int | None
    language: str
    pages: int
    begins: str
    outline: list[dict]
    empty_pages: list[int]
    about: str


# --- helpers: the tables, the places, the rows ------------------------------------------------------------------------------------------------
@contextmanager
def _open(me: Person) -> Iterator[psycopg.Connection]:
    with db.school(me) if me.school_id else db.platform() as c:
        yield c


def _office(me: Person) -> bool:
    return me.is_a("school_admin")


def _table(me: Person) -> str:
    return "library.item" if me.school_id else "library.ours"


def _folder_of_files(school_id: str) -> Path:
    place = data() / "library" / (school_id or "uavatar")
    place.mkdir(parents=True, exist_ok=True)
    return place


def _content(school_id: str, file_hash: str) -> bytes:
    try:
        return vault.read(_folder_of_files(school_id) / file_hash)
    except (OSError, vault.Locked):
        raise Refused(404, "The file is not there any more.", code="no_file") from None


def _whose(r: dict) -> str:
    return "uavatar" if "shared" in r else "own" if r["owner_id"] else "school"


def _may_change(me: Person, r: dict) -> bool:
    if "shared" in r:
        return not me.school_id
    return str(r["owner_id"]) == me.id if r["owner_id"] else _office(me)


def _row(c: psycopg.Connection, me: Person, id: UUID, *, change: bool = False) -> dict:
    """The row, if this person may see it; what somebody may not see is not there. In the bin only who may change it sees it."""
    r = c.execute(f"select * from {_table(me)} where id = %s", (id,)).fetchone()
    if r and me.school_id and r["owner_id"] and str(r["owner_id"]) != me.id and not _office(me):
        r = None
    if not r and me.school_id:
        r = c.execute("select * from library.ours where id = %s", (id,)).fetchone()
    if not r or r["binned_at"] and not _may_change(me, r):
        raise Refused(404, "This is not here any more.", code="no_item")
    if change and not _may_change(me, r):
        raise Refused(403, "This is not yours to change.", "Ask who put it here.", code="not_yours")
    return r


def _ways(c: psycopg.Connection, table: str, ids: list) -> dict[str, list[dict]]:
    """For each row the folders above it, the highest first."""
    rows = c.execute(f"""with recursive up as (select id as of, parent as id, 1 as d from {table} where id = any(%s::uuid[]) and parent is not null
                                               union all select up.of, t.parent, d + 1 from up join {table} t on t.id = up.id where t.parent is not null and d < 50)
                         select up.of, t.* from up join {table} t on t.id = up.id order by up.of, up.d desc""", ([str(i) for i in ids],)).fetchall()
    found: dict[str, list[dict]] = {}
    for r in rows:
        found.setdefault(str(r["of"]), []).append(r)
    return found


def _under(c: psycopg.Connection, table: str, id: object) -> list[dict]:
    """The row and everything inside it that is not in the bin."""
    return c.execute(f"""with recursive down as (select t.*, 0 as deep from {table} t where id = %s
                                                 union all select t.*, deep + 1 from {table} t join down on t.parent = down.id where deep < 50 and t.binned_at is null)
                         select * from down order by deep, name""", (id,)).fetchall()


def _inherited(r: dict, way: list[dict]) -> dict[str, Any]:
    """Subject, class level and language: its own, or those of the nearest folder that has them."""
    out = {}
    for what in ("subject", "grade", "language"):
        out[what] = next((x[what] for x in [r, *reversed(way)] if x.get(what) not in (None, "")), None if what == "grade" else "")
    return out


def _names(c: psycopg.Connection, me: Person) -> dict[str, str]:
    """The avatars that this person may choose for a document: those of the school; for UAvatar all of them."""
    if me.school_id:
        return {r["trainer_id"]: r["name"] for r in c.execute("select trainer_id, name from core.avatar where active order by name").fetchall()}
    return {a["avatar"]: a["name"] for a in knowledge.avatars(c)}


def _given(c: psycopg.Connection, me: Person, rows: list[dict]) -> dict[str, list[dict]]:
    """Which avatar teaches from which document, and what still waits: read from the module knowledge itself, never kept twice."""
    if not rows:
        return {}
    out: dict[str, list[dict]] = {}
    ours = [r for r in rows if "shared" in r and r["book_id"]]
    asked = c.execute("select * from library.given where item_id = any(%s::uuid[]) order by asked_at", ([str(r["id"]) for r in rows if "shared" not in r],)).fetchall() if me.school_id else []
    proposals = [str(g["proposal_id"]) for g in asked if g["proposal_id"]]
    _, handed = knowledge.standing(c, [], proposals) if proposals else ({}, {})
    books = [str(r["book_id"]) for r in ours] + [p["book_id"] for p in handed.values() if p["book_id"]]
    there, _ = knowledge.standing(c, books, []) if books else ({}, {})
    for g in asked:
        p = handed.get(str(g["proposal_id"]), {}) if g["proposal_id"] else {}
        book = there.get(p.get("book_id") or "")
        state = (g["state"] if not p or p["state"] == "proposed" else "no" if p["state"] == "refused" else "reading" if not book else "on" if g["avatar"] in book["avatars"] else "off")
        out.setdefault(str(g["item_id"]), []).append({"avatar": g["avatar"], "name": g["avatar_name"] or g["avatar"], "state": state, "reason": g["reason"], "answer": g["answer"] or p.get("answer", ""),
                                                      "row": g, "book": p.get("book_id")})
    if ours:
        names = _names(c, me)
        for r in ours:
            book = there.get(str(r["book_id"]))
            if not book:
                continue
            on = [a for a in book["avatars"] if a in names]
            wait = [r["asked_avatar"]] if r["asked_avatar"] in names and book["state"] in ("reading", "read", "checked") else []
            out[str(r["id"])] = [{"avatar": a, "name": names[a], "state": s, "reason": "", "answer": "", "book": str(r["book_id"])} for s, some in (("on", on), ("reading", wait)) for a in some]
    return out


def _things(c: psycopg.Connection, me: Person, rows: list[dict], around: list[dict] | None = None) -> list[dict]:
    """The rows as the page wants them. `around`: the folders above, when all of them lie in the same one."""
    if not rows:
        return []
    table = "library.ours" if "shared" in rows[0] else "library.item"
    folders = [str(r["id"]) for r in rows if r["kind"] == "folder"]
    inside = {str(r["root"]): r["n"] for r in c.execute(f"""with recursive down as (select id as root, id, kind, 0 as deep from {table} where id = any(%s::uuid[])
        union all select down.root, t.id, t.kind, deep + 1 from {table} t join down on t.parent = down.id where deep < 50 and (t.binned_at is null or t.bin_root = down.root))
        select root, count(*) filter (where kind <> 'folder') as n from down group by root""", (folders,)).fetchall()} if folders else {}
    ways = {} if around is not None else _ways(c, table, [r["id"] for r in rows])
    given = _given(c, me, [r for r in rows if r["kind"] == "file" and not r["binned_at"]])
    return [{**r, **_inherited(r, around if around is not None else ways.get(str(r["id"]), [])), "id": str(r["id"]), "whose": _whose(r), "files": inside.get(str(r["id"]), 0), "shared": r.get("shared", True),
             "mine": _may_change(me, r), "given": given.get(str(r["id"]), [])} for r in rows]


def _clean(name: str) -> str:
    """A name as a person wrote it, without signs that no file name may hold."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f/\\]", " ", name)).strip()[:120]


# --- where something new goes, and the names there --------------------------------------------------------------------------------------------
def _spot(c: psycopg.Connection, me: Person, at: str) -> dict:
    """The folder or place `at`, if this person may put something there: the columns of a new row, and the folders above it."""
    if at in ("top", "mine", "drafts"):
        if at == "top" and me.school_id and not _office(me):
            raise Refused(403, "Only the school's office puts something here.", "Put it into your own materials.", code="not_yours")
        if at == "drafts" and me.school_id or at == "mine" and (not me.school_id or not me.is_a("teacher")):
            raise Refused(404, "This is not here any more.", code="no_item")
        own = {"school_id": me.school_id, "owner_id": me.id if at == "mine" else None} if me.school_id else {"shared": at == "top"}
        return {"parent": None, "way": [], **own}
    r = _row(c, me, _id(at), change=True)
    if r["kind"] != "folder" or r["binned_at"]:
        raise Refused(409, "This is not a folder.", code="no_folder")
    way = _ways(c, _table(me), [r["id"]]).get(str(r["id"]), [])
    if len(way) + 1 >= MOST_DEEP:
        raise Refused(409, "There are enough folders in folders here.", "Put it one folder higher.", code="too_deep")
    own = {"school_id": me.school_id, "owner_id": r["owner_id"]} if me.school_id else {"shared": r["shared"]}
    return {"parent": r["id"], "way": [*way, r], **own}


def _id(at: str) -> UUID:
    try:
        return UUID(at)
    except ValueError:
        raise Refused(404, "This is not here any more.", code="no_item") from None


def _beside(me: Person, spot: dict) -> tuple[str, tuple]:
    """The condition for the rows that lie in the same place."""
    if spot["parent"]:
        return "parent = %s", (spot["parent"],)
    return ("parent is null and owner_id is not distinct from %s", (spot["owner_id"],)) if me.school_id else ("parent is null and shared = %s", (spot["shared"],))


def _there(c: psycopg.Connection, me: Person, spot: dict, but: object = None) -> set[str]:
    where, values = _beside(me, spot)
    return {r["name"].lower() for r in c.execute(f"select name from {_table(me)} where {where} and binned_at is null and id is distinct from %s", (*values, but)).fetchall()}


def _free(name: str, there: set[str]) -> str:
    """The name, or "name (2)" if it is taken: a second upload never replaces a file."""
    if name.lower() not in there:
        return name
    front, dot, end = name.rpartition(".") if re.search(r"\.\w{1,5}$", name) else (name, "", "")
    return next(n for i in range(2, 10_000) if (n := f"{front[:105]} ({i}){dot}{end}").lower() not in there)


@contextmanager
def _one_name() -> Iterator[None]:
    """Two people give the same name at the same moment: the database lets only one of them."""
    try:
        yield
    except psycopg.errors.UniqueViolation:
        raise Refused(409, "This name is already there.", "Take another one.", code="name_there", field="name") from None


def _named(c: psycopg.Connection, me: Person, spot: dict, name: str, but: object = None) -> str:
    name = _clean(name)
    if not name:
        raise Refused(422, "Write a name first.", code="no_name", field="name")
    if name.lower() in _there(c, me, spot, but):
        raise Refused(409, "This name is already there.", "Take another one.", code="name_there", field="name")
    return name


def _add(c: psycopg.Connection, me: Person, spot: dict, **values) -> dict:
    row = {k: v for k, v in spot.items() if k != "way"} | values | {"made_by": me.id, "by_name": me.name}
    with _one_name():
        return c.execute(f"insert into {_table(me)} ({', '.join(row)}) values ({', '.join(['%s'] * len(row))}) returning *", tuple(row.values())).fetchone()


def _one(c: psycopg.Connection, me: Person, r: dict) -> dict:
    way = _ways(c, "library.ours" if "shared" in r else "library.item", [r["id"]]).get(str(r["id"]), [])
    return {**r, **_things(c, me, [r], way)[0], "path": _path(c, me, r, way)}


def _path(c: psycopg.Connection, me: Person, r: dict | None, way: list[dict]) -> list[dict]:
    """The way down to a row: the places have words of their own on the page, so their name is empty."""
    first = [{"id": "top", "name": _school(c, me)}]
    if r and "shared" in r:
        first += [{"id": "uavatar", "name": ""}] if me.school_id else [] if r["shared"] else [{"id": "drafts", "name": ""}]
    elif r and r["owner_id"]:
        first += [{"id": "mine", "name": ""}] if str(r["owner_id"]) == me.id else [{"id": "teachers", "name": ""}, {"id": f"of-{r['owner_id']}", "name": _name_of(c, r["owner_id"])}]
    return first + [{"id": str(x["id"]), "name": x["name"]} for x in way]


def _school(c: psycopg.Connection, me: Person) -> str:
    return c.execute("select name from core.school").fetchone()["name"] if me.school_id else ""


def _name_of(c: psycopg.Connection, person: object) -> str:
    row = c.execute("select shown_name from core.person where id = %s", (person,)).fetchone()
    return row["shown_name"] if row else ""


# --- looking ----------------------------------------------------------------------------------------------------------------------------------
@router.get("/folders/{at}")
def folder(at: str, me: Person = Somebody) -> Folder:
    _sweep(me)
    with _open(me) as c:
        table, way = _table(me), []
        places: list[dict] = []
        if at == "top":
            if me.school_id:
                rows = c.execute("select * from library.item where parent is null and owner_id is null and binned_at is null").fetchall()
                counts = c.execute("""select (select count(*) from library.item where owner_id = %(me)s and kind <> 'folder' and binned_at is null) as mine,
                                             (select count(*) from library.item where owner_id is not null and kind <> 'folder' and binned_at is null) as teachers,
                                             (select count(*) from library.ours where kind <> 'folder') as uavatar""", {"me": me.id}).fetchone()
                places = [_place("mine", "own", counts["mine"])] if me.is_a("teacher") else []
                after = ([_place("teachers", "own", counts["teachers"])] if _office(me) and counts["teachers"] else []) + ([_place("uavatar", "uavatar", counts["uavatar"])] if counts["uavatar"] else [])
            else:
                rows = c.execute("select * from library.ours where parent is null and shared and binned_at is null").fetchall()
                after = [_place("drafts", "uavatar", c.execute("select count(*) as n from library.ours where not shared and kind <> 'folder' and binned_at is null").fetchone()["n"])]
            path = [{"id": "top", "name": _school(c, me)}]
        elif at == "bin":
            rows = c.execute(f"select * from {table} where bin_root = id{'' if not me.school_id else ' and (owner_id = %s or owner_id is null and %s)'} order by binned_at desc",
                             (me.id, _office(me)) if me.school_id else ()).fetchall()
            after, path = [], [{"id": "top", "name": _school(c, me)}, {"id": "bin", "name": ""}]
        elif at == "teachers" and _office(me):
            found = c.execute("""select p.id, p.shown_name, count(*) filter (where i.kind <> 'folder') as n from library.item i join core.person p on p.id = i.owner_id
                                 where i.binned_at is null group by p.id order by p.shown_name""").fetchall()
            rows, after = [], [_place(f"of-{p['id']}", "own", p["n"], p["shown_name"]) for p in found]
            path = [{"id": "top", "name": _school(c, me)}, {"id": "teachers", "name": ""}]
        elif at.startswith("of-") and _office(me):
            owner = _id(at[3:])
            rows, after = c.execute("select * from library.item where parent is null and owner_id = %s and binned_at is null", (owner,)).fetchall(), []
            if not (name := _name_of(c, owner)):
                raise Refused(404, "This is not here any more.", code="no_item")
            path = [{"id": "top", "name": _school(c, me)}, {"id": "teachers", "name": ""}, {"id": at, "name": name}]
        elif at in ("mine", "drafts"):
            spot = _spot(c, me, at)
            where, values = _beside(me, spot)
            rows, after = c.execute(f"select * from {table} where {where} and binned_at is null", values).fetchall(), []
            path = [{"id": "top", "name": _school(c, me)}, {"id": at, "name": ""}]
        elif at == "uavatar" and me.school_id:
            rows, after = c.execute("select * from library.ours where parent is null").fetchall(), []
            path = [{"id": "top", "name": _school(c, me)}, {"id": "uavatar", "name": ""}]
        else:
            r = _row(c, me, _id(at))
            if r["kind"] != "folder" or r["binned_at"]:
                raise Refused(404, "This is not here any more.", code="no_item")
            whose = "library.ours" if "shared" in r else "library.item"
            way = _ways(c, whose, [r["id"]]).get(str(r["id"]), [])
            path = [*_path(c, me, r, way), {"id": str(r["id"]), "name": r["name"]}]
            way = [*way, r]
            rows, after = c.execute(f"select * from {whose} where parent = %s and binned_at is null", (r["id"],)).fetchall(), []
        if at != "bin":
            rows.sort(key=lambda r: (r["kind"] != "folder", _subject_order(r), r["name"].lower()))
        around = _inherited({}, way)
        may_add = at not in ("bin", "teachers", "uavatar") and not at.startswith("of-") and (at != "top" or not me.school_id or _office(me)) and (not way or _may_change(me, way[-1]))
        things = _things(c, me, rows[:MOST_ROWS], None if at == "bin" else way)
        folders = [t for t in things if t["kind"] == "folder"] if after else []
        return Folder(at=at, path=path, **around, may_add=may_add, things=[*places, *folders, *after, *things[len(folders):]],
                      waiting=_how_many_wait(c, me), bin=_in_bin(c, me))


def _place(id: str, whose: str, files: int, name: str = "") -> dict:
    return {"id": id, "kind": "folder", "name": name, "whose": whose, "files": files}


def _subject_order(r: dict) -> int:
    codes = [s["code"] for s in SUBJECTS]
    return codes.index(r["subject"]) if r["kind"] == "folder" and r["subject"] in codes else len(codes)


def _how_many_wait(c: psycopg.Connection, me: Person) -> int:
    if not me.school_id:
        return len(_from_schools(c))
    return c.execute("select count(*) as n from library.given g join library.item i on i.id = g.item_id where g.state = 'office' and i.binned_at is null").fetchone()["n"] if _office(me) else 0


def _in_bin(c: psycopg.Connection, me: Person) -> int:
    if not me.school_id:
        return c.execute("select count(*) as n from library.ours where bin_root = id").fetchone()["n"]
    return c.execute("select count(*) as n from library.item where bin_root = id and (owner_id = %s or owner_id is null and %s)", (me.id, _office(me))).fetchone()["n"]


@router.get("/find")
def find(q: Annotated[str, Query(min_length=1, max_length=100)], me: Person = Somebody) -> list[Thing]:
    """By the name, or by the words on the first page."""
    like = "%" + re.sub(r"([\\%_])", r"\\\1", q.strip()) + "%"
    with _open(me) as c:
        seen = "" if not me.school_id or _office(me) else " and (owner_id is null or owner_id = %(me)s)"
        most = "and binned_at is null and (name ilike %(q)s or begins ilike %(q)s) order by name ilike %(q)s desc, name limit 60"
        rows = c.execute(f"select * from {_table(me)} where true{seen} {most}", {"q": like, "me": me.id}).fetchall()
        more = c.execute(f"select * from library.ours where shared {most}", {"q": like}).fetchall() if me.school_id else []
        return [*_things(c, me, rows), *_things(c, me, more)]


@router.get("/tree")
def tree(me: Person = Somebody) -> list[dict]:
    """The folders into which this person may move something: [{"id", "parent", "name", "subject"}]. The places come first and have no name."""
    with _open(me) as c:
        if me.school_id:
            rows = c.execute("select id, parent, owner_id, name, subject from library.item where kind = 'folder' and binned_at is null and (owner_id = %s or owner_id is null and %s) order by name",
                             (me.id, _office(me))).fetchall()
            places = ([{"id": "top", "parent": None, "name": _school(c, me), "subject": ""}] if _office(me) else []) + ([{"id": "mine", "parent": None, "name": "", "subject": ""}] if me.is_a("teacher") else [])
            at = lambda r: "mine" if r["owner_id"] else "top"
        else:
            rows = c.execute("select id, parent, shared, name, subject from library.ours where kind = 'folder' and binned_at is null order by name").fetchall()
            places = [{"id": "top", "parent": None, "name": "", "subject": ""}, {"id": "drafts", "parent": None, "name": "", "subject": ""}]
            at = lambda r: "top" if r["shared"] else "drafts"
    return [*places, *({"id": str(r["id"]), "parent": str(r["parent"]) if r["parent"] else at(r), "name": r["name"], "subject": r["subject"]} for r in sorted(rows, key=lambda r: (_subject_order(r | {"kind": "folder"}), r["name"].lower())))]


@router.get("/choices")
def choices(me: Person = Somebody) -> dict:
    """What can be chosen: subjects, class levels, avatars; and who has to say yes before an avatar teaches from something."""
    with _open(me) as c:
        subjects = c.execute("select code, name from core.subject order by name").fetchall() if me.school_id else SUBJECTS
        grades = [r["grade"] for r in c.execute("select distinct grade from core.class order by grade").fetchall()] if me.school_id else list(range(1, 13))
        return {"subjects": subjects, "grades": grades, "avatars": [{"avatar": a, "name": n} for a, n in _names(c, me).items()],
                "yes_by": [] if not me.school_id else ["uavatar"] if _office(me) else ["office", "uavatar"], "most_mb": MOST_MB, "bin_days": BIN_DAYS}


@router.get("/items/{id}")
def item(id: UUID, me: Person = Somebody) -> Detail:
    with _open(me) as c:
        return _one(c, me, _row(c, me, id))


@router.get("/items/{id}/file")
def file_of(id: UUID, me: Person = Somebody) -> Response:
    with _open(me) as c:
        r = _row(c, me, id)
    return _send(me.school_id if "shared" not in r else "", r)


def _send(school_id: str, r: dict) -> Response:
    if r["kind"] != "file":
        raise Refused(404, "There is no file here.", code="no_file")
    content = _content(school_id, r["file_hash"])
    kind = {"pdf": "application/pdf", "text": "application/octet-stream" if content.startswith(b"PK") else "text/plain; charset=utf-8"}.get(r["format"], "application/octet-stream")
    if r["format"] == "picture":
        kind = "image/png" if content.startswith(b"\x89PNG") else "image/jpeg" if content.startswith(b"\xff\xd8") else "image/webp" if content[8:12] == b"WEBP" else "image/gif"
    show = "attachment" if kind == "application/octet-stream" else "inline"
    return Response(content, media_type=kind, headers={"Content-Disposition": f'{show}; filename="document"', "Content-Security-Policy": "default-src 'none'; sandbox"})


# --- something new ------------------------------------------------------------------------------------------------------------------------------
class NewFolder(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    at: str = Field(default="top", max_length=60)
    subject: str = Field(default="", max_length=40)
    grade: int | None = Field(default=None, ge=0, le=13)
    language: Language = ""


@router.post("/folders", status_code=201)
def new_folder(new: NewFolder, me: Person = Somebody) -> Detail:
    with _open(me) as c:
        spot = _spot(c, me, new.at)
        return _one(c, me, _add(c, me, spot, kind="folder", name=_named(c, me, spot, new.name), subject=new.subject.strip().lower(), grade=new.grade, language=new.language))


class NewLink(BaseModel):
    url: str = Field(min_length=4, max_length=500)
    name: str = Field(default="", max_length=120)
    at: str = Field(default="top", max_length=60)


@router.post("/links", status_code=201)
def new_link(new: NewLink, me: Person = Somebody) -> Detail:
    """Only the address is kept; nobody opens the page. An avatar cannot learn from a web page yet."""
    url = new.url.strip() if re.match(r"https?://", new.url.strip(), re.I) else f"https://{new.url.strip()}"
    if not re.fullmatch(r"https?://[^\s/@:?#\"'<>\\]+\.[^\s/@:?#\"'<>\\]{2,}(:\d{1,5})?([/?#][^\s\"'<>\\]*)?", url, re.I):
        raise Refused(422, "This is not a whole address.", "Write it like openmaths.example/fractions.", code="no_address", field="url")
    with _open(me) as c:
        spot = _spot(c, me, new.at)
        name = _free(_clean(new.name) or _clean(re.sub(r"^https?://(www\.)?", "", url, flags=re.I).split("/")[0]), _there(c, me, spot))
        return _one(c, me, _add(c, me, spot, kind="link", name=name, url=url))


@router.post("/files", status_code=201)
@takes_files(megabytes=MOST_MB)
def new_file(file: Annotated[UploadFile, File()], at: Annotated[str, Form(max_length=60)] = "top", name: Annotated[str, Form(max_length=300)] = "", subject: Annotated[str, Form(max_length=40)] = "",
             grade: Annotated[int | None, Form(ge=0, le=13)] = None, language: Annotated[Language, Form()] = "", about: Annotated[str, Form(max_length=1000)] = "", me: Person = Somebody) -> Detail:
    """One file for each call, so that the page shows how far each one is. What it is, its first bytes say, never its name."""
    content = file.file.read(MOST_MB * 1024 * 1024 + 1)
    if len(content) > MOST_MB * 1024 * 1024:
        raise Refused(413, f"The file is larger than {MOST_MB} MB.", "Split it into parts.", code="too_large")
    if not content:
        raise Refused(422, "The file is empty.", code="empty_file")
    made = _keep(me, at, content, _clean(name or file.filename or "") or "file", subject.strip().lower(), grade, language, about.strip(), wait=3)
    with _open(me) as c:
        return _one(c, me, _row(c, me, made))


def _keep(me: Person, at: str, content: bytes, name: str, subject: str, grade: int | None, language: str, about: str, wait: float | None) -> UUID:
    """The file, its row, and the reading in the background; `wait`: so many seconds for a small one."""
    kind, file_hash = knowledge.kind_of(content), hashlib.sha256(content).hexdigest()
    with _open(me) as c:
        spot = _spot(c, me, at)
        r = _add(c, me, spot, kind="file", name=_free(name, _there(c, me, spot)), subject=subject, grade=grade, language=language, about=about, format=kind,
                 file_name=name, file_hash=file_hash, size=len(content), reading="reading")
        path = _folder_of_files(me.school_id) / file_hash
        if not path.exists():
            vault.write(path, content)  # sealed on the disk
    job = threading.Thread(target=_read, args=(me.school_id, r["id"], kind, content, about), name=f"library-read-{r['id']}", daemon=True)
    job.start()
    job.join(wait)
    return r["id"]


AT_ONCE = threading.Semaphore(2)  # files that are read at the same time: fifty large ones from one click must not take the whole computer


def _read(school_id: str, id: UUID, kind: str, content: bytes, about: str) -> None:
    """What an avatar would find in it. A picture says only what somebody wrote about it: no model on this PC reads pictures yet."""
    try:
        with AT_ONCE:
            seen = knowledge.look_into(kind, content, about)
    except Refused:
        seen = {"pages": 0, "begins": "", "outline": [], "empty": []}
    except Exception:  # noqa: BLE001 - a strange file must not stay "is being read" for ever
        seen = {"pages": 0, "begins": "", "outline": [], "empty": []}
    with db.school_by_id(school_id) if school_id else db.platform() as c:
        c.execute(f"update {'library.item' if school_id else 'library.ours'} set reading = %s, pages = %s, begins = %s, outline = %s, empty_pages = %s where id = %s",
                  ("read" if seen["begins"] else "unreadable", seen["pages"], seen["begins"], Jsonb(seen["outline"]), seen["empty"], id))


# --- rename, move, what it is for ---------------------------------------------------------------------------------------------------------------
class Change(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    at: str | None = Field(default=None, max_length=60)
    subject: str | None = Field(default=None, max_length=40)
    grade: int | None = Field(default=None, ge=0, le=13)
    language: Language | None = None
    about: str | None = Field(default=None, max_length=1000)


@router.patch("/items/{id}")
def change(id: UUID, new: Change, me: Person = Somebody) -> Detail:
    with _open(me) as c:
        r, table = _row(c, me, id, change=True), _table(me)
        if r["binned_at"]:
            raise Refused(409, "This is in the bin.", "Put it back first.", code="in_bin")
        said = new.model_fields_set
        if new.at is not None:
            _move(c, me, r, new.at)
            r = _row(c, me, id)
        if new.name is not None:
            spot = {"parent": r["parent"], "owner_id": r.get("owner_id"), "shared": r.get("shared")}
            with _one_name():
                c.execute(f"update {table} set name = %s where id = %s", (_named(c, me, spot, new.name, id), id))
        what = {k: v.strip().lower() if k == "subject" else v for k in ("subject", "grade", "language", "about") if k in said and ((v := getattr(new, k)) is not None or k == "grade")}
        if any(r[k] != v for k, v in what.items()):
            if r["kind"] == "file" and any(g["state"] in ("on", "reading", "uavatar", "office") for g in _given(c, me, [r]).get(str(id), [])):
                raise Refused(409, "An avatar has this file already.", "Switch it off there first.", code="taught_from")
            c.execute(f"update {table} set {', '.join(f'{k} = %s' for k in what)} where id = %s", (*what.values(), id))
            if r["format"] == "picture" and "about" in what:
                _read_again(c, me, r, what["about"])
        return _one(c, me, _row(c, me, id))


def _read_again(c: psycopg.Connection, me: Person, r: dict, about: str) -> None:
    """The words about a picture are what an avatar knows of it."""
    seen = knowledge.look_into("picture", b"", about)
    c.execute(f"update {_table(me)} set reading = %s, pages = 1, begins = %s, outline = %s, empty_pages = '{{}}' where id = %s",
              ("read" if seen["begins"] else "unreadable", seen["begins"], Jsonb(seen["outline"]), r["id"]))


def _move(c: psycopg.Connection, me: Person, r: dict, at: str) -> None:
    spot, table = _spot(c, me, at), _table(me)
    inside = _under(c, table, r["id"])
    if spot["parent"] and str(spot["parent"]) in {str(x["id"]) for x in inside}:
        raise Refused(409, "A folder cannot go into itself.", code="into_itself")
    if me.school_id and str(spot["owner_id"]) != str(r["owner_id"]):  # the school's stays the school's, a teacher's stays the teacher's
        raise Refused(403, "This is not yours to change.", "Ask who put it here.", code="not_yours")
    if len(spot["way"]) + max(x["deep"] for x in inside) >= MOST_DEEP:
        raise Refused(409, "There are enough folders in folders here.", "Put it one folder higher.", code="too_deep")
    if r["name"].lower() in _there(c, me, spot, r["id"]):
        raise Refused(409, "This name is already there.", "Take another one.", code="name_there")
    with _one_name():
        c.execute(f"update {table} set parent = %s where id = %s", (spot["parent"], r["id"]))
    if not me.school_id and spot["shared"] != r["shared"]:
        c.execute("update library.ours set shared = %s where id = any(%s::uuid[])", (spot["shared"], [str(x["id"]) for x in inside]))
        events.audit(c, me, "library.shared" if spot["shared"] else "library.unshared", str(r["id"]), name=r["name"])


# --- the bin ------------------------------------------------------------------------------------------------------------------------------------
@router.delete("/items/{id}", status_code=204)
def away(id: UUID, for_good: bool = False, me: Person = Somebody) -> None:
    """First into the bin, with everything inside; from there for good. What lies in the bin no avatar uses any more."""
    with _open(me) as c:
        r, table = _row(c, me, id, change=True), _table(me)
        if for_good:
            if str(r["bin_root"]) != str(id):
                raise Refused(409, "Put it into the bin first.", code="not_in_bin")
            gone = _delete(c, me, r)
        else:
            if r["binned_at"]:
                raise Refused(409, "This is in the bin already.", code="in_bin")
            inside = _under(c, table, id)
            _take(c, me, [x for x in inside if x["kind"] == "file"], None)
            c.execute(f"update {table} set binned_at = now(), bin_root = %s where id = any(%s::uuid[])", (id, [str(x["id"]) for x in inside]))
            gone = []
    _unlink(me, gone)


@router.post("/items/{id}/back")
def back(id: UUID, me: Person = Somebody) -> Detail:
    """Out of the bin, to where it was; if that folder is gone, to the top. An avatar does not get it back by itself: that needs a new yes."""
    with _open(me) as c:
        r, table = _row(c, me, id, change=True), _table(me)
        if str(r["bin_root"]) != str(id):
            raise Refused(409, "This is not in the bin.", code="not_in_bin")
        home = c.execute(f"select * from {table} where id = %s and binned_at is null", (r["parent"],)).fetchone() if r["parent"] else None
        spot = {"parent": home["id"] if home else None, "owner_id": r.get("owner_id"), "shared": home["shared"] if home and "shared" in home else r.get("shared")}
        with _one_name():
            c.execute(f"update {table} set parent = %s, name = %s, binned_at = null, bin_root = null where id = %s", (spot["parent"], _free(r["name"], _there(c, me, spot, id)), id))
        c.execute(f"update {table} set binned_at = null, bin_root = null where bin_root = %s", (id,))
        if not me.school_id and spot["shared"] != r["shared"]:
            c.execute("update library.ours set shared = %s where id = any(%s::uuid[])", (spot["shared"], [str(x["id"]) for x in _under(c, table, id)]))
        return _one(c, me, _row(c, me, id))


def _delete(c: psycopg.Connection, me: Person, r: dict) -> list[str]:
    """The rows, and in the module knowledge the text and the file. Gives the hashes whose files may go too."""
    table = _table(me)
    # everything under it in the table, also what went into the bin on its own before: the row above it takes it along
    what = "t.id, t.kind, t.file_hash" + ("" if me.school_id else ", t.book_id")
    inside = c.execute(f"with recursive down as (select {what} from {table} t where id = %s union select {what} from {table} t join down on t.parent = down.id) select * from down", (r["id"],)).fetchall()
    if me.school_id:
        proposals = [str(g["proposal_id"]) for g in c.execute("select proposal_id from library.given where item_id = any(%s::uuid[]) and proposal_id is not null", ([str(x["id"]) for x in inside],)).fetchall()]
        books = [p["book_id"] for p in knowledge.standing(c, [], proposals)[1].values() if p["book_id"]]
    else:
        proposals, books = [], [str(x["book_id"]) for x in inside if x["book_id"]]
    if proposals or books:
        knowledge.erase(c, me, books, proposals)
    c.execute(f"delete from {table} where id = %s", (r["id"],))
    events.audit(c, me, "library.deleted", str(r["id"]), name=r["name"], number=sum(x["kind"] != "folder" for x in inside))
    return [x["file_hash"] for x in inside if x["file_hash"]]


def _unlink(me: Person, hashes: list[str]) -> None:
    """Only after the rows are gone, and only what no other row of the same school holds."""
    if not hashes:
        return
    with _open(me) as c:
        kept = {r["file_hash"] for r in c.execute(f"select file_hash from {_table(me)} where file_hash = any(%s)", (hashes,)).fetchall()}
    for h in set(hashes) - kept:
        (_folder_of_files(me.school_id) / h).unlink(missing_ok=True)


def _sweep(me: Person) -> None:
    """What lies in the bin longer than thirty days goes, the next time somebody who may change it looks in."""
    with _open(me) as c:
        old = c.execute(f"select * from {_table(me)} where bin_root = id and binned_at < now() - make_interval(days => %s) limit 20", (BIN_DAYS,)).fetchall()
        gone = [h for r in old if _may_change(me, r) for h in _delete(c, me, r)]
    _unlink(me, gone)


# --- a document for an avatar -------------------------------------------------------------------------------------------------------------------
class Give(BaseModel):
    avatar: str = Field(min_length=1, max_length=64)
    licence: str = Field(default="", max_length=200, description="only UAvatar: for example CC BY 4.0, or: our own material")
    allowed_by: str = Field(default="", max_length=200, description="only UAvatar: who allows the use")
    sure: bool = False


class Gave(BaseModel):
    asked: int  # so many documents were given or handed in
    left_out: int  # so many of the folder could not: no text, or nobody said for which subject and class level
    item: Detail


@router.post("/items/{id}/avatars")
def give(id: UUID, new: Give, me: Person = Somebody) -> Gave:
    """This document, or every document of this folder. A teacher asks the school's office, the office hands it in to UAvatar, and UAvatar's knowledge admin says yes."""
    with _open(me) as c:
        r = _row(c, me, id, change=True)
        if r["binned_at"]:
            raise Refused(409, "This is in the bin.", "Put it back first.", code="in_bin")
        names = _names(c, me)
        if new.avatar not in names:
            raise Refused(404, "There is no such avatar.", code="no_avatar")
        files = [x for x in _under(c, _table(me), id) if x["kind"] != "folder"]
        ways, given = _ways(c, _table(me), [x["id"] for x in files]), _given(c, me, [x for x in files if x["kind"] == "file"])
        fit, last = [], None
        for x in files:
            x |= _inherited(x, ways.get(str(x["id"]), []))
            if no := _why_not(x):
                last = no
            elif not any(g["avatar"] == new.avatar and g["state"] not in ("no", "off") for g in given.get(str(x["id"]), [])):
                fit.append(x)
        if last and (r["kind"] != "folder" or len(files) == 1):
            raise last
        if not files or last and not fit and all(_why_not(x) for x in files):
            raise Refused(409, "There is nothing in this folder that an avatar can read.", code="nothing_to_give")
        if not me.school_id:
            _teach(c, me, fit, new)
        for x in fit if me.school_id else ():
            g = c.execute("""insert into library.given (school_id, item_id, avatar, avatar_name, state, asked_by, asked_name) values (%s, %s, %s, %s, 'office', %s, %s)
                             on conflict (item_id, avatar) do update set state = 'office', avatar_name = excluded.avatar_name, asked_by = excluded.asked_by, asked_name = excluded.asked_name, asked_at = now(),
                             answered_by = null, answered_name = '', answered_at = null, reason = '', answer = '', proposal_id = null returning *""",
                          (me.school_id, x["id"], new.avatar, names[new.avatar], me.id, me.name)).fetchone()
            events.audit(c, me, "library.asked", str(x["id"]), name=x["name"], to=names[new.avatar])
            if _office(me):
                _hand_in(c, me, g, x)
    with _open(me) as c:
        return Gave(asked=len(fit), left_out=sum(_why_not(x) is not None for x in files), item=_one(c, me, _row(c, me, id)))


def _why_not(x: dict) -> Refused | None:
    if x["kind"] == "link":
        return Refused(409, "The AI teacher cannot read web pages yet.", "Upload it as a file.", code="link_not_read")
    if x["reading"] == "reading":
        return Refused(409, "This file is still being read.", "Try it again in a moment.", code="still_reading")
    if x["reading"] == "unreadable":
        return Refused(409, "There is no text in this file that can be read.", "Write a few words about it.", code="no_text")
    if not x["subject"] or x["grade"] is None or not x["language"]:
        return Refused(409, "Say first for which subject, class level and language it is.", code="needs_class")
    return None


def _teach(c: psycopg.Connection, me: Person, files: list[dict], new: Give) -> None:
    """UAvatar's own document: its admin says at once who allows it, and the avatar gets it."""
    if files and (len(new.licence.strip()) < 2 or len(new.allowed_by.strip()) < 2 or not new.sure):
        raise Refused(422, "Say under which licence it may be used and who allows it.", code="needs_licence")
    for x in files:
        book = knowledge.teach(me, new.avatar, subject=x["subject"], grade=x["grade"], language=x["language"], licence=new.licence.strip(), allowed_by=new.allowed_by.strip(),
                               book=str(x["book_id"] or ""), content=_content("", x["file_hash"]), kind=x["format"], title=x["name"], file_name=x["file_name"], words=x["about"])
        c.execute("update library.ours set book_id = %s, asked_avatar = %s, licence = %s, allowed_by = %s where id = %s", (book, new.avatar, new.licence.strip(), new.allowed_by.strip(), x["id"]))


def _hand_in(c: psycopg.Connection, me: Person, g: dict, x: dict) -> None:
    """The office said yes: the document goes to UAvatar as material of this school (module knowledge). Only this school's avatar lessons ever use it."""
    proposal = knowledge.hand_in(c, me, person_id=str(g["asked_by"] or me.id), by_name=g["asked_name"], content=_content(me.school_id, x["file_hash"]), kind=x["format"], title=x["name"],
                                 note=x["about"], subject=x["subject"], grade=x["grade"], language=x["language"], file_name=x["file_name"])
    c.execute("update library.given set state = 'uavatar', proposal_id = %s, answered_by = %s, answered_name = %s, answered_at = now() where id = %s", (proposal, me.id, me.name, g["id"]))


@router.delete("/items/{id}/avatars/{avatar}")
def take(id: UUID, avatar: str, me: Person = Somebody) -> Detail:
    """This avatar no longer teaches from it. Who may change the document may do that, and the school's office for every document of its school."""
    with _open(me) as c:
        r = _row(c, me, id)
        if not _may_change(me, r) and not ("shared" not in r and _office(me)):
            raise Refused(403, "This is not yours to change.", "Ask who put it here.", code="not_yours")
        if not _take(c, me, [x for x in _under(c, _table(me), id) if x["kind"] == "file"], avatar):
            raise Refused(404, "This avatar does not have it.", code="not_given")
        return _one(c, me, _row(c, me, id))


def _take(c: psycopg.Connection, me: Person, files: list[dict], avatar: str | None) -> int:
    n = 0
    for x in files:
        for g in _given(c, me, [x]).get(str(x["id"]), []):
            if avatar not in (None, g["avatar"]):
                continue
            if g["state"] == "on":
                knowledge.let_go(c, me, g["book"], g["avatar"])
            if g["state"] == "reading":  # a book that nobody approved yet goes whole: then the reading ends without giving it to the avatar
                knowledge.erase(c, me, [g["book"]], [])
            if "row" in g:
                if g["state"] == "uavatar":
                    knowledge.erase(c, me, [], [str(g["row"]["proposal_id"])])
                c.execute("delete from library.given where id = %s", (g["row"]["id"],))
            events.audit(c, me, "library.taken_away", str(x["id"]), name=x["name"], **{"from": g["name"]})
            n += 1
    return n


# --- the yes ----------------------------------------------------------------------------------------------------------------------------------------
WAITING = """select g.id, g.item_id, g.avatar, g.avatar_name, g.asked_name, g.asked_at, g.answered_name as office_name, g.proposal_id, i.name, i.kind, i.format, i.subject, i.grade, i.language,
                    i.pages, i.begins, i.outline, i.empty_pages, i.about, i.file_hash, i.file_name, i.parent from library.given g join library.item i on i.id = g.item_id where i.binned_at is null"""


def _from_schools(c: psycopg.Connection) -> list[dict]:
    """What the offices of the schools handed in, for UAvatar: read school by school through the wall of each."""
    handed: dict[str, list[dict]] = {}
    for p in knowledge.handed_in(c):
        handed.setdefault(p["school_id"], []).append(p)
    out = []
    for school, some in handed.items():
        with db.school_by_id(school) as s:
            out += [r | {"school": some[0]["school"], "school_id": school} for r in _with_folder(s, s.execute(f"{WAITING} and g.state = 'uavatar' and g.proposal_id = any(%s::uuid[])", ([p["id"] for p in some],)).fetchall())]
    return sorted(out, key=lambda r: r["asked_at"])


def _with_folder(c: psycopg.Connection, rows: list[dict]) -> list[dict]:
    ways = _ways(c, "library.item", [r["item_id"] for r in rows]) if rows else {}
    return [r | _inherited(r, ways.get(str(r["item_id"]), [])) for r in rows]


def _waiting(c: psycopg.Connection, me: Person) -> list[dict]:
    if not me.school_id:
        return _from_schools(c)
    return [r | {"school": "", "school_id": me.school_id} for r in _with_folder(c, c.execute(f"{WAITING} and g.state = 'office' order by g.asked_at").fetchall())]


def _judge(me: Person = Somebody) -> Person:
    if me.school_id and not _office(me):
        raise Refused(403, "You do not have the right for this.", "The school's office says yes or no.", code="no_right")
    return me


def _waits(c: psycopg.Connection, me: Person, id: UUID) -> dict:
    if not (w := next((w for w in _waiting(c, me) if w["id"] == id), None)):
        raise Refused(404, "This does not wait any more.", code="no_item")
    return w


@router.get("/waiting")
def waiting(me: Person = Depends(_judge)) -> list[Waits]:
    with _open(me) as c:
        return _waiting(c, me)


@router.get("/waiting/{id}/file")
def waiting_file(id: UUID, me: Person = Depends(_judge)) -> Response:
    with _open(me) as c:
        w = _waits(c, me, id)
    return _send(w["school_id"], w)


class Answer(BaseModel):
    yes: bool
    reason: Literal["", "name", "copy", "class", "wrong"] = ""
    words: str = Field(default="", max_length=400)
    licence: str = Field(default="", max_length=200)
    allowed_by: str = Field(default="", max_length=200)
    sure: bool = False


@router.post("/waiting/{id}")
def answer(id: UUID, said: Answer, me: Person = Depends(_judge)) -> dict:
    """The office for its teachers; UAvatar's knowledge admin for the schools, with the licence. Gives how many still wait."""
    if not said.yes and not said.reason:
        raise Refused(422, "Say why not.", code="no_reason", field="reason")
    with _open(me) as c:
        w = _waits(c, me, id)
        if me.school_id and said.yes:
            if no := _why_not(w | {"reading": "read"}):
                raise no
            _hand_in(c, me, c.execute("select * from library.given where id = %s", (id,)).fetchone(), w)
        elif not me.school_id and said.yes:
            if len(said.licence.strip()) < 2 or len(said.allowed_by.strip()) < 2 or not said.sure:
                raise Refused(422, "Say under which licence it may be used and who allows it.", code="needs_licence")
            knowledge.teach(me, w["avatar"], subject=w["subject"], grade=w["grade"], language=w["language"], licence=said.licence.strip(), allowed_by=said.allowed_by.strip(), proposal=str(w["proposal_id"]))
        elif me.school_id:
            _no(c, id, said, me.id, me.name)
        else:
            knowledge.refuse(me, str(w["proposal_id"]), f"{WHY[said.reason]} {said.words.strip()}".strip())
            with db.school_by_id(w["school_id"]) as s:
                _no(s, id, said, None, "UAvatar")
        events.audit(c, me, "library.answered", str(w["item_id"]), name=w["name"], yes=said.yes, to=w["avatar_name"])
    with _open(me) as c:
        return {"waiting": _how_many_wait(c, me)}


def _no(c: psycopg.Connection, id: UUID, said: Answer, by: str | None, name: str) -> None:
    c.execute("update library.given set state = 'no', reason = %s, answer = %s, answered_by = %s, answered_name = %s, answered_at = now() where id = %s", (said.reason, said.words.strip(), by, name, id))
