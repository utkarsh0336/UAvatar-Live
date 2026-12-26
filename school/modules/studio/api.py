"""The studio: every adult who can sign in makes avatars from pictures, and sees only his own (the owner's decision of 27 December 2026, CONTRACTS.md section 5).

The pages talk only to these calls. Each call asks who it is, finds the avatar among the own ones of this person, and only then passes on to module 1 (trainer.py).
What an avatar knows is not decided here: only UAvatar's knowledge admin attaches lessons (module 4). The studio only shows what is attached.
A training on a rented GPU costs money: it waits as a request for the yes of UAvatar's admin. In practice mode the whole way runs at once, for free.
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from school import db, events, rights
from school.limits import takes_files
from school.offers import ask
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import practice

from . import trainer

CONSENT_MB = 25  # the signed form: module 1 takes 25 MB at most
PHOTOS_MB = 300  # pictures in one call, all together (module 1: 25 MB for one photo); the pages say it before sending

router = APIRouter()

PLACES = ["head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back"]  # the eight that help most, as module 1
FILES = re.compile(r"^(photos|pictures|voices|poses|clips|expressions|face|lesson|voice|look)/[\w./-]+$")  # never consent/: the signed form never leaves module 1
MOST_PHOTOS = 27


def maker():
    """Every adult who can sign in (rights.may_make_avatar). A person of UAvatar itself belongs to no school: his avatars are made in module 1's own pages for now."""

    def allowed(me: Person = Depends(signed_in)) -> Person:
        if not rights.may_make_avatar(me):
            raise Refused(403, "You do not have the right for this.", "Only adults make avatars.", code="no_right")
        if not me.school_id:
            raise Refused(409, "Avatars of UAvatar's own people are made in the pages of module 1 for now.", code="no_school")
        return me

    return Depends(allowed)


# --- what goes out ---
class Check(BaseModel):
    name: str
    ok: bool | None
    say: str = ""


class Photo(BaseModel):
    id: str
    place: str
    file: str
    problem: str
    checks: list[Check]


class Made(BaseModel):
    """A picture, pose, clip or sound that module 1 made. practice: a stand-in, and the page says so."""
    id: str
    name: str
    file: str
    preview: str = ""
    practice: bool


class Voice(Made):
    about: str
    says: str


class Part(BaseModel):
    id: str
    word: str
    state: str


class Lessons(BaseModel):
    """A set of books that the knowledge admin attached (module 4)."""
    name: str
    subject: str = ""
    grade: int | None = None
    language: str = ""
    version: str = ""


class Request(BaseModel):
    id: UUID
    place: str
    state: Literal["waiting", "yes", "no", "withdrawn"]
    asked_at: datetime
    answer: str


class Mine(BaseModel):
    id: UUID
    name: str
    language: Literal["en", "he", "ar"]
    speed: float
    person: Literal["ai", "real"]
    state: str
    percent: int
    face: str
    practice: bool
    created_at: datetime
    waiting: bool


class Shelf(BaseModel):
    avatars: list[Mine]
    trainer: bool
    """False: module 1 does not answer; the states are those of the last time."""
    practice: bool


class Detail(Mine):
    avatar_id: UUID
    look: str
    voice_words: str
    voice: str
    """The chosen voice. "": not chosen yet."""
    first_yes: bool
    consent_at: datetime | None
    rented: bool
    seconds_left: float | None
    working: list[str]
    problem: str
    photos: list[Photo]
    pictures: list[Made]
    voices: list[Voice]
    poses: list[Made]
    clips: list[Made]
    expressions: list[Made]
    sound: str
    """The chosen voice speaking, to hear it."""
    parts: list[Part]
    lessons: list[Lessons]
    request: Request | None
    stand_in: bool
    """Module 1 is only the stand-in of the tests."""


class Upload(BaseModel):
    file: str
    ok: bool
    problem: str


# --- what comes in ---
class Change(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=20)
    language: Literal["en", "he", "ar"] | None = None
    speed: float | None = Field(None, ge=0.7, le=1.3)
    voice_words: str | None = Field(None, max_length=80)


class Gone(BaseModel):
    name: str = Field(max_length=40)
    """Typed by the maker: then everything of it goes, in the school and in module 1."""
    why: Literal["delete", "consent_withdrawn"] = "delete"


class Choose(BaseModel):
    voice: str = Field(min_length=1, max_length=40)


class Again(BaseModel):
    part: Literal["look", "movements", "expressions", "voice", "writing", "questions"]


class Ask(BaseModel):
    place: Literal["amd", "modal", "runpod"]


class Answer(BaseModel):
    yes: bool
    say: str = Field("", max_length=300)


class Queued(BaseModel):
    id: UUID
    school: str
    avatar: str
    person: str
    place: str
    asked_at: datetime


# --- helpers ---
def _row(c: psycopg.Connection, me: Person, id: UUID) -> dict:
    """Only the own avatars. What belongs to another person is answered like what does not exist."""
    row = c.execute("select * from studio.avatar where id = %s and maker_id = %s", (id, me.id)).fetchone()
    if not row:
        raise Refused(404, "There is no such avatar.", code="no_avatar")
    return row


def _made(items: list[dict], *, done: bool = True) -> list[Made]:
    return [Made(id=r["id"], name=r.get("name", r["id"]), file=r["file"], preview=r.get("preview", ""), practice=r.get("practice", False)) for r in items if r.get("file") and (not done or r.get("state", "done") == "done")]


def _one_of_each(clips: list[dict]) -> list[dict]:
    """The first finished clip of each group of movements, named by its group: waiting, listening, talking with the hands, writing ..."""
    seen: dict[str, dict] = {}
    for clip in clips:
        if clip.get("file") and clip.get("state", "done") == "done":
            seen.setdefault(clip.get("group") or clip["id"], clip | {"name": clip.get("group") or clip.get("name", clip["id"])})
    return list(seen.values())


def _sync(c: psycopg.Connection, row: dict, a: dict | None) -> None:
    if a and (a["state"], a.get("percent", 0)) != (row["state"], row["percent"]):
        c.execute("update studio.avatar set state = %s, percent = %s where id = %s", (a["state"], a.get("percent", 0), row["id"]))
        row["state"], row["percent"] = a["state"], a.get("percent", 0)


def _mine(row: dict, a: dict | None, waiting: bool) -> Mine:
    return Mine(id=row["id"], name=row["name"], language=row["language"], speed=float(row["speed"]), person=row["person"], state=row["state"] if a else row["state"], percent=row["percent"],
                face=(a or {}).get("face", ""), practice=practice() or (a or {}).get("practice", True), created_at=row["created_at"], waiting=waiting)


def _detail(c: psycopg.Connection, row: dict, a: dict, t: trainer.Trainer) -> Detail:
    _sync(c, row, a)
    request = c.execute("select id, place, state, asked_at, answer from studio.request where studio_id = %s order by asked_at desc limit 1", (row["id"],)).fetchone()
    lessons = ask("knowledge.sets", c, str(row["avatar_id"]), stand_in=[])
    voice = next((v for v in a.get("voices", []) if v["id"] == a.get("voice")), None)
    progress = a.get("progress") or {}
    return Detail(
        **_mine(row, a, bool(request and request["state"] == "waiting")).model_dump(), avatar_id=row["avatar_id"], look=a.get("look", "man"), voice_words=a.get("voice_words", ""),
        voice=a.get("voice", ""), first_yes=bool((a.get("yes") or {}).get("first")), consent_at=row["consent_at"], rented=row["rented"],
        seconds_left=progress.get("seconds_left"), working=progress.get("now", []), problem=((a.get("problem") or {}).get("say", "")),
        photos=[Photo(id=p["id"], place=p.get("place", ""), file=p["file"], problem=p.get("problem", ""), checks=[Check(name=k["name"], ok=k.get("ok"), say=k.get("say", "")) for k in p.get("checks", [])]) for p in a.get("photos", [])],
        pictures=_made(a.get("pictures", [])), poses=_made(a.get("poses", [])), clips=_made(_one_of_each(a.get("movements", []))), expressions=_made(a.get("expressions", []))[:16],
        voices=[Voice(id=v["id"], name=v.get("name", v["id"]), about=v.get("about", ""), says=v.get("says", ""), file=v["file"], practice=v.get("practice", False)) for v in a.get("voices", []) if v.get("file") and v.get("state") == "done"],
        sound=(voice or {}).get("file", ""), parts=[Part(id=p["id"], word=p.get("word", ""), state=p.get("state", "")) for p in a.get("parts", []) if p.get("at") == "second"],
        lessons=[Lessons(**s) for s in lessons], request=Request(**request) if request else None, stand_in=t.practice)


def _show(me: Person, id: UUID, t: trainer.Trainer | None = None) -> Detail:
    t = t or trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    a = t.avatar(row["trainer_id"])
    with db.school(me) as c:
        return _detail(c, _row(c, me, id), a, t)


def _run(me: Person, id: UUID, what: str, body: dict) -> Detail:
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    t.run(row["trainer_id"], what, body)
    return _show(me, id, t)


# --- the calls ---
@router.get("/avatars")
def avatars(me: Person = maker()) -> Shelf:
    """My own avatars, newest first."""
    t = trainer.door()
    try:
        there, online = {a["id"]: a for a in t.avatars()}, True
    except Refused:
        there, online = {}, False
    with db.school(me) as c:
        rows = c.execute("""select a.*, exists (select from studio.request r where r.studio_id = a.id and r.state = 'waiting') as waiting
                            from studio.avatar a where a.maker_id = %s order by a.created_at desc""", (me.id,)).fetchall()
        for row in rows:
            _sync(c, row, there.get(row["trainer_id"]))
        return Shelf(avatars=[_mine(row, there.get(row["trainer_id"]), row["waiting"]) for row in rows], trainer=online, practice=practice() or t.practice)


@router.post("/avatars", status_code=201)
@takes_files(megabytes=CONSENT_MB)
def create(name: Annotated[str, Form(min_length=1, max_length=20)], language: Annotated[Literal["en", "he", "ar"], Form()], person: Annotated[Literal["ai", "real"], Form()],
           adult: Annotated[bool, Form(description="The person in the pictures is an adult. Never pictures of a child.")],
           look: Annotated[Literal["man", "woman"], Form()] = "man", voice_words: Annotated[str, Form(max_length=80)] = "",
           speed: Annotated[float, Form(ge=0.7, le=1.3)] = 1.0, rented: Annotated[bool, Form()] = False, consent: Annotated[UploadFile | None, File()] = None,
           me: Person = maker()) -> Detail:
    """A new avatar: a draft. A real person needs the signed consent form before any picture."""
    if not adult:
        raise Refused(422, "Only pictures of an adult may be used, never pictures of a child.", code="not_adult")
    if person == "real" and not (consent and consent.filename):
        raise Refused(422, "Pictures of a real person need the signed consent form.", "Add the form, signed by this person.", code="no_consent")
    if not name.strip():
        raise Refused(422, "Please enter a name.", code="no_name")
    t = trainer.door()
    made = t.create(name.strip(), person, look, voice_words.strip(), rented and person == "real", (consent.filename, consent.file, consent.content_type or "application/pdf") if person == "real" and consent else None)
    try:
        with db.school(me) as c:
            core = c.execute("insert into core.avatar (school_id, name, trainer_id, languages, active) values (%s, %s, %s, %s, false) returning id",
                             (me.school_id, made["name"], made["id"], [language])).fetchone()["id"]
            row = c.execute("""insert into studio.avatar (school_id, avatar_id, maker_id, trainer_id, name, language, speed, person, adult, consent_at, rented)
                               values (%s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s) returning id""",
                            (me.school_id, core, me.id, made["id"], made["name"], language, speed, person, made["consent"]["at"] if made.get("consent") else None, rented and person == "real")).fetchone()
            events.audit(c, me, "avatar.made", str(row["id"]), person=person)
            if person == "real":
                events.audit(c, me, "consent.given", str(row["id"]), rented=rented)
    except Exception:
        t.delete(made["id"], made["name"])  # nothing of it stays behind in module 1
        raise
    return _show(me, row["id"], t)


@router.get("/avatars/{id}")
def avatar(id: UUID, me: Person = maker()) -> Detail:
    return _show(me, id)


@router.patch("/avatars/{id}")
def change(id: UUID, new: Change, me: Person = maker()) -> Detail:
    """Name, language, speed and the words about the voice: the person corrects what was stored (PDF 9.3)."""
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    there = {k: v.strip() for k, v in (("name", new.name), ("voice_words", new.voice_words)) if v is not None}
    if there.get("name") == "":
        raise Refused(422, "Please enter a name.", code="no_name")
    if there:
        t.change(row["trainer_id"], **there)
    with db.school(me) as c:
        row = _row(c, me, id)
        name, language, speed = there.get("name", row["name"]), new.language or row["language"], new.speed if new.speed is not None else float(row["speed"])
        c.execute("update studio.avatar set name = %s, language = %s, speed = %s where id = %s", (name, language, speed, id))
        c.execute("update core.avatar set name = %s, languages = %s where id = %s", (name, [language], row["avatar_id"]))
    return _show(me, id, t)


@router.delete("/avatars/{id}", status_code=204)
def delete(id: UUID, gone: Gone, me: Person = maker()) -> None:
    """Everything of it goes: in module 1 the photos, the signed form, every picture, voice and clip; here its rows. With the name typed by the maker."""
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    if gone.name.strip() != row["name"]:
        raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.", code="wrong_name")
    try:
        t.delete(row["trainer_id"], t.avatar(row["trainer_id"])["name"])
    except Refused as e:
        if e.status != 404:  # 404: module 1 has nothing of it any more
            raise
    with db.school(me) as c:
        _row(c, me, id)
        c.execute("delete from studio.avatar where id = %s", (id,))
        try:
            with c.transaction():
                c.execute("delete from core.avatar where id = %s", (row["avatar_id"],))
        except psycopg.errors.ForeignKeyViolation:  # another module still points to it: it stays, without a name, and can never be used
            c.execute("update core.avatar set active = false, name = '-' where id = %s", (row["avatar_id"],))
        events.audit(c, me, "consent.withdrawn" if gone.why == "consent_withdrawn" else "avatar.deleted", str(id), person=row["person"])


@router.post("/avatars/{id}/photos")
@takes_files(megabytes=PHOTOS_MB)
def photos(id: UUID, files: Annotated[list[UploadFile], File()], me: Person = maker()) -> list[Upload]:
    """One or more photos. Module 1 checks each one: sharp, one person, enough light, which side. It removes place, time and camera from the file."""
    if not 1 <= len(files) <= MOST_PHOTOS:
        raise Refused(413, f"Please send 1 to {MOST_PHOTOS} photos at once.", code="too_many_pictures")
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    came = t.photos(row["trainer_id"], [(f.filename or "photo.jpg", f.file, f.content_type or "image/jpeg") for f in files])
    return [Upload(file=u["file"], ok=bool(u.get("photo")) and not (u["photo"] or {}).get("problem"), problem=u.get("problem") or (u.get("photo") or {}).get("problem", "")) for u in came]


@router.post("/avatars/{id}/practice-photos")
def practice_photos(id: UUID, me: Person = maker()) -> list[Upload]:
    """Practice only: the eight photos of module 1's sample avatar Eitan, an adult made by AI. So the whole way can be tried without photos of a real person."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    sample = next((a for a in t.avatars() if a.get("example")), None)
    if not sample:
        raise Refused(409, "Module 1 has no sample avatar on this PC.", code="no_sample")
    chosen = {p["place"]: p for p in t.avatar(sample["id"])["photos"] if p.get("place") in PLACES}
    files = []
    for place, p in chosen.items():
        _, _, pieces = t.file(sample["id"], p["file"])
        files.append((f"{place}.png", io.BytesIO(b"".join(pieces)), "image/png"))
    if not files:
        raise Refused(409, "Module 1 has no sample photos on this PC.", code="no_sample")
    came = t.photos(row["trainer_id"], files)
    return [Upload(file=u["file"], ok=bool(u.get("photo")) and not (u["photo"] or {}).get("problem"), problem=u.get("problem") or (u.get("photo") or {}).get("problem", "")) for u in came]


@router.delete("/avatars/{id}/photos/{photo}")
def delete_photo(id: UUID, photo: Annotated[str, Field(pattern=r"^[\w-]{1,40}$")], me: Person = maker()) -> Detail:
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    t.delete_photo(row["trainer_id"], photo)
    return _show(me, id, t)


@router.post("/avatars/{id}/check")
def check(id: UUID, me: Person = maker()) -> Detail:
    """Practice: module 1 makes the missing pictures and four voices at once, as stand-ins. Nothing is rented or charged."""
    return _run(me, id, "check", {"place": "practice"})


@router.post("/avatars/{id}/voice")
def choose_voice(id: UUID, chosen: Choose, me: Person = maker()) -> Detail:
    """The maker has looked at the pictures and listened to the four voices: his first yes, with the voice he chose."""
    return _run(me, id, "approve", {"which": "first", "voice": chosen.voice})


@router.post("/avatars/{id}/train")
def train(id: UUID, me: Person = maker()) -> Detail:
    """Practice: the whole training at once with stand-ins, for free. A real training on a rented GPU is a request (below)."""
    return _run(me, id, "train", {"place": "practice", "gpus": 1})


@router.post("/avatars/{id}/again")
def again(id: UUID, part: Again, me: Person = maker()) -> Detail:
    """One part is not good: it is made again."""
    return _run(me, id, "verdict", {"part": part.part, "word": "again", "wrong": "", "start": True})


@router.post("/avatars/{id}/finish")
def finish(id: UUID, me: Person = maker()) -> Detail:
    """The maker has looked and listened: every part is good, and the avatar is ready."""
    t = trainer.door()
    with db.school(me) as c:
        row = _row(c, me, id)
    a = t.avatar(row["trainer_id"])
    if a["state"] != "second_yes":
        raise Refused(409, "First the training has to be finished.", code="not_trained")
    for part in a["parts"]:
        if part["at"] == "second" and part.get("word") != "good":
            t.run(row["trainer_id"], "verdict", {"part": part["id"], "word": "good", "wrong": "", "start": False})
    t.run(row["trainer_id"], "approve", {"which": "second"})
    return _show(me, id, t)


@router.post("/avatars/{id}/stop")
def stop(id: UUID, me: Person = maker()) -> Detail:
    return _run(me, id, "stop", {})


@router.post("/avatars/{id}/go-on")
def go_on(id: UUID, me: Person = maker()) -> Detail:
    return _run(me, id, "go-on", {})


@router.post("/avatars/{id}/request")
def request(id: UUID, wanted: Ask, me: Person = maker()) -> Detail:
    """A real training on a rented GPU. It costs money, so it waits for the yes of UAvatar's admin. Nothing is rented or charged before."""
    with db.school(me) as c:
        row = _row(c, me, id)
        if c.execute("select id from studio.request where studio_id = %s and state = 'waiting'", (id,)).fetchone():
            raise Refused(409, "A request for this avatar is waiting already.", code="request_waiting")
        if row["person"] == "real" and not row["rented"]:
            raise Refused(409, "The signed form does not allow rented machines to get the photos.", code="not_rented")
        c.execute("insert into studio.request (school_id, studio_id, asked_by, place) values (%s, %s, %s, %s)", (me.school_id, id, me.id, wanted.place))
        events.audit(c, me, "training.asked", str(id), place=wanted.place)
    return _show(me, id)


@router.delete("/avatars/{id}/request")
def withdraw(id: UUID, me: Person = maker()) -> Detail:
    with db.school(me) as c:
        _row(c, me, id)
        if not c.execute("update studio.request set state = 'withdrawn', answered_at = now() where studio_id = %s and state = 'waiting'", (id,)).rowcount:
            raise Refused(404, "No request is waiting.", code="no_request")
    return _show(me, id)


@router.get("/avatars/{id}/files/{path:path}", response_class=StreamingResponse)
def file(id: UUID, path: str, me: Person = maker(), range: Annotated[str, Header()] = "") -> StreamingResponse:
    """A picture, sound or clip of the own avatar, with ranges for a video. Never the signed form."""
    if not FILES.match(path) or ".." in path:
        raise Refused(404, "This file does not exist.", code="no_file")
    with db.school(me) as c:
        row = _row(c, me, id)
    status, headers, pieces = trainer.door().file(row["trainer_id"], path, range)
    return StreamingResponse(pieces, status_code=status, headers={k: v for k, v in headers.items() if k.lower() != "content-type"} | {"Cache-Control": "private, no-store"},
                             media_type=headers.get("content-type", "application/octet-stream"))


# --- UAvatar's admin: the requests for a rented GPU ---
def _schools() -> list[dict]:
    with db.platform() as c:
        return c.execute("select id, name from core.school order by name").fetchall()


@router.get("/queue")
def queue(me: Person = need("platform_admin")) -> list[Queued]:
    """What waits for a yes, from all schools. Only the name of the avatar and of its maker, nothing else of the school."""
    found = []
    for school in _schools():
        with db.school_by_id(school["id"]) as c:
            found += [Queued(**r, school=school["name"]) for r in c.execute("""select r.id, a.name as avatar, p.shown_name as person, r.place, r.asked_at from studio.request r
                join studio.avatar a on a.id = r.studio_id join core.person p on p.id = r.asked_by where r.state = 'waiting' order by r.asked_at""").fetchall()]
    return found


@router.post("/queue/{id}")
def answer(id: UUID, said: Answer, me: Person = need("platform_admin")) -> Queued:
    """The admin's yes or no. A yes is noted; the run itself starts with the rented places of module 1 (its prompts 13 and 14), never from here without its limit."""
    for school in _schools():
        with db.school_by_id(school["id"]) as c:
            row = c.execute("""select r.id, a.name as avatar, p.shown_name as person, r.place, r.asked_at, r.school_id from studio.request r join studio.avatar a on a.id = r.studio_id
                               join core.person p on p.id = r.asked_by where r.id = %s and r.state = 'waiting'""", (id,)).fetchone()
            if row:
                c.execute("update studio.request set state = %s, answer = %s, answered_at = now() where id = %s", ("yes" if said.yes else "no", said.say.strip(), id))
                c.execute("insert into core.audit (school_id, person_id, what, target, detail, n, before_hash, hash) values (%s, %s, 'training.answered', %s, jsonb_build_object('yes', %s::boolean), 0, '', '')",
                          (row["school_id"], me.id, str(id), said.yes))
                return Queued(**{k: v for k, v in row.items() if k != "school_id"}, school=school["name"])
    raise Refused(404, "No such request is waiting.", code="no_request")

