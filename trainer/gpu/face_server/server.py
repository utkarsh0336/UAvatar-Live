"""The face server: one lesson at a time gets the pictures of the live face for the sound that it sends. It listens only on this computer; from outside it is reached
through an SSH tunnel. It starts, stops and rents nothing.

    python trainer/gpu/face_server/server.py <folder of live-face> <folder of live-face-ear> [--port 8803] [--fast all|no-fp8|slow] [--kept <folder>]
    python trainer/gpu/face_server/server.py --drawn [--port 0]                                              for the tests: no graphics card, no face

--fast (or TRAINER_FACE_FAST): the way in which he is drawn, "all" when nothing is said. If it cannot be taken here, the next slower one is, and every lesson hears which one it
has and why (ways.py). --kept: what was compiled is kept there, so that the next start does not compile again. Everything is compiled before the line "ready".

Then TRAINER_FACE=127.0.0.1:8803 for the service. Every message is: length (4 bytes, little endian), one letter, content.

    to the server      I {"expression": id} newline PNG           the starting picture of a mood; {"expression": id, "same_as": other} newline: the same as another
                       B {"turn", "expression"}                   a sentence begins
                       A turn, number (4 bytes each), sound       16 bit, 16 kHz, one channel
                       E {"turn"}                                 that was all of its sound
                       X {"expression"}                           another mood, from the next pictures on, without a jump
                       C {"turn"}                                 this sentence is not wanted any more
    from the server    M {"type": "hello" | "ready" | "turn_done" | "problem", ...}       hello: {"renderer", "side", "way", "why"}
                                                                  turn_done: {"turn", "drawn", "drawing_s", "steps", "late_steps", "slowest_s", "sent", "bytes"}: what the card
                                                                  did, by its own clock. How quickly the pictures arrive says only how quick the line is, when the line is the slower one
                       F turn, number of the picture (4 bytes each), mood, newline, JPEG

The protocol of benchmark/flashhead/pod/fh_stream_server.py, made smaller: between the sentences the pages show the clip of his mood, so there are no idle pictures here.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import ways
from engine import PER_SECOND, SIDE, STEP, Drawn, FlashHead
from PIL import Image

MOST = 32 << 20  # bytes of one message
# Of a JPEG. Measured on the films of this face that the card made on 27 and 29 December 2026: 90 is 37 to 40 kB, 7.6 to 8.3 megabits a second at 25 pictures; 75 is 23 kB and 4.7 to 4.9.
# The line from Modal to the laptop gave 3 to 9 (docs/STATUS.md). 75 is as near to the picture of the card (39 dB) as the H.264 stream of the live calls, which needs 1 megabit and which
# this server does not have: a line under 5 megabits stays too slow for it
QUALITY = 75
WINDOWS = os.name == "nt"


def log(say: str) -> None:
    print(time.strftime("%H:%M:%S"), say, flush=True)


@dataclass
class Turn:
    id: int
    sound: bytearray = field(default_factory=bytearray)
    complete: bool = False


class Lesson:
    """One connection. This thread draws, a second one listens: a stop is heard while a picture is being made. A third one packs and sends: a slow line never holds the drawing back."""

    def __init__(self, line: socket.socket, engine, way: str = "", why: str = "") -> None:
        self.line, self.engine, self.way, self.why = line, engine, way, why
        self.news, self.sending, self.open = threading.Condition(), threading.Lock(), True
        self.pictures: deque[tuple[dict, bytes]] = deque()
        self.turns: deque[Turn] = deque()
        self.unwanted: set[int] = set()
        self.moods: list[str] = []
        self.mood = ""
        self.out: queue.Queue = queue.Queue()

    # --- the line ---
    def send(self, letter: bytes, content: bytes) -> None:
        with self.sending:
            self.line.sendall(struct.pack("<I", len(content) + 1) + letter + content)

    def say(self, type: str, **more) -> None:
        self.send(b"M", json.dumps({"type": type, **more}).encode())

    def _exactly(self, n: int) -> bytes:
        got = bytearray()
        while len(got) < n:
            if not (piece := self.line.recv(min(n - len(got), 1 << 20))):
                raise ConnectionError
            got += piece
        return bytes(got)

    def listens(self) -> None:
        try:
            while True:
                length = struct.unpack("<I", self._exactly(4))[0]
                if not 0 < length <= MOST:
                    raise ConnectionError
                body = self._exactly(length)
                with self.news:
                    self._hears(body[:1], body[1:])
                    self.news.notify_all()
        except (OSError, ValueError, KeyError, struct.error):  # the lesson has ended, or it does not speak this language
            self.end()

    def _hears(self, letter: bytes, content: bytes) -> None:
        if letter == b"I":
            head, _, png = content.partition(b"\n")
            self.pictures.append((json.loads(head), png))
        elif letter == b"A":
            turn = struct.unpack("<I", content[:4])[0]
            for t in self.turns:
                if t.id == turn:
                    t.sound += content[8:]
        elif letter in b"BEXC":
            m = json.loads(content)
            if letter == b"B":
                self.turns.append(Turn(m["turn"]))
                self.mood = m["expression"]
            elif letter == b"X":
                self.mood = m["expression"]
            elif letter == b"E":
                for t in self.turns:
                    t.complete |= t.id == m["turn"]
            else:
                self.unwanted.add(m["turn"])

    def end(self) -> None:
        with self.news:
            self.open = False
            self.news.notify_all()
        try:
            self.line.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    # --- the work ---
    def run(self) -> None:
        threading.Thread(target=self.listens, daemon=True).start()
        try:
            self.say("hello", renderer=self.engine.name, side=SIDE, way=self.way, why=self.why)
            threading.Thread(target=self._sends, daemon=True).start()
            while self.open:
                with self.news:
                    self.news.wait_for(lambda: self.pictures or self.turns or not self.open)
                    picture = self.pictures.popleft() if self.pictures else None
                if not self.open:
                    break
                if picture:
                    self._take(*picture)
                elif self.turns:
                    self._speak(self.turns[0])
        except OSError:
            pass  # the lesson has ended
        except Exception as e:  # noqa: BLE001 - whatever breaks here: the lesson goes on without the live face, and it is said why
            log(f"{type(e).__name__}: {e}")
            try:
                self.say("problem", say=f"The live face stopped: {type(e).__name__}.")
            except OSError:
                pass
        finally:
            self.out.put(None)
            self.end()
            self.line.close()

    def _sends(self) -> None:
        """The pictures of each step in their order, and after the last one of a sentence what the card did for it."""
        sent = many = 0
        try:
            while (work := self.out.get()) is not None:
                turn, k, mood, pictures, did = work
                if did is not None:
                    self.say("turn_done", turn=turn, **did, sent=sent, bytes=many)
                    sent = many = 0
                    continue
                for i, picture in enumerate(pictures):  # the last ones reach a little beyond the sound: they fill the pause after it
                    if turn in self.unwanted or not self.open:
                        break
                    jpeg = cv2.imencode(".jpg", picture[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, QUALITY])[1].tobytes()
                    self.send(b"F", struct.pack("<II", turn, k + i) + mood.encode() + b"\n" + jpeg)
                    sent, many = sent + 1, many + len(jpeg)
        except OSError:  # the lesson has ended
            self.end()
        except Exception as e:  # noqa: BLE001 - as in run(): it is said why, and the lesson goes on without the live face
            log(f"{type(e).__name__}: {e}")
            try:
                self.say("problem", say=f"The live face stopped: {type(e).__name__}.")
            except OSError:
                pass
            self.end()

    def _take(self, about: dict, png: bytes) -> None:
        mood = about["expression"]
        if about.get("same_as"):
            self.engine.same(mood, about["same_as"])
        else:  # the first picture of a lesson begins anew: nothing of the lesson before it, or of another person, goes on moving
            (self.engine.take if self.moods else self.engine.anew)(mood, Image.open(io.BytesIO(png)))
        self.moods.append(mood)
        if not self.pictures:
            self.say("ready", expressions=self.moods)

    def _speak(self, turn: Turn) -> None:
        many, k, took = self.engine.many, 0, []
        size = many * STEP * 2
        while True:
            with self.news:
                self.news.wait_for(lambda: len(turn.sound) >= (k + many) * STEP * 2 or turn.complete or turn.id in self.unwanted or not self.open)
                part, mood = bytes(turn.sound[k * STEP * 2: k * STEP * 2 + size]), self.mood
                if turn.id in self.unwanted or not self.open or not part:
                    break
            self.engine.mood(mood)
            sound, began = np.frombuffer(part.ljust(size, b"\0"), "<i2").astype(np.float32) / 32768, time.perf_counter()
            pictures = self.engine.step(sound)
            took.append(time.perf_counter() - began)
            self.out.put((turn.id, k, mood, pictures, None))
            k += many
        with self.news:
            self.turns.popleft()
            self.unwanted = {t for t in self.unwanted if t >= turn.id}  # this one too: its last pictures may still wait to be sent
        self.out.put((turn.id, 0, "", (), {"drawn": k, "drawing_s": round(sum(took), 3), "steps": len(took), "late_steps": sum(t > many / PER_SECOND for t in took), "slowest_s": round(max(took, default=0), 3)}))


# --- the engine ---
def loaded(v: argparse.Namespace):
    """The engine, and the way that it has. A way that breaks while it loads or compiles: this program begins again with the next one, in the same process number, so that
    nothing of the first one is left on the card. Only the slowest may end the server."""
    way, why = ways.first(v.fast, v.model, v.why)
    pack = None
    try:
        if v.kept:
            log("STEP unpacking")
            pack = ways.Pack(v.kept, ways.belongs_to(v.model, way))
            pack.unpack()
        log("STEP loading")
        engine = FlashHead(v.model, v.ear, fast=way)
        log("STEP warming" if pack and pack.found else "STEP compiling")
        engine.warm()
    except Exception as e:  # noqa: BLE001 - whatever breaks in a faster way: the lesson gets a slower one, and says it
        lower = ways.below(way)
        if lower is None:
            raise
        said = f"{type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}".rstrip(": ")
        log(f"{ways.SAYS[way]}: {said}. The next one: {ways.SAYS[lower]}")
        begin_again(lower, v.why or f"{ways.SAYS[way]}: {said}")
    if pack:
        log("STEP packing")
        pack.keep()
        if pack.said:
            log(f"What was compiled: {pack.said}")
    engine.name = f"{engine.name}, {ways.SAYS[way]}"  # the page and the log of a lesson show it
    return engine, way, why


def begin_again(way: str, why: str) -> None:
    words, skip = [], False
    for w in sys.argv[1:]:
        if not skip and w not in ("--fast", "--why"):
            words.append(w)
        skip = not skip and w in ("--fast", "--why")
    call = [sys.executable, "-X", "utf8", os.path.abspath(__file__), *words, "--fast", way or "slow", "--why", why]
    sys.stdout.flush()
    if WINDOWS:  # no exec there, and no card that is large enough: only so that it ends in an order
        sys.exit(subprocess.call(call))
    os.closerange(3, 4096)  # also the lines to the card
    os.execv(call[0], call)


def words() -> argparse.Namespace:
    a = argparse.ArgumentParser(description="The face server of the Avatar Trainer.")
    a.add_argument("model", type=Path, nargs="?")
    a.add_argument("ear", type=Path, nargs="?")
    a.add_argument("--port", type=int, default=8803)
    a.add_argument("--drawn", action="store_true")
    a.add_argument("--fast", choices=["all", "no-fp8", "slow"], default=os.environ.get("TRAINER_FACE_FAST") or "all")
    a.add_argument("--kept", type=Path)
    a.add_argument("--why", default="", help="written by this program itself when it begins again with a slower way")
    v = a.parse_args()
    if not v.drawn and not (v.model and v.ear):
        a.error("The folders of live-face and live-face-ear are missing.")
    v.fast = "" if v.fast == "slow" else v.fast
    for name in ("model", "ear", "kept"):  # the engine goes into the folder of its code
        if getattr(v, name):
            setattr(v, name, getattr(v, name).resolve())
    return v


def main() -> None:
    v = words()
    engine, way, why = (Drawn(), "drawn", "") if v.drawn else loaded(v)
    with socket.create_server(("127.0.0.1", v.port)) as door:
        log(f"{engine.name}: ready on 127.0.0.1:{door.getsockname()[1]}")
        lesson = work = None
        while True:
            line, _ = door.accept()
            line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if lesson:  # the newest one counts: a page that was loaded again takes the place of the old one
                lesson.end()
                work.join()
            lesson = Lesson(line, engine, way, why)
            work = threading.Thread(target=lesson.run, daemon=True)
            work.start()


if __name__ == "__main__":
    main()
