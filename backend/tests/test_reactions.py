"""UAV_REACTIONS: what the avatar does while he listens and speaks (docs/REACTIONS.md). Rules, line, voice and face server with stand-ins: no model, no card, no camera. No human has judged how it looks."""
import json
import random
import re
import struct
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from tests.sales_eval import CaptureLLM, FakeSTT, say
from tests.test_brain_call import CARDS
from tests.test_voice_choice import RATE, Kokoro, Line, tone
from uav_backend import reactions as r
from uav_backend.brain import Brain
from uav_backend.config import Settings, load_settings
from uav_backend.conversation import Conversation
from uav_backend.expressive import Expressive, StandIn
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM
from uav_backend.profiles import load
from uav_backend.reactions import Reactions, clauses, clean, read
from uav_backend.seeing import Sight
from uav_backend.speech import PLAIN, KokoroTTS, Style
from uav_backend.voice_choice import Mixed, choose
from uav_backend.voices import Voiced

SHARED = json.loads((Path(__file__).resolve().parents[2] / "docs/reactions/cases.json").read_text("utf-8"))
PROFILES = load()
SEEDS = range(40)


def kinds(found):
    return [x["reaction"] for x in found]


def lasts(x):
    return (x["attack_ms"] + x["hold_ms"] + x["release_ms"]) / 1000


def begins_at(x):
    return x["offset_samples"] / x["sample_rate"]


class Contract(unittest.TestCase):
    def test_the_shared_messages(self):
        for m in SHARED["messages"]:
            self.assertEqual(clean(m["raw"]), m["clean"], m["id"])

    def test_the_words_are_those_of_the_shared_file(self):
        for name, mine in (("reactions", r.REACTIONS), ("emotions", r.EMOTIONS), ("phases", r.PHASES), ("sources", r.SOURCES)):
            self.assertEqual(sorted(SHARED[name]), sorted(mine))
        self.assertEqual({k: tuple(v) for k, v in SHARED["bounds"].items()}, r.BOUNDS)

    def test_what_is_made_here_is_clean_already(self):
        for c in SHARED["cases"]:
            for x in Reactions("s", 1).hears(c["say"], 3, 160000):
                self.assertEqual(clean(x), x)

    def test_nonsense_is_dropped_and_never_raises(self):
        luck = random.Random(4)
        good = Reactions("s", 1).hears("I got the job!", 1, 16000)[0]
        for bad in (None, 3, "x", [], {}, {"v": 1}):
            self.assertIsNone(clean(bad))
        for _ in range(3000):
            raw = dict(good)
            for name in luck.sample(list(raw), 3):
                raw[name] = luck.choice([None, True, -1, 1e99, float("nan"), float("inf"), "x", [], {}, 2.5, 10**30])
            x = clean(raw)
            self.assertTrue(x is None or clean(x) == x)


class Cases(unittest.TestCase):
    def run_case(self, c, seed):
        one = Reactions("s", seed)
        t = 5.0
        for i, line in enumerate(c.get("before", [])):
            one.hears(line, i + 1, int(t * 16000))
            t += 14
        return one, one.hears(c["say"], 9, int(t * 16000))

    def test_every_case_with_forty_seeds(self):
        for c in SHARED["cases"]:
            for seed in SEEDS:
                with self.subTest(c["id"], seed=seed):
                    _, found = self.run_case(c, seed)
                    self.assertFalse(set(kinds(found)) & set(c["never"]), kinds(found))
                    self.assertLessEqual(set(kinds(found)), {*c["may"], "still"})
                    self.assertLessEqual({x["emotion"] for x in found}, set(c["emotion"]))
                    if c.get("must"):
                        self.assertTrue(found, "nothing came")

    def test_the_kinds(self):
        for c in SHARED["cases"]:
            if c["kind"] != "after_serious":
                self.assertEqual(read(c["say"], tuple(c.get("before", ()))).kind, c["kind"], c["id"])

    def test_what_he_says_himself(self):
        for c in SHARED["spoken"]:
            for seed in SEEDS:
                with self.subTest(c["id"], seed=seed):
                    one = Reactions("s", seed)
                    one.hears(c["heard"], 1, 50000)
                    found = one.says(c["answer"], 1, 0, 0, tone(200, 2.0))
                    self.assertFalse(set(kinds(found)) & set(c["never"]))
                    self.assertLessEqual(set(kinds(found)), set(c["may"]))

    def test_more_denied_and_supposed_lines(self):
        for line in ("It isn't broken.", "No, nothing is wrong.", "Don't worry, nobody is ill.", "What if my mother falls ill?", "If it breaks, do I pay?", "In case of a fire, where do I go?", "There was never a complaint."):
            for seed in SEEDS:
                self.assertNotIn("soft_concern", kinds(Reactions("s", seed).hears(line, 1, 80000)), line)
        for line in ("It is not only broken, it is also late.", "The box is broken, what if it happens again?", "I am not happy, my father died."):
            self.assertEqual(read(line).mood, "serious", line)

    def test_nothing_says_how_the_visitor_feels(self):
        """A message has only the words of the contract, and nothing that he said."""
        text = json.dumps([x for c in SHARED["cases"] for x in Reactions("s", 2).hears(c["say"], 1, 80000)])
        for c in SHARED["cases"]:
            if len(c["say"]) > 8:
                self.assertNotIn(c["say"], text)
        self.assertEqual({k for x in json.loads(text) for k in x}, set(r._ORDER))


class Life(unittest.TestCase):
    def long_call(self, seed, n=300):
        one, luck, t, out = Reactions("s", seed), random.Random(seed + 1), 0.0, []
        for turn in range(1, n):
            t += luck.uniform(.6, 9)
            out.append((t, luck.choice(SHARED["cases"])["say"], one.hears(line := luck.choice(SHARED["cases"])["say"], turn, int(t * 16000)), line))
        return out

    def test_the_same_seed_gives_the_same_call(self):
        self.assertEqual(self.long_call(3), self.long_call(3))
        self.assertNotEqual(self.long_call(3), self.long_call(4))

    def test_one_large_movement_at_a_time_and_a_rest(self):
        for seed in range(6):
            busy, before = 0.0, None
            for t, _, found, line in self.long_call(seed):
                for x in found:
                    self.assertGreater(begins_at(x), t)
                    if x["reaction"] in r.LARGE:
                        self.assertGreaterEqual(begins_at(x) + .001, busy, (seed, t, x))
                        busy = begins_at(x) + lasts(x)
                if found and before and read(line).kind not in r.NEWS:
                    self.assertGreaterEqual(begins_at(found[0]) - begins_at(before[-1]), r.REST_S)
                before = found or before

    def test_no_repeats(self):
        for seed in range(6):
            ways = [(tuple(kinds(found)), read(line).kind in r.NEWS) for _, _, found, line in self.long_call(seed) if found]
            for (a, _), (b, _), (c, news) in zip(ways, ways[1:], ways[2:]):
                if not news:  # bad news after bad news: the same face is right
                    self.assertFalse(b == c and (c != ("nod",) or a == b), (a, b, c))

    def test_calm_after_serious_words(self):
        for seed in SEEDS:
            one = Reactions("s", seed)
            one.hears("My father died last week.", 1, 16000 * 5)
            for i, line in enumerate(("Thank you.", "You won't believe it, the train was early.")):
                found = one.hears(line, 2 + i, 16000 * (20 + 12 * i))
                self.assertFalse({"warm_smile", "brief_surprise", "double_nod", "brow_raise"} & set(kinds(found)))
            one.hears("I am calling from Oslo.", 4, 16000 * 50)
            self.assertIn("warm_smile", kinds(one.hears("Thank you very much.", 5, 16000 * 70)), "later he may smile again")

    def test_he_only_paused(self):
        """The same line again with more words: no second smile, but the face follows when the rest changes the meaning."""
        for seed in SEEDS:
            one = Reactions("s", seed)
            self.assertIn("warm_smile", kinds(one.hears("I got the job", 1, 16000 * 5)))
            self.assertEqual(one.hears("I got the job in Oslo", 2, 16000 * 6, goes_on=True), [])
            self.assertEqual(kinds(one.hears("I got the job in Oslo, but my father is very ill.", 3, 16000 * 8, goes_on=True))[0], "soft_concern")
            self.assertEqual(len(one.lines), 1)
            self.assertFalse({"warm_smile", "brow_raise"} & set(kinds(one.hears("Thank you", 4, 16000 * 30))))

    def test_goes_on_after_a_line_that_was_not_understood(self):
        one = Reactions("s", 1)
        one.hears("The meeting is on Friday.", 1, 16000)
        one.hears("I got the job!", 2, 160000, goes_on=True)
        self.assertEqual(one.lines, ["The meeting is on Friday.", "I got the job!"])

    def test_signs_only_after_his_yes(self):
        clock = [0.0]
        for seed in SEEDS:
            sight, one = Sight(lambda: clock[0]), Reactions("s", seed)
            one.hears("I am calling from Oslo.", 1, 16000)
            self.assertEqual(one.sees(sight.has, 1, 16000 * 30), [], "he has not said yes")
            sight.take({"on": True, "signs": [["smile", .9, 1]]})
            self.assertEqual(kinds(found := one.sees(sight.has, 1, 16000 * 30)), ["warm_smile"])
            self.assertEqual(found[0]["source"], "opt_in_sign")
            self.assertEqual(one.sees(sight.has, 1, 16000 * 33), [], "seldom")
            one.hears("My father died last week.", 2, 16000 * 50)
            self.assertEqual(one.sees(sight.has, 2, 16000 * 70), [], "never after such words")
            sight.take({"on": False})
            self.assertEqual(one.sees(sight.has, 2, 16000 * 200), [])
        one = Reactions("s", 1)
        sight.take({"on": True, "signs": [["smile", .9, 1], ["gone", .9, 1]]})
        self.assertEqual(one.sees(sight.has, 1, 16000 * 30), [])


class Places(unittest.TestCase):
    def test_a_clause_begins_after_the_breath(self):
        for gap in (1.1, 1.3, 1.5):  # where the voice really rests, near where the letters say
            sound = np.concatenate([np.zeros(4800, np.float32), tone(200, gap), np.zeros(2400, np.float32), tone(200, 1.4)])
            parts = clauses("The box is opened with one hand, and then it is closed again.", sound)
            self.assertEqual([p for p, _ in parts], ["The box is opened with one hand", "and then it is closed again."])
            self.assertAlmostEqual(parts[0][1] / RATE, .2, delta=.03)
            self.assertGreaterEqual(parts[1][1] / RATE, .2 + gap)
            self.assertLessEqual(parts[1][1] / RATE, .2 + gap + .13)

    def test_no_sound_and_short_sentences(self):
        for sound in (np.zeros(0, np.float32), np.zeros(100, np.float32), np.zeros(24000, np.float32)):
            self.assertTrue(clauses("One thing here, and another thing there.", sound))
        self.assertEqual(len(clauses("Yes, I do.", tone(200, 1))), 1)

    def test_a_question_rises_at_its_end_and_pieces_wait_for_the_whole(self):
        one = Reactions("s", 1)
        sentence, sound = "We have three of them in the shop, which one do you mean?", np.concatenate([tone(200, 1.6), np.zeros(2400, np.float32), tone(200, 1.2)])
        self.assertEqual(one.says(sentence, 1, 0, 48000, sound[:24000], more=True), [])
        found = one.says_rest(1, sound)
        self.assertIn(kinds(found)[0], ("brow_raise", "head_tilt"))
        self.assertAlmostEqual(begins_at(found[0]), 2 + 1.7 - .08, delta=.05)
        self.assertEqual(one.says_rest(1, sound), [], "once only")
        one.says(sentence, 2, 0, 0, sound[:24000], more=True)
        self.assertEqual(one.says_rest(3, sound), [], "of another answer")


# ---------- a call
class Bytes(Line):
    """Everything that goes to the page, byte for byte."""

    def __init__(self):
        super().__init__()
        self.raw = []

    def send_text(self, s):
        self.raw.append(s)
        super().send_text(s)

    def send_bytes(self, b):
        self.raw.append(bytes(b))
        self.sent.append({"type": "_audio", "turn": struct.unpack("<II", b[:8]), "samples": (len(b) - 8) // 2})
        super().send_bytes(b)


class Loud(Kokoro):
    """A tone as long as the sentence, slower and faster as the real one."""

    def synthesize_styled(self, text, cancel=None, *, rate_scale=1.0, voice=""):
        self.plain.append((voice, text, rate_scale))
        return tone(300, len(text) / 15 / rate_scale), 0.0

    def synthesize(self, text):
        return self.synthesize_styled(text)[0]


TALK = ("Hello.", "My father died last week.", "What is the shelf life of the Brisk syringe?", "I got the job!", "Why is the sky blue?", "Thank you very much.")


def a_call(on, page=None, reply="Because of the way light scatters in the air, and that is what you see. It is a lovely sight!", avatar=None, voice=None, sees=False):
    s = Settings()
    s.reactions, s.sees = on, sees
    tts, pack, stt = Loud(), Pack("made-up", CARDS), FakeSTT()
    voiced = voice or Voiced(tts, "am_fenrir")
    conv = Conversation(Bytes(), stt, tts, CaptureLLM(FixtureLLM(0, 0, reply)), s, log=lambda *_: None, avatar=avatar, brain_for=lambda a: (Brain(PROFILES["eitan"], [pack]), voiced))
    conv.local_voice_greeting = lambda: None
    conv.ws.recv = lambda: (_ for _ in ()).throw(OSError())
    conv.run()  # the first messages, until the line "ends"
    conv.closed = False
    conv.on_message({"type": "hello", "avatar": "eitan"})
    if page:
        conv.on_message(page)
    return conv, stt, tts


def talk(conv, stt, lines=TALK):
    random.seed(5)
    for line in lines:
        say(conv, stt, line)
        for _ in range(4):
            conv.on_audio(bytes(6400))
    return conv.ws


YES = {"type": "reactions", "v": 1}


def plain(ws):
    """Every byte that went to the page. Only in the message with the times of a turn the numbers and the name of the call are different each time."""
    return [x if isinstance(x, bytes) or '"metrics"' not in x else re.sub(r'(: )-?[\d.]+|(?<=")\d{8}-\d{6}-\w{6}(?=")', r"\1n", x) for x in ws.raw]


class OnTheLine(unittest.TestCase):
    def test_off_is_as_today_whatever_the_page_says(self):
        a, b = a_call(False), a_call(False, YES)
        self.assertEqual(plain(talk(*a[:2])), plain(talk(*b[:2])))
        self.assertIsNone(b[0].reacts)
        self.assertNotIn("reaction", "".join(x for x in b[0].ws.raw if isinstance(x, str)))
        self.assertEqual(list(json.loads(a[0].ws.raw[0])), ["type", "llm", "model", "tts_voice", "stt", "barge_in_min_ms"])

    def test_an_old_page_gets_nothing_new(self):
        """It reads over the new word in the first message, and from then on every byte is as with the switch off: words, tables and sound."""
        off, old = plain(talk(*a_call(False)[:2])), plain(talk(*a_call(True)[:2]))
        self.assertEqual(off[1:], old[1:])
        first = json.loads(old[0])
        self.assertEqual(first.pop("reactions")["v"], 1)
        self.assertEqual(first, json.loads(off[0]))

    def test_only_this_version_and_only_once(self):
        for msg in ({"type": "reactions"}, {"type": "reactions", "v": 2}, {"type": "reactions", "v": "1"}):
            self.assertIsNone(a_call(True, msg)[0].reacts)
        conv = a_call(True, YES)[0]
        before = conv.reacts
        conv.on_message(YES)
        self.assertIs(conv.reacts, before)

    def test_the_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(load_settings(Path(folder) / "none").reactions)
            (Path(folder) / "env").write_text("UAV_REACTIONS=1\n")
            on = load_settings(Path(folder) / "env")
        self.assertTrue(on.reactions)
        self.assertIn("reactions", on.describe())
        self.assertNotIn("reactions", Settings().describe())

    def test_the_offset_is_where_the_sound_really_is(self):
        conv, stt, _ = a_call(True, YES)
        sent = talk(conv, stt).sent
        found = [m for m in sent if m["type"] == "reaction"]
        self.assertTrue({"listening", "speaking"} <= {m["phase"] for m in found} | {"listening"} and any(m["phase"] == "speaking" for m in found))
        for i, m in enumerate(sent):
            if m["type"] != "reaction" or m["phase"] != "speaking":
                continue
            before = sum(x["samples"] for x in sent[:i] if x["type"] == "_audio" and x["turn"][0] == m["turn_id"])
            this = next(x for x in sent[i:] if x["type"] == "_audio")
            self.assertEqual(this["turn"], (m["turn_id"], m["clause_id"]), "just before the sound of its sentence")
            self.assertTrue(before - .08 * RATE <= m["offset_samples"] <= before + this["samples"], (before, m))
            self.assertEqual((m["clock"], m["sample_rate"]), ("output", RATE))
        self.assertEqual({m["session_id"] for m in found}, {json.loads(conv.ws.raw[0])["reactions"]["session_id"]})

    def test_no_smile_at_bad_news_in_a_call(self):
        for _ in range(3):  # each call has its own luck
            conv, stt, _ = a_call(True, YES)
            found = [m for m in talk(conv, stt, ("My father died last week.", "What is the shelf life of the Brisk syringe?")).sent if m["type"] == "reaction"]
            self.assertIn("soft_concern", kinds(found))
            self.assertFalse({"warm_smile", "brief_surprise", "double_nod"} & set(kinds(found)))

    def test_the_clock_of_the_caller_runs_while_he_is_muted(self):
        conv, stt, _ = a_call(True, YES)
        conv.on_audio(bytes(3200))
        conv.on_message({"type": "mic", "enabled": False})
        conv.on_audio(bytes(32000))
        self.assertEqual((conv.line_samples, conv.samples_in), (17600, 1600))
        conv.on_message({"type": "mic", "enabled": True})
        say(conv, stt, "I got the job!")
        first = next(m for m in conv.ws.sent if m["type"] == "reaction")
        self.assertGreater(first["offset_samples"], 17600)
        self.assertLess(first["offset_samples"], 17600 + 16000)

    def test_a_cancelled_answer_sends_no_more(self):
        conv, stt, tts = a_call(True, YES)
        made = tts.synthesize_styled

        def stops(text, cancel=None, **more):
            sound = made(text, cancel, **more)
            conv.cancel_turn(notify=True, reason="barge_in")
            return sound
        conv.tts.tts = tts
        tts.synthesize_styled = stops
        say(conv, stt, "Thank you very much.")
        self.assertFalse([m for m in conv.ws.sent if m["type"] == "reaction" and m["phase"] == "speaking"])

    def test_a_fault_in_the_rules_costs_no_answer(self):
        conv, stt, _ = a_call(True, YES)

        def breaks(*_, **__):
            raise KeyError("made up")
        conv.reacts.hears = breaks
        sent = talk(conv, stt, ("Thank you very much.", "What is the shelf life of the Brisk syringe?")).sent
        self.assertIsNone(conv.reacts)
        self.assertFalse([m for m in sent if m["type"] == "reaction"])
        self.assertIn("The Brisk syringe has a shelf life of 4 years.", [m["text"] for m in sent if m["type"] == "caption" and m["final"]])

    def test_two_calls_at_once(self):
        calls = [a_call(True, YES) for _ in range(2)]
        lines = (("I got the job!",) * 1 + ("Thank you very much.",), ("My father died last week.", "My mother is in the hospital."))
        threads = [threading.Thread(target=talk, args=(*c[:2], line)) for c, line in zip(calls, lines)]
        [t.start() for t in threads], [t.join(30) for t in threads]
        found = [[m for m in c[0].ws.sent if m["type"] == "reaction"] for c in calls]
        self.assertTrue(found[0] and found[1])
        self.assertEqual([len({m["session_id"] for m in f}) for f in found], [1, 1])
        self.assertNotEqual(found[0][0]["session_id"], found[1][0]["session_id"])
        self.assertFalse({"warm_smile"} & set(kinds(found[1])))
        self.assertNotIn("soft_concern", kinds(found[0]))

    def test_without_an_avatar_of_the_cards_it_is_not_offered(self):
        s = Settings()
        s.reactions = True
        conv = Conversation(Bytes(), FakeSTT(), Kokoro(), FixtureLLM(0, 0, "Hi."), s, log=lambda *_: None)
        conv.on_message(YES)
        self.assertEqual((conv.reactions_id, conv.reacts), ("", None))

    def test_his_smile_is_answered_when_nobody_speaks(self):
        conv, stt, _ = a_call(True, YES, sees=True)
        conv.line_samples = 16000 * 60
        conv.on_message({"type": "sees", "on": True, "signs": [["smile", .9, 1]]})
        self.assertEqual(kinds([m for m in conv.ws.sent if m["type"] == "reaction"]), ["warm_smile"])


class Face:
    """A live face behind replaceable interfaces: what it is told."""
    name = "face"

    def __init__(self, can):
        self.can_react, self.told = can, []

    def react(self, x):
        self.told.append(x)

    def __getattr__(self, name):
        if name.startswith("can_") or name in ("moods", "hello", "begin_sales_motion"):
            raise AttributeError(name)
        return lambda *a, **k: None


class ToTheFace(unittest.TestCase):
    def test_what_goes_over_the_line(self):
        from uav_backend.live_avatar import StreamingAvatarClient
        face, told = StreamingAvatarClient.__new__(StreamingAvatarClient), []
        face._send = lambda typ, body: told.append((typ, json.loads(body)))
        for hello, can in (({"can_react": True}, True), ({"renderer": "an old one"}, False), (None, False)):
            face.hello, face.shown = hello, None
            self.assertEqual(face.can_react, can)
        face.hello, face.shown = {"can_react": True}, {"ok": True}  # changed to an avatar without such clips
        self.assertFalse(face.can_react)
        face.react(Reactions("s", 1).hears("I got the job!", 1, 16000)[0])
        self.assertEqual((told[0][0], set(told[0][1])), (b"R", {"turn_id", "phase", "reaction", "emotion", "intensity", "expires_ms"}))

    def test_only_a_server_that_can(self):
        for can in (True, False):
            face = Face(can)
            conv, stt, _ = a_call(True, YES, avatar=face)
            talk(conv, stt)
            self.assertEqual(bool(face.told), can)
            self.assertNotIn("speaking", {x["phase"] for x in face.told}, "while he speaks the model draws")


class TheListeningClips(unittest.TestCase):
    """IdleLib of the face server with made-up clips: no model and no card. Whether real clips look right, nobody has seen: there are none with such a mark yet."""

    def library(self, *fits):
        from tests.test_flashhead_face_library import load_idle_lib
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "index.json").write_text(json.dumps({"segments": [{"file": f"{i}.mp4", "state": "listening" if i else "idle", **({"fits": f} if f else {})} for i, f in enumerate(fits)]}))
            return load_idle_lib()(Path(folder), 4)

    @staticmethod
    def clips(lib, n):
        return [lib._pick()[0][0] for _ in range(n)]

    def test_without_marks_everything_is_as_before(self):
        a, b = self.library(None, None, None), self.library(None, None, None)
        self.assertFalse(a.can_react)
        b.react({"phase": "listening", "reaction": "nod", "expires_ms": 5000})
        a.set_presence("listening"), b.set_presence("listening")
        self.assertEqual(self.clips(a, 30), self.clips(b, 30))

    def test_a_marked_clip_comes_once_and_only_when_asked_for(self):
        lib = self.library(None, None, ["warm_smile"], ["soft_concern", "firm"])
        self.assertTrue(lib.can_react)
        lib.set_presence("listening")
        self.assertEqual(set(self.clips(lib, 40)), {1})
        for reaction, clip in (("warm_smile", 2), ("soft_concern", 3), ("firm", 3), ("nod", 1), ("still", 1), (None, 1)):
            lib.react({"phase": "listening", "reaction": reaction, "expires_ms": 2000})
            self.assertEqual(self.clips(lib, 3), [clip, 1, 1], reaction)

    def test_too_late_or_wrong_is_left_out(self):
        lib = self.library(None, None, ["warm_smile"])
        lib.set_presence("listening")
        lib.react({"phase": "speaking", "reaction": "warm_smile"})
        self.assertEqual(self.clips(lib, 2), [1, 1])
        lib.react({"phase": "listening", "reaction": "warm_smile", "expires_ms": 500})
        lib.wanted = lib.wanted[0], lib.wanted[1] - 1  # a second later
        self.assertEqual(self.clips(lib, 2), [1, 1])
        for wild in ("x", None, True, float("nan")):
            lib.react({"phase": "listening", "reaction": "warm_smile", "expires_ms": wild})
            self.assertEqual(self.clips(lib, 2), [2, 1])

    def test_never_in_the_middle_of_a_clip(self):
        lib = self.library(None, ["warm_smile"])
        before = list(lib.cur)
        lib.next()
        lib.react({"phase": "listening", "reaction": "warm_smile", "expires_ms": 5000})
        for _ in range(len(before) - 1):
            lib.next()
            self.assertEqual(lib.cur, before)
        lib.next()
        self.assertEqual(lib.cur[0], (1, 0))


# ---------- the voice
class TheVoice(unittest.TestCase):
    def test_bounds(self):
        for wild in (Style(9, 9, 9), Style(-9, -9, -9)):
            self.assertTrue(.92 <= wild.pace <= 1.06 and 0 <= wild.pause_s <= .3 and -2 <= wild.gain_db <= 1)
        self.assertEqual((PLAIN.key, PLAIN.factor(tone(200, 1))), ("", 1.0))
        self.assertLessEqual(Style(gain_db=1).factor(tone(200, 1, high=.95)) * .95, .951)
        self.assertEqual(Style(gain_db=-1).factor(np.zeros(0, np.float32)), 1.0)

    def test_kokoro_keeps_its_bounds(self):
        voice = KokoroTTS.__new__(KokoroTTS)
        voice.k, voice.voice, voice.speed, voice.lock = Kokoro(), "am_michael", 1.0, threading.Lock()
        voice.synthesize_styled("Hello.", rate_scale=.94)
        self.assertEqual(voice.k.made[-1][2], .94)
        for wild in (.5, .91, 1.07, 2):
            with self.assertRaises(ValueError):
                voice.synthesize_styled("Hello.", rate_scale=wild)

    def test_the_pace_is_part_of_the_name_of_what_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            text, tts = "The Brisk syringe is sterile.", Loud()
            voice = Voiced(tts, "am_fenrir", frozenset([text]))
            voice.folder = Path(folder)
            slow = voice.synthesize_paced(text, pace=.94)[0]
            plain = voice.synthesize(text)
            self.assertGreater(len(slow), len(plain))
            self.assertEqual(len(list(Path(folder).glob("*.npy"))), 2)
            self.assertEqual([len(voice.synthesize_paced(text, pace=.94)[0]), len(voice.synthesize(text)), len(tts.plain)], [len(slow), len(plain), 2], "both are kept, each under its name")
            again = Voiced(Loud(), "am_fenrir", frozenset([text]))
            again.folder = Path(folder)
            self.assertEqual([len(again.synthesize(text)), len(again.synthesize_paced(text, pace=.94)[0]), len(again.tts.plain)], [len(plain), len(slow), 0], "also after a new start")

    def test_nobody_waits_for_a_nuance(self):
        text, tts = "The Brisk syringe is sterile.", Loud()
        voice = Voiced(tts, "am_fenrir", frozenset([text]))
        plain = voice.synthesize(text)
        self.assertEqual(len(voice.synthesize_paced(text, pace=.94)[0]), len(plain))
        self.assertEqual(len(tts.plain), 1)

    def test_one_voice_for_the_whole_answer_slower_after_bad_news(self):
        found = {}
        for on in (False, True):
            conv, stt, tts = a_call(on, YES, reply="That must be hard for you. A long walk helps many people.")
            talk(conv, stt, ("My father died last week.", "Why is the sky blue?"))
            self.assertEqual({v for v, _, _ in tts.plain}, {"am_fenrir"})
            found[on] = {text: pace for _, text, pace in tts.plain}
        self.assertEqual(set(found[False].values()), {1.0})
        self.assertEqual(set(found[False]), set(found[True]), "the words do not change")
        self.assertLess(min(found[True].values()), 1.0)
        self.assertGreaterEqual(min(found[True].values()), .92)

    def test_the_mixed_voice_takes_the_pace_too(self):
        k = Kokoro()
        voice = Mixed(k, {"am_michael": .7, "am_fenrir": .3})
        voice.synthesize("It is here.")
        voice.synthesize_paced("It is here.", pace=.94)
        self.assertAlmostEqual(k.made[1][2] / k.made[0][2], .94)


class OverTheLine(unittest.TestCase):
    """RemoteTTS with a worker that knows the pace, and with today's speech_worker.py."""

    def worker(self, paces):
        import socket
        asked, door = [], socket.create_server(("127.0.0.1", 0))

        def rx(c, n):
            b = b""
            while len(b) < n:
                if not (x := c.recv(n - len(b))):
                    raise OSError
                b += x
            return b

        def serve():
            try:
                c = door.accept()[0]
                while True:
                    body = rx(c, struct.unpack("<I", rx(c, 4))[0])
                    typ, rid, said = body[:1], body[1:5], json.loads(body[5:] or b"{}")
                    if typ == b"H":
                        out = b"H" + rid + json.dumps({"voice": said["voice"], "ahead": True, **({"paces": True} if paces else {})}).encode()
                    else:
                        asked.append(said)
                        out = b"W" + rid + struct.pack("<If", RATE, 1.0) + (tone(200, 2.0 / said.get("pace", 1)) * 32767).astype("<i2").tobytes()
                    c.sendall(struct.pack("<I", len(out)) + out)
            except OSError:
                pass
        threading.Thread(target=serve, daemon=True).start()
        self.addCleanup(door.close)
        return door.getsockname()[1], asked

    def test_an_old_worker_keeps_working(self):
        from uav_backend.remote_speech import RemoteTTS
        for paces in (True, False):
            port, asked = self.worker(paces)
            far = RemoteTTS(port, Voiced(Loud(), "am_fenrir"), lambda *_: None, voice="am_fenrir")
            self.addCleanup(far.close)
            slow, plain = (sum(map(len, far.pieces("It is a long way.", *pace))) for pace in ((.94,), ()))
            self.assertTrue(far.used_remote)
            self.assertEqual(asked, [{"text": "It is a long way.", "pace": .94} if paces else {"text": "It is a long way."}, {"text": "It is a long way."}])
            self.assertEqual(slow > plain, paces)


class AnExpressiveVoice(unittest.TestCase):
    """The way for it, with a tone in its place. No model is loaded and none was tried."""

    def test_the_setting(self):
        said = []
        s = replace(Settings(), voices={"eitan": "expressive:stand-in"})
        self.assertIsInstance(choose(s, PROFILES["eitan"], Kokoro(), frozenset(), said.append), Expressive)
        self.assertTrue(any("STAND-IN" in x for x in said))
        for what in ("expressive:voxcpm2", "expressive"):
            voice = choose(replace(s, voices={"eitan": what}), PROFILES["eitan"], Kokoro(), frozenset(), said.append)
            self.assertIs(type(voice), Voiced)
            self.assertIn("NOT used", said[-1])

    def test_all_of_an_answer_or_nothing(self):
        other = Voiced(Loud(), "am_fenrir")
        quick, slow = Expressive(StandIn(), "eitan", other), Expressive(StandIn(slow_s=2), "eitan", other, log=lambda *_: None)
        answer = ("I am sorry to hear that.", "Shall I call somebody?")
        self.assertIs(quick.for_answer(answer), quick)
        self.assertEqual(quick.for_answer(()), other, "an answer that is still being thought of")
        self.assertIs(slow.for_answer(answer), other)
        self.assertEqual([m["about"] for m in quick.program.asked], ["soft, slow and serious", "friendly and curious"])
        self.assertEqual(set(quick.program.asked[0]), {"say", "about", "like", "seed", "within"}, "as trainer/steps/voice_program.py reads it")
        n = len(quick.program.asked)
        self.assertGreater(len(quick.synthesize_paced(answer[0], pace=.94)[0]), 0)
        self.assertEqual(len(quick.program.asked), n, "what is made is not made again")

    def test_in_a_call(self):
        tts = Loud()
        conv, stt, _ = a_call(True, YES, voice=Expressive(StandIn(), "eitan", Voiced(tts, "am_fenrir")))
        talk(conv, stt, ("What is the shelf life of the Brisk syringe?",))
        self.assertTrue(conv.ws.sound)
        self.assertEqual(tts.plain, [], "the other voice says no part of it")


if __name__ == "__main__":
    unittest.main()
