"""The lane for slow lines (LIVE_PICTURES=small): real sockets on loopback, made pictures, no face model. How it behaves on a slow line: frontend/scripts/measure-live-net.mjs."""
from __future__ import annotations

import io
import json
import os
import socket
import struct
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from uav_backend.live_avatar import FRAME_MAGIC, Lane, SmallPictures, StreamingAvatarClient
from uav_backend.ws import OP_BIN, OP_TEXT, ConnectionClosed, WebSocket


def picture(n: int = 0, size=(512, 512)) -> bytes:
    from PIL import Image
    y, x = np.mgrid[0:size[1], 0:size[0]]
    out = io.BytesIO()
    Image.fromarray(np.stack([(x + 3 * n) % 256, (y // 2) % 256, (x + y) // 4 % 256], -1).astype(np.uint8)).save(out, "JPEG", quality=92)
    return out.getvalue()


class Pair:
    """Our side and a browser. The browser reads, and answers pings, only while it is on."""

    def __init__(self, test):
        a, b = socket.socketpair()
        self.ours, self.browser = WebSocket(a, a.makefile("rb")), WebSocket(b, b.makefile("rb"), mask_outgoing=True)
        self.got, self.on, self.heard = [], threading.Event(), []
        for f in (self._browser, self._ours):
            threading.Thread(target=f, daemon=True).start()
        test.addCleanup(lambda: [x.close() for x in (a, b)])

    def _browser(self):
        self.on.wait()
        try:
            while True:
                self.got.append(self.browser.recv())
        except (ConnectionClosed, OSError, ValueError):
            pass

    def _ours(self):
        try:
            while True:
                self.heard.append(self.ours.recv())
        except (ConnectionClosed, OSError, ValueError):
            pass

    def until(self, f, s=5.0):
        end = time.time() + s
        while time.time() < end:
            if f():
                return True
            time.sleep(0.01)
        return False


def sound(turn: int, seq: int, seconds: float) -> bytes:
    return struct.pack("<II", turn, seq) + bytes(int(48000 * seconds))


def is_picture(m) -> bool:
    return m[0] == OP_BIN and struct.unpack_from("<I", m[1])[0] == FRAME_MAGIC


class LaneTest(unittest.TestCase):
    def setUp(self):
        self.pair = Pair(self)
        self.lane = Lane(self.pair.ours, log=lambda *a: None)
        self.addCleanup(self.lane.end)

    def test_sound_in_pieces_and_its_end_after_it(self):
        self.pair.on.set()
        self.pair.ours.send_bytes(sound(3, 7, 2.1))
        self.pair.ours.send_text(json.dumps({"type": "turn_audio_done", "turn_id": 3}))
        self.assertTrue(self.pair.until(lambda: any(m[0] == OP_TEXT for m in self.pair.got)))
        pieces = [m[1] for m in self.pair.got if m[0] == OP_BIN]
        self.assertEqual(self.pair.got[-1][0], OP_TEXT)
        self.assertGreater(len(pieces), 5)
        self.assertTrue(all(struct.unpack_from("<II", p) == (3, 7) for p in pieces))
        self.assertEqual(sum(len(p) - 8 for p in pieces), int(48000 * 2.1))

    def test_words_go_first_and_a_cut_turn_is_not_sent(self):
        self.pair.ours.send_bytes(sound(1, 0, 10))
        time.sleep(0.2)
        self.assertLess(self.lane.sent, Lane.FIRST + 2 * Lane.PIECE)  # nobody answers: no more goes out
        self.lane.cut(1)
        self.pair.ours.send_text(json.dumps({"type": "interrupt", "turn_id": 1}))
        self.pair.on.set()
        self.assertTrue(self.pair.until(lambda: any(m[0] == OP_TEXT for m in self.pair.got)))
        self.pair.ours.send_bytes(sound(2, 0, 0.5))
        self.assertTrue(self.pair.until(lambda: sum(struct.unpack_from("<I", m[1])[0] == 2 for m in self.pair.got if m[0] == OP_BIN) == 2))
        self.assertLess(sum(len(m[1]) for m in self.pair.got), Lane.FIRST + 5 * Lane.PIECE)

    def test_pictures_come_between_the_sound(self):
        self.pair.browser.send_text(json.dumps({"type": "pictures", "h264": True}, separators=(",", ":")))
        self.assertTrue(self.pair.until(lambda: self.lane.pictures.h264))
        self.pair.ours.send_bytes(sound(1, 0, 10))  # more than the line takes before the first answer
        for k in range(10):
            self.lane.picture(1, 1, k, 0, picture(k))
        self.pair.on.set()
        self.assertTrue(self.pair.until(lambda: sum(map(is_picture, self.pair.got)) == 10 and not self.lane.sounds))
        shown = [m[1] for m in self.pair.got if is_picture(m)]
        self.assertEqual([struct.unpack_from("<BII", p, 4) for p in shown], [(1, 1, k) for k in range(10)])
        self.assertEqual(shown[0][17:22], b"\0\0\0\1\x67")  # the settings, then a whole picture
        self.assertNotEqual(shown[1][21] & 31, 7)
        self.assertFalse(is_picture(self.pair.got[-1]))      # the rest of the sound came after the pictures
        self.assertEqual(self.pair.heard, [])                # the word about pictures is not for the call

    def test_the_end_of_the_video_lets_the_sound_go_on(self):
        self.pair.ours.send_bytes(sound(1, 0, 6))
        self.pair.ours.send_text(json.dumps({"type": "turn_audio_done", "turn_id": 1}))
        self.pair.on.set()
        self.lane.end()
        self.assertIsNone(self.pair.ours.lane)
        self.pair.ours.send_text('{"type":"state"}')
        self.assertTrue(self.pair.until(lambda: self.pair.got and self.pair.got[-1][1] == b'{"type":"state"}'))
        self.assertEqual(sum(len(m[1]) - 8 for m in self.pair.got if m[0] == OP_BIN), 6 * 48000)

    def test_pictures_that_come_too_late_are_left_out(self):
        self.lane.end()
        self.lane.way = self.lane.rtt = 0.1
        self.lane.seen_from[1] = time.monotonic() - 1.0  # picture 25 is due now
        self.lane.frames.extend((1, 1, k, 0, b"") for k in range(40))
        self.assertIn(self.lane._next()[2], range(24, 35))
        self.assertGreater(self.lane.left_out, 20)


    def test_a_broken_picture_does_not_stop_the_sound(self):
        self.pair.on.set()
        self.lane.picture(0, 0, 0, 0, b"no picture")
        self.pair.ours.send_bytes(sound(1, 0, 0.5))
        self.assertTrue(self.pair.until(lambda: len(self.pair.got) == 2))
        self.assertFalse(any(map(is_picture, self.pair.got)))


class PicturesTest(unittest.TestCase):
    def test_h264_can_be_decoded_and_looks_the_same(self):
        import av
        p, reader, seen = SmallPictures(), av.CodecContext.create("h264", "r"), []
        p.set(h264=True)
        whole = [picture(k) for k in range(8)]
        made = [p.make(x) for x in whole]
        for x in made:
            seen += reader.decode(av.Packet(x))
        self.assertEqual(len(seen), 8)  # none waits for the next one
        self.assertLess(sum(map(len, made[1:])), sum(map(len, whole[1:])) / 2)
        from PIL import Image
        first = np.asarray(Image.open(io.BytesIO(whole[-1])).convert("RGB")).astype(float)
        self.assertLess(np.abs(seen[-1].to_ndarray(format="rgb24") - first).mean(), 8)

    def test_a_large_picture_gets_smaller_and_a_lower_level_too(self):
        import av
        p, reader = SmallPictures(), av.CodecContext.create("h264", "r")
        p.set(h264=True)
        self.assertEqual(reader.decode(av.Packet(p.make(picture(0, (1024, 1024)))))[0].width, SmallPictures.LARGEST)
        p.set(level=9)
        self.assertEqual(p.level, 2)
        p.set(h264=False)
        self.assertEqual(p.make(picture())[:2], b"\xff\xd8")
        self.assertGreater(p.every(), 1)

    def test_without_h264_here_it_is_jpeg_for_the_rest_of_the_call(self):
        p = SmallPictures()
        p.set(h264=True)
        with patch.object(SmallPictures, "_h264", side_effect=ValueError("unknown encoder")):
            self.assertEqual(p.make(picture())[:2], b"\xff\xd8")
        p.set(h264=True)
        self.assertFalse(p.h264)


class FaceStreamTest(unittest.TestCase):
    """The pictures come from the face server as one H.264 stream: its own session at the other end, with a stand-in for the model."""

    def call(self, small, avatar=None):
        from types import SimpleNamespace

        from . import test_face_start
        fh = test_face_start.server()
        try:
            fh.Wire()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"no H.264 here: {e!r}")
        clips = SimpleNamespace(n=0)
        clips.next = lambda: (setattr(clips, "n", clips.n + 1), np.full((64, 64, 3), (20, 40, 60 + clips.n % 100), np.uint8), None)[1:]
        head = test_face_start.Model(clips)
        head.step = lambda audio: time.sleep(0.1) or np.full((4, 64, 64, 3), (30, 60, 220), np.uint8)
        head.avatars = SimpleNamespace(wear=lambda who: None)
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def serve():
            c, _ = srv.accept()
            self.session = fh.Session(c, head, SimpleNamespace(av_shift=0, jpeg_q=90, wire="h264", overlap=True))
            self.session.run()
            c.close()
        threading.Thread(target=serve, daemon=True).start()
        pair, events = Pair(self), []
        pair.on.set()
        with patch.dict(os.environ, {"LIVE_PICTURES": "small" if small else ""}):
            client = StreamingAvatarClient(srv.getsockname()[1], pair.ours.send_bytes, events.append, log=lambda *a: None, avatar=avatar)
        self.addCleanup(client.close)
        return pair, client, events

    def speak(self, pair, client, events):
        client.begin_turn(1, "calm")
        client.push_audio(1, 0, np.full(9600, 0.1, np.float32), 0.0)
        client.end_turn(1)
        self.assertTrue(pair.until(lambda: any(e.get("type") == "turn_done" for e in events)))
        self.assertTrue(pair.until(lambda: sum(struct.unpack_from("<B", m[1], 4)[0] for m in pair.got if is_picture(m)) >= 10))

    def test_the_browser_gets_jpeg_as_before(self):
        from PIL import Image
        pair, client, events = self.call(False, "eitan")
        self.speak(pair, client, events)
        shown = [m[1] for m in list(pair.got) if is_picture(m)]
        self.assertEqual({p[17:19] for p in shown}, {b"\xff\xd8"})
        self.assertEqual([struct.unpack_from("<I", p, 9)[0] for p in shown if p[4] == 1], list(range(10)))
        last = [p for p in shown if p[4] == 1][-1]
        seen = np.asarray(Image.open(io.BytesIO(last[17:])).convert("RGB"))[32, 32].astype(int)
        self.assertLess(np.abs(seen - (220, 60, 30)).max(), 6)   # the colours of the model, light and dark too

    def test_small_pictures_are_made_of_the_opened_ones(self):
        import av
        pair, client, events = self.call(True, "")
        pair.browser.send_text(json.dumps({"type": "pictures", "h264": True}, separators=(",", ":")))
        self.assertTrue(pair.until(lambda: client.lane.pictures.h264))
        with patch.object(SmallPictures, "_jpeg", side_effect=AssertionError("no JPEG in between")):
            self.speak(pair, client, events)
        reader = av.CodecContext.create("h264", "r")
        shown = [m[1] for m in list(pair.got) if is_picture(m) and m[1][17:21] == b"\0\0\0\1"]
        seen = [(p[4], reader.decode(av.Packet(p[17:]))[0].to_ndarray(format="rgb24")[32, 32].astype(int)) for p in shown]
        last = [s for kind, s in seen if kind == 1][-1]
        self.assertLess(np.abs(last - (220, 60, 30)).max(), 8)

    def test_a_broken_stream_ends_the_video_and_nothing_else(self):
        for bad in (b"\0\0\0\1", b"\0\0\0\1\x65rubbish", b"\0\0\0\1" + bytes(range(256))):
            pair, client, events = self.call(False)
            self.assertTrue(pair.until(lambda: pair.got))
            self.session.wire.make = lambda picture, bad=bad: bad
            self.assertTrue(pair.until(lambda: any(e.get("type") == "lost" for e in events)))
            self.assertTrue(client.closed)
            client.push_audio(1, 0, np.zeros(480, np.float32), 0.0)  # no error


class SwitchTest(unittest.TestCase):
    def client(self, pair):
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def face():
            c, _ = srv.accept()
            for typ, body in ((b"M", b'{"type":"hello"}'), (b"F", struct.pack("<BIIId", 0, 0, 0, 0, 0.0) + picture())):
                c.sendall(struct.pack("<I", len(body) + 1) + typ + body)
            time.sleep(2)
            c.close()
        threading.Thread(target=face, daemon=True).start()
        client = StreamingAvatarClient(srv.getsockname()[1], pair.ours.send_bytes, lambda e: None, log=lambda *a: None)
        self.addCleanup(client.close)
        return client

    def test_off_nothing_changes(self):
        pair = Pair(self)
        pair.on.set()
        with patch.dict(os.environ, {"LIVE_PICTURES": ""}):
            client = self.client(pair)
        self.assertIsNone(client.lane)
        self.assertIsNone(pair.ours.lane)
        self.assertNotIn("small_pictures", client.hello)
        self.assertTrue(pair.until(lambda: pair.got))
        self.assertEqual(pair.got[0][1][17:], picture())

    def test_on_the_page_is_asked_and_gets_a_small_picture(self):
        pair = Pair(self)
        pair.on.set()
        with patch.dict(os.environ, {"LIVE_PICTURES": "small"}):
            client = self.client(pair)
        self.assertTrue(client.hello["small_pictures"])
        self.assertTrue(pair.until(lambda: pair.got))
        self.assertEqual(pair.got[0][1][17:19], b"\xff\xd8")
        self.assertLess(len(pair.got[0][1]), len(picture()))
        client.close()
        self.assertIsNone(pair.ours.lane)


if __name__ == "__main__":
    unittest.main()
