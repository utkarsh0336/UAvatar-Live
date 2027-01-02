"""The live face: one interface, two versions (PLAN.md, section 9).

    face.start({"neutral": picture, "smile": picture, ...})     the starting picture of each mood; "neutral" has to be there
    for picture in face.speak(sound, begin): ...                the sound of one sentence goes in, pictures come out, each with its time in the sentence
    face.expression("smile")                                    from the next picture on, also in the middle of a sentence
    face.stop()                                                 the sentence that is running ends now, also from another thread
    face.state()                                                what it does, for the page and the log

`ServerFace` is SoulX-FlashHead Model_Pro behind the face server (trainer/gpu/face_server), which needs a large NVIDIA card: TRAINER_FACE names its address.
Everywhere else `PracticeFace` stands in: it moves only the mouth of the still picture with the loudness, and says so on every picture.
"""
from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import socket
import struct
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from PIL import Image

from ..contract.models import Head
from ..video import cv2
from . import head as heads

RATE, PER_SECOND = 16000, 25  # of the sound, 16 bit and one channel; of the pictures
STEP = RATE // PER_SECOND
TAIL = 0.4  # so many seconds of pictures follow after the last word: the mouth closes
WALL = (55, 64, 75)  # the board behind him in the close-up of the page (LIT in player/layers.ts)
SIDE = 768  # pixels of a picture of the stand-in. The real face makes 512
NEUTRAL = "neutral"


@dataclass(frozen=True)
class Picture:
    at: float  # seconds from the beginning of the sentence
    jpeg: bytes
    expression: str
    head: Head | None = None


class Face(Protocol):
    label: str  # what the owner reads beside it; "" for the real one

    def start(self, pictures: dict[str, Image.Image]) -> None: ...
    def speak(self, sound: bytes, begin: float = 0.0) -> Iterator[Picture]: ...
    def expression(self, id: str) -> None: ...
    def stop(self) -> None: ...
    def state(self) -> dict: ...


def on_wall(picture: Image.Image, side: int) -> Image.Image:
    """The starting picture as the face gets it: a square, a cut-out stands before the wall of the close-up."""
    picture = picture.convert("RGBA")
    wall = Image.new("RGBA", picture.size, (*WALL, 255))
    wall.alpha_composite(picture)
    return wall.convert("RGB").resize((side, side), Image.LANCZOS)


# --- the stand-in ---
OPENINGS = 12  # from closed to wide open: so many pictures are drawn once, and then only chosen


def loudness(sound: bytes) -> np.ndarray:
    """For every picture of the sentence how far the mouth is open, 0 to 1. The loud moments of a sentence open it wide, whatever its volume is. It looks as far ahead as
    back, so that the mouth is never late."""
    heard = np.frombuffer(sound[: len(sound) // 2 * 2], "<i2").astype(np.float32) / 32768
    count = -(-len(heard) // STEP)
    if not count:
        return np.zeros(0, np.float32)
    heard = np.pad(heard, (0, count * STEP - len(heard))).reshape(count, STEP)
    loud = np.sqrt((heard**2).mean(axis=1))
    most = max(float(np.percentile(loud, 92)), 0.01)  # a sound without a voice stays quiet
    open_ = np.clip((loud / most - 0.08) / 0.92, 0, 1) ** 0.75
    soft = np.convolve(np.pad(open_, 1, mode="edge"), (0.2, 0.6, 0.2), "valid")
    return soft.astype(np.float32)


def _between(x: np.ndarray, points: np.ndarray) -> np.ndarray:
    """A soft line through these points, for every x. Outside of them it goes on level."""
    order = np.argsort(points[:, 0])
    line = np.interp(x, points[order, 0], points[order, 1])
    return cv2.GaussianBlur(line.astype(np.float32).reshape(1, -1), (0, 0), 2.0).ravel()


SEAM = (78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308)  # where the upper lip meets the lower one, from corner to corner


class Mouth:
    """Opens the mouth of one still picture. Only the lips, the chin and what lies between them move; every other pixel stays."""

    def __init__(self, picture: Image.Image) -> None:
        self.rgb = np.asarray(picture.convert("RGB"), np.float32)
        found = heads.points_of(picture.convert("RGB"))
        self.head = heads.of_points(found[0], picture.width) if found else None
        self.points = found[0][:, :2] if self.head else None

    def opened(self, much: float) -> np.ndarray:
        """`much`: 0 is the picture as it is, 1 the mouth as wide open as when he speaks loudly."""
        if self.points is None or much <= 0:
            return self.rgb.round().astype(np.uint8)
        size = float(np.linalg.norm(self.points[10] - self.points[152]))
        across, low = np.ptp(self.points[[78, 308], 0]), self.points[[78, 308]].mean(axis=0)
        x0, y0 = max(0, int(low[0] - 2.2 * across)), max(0, int(low[1] - 0.14 * size))
        part = np.s_[y0: int(self.points[152, 1] + 0.24 * size), x0: int(low[0] + 2.2 * across)]  # nothing outside of this piece moves
        out = self.rgb.round().astype(np.uint8)
        out[part] = self._opened(self.rgb[part], self.points - (x0, y0), size, much)
        return out

    @staticmethod
    def _opened(rgb: np.ndarray, p: np.ndarray, size: float, much: float) -> np.ndarray:
        h, w = rgb.shape[:2]
        left, right = float(p[78, 0]), float(p[308, 0])
        middle, half = (left + right) / 2, (right - left) / 2
        x, y = np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)[:, None]
        seam = _between(x, p[list(SEAM)])
        u = np.clip(np.abs(x - middle) / (0.93 * half), 0, 1)
        gap = (1 - u**2.2) ** 0.8 * much * 0.075 * size  # the opening is highest in the middle and ends before the corners
        jaw = np.exp(-(((x - middle) / (1.55 * half)) ** 2) / 2 * 1.6) * much * 0.056 * size  # the chin goes down over a wider part
        up, chin = 0.16 * gap, float(p[152, 1])
        # Below the mouth: near the lip its own opening, further down that of the jaw; under the chin nothing moves any more.
        far = np.clip((y - seam) / (0.09 * size), 0, 1)
        lower = (0.84 * gap) * (1 - far) + jaw * far
        fade = np.clip((y - chin - 0.01 * size) / (0.17 * size), 0, 1)
        lower = lower * (1 - fade * fade * (3 - 2 * fade))
        above = np.clip((seam - y) / (0.075 * size), 0, 1)  # the upper lip goes up a little, the nose stays
        shift = np.where(y >= seam, -lower, up * (1 - above * above * (3 - 2 * above)))
        # A pixel of the new picture comes from there. What lies in the opening comes from the lip and is painted over.
        from_y = (y + shift).astype(np.float32)
        from_y = np.where((y >= seam) & (from_y < seam), seam, from_y)
        from_y = np.where((y < seam) & (from_y > seam), seam, from_y).astype(np.float32)
        out = cv2.remap(rgb, np.broadcast_to(x, (h, w)).astype(np.float32), from_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        # The opening: dark, the edge of the upper teeth in the shadow of the lip, the tongue below.
        top, bottom, soft = seam - up, seam + 0.84 * gap, max(1.0, 0.004 * size)
        inside = np.clip((y - top) / soft, 0, 1) * np.clip((bottom - y) / soft, 0, 1) * (gap > 0.6)
        part = np.clip((y - top) / np.maximum(bottom - top, 1), 0, 1)
        dark = np.float32((44, 20, 18)) * (0.75 + 0.5 * part[..., None])
        tongue = np.clip((part - 0.62) / 0.3, 0, 1) * np.clip(1 - (np.abs(x - middle) / (0.62 * half)) ** 2, 0, 1) * min(1.0, 1.4 * much)
        dark = dark + (np.float32((122, 62, 58)) - dark) * (0.75 * tongue)[..., None]
        high = 0.026 * size * min(1.0, 0.3 + much)  # of the teeth that are seen
        teeth = np.clip((top + high - y) / (2.6 * soft), 0, 1) * np.clip(1 - (np.abs(x - middle) / (0.66 * half)) ** 3, 0, 1)
        shade = 0.50 + 0.26 * np.clip((y - top) / max(high, 1), 0, 1)
        dark = dark + (np.float32((214, 200, 184)) * shade[..., None] - dark) * (0.8 * teeth)[..., None]
        inside = cv2.GaussianBlur(np.broadcast_to(inside, (h, w)).astype(np.float32), (0, 0), 0.0022 * size)[..., None]
        return np.clip(out * (1 - inside) + dark * inside, 0, 255).round().astype(np.uint8)


def jpeg(rgb: np.ndarray, quality: int = 88) -> bytes:
    return cv2.imencode(".jpg", rgb[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


@functools.lru_cache(maxsize=40)
def _levels(size: tuple[int, int], pixels: bytes) -> tuple[list[bytes], Head | None]:
    """All openings of one starting picture. They are kept: a page that comes back after a lost line gets them at once."""
    mouth = Mouth(Image.frombytes("RGB", size, pixels))
    return [jpeg(mouth.opened(i / (OPENINGS - 1))) for i in range(OPENINGS)], mouth.head


class PracticeFace:
    label = "Practice face"

    def __init__(self, side: int = SIDE) -> None:
        self.side, self.now = side, NEUTRAL
        self.drawn: dict[str, tuple[list[bytes], Head | None]] = {}
        self.turn, self.sent = 0, 0

    def start(self, pictures: dict[str, Image.Image]) -> None:
        for id, picture in pictures.items():
            seen = on_wall(picture, self.side)
            self.drawn[id] = _levels(seen.size, seen.tobytes())

    def speak(self, sound: bytes, begin: float = 0.0) -> Iterator[Picture]:
        self.turn += 1
        turn, much = self.turn, loudness(sound)
        for k in range(max(0, int(begin * PER_SECOND)), len(much) + round(TAIL * PER_SECOND)):
            if turn != self.turn:
                return
            id = self.now if self.now in self.drawn else NEUTRAL
            levels, head = self.drawn[id]
            self.sent += 1
            yield Picture(k / PER_SECOND, levels[round(float(much[k]) * (OPENINGS - 1)) if k < len(much) else 0], id, head)

    def expression(self, id: str) -> None:
        self.now = id

    def stop(self) -> None:
        self.turn += 1

    def state(self) -> dict:
        return {"face": self.label, "expression": self.now, "moods": sorted(self.drawn), "pictures": self.sent}


# --- the real one ---
def hash_of(picture: Image.Image) -> str:
    return hashlib.sha256(repr(picture.size).encode() + picture.tobytes()).hexdigest()


class ServerFace:
    """Speaks with the face server over one connection: little endian, u32 length, one letter, content (trainer/gpu/face_server/server.py)."""

    label = ""

    def __init__(self, address: str, side: int = 512) -> None:
        host, _, port = address.rpartition(":")
        self.side, self.now, self.turn, self.sent, self.name, self.moods = side, NEUTRAL, 0, 0, "", []
        self.line, self.lock = socket.create_connection((host or "127.0.0.1", int(port)), 10), threading.Lock()
        self.line.settimeout(30)
        self.near = None  # where the face was in the last picture
        self.did: dict = {}  # what the card did for the last sentence, by its own clock: "drawn" pictures in "drawing_s" seconds, and the "bytes" of those that were sent
        self.first: tuple[np.ndarray, Head] | None = None  # the points and the head of the calm starting picture: the head of each other picture is measured against it

    def _send(self, letter: bytes, content: bytes) -> None:
        with self.lock:
            self.line.sendall(struct.pack("<I", len(content) + 1) + letter + content)

    def _exactly(self, n: int) -> bytes:
        got = bytearray()
        while len(got) < n:
            if not (piece := self.line.recv(n - len(got))):
                raise ConnectionError("The face server closed the line.")
            got += piece
        return bytes(got)

    def _next(self) -> tuple[bytes, bytes]:
        body = self._exactly(struct.unpack("<I", self._exactly(4))[0])
        return body[:1], body[1:]

    def start(self, pictures: dict[str, Image.Image]) -> None:
        sent: dict[str, str] = {}
        for id, picture in sorted(pictures.items(), key=lambda p: p[0] != NEUTRAL):
            if first := sent.get(hash_of(picture)):
                self._send(b"I", json.dumps({"expression": id, "same_as": first}).encode() + b"\n")
                continue
            sent[hash_of(picture)] = id
            out, seen = io.BytesIO(), on_wall(picture, self.side)
            if self.first is None and (found := heads.points_of(seen)) and (head := heads.of_points(found[0], seen.width)):
                self.first = found[0] / seen.width, head
            seen.save(out, "PNG")
            self._send(b"I", json.dumps({"expression": id}).encode() + b"\n" + out.getvalue())
        while True:  # the server says when it has taken in every picture
            letter, content = self._next()
            if letter == b"M":
                said = json.loads(content)
                if said["type"] == "hello":
                    self.name = said["renderer"]
                if said["type"] == "problem":
                    raise ConnectionError(said["say"])
                if said["type"] == "ready" and set(said["expressions"]) >= set(pictures):
                    self.moods = said["expressions"]
                    return

    def speak(self, sound: bytes, begin: float = 0.0) -> Iterator[Picture]:
        self.turn += 1
        turn, first = self.turn, max(0, int(begin * PER_SECOND))
        self._send(b"B", json.dumps({"turn": turn, "expression": self.now}).encode())
        part = sound[first * STEP * 2:] + b"\0\0" * round(TAIL * RATE)
        for n, i in enumerate(range(0, len(part), RATE)):  # half a second in one message
            self._send(b"A", struct.pack("<II", turn, n) + part[i: i + RATE])
        self._send(b"E", json.dumps({"turn": turn}).encode())
        while True:
            letter, content = self._next()
            if letter == b"F":
                of, k = struct.unpack("<II", content[:8])
                if of == turn and turn == self.turn:
                    self.sent += 1
                    name, _, picture = content[8:].partition(b"\n")
                    yield Picture((first + k) / PER_SECOND, picture, name.decode(), self._head(picture))
            elif letter == b"M":
                said = json.loads(content)
                if said["type"] == "turn_done" and said["turn"] == turn:
                    self.did = said
                    return

    def _head(self, picture: bytes) -> Head | None:
        image = Image.open(io.BytesIO(picture)).convert("RGB")
        found = heads.points_of(image, self.near) or heads.points_of(image)
        self.near = found[1] if found else None
        head = heads.of_points(found[0], image.width) if found else None
        return heads.moved(found[0] / image.width, *self.first) if head and self.first else head

    def expression(self, id: str) -> None:
        if id != self.now:
            self.now = id
            self._send(b"X", json.dumps({"expression": id}).encode())

    def stop(self) -> None:
        turn, self.turn = self.turn, self.turn + 1
        self._send(b"C", json.dumps({"turn": turn}).encode())

    def state(self) -> dict:
        return {"face": self.name, "expression": self.now, "moods": self.moods, "pictures": self.sent}

    def close(self) -> None:
        self.line.close()


def of_this_device() -> Callable[[], Face]:
    """The face server if its address is named, else the stand-in. A face server speaks with one lesson at a time."""
    address = os.environ.get("TRAINER_FACE", "")
    return (lambda: ServerFace(address)) if address else PracticeFace
