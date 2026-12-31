"""The avatar in front of the class, behind one small interface (docs/school/CONTRACTS.md, section 3): start, pause, go on, stop, mute, say, one step back, ask.

Two versions:
- `Practice`: the stand-in. The lesson plays by the clock of the session (the screens play it), and questions are answered through `knowledge.answer`.
- `Module1`: the service of module 1 (trainer/, port 8788, trainer/contract/openapi.json). Its live lesson `WS /avatars/{id}/live` hears and answers questions.

In both, Eitan is seen and heard with the pictures, clips and voice of module 1. They lie in its private folder and come through this service (`Media`), never from git.
"""
from __future__ import annotations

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
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from school.offers import ask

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
SHOWN = re.compile(r"^(poses|clips|lesson|cutouts)/[\w./-]+\.(png|webp|jpg|mp4|wav|mp3|json)$")
STAND_IN = {"kind": "about the lesson", "sure": False, "sentences": [], "side_note": "", "sources": []}


def trainer_data() -> Path:
    """The private folder of module 1 on this PC (trainer/settings.py: data)."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def trainer_url() -> str:
    return os.environ.get("TRAINER_URL") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}"


_alive: dict[str, tuple[float, bool]] = {}
_tips: dict[str, tuple[float, dict]] = {}


def alive() -> bool:
    """Whether the service of module 1 answers on this PC. Known for 20 seconds: on Windows a port where nobody listens takes up to a second to say no."""
    url = trainer_url()
    when, was = _alive.get(url, (0.0, False))
    if time.monotonic() - when < 20:
        return was
    part = urlsplit(url)
    try:
        socket.create_connection((part.hostname, part.port or 80), timeout=0.3).close()
        now = True
    except OSError:
        now = False
    _alive[url] = (time.monotonic(), now)
    return now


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
                "own_voice": voice.get("state") == "done", "found": bool(avatar)}


def script(body: dict, look: dict, media: Media | None, skipped: list[str]) -> dict:
    """The lesson as the screens play it: each step with its second on the clock, its sound, and what is seen of him. Skipped steps are left out."""
    own = media.read_json(look["lesson"]) if media and look.get("lesson") else None
    if own and own.get("id") != body.get("id"):
        own = None  # his finished lesson is another one: the words of the school's lesson, without his sounds
    folder = look["lesson"].rsplit("/", 1)[0] + "/" if own else ""
    sound = lambda file: folder + file if own and file else ""  # noqa: E731
    theirs = {s["id"]: s for s in (own or {}).get("steps", [])}
    films = look.get("films", []) if own else []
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
                      "pose": POSES.get(step["event"], "ready")})
        start += seconds + (float(mine.get("wait") or step.get("wait") or 0) + REST if said else 0)
    if steps:
        start = steps[-1]["start"] + steps[-1]["seconds"] + END
    sure = (own or body).get("when_not_sure") or {}
    still = {k: {"clip": next((m for m in moves if m in look["clips"]), ""), "pose": pose} for k, (moves, pose) in STILL.items()}
    return {"title": body.get("title", ""), "language": body.get("language", "en"), "direction": body.get("direction", "ltr"), "length": round(start, 3), "steps": steps, "films": films,
            "still": still, "not_sure": {"say": sure.get("say", ""), "audio": folder + sure["audio"] if own and sure.get("audio") else ""},
            # "audio": one sound for each sentence of the answer, in the same order; what he says before and after it has a sound of its own
            "questions": [{"id": q["id"], "question": q["question"], "student": q.get("student") or "", "ready": q.get("ready_sentence") or "", "ready_audio": sound(q.get("ready_sentence_audio")),
                           "answer": q.get("answer", []), "audio": [sound(a) for a in q.get("answer_audio", [])] if own else [], "side_note": q.get("side_note", ""),
                           "then": q.get("then") or "", "then_audio": sound(q.get("then_audio")),
                           "seconds": q.get("seconds", 0), "about": q.get("about", "the lesson")} for q in (own or body).get("questions", [])],
            "own_lesson": bool(own)}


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
    sound: bytes = b""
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

    def length(self) -> float:
        words = len(" ".join([self.ready, *self.sentences]).split())
        return round(self.seconds or max(2.5, words / 2.6), 2)


class Teacher(Protocol):
    kind: str

    def start(self, session: str, lesson: dict, at: float) -> None: ...
    def pause(self, session: str, at: float) -> None: ...
    def go_on(self, session: str) -> None: ...
    def stop(self, session: str) -> None: ...
    def mute(self, session: str, on: bool) -> None: ...
    def say(self, session: str, text: str) -> None: ...
    def back(self, session: str, at: float) -> None: ...
    def ask(self, c, question: Asked, lesson: dict) -> Reply | None: ...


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


class Practice:
    """The stand-in: it holds nothing of its own. The screens play the lesson by the clock of the session; this answers questions."""

    kind = "practice"

    def start(self, session: str, lesson: dict, at: float) -> None: ...
    def pause(self, session: str, at: float) -> None: ...
    def go_on(self, session: str) -> None: ...
    def stop(self, session: str) -> None: ...
    def mute(self, session: str, on: bool) -> None: ...
    def say(self, session: str, text: str) -> None: ...
    def back(self, session: str, at: float) -> None: ...

    def ask(self, c, question: Asked, lesson: dict) -> Reply | None:
        """None: it could not hear the question. The practice teacher has no ear: a spoken question goes to the human teacher."""
        if question.way == "voice":
            return None
        if own := from_the_lesson(lesson, question.text):
            return own
        known = ask("knowledge.answer", c, question.text, lesson_id=question.lesson_id or None, language=question.language, level=question.level, before=[],
                    avatar_id=question.avatar_id or None, stand_in=STAND_IN)
        if known is STAND_IN:
            return Reply([], False, practice="no_knowledge")  # a code: the pages say it in every language
        sentences = [s for s in known.get("sentences", []) if s]  # module 4: what this avatar may know, from the approved books of its sets
        sources = [s if isinstance(s, str) else f"{s.get('book', '')} {s.get('page', '')}".strip() for s in known.get("sources", [])]
        sure = bool(known.get("sure")) and bool(sentences)
        return Reply(sentences, sure, side_note=known.get("side_note", ""), sources=sources, practice="written" if sure else "")


# --- the service of module 1 ---------------------------------------------------------------------------------------------------------------------------------

class Line:
    """One WebSocket to `WS /avatars/{id}/live` of module 1, in plain Python (wsproto). A thread reads what comes and keeps the answers."""

    def __init__(self, address: str, timeout: float = 2.0) -> None:
        from wsproto import ConnectionType, WSConnection
        from wsproto.events import Request
        part = urlsplit(address)
        self.sock = socket.create_connection((part.hostname, part.port or 80), timeout=timeout)
        self.ws = WSConnection(ConnectionType.CLIENT)
        self.sock.sendall(self.ws.send(Request(host=f"{part.hostname}:{part.port or 80}", target=part.path)))
        self.lock, self.answers, self.sounds, self.open = threading.Lock(), {}, {}, False
        self.came = threading.Condition()
        self._accept(timeout)
        self.sock.settimeout(None)
        threading.Thread(target=self._read, daemon=True).start()

    def _accept(self, timeout: float) -> None:
        from wsproto.events import AcceptConnection, RejectConnection
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.ws.receive_data(self.sock.recv(65536))
            for event in self.ws.events():
                if isinstance(event, AcceptConnection):
                    self.open = True
                    return
                if isinstance(event, RejectConnection):
                    raise ConnectionError("module 1 refused the live lesson")
        raise TimeoutError("module 1 did not answer")

    def send(self, message: dict | bytes) -> None:
        from wsproto.events import Message
        with self.lock:
            self.sock.sendall(self.ws.send(Message(data=message if isinstance(message, bytes) else json.dumps(message))))

    def _read(self) -> None:
        from wsproto.events import BytesMessage, CloseConnection, TextMessage
        text, last = "", None
        try:
            while data := self.sock.recv(65536):
                self.ws.receive_data(data)
                for event in self.ws.events():
                    if isinstance(event, TextMessage):
                        text += event.data
                        if event.message_finished:
                            last, text = json.loads(text), ""
                            self._came(last)
                    elif isinstance(event, BytesMessage) and last and last.get("type") == "sound" and event.message_finished:
                        self.sounds.setdefault(last.get("question", ""), []).append(len(event.data))
                    elif isinstance(event, CloseConnection):
                        return
        except (OSError, ValueError):
            pass
        finally:
            self.open = False
            with self.came:
                self.came.notify_all()

    def _came(self, message: dict) -> None:
        with self.came:
            if message.get("type") == "answer":
                self.answers[message["question"]] = message
            elif message.get("type") == "sound" and message.get("question"):
                self.answers.setdefault(f"{message['question']}:sounds", []).append(message)
            self.came.notify_all()

    def wait_answer(self, question: str, seconds: float) -> dict | None:
        end = time.monotonic() + seconds
        with self.came:
            while question not in self.answers and self.open and time.monotonic() < end:
                self.came.wait(max(0.05, end - time.monotonic()))
            return self.answers.pop(question, None)

    def close(self) -> None:
        from wsproto.events import CloseConnection
        try:
            with self.lock:
                self.sock.sendall(self.ws.send(CloseConnection(code=1000)))
        except Exception:  # noqa: BLE001 - it is closed anyway
            pass
        self.sock.close()


class Module1:
    """The service of module 1. Every call returns at once or after a short wait; when that service hangs, the class goes on with the screens (they stop by themselves first)."""

    kind = "module1"

    def __init__(self, trainer_id: str) -> None:
        self.trainer_id = trainer_id
        self.lines: dict[str, Line] = {}

    def _line(self, session: str) -> Line | None:
        line = self.lines.get(session)
        return line if line and line.open else None

    def _send(self, session: str, message: dict) -> None:
        if line := self._line(session):
            try:
                line.send(message)
            except OSError as e:
                log.warning("module 1 lost: %s", e)

    def start(self, session: str, lesson: dict, at: float) -> None:
        address = trainer_url().replace("http", "ws", 1) + f"/avatars/{self.trainer_id}/live"
        try:
            self.lines[session] = Line(address)
            self._send(session, {"type": "hello", "lesson": lesson.get("id", ""), "at": None, "face": False})
        except (OSError, ConnectionError, TimeoutError) as e:
            log.warning("module 1 does not answer: %s", e)

    def pause(self, session: str, at: float) -> None:
        self._send(session, {"type": "pause", "at": {"step": "", "part": 0, "stroke": 0}})

    def go_on(self, session: str) -> None:
        self._send(session, {"type": "go_on"})

    def stop(self, session: str) -> None:
        self._send(session, {"type": "bye"})
        if line := self.lines.pop(session, None):
            line.close()

    def mute(self, session: str, on: bool) -> None:
        """The contract of module 1 has no mute yet: the screens are silent by themselves."""

    def say(self, session: str, text: str) -> None:
        """The contract of module 1 has no `say` yet: the screens show the sentence."""

    def back(self, session: str, at: float) -> None:
        self._send(session, {"type": "back"})

    def ask(self, c, question: Asked, lesson: dict) -> Reply | None:
        """A written question is answered here at once, from the lesson or from the same books: module 1 would need seconds for it, and its sound does not reach the
        screens yet. A spoken one it has to hear."""
        line = self._line(question.session) if question.sound else None
        if not line:
            return Practice().ask(c, question, lesson)
        at = {"step": question.step or "", "part": 0, "stroke": 0}
        try:
            line.send({"type": "question", "id": question.id, "at": at, "sound": "begins"})
            for i in range(0, len(question.sound), 32000):
                line.send(question.sound[i:i + 32000])
            line.send({"type": "question", "id": question.id, "at": at, "sound": "ends"})
        except OSError:
            return Practice().ask(c, question, lesson)
        answer = line.wait_answer(question.id, 12.0)
        if answer is None:
            return Reply([], False, heard=question.text, practice="module1_late")
        line.answers.pop(f"{question.id}:sounds", None)
        heard, sure = answer.get("heard", ""), bool(answer.get("sure"))
        return from_the_lesson(lesson, heard, heard) or Reply(answer.get("sentences", []), sure, heard=heard, sources=answer.get("sources", []), practice="written" if sure else "")


_module1: dict[str, Module1] = {}


def chosen(trainer_id: str) -> Teacher:
    """CLASSROOM_TEACHER=practice or module1. Without it: module 1 if its service answers for this avatar, else the stand-in."""
    want = os.environ.get("CLASSROOM_TEACHER", "")
    if want == "practice":
        return Practice()
    if want != "module1":
        try:
            if not alive() or httpx.get(f"{trainer_url()}/avatars/{trainer_id}", timeout=0.5).status_code != 200:
                return Practice()
        except httpx.HTTPError:
            return Practice()
    return _module1.setdefault(trainer_id, Module1(trainer_id))


def by_kind(kind: str, trainer_id: str) -> Teacher:
    return _module1.setdefault(trainer_id, Module1(trainer_id)) if kind == "module1" else Practice()


def new_id() -> str:
    return uuid.uuid4().hex[:12]
