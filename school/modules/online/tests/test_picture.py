"""His picture as one film. Without the two packages that are not installed: their places are taken by made-up ones, so this proves the order and the numbers, and no film."""
from __future__ import annotations

import asyncio
import json
import sys
import time
import types

import pytest

from school.modules.online import livekit, picture, rooms

from .conftest import do  # noqa: F401


def test_a_number_survives_its_strip():
    for n in (0, 1, 2, 255, 256, 40_000, 65_535):
        assert picture.number(picture.fields(n)) == n
        row = picture.strip(n, 512)
        assert len(row) == 512 * 3 * picture.STRIP
        middle = [row[int((f + 0.5) * 512 / picture.FIELDS) * 3] > 127 for f in range(picture.FIELDS)]
        assert picture.number(middle) == n
    broken = picture.fields(77)
    broken[9] = not broken[9]
    assert picture.number(broken) is None and picture.number([True] * 20) is None and picture.number([]) is None


class Sent:
    """Instead of the package `livekit`."""

    def __init__(self) -> None:
        self.opened, self.words, self.shown, self.closed, self.shut = [], [], 0, 0, False

    async def open(self, url, token):
        self.opened.append((url, token))
        while self.shut:
            await asyncio.sleep(0.005)

    async def show(self, width, height, points):
        self.shown += 1

    async def say(self, words):
        self.words.append(json.loads(words))

    async def close(self):
        self.closed += 1


@pytest.fixture
def sent(monkeypatch):
    one = Sent()
    monkeypatch.setattr(picture, "SENDER", lambda: one)
    monkeypatch.setattr(picture, "film", lambda jpeg, n: (512, 544, b""))
    return one


def until(what, seconds=5.0):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not happen"
        time.sleep(0.01)


def test_the_pictures_go_in_order_and_in_an_even_step(client, as_, runs, kit, sent):
    sent.shut = True  # the room does not open: whoever waited for the film would stand here for ever, on a full PC and on a quiet one
    for n in range(30):
        picture.take(runs["id"], {"sound": "a", "at": n / 25}, b"jpeg")
        picture.take(runs["id"], {"sound": "a", "at": n / 25, "small": True}, b"jpeg")
    assert sent.shown == 0, "the class does not wait for it"
    began, sent.shut = time.monotonic(), False
    until(lambda: sent.shown == 30)
    assert time.monotonic() - began > 0.7, "a film has an even step"
    assert [w["at"] for w in sent.words] == [n / 25 for n in range(30)] and [w["n"] for w in sent.words] == list(range(1, 31))
    said = livekit.read(livekit.keys(), sent.opened[0][1])
    assert said["video"]["room"] == rooms.name_of(runs["id"]) and said["video"]["canSubscribe"] is False and sent.opened[0][0].startswith("ws://127.0.0.1:")
    picture.over(runs["id"])
    until(lambda: sent.closed == 1)


def test_on_the_own_line_nothing_happens(client, as_, runs, sent):
    picture.take(runs["id"], {"sound": "a", "at": 0}, b"jpeg")
    time.sleep(0.1)
    assert not sent.opened


def test_without_the_packages_the_class_goes_on(client, as_, runs, kit, monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "livekit", None)
    for n in range(3):
        picture.take(runs["id"], {"sound": "a", "at": n}, b"jpeg")
    until(lambda: "its screens have the own line" in caplog.text)
    assert "ModuleNotFoundError" in caplog.text and "eyJ" not in caplog.text
    picture.over(runs["id"])


def test_what_is_asked_of_the_package(monkeypatch):
    """Only the order of the calls, with a made-up package: whether the real one has these names is not checked here."""
    done = []
    note = lambda name, back=None: lambda *a, **k: (done.append(name), back)[1]

    async def later(name):
        done.append(name)
    here = types.SimpleNamespace(publish_track=lambda *a: later("track"), publish_data=lambda *a, **k: later(f"words {k['topic']} {k['reliable']}"))
    room = types.SimpleNamespace(connect=lambda *a: later("connect"), disconnect=lambda: later("disconnect"), local_participant=here)
    rtc = types.SimpleNamespace(Room=lambda: room, RoomOptions=note("options"), VideoSource=note("source", types.SimpleNamespace(capture_frame=note("frame"))), VideoFrame=note("points"),
                                LocalVideoTrack=types.SimpleNamespace(create_video_track=note("film")), TrackPublishOptions=note("how"), VideoEncoding=note("rate"),
                                TrackSource=types.SimpleNamespace(SOURCE_CAMERA=1), VideoCodec=types.SimpleNamespace(H264=1), VideoBufferType=types.SimpleNamespace(RGB24=1))
    monkeypatch.setitem(sys.modules, "livekit", types.SimpleNamespace(rtc=rtc))

    async def once():
        one = picture.Rtc()
        await one.open("ws://x", "pass")
        for _ in range(2):
            await one.say(b"{}")
            await one.show(512, 544, b"")
        await one.close()
    asyncio.run(once())
    assert done.count("connect") == done.count("track") == done.count("disconnect") == 1 and done.count("frame") == 2 and done.count("words picture True") == 2
