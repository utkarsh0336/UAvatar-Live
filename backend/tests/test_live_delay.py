"""Why an answer in a video call came late (the owner's calls of 30 December 2026), and what was done about it on this side: the sound goes to the face server in pieces, a sentence
that lies ready here is not made far away, the lines are opened early, and no lead sound alone. Real sockets on loopback, no GPU, no network."""
from __future__ import annotations

import json
import socket
import struct
import threading
import time
import unittest
from types import SimpleNamespace

import numpy as np

from uav_backend.avatar import resample_24k_to_16k
from uav_backend.conversation import Turn
from uav_backend.live_avatar import StreamingAvatarClient
from uav_backend.remote_speech import RemoteSTT, RemoteTTS
from uav_backend.voices import Voiced

from .live_net_server import Slow
from .test_live_avatar_choice import Ear, Voice, accept, module
from .test_public_video import in_video


class Sound(unittest.TestCase):
    """The face server draws its first pictures when it has the sound of 28."""

    def heard(self, seconds: float, line: tuple[float, float] | None):
        got, enough = [], threading.Event()

        def serve(c):
            c.sendall(struct.pack("<I", 1 + 16) + b"M" + b'{"type":"hello"}')

            def run():
                try:
                    f = c.makefile("rb")
                    while h := f.read(4):
                        body = f.read(struct.unpack("<I", h)[0])
                        if body[:1] == b"A":
                            got.append((time.perf_counter(), body[1:]))
                            if sum(len(p) - 8 for _, p in got) >= 28 * 1280:
                                enough.set()
                except OSError:
                    pass
            threading.Thread(target=run, daemon=True).start()
        port = accept(self, serve)
        client = StreamingAvatarClient(Slow(port, *line).port if line else port, lambda b: None, lambda e: None, log=lambda *a: None)
        self.addCleanup(client.close)
        sound = (0.3 * np.sin(np.arange(int(24000 * seconds)) * 0.05)).astype(np.float32)
        began = time.perf_counter()
        client.push_audio(3, 7, sound, 0.0)
        self.assertTrue(enough.wait(5) or seconds < 1.12)
        took = time.perf_counter() - began
        want = (np.clip(resample_24k_to_16k(sound), -1, 1) * 32767).astype("<i2").tobytes()
        end = time.time() + 5
        while sum(len(p) - 8 for _, p in got) < len(want) and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(b"".join(p[8:] for _, p in got), want)  # the same sound, nothing between the pieces
        self.assertEqual({p[:8] for _, p in got}, {struct.pack("<II", 3, 7)})
        return took, [len(p) - 8 for _, p in got]

    def test_the_same_sound_in_pieces(self):
        for seconds in (0.4, 1.12, 7.1):
            _, sizes = self.heard(seconds, None)
            self.assertTrue(all(n <= StreamingAvatarClient.PIECE for n in sizes))
        self.assertEqual(StreamingAvatarClient.PIECE, 28 * 1280)

    def test_over_a_slow_line_the_face_can_begin_long_before_the_sentence_is_there(self):
        took, sizes = self.heard(7.1, (1600, 270))  # 227 kB: 1.1 s on this line, and 0.14 s of way
        self.assertGreater(len(sizes), 5)
        self.assertLess(took, 0.7)


class Laid(unittest.TestCase):
    """The greeting took 3.2 to 4.2 s of voice, a card 0.7 to 1.1 s, although voices.py had them ready beside the call."""

    def setUp(self):
        self.w = module("benchmark/musetalk/pod/speech_worker.py")
        self.far, self.near, self.ear = Voice(), Voice(), Ear()
        self.opened = []

        def serve(c):
            self.opened.append(time.perf_counter())
            threading.Thread(target=self.w.serve, args=(c, self.ear, self.far), daemon=True).start()
        self.port = accept(self, serve)

    def tts(self, voice: str, here) -> RemoteTTS:
        t = RemoteTTS(self.port, here, lambda *a: None, voice=voice)
        self.addCleanup(t.close)
        return t

    def test_what_lies_ready_here_is_not_made_far_away(self):
        here = Voiced(self.near, "am_michael", frozenset({"A card.", "Another card."}))
        here.ready["Hello."] = np.full(480, 0.25, np.float32)
        here.kept["A card."] = np.full(480, 16384, np.int16)
        t = self.tts("am_michael", here)
        self.assertAlmostEqual(float(t.synthesize("Hello.")[0]), 0.25)
        card = t.synthesize("A card.")
        self.assertEqual((card.dtype, round(float(card[0]), 2), t.used_remote), (np.float32, 0.5, False))
        self.assertEqual((self.far.said, self.near.said, self.opened), ([], [], []))
        t.synthesize("Another card.")
        self.assertEqual((self.far.said, self.near.said, t.used_remote), (["am_michael"], [], True))

    def test_never_with_the_voice_of_another_avatar(self):
        here = Voiced(self.near, "af_heart")
        here.ready["Hello."] = np.zeros(480, np.float32)
        self.tts("am_michael", here).synthesize("Hello.")
        self.assertEqual(self.far.said, ["am_michael"])
        self.tts("", here).synthesize("Hello.")  # it is not said which voice: as before
        self.assertEqual(len(self.far.said), 2)

    def test_the_line_is_open_before_the_first_question(self):
        s = RemoteSTT(self.port, Ear(), lambda *a: None, hints="Suction Catheter.")
        self.addCleanup(s.close)
        s.open_early()
        end = time.time() + 5
        while s.conn.first_said is None and time.time() < end:
            time.sleep(0.01)
        self.assertEqual((len(self.opened), s.conn.first_said), (1, {"voice": "af_heart"}))
        self.assertEqual(s.transcribe(b"\0\0" * 160, 16000).text, "hello")
        self.assertEqual((len(self.opened), self.ear.heard), (1, ["Suction Catheter."]))

    def test_the_end_of_a_call_waits_for_nothing(self):
        """The GPU ends after these lines are closed, so an answer that is still being made must not hold it."""
        silent = accept(self, lambda c: self.addCleanup(c.close))  # takes everything and never answers
        near = Voice()
        for line, ask, nothing in ((RemoteTTS(silent, near, self.fail, voice="am_michael"), lambda x: len(x.synthesize("hi")), 0),
                                   (RemoteSTT(silent, Ear(), self.fail, hints="A name."), lambda x: x.transcribe(b"\0\0" * 160, 16000).text, "")):
            got = []
            t = threading.Thread(target=lambda: got.append(ask(line)), daemon=True)
            t.start()
            time.sleep(0.2)
            began = time.perf_counter()
            line.close()
            self.assertLess(time.perf_counter() - began, 0.5)
            t.join(2)
            self.assertEqual((got, near.said), ([nothing], []))  # and the processor here does not begin the same work

    def test_no_line_there_is_no_error(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        s = RemoteSTT(port, Ear(), lambda *a: None)
        s.open_early()
        time.sleep(0.1)
        self.assertEqual((s.failures, s.enabled), (0, True))


class Lead(unittest.TestCase):
    def said(self, conv) -> list[str]:
        out = []
        conv.speak_stream = lambda turn, messages, *, sentences, **k: out.extend(sentences)
        conv.brain_turn(Turn(9), "why is the sky so blue today")
        return out

    def test_no_lead_in_a_video_call_only_in_a_voice_call(self):
        """And in a voice call only when the answer is late."""
        *_, conv = in_video(SimpleNamespace(close=lambda *_: None, heartbeat=lambda *_: None))
        conv.brain.lead = lambda text: "One moment."
        free, late = conv.brain.free, [1.3]

        def slowly(*a):
            time.sleep(late[0])
            yield from free(*a)
        conv.brain.free = slowly
        video = self.said(conv)
        self.assertTrue(video)
        self.assertNotIn("One moment.", video)
        conv.live_avatar = None
        self.assertEqual(self.said(conv), ["One moment.", *video])
        late[0] = 0
        self.assertEqual(self.said(conv), video)

    def test_the_metric_says_when_the_voice_did_not_wait_any_longer(self):
        *_, conv = in_video(SimpleNamespace(close=lambda *_: None, heartbeat=lambda *_: None))
        n = conv.turn.turn_id
        for by, kept in (("timeout", "timeout"), ("frame", "frame"), ("<script>", None), (3, None)):
            conv.on_avatar_stats({"turn_id": n, "hold_ms": 3001.2, "released_by": by})
            self.assertEqual((conv.avatar_client_stats[n].get("released_by"), conv.avatar_client_stats[n]["hold_ms"]), (kept, 3001.2))
        json.dumps(conv.avatar_client_stats)


if __name__ == "__main__":
    unittest.main()
