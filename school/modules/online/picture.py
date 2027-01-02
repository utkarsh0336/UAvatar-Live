"""The picture of the AI teacher into the room of a lesson, when the line is LiveKit: one film for all screens instead of a picture for each of them.

His pictures come as JPEG with their words: which sentence, and the second in it (trainer/live/school.py). A film has no such words, and every browser shows his lips by its
own sound. So each picture carries a number, in a strip of light and dark fields under it that survives the packing of a film, and the words go beside it under the same number;
frontend/src/school/modules/online/film.ts puts the two together again and cuts the strip off.

    take(session, words, jpeg)     from the class, for every large picture; at once, whatever happens here
    over(session)                  the lesson has ended

Needs two packages that are not installed (docs/school/papers/ONLINE.md): `livekit`, the part of LiveKit that sends, and `Pillow`, which unpacks a JPEG. Without them, or when
anything here fails, the screens hear nothing on this line and take the own one. WRITTEN AND TRIED WITH STAND-INS ONLY: no film has ever gone through a real LiveKit from here.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import threading
import time
from collections import deque
from typing import Protocol

from . import line, livekit, rooms

log = logging.getLogger("school.online")
FIELDS, STRIP = 20, 32  # fields side by side, and the height of the strip in points: a screen with a weak line gets a quarter of the size and still reads it
AROUND = 65_536  # the numbers begin again after so many pictures: 40 minutes
PACE = 30.0  # pictures a second at most: they come in bundles, a little ahead of the sound, and a film has an even step
WAITING = 250  # pictures in the memory for one class: ten seconds; the oldest go first
AGAIN = 10.0  # seconds until a room that did not open is tried again
QUIET = 60.0  # seconds without a picture: the place in the room is given up until the next one


def fields(n: int) -> list[bool]:
    """Light, dark, sixteen of the number, one that makes the sum even, dark."""
    bits = [bool(n >> k & 1) for k in range(15, -1, -1)]
    return [True, False, *bits, sum(bits) % 2 == 1, False]


def number(light: list[bool]) -> int | None:
    """The number again, or None when a field was lost. The same as `numberOf` in film.ts; both are tried with the same list (tests/test_picture.py)."""
    bits = light[2:18]
    if len(light) != FIELDS or not light[0] or light[1] or light[19] or (sum(bits) % 2 == 1) != light[18]:
        return None
    return sum(1 << (15 - k) for k, on in enumerate(bits) if on)


def strip(n: int, width: int) -> bytes:
    """The rows under the picture, three bytes for a point."""
    f = fields(n)
    return b"".join((b"\xff\xff\xff" if f[x * FIELDS // width] else b"\x00\x00\x00") for x in range(width)) * STRIP


def film(jpeg: bytes, n: int) -> tuple[int, int, bytes]:
    """The picture with its strip: width, height, points. A film wants even numbers."""
    from PIL import Image
    with Image.open(io.BytesIO(jpeg)) as opened:
        picture = opened.convert("RGB")
    w, h = picture.width // 2 * 2, picture.height // 2 * 2
    if (w, h) != picture.size:
        picture = picture.crop((0, 0, w, h))
    return w, h + STRIP, picture.tobytes() + strip(n, w)


class Sender(Protocol):
    async def open(self, url: str, token: str) -> None: ...
    async def show(self, width: int, height: int, points: bytes) -> None: ...
    async def say(self, words: bytes) -> None: ...
    async def close(self) -> None: ...


class Rtc:
    """With the package `livekit` (livekit.rtc). From memory of its public documents."""

    def __init__(self) -> None:
        self.room = self.source = self.size = None

    async def open(self, url: str, token: str) -> None:
        from livekit import rtc
        self.room = rtc.Room()
        await self.room.connect(url, token, rtc.RoomOptions(auto_subscribe=False))

    async def show(self, width: int, height: int, points: bytes) -> None:
        from livekit import rtc
        if self.size != (width, height):  # the first picture, or a card that draws another size
            self.size, self.source = (width, height), rtc.VideoSource(width, height)
            track = rtc.LocalVideoTrack.create_video_track("picture", self.source)
            await self.room.local_participant.publish_track(track, rtc.TrackPublishOptions(
                source=rtc.TrackSource.SOURCE_CAMERA, simulcast=True, video_codec=rtc.VideoCodec.H264, video_encoding=rtc.VideoEncoding(max_framerate=25, max_bitrate=1_500_000)))
        self.source.capture_frame(rtc.VideoFrame(width, height, rtc.VideoBufferType.RGB24, points))

    async def say(self, words: bytes) -> None:
        await self.room.local_participant.publish_data(words, reliable=True, topic="picture")

    async def close(self) -> None:
        if self.room:
            await self.room.disconnect()


SENDER: type[Sender] = Rtc


class Film:
    """One lesson. It lives in the loop of `_Loop`, so a picture is packed and sent without the class waiting for it."""

    def __init__(self, session: str, way: line.LiveKit) -> None:
        self.session, self.way, self.pictures, self.n = session, way, deque(maxlen=WAITING), 0
        self.bell, self.ended, self.last = asyncio.Event(), False, time.monotonic()

    def put(self, words: dict, jpeg: bytes) -> None:
        self.pictures.append((words, jpeg))
        self.bell.set()

    async def run(self) -> None:
        while not self.ended:
            sender = SENDER()
            try:
                name = rooms.name_of(self.session)
                await sender.open(self.way.k.inside.replace("http", "ws", 1), livekit.picture_pass(self.way.k, name))
                await self._send(sender)
            except Exception as e:  # noqa: BLE001 - the screens have the own line
                log.warning("no film for a class, its screens have the own line: %s", type(e).__name__)
                self.pictures.clear()
                if isinstance(e, ImportError):
                    self.ended = True
                else:
                    await asyncio.sleep(AGAIN)
            finally:
                try:
                    await sender.close()
                except Exception:  # noqa: BLE001 - it is gone anyway
                    pass
            if time.monotonic() - self.last > QUIET:
                return

    async def _send(self, sender: Sender) -> None:
        while not self.ended:
            self.bell.clear()
            while self.pictures and not self.ended:
                began = time.monotonic()
                words, jpeg = self.pictures.popleft()
                self.n = (self.n + 1) % AROUND
                width, height, points = await asyncio.to_thread(film, jpeg, self.n)
                await sender.say(json.dumps({"n": self.n} | words, separators=(",", ":"), ensure_ascii=False).encode())
                await sender.show(width, height, points)
                self.last = time.monotonic()
                await asyncio.sleep(max(0.0, 1 / PACE - (self.last - began)))
            if self.ended:
                return
            try:
                await asyncio.wait_for(self.bell.wait(), 5)
            except TimeoutError:
                if time.monotonic() - self.last > QUIET:
                    return


class _Loop:
    """One thread for the films of all classes in this copy of the service, from the first picture on."""

    def __init__(self) -> None:
        self.lock, self.loop, self.films = threading.Lock(), None, {}

    def there(self) -> asyncio.AbstractEventLoop:
        with self.lock:
            if self.loop is None:
                self.loop = asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever, name="online-films", daemon=True).start()
            return self.loop

    def _put(self, session: str, way: line.LiveKit, words: dict, jpeg: bytes) -> None:
        if (one := self.films.get(session)) is None or one.ended:
            if not self._may_begin(session):
                return
            one = self.films[session] = Film(session, way)
            one.task = self.loop.create_task(self._live(session, one))
        one.put(words, jpeg)

    def _may_begin(self, session: str) -> bool:
        ended = self.films.get(session)
        return ended is None or time.monotonic() - ended.last > AGAIN

    async def _live(self, session: str, one: Film) -> None:
        await one.run()
        if self.films.get(session) is one and not one.ended:
            self.films.pop(session)

    def _over(self, session: str) -> None:
        if one := self.films.pop(session, None):
            one.ended = True
            one.bell.set()


LOOP = _Loop()


def take(session: str, words: dict, jpeg: bytes) -> None:
    try:
        way = line.line()
        if way is line.OWN or words.get("small"):  # the film has small sizes of its own
            return
        LOOP.there().call_soon_threadsafe(LOOP._put, str(session), way, words, jpeg)
    except Exception:  # noqa: BLE001 - the class never feels this
        log.exception("a picture did not get into the film")


def over(session: str) -> None:
    if LOOP.loop:
        LOOP.loop.call_soon_threadsafe(LOOP._over, str(session))
