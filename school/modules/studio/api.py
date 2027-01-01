"""The studio: a teacher and UAvatar's own people (UMaster) make avatars from pictures, each sees only the own ones (the owner's decision of 31 December 2026, CONTRACTS.md section 5).

The pages talk only to these calls. Each call asks who it is, finds the avatar among the own ones of this person, and only then passes on to module 1 (trainer.py).
What an avatar knows is not decided here: only UAvatar's knowledge admin attaches lessons (module 4). The studio only shows what is attached.
A training on a rented GPU costs money: it waits as a request for the yes of UAvatar's admin, who types a limit in rupees with it. That yes starts the run (runs.py). In practice
mode the whole way runs at once, for free.
"""
from __future__ import annotations

import io
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from school import db, events, rights
from school.languages import Language
from school.limits import takes_files
from school.offers import ask
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import practice

from . import files as kept, runs, show, trainer, words

FILM_MB = 200  # a film of one movement, at most 8 seconds (module 1: the same)
CONSENT_MB = 25  # the door: the signed form, 25 MiB; the call itself takes kept.MOST_BYTES (25,000,000 bytes, as module 1)
PHOTOS_MB = 300  # pictures in one call, all together (module 1: 25 MB for one photo); the pages say it before sending

router = APIRouter(lifespan=show.start)

PLACES_ALL = ("head_front", "head_neutral", "head_speaking", "head_listening", "head_looking_up", "head_45_left", "head_45_right", "head_90_left", "head_90_right",
              "head_135_left", "head_135_right", "head_back", "body_front", "body_45_left", "body_45_right", "body_90_left", "body_90_right", "body_135_left",
              "body_135_right", "body_back", "board_explaining", "board_writing", "board_looking_back", "board_pointing", "board_listening", "board_closeup",
              "hand_with_stylus")  # the 27 pictures of module 1 (trainer/names.py)
PLACES = ["head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back"]  # the eight that help most, as module 1
FILES = re.compile(r"^(photos|pictures|voices|poses|clips|expressions|face|lesson|voice|look)/[\w./-]+$")  # never consent/: the signed form never leaves module 1
MOST_PHOTOS = 27


def maker():
    """A teacher or a person of UAvatar itself (rights.may_make_avatar): nobody else, and never a student."""

    def allowed(me: Person = Depends(signed_in)) -> Person:
        if not rights.may_make_avatar(me):
            raise Refused(403, "You do not have the right for this.", "Only UAvatar and teachers make avatars.", code="no_right")
        return me

    return Depends(allowed)


# --- what goes out ---
class Check(BaseModel):
    name: str
    ok: bool | None
    say: str = ""


class Stopped(BaseModel):
    code: str
    done: int | None = None
    of: int | None = None


class Photo(BaseModel):
    id: str
    place: str
    file: str
    problem: str
    code: str = ""  # what is wrong, for the pages: problem.<code> in the language of the person; problem is module 1's English sentence
    n: int | None = None  # the number in it: pixels, people, hands
    checked: bool = False  # did the checks that make a photo good really run (size, light, one person, sharp)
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
    model_config = ConfigDict(extra="ignore")
    name: str
    subject: str | None = ""
    grade: int | None = None
    language: str | None = ""
    version: int | str | None = None


class Request(BaseModel):
    id: UUID
    place: str
    state: Literal["waiting", "yes", "no", "withdrawn"]
    asked_at: datetime
    answer: str
    open: bool = False
    """UAvatar said yes and gave a limit, and the avatar is not finished yet: what is made now is the real training."""
    used_up: bool = False
    """Nothing is left of that limit."""


class Mine(BaseModel):
    id: UUID
    name: str
    language: Language
    speed: float
    person: Literal["ai", "real"]
    state: str
    percent: int
    face: str
    practice: bool
    created_at: datetime
    waiting: bool
    look: str = ""
    """man or woman. "": module 1 does not answer, and only it knows."""


class Shelf(BaseModel):
    avatars: list[Mine]
    trainer: bool
    """False: module 1 does not answer; the states are those of the last time."""
    practice: bool


class Detail(Mine):
    trainer: bool
    """False: module 1 does not answer. Then this holds what the school itself knows: the name, the language, the speed, the state of the last time, the lessons, the request."""
    avatar_id: UUID | None
    """Its row in core.avatar. None: an avatar of UAvatar itself, which is in no school."""
    in_use: bool = False
    """Can a class or a lesson choose it (core.avatar.active)? A new one cannot until its maker lets the school use it."""
    may_use: bool = False
    """May its maker let the school use it: it is finished, in a school, and no stand-in where the school really works."""
    known_as: str = ""
    """Only for an avatar of UAvatar itself: its name in module 1, by which UMaster attaches lessons to it (module 4)."""
    voice_words: str
    clothes: str = ""
    """What this avatar wears instead of the clothes in its pictures, for example "shirt navy". "": the clothes in the pictures."""
    voice: str
    """The chosen voice. "": not chosen yet."""
    first_yes: bool
    consent_at: datetime | None
    rented: bool
    seconds_left: float | None
    working: list[str]
    problem: str
    stopped: Stopped | None = None
    """Why module 1 stopped, as a code and its numbers: the pages say it in the person's language, never module 1's sentence."""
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
    taken: bool = False  # stored, perhaps with a problem: then it is red in the list of photos, not "not taken"
    problem: str
    n: int | None = None
    code: str = ""  # the studio's own refusals: too_large, too_many_pixels; the pages say them in the language of the person


class ToJudge(BaseModel):
    """One thing that module 1 made, for the page on which the maker looks at all of them side by side."""
    item: str
    """Its name in module 1, for example movements/wait_1."""
    kind: Literal["pictures", "poses", "movements", "expressions"]
    id: str
    name: str
    group: str = ""
    file: str
    preview: str = ""
    practice: bool
    word: Literal["", "good", "again"]
    wrong: str = ""
    tries: int = 0
    doubt: bool = False
    """A check of the program could not be made or failed: look twice."""
    mine: bool = False
    """The maker's own photo: it is never made again."""


class Judged(BaseModel):
    rows: list[ToJudge]
    missing: int
    """So many of them are not there yet."""
    marked: int
    """So many are marked to be made again."""
    can_start: bool
    """What is marked can be made again now."""
    trainer: bool = True
    """False: module 1 does not answer, so nothing can be shown or judged now."""


# --- what comes in ---
class Word(BaseModel):
    item: str = Field(pattern=r"^(pictures|poses|movements|expressions)/[\w-]{1,40}$")
    word: Literal["", "good", "again"]
    wrong: str = Field("", max_length=200)
    """What is wrong with it, in the maker's words."""


class Change(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=20)
    language: Language | None = None
    speed: float | None = Field(None, ge=0.7, le=1.3)
    voice_words: str | None = Field(None, max_length=80)


class Gone(BaseModel):
    name: str = Field(max_length=40)
    """Typed by the maker: then everything of it goes, in the school and in module 1."""
    why: Literal["delete", "consent_withdrawn"] = "delete"


Clothes = Literal["", "shirt blue", "shirt navy", "shirt grey", "shirt red", "jacket blue", "jacket navy", "jacket grey", "jacket red", "sweater blue", "sweater navy", "sweater grey", "sweater red"]
"""As module 1 knows them (trainer/data/picture_texts.json): no green, because the wall behind him is green, and no white, because the stylus is white."""


class Dressed(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    clothes: Clothes = Field(min_length=1)


class InClass(BaseModel):
    on: bool


class Choose(BaseModel):
    voice: str = Field(min_length=1, max_length=40)


class Again(BaseModel):
    part: Literal["look", "movements", "expressions", "voice", "writing", "questions"]


class Ask(BaseModel):
    place: Literal["amd", "modal", "runpod"] = "modal"


class Answer(BaseModel):
    yes: bool
    limit_inr: int | None = Field(None, ge=1, le=1_000_000)
    """For a yes: the most that this avatar may cost, all its runs together. Typed by the admin, never filled in by the program."""
    place: Literal["practice", "modal"] | None = None
    """Where it is made. practice: the same way tried for free. None: as it was asked for."""
    checked: bool = False
    """For a yes: the admin looked at every picture and the form: an adult on every picture, never a child; the form fits the person (or the person is truly made by AI)."""
    say: str = Field("", max_length=300)
    movements: Literal["class", "all"] = "class"
    """class: only what a class with the one fixed camera needs; the avatar is ready with it, and the others can follow with a later yes. all: every movement and every face."""


class GoOn(BaseModel):
    without: bool = False


class Seen(BaseModel):
    id: str
    place: str
    file: str


class Where(BaseModel):
    """A place, as the admin sees it before the yes."""
    id: str
    ready: bool
    code: str = ""
    """Why it cannot be chosen: problem.<code>."""
    inr: int | None = None
    """Everything that is open costs about so much, and takes so many seconds. An estimate; None: not known."""
    seconds: int | None = None
    class_inr: int | None = None
    """The same with only the movements that a class needs."""
    class_seconds: int | None = None


class Queued(BaseModel):
    id: UUID
    school: str
    avatar: str
    person: str
    """The maker, who asked."""
    place: str
    asked_at: datetime
    who: Literal["ai", "real"] = "ai"
    """What the maker declared: a person made by AI, or a real person with the signed form. Always also: an adult."""
    consent_at: datetime | None = None
    rented: bool = False
    form: bool = False
    photos: list[Seen] = []
    trainer: bool = True
    """False: module 1 does not answer, so the pictures cannot be looked at now, and nothing can be answered."""
    places: list[Where] = []
    began: bool = True
    """Only in the answer to a yes. False: nothing works yet, because the maker has to look at the pictures and choose the voice first."""


class Run(BaseModel):
    """An avatar that UAvatar said yes to, until it is finished: for UAvatar's admin, who sees how far it is and what it cost."""
    id: UUID
    school: str
    avatar: str
    person: str
    place: str
    limit_inr: int
    used_inr: int
    began_at: datetime
    state: str
    percent: int
    seconds_left: float | None
    stopped: Stopped | None
    works: bool
    """Something is being made at this moment."""
    trainer: bool
    gone: bool = False
    """Module 1 has nothing of this avatar any more: the approval can only be ended."""


class More(BaseModel):
    limit_inr: int | None = Field(None, ge=1, le=1_000_000)
    """A new limit for the whole avatar, typed by the admin. None: as before."""


class Everyone(BaseModel):
    id: UUID
    school: str
    avatar: str
    maker: str
    who: Literal["ai", "real"]
    state: str
    made_at: datetime


class Erase(BaseModel):
    name: str = Field(max_length=40)
    """Typed by UAvatar's admin, as the maker types it."""
    why: Literal["consent_withdrawn", "delete"] = "consent_withdrawn"
    say: str = Field("", max_length=300)


# --- helpers ---
def _open(me: Person):
    """A teacher's avatars lie in the school (studio.avatar), those of UAvatar's own people beside all schools (studio.ours): the same columns behind two walls."""
    return db.school(me) if me.school_id else db.platform()


def _tables(school_id: object) -> tuple[str, str]:
    return ("studio.avatar", "studio.request") if school_id else ("studio.ours", "studio.ours_request")


def _row(c: psycopg.Connection, me: Person, id: UUID) -> dict:
    """Only the own avatars. What belongs to another person is answered like what does not exist."""
    row = c.execute(f"select * from {_tables(me.school_id)[0]} where id = %s and maker_id = %s", (id, me.id)).fetchone()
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
        c.execute(f"update {_tables(row.get('school_id'))[0]} set state = %s, percent = %s where id = %s", (a["state"], a.get("percent", 0), row["id"]))
        row["state"], row["percent"] = a["state"], a.get("percent", 0)


def _mine(row: dict, a: dict | None, waiting: bool) -> Mine:
    return Mine(id=row["id"], name=row["name"], language=row["language"], speed=float(row["speed"]), person=row["person"], state=row["state"] if a else row["state"], percent=row["percent"],
                face=(a or {}).get("face", ""), practice=practice() or (a or {}).get("practice", True), created_at=row["created_at"], waiting=waiting, look=(a or {}).get("look", ""))


def _look(t: trainer.Trainer, trainer_id: str) -> dict | None:
    """What module 1 says about an avatar, or None when it does not run: a page that only opens never gets a 503 for it."""
    try:
        return t.avatar(trainer_id)
    except Refused as no:
        if not trainer.away(no):
            raise
        return None


def _detail(c: psycopg.Connection, row: dict, there: dict | None, t: trainer.Trainer) -> Detail:
    _sync(c, row, there)
    a = there or {}
    request = c.execute(f"select * from {_tables(row.get('school_id'))[1]} where studio_id = %s order by asked_at desc limit 1", (row["id"],)).fetchone()
    if request:
        request["open"] = request["state"] == "yes" and bool(request["limit_inr"]) and not request["ended_at"]
        request["used_up"] = request["open"] and there is not None and runs.left(there, request) < 1
    lessons = []
    core = row.get("avatar_id")  # an avatar of UAvatar itself has no row in core.avatar: its lessons hang on its name in module 1
    for s in ask("knowledge.sets", c, str(core or row["trainer_id"]), stand_in=[]) or []:
        try:
            lessons.append(Lessons(**s))
        except (ValidationError, TypeError):  # a set that this page cannot show is left out; the page itself stays
            continue
    voice = next((v for v in a.get("voices", []) if v["id"] == a.get("voice")), None)
    progress = a.get("progress") or {}
    may_use = bool(core) and a.get("state") == "ready" and (practice() or not a.get("practice"))
    return Detail(
        may_use=may_use,
        **_mine(row, there, bool(request and request["state"] == "waiting")).model_dump(), trainer=there is not None, avatar_id=core,
        in_use=bool(core and (c.execute("select active from core.avatar where id = %s", (core,)).fetchone() or {}).get("active")), known_as="" if core else row["trainer_id"], voice_words=a.get("voice_words", ""), clothes=a.get("clothes", ""),
        voice=a.get("voice", ""), first_yes=bool((a.get("yes") or {}).get("first")), consent_at=row["consent_at"], rented=row["rented"],
        seconds_left=progress.get("seconds_left"), working=progress.get("now", []), problem=((a.get("problem") or {}).get("say", "")),
        stopped=words.stopped((a.get("problem") or {}).get("say", "")), photos=[_photo(p) for p in a.get("photos", [])],
        pictures=_made(a.get("pictures", [])), poses=_made(a.get("poses", [])), clips=_made(_one_of_each(a.get("movements", []))), expressions=_made(a.get("expressions", []))[:16],
        voices=[Voice(id=v["id"], name=v.get("name", v["id"]), about=v.get("about", ""), says=v.get("says", ""), file=v["file"], practice=v.get("practice", False)) for v in a.get("voices", []) if v.get("file") and v.get("state") == "done"],
        sound=(voice or {}).get("file", ""), parts=[Part(id=p["id"], word=p.get("word", ""), state=p.get("state", "")) for p in a.get("parts", []) if p.get("at") == "second"],
        lessons=lessons, request=Request(**{k: request[k] for k in Request.model_fields}) if request else None, stand_in=t.practice)


def _photo(p: dict) -> Photo:
    code, n = words.upload(p.get("problem", ""), p.get("checks", []))
    return Photo(id=p["id"], place=p.get("place", ""), file=p["file"], problem=p.get("problem", ""), code=code, n=n, checked=words.checked(p.get("checks", [])),
                 checks=[Check(name=k["name"], ok=k.get("ok"), say=k.get("say", "")) for k in p.get("checks", [])])


def _came(u: dict) -> Upload:
    """One answer of module 1 for one file: its sentence becomes a code that the pages say in the person's language."""
    photo = u.get("photo") or {}
    code, n = words.upload(u.get("problem") or photo.get("problem", ""), photo.get("checks", []))
    return Upload(file=u["file"], ok=bool(photo) and not photo.get("problem"), taken=bool(photo), problem=u.get("problem") or photo.get("problem", ""), code=code, n=n)


def _show(me: Person, id: UUID, t: trainer.Trainer | None = None) -> Detail:
    t = t or trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    a = _look(t, row["trainer_id"])
    with _open(me) as c:
        return _detail(c, _row(c, me, id), a, t)


def _run(me: Person, id: UUID, what: str, body: dict) -> Detail:
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    t.run(row["trainer_id"], what, body)
    return _show(me, id, t)


def _work(me: Person, id: UUID, what: str, body: dict | None = None) -> Detail:
    """Something that makes: in practice and free, or, while an approval of UAvatar is open, at its place and with what is left of its limit."""
    t = trainer.door()
    with _open(me) as c:
        row, r = _row(c, me, id), _approval(c, me.school_id, id)
        if what == "train" and row.get("avatar_id"):  # while a part of it is made again no class can choose it
            c.execute("update core.avatar set active = false where id = %s and active", (row["avatar_id"],))
    t.run(row["trainer_id"], what, (body or {}) | (runs.where(t.avatar(row["trainer_id"]), r) if r else {"place": "practice"}))
    return _show(me, id, t)


def _approval(c: psycopg.Connection, school_id: object, studio_id: object) -> dict | None:
    return c.execute(f"select * from {_tables(school_id)[1]} where studio_id = %s and {runs.OPEN}", (studio_id,)).fetchone()


def _pictures_free(c: psycopg.Connection, me: Person, id: UUID) -> None:
    """UAvatar's yes counts for the pictures that UAvatar looked at: while it looks, and until the avatar is finished, no other one comes in."""
    if c.execute(f"select 1 from {_tables(me.school_id)[1]} where studio_id = %s and (state = 'waiting' or {runs.OPEN})", (id,)).fetchone():
        raise Refused(409, "These are the pictures that UAvatar looks at for the real training.", "Withdraw the request first. Then you can change them.", code="pictures_asked")


# --- the calls ---
@router.get("/avatars")
def avatars(me: Person = maker()) -> Shelf:
    """My own avatars, newest first."""
    t = trainer.door()
    try:
        there, online = {a["id"]: a for a in t.avatars()}, True
    except Refused:
        there, online = {}, False
    shelf, asked = _tables(me.school_id)
    with _open(me) as c:
        rows = c.execute(f"""select a.*, exists (select from {asked} r where r.studio_id = a.id and r.state = 'waiting') as waiting
                            from {shelf} a where a.maker_id = %s order by a.created_at desc""", (me.id,)).fetchall()
        for row in rows:
            _sync(c, row, there.get(row["trainer_id"]))
        return Shelf(avatars=[_mine(row, there.get(row["trainer_id"]), row["waiting"]) for row in rows], trainer=online, practice=practice() or t.practice)


@router.post("/avatars", status_code=201)
@takes_files(megabytes=CONSENT_MB)
def create(name: Annotated[str, Form(min_length=1, max_length=20)], language: Annotated[Language, Form()], person: Annotated[Literal["ai", "real"], Form()],
           adult: Annotated[bool, Form(description="The person in the pictures is an adult. Never pictures of a child.")],
           look: Annotated[Literal["man", "woman"], Form()] = "man", voice_words: Annotated[str, Form(max_length=80)] = "",
           speed: Annotated[float, Form(ge=0.7, le=1.3)] = 1.0, rented: Annotated[bool, Form()] = False, clothes: Annotated[Clothes, Form()] = "",
           consent: Annotated[UploadFile | None, File()] = None,
           me: Person = maker()) -> Detail:
    """A new avatar: a draft. A real person needs the signed consent form before any picture."""
    if not adult:
        raise Refused(422, "Only pictures of an adult may be used, never pictures of a child.", code="not_adult")
    if person == "real" and not (consent and consent.filename):
        raise Refused(422, "Pictures of a real person need the signed consent form.", "Add the form, signed by this person.", code="no_consent")
    if not name.strip():
        raise Refused(422, "Please enter a name.", code="no_name")
    if person == "real" and clothes:
        raise Refused(422, "The picture of a real person is not changed: the signed form speaks of these pictures.", "Use a picture in the clothes you want.", code="clothes_real")
    form = None
    if person == "real" and consent:
        if kept.size(consent.file) > kept.MOST_BYTES:
            raise Refused(413, "The signed form is too large: 25 MB at most.", code="too_large")
        form = consent.file.read()
        if not kept.a_form(form):
            raise Refused(422, "This is not a signed form: a PDF with at least one page, or a readable picture of the form.", "Add the form, signed by this person.", code="no_form")
    t = trainer.door()
    made = t.create(name.strip(), person, look, voice_words.strip(), rented and person == "real", (consent.filename, io.BytesIO(form), kept.kind(form)) if form else None, clothes)
    return _show(me, _kept(me, t, made, language, speed, person, rented and person == "real", form), t)


def _kept(me: Person, t: trainer.Trainer, made: dict, language: str, speed: float, person: str, rented: bool, form: bytes | None) -> UUID:
    """The rows of a new avatar, here and for its school. If that fails, nothing of it stays behind in module 1."""
    try:
        with _open(me) as c:
            values = {"maker_id": me.id, "trainer_id": made["id"], "name": made["name"], "language": language, "speed": speed, "person": person, "adult": True,
                      "consent_at": made["consent"]["at"] if made.get("consent") else None, "rented": rented}
            if me.school_id:
                core = c.execute("insert into core.avatar (school_id, name, trainer_id, languages, active) values (%s, %s, %s, %s, false) returning id",
                                 (me.school_id, made["name"], made["id"], [language])).fetchone()["id"]
                values |= {"school_id": me.school_id, "avatar_id": core}
            row = c.execute(f"insert into {_tables(me.school_id)[0]} ({', '.join(values)}) values ({', '.join('%s' for _ in values)}) returning id", list(values.values())).fetchone()
            events.audit(c, me, "avatar.made", str(row["id"]), person=person)
            if person == "real":
                events.audit(c, me, "consent.given", str(row["id"]), rented=rented)
            if form:
                kept.keep(row["id"], form)  # UAvatar's admin sees it beside the pictures before a yes for a rented training
    except Exception:
        t.delete(made["id"], made["name"])  # nothing of it stays behind in module 1
        if "row" in locals():
            kept.forget(row["id"])
        raise
    return row["id"]


@router.post("/avatars/{id}/dressed", status_code=201)
def dressed(id: UUID, new: Dressed, me: Person = maker()) -> Detail:
    """The same person, made by AI, in other clothes: a new avatar from the same pictures, with a voice and a yes of its own. The old one stays as it is. Every picture, pose and
    movement shows the clothes, so none of the old ones can be kept. A real person needs a new picture and a new form."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    if row["person"] == "real":
        raise Refused(409, "The picture of a real person is not changed: the signed form speaks of these pictures.", "Use a picture in the clothes you want.", code="clothes_real")
    if not new.name.strip():
        raise Refused(422, "Please enter a name.", code="no_name")
    a = t.avatar(row["trainer_id"])
    chosen = {p["place"]: p["file"] for p in a["photos"] if p.get("place") in PLACES and not p.get("problem")}
    if "head_front" not in chosen:
        raise Refused(409, "A photo from the front is needed.", code="no_front")
    made = t.create(new.name.strip(), "ai", a["look"], a.get("voice_words", ""), False, None, new.clothes)
    id = _kept(me, t, made, row["language"], float(row["speed"]), "ai", False, None)
    try:
        for place, name in chosen.items():
            _, _, pieces = t.file(row["trainer_id"], name)
            photo = (t.photos(made["id"], [(f"{place}.png", io.BytesIO(b"".join(pieces)), "image/png")])[0]).get("photo")
            if photo and photo.get("place") != place:  # the maker has said before what this picture shows
                t.move_photo(made["id"], photo["id"], place)
        t.run(made["id"], "check", {"place": "practice"})
    except Exception:
        with _open(me) as c:
            fresh = _row(c, me, id)
        _erase(fresh, t, me)
        raise
    return _show(me, id, t)


@router.put("/avatars/{id}/in-class")
def in_class(id: UUID, said: InClass, me: Person = maker()) -> Detail:
    """Its maker lets the school use it, or takes it back: only then a class can choose it. It has to be finished, and a practice avatar is for a practice school only."""
    with _open(me) as c:
        row = _row(c, me, id)
        if not row.get("avatar_id"):
            raise Refused(409, "An avatar of UAvatar itself is in no school.", code="no_school")
    t = trainer.door()
    if said.on:
        a = t.avatar(row["trainer_id"])
        if a["state"] != "ready":
            raise Refused(409, "First the training has to be finished.", code="not_trained")
        if a.get("practice") and not practice():
            raise Refused(409, "It is a practice avatar: its face and its voice are only stand-ins.", "Ask for the real training first.", code="practice_only")
    with _open(me) as c:
        c.execute("update core.avatar set active = %s where id = %s", (said.on, row["avatar_id"]))
        events.audit(c, me, "avatar.in_class", str(id), on=said.on)
    return _show(me, id, t)


@router.get("/avatars/{id}")
def avatar(id: UUID, me: Person = maker()) -> Detail:
    return _show(me, id)


@router.patch("/avatars/{id}")
def change(id: UUID, new: Change, me: Person = maker()) -> Detail:
    """Name, language, speed and the words about the voice: the person corrects what was stored (PDF 9.3)."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    there = {k: v.strip() for k, v in (("name", new.name), ("voice_words", new.voice_words)) if v is not None}
    if there.get("name") == "":
        raise Refused(422, "Please enter a name.", code="no_name")
    if "voice_words" in there and row["state"] != "draft":
        raise Refused(409, "The words about the voice can be changed only before the check: the four voices are made from them.", code="voice_fixed")
    if there.get("name") == row["name"]:
        del there["name"]  # as it was: the language and the speed belong to the school, they are kept also while module 1 does not run
    if there:
        t.change(row["trainer_id"], **there)
    with _open(me) as c:
        row = _row(c, me, id)
        name, language, speed = there.get("name", row["name"]), new.language or row["language"], new.speed if new.speed is not None else float(row["speed"])
        c.execute(f"update {_tables(me.school_id)[0]} set name = %s, language = %s, speed = %s where id = %s", (name, language, speed, id))
        if me.school_id:
            c.execute("update core.avatar set name = %s, languages = %s where id = %s", (name, [language], row["avatar_id"]))
    return _show(me, id, t)


def _of(school_id: object):
    """The connection of an avatar's school, or UAvatar's own for an avatar of UAvatar."""
    return db.school_by_id(school_id) if school_id else db.platform()


def _erase(row: dict, t: trainer.Trainer, me: Person) -> None:
    """Everything of it: in module 1 the photos, the signed form, every picture, voice and clip; here its rows and the copy of the form; and in the same transaction
    the sets attached to it (module 4), with a line in the knowledge log. Only by its maker or by UAvatar's admin."""
    try:
        t.delete(row["trainer_id"], t.avatar(row["trainer_id"])["name"])
    except Refused as e:
        if e.status != 404:  # 404: module 1 has nothing of it any more
            raise
    with _of(row.get("school_id")) as c:
        c.execute(f"delete from {_tables(row.get('school_id'))[0]} where id = %s", (row["id"],))
        try:
            with c.transaction():
                if row.get("avatar_id"):
                    c.execute("delete from core.avatar where id = %s", (row["avatar_id"],))
        except psycopg.errors.ForeignKeyViolation:  # another module still points to it: it stays, without a name, and can never be used
            c.execute("update core.avatar set active = false, name = '-' where id = %s", (row["avatar_id"],))
        ask("knowledge.forget_avatar", c, row["trainer_id"], by="UAvatar" if me.is_a("platform_admin") else me.name, person_id=me.id, ref=str(row["id"]), stand_in=0)
    kept.forget(row["id"])


@router.delete("/avatars/{id}", status_code=204)
def delete(id: UUID, gone: Gone, me: Person = maker()) -> None:
    """Everything of it goes: in module 1 the photos, the signed form, every picture, voice and clip; here its rows. With the name typed by the maker."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    if gone.name.strip() != row["name"]:
        raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.", code="wrong_name")
    _erase(row, t, me)
    with _open(me) as c:
        events.audit(c, me, "consent.withdrawn" if gone.why == "consent_withdrawn" else "avatar.deleted", str(id), person=row["person"])


@router.post("/avatars/{id}/photos")
@takes_files(megabytes=PHOTOS_MB)
def photos(id: UUID, files: Annotated[list[UploadFile], File()], me: Person = maker()) -> list[Upload]:
    """One or more photos. Module 1 checks each one: sharp, one person, enough light, which side. It removes place, time and camera from the file."""
    if not 1 <= len(files) <= MOST_PHOTOS:
        raise Refused(413, f"Please send 1 to {MOST_PHOTOS} photos at once.", code="too_many_pictures")
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
        _pictures_free(c, me, id)
    refused: dict[int, Upload] = {}
    for i, f in enumerate(files):
        name = f.filename or "photo.jpg"
        if kept.size(f.file) > kept.MOST_BYTES:
            refused[i] = Upload(file=name, ok=False, problem="Too large: a photo may have 25 MB.", code="too_large")
        elif big := kept.too_many_pixels(f.file):
            refused[i] = Upload(file=name, ok=False, problem=f"Too many pixels: {big[0]} × {big[1]}. A photo may have 100 million (for example 10,000 × 10,000).", code="too_many_pixels")
    sent = [f for i, f in enumerate(files) if i not in refused]
    came = iter(t.photos(row["trainer_id"], [(f.filename or "photo.jpg", f.file, f.content_type or "image/jpeg") for f in sent]) if sent else [])
    answer = []
    for i in range(len(files)):
        if i in refused:
            answer.append(refused[i])
            continue
        answer.append(_came(next(came)))
    return answer


@router.post("/avatars/{id}/practice-photos")
def practice_photos(id: UUID, me: Person = maker()) -> list[Upload]:
    """Practice only: the eight photos of module 1's sample avatar Eitan, an adult made by AI. So the whole way can be tried without photos of a real person."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
        _pictures_free(c, me, id)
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
    return [_came(u) for u in came]


@router.delete("/avatars/{id}/photos/{photo}")
def delete_photo(id: UUID, photo: Annotated[str, Field(pattern=r"^[\w-]{1,40}$")], me: Person = maker()) -> Detail:
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
        _pictures_free(c, me, id)
    t.delete_photo(row["trainer_id"], photo)
    return _show(me, id, t)


class Place(BaseModel):
    place: Literal[PLACES_ALL]  # type: ignore[valid-type]


@router.patch("/avatars/{id}/photos/{photo}")
def move_photo(id: UUID, photo: Annotated[str, Field(pattern=r"^[\w-]{1,40}$")], to: Place, me: Person = maker()) -> Detail:
    """The maker says what a photo shows, when the program was not sure. Module 1 checks it again for that place."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    t.move_photo(row["trainer_id"], photo, to.place)
    return _show(me, id, t)


@router.post("/avatars/{id}/check")
def check(id: UUID, me: Person = maker()) -> Detail:
    """Practice: module 1 makes the missing pictures and four voices at once, as stand-ins. Nothing is rented or charged without an open approval of UAvatar."""
    return _work(me, id, "check")


@router.post("/avatars/{id}/voice")
def choose_voice(id: UUID, chosen: Choose, me: Person = maker()) -> Detail:
    """The maker has looked at the pictures and listened to the four voices: the first yes, with the voice. Later, when the avatar is finished, another one of the four:
    what was said with the old one is made again, no picture and no movement, and the maker says the second yes once more."""
    t = trainer.door()
    with _open(me) as c:
        row, r = _row(c, me, id), _approval(c, me.school_id, id)
    a = t.avatar(row["trainer_id"])
    if a["state"] not in ("second_yes", "ready") or not a["yes"]["first"]:
        return _run(me, id, "approve", {"which": "first", "voice": chosen.voice})
    if chosen.voice == a.get("voice"):
        return _show(me, id, t)
    runs.where(a, r)  # first: may it be made at all? Otherwise the old voice stays
    t.change(row["trainer_id"], voice=chosen.voice)
    return _work(me, id, "train", {"gpus": 1})


@router.post("/avatars/{id}/train")
def train(id: UUID, me: Person = maker()) -> Detail:
    """Practice: the whole training at once with stand-ins, for free. After UAvatar's yes (below) the real one, inside its limit."""
    return _work(me, id, "train", {"gpus": 1})


@router.post("/avatars/{id}/again")
def again(id: UUID, part: Again, me: Person = maker()) -> Detail:
    """One part is not good: it is made again."""
    with _open(me) as c:
        row, r = _row(c, me, id), _approval(c, me.school_id, id)
    runs.where(trainer.door().avatar(row["trainer_id"]), r)  # first: may it be made at all? Otherwise the avatar stays finished
    _run(me, id, "verdict", {"part": part.part, "word": "again", "wrong": "", "start": False})
    return _work(me, id, "train", {"gpus": 1})


# --- the maker looks at everything side by side: good, or again ---
FIRST, SECOND = ("pictures",), ("movements", "expressions", "poses")


def _to_judge(a: dict) -> Judged:
    first = a["state"] == "first_yes" or a.get("before") == "checking"
    rows, missing, needs = [], 0, {m for p in a["parts"] for m in p.get("made", [])}  # with the small set, or without what did not succeed, he needs fewer
    for kind in FIRST if first else SECOND:
        for r in a.get(kind, []):
            if needs and f"{kind}/{r['id']}" not in needs:
                continue
            if not r.get("file") or r.get("state", "done") not in ("done", "waiting"):
                missing += 1
                continue
            rows.append(ToJudge(item=f"{kind}/{r['id']}", kind=kind, id=r["id"], name=r.get("name", r["id"]), group=r.get("group", ""), file=r["file"], preview=r.get("preview", ""), practice=r.get("practice", False),
                                word="again" if r.get("wrong") else r.get("word", ""), wrong=r.get("wrong", ""), tries=r.get("tries", 0), doubt=any(k.get("ok") is False for k in r.get("checks", [])), mine=r.get("by_me", False)))
    marked = sum(r.word == "again" for r in rows)
    return Judged(rows=rows, missing=missing, marked=marked, can_start=bool(marked) and a["state"] in ("first_yes", "second_yes"))


@router.get("/avatars/{id}/judge")
def to_judge(id: UUID, me: Person = maker()) -> Judged:
    """Before the first yes its pictures; after the training every movement, expression and pose."""
    with _open(me) as c:
        row = _row(c, me, id)
    try:
        return _to_judge(trainer.door().avatar(row["trainer_id"]))
    except Refused as no:
        if not trainer.away(no):
            raise
        return Judged(rows=[], missing=0, marked=0, can_start=False, trainer=False)


@router.post("/avatars/{id}/judge")
def judge(id: UUID, said: Word, me: Person = maker()) -> Judged:
    """Good, or again with what is wrong. "": the word is taken back. What is marked waits until the maker starts it: then all of it is made in one run."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    if said.word == "again" and next((r.mine for r in _to_judge(t.avatar(row["trainer_id"])).rows if r.item == said.item), False):
        raise Refused(409, "This is your own photo.", "Put a better one in its place.", code="photo_mine")
    # without words module 1 keeps a word of its own, so that a mark is never lost
    return _to_judge(t.run(row["trainer_id"], "look", {"item": said.item, "word": said.word, "wrong": said.wrong.strip() if said.word == "again" else ""}))


@router.post("/avatars/{id}/judge/start")
def judged(id: UUID, me: Person = maker()) -> Detail:
    """Everything that is marked is made again: in practice for free, or within what is left of UAvatar's limit."""
    with _open(me) as c:
        row = _row(c, me, id)
    a = trainer.door().avatar(row["trainer_id"])
    if not _to_judge(a).can_start:
        raise Refused(409, "Nothing is marked to be made again.", code="nothing_marked")
    return _work(me, id, *(("check",) if a["state"] == "first_yes" else ("train", {"gpus": 1})))


@router.post("/avatars/{id}/finish")
def finish(id: UUID, me: Person = maker()) -> Detail:
    """The maker has looked and listened: every part is good, and the avatar is ready."""
    t = trainer.door()
    with _open(me) as c:
        row = _row(c, me, id)
    a = t.avatar(row["trainer_id"])
    if a["state"] != "second_yes":
        raise Refused(409, "First the training has to be finished.", code="not_trained")
    if _to_judge(a).marked:
        raise Refused(409, "You marked something to be made again.", "Let it be made, or take the mark back.", code="marked_again")
    for part in a["parts"]:
        if part["at"] == "second" and part.get("word") != "good":
            t.run(row["trainer_id"], "verdict", {"part": part["id"], "word": "good", "wrong": "", "start": False})
    t.run(row["trainer_id"], "approve", {"which": "second"})
    with _open(me) as c:
        c.execute(f"update {_tables(me.school_id)[1]} set ended_at = now() where studio_id = %s and {runs.OPEN}", (id,))  # the approval was for this avatar, and it is finished
    return _show(me, id, t)


@router.post("/avatars/{id}/stop")
def stop(id: UUID, me: Person = maker()) -> Detail:
    return _run(me, id, "stop", {})


@router.post("/avatars/{id}/go-on")
def go_on(id: UUID, how: GoOn | None = None, me: Person = maker()) -> Detail:
    """Where it stopped. With `without`, what did not succeed is left out: the avatar is ready without these movements, and nothing more is paid for them."""
    return _work(me, id, "go-on", {"gpus": 1} | ({"leave_out": True} if how and how.without else {}))


@router.post("/avatars/{id}/request")
def request(id: UUID, wanted: Ask, me: Person = maker()) -> Detail:
    """A real training on a rented GPU. It costs money, so it waits for the yes of UAvatar's admin. Nothing is rented or charged before."""
    with _open(me) as c:
        row = _row(c, me, id)
        table = _tables(me.school_id)[1]
        if c.execute(f"select id from {table} where studio_id = %s and state = 'waiting'", (id,)).fetchone():
            raise Refused(409, "A request for this avatar is waiting already.", code="request_waiting")
        if row["person"] == "real" and not row["rented"]:
            raise Refused(409, "The signed form does not allow rented machines to get the photos.", code="not_rented")
        if row["state"] in runs.WORKING:
            raise Refused(409, "This avatar is being made now.", "Wait until it is finished, or stop it.", code="run_going")
        c.execute(f"update {table} set ended_at = now() where studio_id = %s and {runs.OPEN}", (id,))  # a new yes brings a new limit
        if me.school_id:
            c.execute("insert into studio.request (school_id, studio_id, asked_by, place) values (%s, %s, %s, %s)", (me.school_id, id, me.id, wanted.place))
        else:
            c.execute("insert into studio.ours_request (studio_id, asked_by, place) values (%s, %s, %s)", (id, me.id, wanted.place))
        events.audit(c, me, "training.asked", str(id), place=wanted.place)
    return _show(me, id)


@router.delete("/avatars/{id}/request")
def withdraw(id: UUID, me: Person = maker()) -> Detail:
    """Before the yes, or also after it: then what works stops at once, and nothing more is rented for this avatar."""
    with _open(me) as c:
        row, r = _row(c, me, id), _approval(c, me.school_id, id)
        if not r and not c.execute(f"update {_tables(me.school_id)[1]} set state = 'withdrawn', answered_at = now() where studio_id = %s and state = 'waiting'", (id,)).rowcount:
            raise Refused(404, "No request is waiting.", code="no_request")
    if r:
        _end(me.school_id, r["id"], row["trainer_id"], trainer.door())
        with _open(me) as c:
            c.execute(f"update {_tables(me.school_id)[1]} set state = 'withdrawn' where id = %s", (r["id"],))
            events.audit(c, me, "training.ended", str(id), by="maker")
    return _show(me, id)


def _stop(t: trainer.Trainer, trainer_id: str) -> None:
    try:
        t.run(trainer_id, "stop", {})
    except Refused as no:
        if trainer.away(no):
            raise  # nobody can say that it stands still


def _end(school_id: object, request_id: object, trainer_id: str, t: trainer.Trainer) -> None:
    """First it stands still, then the approval is over: not the other way round."""
    _stop(t, trainer_id)
    with _of(school_id) as c:
        c.execute(f"update {_tables(school_id)[1]} set ended_at = now() where id = %s and ended_at is null", (request_id,))


@router.get("/avatars/{id}/files/{path:path}", response_class=StreamingResponse)
def file(id: UUID, path: str, me: Person = maker(), range: Annotated[str, Header()] = "") -> StreamingResponse:
    """A picture, sound or clip of the own avatar, with ranges for a video. Never the signed form."""
    if not FILES.match(path) or ".." in path:
        raise Refused(404, "This file does not exist.", code="no_file")
    with _open(me) as c:
        row = _row(c, me, id)
    status, headers, pieces = trainer.door().file(row["trainer_id"], path, range)
    return StreamingResponse(pieces, status_code=status, headers={k: v for k, v in headers.items() if k.lower() != "content-type"} | {"Cache-Control": "private, no-store"},
                             media_type=headers.get("content-type", "application/octet-stream"))


# --- The example of the app: module 1's Eitan, an adult made by AI. Everybody who may make avatars sees him ---
class Example(BaseModel):
    trainer: bool
    """False: module 1 does not answer, so nobody can say whether there is an example."""
    there: bool
    """False: there is no example to show now, and everything below is empty."""
    id: str = ""
    name: str = ""
    face: str = ""
    photos: list[Seen] = []
    pictures: list[Made] = []
    clips: list[Made] = []
    sound: str = ""
    movements: int = 0
    """All movements that the avatar will have."""
    made: int = 0
    """Movements with a clip: they passed, or they are being made again."""
    passed: int = 0
    again: int = 0


def _sample(t: trainer.Trainer) -> dict | None:
    sample = next((a for a in t.avatars() if a.get("example")), None)
    return t.avatar(sample["id"]) if sample else None


@router.get("/example")
def example(me: Person = maker()) -> Example:
    """Never "failed": module 1 marks the example failed while some of its clips are made again; the page says how many movements passed and how many are made again.
    The pages ask it by themselves: without module 1, or without an example in it, it answers 200 and says so."""
    try:
        a = _sample(trainer.door())
    except Refused:
        return Example(trainer=False, there=False)
    if not a:
        return Example(trainer=True, there=False)
    moves = a.get("movements", [])
    made = [m for m in moves if m.get("file")]
    passed = sum(m.get("state", "done") == "done" for m in made)
    voice = next((v for v in a.get("voices", []) if v["id"] == a.get("voice")), None)
    return Example(trainer=True, there=True, id=a["id"], name=a.get("name", a["id"]), face=a.get("face", ""), photos=[Seen(id=p["id"], place=p.get("place", ""), file=p["file"]) for p in a.get("photos", []) if p.get("place") in PLACES],
                   pictures=_made(a.get("pictures", []))[:12], clips=_made(_one_of_each(moves)), sound=(voice or {}).get("file", ""), movements=len(moves), made=len(made),
                   passed=passed, again=len(made) - passed)


@router.get("/example/files/{path:path}", response_class=StreamingResponse)
def example_file(path: str, me: Person = maker(), range: Annotated[str, Header()] = "") -> StreamingResponse:
    if not FILES.match(path) or ".." in path:
        raise Refused(404, "This file does not exist.", code="no_file")
    t = trainer.door()
    if not (sample := _sample(t)):
        raise Refused(404, "There is no example avatar on this PC.", code="no_sample")
    status, headers, pieces = t.file(sample["id"], path, range)
    return StreamingResponse(pieces, status_code=status, headers={k: v for k, v in headers.items() if k.lower() != "content-type"} | {"Cache-Control": "private, no-store"},
                             media_type=headers.get("content-type", "application/octet-stream"))


# --- UAvatar's admin: the requests for a rented GPU, and an avatar that must go ---
def _schools() -> list[dict]:
    """Every school, and UAvatar itself (id None) for the avatars of its own people."""
    with db.platform() as c:
        return [*c.execute("select id, name from core.school order by name").fetchall(), {"id": None, "name": "UAvatar"}]


def _audit(c: psycopg.Connection, school_id: object, me: Person, what: str, target: str, **detail: object) -> None:
    """The log of that school, written by UAvatar's admin, who belongs to no school; for an avatar of UAvatar itself the log of UAvatar."""
    if not school_id:
        events.audit(c, me, what, target, **detail)
        return
    c.execute("insert into core.audit (school_id, person_id, what, target, detail, n, before_hash, hash) values (%s, %s, %s, %s, %s::jsonb, 0, '', '')",
              (school_id, me.id, what, target, json.dumps(detail)))


WAITING = """select r.id, {school}, r.studio_id, a.name as avatar, coalesce(p.shown_name, '') as person, r.place, r.asked_at, a.person as who, a.consent_at, a.rented, a.trainer_id
             from {asked} r join {avatar} a on a.id = r.studio_id left join {person} p on p.id = r.asked_by where r.state = 'waiting'"""


def _people(school_id: object) -> str:
    return "core.person" if school_id else "core.platform_person"


def _waiting(id: UUID | None = None) -> list[tuple[dict, str]]:
    found = []
    for school in _schools():
        avatar, asked = _tables(school["id"])
        sql = WAITING.format(school="r.school_id as school_id" if school["id"] else "null::uuid as school_id", asked=asked, avatar=avatar, person=_people(school["id"]))
        with _of(school["id"]) as c:
            found += [(r, school["name"]) for r in c.execute(sql + (" and r.id = %s" if id else "") + " order by r.asked_at", (id,) if id else ()).fetchall()]
    return found


def _queued(r: dict, school: str, t: trainer.Trainer) -> Queued:
    try:
        there = t.avatar(r["trainer_id"])
    except Refused as no:
        there = None if trainer.away(no) else {}  # {}: module 1 runs and has nothing of this avatar any more
    photos = [Seen(id=p["id"], place=p.get("place", ""), file=p["file"]) for p in (there or {}).get("photos", [])]
    places = []
    for p in t.places(r["trainer_id"]) if there else []:
        if p["id"] == "modal" or p["id"] == "practice" and practice():
            work = [e for e in (p.get("checking"), next(iter(p.get("training") or []), None)) if e]
            code = "" if p["ready"] else trainer.said(409, {"say": p["why"]}).problem.code
            few = [e for e in (p.get("checking"), p.get("training_short")) if e]
            sums = lambda of: (round(sum(e["inr"] for e in of)), round(sum(e["seconds"] for e in of))) if of else (None, None)  # noqa: E731
            places.append(Where(id=p["id"], ready=p["ready"], code=code, **dict(zip(("inr", "seconds", "class_inr", "class_seconds"), (*sums(work), *sums(few))))))
    return Queued(trainer=there is not None, id=r["id"], school=school, avatar=r["avatar"], person=r["person"], place=r["place"], asked_at=r["asked_at"], who=r["who"], consent_at=r["consent_at"],
                  rented=r["rented"], form=kept.form(r["studio_id"]) is not None, photos=photos, places=places)


@router.get("/queue")
def queue(me: Person = need("platform_admin")) -> list[Queued]:
    """What waits for a yes, from all schools: the name of the avatar and of its maker, what the maker declared, and the pictures and the signed form to look at."""
    t = trainer.door()
    return [_queued(r, school, t) for r, school in _waiting()]


@router.get("/queue/{id}/files/{path:path}", response_class=StreamingResponse)
def queue_file(id: UUID, path: str, me: Person = need("platform_admin"), range: Annotated[str, Header()] = "") -> StreamingResponse:
    """A photo, or the signed form, of an avatar whose request waits: only for UAvatar's admin, only while it waits."""
    found = _waiting(id)
    if not found or not (path == "form" or (path.startswith("photos/") and FILES.match(path) and ".." not in path)):
        raise Refused(404, "This file does not exist.", code="no_file")
    r = found[0][0]
    if path == "form":
        form = kept.form(r["studio_id"])
        if form is None:
            raise Refused(404, "This file does not exist.", code="no_file")
        return StreamingResponse(iter([form]), media_type=kept.kind(form), headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"})
    status, headers, pieces = trainer.door().file(r["trainer_id"], path, range)
    return StreamingResponse(pieces, status_code=status, headers={k: v for k, v in headers.items() if k.lower() != "content-type"} | {"Cache-Control": "private, no-store"},
                             media_type=headers.get("content-type", "application/octet-stream"))


@router.post("/queue/{id}")
def answer(id: UUID, said: Answer, me: Person = need("platform_admin")) -> Queued:
    """The admin's yes or no. A yes needs the admin's look at every picture and the form, and a limit in rupees that the admin types: then module 1 begins at once, at the place that
    the admin chose, and ends at the limit. If it may not begin (no key, no limits on this PC, the place is taken), the request waits as before and the answer says why.
    A no deletes everything of the avatar: what may not be trained may not be kept either."""
    found = _waiting(id)
    if not found:
        raise Refused(404, "No such request is waiting.", code="no_request")
    if said.yes and not said.checked:
        raise Refused(422, "Look at every picture and the form first: an adult on every picture, never a child; the form fits the person.", code="not_checked")
    if said.yes and not said.limit_inr:
        raise Refused(422, "Type how many rupees this avatar may cost at most.", code="no_limit")
    if said.yes and said.place == "practice" and not practice():
        raise Refused(422, "There is no practice here.", code="place_not_built")
    r, school = found[0]
    t = trainer.door()
    queued = _queued(r, school, t)
    if not queued.trainer:  # a yes needs the look at the pictures, and a no deletes them in module 1: neither is noted while it cannot be done
        raise Refused(503, "The avatar trainer (module 1) does not answer: the pictures cannot be looked at or deleted now.", "Answer when it runs again.", code="no_trainer")
    home, table = r["school_id"], _tables(r["school_id"])[1]
    place = (said.place or r["place"]) if said.yes else r["place"]
    with _of(home) as c:
        # written down before anything begins, and only once: when this service ends in between, the admin finds the approval in the list of runs and lets it go on
        took = c.execute(f"update {table} set state = %s, answer = %s, answered_at = now(), place = %s, limit_inr = %s, began_at = %s where id = %s and state = 'waiting' returning *",
                         ("yes" if said.yes else "no", said.say.strip(), place, said.limit_inr if said.yes else None, datetime.now(UTC) if said.yes else None, id)).fetchone()
        if not took:
            raise Refused(404, "No such request is waiting.", code="no_request")
        _audit(c, home, me, "training.answered", str(id), yes=said.yes, checked=said.checked, place=place, limit_inr=said.limit_inr if said.yes else None, movements=said.movements if said.yes else None)
    if said.yes:
        try:
            t.change(r["trainer_id"], short="true" if said.movements == "class" else "false")
            queued.began = runs.begin(t, r["trainer_id"], took)
        except Refused as no:
            if not trainer.away(no):  # module 1 said that it does not begin. When it does not answer, nobody knows: then the approval stays, and the list of runs shows what is true
                with _of(home) as c:
                    c.execute(f"update {table} set state = 'waiting', answer = '', answered_at = null, place = %s, limit_inr = null, began_at = null where id = %s", (r["place"], id))
                    _audit(c, home, me, "training.not_begun", str(id), why=no.problem.code)
            raise
    if not said.yes:
        row = _by_id(home, r["studio_id"])
        _erase(row, t, me)
        with _of(home) as c:
            _audit(c, home, me, "avatar.deleted", str(r["studio_id"]), person=r["who"], by="uavatar", why="training refused")
    return queued


def _by_id(school_id: object, studio_id: object) -> dict:
    with _of(school_id) as c:
        row = c.execute(f"select * from {_tables(school_id)[0]} where id = %s", (studio_id,)).fetchone()
    if not row:
        raise Refused(404, "There is no such avatar.", code="no_avatar")
    return row


# --- UAvatar's admin: what runs after a yes, until the avatar is finished ---
APPROVED = """select r.*, a.name as avatar, coalesce(p.shown_name, '') as person, a.trainer_id, a.state as known, a.percent
              from {asked} r join {avatar} a on a.id = r.studio_id left join {person} p on p.id = r.asked_by
              where r.state = 'yes' and r.limit_inr is not null and r.ended_at is null"""


def _approved(id: UUID | None = None) -> list[tuple[dict, dict]]:
    """(the approval with its avatar, its school), the newest first."""
    found = []
    for school in _schools():
        avatar, asked = _tables(school["id"])
        with _of(school["id"]) as c:
            rows = c.execute(APPROVED.format(asked=asked, avatar=avatar, person=_people(school["id"])) + (" and r.id = %s" if id else ""), (id,) if id else ()).fetchall()
        found += [(r, school) for r in rows]
    return sorted(found, key=lambda x: x[0]["began_at"], reverse=True)


def _one(id: UUID) -> tuple[dict, dict]:
    if not (found := _approved(id)):
        raise Refused(404, "This run is over.", code="no_run")
    return found[0]


def _as_run(r: dict, school: dict, t: trainer.Trainer) -> Run:
    gone = False
    try:
        a = _look(t, r["trainer_id"])
    except Refused:  # one avatar that is gone must not take the list of all others away
        a, gone = {}, True
    state, now = (a or {}).get("state", r["known"]), (a or {}).get("progress") or {}
    return Run(id=r["id"], school=school["name"], avatar=r["avatar"], person=r["person"], place=r["place"], limit_inr=r["limit_inr"], used_inr=round(runs.used(a, r)), began_at=r["began_at"], state=state,
               percent=(a or {}).get("percent", r["percent"]), seconds_left=now.get("seconds_left"), stopped=words.stopped(((a or {}).get("problem") or {}).get("say", "")), works=state in runs.WORKING and not gone, trainer=a is not None, gone=gone)


@router.get("/runs")
def running(me: Person = need("platform_admin")) -> list[Run]:
    """Every avatar with an open approval: how far it is, what it cost of its limit, and whether something works now."""
    t = trainer.door()
    return [_as_run(r, school, t) for r, school in _approved()]


@router.post("/runs/{id}/stop")
def stop_run(id: UUID, me: Person = need("platform_admin")) -> Run:
    """It stands still, and what is finished stays. It can go on."""
    (r, school), t = _one(id), trainer.door()
    _stop(t, r["trainer_id"])
    with _of(school["id"]) as c:
        _audit(c, school["id"], me, "training.stopped", str(r["studio_id"]))
    return _as_run(r, school, t)


@router.post("/runs/{id}/go-on")
def let_go_on(id: UUID, more: More, me: Person = need("platform_admin")) -> Run:
    """After a stop, a break or the limit. Only a limit that the admin types here is another one: it is never raised by itself."""
    (r, school), t = _one(id), trainer.door()
    a = t.avatar(r["trainer_id"])
    if more.limit_inr:
        if more.limit_inr <= runs.used(a, r):
            raise Refused(422, "This avatar has cost more than that already.", "Type a higher limit.", code="limit_used")
        with _of(school["id"]) as c:
            r["limit_inr"] = c.execute(f"update {_tables(school['id'])[1]} set limit_inr = %s where id = %s returning limit_inr", (more.limit_inr, id)).fetchone()["limit_inr"]
            _audit(c, school["id"], me, "training.limit", str(r["studio_id"]), limit_inr=more.limit_inr)
    if not runs.begin(t, r["trainer_id"], r):
        raise Refused(409, "The maker has to look at the pictures and choose the voice first.", code="maker_first")
    return _as_run(r, school, t)


@router.post("/runs/{id}/end", status_code=204)
def end_run(id: UUID, me: Person = need("platform_admin")) -> None:
    """The approval is over: what works stops, what is finished stays with the avatar, and nothing more is rented for it without a new request."""
    r, school = _one(id)
    _end(school["id"], id, r["trainer_id"], trainer.door())
    with _of(school["id"]) as c:
        _audit(c, school["id"], me, "training.ended", str(r["studio_id"]), by="uavatar")


# --- UAvatar's admin: films of a real adult that lead the large movements of every avatar. Module 1 keeps only the points of the joints and the form ---
Movement = Literal["to_board", "up", "down", "point", "back", "step_aside", "step_back", "go_to_board", "leave_board"]


class LeadingFilm(BaseModel):
    movement: Movement
    clips: int
    """So many movements of an avatar follow it."""
    there: bool
    on: bool
    at: datetime | None
    seconds: float


class LeadingFilms(BaseModel):
    films: list[LeadingFilm]
    model: bool
    """False: the video model that follows a film is not at the rented place, so nothing can be switched on."""
    trainer: bool = True
    """False: module 1 does not answer, and only it knows the films."""


class Use(BaseModel):
    on: bool


def _film(x: dict) -> LeadingFilm:
    return LeadingFilm(**{k: x[k] for k in LeadingFilm.model_fields})


@router.get("/leads")
def leads(me: Person = need("platform_admin")) -> LeadingFilms:
    """The large movements, and which of them have a film. The way was never tried with the real model; the page says so."""
    try:
        said = trainer.door().leads()
    except Refused as no:
        if not trainer.away(no):
            raise
        return LeadingFilms(films=[], model=False, trainer=False)
    return LeadingFilms(films=[_film(x) for x in said["leads"]], model=not said["missing"])


@router.post("/leads", status_code=201)
@takes_files(megabytes=FILM_MB + CONSENT_MB)
def add_lead(movement: Annotated[Movement, Form()], adult: Annotated[bool, Form(description="The person in the film is an adult. Never a film of a child.")],
             files: Annotated[list[UploadFile], File(min_length=2, max_length=2, description="The film, then the form.")], me: Person = need("platform_admin")) -> LeadingFilm:
    """A film of this one movement and the form signed by the person in it. It leads only after it was switched on."""
    if not adult:
        raise Refused(422, "Only a film of an adult may be used, never one of a child.", code="not_adult")
    film, consent = files
    if kept.size(film.file) > FILM_MB * 1_000_000 or kept.size(consent.file) > kept.MOST_BYTES:
        raise Refused(413, f"Too large: {FILM_MB} MB for the film, 25 MB for the form.", code="too_large")
    form = consent.file.read()
    if not kept.a_form(form):
        raise Refused(422, "This is not a signed form: a PDF with at least one page, or a readable picture of the form.", "Add the form, signed by this person.", code="no_form")
    made = _film(trainer.door().add_lead(movement, (film.filename or "film", film.file, film.content_type or "video/mp4"), (consent.filename or "form", io.BytesIO(form), kept.kind(form))))
    with db.platform() as c:
        events.audit(c, me, "lead.added", movement)
    return made


@router.patch("/leads/{movement}")
def use_lead(movement: Movement, how: Use, me: Person = need("platform_admin")) -> LeadingFilm:
    """Whether the next avatars follow this film."""
    now = _film(trainer.door().use_lead(movement, how.on))
    with db.platform() as c:
        events.audit(c, me, "lead.used", movement, on=how.on)
    return now


@router.delete("/leads/{movement}", status_code=204)
def delete_lead(movement: Movement, me: Person = need("platform_admin")) -> None:
    """The points and the form go: the person in the film takes the consent back, or nobody needs it any more."""
    trainer.door().delete_lead(movement)
    with db.platform() as c:
        events.audit(c, me, "lead.deleted", movement)


@router.get("/everyone")
def everyone(me: Person = need("platform_admin")) -> list[Everyone]:
    """Every avatar made in the studio, of every school: only its name, its maker and its state. For a person who withdraws the consent and asks UAvatar."""
    found = []
    for school in _schools():
        with _of(school["id"]) as c:
            found += [Everyone(**r, school=school["name"]) for r in c.execute(f"""select a.id, a.name as avatar, coalesce(p.shown_name, '') as maker, a.person as who, a.state, a.created_at as made_at
                      from {_tables(school["id"])[0]} a left join {_people(school["id"])} p on p.id = a.maker_id order by a.created_at""").fetchall()]
    return found


@router.delete("/everyone/{id}", status_code=204)
def erase(id: UUID, gone: Erase, me: Person = need("platform_admin")) -> None:
    """UAvatar's admin deletes an avatar of any school with all its files, when the person in the pictures withdraws the consent. With the name typed; written into that school's log."""
    for school in _schools():
        with _of(school["id"]) as c:
            row = c.execute(f"select * from {_tables(school['id'])[0]} where id = %s", (id,)).fetchone()
        if row:
            break
    else:
        raise Refused(404, "There is no such avatar.", code="no_avatar")
    if gone.name.strip() != row["name"]:
        raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.", code="wrong_name")
    _erase(row, trainer.door(), me)
    with _of(row.get("school_id")) as c:
        _audit(c, row.get("school_id"), me, "consent.withdrawn" if gone.why == "consent_withdrawn" else "avatar.deleted", str(id), person=row["person"], by="uavatar", say=gone.say.strip())
