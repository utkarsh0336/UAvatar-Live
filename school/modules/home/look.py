"""The private page "His look": the film of the AI teacher, the recording of a talk, and his movements old and new side by side.

    GET /home/look/there       for everybody: is there anything to see on this PC? The pages show a link only then, and nobody gets an error
    GET /home/look             what look.json says, without the paths of the PC: 404 no_look when there is nothing
    GET /home/look/file?name=  one file that look.json names, also a part of it (Range)
    GET /home/look/room        the empty classroom of module 1: a clip that is cut out stands before it

Everything lies in the folder look/ of this service's data, never in git: look.json and the files it names. Only UAvatar's own admin gets in, and only in practice mode.
The form of look.json: tests/look_files.py makes one with every field. A text for people is {"en": .., "he": .., "ar": ..}; a plain text counts as English.
A file that is missing is left out, and the rest is shown.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from school.languages import CODES
from school.people import Person, need
from school.problems import Refused
from school.settings import data, practice

KINDS = {".mp4": "video/mp4", ".webm": "video/webm", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg"}
KEEP = {"Cache-Control": "no-store"}  # a newer film may lie under the same name
Text = dict[str, str]  # {"en": .., "he": .., "ar": ..}, only the languages that are there
log = logging.getLogger("school.home")
router = APIRouter()


class Line(BaseModel):
    at: float  # seconds from the beginning
    who: str  # teacher, student, or a name as it is to be shown
    say: Text


class Shown(BaseModel):
    """One film, recording or clip."""
    file: str
    kind: Literal["video", "audio"]
    poster: str = ""
    seconds: float = 0
    verdict: Literal["passed", "sent_back", "not_judged"] = "not_judged"  # what the three judges said
    about: Text = {}
    text: Text = {}
    lines: list[Line] = []
    cut: bool = False  # a clip of module 1: the colours above, the outline below


class Pair(BaseModel):
    movement: str
    name: Text
    old: Shown | None
    new: Shown | None


class Look(BaseModel):
    made: str
    room: bool  # the empty classroom of module 1 is on this PC
    film: Shown | None
    recording: Shown | None
    clips: list[Pair]
    notes: list[Text]


def _text(x: Any) -> Text:
    said = {"en": x} if isinstance(x, str) else x if isinstance(x, dict) else {}
    return {language: said[language].strip() for language in CODES if isinstance(said.get(language), str) and said[language].strip()}


def _seconds(x: Any) -> float:
    return float(x) if isinstance(x, (int, float)) and 0 <= x < 1e6 else 0


def _list(x: Any) -> list[dict]:
    return [item for item in x if isinstance(item, dict)] if isinstance(x, list) else []


def _file(name: Any, *kinds: str) -> Path | None:
    """The file of this name, if it lies in the folder look/ and is of one of these kinds. Never one outside of it, also not when look.json names it."""
    folder = (data() / "look").resolve()
    try:
        file = (folder / name).resolve()
        return file if folder in file.parents and KINDS.get(file.suffix.lower(), "").startswith(kinds) and file.is_file() else None
    except (OSError, TypeError, ValueError):
        return None


def _shown(x: Any, *kinds: str) -> Shown | None:
    if not isinstance(x, dict) or not (file := _file(x.get("file"), *kinds or ("video/",))):
        return None
    lines = sorted((Line(at=_seconds(line.get("at")), who=str(line.get("who") or ""), say=say) for line in _list(x.get("lines")) if (say := _text(line.get("say")))), key=lambda line: line.at)
    return Shown(file=x["file"], kind=KINDS[file.suffix.lower()].split("/")[0], poster=x["poster"] if _file(x.get("poster"), "image/") else "", seconds=_seconds(x.get("seconds")),
                 verdict=x["verdict"] if x.get("verdict") in ("passed", "sent_back") else "not_judged",  # an unknown word is never "passed"
                 about=_text(x.get("about")), text=_text(x.get("text")), lines=lines, cut=x.get("cut") is True)


def room() -> Path:
    from .api import trainer_folder
    return trainer_folder() / "classroom/classroom.png"


def found() -> Look | None:
    """What there is to see on this PC, or None. A look.json that cannot be read counts as none; the log says why."""
    file = data() / "look/look.json"
    if not practice() or not file.is_file():
        return None
    try:
        said = json.loads(file.read_text("utf-8-sig"))
        pairs = [Pair(movement=str(c.get("movement") or n), name=_text(c.get("name")), old=_shown(c.get("old")), new=_shown(c.get("new"))) for n, c in enumerate(_list(said.get("clips")), 1)]
        look = Look(made=str(said.get("made") or ""), room=room().is_file(), film=_shown(said.get("film")), recording=_shown(said.get("recording"), "video/", "audio/"),
                    clips=[p for p in pairs if p.old or p.new], notes=[text for note in said.get("notes") or [] if (text := _text(note))])
    except (OSError, ValueError, TypeError, AttributeError):
        log.exception("home: %s cannot be read", file)
        return None
    return look if look.film or look.recording or look.clips else None


@router.get("/there")
def there(me: Person = need("student", "teacher", "school_admin", "guardian", "platform_admin")) -> dict[str, bool]:
    return {"there": found() is not None}


def _only_here() -> Look:
    if not (look := found()):
        raise Refused(404, "There is no film, no recording and no clip on this computer.", code="no_look")
    return look


@router.get("")
def look(me: Person = need("platform_admin")) -> Look:
    return _only_here()


@router.get("/file")
def file(name: str, me: Person = need("platform_admin")) -> FileResponse:
    here = _only_here()
    shown = [s for s in (here.film, here.recording, *(s for pair in here.clips for s in (pair.old, pair.new))) if s]
    if name not in {n for s in shown for n in (s.file, s.poster) if n} or not (path := _file(name, "video/", "audio/", "image/")):
        raise Refused(404, "There is no such file.", code="no_file")
    return FileResponse(path, headers=KEEP, media_type=KINDS[path.suffix.lower()])


@router.get("/room")
def classroom(me: Person = need("platform_admin")) -> FileResponse:
    if not _only_here().room:
        raise Refused(404, "There is no such file.", code="no_file")
    return FileResponse(room(), headers=KEEP, media_type="image/png")
