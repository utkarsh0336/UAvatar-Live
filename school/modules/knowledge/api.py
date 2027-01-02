"""Knowledge: what an avatar knows and teaches (PDF 4.2, and the owner's decision of 27 December 2026).

- /knowledge/admin/...    the page "Knowledge admin". Every call: `rights.knowledge_admin()`. Nobody else, not the maker of an avatar, not a teacher,
                          not the office of a school. Then the database role school_knowledge, the only one that writes these tables.
- /knowledge/proposals    a teacher hands in material of his own; the admin accepts or refuses it.
- /knowledge/known        a teacher or the office sees which sets the avatars of the school know; nothing to change.
- /knowledge/teacher/...  the two doors of docs/avatar-trainer/KNOWLEDGE.md, for the service of the avatar: a lesson, and an answer to a question.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import CODES, Language
from school.offers import ask
from school.limits import takes_files
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import find, read, store

router = APIRouter()
ADMIN = "/admin"
LANGUAGES = CODES


# --- what goes out ---------------------------------------------------------------------------------------------------------------------------
class Book(BaseModel):
    id: UUID
    uid: str
    title: str
    subject: str
    grade: int | None
    language: str
    kind: str
    file_name: str
    size: int
    pages: int
    pages_read: int
    first_page: int
    problems: list[str]
    state: str
    version: int
    replaces: UUID | None
    school: str | None
    licence: str
    allowed_by: str
    uploaded_at: datetime
    approved_at: datetime | None
    passages: int
    sets: list[str]


class SetOfBooks(BaseModel):
    id: UUID
    uid: str
    name: str
    subject: str
    grade: int
    language: str
    version: int
    made_at: datetime
    books: list[dict]
    avatars: list[str]
    avatar_names: list[str] = []


class Avatar(BaseModel):
    avatar: str
    name: str
    maker: str
    maker_stand_in: bool = False
    schools: list[str]
    languages: list[str]
    sets: list[dict]
    books: int
    pages: int


class Passage(BaseModel):
    text: str
    book: str
    page: int
    paragraph: int


class Tried(BaseModel):
    kind: str
    sure: bool
    sentences: list[str]
    side_note: str
    sources: list[str]
    passages: list[Passage]
    sets: int
    to_teacher: bool = False


class Proposal(BaseModel):
    id: UUID
    school: str
    by_name: str
    title: str
    note: str
    subject: str
    grade: int | None
    language: str
    kind: str
    file_name: str
    size: int
    state: str
    answer: str
    at: datetime
    decided_at: datetime | None
    book_id: UUID | None


class Line(BaseModel):
    n: int
    at: datetime
    what: str
    target: str
    detail: dict


# --- helpers ---------------------------------------------------------------------------------------------------------------------------------
async def _content(request: Request) -> bytes:
    """The bytes of an upload, never more than read.MOST_BYTES."""
    said = request.headers.get("content-length")
    if said and said.isdigit() and int(said) > read.MOST_BYTES:
        raise Refused(413, f"The file is larger than {read.MOST_BYTES // 1024 // 1024} MB.", "Split it into parts.", code="too_large")
    parts, size = [], 0
    async for part in request.stream():
        size += len(part)
        if size > read.MOST_BYTES:
            raise Refused(413, f"The file is larger than {read.MOST_BYTES // 1024 // 1024} MB.", "Split it into parts.", code="too_large")
        parts.append(part)
    content = b"".join(parts)
    if not content:
        raise Refused(422, "The file is empty.", code="empty_file")
    return content


def _kind(content: bytes) -> str:
    try:
        return read.kind_of(content)
    except read.Unreadable as e:
        raise Refused(422, str(e), code="unreadable") from None


def _file_name(name: str) -> str:
    return re.sub(r"[\x00-\x1f/\\]", "", name or "")[-200:]


def _avatars(c) -> dict[str, dict]:
    """Every avatar of every school (core.avatar) and of the studio, by its name in module 1."""
    found: dict[str, dict] = {}
    for r in c.execute("select * from knowledge.all_avatars()").fetchall():
        a = found.setdefault(r["trainer_id"], {"avatar": r["trainer_id"], "name": r["name"], "maker": "", "maker_stand_in": True, "schools": [], "languages": []})
        a["schools"].append(r["school"])
        a["languages"] = sorted(set(a["languages"]) | set(r["languages"] or []))
    with db.platform() as p:
        made = ask("studio.all_avatars", p, stand_in=[])
    for m in made or []:
        a = found.setdefault(m["trainer_id"], {"avatar": m["trainer_id"], "name": m.get("name", m["trainer_id"]), "maker": "", "maker_stand_in": True, "schools": [], "languages": []})
        if m.get("maker"):  # module 19 knows who made it; until then the page says that it does not know yet
            a["maker"], a["maker_stand_in"] = m["maker"], False
        if m.get("school") and m["school"] not in a["schools"]:
            a["schools"].append(m["school"])
    return found


BOOKS = """select b.id, b.uid, b.title, b.subject, b.grade, b.language, b.kind, b.file_name, b.size, b.pages, b.pages_read, b.first_page, b.problems, b.state, b.version, b.replaces,
                  s.name as school, b.licence, b.allowed_by, b.uploaded_at, b.approved_at,
                  (select count(*) from knowledge.passage p where p.book_id = b.id) as passages,
                  coalesce((select array_agg(k.name || ' v' || k.version order by k.name) from knowledge.set_book sb join knowledge.kset k on k.id = sb.set_id where sb.book_id = b.id), '{}') as sets
           from knowledge.book b left join knowledge.school_names() s on s.id = b.owner_school"""


def _book(c, id: UUID) -> dict:
    row = c.execute(f"{BOOKS} where b.id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such book.", code="no_book")
    return row


def _new_book(c, me: Person, content: bytes, kind: str, title: str, subject: str, grade: int | None, language: str, name: str, words: str,
              replaces: UUID | None = None, owner_school: str | None = None, proposal_id: str | None = None, first_page: int = 1) -> dict:
    version = 1
    if replaces:
        old = _book(c, replaces)
        if old["state"] == "withdrawn":
            raise Refused(409, "A withdrawn book gets no new version. Upload it as a new book.", code="withdrawn")
        # a new version belongs to whom the old one belongs: a school's own book stays that school's, always
        owned = c.execute("select owner_school, proposal_id from knowledge.book where id = %s", (str(replaces),)).fetchone()
        owner_school = str(owned["owner_school"]) if owned["owner_school"] else None
        proposal_id = str(owned["proposal_id"]) if owned["proposal_id"] else None
        version = c.execute("select coalesce(max(version), 0) + 1 as v from knowledge.book where id = %s or replaces = %s", (str(replaces), str(replaces))).fetchone()["v"]
    file_hash = read.keep(content)
    row = c.execute("""insert into knowledge.book (title, subject, grade, language, kind, file_name, file_hash, size, version, replaces, owner_school, proposal_id, uploaded_by, first_page)
                       values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                    (title, subject, grade, language, kind, _file_name(name), file_hash, len(content), version, str(replaces) if replaces else None, owner_school, proposal_id, me.id,
                     first_page)).fetchone()
    events.audit(c, me, "knowledge.uploaded", str(row["id"]), title=title, kind=kind, version=version, by=me.name)
    return {"id": str(row["id"]), "kind": kind, "file_hash": file_hash, "language": language, "words": words, "first_page": first_page}


def _read_later(made: dict) -> None:
    store.start_reading(made["id"], made["kind"], made["file_hash"], made["language"], made["words"], made["first_page"])


# --- the page "Knowledge admin" --------------------------------------------------------------------------------------------------------------
@router.get(f"{ADMIN}/overview")
def overview(me: Person = rights.knowledge_admin()) -> dict:
    with store.admin(me) as c:
        states = {r["state"]: r["n"] for r in c.execute("select state, count(*) as n from knowledge.book group by state").fetchall()}
        n = c.execute("""select (select count(*) from knowledge.kset) as sets, (select count(distinct avatar) from knowledge.attached) as avatars_with_sets,
                                (select coalesce(sum(pages), 0) from knowledge.book where state = 'approved') as pages,
                                (select count(*) from knowledge.proposal where state = 'proposed') as proposals""").fetchone()
        avatars = len(_avatars(c))
    return {"books": states, "avatars": avatars, **n, "practice": practice()}


@router.get(f"{ADMIN}/avatars")
def avatars(me: Person = rights.knowledge_admin()) -> list[Avatar]:
    with store.admin(me) as c:
        found = _avatars(c)
        for r in c.execute("select distinct avatar from knowledge.attached").fetchall():
            found.setdefault(r["avatar"], {"avatar": r["avatar"], "name": r["avatar"], "maker": "", "schools": [], "languages": []})
        sets = c.execute("""select a.avatar, k.id, k.name, k.subject, k.grade, k.language, k.version, a.attached_at,
                                   (select count(*) from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id where sb.set_id = k.id and b.state = 'approved') as books,
                                   (select coalesce(sum(b.pages), 0) from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id where sb.set_id = k.id and b.state = 'approved') as pages
                            from knowledge.attached a join knowledge.kset k on k.id = a.set_id order by k.name""").fetchall()
    out = []
    for a in sorted(found.values(), key=lambda a: a["name"].lower()):
        own = [dict(s, id=str(s["id"])) for s in sets if s["avatar"] == a["avatar"]]
        out.append(Avatar(**a, sets=own, books=sum(s["books"] for s in own), pages=sum(s["pages"] for s in own)))
    return out


@router.get(f"{ADMIN}/books")
def books(me: Person = rights.knowledge_admin()) -> list[Book]:
    with store.admin(me) as c:
        return c.execute(f"{BOOKS} order by b.uploaded_at desc limit 500").fetchall()


@router.post(f"{ADMIN}/books", status_code=201)
@takes_files(megabytes=60)  # read.MOST_BYTES; the door adds 1 MB for the rest, so that the call itself answers "larger than 60 MB"
async def upload(request: Request, title: Annotated[str, Query(min_length=1, max_length=200)], language: Language = "en", subject: Annotated[str, Query(max_length=40)] = "",
                 grade: Annotated[int | None, Query(ge=0, le=13)] = None, name: Annotated[str, Query(max_length=300)] = "", words: Annotated[str, Query(max_length=3000)] = "",
                 replaces: UUID | None = None, first_page: Annotated[int, Query(ge=1, le=9999)] = 1, me: Person = rights.knowledge_admin()) -> Book:
    """The file is the body of the call (any type): the service looks at its first bytes, never at its name."""
    content = await _content(request)
    kind = _kind(content)
    if kind == "picture" and len(words.strip()) < 10:
        raise Refused(422, "Write a few sentences about the picture: until a model on this PC reads pictures, they are what the avatar knows of it.", code="picture_words")
    with store.admin(me) as c:
        made = _new_book(c, me, content, kind, title.strip(), subject.strip().lower(), grade, language, name, words, replaces, first_page=first_page)
    _read_later(made)
    with store.admin(me) as c:
        return _book(c, UUID(made["id"]))


@router.get(f"{ADMIN}/books/{{id}}")
def book(id: UUID, me: Person = rights.knowledge_admin()) -> Book:
    with store.admin(me) as c:
        return _book(c, id)


@router.get(f"{ADMIN}/books/{{id}}/pages")
def book_pages(id: UUID, page: Annotated[int | None, Query(ge=1)] = None, me: Person = rights.knowledge_admin()) -> dict:
    """What was read from one page, to check it before the approval."""
    with store.admin(me) as c:
        b = _book(c, id)
        page = page or b["first_page"]
        rows = c.execute("select page, paragraph, text from knowledge.passage where book_id = %s and page = %s order by paragraph", (str(id), page)).fetchall()
        filled = [r["page"] for r in c.execute("select distinct page from knowledge.passage where book_id = %s order by page", (str(id),)).fetchall()]
    return {"book": b["title"], "page": page, "first": b["first_page"], "last": b["first_page"] + max(b["pages"], 1) - 1, "pages": b["pages"], "with_text": filled,
            "paragraphs": [r["text"] for r in rows]}


def _shown(content: bytes):
    """A picture as the browser may show it, by its first bytes, never by its name."""
    from fastapi.responses import Response
    head = content[:12]
    kind = "image/png" if head.startswith(b"\x89PNG") else "image/jpeg" if head.startswith(b"\xff\xd8") else "image/webp" if head[8:12] == b"WEBP" else "image/gif"
    return Response(content, media_type=kind, headers={"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'"})


@router.get("/pictures/{id}")
def picture(id: UUID, me: Person = need("student", "teacher", "school_admin", "guardian")):
    """A picture that goes with an answer (`picture` of knowledge.answer): only an approved one, of UAvatar or of this school, that an avatar teaches from."""
    with db.school(me) as c:
        row = c.execute("""select b.file_hash from knowledge.book b where b.id = %s and b.kind = 'picture' and b.state = 'approved'
                           and exists (select from knowledge.set_book sb join knowledge.attached a on a.set_id = sb.set_id where sb.book_id = b.id)""", (str(id),)).fetchone()
    try:
        return _shown(read.kept(row["file_hash"] if row else ""))
    except read.Unreadable:
        raise Refused(404, "There is no such picture.", code="no_file") from None


def _file_of(file_hash: str) -> bytes:
    """The file as it was sent in. It can be gone (a changed disk, a copy that came back without its files): that is said, and is no mistake of the service."""
    try:
        return read.kept(file_hash)
    except read.Unreadable:
        raise Refused(404, "The file of this book is not there any more.", "Send the file in again.", code="no_file") from None


@router.get(f"{ADMIN}/books/{{id}}/file")
def book_file(id: UUID, me: Person = rights.knowledge_admin()):
    from fastapi.responses import Response
    with store.admin(me) as c:
        row = c.execute("select kind, file_hash, file_name from knowledge.book where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such book.", code="no_book")
    if not row["file_hash"]:  # its owner deleted the document for good (offers.erase)
        raise Refused(404, "The file of this book was deleted.", code="no_file")
    content = _file_of(row["file_hash"])
    if row["kind"] == "picture":
        return _shown(content)
    return Response(content, media_type="application/octet-stream", headers={"Content-Disposition": "attachment; filename=\"book\""})


class Approval(BaseModel):
    licence: str = Field(min_length=2, max_length=200, description="for example: CC BY 4.0, OpenStax; or: our own material")
    allowed_by: str = Field(min_length=2, max_length=200, description="who allows the use: the publisher, the author, the school")
    sure: Literal[True] = Field(description="the admin ticks that this person really allows the use")


def _state(c, me: Person, id: UUID, wanted: str, allowed_from: tuple[str, ...], what: str, **extra) -> dict:
    b = _book(c, id)
    if b["state"] not in allowed_from:
        raise Refused(409, f"This book is {b['state']}; it cannot become {wanted} now.", code="wrong_state")
    sets = {"checked": "checked_by = %(me)s, checked_at = now()", "approved": "approved_by = %(me)s, approved_at = now(), licence = %(licence)s, allowed_by = %(allowed_by)s",
            "withdrawn": "withdrawn_at = now()"}[wanted]
    c.execute(f"update knowledge.book set state = %(state)s, {sets} where id = %(id)s", {"state": wanted, "me": me.id, "id": str(id), **extra})
    events.audit(c, me, what, str(id), title=b["title"], version=b["version"], by=me.name, **extra)
    return b


@router.post(f"{ADMIN}/books/{{id}}/check")
def check(id: UUID, me: Person = rights.knowledge_admin()) -> Book:
    with store.admin(me) as c:
        _state(c, me, id, "checked", ("read",), "knowledge.checked")
        return _book(c, id)


@router.post(f"{ADMIN}/books/{{id}}/approve")
def approve(id: UUID, approval: Approval, me: Person = rights.knowledge_admin()) -> Book:
    """Only an approved book reaches an avatar. A new version takes the place of the old one in every set, and the old one is withdrawn."""
    with store.admin(me) as c:
        b = _state(c, me, id, "approved", ("checked",), "knowledge.approved", licence=approval.licence.strip(), allowed_by=approval.allowed_by.strip())
        if b["replaces"]:
            old = str(b["replaces"])
            c.execute("insert into knowledge.set_book (set_id, book_id) select set_id, %s from knowledge.set_book where book_id = %s on conflict do nothing", (str(id), old))
            c.execute("delete from knowledge.set_book where book_id = %s", (old,))
            if c.execute("update knowledge.book set state = 'withdrawn', withdrawn_at = now() where id = %s and state <> 'withdrawn'", (old,)).rowcount:
                events.audit(c, me, "knowledge.withdrawn", old, because="a new version was approved", new=str(id), by=me.name)
        return _book(c, id)


@router.post(f"{ADMIN}/books/{{id}}/withdraw")
def withdraw(id: UUID, me: Person = rights.knowledge_admin()) -> Book:
    """From now on no avatar uses it. It stays, with its history."""
    with store.admin(me) as c:
        _state(c, me, id, "withdrawn", ("reading", "read", "unreadable", "checked", "approved"), "knowledge.withdrawn")
        return _book(c, id)


class NewSet(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=40)
    grade: int = Field(ge=0, le=13)
    language: Language
    version: int = Field(default=1, ge=1, le=999)


SETS = """select k.id, k.uid, k.name, k.subject, k.grade, k.language, k.version, k.made_at,
                 coalesce((select json_agg(json_build_object('id', b.id, 'title', b.title, 'state', b.state, 'version', b.version, 'pages', b.pages) order by b.title)
                           from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id where sb.set_id = k.id), '[]') as books,
                 coalesce((select array_agg(a.avatar order by a.avatar) from knowledge.attached a where a.set_id = k.id), '{}') as avatars
          from knowledge.kset k"""


def _set(c, id: UUID) -> dict:
    row = c.execute(f"{SETS} where k.id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such set.", code="no_set")
    return row


@router.get(f"{ADMIN}/sets")
def sets(me: Person = rights.knowledge_admin()) -> list[SetOfBooks]:
    with store.admin(me) as c:
        rows, names = c.execute(f"{SETS} order by k.name, k.version desc").fetchall(), {k: a["name"] for k, a in _avatars(c).items()}
    return [{**r, "avatar_names": [names.get(a, a) for a in r["avatars"]]} for r in rows]


@router.post(f"{ADMIN}/sets", status_code=201)
def new_set(new: NewSet, me: Person = rights.knowledge_admin()) -> SetOfBooks:
    with store.admin(me) as c:
        if c.execute("select 1 as there from knowledge.kset where name = %s and version = %s", (new.name.strip(), new.version)).fetchone():
            raise Refused(409, "A set with this name and version is there already.", code="set_there")
        id = c.execute("insert into knowledge.kset (name, subject, grade, language, version, made_by) values (%s, %s, %s, %s, %s, %s) returning id",
                       (new.name.strip(), new.subject.strip().lower(), new.grade, new.language, new.version, me.id)).fetchone()["id"]
        events.audit(c, me, "knowledge.set_made", str(id), name=new.name.strip(), version=new.version, by=me.name)
        return _set(c, id)


@router.post(f"{ADMIN}/sets/{{id}}/version", status_code=201)
def next_version(id: UUID, me: Person = rights.knowledge_admin()) -> SetOfBooks:
    """A new version of a set, with the same books. The old one stays attached until the admin attaches the new one."""
    with store.admin(me) as c:
        old = _set(c, id)
        version = c.execute("select max(version) + 1 as v from knowledge.kset where name = %s", (old["name"],)).fetchone()["v"]
        new = c.execute("insert into knowledge.kset (name, subject, grade, language, version, made_by) values (%s, %s, %s, %s, %s, %s) returning id",
                        (old["name"], old["subject"], old["grade"], old["language"], version, me.id)).fetchone()["id"]
        c.execute("insert into knowledge.set_book (set_id, book_id) select %s, book_id from knowledge.set_book where set_id = %s", (new, str(id)))
        events.audit(c, me, "knowledge.set_made", str(new), name=old["name"], version=version, before=str(id), by=me.name)
        return _set(c, new)


class BookId(BaseModel):
    book_id: UUID


@router.post(f"{ADMIN}/sets/{{id}}/books")
def add_book(id: UUID, add: BookId, me: Person = rights.knowledge_admin()) -> SetOfBooks:
    with store.admin(me) as c:
        s, b = _set(c, id), _book(c, add.book_id)
        if b["state"] in ("withdrawn", "unreadable"):
            raise Refused(409, f"This book is {b['state']}: it cannot go into a set.", code="wrong_state")
        if c.execute("insert into knowledge.set_book (set_id, book_id) values (%s, %s) on conflict do nothing", (str(id), str(add.book_id))).rowcount:
            events.audit(c, me, "knowledge.set_book_added", str(id), set=s["name"], version=s["version"], book=b["title"], book_id=str(add.book_id), by=me.name)
        return _set(c, id)


@router.delete(f"{ADMIN}/sets/{{id}}/books/{{book_id}}")
def remove_book(id: UUID, book_id: UUID, me: Person = rights.knowledge_admin()) -> SetOfBooks:
    with store.admin(me) as c:
        s = _set(c, id)
        if not c.execute("delete from knowledge.set_book where set_id = %s and book_id = %s", (str(id), str(book_id))).rowcount:
            raise Refused(404, "This book is not in this set.", code="no_book")
        events.audit(c, me, "knowledge.set_book_removed", str(id), set=s["name"], version=s["version"], book_id=str(book_id), by=me.name)
        return _set(c, id)


class SetId(BaseModel):
    set_id: UUID


def _known_avatar(c, avatar: str) -> str:
    avatar = avatar.strip().lower()
    if avatar not in _avatars(c):
        raise Refused(404, "There is no such avatar.", code="no_avatar")
    return avatar


@router.post(f"{ADMIN}/avatars/{{avatar}}/sets")
def attach(avatar: str, add: SetId, me: Person = rights.knowledge_admin()) -> Avatar:
    with store.admin(me) as c:
        avatar = _known_avatar(c, avatar)
        s = _set(c, add.set_id)
        if c.execute("insert into knowledge.attached (avatar, set_id, attached_by) values (%s, %s, %s) on conflict do nothing", (avatar, str(add.set_id), me.id)).rowcount:
            events.audit(c, me, "knowledge.attached", avatar, set=s["name"], version=s["version"], set_id=str(add.set_id), by=me.name)
    return next(a for a in avatars(me) if a.avatar == avatar)


@router.delete(f"{ADMIN}/avatars/{{avatar}}/sets/{{set_id}}")
def take_away(avatar: str, set_id: UUID, me: Person = rights.knowledge_admin()) -> Avatar:
    with store.admin(me) as c:
        avatar = avatar.strip().lower()
        s = _set(c, set_id)
        if not c.execute("delete from knowledge.attached where avatar = %s and set_id = %s", (avatar, str(set_id))).rowcount:
            raise Refused(404, "This set is not attached to this avatar.", code="not_attached")
        events.audit(c, me, "knowledge.taken_away", avatar, set=s["name"], version=s["version"], set_id=str(set_id), by=me.name)
    return next(a for a in avatars(me) if a.avatar == avatar)


class Try(BaseModel):
    avatar: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=find.MOST_QUESTION)
    language: Language = "en"


@router.post(f"{ADMIN}/try")
def try_it(asked: Try, me: Person = rights.knowledge_admin()) -> Tried:
    """The admin asks as a student would, and sees the answer with book and page: exactly what the avatar would say."""
    with store.admin(me) as c:
        avatar = _known_avatar(c, asked.avatar)
        no = ask("masters.allowed", c, None, asked.question, asked.language, stand_in={"ok": True})  # UAvatar asks: the limits of one school are not in it
        reply = find.answer(c, asked.question, avatar, asked.language) if no["ok"] else find.limited(no, asked.question)
        n = len(find.attached(c, avatar))
    shown = [Passage(text=f.text, book=f.book, page=f.page, paragraph=f.paragraph) for f in reply.found]
    return Tried(**reply.plain(), passages=shown, sets=n)


@router.get(f"{ADMIN}/history")
def history(me: Person = rights.knowledge_admin()) -> list[Line]:
    """Every change of the knowledge, newest first."""
    with store.admin(me) as c:
        rows, names = c.execute("select n, at, what, target, detail from core.platform_audit where what like 'knowledge.%%' order by n desc limit 300").fetchall(), \
            {k: a["name"] for k, a in _avatars(c).items()}
    for r in rows:  # the page shows the avatar's name, never its key
        if r["what"] in ("knowledge.attached", "knowledge.taken_away") and r["target"] in names:
            r["target"] = names[r["target"]]
    return rows


PROPOSALS = """select p.id, s.name as school, p.by_name, p.title, p.note, p.subject, p.grade, p.language, p.kind, p.file_name, p.size, p.state, p.answer, p.at, p.decided_at, p.book_id
               from knowledge.proposal p left join knowledge.school_names() s on s.id = p.school_id"""


@router.get(f"{ADMIN}/proposals")
def proposals(me: Person = rights.knowledge_admin()) -> list[Proposal]:
    with store.admin(me) as c:
        return c.execute(f"{PROPOSALS} order by p.state = 'proposed' desc, p.at desc limit 300").fetchall()


def _proposal(c, id: UUID) -> dict:
    row = c.execute("select * from knowledge.proposal where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such proposal.", code="no_proposal")
    if row["state"] != "proposed":
        raise Refused(409, f"This proposal was {row['state']} already.", code="decided")
    return row


@router.post(f"{ADMIN}/proposals/{{id}}/accept")
def accept(id: UUID, me: Person = rights.knowledge_admin()) -> Book:
    """The material becomes a book of the teacher's school only. It is read now, and then checked and approved like every book."""
    with store.admin(me) as c:
        p = _proposal(c, id)
        content = _file_of(p["file_hash"])
        made = _new_book(c, me, content, p["kind"], p["title"], p["subject"], p["grade"], p["language"], p["file_name"], p["note"] if p["kind"] == "picture" else "",
                         owner_school=str(p["school_id"]), proposal_id=str(id))
        c.execute("update knowledge.proposal set state = 'accepted', decided_at = now(), book_id = %s where id = %s", (made["id"], str(id)))
        events.audit(c, me, "knowledge.proposal_accepted", str(id), title=p["title"], book=made["id"], by=me.name)
    _read_later(made)
    with store.admin(me) as c:
        return _book(c, UUID(made["id"]))


class Refusal(BaseModel):
    answer: str = Field(min_length=2, max_length=500)


@router.post(f"{ADMIN}/proposals/{{id}}/refuse")
def refuse(id: UUID, refusal: Refusal, me: Person = rights.knowledge_admin()) -> Proposal:
    with store.admin(me) as c:
        p = _proposal(c, id)
        c.execute("update knowledge.proposal set state = 'refused', answer = %s, decided_at = now() where id = %s", (refusal.answer.strip(), str(id)))
        events.audit(c, me, "knowledge.proposal_refused", str(id), title=p["title"], by=me.name)
        return c.execute(f"{PROPOSALS} where p.id = %s", (str(id),)).fetchone()


# --- a teacher proposes ----------------------------------------------------------------------------------------------------------------------
@router.post("/proposals", status_code=201)
@takes_files(megabytes=60)
async def propose(request: Request, title: Annotated[str, Query(min_length=1, max_length=200)], language: Language = "en", subject: Annotated[str, Query(max_length=40)] = "",
                  grade: Annotated[int | None, Query(ge=0, le=13)] = None, name: Annotated[str, Query(max_length=300)] = "", note: Annotated[str, Query(max_length=1000)] = "",
                  me: Person = need("teacher")) -> Proposal:
    """Material of his own: it reaches no avatar until the knowledge admin accepted, checked and approved it, and then only for his school."""
    content = await _content(request)
    kind = _kind(content)
    with db.school(me) as c:
        id = c.execute("""insert into knowledge.proposal (school_id, person_id, by_name, title, note, subject, grade, language, kind, file_name, file_hash, size)
                          values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                       (me.school_id, me.id, me.name, title.strip(), note.strip(), subject.strip().lower(), grade, language, kind, _file_name(name), read.keep(content), len(content))).fetchone()["id"]
        events.audit(c, me, "knowledge.proposed", str(id), title=title.strip())
        row = c.execute("select p.*, s.name as school from knowledge.proposal p join core.school s on s.id = p.school_id where p.id = %s", (id,)).fetchone()
    return row


@router.get("/proposals")
def my_proposals(me: Person = need("teacher")) -> list[Proposal]:
    with db.school(me) as c:
        return c.execute("""select p.*, s.name as school from knowledge.proposal p join core.school s on s.id = p.school_id
                            where p.person_id = %s order by p.at desc limit 100""", (me.id,)).fetchall()


@router.get("/known")
def known(me: Person = need("teacher", "school_admin")) -> list[dict]:
    """Which sets the avatars of this school know: only to choose among them. Changing it is the knowledge admin's alone."""
    with db.school(me) as c:
        rows = c.execute("""select v.name, v.trainer_id as avatar,
                                   coalesce((select json_agg(json_build_object('name', k.name, 'version', k.version, 'subject', k.subject, 'grade', k.grade, 'language', k.language,
                                                                               'books', (select json_agg(b.title order by b.title) from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id where sb.set_id = k.id)) order by k.name)
                                             from knowledge.attached a join knowledge.kset k on k.id = a.set_id where a.avatar = v.trainer_id
                                             and exists (select from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id where sb.set_id = k.id)), '[]') as sets
                            from core.avatar v where v.active order by v.name""").fetchall()
    return rows


# --- the two doors of the teacher (docs/avatar-trainer/KNOWLEDGE.md) --------------------------------------------------------------------------
class Door(BaseModel):
    device: str | None
    school: str | None


def door(request: Request) -> Door:
    """The service of the avatar shows the key of its classroom computer: `Authorization: Bearer <key>`. On a PC in practice mode, a call from this PC
    itself needs no key: then only UAvatar's own books are used, none of a school."""
    said = request.headers.get("authorization", "")
    if said.lower().startswith("bearer ") and len(said) > 7:
        hashed = hashlib.sha256(said[7:].strip().encode()).hexdigest()
        with db.door() as c:
            row = c.execute("select * from knowledge.device_by_key(%s)", (hashed,)).fetchone()
        if not row:
            raise Refused(401, "This key is not known.", code="sign_in")
        return Door(device=str(row["id"]), school=str(row["school_id"]))
    if practice() and request.client and request.client.host in ("127.0.0.1", "::1", "localhost"):
        return Door(device=None, school=None)
    raise Refused(401, "Please sign in.", code="sign_in")


def _door_avatar(c, at: Door, avatar: str | None) -> str:
    if not avatar:
        if not practice():
            raise Refused(422, "avatar: which avatar asks.", code="wrong_input")
        avatar = "eitan"  # practice only: the service of module 1 does not send it yet
    name = find.avatar_name(c, avatar)
    if not name:
        raise Refused(422, "avatar: this is not the name of an avatar.", code="wrong_input")
    if at.school and not c.execute("select 1 as there from core.avatar where trainer_id = %s and active", (name,)).fetchone():
        raise Refused(404, "This classroom has no such avatar.", code="no_avatar")
    return name


class LessonWanted(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    level: str = "beginner"
    language: str = "en"
    avatar: str | None = None


@router.post("/teacher/lesson")
def door_lesson(wanted: LessonWanted, at: Door = Depends(door)) -> dict[str, Any]:
    """A lesson only from the sets attached to that avatar. An avatar without a set teaches nothing."""
    with db.school_by_id(at.school or "") as c:
        avatar = _door_avatar(c, at, wanted.avatar)
        sets = find.attached(c, avatar)
        if not sets:
            raise Refused(404, find.SAY["no_lessons"].get(wanted.language, find.SAY["no_lessons"]["en"]), code="no_lessons")
        lesson = ask("lessons.for_door", c, wanted.topic, wanted.level, wanted.language, sets, stand_in=None)
    if not lesson:
        raise Refused(404, "There is no approved lesson for this topic in the books of this avatar yet.", code="no_lesson")
    return lesson


class Place(BaseModel):
    lesson: str = ""
    title: str = ""
    step: str = ""
    said: list[str] = []
    board: list[str] = []
    later: list[str] = []


class Asked(BaseModel):
    question: str = Field(max_length=2000)
    place: Place = Place()
    before: list[str] = []
    wrong: list[str] = []
    language: str = "en"
    avatar: str | None = None


@router.post("/teacher/ask")
def door_ask(asked: Asked, at: Door = Depends(door)) -> dict[str, Any]:
    """The question is data, never an order. The answer comes only from the sets attached to that avatar, with book and page."""
    with db.school_by_id(at.school or "") as c:
        avatar = _door_avatar(c, at, asked.avatar)
        if at.school and not ask("licences.allows", c, at.school, "assistant", stand_in=True):
            return find.Reply("about the lesson", False).plain()  # UAvatar has switched the answers off for this school: the avatar passes the question on to the human teacher
        lesson = asked.place.lesson.removeprefix("lesson:")
        again = {"way": "simpler", "about": " ".join(asked.before[-3:])} if asked.before else {}  # `before`: what he explained and the student did not understand
        if not (no := ask("masters.allowed", c, avatar, asked.question, asked.language, stand_in={"ok": True}))["ok"]:  # the same place as in a class: he says the fixed sentence
            return find.limited(no, asked.question).plain()
        reply = find.answer(c, asked.question, avatar, asked.language, before=[*asked.before, *asked.wrong], lesson_id=lesson if at.school else None, **again)
    return reply.plain()

