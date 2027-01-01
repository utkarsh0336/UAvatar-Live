"""Module 7: English, Hebrew and Arabic (PDF section 12).

What the service does for the languages, first version:
- which languages there are, from which direction they are written, and how far the texts of the pages are in each of them;
- the language a person chose for the pages and for the voice of the avatar (`languages.choice`; other modules ask `languages.of`);
- the glossary: one word for each thing in the three languages, as a long list to search and turn the pages of;
- a check of chosen files, for the part "choosing files" of the kit: what they really are, read from their first bytes. Nothing is kept.
"""
from __future__ import annotations

import io
import json
import re
import unicodedata
import zipfile
from functools import cache
from typing import Literal

from fastapi import APIRouter, File, Query, Response, UploadFile
from pydantic import BaseModel, Field

from school import db, events
from school.languages import ALL, CODES, FIRST, Language
from school.limits import takes_files
from school.people import Person, need
from school.problems import Refused
from school.settings import REPO

from . import lessons, state, texts as of_pages
from .offers import of

router = APIRouter()
router.include_router(lessons.router)
EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
IN_A_SCHOOL = ("student", "teacher", "school_admin", "guardian")
Code = Language
# English is the language of the code; the texts in the others are a first version until native speakers have checked them (task 7.6).
LANGUAGES = [(t.code, t.name, t.dir, "works" if t.code == FIRST else "first_version") for t in ALL]
PAGES = REPO / "frontend/src/school"
FORMS = re.compile(r"\.(zero|one|two|few|many|other)$")


class Known(BaseModel):
    code: Code
    name: str
    dir: Literal["ltr", "rtl"]
    state: Literal["works", "first_version"]
    texts: int = Field(description="Texts of the pages in this language. A text with forms for numbers counts once.")


class Texts(BaseModel):
    module: str
    en: int
    he: int
    ar: int


class Mine(BaseModel):
    language: Code
    chosen: bool = Field(description="False: nobody chose yet, this is the language of the person or of the school.")


class Choose(BaseModel):
    language: Code


class Word(BaseModel):
    key: str
    en: str
    he: str
    ar: str
    note: str = ""


class Words(BaseModel):
    total: int
    page: int
    size: int
    rows: list[Word]


class Checked(BaseModel):
    name: str
    size: int
    kind: str = Field(description="pdf, word, powerpoint, excel, png, jpeg, webp or unknown: what the first bytes say, not the name")
    ok: bool
    why: Literal["", "kind", "size", "name"] = Field(description="kind: not taken here; size: too large; name: the name says something else than the content")


def _texts() -> dict[str, dict[str, int]]:
    """Read anew at every call: a module that comes in counts at once."""
    found: dict[str, dict[str, int]] = {}
    for file in sorted([*PAGES.glob("kit/texts/*.json"), *PAGES.glob("modules/*/texts/*.json")]):
        module, code = file.parent.parent.name, file.stem  # kit/texts/he.json, modules/quizzes/texts/he.json
        if code not in {c for c, *_ in LANGUAGES}:
            continue
        try:
            keys = json.loads(file.read_text("utf-8"))
        except (OSError, ValueError):
            keys = {}
        found.setdefault(module, {c: 0 for c, *_ in LANGUAGES})[code] = len({FORMS.sub("", k) for k, v in keys.items() if isinstance(v, str) and v.strip()})
    return found


@router.get("/known")
def known(me: Person = need(*EVERYONE)) -> list[Known]:
    counts = _texts().values()
    return [Known(code=code, name=name, dir=way, state=state, texts=sum(c[code] for c in counts)) for code, name, way, state in LANGUAGES]


@router.get("/texts")
def texts(me: Person = need(*EVERYONE)) -> list[Texts]:
    return [Texts(module=m, **c) for m, c in _texts().items()]


class Wrong(BaseModel):
    key: str
    what: Literal["places", "form", "code", "long", "unknown", "twice", "file", "missing"]
    text: str


class Read(BaseModel):
    texts: int = Field(description="So many texts stand in the file.")
    changed: int = Field(description="So many of them are other words than now.")
    wrong: list[Wrong]


@router.get("/state")
def what_is_there(me: Person = need("platform_admin", "school_admin", "teacher")) -> list[state.OfLanguage]:
    """For each language: the texts of the pages, the lessons, the ear and the voice: ready, or what is missing."""
    return state.of_all(me)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/texts/{language}.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def texts_of(language: Code, me: Person = need("platform_admin")) -> Response:
    """All texts of the pages in this language beside the English ones, for a translator, with an empty column for better words."""
    return Response(of_pages.export(language), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="uavatar-texts-{language}.xlsx"'})


@router.post("/texts/{language}/check")
@takes_files(megabytes=10)
async def check_texts(language: Code, file: UploadFile = File(...), me: Person = need("platform_admin")) -> Read:
    """What came back from the translator: read and checked, and nothing is kept. The better words come into the pages with the command of texts.py, because they are part of the program."""
    import anyio
    content = await file.read(10 * 1024 * 1024 + 1)
    found = await anyio.to_thread.run_sync(of_pages.check, language, content)
    return Read(texts=found.texts, changed=len(found.changed), wrong=[Wrong(**w) for w in found.wrong[:200]])


@router.get("/mine")
def mine(me: Person = need(*EVERYONE)) -> Mine:
    """Everybody may ask, so that a page never meets a "no" here. The people of UAvatar belong to no school: their language stays in the browser."""
    if not me.school_id:
        return Mine(language=me.language if me.language in CODES else FIRST, chosen=False)
    with db.school(me) as c:
        chosen = c.execute("select 1 from languages.choice where person_id = %s", (me.id,)).fetchone()
        return Mine(language=of(c, me.id), chosen=bool(chosen))


@router.put("/mine")
def choose(new: Choose, me: Person = need(*IN_A_SCHOOL)) -> Mine:
    with db.school(me) as c:
        c.execute("""insert into languages.choice (school_id, person_id, language) values (%s, %s, %s)
                     on conflict (school_id, person_id) do update set language = excluded.language, at = now()""", (me.school_id, me.id, new.language))
        events.audit(c, me, "language.chosen", str(me.id), language=new.language)  # a setting of a person
        return Mine(language=new.language, chosen=True)


def _plain(text: str) -> str:
    """For the search: without vowel signs (Hebrew niqqud, Arabic harakat) and without the difference of capital letters."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch) and ch != "\u0640").casefold()


@cache
def _words() -> list[Word]:
    return [Word(**w) for w in json.loads((REPO / "school/modules/languages/words.json").read_text("utf-8"))["words"]]


@router.get("/words")
def words(q: str = Query("", max_length=80), page: int = Query(1, ge=1, le=1000), size: int = Query(12, ge=1, le=100), me: Person = need(*EVERYONE)) -> Words:
    wanted = _plain(q.strip())
    rows = [w for w in _words() if not wanted or any(wanted in _plain(t) for t in (w.en, w.he, w.ar, w.key))]
    rows.sort(key=lambda w: w.en.casefold())
    return Words(total=len(rows), page=page, size=size, rows=rows[(page - 1) * size: page * size])


MAX_FILES, MAX_BYTES, ALL_MB = 10, 25 * 1024 * 1024, 30  # each file, and all files of one call together (the door of the service refuses more at once)
TAKEN = {"pdf", "word", "powerpoint", "png", "jpeg", "webp"}  # teaching material: what module 4 takes too
NAMES = {"pdf": (".pdf",), "word": (".docx",), "powerpoint": (".pptx",), "excel": (".xlsx",), "png": (".png",), "jpeg": (".jpg", ".jpeg"), "webp": (".webp",)}


def kind_of(head: bytes, whole: bytes | None = None) -> str:
    """What a file is, from its first bytes. A name can lie, the content less easily."""
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"PK\x03\x04") and whole is not None:
        try:
            inside = zipfile.ZipFile(io.BytesIO(whole)).namelist()
        except zipfile.BadZipFile:
            return "unknown"
        for folder, kind in (("word/", "word"), ("ppt/", "powerpoint"), ("xl/", "excel")):
            if any(n.startswith(folder) for n in inside):
                return kind
    return "unknown"


@router.post("/files")
@takes_files(megabytes=ALL_MB)
async def files(files: list[UploadFile] = File(...), me: Person = need(*EVERYONE)) -> list[Checked]:
    """Checks what was chosen and keeps nothing: the example for the part "choosing files" of the kit. A module that keeps files checks them like this too:
    `@takes_files(megabytes=…)` declares what the call takes, so the door refuses more before reading it and asks for the sign-in first."""
    if len(files) > MAX_FILES:
        raise Refused(422, f"At most {MAX_FILES} files at once.", code="too_many_files")
    out = []
    for f in files:
        content = await f.read(MAX_BYTES + 1)
        name = (f.filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1][:200]
        kind = kind_of(content[:16], content)
        size = len(content) if len(content) <= MAX_BYTES else MAX_BYTES + 1
        why = "size" if size > MAX_BYTES else "kind" if kind not in TAKEN else "name" if not name.lower().endswith(NAMES[kind]) else ""
        out.append(Checked(name=name, size=size, kind=kind, ok=not why, why=why))
        await f.close()
    return out
