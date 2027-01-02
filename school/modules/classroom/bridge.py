"""From the avatar's service to the screens of a class: the sentences that nobody could prepare, in his voice, and his live face (modules 2 and 1).

His voice: `voiced(...)` gives each sentence without a sound an address, live/<id>.wav, and has it spoken at once, one after the other. A screen that asks for it waits until
it is there (`sound`). The sounds live in the memory of this service and go with the class; nothing of them is written down. Without a voice the class reads the sentence.

His face: `join(...)` opens one line to `WS /avatars/{id}/class` of his service for each running class. The line listens in the class like a screen: every start, stop, step
back and answer reaches him in the same order as the screens. His pictures go to every screen that wants them (live.push). When the line or the face is away, the screens
show his films, clips and pictures, and the line tries again every few seconds while the class runs.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from school import db
from school.offers import ask
from school.people import Person

from . import live, teacher

log = logging.getLogger("school.classroom")
LIVE = "live/"
MOST = 120  # sounds of one class in memory: about 40 MB at most
AGAIN = 5.0  # seconds: so long after a lost line it is opened again
THERE = 20.0  # seconds: so often the machines hear that somebody looks at this class; a rented card whose class is silent ends
LOOK = 10.0  # seconds: so often a class without a live face looks whether one is ready now, or ready at another place
PATIENCE = 15.0  # seconds that a screen waits for a sound that is being made


# --- his voice ------------------------------------------------------------------------------------------------------------------------------------------------

@dataclass
class Sound:
    text: str
    wav: bytes = b""
    seconds: float = 0.0
    practice: bool = True
    ready: threading.Event = field(default_factory=threading.Event)


_sounds: dict[str, OrderedDict[str, Sound]] = {}
_lock = threading.Lock()


def voiced(avatar: teacher.Teacher, session: str, parts: list[dict], language: str, own: bool = True, pace: float = 1.0, manner: str = "") -> list[dict]:
    """The sentences, each with a sound where a voice can read this language. It returns at once: the sounds are made in the background, the first sentence first."""
    open_ = [p for p in parts if not p.get("audio") and p["text"].strip()]
    if not open_ or language not in avatar.can().get("speaks", []):
        return parts
    work: list[Sound] = []
    out = []
    with _lock:
        kept = _sounds.setdefault(str(session), OrderedDict())
        for p in parts:
            if p in open_:
                id = uuid.uuid4().hex[:16]
                kept[id] = sound = Sound(p["text"])
                work.append(sound)
                p = p | {"audio": f"{LIVE}{id}.wav"}
            out.append(p)
        while len(kept) > MOST:
            kept.popitem(last=False)

    def speak() -> None:
        for s in work:
            try:
                if made := avatar.voice(s.text, own=own, pace=pace, manner=manner):
                    s.wav, s.seconds, s.practice = made
            except Exception:  # noqa: BLE001 - one sentence without a sound is read
                log.exception("a sentence could not be spoken")
            finally:
                s.ready.set()
    threading.Thread(target=speak, daemon=True).start()
    return out


def _of(session: str, path: str) -> Sound | None:
    return _sounds.get(str(session), {}).get(path.removeprefix(LIVE).removesuffix(".wav")) if path.startswith(LIVE) else None


def sound(session: str, path: str, patience: float = PATIENCE) -> bytes | None:
    """The sound of one sentence, for a screen. None: there is none, and the screen shows the sentence for as long as one reads it."""
    found = _of(session, path)
    return (found.wav or None) if found and found.ready.wait(patience) else None


def seconds(session: str, parts: list[dict], patience: float = 0.0) -> tuple[list[dict], bool]:
    """The sentences with the length of each live sound that is there by now, and whether all are there. One that could not be spoken loses its address."""
    end, all_, out = time.monotonic() + patience, True, []
    for p in parts:
        if (p.get("audio") or "").startswith(LIVE):
            s = _of(session, p["audio"])
            if s is None:
                p = p | {"audio": ""}  # this service was started again since then
            elif not s.ready.wait(max(0.0, end - time.monotonic())):
                all_ = False
            else:
                p = p | ({"seconds": s.seconds} if s.wav else {"audio": ""})
        out.append(p)
    return out, all_


def practised(session: str, parts: list[dict]) -> bool:
    """Whether a stand-in spoke one of these sentences."""
    return any(s.practice for p in parts if (s := _of(session, p.get("audio") or "")) and s.wav)


def over(session: str) -> None:
    """The class has ended: his line is closed, and the sounds are gone."""
    with _lock:
        _sounds.pop(str(session), None)
        line = _lines.pop(str(session), None)
    if line:
        line.close()
    ask("online.over", str(session), stand_in=None)


# --- the line ------------------------------------------------------------------------------------------------------------------------------------------------

class Line:
    """One WebSocket to the service of module 1, in plain Python (wsproto). A thread reads; `on(words, content)` gets every message, with the picture that follows it."""

    def __init__(self, address: str, on: Callable[[dict, bytes], None], timeout: float = 2.0) -> None:
        from wsproto import ConnectionType, WSConnection
        from wsproto.events import Request
        part = urlsplit(address)
        self.on, self.open, self.lock, self.lock_answer = on, False, threading.Lock(), threading.Lock()  # a sound follows its own words
        self.sock = socket.create_connection((part.hostname, part.port or 80), timeout=timeout)
        try:
            self.ws = WSConnection(ConnectionType.CLIENT)
            self.sock.sendall(self.ws.send(Request(host=f"{part.hostname}:{part.port or 80}", target=part.path)))
            self._accept(timeout)
        except BaseException:
            self.sock.close()
            raise
        self.sock.settimeout(None)
        threading.Thread(target=self._read, daemon=True).start()

    def _accept(self, timeout: float) -> None:
        from wsproto.events import AcceptConnection, RejectConnection
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not (data := self.sock.recv(65536)):
                break
            self.ws.receive_data(data)
            for event in self.ws.events():
                if isinstance(event, AcceptConnection):
                    self.open = True
                    return
                if isinstance(event, RejectConnection):
                    raise ConnectionError("the avatar's service refused the class")
        raise TimeoutError("the avatar's service did not answer")

    def send(self, message: dict | bytes) -> None:
        from wsproto.events import Message
        with self.lock:
            self.sock.sendall(self.ws.send(Message(data=message if isinstance(message, bytes) else json.dumps(message))))

    def _read(self) -> None:
        from wsproto.events import BytesMessage, CloseConnection, TextMessage
        text, content, words = "", b"", None
        try:
            while data := self.sock.recv(262144):
                self.ws.receive_data(data)
                for event in self.ws.events():
                    if isinstance(event, TextMessage):
                        text += event.data
                        if event.message_finished:
                            words, text = json.loads(text), ""
                            if words.get("type") != "face":
                                self.on(words, b"")
                    elif isinstance(event, BytesMessage):
                        content += bytes(event.data)
                        if event.message_finished:
                            if words:
                                self.on(words, content)
                            content = b""
                    elif isinstance(event, CloseConnection):
                        return
        except (OSError, ValueError):
            pass
        finally:
            self.open = False
            self.on({"type": "gone"}, b"")

    def close(self) -> None:
        from wsproto.events import CloseConnection
        try:
            with self.lock:
                self.sock.sendall(self.ws.send(CloseConnection(code=1000)))
        except Exception:  # noqa: BLE001 - it is closed anyway
            pass
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class InClass:
    """The avatar of one running class. A thread of its own: whatever hangs here, the class does not wait for it."""

    def __init__(self, me: Person, session: str, trainer_id: str) -> None:
        self.me, self.session, self.trainer_id = me, session, trainer_id
        self.bell, self.ended, self.line, self.face = threading.Event(), threading.Event(), None, ""
        self.seen = 0.0  # when the last picture came
        self.looked, self.away, self.told = 0.0, False, 0.0
        self.last = live.newest(me, session)
        live.listen(session, self.bell.set)
        threading.Thread(target=self._work, daemon=True).start()

    def close(self) -> None:
        self.ended.set()
        self.bell.set()
        live.unlisten(self.session, self.bell.set)

    def _work(self) -> None:
        tried = -AGAIN
        while not self.ended.is_set():
            try:
                if (self.line is None or not self.line.open) and time.monotonic() - tried >= AGAIN:
                    tried = time.monotonic()
                    self._open()
                elif (not self.face or self.away) and time.monotonic() - self.looked >= LOOK and self._moved():
                    self._open()
                elif self.face and not self.away and time.monotonic() - self.told >= THERE and live.watched(self.session):
                    self.told = time.monotonic()
                    with db.school(self.me) as c:
                        ask("machines.wanted", c, self.session, stand_in=None)
                # without a line what was said meanwhile is over by the time it is back: it begins with the clock of that moment
                for m in live.since(self.me, self.session, self.last, "board"):
                    self.last = m["n"]
                    if self.line and self.line.open:
                        self._tell(m)
            except (OSError, TimeoutError) as e:
                log.info("the line to the avatar's service is away: %s", e)
            except Exception:  # noqa: BLE001 - the class goes on without his face
                log.exception("the avatar's line stumbled")
            self.bell.wait(0.5)
            self.bell.clear()
        if self.line:
            self.line.close()

    def _moved(self) -> bool:
        """A rented machine needs minutes until his face is ready, and a class does not wait for it: he gets his face in the middle of the lesson."""
        self.looked = time.monotonic()
        if not live.watched(self.session):  # nobody is there: nobody asks for a card
            return False
        with db.school(self.me) as c:
            return face_of(c, self.session) not in ("", self.face)

    def _open(self) -> None:
        from . import api
        if self.line:
            self.line.close()
        self.away, self.looked = False, time.monotonic()
        with db.school(self.me) as c:
            row = c.execute(f"{api.READ} where s.id = %s", (self.session,)).fetchone()
            if not row or row["state"] == "ended":
                self.ended.set()
                return
            self.face = face_of(c, self.session)
        line = Line(teacher.trainer_url().replace("http", "ws", 1) + f"/avatars/{self.trainer_id}/class", self._came)
        line.send({"type": "hello", "face": self.face, "small": True})
        self.line = line
        self._plan(row)

    def _plan(self, row: dict) -> None:
        from . import api
        if self.face:
            made = api.the_script(row)
            self.line.send({"type": "plan", "folder": "", "mood": (row["body"] or {}).get("mood") or "cheerful",
                            "sounds": [{"id": s["id"], "file": s["audio"], "at": s["start"], "seconds": s["seconds"], "expression": LOOKS.get(s["event"], "")} for s in made["steps"] if s["audio"]]})
        self._clock(api.clock(row).model_dump(), row["state"])

    def _clock(self, clock: dict, state: str = "running") -> None:
        self.line.send({"type": "clock", "t": clock["t"], "playing": clock["playing"] and state == "running", "wait": clock.get("wait", 0), "rate": clock.get("rate", 1)})

    def _tell(self, m: dict) -> None:
        from . import api
        data = m["data"]
        if m["kind"] == "state":
            if data["state"] != "running":
                self.line.send({"type": "hush"})
            self._clock(data["clock"], data["state"])
        elif m["kind"] == "clock":
            self._clock(data)
        elif m["kind"] == "script":
            with db.school(self.me) as c:
                self._plan(c.execute(f"{api.READ} where s.id = %s", (self.session,)).fetchone())
        elif m["kind"] == "answer" and self.face and m.get("age", 0) < 2:
            self.line.send({"type": "hush"})
            threading.Thread(target=self._answer, args=(data, self.line), daemon=True).start()

    def _answer(self, data: dict, line: Line) -> None:
        """The sentences one after the other, each as soon as it is spoken."""
        for part in data.get("parts", []):
            audio = part.get("audio") or ""
            words = {"type": "answer", "id": part.get("id") or audio, "expression": part.get("expression", "")}
            try:
                if audio.startswith(LIVE):
                    if wav := sound(self.session, audio):
                        with line.lock_answer:
                            line.send(words)
                            line.send(wav)
                elif audio:
                    line.send(words | {"file": audio})
            except OSError:
                return

    def _came(self, words: dict, content: bytes) -> None:
        if words.get("type") == "face" and content:
            self.seen, self.away = time.monotonic(), False
            live.push(self.session, words, content)
            ask("online.picture", self.session, words, content, stand_in=None)  # for the line that carries one film to everybody; nothing while it is not set
        elif words.get("type") in ("away", "gone"):
            self.away = True
            self.bell.set()


LOOKS = {"lesson.start": "smile", "lesson.end": "smile", "ask.class": "waiting"}
_lines: dict[str, InClass] = {}


def face_of(c, session: str) -> str:  # noqa: ANN001
    """The address of his live face for this class, from the machines (module 15). CLASSROOM_FACE=practice: the drawn stand-in face of his service, which says that it is one."""
    found = ask("machines.face", c, session, stand_in={"state": "none"})
    if found.get("state") == "ready" and found.get("address"):
        return str(found["address"])
    return "practice" if os.environ.get("CLASSROOM_FACE") == "practice" else ""


def join(me: Person, session: str, trainer_id: str) -> None:
    """He is in this class from now on. A second call changes nothing."""
    with _lock:
        if session in _lines and not _lines[session].ended.is_set():
            return
        _lines[session] = InClass(me, session, trainer_id)


def again(me: Person, session: str) -> None:
    """A screen of the teacher opens. If this service was started again in the middle of the lesson, it knows nothing of his face any more: then he comes in again, without a button."""
    if session in _lines:
        return
    try:
        from . import api
        with db.school(me) as c:
            row = c.execute(f"{api.READ} where s.id = %s", (session,)).fetchone()
        if row and row["state"] in ("running", "paused", "taken_over") and row["teacher"] == "module1":
            join(me, session, row["trainer_id"])
    except Exception:  # noqa: BLE001 - the class goes on without his face
        log.exception("his face could not come back into the class")


live.on_open.append(again)


def seen(session: str) -> bool:
    """Whether his live face reached the class in the last two seconds."""
    line = _lines.get(str(session))
    return bool(line) and time.monotonic() - line.seen < 2
