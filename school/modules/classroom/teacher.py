"""The avatar in front of the class, behind one small interface (docs/school/CONTRACTS.md, section 3): start, pause, go on, stop, mute, say, one step back, ask.

Two versions:
- `Practice`: the stand-in. The lesson plays by the clock of the session (the screens play it), and questions are answered through `knowledge.answer`.
- `Module1`: the service of module 1 (trainer/, port 8788, trainer/service/lessons.py). It speaks the lesson beforehand (voice.py), every other sentence at once, and it
  hears a spoken question; its live face comes through bridge.py. What he answers comes from the lesson and the school's books in both.

In both, Eitan is seen and heard with the pictures, clips and voice of module 1. They lie in its private folder and come through this service (`Media`), never from git.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import socket
import threading
import time
import uuid
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Protocol
from urllib.parse import urlsplit

import httpx

from school.offers import ask, there

log = logging.getLogger("school.classroom")

# What a lesson step shows of him: the first movement that module 1 has finished and not sent back, else a still pose of his.
MOVES = {"lesson.start": ["talk_open", "wait_1"], "lesson.end": ["talk_open", "wait_1"], "ask.class": ["ask_1", "talk_open"], "board.write": ["write2_1"],
         "board.underline": ["write2_1"], "board.point": ["point_2"], "board.circle": ["point_2"], "board.show": ["point_2"], "board.new_page": ["wait_1"]}
TALK = ["talk_open", "wait_1"]
POSES = {"board.write": "write2", "board.underline": "write2", "board.point": "aside", "board.circle": "aside", "board.show": "aside"}
# The moments without a lesson step: he listens, waits, or steps aside for the human teacher.
STILL = {"listen": (["listen_3"], "ready"), "wait": (["wait_1"], "ready"), "aside": ([], "aside")}
# Seconds between two sentences and after the last one. After a question to the class the lesson says itself how long he waits. So module 1 plays it, and so he was filmed.
REST, END = 0.35, 1.0
SAME = 0.1  # a film of a sentence fits a sound that is as long as this, in seconds: with another sound his lips would not fit
SHOWN = re.compile(r"^(poses|clips|lesson|cutouts|school)/[\w./-]+\.(png|webp|jpg|mp4|wav|mp3|json)$")
STAND_IN = {"kind": "about the lesson", "sure": False, "sentences": [], "side_note": "", "sources": []}


def trainer_data() -> Path:
    """The private folder of module 1 on this PC (trainer/settings.py: data)."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def trainer_url() -> str:
    return os.environ.get("TRAINER_URL") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}"


YES, NO = 20.0, 2.0  # seconds: so long it holds that his service is there, and that it is not. A no only for a moment: it may have started since, or a busy PC let it answer too late
HUNG = 5.0  # seconds: so long a service that is there and does not answer is not asked again what he can
_alive: dict[str, tuple[float, bool]] = {}  # by address: when somebody looked, and what he found
_looking: dict[str, threading.Lock] = {}  # by address: held by the one who looks now
_tips: dict[str, tuple[float, dict]] = {}
_heads: dict[str, dict] = {}  # by avatar: where his head is in each pose, for his live face


def alive() -> bool:
    """Whether the service of module 1 answers on this PC. On Windows a port where nobody listens takes up to a second to say no: so one looks, and all others take what was known last."""
    url = trainer_url()
    known, holds = _alive.get(url), lambda one: one is not None and time.monotonic() - one[0] < (YES if one[1] else NO)
    if holds(known):
        return known[1]
    look = _looking.setdefault(url, threading.Lock())
    if not look.acquire(blocking=known is None):  # nothing known yet: then there is nothing to go on with, and it is a third of a second
        return known[1]
    try:
        if holds(before := _alive.get(url)):
            return before[1]
        part = urlsplit(url)
        try:
            socket.create_connection((part.hostname, part.port or 80), timeout=0.3).close()
            now = True
        except OSError:
            now = False
        newer = _alive.get(url)
        if newer and newer is not before:  # a slow look never takes the place of what was found while it looked
            return newer[1]
        _alive[url] = (time.monotonic(), now)
        return now
    finally:
        look.release()


class Media:
    """Pictures, clips, sounds and the lesson of an avatar of module 1: from its service if it answers, else straight from its private folder on this PC.
    Only what a screen shows: poses, clips, the finished lesson. Never the photos, the consent form or the voices to choose from."""

    def __init__(self, trainer_id: str) -> None:
        if not re.fullmatch(r"[a-z0-9-]{1,40}", trainer_id):
            raise ValueError("not the name of an avatar of module 1")
        self.id = trainer_id

    def avatar(self) -> dict | None:
        try:
            if not alive():
                raise httpx.ConnectError("module 1 is not there")
            answer = httpx.get(f"{trainer_url()}/avatars/{self.id}", timeout=0.6)
            if answer.status_code == 200:
                return answer.json()
        except httpx.HTTPError:
            pass
        file = trainer_data() / "avatars" / self.id / "avatar.json"
        try:
            return json.loads(file.read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def path(self, path: str) -> Path | None:
        """The file in the private folder, or None. Only what may be shown, and never outside the folder of the avatar."""
        if not SHOWN.match(path) or ".." in path:
            return None
        folder = (trainer_data() / "avatars" / self.id).resolve()
        file = (folder / path).resolve()
        return file if file.is_file() and folder in file.parents else None

    def remote(self, path: str) -> str | None:
        """The address of the file at the service of module 1, if that one is there and the file may be shown."""
        if not SHOWN.match(path) or ".." in path:
            return None
        try:
            if alive() and httpx.head(f"{trainer_url()}/avatars/{self.id}/files/{path}", timeout=0.4).status_code == 200:
                return f"{trainer_url()}/avatars/{self.id}/files/{path}"
        except httpx.HTTPError:
            pass
        return None

    def read_json(self, path: str) -> dict | None:
        if (file := self.path(path)) is not None:
            try:
                return json.loads(file.read_text("utf-8"))
            except (OSError, ValueError):
                return None
        if address := self.remote(path):
            try:
                return httpx.get(address, timeout=2).json()
            except (httpx.HTTPError, ValueError):
                return None
        return None

    def seconds(self, path: str) -> float:
        """How long a sound of his is. 0: it does not lie on this PC."""
        try:
            with wave.open(str(self.path(path))) as sound:
                return round(sound.getnframes() / sound.getframerate(), 2)
        except (OSError, EOFError, wave.Error, ZeroDivisionError):
            return 0.0

    def sayings(self, lesson: str) -> dict[str, str]:
        """Every sentence that module 1 has already spoken in his voice for this lesson: the words -> the sound."""
        folder = lesson.rsplit("/", 1)[0] + "/spoken"
        out = {}
        for file in sorted((trainer_data() / "avatars" / self.id / folder).glob("*.json")):
            try:
                text = str(json.loads(file.read_text("utf-8")).get("text", ""))
            except (OSError, ValueError, AttributeError):
                continue
            if text and self.path(sound := f"{folder}/{file.stem}.wav") is not None:
                out[text] = sound
        return out

    def films(self, lesson: str) -> list[dict]:
        """The films in which he speaks the sentences of his finished lesson (speaking.json beside it, made by module 1). []: there are none, and the screens show his clips and poses.
        What was sent back and what is only practice stays out; so do the films for another number of cameras than the lesson was filmed with."""
        folder = lesson.rsplit("/", 1)[0] + "/"
        data = self.read_json(folder + "speaking.json") or {}
        try:
            return [{"id": f["id"], "what": f["what"], "file": folder + f["file"], "seconds": f["seconds"], "near": bool(f["near"]), "place": f["place"], "camera": f["camera"],
                     "sentences": [{k: s[k] for k in ("id", "at", "seconds", "text")} for s in f["sentences"]]}
                    for f in data.get("films", []) if f["file"] and f["word"] != "again" and not f["practice"] and data["cameras"] in f["cameras"]]
        except (KeyError, TypeError, AttributeError):
            log.warning("speaking.json of %s is not as expected: his films are left out", self.id)
            return []

    def tips(self, lesson: str) -> dict:
        """Where the point of his pen is in each of his writing poses, on the stage: module 1 has measured it in the pictures. {}: the pages take what poses.json asks for."""
        key, now = f"{self.id} {lesson}", time.monotonic()
        if key in _tips and now - _tips[key][0] < 600:
            return _tips[key][1]
        found: dict = {}
        if lesson and alive():
            try:
                poses = httpx.get(f"{trainer_url()}/avatars/{self.id}/files/{lesson.rsplit('/', 1)[0]}/timeline.json", timeout=2).json().get("poses", {})
                found = {name: p["tip"] for name, p in poses.items() if name.startswith("write") and p.get("tip") and p.get("frame") == [0, -40, 960, 960]}
                _heads[self.id] = {name: p["head"] for name, p in poses.items() if p.get("head")}
            except (httpx.HTTPError, ValueError, KeyError, AttributeError):
                found = {}
            _tips[key] = (now, found)
        return found

    def look(self) -> dict:
        """His clips and poses that may be shown, and what of him is only practice."""
        avatar = self.avatar() or {}
        clips = {m["id"]: m["file"] for m in avatar.get("movements", []) if m.get("file") and m.get("state") == "done" and m.get("word") != "again" and not m.get("practice")}
        poses = {p["id"]: p["file"] for p in avatar.get("poses", []) if p.get("file") and p.get("state") == "done"}
        voice = next((r for r in avatar.get("others", []) if r.get("id") == "voice"), {})
        lesson = next((r for r in avatar.get("others", []) if r.get("id") == "lesson" and r.get("state") == "done" and r.get("file")), None)
        return {"name": avatar.get("name", ""), "ai": avatar.get("person", "ai") == "ai", "clips": clips, "poses": poses, "lesson": lesson["file"] if lesson else "",
                "tips": self.tips(lesson["file"] if lesson else ""), "sayings": self.sayings(lesson["file"]) if lesson else {}, "films": self.films(lesson["file"]) if lesson else [],
                "own_voice": voice.get("state") == "done", "found": bool(avatar), "heads": _heads.get(self.id, {})}


def said_in(body: dict) -> list:
    """Every word that he says and writes in the steps of a lesson."""
    return [[s.get("id"), (s.get("say") or "").split(), [[p.get("say", "").split(), p.get("write", "")] for p in s.get("parts") or []]] for s in body.get("steps", [])]


def finished(media: Media | None, look: dict, body: dict) -> dict | None:
    """The lesson that module 1 has finished for him, if the school's lesson is this one, word for word. A lesson that was changed needs new sounds: voice.py."""
    own = media.read_json(look["lesson"]) if media and look.get("lesson") else None
    return own if own and own.get("id") == body.get("id") and said_in(own) == said_in(body) else None


def script(body: dict, look: dict, media: Media | None, skipped: list[str], spoken: str = "") -> dict:
    """The lesson as the screens play it: each step with its second on the clock, its sound, and what is seen of him. Skipped steps are left out.
    `spoken`: the folder in which his service has spoken this lesson of the school (voice.py)."""
    own, place = finished(media, look, body), look.get("lesson", "")
    filmed_by_him = bool(own)
    if not own and spoken and media:
        own, place = media.read_json(spoken + "lesson.json"), spoken + "lesson.json"
    folder = place.rsplit("/", 1)[0] + "/" if own else ""
    sound = lambda file: folder + file if own and file else ""  # noqa: E731
    theirs = {s["id"]: s for s in (own or {}).get("steps", [])}
    films = look.get("films", []) if filmed_by_him else []
    filmed = {s["id"]: (f, s) for f in films if f["what"] == "speak" for s in f["sentences"]}
    steps, start = [], 0.0
    for step in body.get("steps", []):
        if step["id"] in skipped:
            continue
        mine = theirs.get(step["id"], {})
        seconds = float(mine.get("seconds") or step.get("seconds") or 2)
        parts = mine.get("parts") or step.get("parts") or []
        move = next((m for m in MOVES.get(step["event"], TALK if step["event"].startswith("speak") or step["event"].startswith("lesson") else ["wait_1"]) if m in look["clips"]), "")
        said = step.get("say") or " ".join(p.get("say", "") for p in parts)
        film, sentence = filmed.get(step["id"], (None, None))
        if sentence and (abs(sentence["seconds"] - seconds) > SAME or sentence["text"].split() != said.split()):
            film = None
        if steps and film and steps[-1]["film"] == film["id"]:  # the next sentence of the same film: the pause is the one with which he was filmed
            start = max(steps[-1]["start"] + steps[-1]["seconds"], steps[-1]["start"] + sentence["at"] - steps[-1]["film_at"])
        steps.append({"id": step["id"], "event": step["event"], "say": said, "start": round(start, 3), "seconds": seconds, "film": film["id"] if film else "", "film_at": sentence["at"] if film else 0,
                      "audio": folder + mine["audio"] if own and mine.get("audio") else "", "parts": [{"say": p.get("say", ""), "write": p.get("write", ""), "at": p.get("at", 0), "seconds": p.get("write_seconds", 0)} for p in parts],
                      "line": step.get("line"), "color": step.get("color") or "white", "target": step.get("target", ""), "clip": move,
                      "words": ask("lessons.shown_words", step.get("target", ""), body.get("language", "en"), stand_in="") if step["event"] == "board.show" else "",  # the picture or drawing, for who does not see it
                      "pose": POSES.get(step["event"], "ready")})
        start += seconds + (float(mine.get("wait") or step.get("wait") or 0) + REST if said else 0)
    if steps:
        start = steps[-1]["start"] + steps[-1]["seconds"] + END
    sure = (own or body).get("when_not_sure") or {}
    still = {k: {"clip": next((m for m in moves if m in look["clips"]), ""), "pose": pose} for k, (moves, pose) in STILL.items()}
    notes = {q["id"]: q.get("note", "") for q in body.get("questions", [])}  # the same in simpler words: it stays in the lesson of the school, his recording does not know it
    return {"title": body.get("title", ""), "language": body.get("language", "en"), "direction": body.get("direction", "ltr"), "length": round(start, 3), "steps": steps, "films": films,
            "still": still, "not_sure": {"say": sure.get("say", ""), "audio": folder + sure["audio"] if own and sure.get("audio") else ""},
            # "audio": one sound for each sentence of the answer, in the same order; what he says before and after it has a sound of its own
            "questions": [{"id": q["id"], "question": q["question"], "student": q.get("student") or "", "ready": q.get("ready_sentence") or "", "ready_audio": sound(q.get("ready_sentence_audio")),
                           "answer": q.get("answer", []), "audio": [sound(a) for a in q.get("answer_audio", [])] if own else [], "side_note": q.get("side_note", ""),
                           "then": q.get("then") or "", "then_audio": sound(q.get("then_audio")), "note": q.get("note") or notes.get(q["id"], ""),
                           "seconds": q.get("seconds", 0), "about": q.get("about", "the lesson")} for q in (own or body).get("questions", [])],
            "own_lesson": filmed_by_him, "sayings": look.get("sayings", {}) if filmed_by_him or not own else media.sayings(place),
            # whose voice it is: "own", "practice" (a stand-in speaks), or "": nobody speaks, the class reads what he says
            "voice": "" if not own or not any(s["audio"] for s in steps) else "practice" if (own.get("practice_voice") if not filmed_by_him else not look.get("own_voice")) else "own"}


@dataclass
class Asked:
    """A question as the avatar gets it. `name`: only when the student signed in or the teacher said yes (PDF 6.2); otherwise the avatar does not say a name."""
    id: str
    session: str
    text: str
    way: str
    language: str = "en"
    name: str = ""
    step: str = ""
    lesson_id: str = ""
    avatar_id: str = ""
    picture: str = ""
    person: str = ""  # the student who asks: how he explains to this one comes from module 6 (reports.teach), and never leaves this PC
    level: float = 0.5  # how much he explains: the office of the school chooses it (manner.py)


@dataclass
class Reply:
    sentences: list[str]
    sure: bool
    heard: str = ""
    ready: str = ""
    audio: list[str] = field(default_factory=list)
    """Sounds of his own voice, as paths in his folder: the first one belongs to the first sentence, and so on. Empty: the sentences are shown, not spoken."""
    ready_audio: str = ""
    greet: bool = True
    """False: nothing friendly before it, because the question has nothing to do with the lesson."""
    student: str = ""
    """The name that stands in `ready` (the student of the sample lesson): only that student may be called so."""
    seconds: float = 0
    side_note: str = ""
    sources: list[str] = field(default_factory=list)
    practice: str = ""
    """What of the answer is only practice, in a few words for the label. "": nothing."""



class Heard(NamedTuple):
    """What the ear understood. `sure`: 0 to 1. `room`: from the microphone of the whole class: "two" spoke at once, the room was as "loud" as the voice, or it was "quiet"; then there is no text."""
    text: str
    sure: float
    room: str = ""


class Teacher(Protocol):
    """Start, stop and the rest reach the avatar's service as the screens hear of them (bridge.py); these calls are for a teacher that keeps something of his own."""

    kind: str

    def start(self, session: str, lesson: dict, at: float) -> None: ...
    def pause(self, session: str, at: float) -> None: ...
    def go_on(self, session: str) -> None: ...
    def stop(self, session: str) -> None: ...
    def mute(self, session: str, on: bool) -> None: ...
    def say(self, session: str, text: str) -> None: ...
    def back(self, session: str, at: float) -> None: ...
    def ask(self, c, question: Asked, lesson: dict) -> Reply | None: ...
    def can(self) -> dict:
        """{"speaks": [languages], "hears": [languages]}: what he can do at once. Empty: what nobody prepared is read and typed."""
    def voice(self, text: str, own: bool = True, pace: float = 1.0, manner: str = "") -> tuple[bytes, float, bool] | None:
        """One sentence: the sound (WAV), its seconds, and whether a stand-in spoke it. `manner`: what the moment adds to the tone, "warm" or "clear" (trainer/live/sentences.py: MANNERS)."""
    def hear(self, sound: bytes, language: str, room: bool = False) -> Heard | None:
        """What was said. None: it cannot hear now. `room`: one microphone for the whole class (trainer/live/room.py looks at it first)."""


NUMBERS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def words(text: str) -> set[str]:
    """"What does 3x mean?" and "What does three x mean?" are the same words: what, does, 3, x, mean."""
    return {NUMBERS.get(w, w) for w in re.findall(r"\d+|[^\W\d_]+", text.lower())} - {"a"}


SMALL = set("why what do does did we you i it is are be the an on in of to from for and that this at with have has must can should he they our your my here so".split())


def prepared(lesson: dict, text: str) -> dict | None:
    """A question that the lesson has prepared, with its answer. The numbers have to be the same: "What does 5x mean?" is another question than the one about 3x."""
    said = words(text)
    best, share = None, 0.0
    for q in lesson.get("questions", []):
        theirs = words(q["question"])
        if not theirs or not said or {w for w in said if w.isdigit()} != {w for w in theirs if w.isdigit()}:
            continue
        both = len(said & theirs) / len(said | theirs)
        if both > share:
            best, share = q, both
    if share >= 0.6 or "why" not in said:
        return best if share >= 0.6 else None
    # "Why do we take five away from both sides?" asks "Why do we have to do it on both sides?" in its own words: it names what the prepared question is about,
    # and nothing that this lesson does not speak of.
    spoken_of = words(" ".join(f"{s['say']} {s.get('line') or ''}" for s in lesson.get("steps", [])))
    for q in lesson.get("questions", []):
        about = words(q["question"]) - SMALL
        if "why" in words(q["question"]) and about and about <= said and said - SMALL - about <= spoken_of | {"subtract", "add", "divide", "remove", "equation"}:
            return q
    return None


def from_the_lesson(lesson: dict, text: str, heard: str = "") -> Reply | None:
    """The lesson's own answer, with his sounds. It was approved together with the lesson, so it goes before the books. The label says that it was prepared."""
    q = prepared(lesson, text)
    if not q:
        return None
    then = [q["then"]] if q.get("then") else []
    sounds = [*q["audio"], *[""] * (len(q["answer"]) - len(q["audio"])), *([q.get("then_audio", "")] if then else [])]
    return Reply([*q["answer"], *then], True, heard=heard, ready=q["ready"], ready_audio=q.get("ready_audio", ""), student=q.get("student", ""), greet=q.get("about", "the lesson") == "the lesson", audio=sounds if any(sounds) else [],
                 seconds=q["seconds"], side_note=q["side_note"], practice="prepared")


def how_for(c, question: Asked) -> dict:
    """How he explains to this student. What the office of the school has chosen (short, in depth) goes before what fits the student best."""
    how = dict(ask("reports.teach", c, question.person, question.lesson_id or None, stand_in={}) or {}) if question.person and there("reports.teach") else {}
    if question.level != 0.5:
        how.pop("level", None)
    return how


class Practice:
    """The stand-in: it holds nothing of its own, and has no voice and no ear. The screens play the lesson by the clock of the session; this answers questions."""

    kind = "practice"

    def start(self, session: str, lesson: dict, at: float) -> None: ...
    def pause(self, session: str, at: float) -> None: ...
    def go_on(self, session: str) -> None: ...
    def stop(self, session: str) -> None: ...
    def mute(self, session: str, on: bool) -> None: ...
    def say(self, session: str, text: str) -> None: ...
    def back(self, session: str, at: float) -> None: ...

    def can(self) -> dict:
        return {}

    def voice(self, text: str, own: bool = True, pace: float = 1.0, manner: str = "") -> tuple[bytes, float, bool] | None:
        return None

    def hear(self, sound: bytes, language: str, room: bool = False) -> Heard | None:
        return None

    def ask(self, c, question: Asked, lesson: dict) -> Reply | None:
        """None: there is no question, because nobody heard it. It goes to the human teacher."""
        if not question.text.strip():
            return None
        if own := from_the_lesson(lesson, question.text):
            return own
        known = ask("knowledge.answer", c, question.text, lesson_id=question.lesson_id or None, language=question.language, avatar_id=question.avatar_id or None,
                    **{"level": question.level, "before": []} | how_for(c, question), stand_in=STAND_IN)
        if known is STAND_IN:
            return Reply([], False, practice="no_knowledge")  # a code: the pages say it in every language
        sentences = [s for s in known.get("sentences", []) if s]  # module 4: what this avatar may know, from the approved books of its sets
        sources = [s if isinstance(s, str) else f"{s.get('book', '')} {s.get('page', '')}".strip() for s in known.get("sources", [])]
        sure = bool(known.get("sure")) and bool(sentences)
        return Reply(sentences, sure, side_note=known.get("side_note", ""), sources=sources, practice="written" if sure else "")


# --- the service of module 1 ---------------------------------------------------------------------------------------------------------------------------------

class Module1(Practice):
    """The service of module 1: his voice for what nobody could prepare, and his ear. What he says is decided here, from the lesson and the school's books; the service only
    speaks and hears. When it is away or hangs, a sentence is read and a question is typed: the class never waits for it. His live face: bridge.py."""

    kind = "module1"

    def __init__(self, trainer_id: str) -> None:
        self.trainer_id = trainer_id
        self.known: tuple[float, dict] = (0.0, {})
        self.looking = threading.Lock()

    def _at(self, what: str) -> str:
        return f"{trainer_url()}/avatars/{self.trainer_id}/{what}"

    def can(self) -> dict:
        known = when, was = self.known
        if when and time.monotonic() - when < (YES if was else HUNG):
            return was
        if not alive():
            return {}  # that is known for a moment only, and so is this
        if not self.looking.acquire(blocking=not when):  # somebody asks already: what was known last
            return was
        try:
            if self.known != known:
                return self.known[1]
            now: dict = {}
            try:
                answer = httpx.get(self._at("class"), timeout=3)
                now = answer.json() if answer.status_code == 200 else {}
            except (httpx.HTTPError, ValueError) as e:
                log.warning("the avatar's service does not answer: %s", type(e).__name__)
            self.known = (time.monotonic(), now)
            return now
        finally:
            self.looking.release()

    def voice(self, text: str, own: bool = True, pace: float = 1.0, manner: str = "") -> tuple[bytes, float, bool] | None:
        try:
            answer = httpx.post(self._at("say"), timeout=12,
                                json={"text": text, "own": own, "pace": min(1.6, max(0.6, pace))} | ({"manner": manner} if manner else {}))  # an older service passes over the word
        except httpx.HTTPError as e:
            log.warning("the avatar's service did not speak: %s", type(e).__name__)
            return None
        if answer.status_code != 200:
            return None
        return answer.content, length_of(answer.content), answer.headers.get("x-practice", "1") != "0"

    def hear(self, sound: bytes, language: str, room: bool = False) -> Heard | None:
        try:
            answer = httpx.post(self._at("hear"), params={"language": language} | ({"room": True} if room else {}), content=sound, timeout=12)
            said = answer.json() if answer.status_code == 200 else None
            return Heard(str(said["text"]).strip()[:500], float(said.get("sure", 1)), str(said.get("room", ""))) if said else None
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("the avatar's service did not hear: %s", type(e).__name__)
            return None


def length_of(wav: bytes) -> float:
    try:
        with wave.open(io.BytesIO(wav)) as sound:
            return round(sound.getnframes() / sound.getframerate(), 2)
    except (EOFError, wave.Error, ZeroDivisionError):
        return 0.0


_module1: dict[str, Module1] = {}


def chosen(trainer_id: str) -> Teacher:
    """CLASSROOM_TEACHER=practice or module1. Without it: module 1 if its service answers for this avatar, else the stand-in."""
    want = os.environ.get("CLASSROOM_TEACHER", "")
    if want == "practice":
        return Practice()
    if want != "module1":
        try:
            # it is there: then a slow answer is waited for. This is asked once, when a lesson is planned, and it holds for the whole lesson
            if not alive() or httpx.get(f"{trainer_url()}/avatars/{trainer_id}", timeout=3).status_code != 200:
                return Practice()
        except httpx.HTTPError:
            return Practice()
    return _module1.setdefault(trainer_id, Module1(trainer_id))


def by_kind(kind: str, trainer_id: str) -> Teacher:
    """SCHOOL_BOX_EAR: a classroom PC with an ear and a voice of its own (school/boxed/speech.py). A lesson that was planned in the school's place without them has them here too."""
    return _module1.setdefault(trainer_id, Module1(trainer_id)) if kind == "module1" or os.environ.get("SCHOOL_BOX_EAR") else Practice()


def of_this_pc(can: dict, language: str) -> dict | None:
    """What a classroom PC tells of its own ear and voice, for the page: whose voice says what nobody recorded, and whether it hears the language of this lesson: "yes", "language" (not this
    one) or "away" (it loads, or Windows does not let it). None: the big service, or none: nothing is said."""
    if can.get("voice") != "this_pc":
        return None
    return {"voice": language in can.get("speaks", []), "ear": "yes" if language in can.get("hears", []) else "away" if language == "en" else "language"}


def new_id() -> str:
    return uuid.uuid4().hex[:12]
