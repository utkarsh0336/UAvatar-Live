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
from uav_backend.speech import Transcript
from uav_backend.voices import Voiced

from .live_net_server import Slow
from .test_live_avatar_choice import Ear, Voice, accept, module
from .test_public_video import in_video, until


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
        self.assertEqual((len(self.opened), s.conn.first_said), (1, {"voice": "af_heart", "ahead": True, "paces": True}))
        self.assertEqual(s.transcribe(b"\0\0" * 160, 16000).text, "hello")
        self.assertEqual((len(self.opened), self.ear.heard), (1, ["Suction Catheter."]))

    def test_the_ear_has_his_words_before_he_pauses(self):
        heard = []
        self.ear.transcribe = lambda pcm, rate, hints="": heard.append(pcm) or Transcript("hello")
        s = RemoteSTT(self.port, Ear(), self.fail, hints="A name.")
        self.addCleanup(s.close)
        s.conn.begin()
        self.assertTrue(s.takes_ahead)
        line = np.random.default_rng(1).integers(-9000, 9000, 16000 * 3, "<i2").tobytes()
        asked, call = [], s.conn.call
        s.conn.call = lambda typ, p: asked.append((typ, len(p))) or call(typ, p)
        for at in range(0, 64000, 3200):
            self.assertTrue(s.ahead(100, line[at:at + 3200]))
        s.transcribe(line[:70000], 16000)     # a pause: the rest comes with the question
        s.transcribe(line[:60000], 16000)     # fewer than were sent
        self.assertTrue(s.ahead(100, line[64000:67200]))  # he goes on
        s.transcribe(line, 16000)
        s.ahead(200, line[:3200])             # another line of his
        s.transcribe(line[:9600], 16000)
        s.transcribe(line[2:9602], 16000)     # not that sound
        s.there = (300, *s.there[1:])         # the worker does not have what we think: it is sent whole
        s.transcribe(line[:9600], 16000)
        self.assertEqual(heard, [line[:70000], line[:60000], line, line[:9600], line[2:9602], line[:9600]])
        self.assertEqual(asked, [(b"R", 6008), (b"R", 8), (b"R", 96000 - 67200 + 8), (b"R", 6408), (b"S", 9600), (b"R", 6408), (b"S", 9600)])

    def test_his_sound_never_waits_for_the_line(self):
        def stuck(c):  # says hello and takes nothing more
            self.addCleanup(c.close)
            n = struct.unpack("<I", c.recv(4))[0]
            body = c.recv(n)
            out = b"H" + body[1:5] + b'{"ahead": true}'
            c.sendall(struct.pack("<I", len(out)) + out)
        s = RemoteSTT(accept(self, stuck), Ear(), self.fail, hints="A name.")
        self.addCleanup(s.close)
        s.conn.begin()
        slowest, took = 0.0, []
        for _ in range(3000):
            began = time.perf_counter()
            took.append(s.ahead(1, bytes(3200)))
            slowest = max(slowest, time.perf_counter() - began)
        self.assertFalse(took[-1])
        self.assertLess(slowest, 0.5)
        self.assertEqual(len(s.there[1]), 3200 * sum(took))

    def test_an_older_worker_gets_the_question_whole(self):
        s = RemoteSTT(self.port, Ear(), self.fail)  # no hello: nothing is known of it
        self.addCleanup(s.close)
        s.conn.begin()
        self.assertFalse(s.takes_ahead)
        self.assertEqual(s.transcribe(b"\0\0" * 160, 16000).text, "hello")

    def test_a_sentence_in_pieces(self):
        wave = (0.4 * np.sin(np.arange(24000 * 6) * 0.03) * (np.arange(24000 * 6) % 24000 > 2400)).astype(np.float32)
        self.far.synthesize_styled = lambda text, voice="": (wave[:{"long": None, "short": 24000}.get(text)], 0.0)
        here = Voiced(self.near, "am_michael", frozenset({"long"}))
        t = self.tts("am_michael", here)
        pieces = list(t.pieces("long"))
        sizes = [len(p) for p in pieces]
        self.assertGreater(len(sizes), 1)  # on a fast line the second piece is all the rest
        self.assertGreaterEqual(sizes[0], 28 * 960)  # the face begins with 28 pictures
        self.assertLess(sizes[0], 1.36 * 24000)
        np.testing.assert_allclose(np.concatenate(pieces), wave, atol=1e-3)
        self.assertLess(max(abs(p[-1]) for p in pieces[:-1]), 0.05)  # cut where it is quiet
        self.assertIn("long", here.kept)  # a card: the second time it lies ready here
        self.assertEqual([len(p) for p in t.pieces("short")], [24000])
        self.assertNotIn("short", here.kept)
        here.kept.clear()
        left = t.pieces("long")
        next(left)
        left.close()  # the caller went on: the next sentence comes over the same line
        self.assertEqual((len(t.synthesize("short")), len(self.opened), t.failures), (24000, 1, 0))

    def test_the_line_breaks_in_the_middle_of_a_sentence(self):
        wave = np.arange(24000 * 6, dtype=np.float32) / (24000 * 6)

        def half(c):
            def run():
                for _ in range(2):
                    n = struct.unpack("<I", self.w.rx(c, 4))[0]
                    body = self.w.rx(c, n)
                    if body[:1] == b"H":
                        out = b"H" + body[1:5] + b'{"voice": "am_michael"}'
                        c.sendall(struct.pack("<I", len(out)) + out)
                sound = (wave * 32767).astype("<i2").tobytes()
                c.sendall(struct.pack("<I", 13 + len(sound)) + b"W" + body[1:5] + struct.pack("<If", 24000, 1.0) + sound[:120000])
                c.close()
            threading.Thread(target=run, daemon=True).start()
        self.near.synthesize = lambda text: wave
        t = RemoteTTS(accept(self, half), self.near, lambda *a: None, voice="am_michael")
        self.addCleanup(t.close)
        np.testing.assert_allclose(t.synthesize("long"), wave, atol=1e-3)  # nothing twice, nothing left out
        self.assertEqual(t.failures, 1)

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


class Early(unittest.TestCase):
    """The face draws before it is sure that the caller has finished, and nobody hears or sees it before that."""

    def begin(self, can_hold=True, mood="", stop=None, **face):
        did = []
        *_, conv = in_video(SimpleNamespace(close=lambda *_: None, heartbeat=lambda *_: None))
        note = lambda name: lambda *a, **k: did.append((name, a[0], *(["hold"] if k.get("hold") else []), *([k["mood"]] if "mood" in k else []), *(["settles"] if k.get("settles") else [])))  # noqa: E731
        conv.avatar = conv.live_avatar = SimpleNamespace(hello={"fake": True}, name="fake", can_hold=can_hold, close=lambda: None, **face,
                                                         **{n: note(n) for n in ("begin_turn", "push_audio", "go", "end_turn", "cancel")})
        if stop is not None:
            conv.inter = SimpleNamespace(stop=stop, quick=False, before_answer=lambda *a, **k: None)
        sent, send = [], conv.ws.send_bytes
        conv.ws.send_bytes = lambda b: (did.append(("sound", 0)), sent.append(b), send(b))
        with conv.lock:
            conv.turn_seq += 1
            turn = conv.turn = Turn(conv.turn_seq)
        turn.committed.clear()
        turn.mood = mood
        turn.m["spec_started"] = time.perf_counter()
        t = threading.Thread(target=conv.speak_stream, args=(turn, None), kwargs={"sentences": iter(["One.", "Two."])}, daemon=True)
        t.start()
        time.sleep(0.3)
        return conv, turn, t, did

    def test_held_until_the_end_of_his_words(self):
        conv, turn, t, did = self.begin()
        n = turn.turn_id
        self.assertEqual(did, [("begin_turn", n, "hold"), ("push_audio", n)])
        conv.commit(turn)
        t.join(5)
        self.assertEqual([d for d in did if d[0] != "sound"], [("begin_turn", n, "hold"), ("push_audio", n), ("go", n), ("push_audio", n), ("end_turn", n)])
        self.assertEqual(sum(d[0] == "sound" for d in did), 2)

    def test_the_face_hears_of_a_serious_word_if_it_can(self):
        for mood, can_feel, want in (("serious", True, ["hold", "serious"]), ("serious", False, ["hold"]), ("glad", True, ["hold"])):
            conv, turn, t, did = self.begin(mood=mood, can_feel=can_feel)
            conv.drop_speculative()
            t.join(5)
            self.assertEqual(did[0], ("begin_turn", turn.turn_id, *want))

    def test_the_face_comes_to_rest_by_itself_if_it_can_and_the_page_wants_it(self):
        for stop, can_settle, want in ((True, True, ["hold", "settles"]), (True, False, ["hold"]), (False, True, ["hold"]), (None, True, ["hold"])):
            conv, turn, t, did = self.begin(stop=stop, can_settle=can_settle)
            conv.inter = None
            conv.drop_speculative()
            t.join(5)
            self.assertEqual(did[0], ("begin_turn", turn.turn_id, *want))

    def test_dropped_when_he_goes_on(self):
        conv, turn, t, did = self.begin()
        conv.drop_speculative()
        t.join(5)
        self.assertEqual({d[0] for d in did}, {"begin_turn", "push_audio", "cancel"})
        self.assertEqual(did[-1], ("cancel", turn.turn_id))

    def test_an_older_face_server_as_before(self):
        conv, turn, t, did = self.begin(can_hold=False)
        self.assertEqual(did, [])
        conv.commit(turn)
        t.join(5)
        self.assertEqual([d for d in did if d[0] != "sound"][:2], [("begin_turn", turn.turn_id), ("push_audio", turn.turn_id)])


class Broken(unittest.TestCase):
    def test_the_page_hears_of_a_broken_line_from_whoever_sees_it_first(self):
        """Before: when a sending thread saw it first, the client counted as closed and nobody told the page that the video is gone."""
        from uav_backend.live_avatar import StreamingAvatarClient

        class Fails:
            def __init__(self, sock):
                self.real = sock

            def __getattr__(self, name):
                return getattr(self.real, name)

            def sendall(self, data):
                raise OSError("the line is broken")
        with socket.create_server(("127.0.0.1", 0)) as srv:
            hello = b"M" + json.dumps({"type": "hello"}).encode()
            kept = []

            def face():
                line = srv.accept()[0]
                line.sendall(struct.pack("<I", len(hello)) + hello)
                kept.append(line)
            threading.Thread(target=face, daemon=True).start()
            events = []
            c = StreamingAvatarClient(srv.getsockname()[1], lambda b: None, events.append, log=lambda *_: None)
            c.sock = Fails(c.sock)
            c.presence("listening")
            t = time.time() + 3
            while not any(e["type"] == "lost" for e in events) and time.time() < t:
                time.sleep(0.01)
            self.assertEqual([e["type"] for e in events].count("lost"), 1)
            kept[0].close()  # the reading thread sees it too, a moment later
            time.sleep(0.2)
            self.assertEqual([e["type"] for e in events].count("lost"), 1)
            self.assertTrue(c.closed)


class Ahead(unittest.TestCase):
    def test_one_more_card_each_time_he_speaks(self):
        *_, conv = in_video(SimpleNamespace(close=lambda *_: None, heartbeat=lambda *_: None))
        sent, voice = [], Voiced(Voice(), "am_michael", frozenset({"Short.", "A card.", "More."}))
        voice.kept.update({"Short.": np.full(9600, 9, np.int16), "A card.": np.arange(40000, dtype=np.int16), "More.": np.full(30000, 7, np.int16)})
        face = StreamingAvatarClient.__new__(StreamingAvatarClient)
        face.hello, face.lane, face.sound_at, face._send = {}, None, {}, lambda typ, p: sent.append((typ, p))
        conv.avatar, conv.local_tts = face, voice
        conv.draw_ahead()
        self.assertEqual(sent, [])  # the switch is off
        face.hello = {"can_keep": True}
        for n in (1, 2, 2):
            conv.draw_ahead()
            until(lambda: len(sent) == n, "the beginning")
        sound = voice.synthesize("A card.")
        face.push_audio(1, 0, sound, 0.0)
        self.assertEqual([t for t, _ in sent], [b"Y", b"Y", b"A", b"A"])
        self.assertEqual(sent[0][1][20:], sent[2][1][8:])  # exactly the sound with which that answer begins
        self.assertEqual(sent[0][1][:20].hex(), face.name_of("am_michael", "A card.", sound))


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
