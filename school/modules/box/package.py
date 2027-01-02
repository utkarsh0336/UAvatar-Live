"""A lesson as a package (module 9, task 9.4): everything that a class needs to be taught without internet. The steps, the board and the prepared answers are rows (core.lesson.body) and
come with the others; here are the files: his voice, his pictures, clips and the films in which he speaks. They were made before, by module 1. The live face needs a strong computer
far away: without internet there is none, and the pages say so.

A class can be given in another language than the lesson was written in (module 7), and a room can have a class in each: every language in which he has spoken the lesson comes along.

Files are named by their content (sha256): what two lessons share lies on the box once, and a file that changed is loaded again.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import psycopg
from pydantic import BaseModel

from school.languages import CODES, FIRST
from school.modules.classroom import teacher, voice
from school.offers import ask

ABOUT = "avatar.json"  # what the class reads about him. Only these parts of it go out: never the photos, the consent form or the voices to choose from
PARTS = ("id", "name", "person", "movements", "poses")
FIELDS = ("id", "file", "state", "word", "practice")


class File(BaseModel):
    path: str
    bytes: int
    sha256: str


class Package(BaseModel):
    lesson_id: str
    title: str
    avatar: str  # its name in module 1
    files: list[File]
    own_voice: bool  # the lesson is spoken in his voice; else the screens show the words, or a stand-in speaks them
    films: int
    languages: list[str] = []
    """In which a class without internet hears him in this lesson, the lesson's own first. In the others it reads the words."""


def on_a_box() -> bool:
    return os.environ.get("SCHOOL_BOX") == "1"


@lru_cache(maxsize=4096)
def _sum(path: str, size: int, changed: int) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def about(avatar: str) -> bytes:
    """avatar.json as a box gets it: what is seen and heard of him, and nothing else."""
    whole = teacher.Media(avatar).avatar() or {}
    short = lambda rows: [{k: x[k] for k in FIELDS if k in x} for x in rows if x.get("state") == "done" and x.get("file")]
    out = {k: short(v) if isinstance(v := whole[k], list) else v for k in PARTS if k in whole}
    out["others"] = short([x for x in whole.get("others", []) if x.get("id") in ("voice", "lesson")]) + [{"id": "voice", "state": "done"} for x in whole.get("others", [])
                                                                                                         if x.get("id") == "voice" and x.get("state") == "done" and not x.get("file")]
    return json.dumps(out, sort_keys=True).encode()


def spoken(c: psycopg.Connection, avatar: str, lesson_id: str, body: dict) -> dict | None:
    """The try in which his service has spoken this lesson of the school (classroom/voice.py), at the speed that was chosen for him."""
    return voice.ready(avatar, lesson_id, body, voice.pace_of(c, avatar))


def state(told: dict, body: dict) -> bytes:
    """state.json of that try, for the box. A box does not know which speed was chosen for him in the studio, and asks for the usual one: so the key is that of the usual one."""
    return json.dumps(told | {"key": voice.key(body, 1.0)}, sort_keys=True).encode()


def lesson_of(path: str) -> tuple[str, str] | None:
    """Whose sounds these are: the lesson and the language, from the name that voice.called gave the folder (school/<lesson>/… or school/<lesson>-he/…). None: no such folder."""
    found = re.match(r"school/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?:-([a-z]{2,3}))?/", path)
    if not found or found[2] == FIRST or (found[2] and found[2] not in CODES):
        return None
    return found[1], found[2] or FIRST


def words(c: psycopg.Connection, lesson_id: str, own: dict, language: str) -> dict | None:
    """The lesson in this language, as a class gets it (classroom/api.py, READ)."""
    return own if (own.get("language") or FIRST) == language else ask("languages.words_of", c, lesson_id, language, stand_in=None)


def heard(c: psycopg.Connection, avatar: str, lesson_id: str, own: dict) -> list[tuple[dict, dict | None]]:
    """(the words, the try in which he has spoken them) for each language: the lesson's own always, the others only if he has spoken them."""
    found = [(own, spoken(c, avatar, lesson_id, own))]
    for x in ask("languages.of_lesson", c, lesson_id, stand_in=[]):
        if not x["own"] and (body := words(c, lesson_id, own, x["language"])) and (told := spoken(c, avatar, lesson_id, body)):
            found.append((body, told))
    return found


def _paths(media: teacher.Media, body: dict, folder: str = "") -> tuple[list[str], dict]:
    """Every file that the class page and the big screen ask for in this lesson. folder: where his service has spoken it."""
    look = media.look()
    script = teacher.script(body, look, media, [], folder)
    named = [*look["clips"].values(), *look["poses"].values()]
    if folder and not script["own_lesson"]:
        named += [folder + "lesson.json", *script["sayings"].values(), *(s.removesuffix(".wav") + ".json" for s in script["sayings"].values())]
    if script["own_lesson"]:
        folder = look["lesson"].rsplit("/", 1)[0] + "/"
        named += [look["lesson"], folder + "speaking.json", *look["sayings"].values(), *(s.removesuffix(".wav") + ".json" for s in look["sayings"].values())]
    named += [s["audio"] for s in script["steps"]] + [f["file"] for f in script["films"]] + [script["not_sure"]["audio"]]
    named += [a for q in script["questions"] for a in (q["ready_audio"], q["then_audio"], *q["audio"])]
    named += [n.rsplit("/", 1)[0] + "/clip.json" for n in look["clips"].values()]  # where the tip of his pen is in a clip in which he writes
    return [p for p in dict.fromkeys(named) if p and media.path(p) is not None], script


def packages(c: psycopg.Connection, lessons: list) -> list[Package]:
    avatars = [x["trainer_id"] for x in c.execute("select trainer_id from core.avatar where active order by name").fetchall()]
    out = []
    for row in c.execute("select id::text as id, title, body from core.lesson where id = any(%s) and state = 'approved' order by title", (lessons,)).fetchall():
        for avatar in avatars:
            media, named, written, scripts = teacher.Media(avatar), [], [(ABOUT, about(avatar))], []
            for body, told in heard(c, avatar, row["id"], row["body"]):
                paths, script = _paths(media, body, told["folder"] if told else "")
                named += paths
                scripts.append(script)
                if told and not script["own_lesson"]:
                    written.append((f"{told['folder']}state.json", state(told, body)))
            if not named:
                continue  # nothing of this avatar lies here: the class shows the board and the words
            files = [File(path=p, bytes=len(text), sha256=hashlib.sha256(text).hexdigest()) for p, text in written]
            for p in dict.fromkeys(named):  # his pictures and clips are the same in every language
                real = media.path(p)
                files.append(File(path=p, bytes=(s := real.stat()).st_size, sha256=_sum(str(real), s.st_size, s.st_mtime_ns)))
            own = scripts[0]
            out.append(Package(lesson_id=row["id"], title=row["title"], avatar=avatar, files=files, own_voice=own["voice"] == "own", films=len(own["films"]),
                               languages=[x["language"] for x in scripts if x["voice"]]))
    return out


def made(c: psycopg.Connection, avatar: str, path: str) -> bytes | None:
    """The two files that are written for a box: about him, and about a lesson that his service has spoken. None: it is a file of his folder."""
    if path == ABOUT:
        return about(avatar)
    if not (of := lesson_of(path)) or not re.fullmatch(r"school/[^/]+/try-[0-9]{1,4}/state\.json", path):
        return None
    row = c.execute("select body from core.lesson where id = %s and state = 'approved'", (of[0],)).fetchone()
    body = row and words(c, of[0], row["body"], of[1])
    told = body and spoken(c, avatar, of[0], body)
    return state(told, body) if told else b"{}"


def file(avatar: str, path: str) -> Path | None:
    try:
        return teacher.Media(avatar).path(path)
    except ValueError:
        return None
