"""The stand-in face server with recorded pictures, with made-up films: plain squares and noise as sound. No model, no network but 127.0.0.1."""
import contextlib
import io
import json
import socket
import struct
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from uav_backend.avatar import resample_24k_to_16k

from . import film_face_server as film


def sound(seed: int, seconds: float) -> np.ndarray:
    return np.interp(np.arange(int(24000 * seconds)), np.arange(0, 24000 * seconds + 8, 8), np.random.default_rng(seed).normal(0, 0.1, int(3000 * seconds) + 1)).astype(np.float32)


def folder(d: Path, films: dict) -> None:
    """{id: [sentences]}; picture k of a film is grey, and brighter with k."""
    Image.new("RGB", (32, 32), (0, 0, 255)).save(d / "portrait.png")
    rows = []
    for id_, says in films.items():
        (d / id_).mkdir()
        whole = np.concatenate(says)
        with wave.open(str(d / id_ / "voice.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000), w.writeframes((whole * 32767).astype("<i2").tobytes())
        n = -(-sum(len(resample_24k_to_16k(s)) for s in says) // 640) + 2
        for k in range(n):
            Image.new("RGB", (32, 32), (k + 60,) * 3).save(d / id_ / f"{k:05d}.jpg", quality=95)
        rows.append({"id": id_, "text": id_, "frames": n, "seconds": len(whole) / 24000, "shift": 2, "pieces": [len(resample_24k_to_16k(s)) for s in says]})
    (d / "index.json").write_text(json.dumps(rows), "utf-8")


class Caller:
    """As uav_backend.live_avatar.StreamingAvatarClient speaks to the face server."""

    def __init__(self, port: int):
        self.s, self.events, self.turns, self.idle, self.listens = socket.create_connection(("127.0.0.1", port)), [], {}, 0, []
        threading.Thread(target=self.read, daemon=True).start()

    def read(self) -> None:
        f = self.s.makefile("rb")
        with contextlib.suppress(OSError, ValueError):
            while h := f.read(4):
                body = f.read(struct.unpack("<I", h)[0])
                if body[:1] == b"M":
                    self.events.append(json.loads(body[1:]))
                elif body[:1] == b"F":
                    kind, turn, k, _, _ = struct.unpack("<BIIId", body[1:22])
                    if kind:
                        self.turns.setdefault(turn, []).append((k, np.asarray(Image.open(io.BytesIO(body[22:])))[16, 16]))
                    else:
                        self.idle += 1
                        self.listens.append(int(np.asarray(Image.open(io.BytesIO(body[22:])))[16, 16][0]))  # red: 0 in the portrait

    def send(self, typ: bytes, body: bytes) -> None:
        self.s.sendall(struct.pack("<I", len(body) + 1) + typ + body)

    def say(self, turn: int, *sentences: np.ndarray, end: bool = True) -> None:
        self.send(b"B", json.dumps({"turn": turn}).encode())
        for seq, a in enumerate(sentences):
            pcm = (np.clip(resample_24k_to_16k(a), -1, 1) * 32767).astype("<i2").tobytes()
            for i in range(0, len(pcm), 35840):
                self.send(b"A", struct.pack("<II", turn, seq) + pcm[i:i + 35840])
        if end:
            self.send(b"E", json.dumps({"turn": turn}).encode())


def until(what, seconds: float = 6.0) -> bool:
    ends = time.monotonic() + seconds
    while not what() and time.monotonic() < ends:
        time.sleep(0.01)
    return bool(what())


class TestFilmFaceServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.one, cls.two, cls.three = sound(1, 1.5), sound(2, 0.9), sound(3, 0.7)
        folder(Path(cls.dir.name), {"one": [cls.one], "both": [cls.two, cls.three]})
        cls.was, film.DRAWS_S = film.DRAWS_S, 0.05
        cls.srv = film.server(0, Path(cls.dir.name))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        film.DRAWS_S = cls.was
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.dir.cleanup()

    def setUp(self):
        self.c, self.said = Caller(self.srv.server_address[1]), io.StringIO()
        self.addCleanup(self.c.s.close)
        out = contextlib.redirect_stdout(self.said)
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)
        self.assertTrue(until(lambda: self.c.events and self.c.idle))

    def pictures(self, turn: int, n: int) -> list[int]:
        self.assertTrue(until(lambda: len(self.c.turns.get(turn, ())) >= n), self.said.getvalue())
        time.sleep(0.2)
        got = self.c.turns[turn]
        self.assertEqual([k for k, _ in got], list(range(n)))
        return [int(p[0]) if abs(int(p[0]) - int(p[2])) < 12 else -1 for _, p in got]  # -1: something of the blue portrait is in it

    def test_it_says_that_it_is_a_stand_in_and_shows_one_man_only(self):
        self.assertIn("stand-in", self.c.events[0]["renderer"])
        for who, ok in (("nancy", False), ("eitan", True)):
            self.c.events.clear()
            self.c.send(b"V", json.dumps({"avatar": who}).encode())
            self.assertTrue(until(lambda: self.c.events))
            self.assertEqual(self.c.events[0]["ok"], ok)

    def test_the_film_of_the_sound(self):
        self.c.say(1, self.one)
        self.assertTrue(until(lambda: self.c.turns.get(1)))
        before = self.c.idle
        got = self.pictures(1, 40)  # 37.5 pictures of sound and two of the shift
        self.assertEqual(got[:6], [-1] * 6)
        self.assertLessEqual(max(abs(p - 60 - k) for k, p in enumerate(got[6:], 6)), 2)
        self.assertTrue(until(lambda: self.c.idle >= before + 8))
        fade = self.c.listens[before:before + 8]  # back to the portrait step by step, not with a jump
        self.assertEqual(fade, sorted(fade, reverse=True))
        self.assertTrue(70 < fade[0] < 95 and 5 < fade[5] < 25 and fade[7] < 5, fade)

    def test_two_sentences_of_one_film_and_one_alone(self):
        self.c.say(1, self.two, self.three)
        got = self.pictures(1, 42)
        self.assertLessEqual(max(abs(p - 60 - k) for k, p in enumerate(got[6:], 6)), 2)  # no cut between them
        self.c.say(2, self.three)
        self.assertLessEqual(abs(self.pictures(2, 20)[19] - 60 - 41), 2)
        self.assertIn("pictures of both from 0.9 s", self.said.getvalue())

    def test_a_sound_that_is_not_there(self):
        self.c.say(1, sound(9, 1.5))
        self.assertEqual(set(self.pictures(1, 40)), {-1})
        self.assertIn("no pictures for this sound", self.said.getvalue())
        self.c.say(2, self.one[:24000])  # the beginning only: another sentence, for all we know
        self.assertEqual(set(self.pictures(2, 27)), {-1})

    def test_a_stop(self):
        self.c.say(1, self.one, end=False)
        self.assertTrue(until(lambda: self.c.turns.get(1)))
        self.c.send(b"C", json.dumps({"turn": 1}).encode())
        time.sleep(0.1)
        n, idle = len(self.c.turns[1]), self.c.idle
        self.assertTrue(until(lambda: self.c.idle > idle + 5))
        self.assertEqual(len(self.c.turns[1]), n)


if __name__ == "__main__":
    unittest.main()
