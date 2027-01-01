"""The live face without a graphics card: the stand-in, the moods by the rules, how the pictures keep to the clock of the browser, the line to the face server, the measurement of the lips."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
import wave
import weakref
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageChops

from .. import store
from ..checks import lips
from ..contract import Job, Lesson, examples
from ..contract.models import Clip, Head, Result, Sound
from ..lists import load
from ..live import face, faces, head, session, speech
from ..live.head import head_of
from ..settings import REPO
from ..steps import face as step
from ..steps import voice as own
from ..video import write_clip
from .helper import KIT, MODELS, Folder, with_small_models

LESSON = load("sample_lesson")
CHEERFUL = {e["id"] for e in load("expressions")["expressions"] if not e["serious_lesson"]}
FACE_HERE = KIT.is_dir() and all((MODELS / n).is_file() for n in ("face_landmarks_detector.tflite", "face_detection_yunet_2023mar.onnx"))
needs_a_face = unittest.skipUnless(FACE_HERE, "the kit or the small models are missing on this device")
GREY = Image.new("RGB", (256, 256), (150, 150, 150))


def voice(seconds: float, *loud: tuple[float, float], volume=0.5) -> bytes:
    """Silence with a tone in these parts of it, as 16 bit sound of 16 kHz."""
    t = np.arange(round(seconds * face.RATE)) / face.RATE
    on = np.any([(a <= t) & (t < b) for a, b in loud] or [t < 0], axis=0)
    return (np.sin(t * 1400) * on * volume * 32767).astype("<i2").tobytes()


class StandIn(unittest.TestCase):
    def test_the_mouth_follows_the_loudness(self):
        much = face.loudness(voice(2, (0.4, 0.8), (1.2, 1.6)))
        self.assertEqual(len(much), 50)
        at = lambda t: much[int(t * 25)]  # noqa: E731
        self.assertTrue(at(0.2) < 0.05 and at(1.0) < 0.05 and at(1.8) < 0.05 and at(0.6) > 0.8 and at(1.4) > 0.8, much.round(2))
        self.assertGreater(at(0.40), 0.4, "it opens with the sound and not after it")
        np.testing.assert_allclose(much, face.loudness(voice(2, (0.4, 0.8), (1.2, 1.6), volume=0.1)), atol=0.02)  # a quiet voice opens it as wide
        self.assertEqual(face.loudness(bytes(face.RATE)).max(), 0)

    def test_the_pictures_of_a_sentence(self):
        f = face.PracticeFace(128)
        f.start({"neutral": GREY, "smile": Image.new("RGB", (256, 256), (90, 150, 90))})
        self.assertEqual(f.label, "Practice face")
        all_ = list(f.speak(voice(1, (0, 1))))
        self.assertEqual([round(p.at * 25) for p in all_], list(range(35)))  # and 0.4 seconds in which the mouth closes
        self.assertEqual([round(p.at * 25) for p in f.speak(voice(1), 0.5)], list(range(12, 35)))  # from the middle of a sentence
        got = []
        for p in f.speak(voice(1)):
            got.append(p.expression)
            if len(got) == 10:
                f.expression("smile")
            if len(got) == 20:
                f.stop()
        self.assertEqual(got, ["neutral"] * 10 + ["smile"] * 10)
        f.expression("laugh")  # there is no picture of it: he looks calm
        self.assertEqual(next(f.speak(voice(1))).expression, "neutral")

    @needs_a_face
    def test_only_the_mouth_moves(self):
        picture = face.on_wall(Image.open(KIT / "photos/head_front.png"), 512)
        mouth = face.Mouth(picture)
        self.assertEqual(ImageChops.difference(Image.fromarray(mouth.opened(0)), picture).getbbox(), None)
        left, top, right, bottom = ImageChops.difference(Image.fromarray(mouth.opened(1)), picture).convert("L").point(lambda v: 255 * (v > 12)).getbbox()
        eyes, chin = mouth.points[[159, 386], 1].max(), mouth.points[152, 1]
        size = mouth.head.size * 512
        self.assertTrue(top > eyes + 0.2 * size and bottom < chin + 0.25 * size and right - left < size, (left, top, right, bottom))
        # The head stays where it was, although the chin is lower: the live face must not jump on the body.
        a, b = mouth.head, head_of(Image.fromarray(mouth.opened(1)))
        self.assertLess(max(abs(a.x - b.x), abs(a.y - b.y), abs(a.size - b.size)), 0.012)
        self.assertLess(abs(a.angle - b.angle), 1.5)


class Moods(unittest.TestCase):
    def seen(self, mood: str) -> set[str]:
        s = session.Session(Lesson(**{**LESSON, "mood": mood}), "")
        return {faces.expression_at(s.cues, t / 10, mood) for t in range(int(s.length * 10))}

    def test_they_follow_the_plan(self):
        s = session.Session(Lesson(**LESSON), "")
        for c in (c for c in s.cues if c.what == "expression"):
            self.assertEqual(faces.expression_at(s.cues, c.at + 0.01, s.lesson.mood), c.id)
            self.assertNotEqual(c.id, faces.expression_at(s.cues, c.at - 0.01, s.lesson.mood))
        self.assertLess({"neutral", "smile", "waiting"}, self.seen(s.lesson.mood))

    def test_nothing_cheerful_in_a_serious_lesson(self):
        self.assertFalse(self.seen("serious") & CHEERFUL)
        self.assertIn("serious", self.seen("serious"))
        cheerful = [c.model_copy(update={"at": 0.0, "seconds": 5.0}) for c in session.Session(Lesson(**LESSON), "").cues if c.what == "expression" and c.id == "smile"][:1]
        self.assertEqual((faces.expression_at(cheerful, 1, "serious"), faces.expression_at(cheerful, 1, "cheerful")), ("serious", "smile"))  # whatever a plan says


class Drawn:
    """A face that notes what it has to do."""
    label = "a drawn face"

    def __init__(self) -> None:
        self.now, self.turn = "neutral", 0

    def start(self, pictures):
        self.pictures = pictures

    def speak(self, sound, begin=0.0):
        self.turn += 1
        turn = self.turn
        for k in range(int(begin * 25), int((len(sound) / 32000 + face.TAIL) * 25)):
            if turn != self.turn:
                return
            yield face.Picture(k / 25, b"a picture", self.now)

    def expression(self, id):
        self.now = id

    def stop(self):
        self.turn += 1

    def state(self):
        return {}


class InTheLesson(unittest.IsolatedAsyncioTestCase):
    """The browser is a clock and a list."""

    async def begin(self, mood="cheerful", asks=True):
        self.session, self.got, self.up = session.Session(Lesson(**{**LESSON, "mood": mood}), ""), [], asyncio.Queue()
        said = {c.id: c.seconds for c in self.session.cues if c.what == "say"}

        async def down(part):
            if isinstance(part, str):
                self.got.append(json.loads(part))
            elif self.got[-1]["type"] == "face":
                self.assertEqual(part, b"a picture")
        with_sound = mock.patch.object(faces, "sound_of", lambda file: voice(said[file.relative_to(Path("lesson")).as_posix()]))
        with_sound.start()
        self.addCleanup(with_sound.stop)
        self.run_ = asyncio.create_task(session.run(self.up.get, down, self.session, None, lambda send: faces.Faces(self.session, Drawn, dict, Path("lesson"), self.keep(send))))
        self.addAsyncCleanup(self.end)
        self.tell(type="hello", lesson=self.session.lesson.id, face=asks)

    def keep(self, send):
        self.send = send
        return send

    async def end(self):
        self.run_.cancel()
        await asyncio.gather(self.run_, return_exceptions=True)

    def tell(self, **m):
        self.up.put_nowait(json.dumps(m))

    def faces(self) -> list[dict]:
        return [m for m in self.got if m["type"] == "face"]

    def furthest(self) -> float:
        """The second of the lesson up to which he has pictures."""
        at = {c.step: c.at for c in self.session.cues if c.what == "say"}
        return max((at[m["sound"]] + m["at"] for m in self.faces() if m["sound"] in at), default=0)

    async def test_a_few_seconds_ahead_and_no_further(self):
        await self.begin()
        await asyncio.sleep(0.5)
        self.assertAlmostEqual(self.furthest(), faces.AHEAD, delta=0.3)  # the lesson has not begun yet
        first = self.faces()[0]
        self.assertEqual((first["at"], first["expression"], first["label"]), (0, "smile", "a drawn face"))
        for t in (0.0, 0.5, 1.0):
            self.tell(type="ready", until=t)
            await asyncio.sleep(0.5)
        self.assertAlmostEqual(self.furthest(), 1.5 + faces.AHEAD, delta=0.5)
        each = [(m["sound"], m["at"]) for m in self.faces()]
        self.assertEqual((len(set(each)), sorted(each)), (len(each), each))  # none twice, all in order

    async def test_only_if_the_page_asks_for_them(self):
        await self.begin(asks=False)
        await asyncio.sleep(0.4)
        self.assertEqual(self.faces(), [])
        self.assertIn("plan", [m["type"] for m in self.got])

    async def test_a_jump_begins_there(self):
        await self.begin()
        await asyncio.sleep(0.3)
        cue = next(c for c in self.session.cues if c.what == "say" and c.at > 40)
        self.tell(type="ready", until=cue.at + 1)
        await asyncio.sleep(0.4)
        there = [m for m in self.faces() if m["sound"] == cue.step]
        self.assertAlmostEqual(there[0]["at"], 1, delta=0.2)

    async def test_a_question(self):
        await self.begin()
        await asyncio.sleep(0.3)
        self.tell(type="question", id="q1", at={"step": "s02"}, text="Why?")
        await asyncio.sleep(0.1)
        many = len(self.faces())
        self.tell(type="ready", until=0)  # its clock stands still
        await asyncio.sleep(0.3)
        self.assertEqual(self.faces()[many:], [])  # nothing more for the lesson while he answers
        self.tell(type="go_on")
        await asyncio.sleep(0.5)
        self.assertGreater(len(self.faces()), many)
        each = [(m["sound"], m["at"]) for m in self.faces()]
        self.assertEqual(len(set(each)), len(each))  # the page has kept those of the broken sentence

    async def test_the_sentences_of_an_answer_go_first(self):
        s, got = session.Session(Lesson(**LESSON), ""), []

        async def send(m, picture=b""):
            got.append(m)
        f = faces.Faces(s, Drawn, dict, Path("lesson"), send)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))  # the voice speaks with another rate
            w.writeframes(bytes(2 * 24000))
        hello, asks = (session.READ.validate_python(m) for m in ({"type": "hello", "lesson": s.lesson.id, "face": True}, {"type": "question", "id": "q1", "at": {"step": "s02"}, "text": "Why?"}))
        with mock.patch.object(faces, "sound_of", return_value=voice(1)):
            f.hears(hello)
            await asyncio.sleep(0.2)
            f.hears(asks)
            await asyncio.sleep(0.1)
            many = len(got)
            for id in ("a1", "a2"):
                f.sees(Sound(type="sound", id=id, at=0, text="Because.", seconds=1, question="q1"), out.getvalue())
            for _ in range(200):  # a busy PC needs longer; the order and the number are what counts
                if len(got) - many >= 70:
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.2)  # and nothing more comes
            await f.stop()
        answer = got[many:]
        self.assertEqual([m.sound for m in answer], ["a1"] * 35 + ["a2"] * 35)  # one second and the closing mouth, all at once
        self.assertEqual({m.expression for m in answer}, {"neutral"})

    async def test_a_serious_lesson_stays_serious(self):
        await self.begin("serious")
        await asyncio.sleep(0.4)
        self.assertEqual({m["expression"] for m in self.faces()}, {"serious"})

    async def test_a_face_server_that_goes_away_and_comes_back(self):
        """Without it the lesson goes on. It is tried again, and then he goes on at the same picture."""
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]  # nobody listens there any more
        got, tries, s = [], [], session.Session(Lesson(**LESSON), "")

        async def send(m, picture=b""):
            got.append(m)

        class Breaks(Drawn):
            def speak(self, sound, begin=0.0):
                for n, picture in enumerate(super().speak(sound, begin)):
                    if n == 10:
                        raise ConnectionError("The face server closed the line.")
                    yield picture

        def make():
            tries.append(len(got))
            return face.ServerFace(f"127.0.0.1:{port}") if len(tries) == 1 else Breaks() if len(tries) == 2 else Drawn()
        with mock.patch.object(faces, "AGAIN", 0.02), mock.patch.object(faces, "sound_of", return_value=voice(1)), mock.patch("builtins.print") as said:
            f = faces.Faces(s, make, dict, Path("lesson"), send)
            f.hears(session.READ.validate_python({"type": "hello", "lesson": s.lesson.id, "face": True}))
            for _ in range(200):  # a port at which nobody listens: Windows takes 2 seconds to say so
                await asyncio.sleep(0.05)
                if len(tries) == 3 and len(got) > 40:
                    break
            await f.stop()
        self.assertEqual(tries, [0, 0, 10])
        self.assertEqual([round(m.at * 25) for m in got if m.sound == "s01"], list(range(35)))
        self.assertEqual(said.call_count, 2, said.call_args_list)
        self.assertIn("The live face does not work, it is tried again", said.call_args[0][0])


class FaceServer(unittest.TestCase):
    """The real program with drawn pictures, and the real line to it."""

    def setUp(self):
        self.server = subprocess.Popen([sys.executable, "-X", "utf8", REPO / "trainer/gpu/face_server/server.py", "--drawn", "--port", "0"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.server.stdout.close)
        self.addCleanup(self.server.wait)
        self.addCleanup(self.server.kill)
        self.address = "127.0.0.1:" + self.server.stdout.readline().rsplit(":", 1)[1].strip()

    def face(self) -> face.ServerFace:
        f = face.ServerFace(self.address)
        self.addCleanup(f.close)
        return f

    def test_a_sentence_a_mood_and_a_stop(self):
        f, red, blue = self.face(), Image.new("RGB", (300, 300), (200, 40, 40)), Image.new("RGB", (300, 300), (40, 40, 200))
        f.start({"neutral": red, "smile": blue, "waiting": red})
        self.assertEqual((f.label, f.state()["face"], sorted(f.state()["moods"])), ("", "drawn pictures for the tests", ["neutral", "smile", "waiting"]))
        with mock.patch.object(face.heads, "points_of", return_value=None):  # nobody is in these pictures
            all_ = list(f.speak(voice(1, (0, 1))))
            self.assertEqual([round(p.at * 25) for p in all_], list(range(56)))  # whole groups of 28: the last ones fill the pause after the sentence
            got = f.speak(voice(4), 1.0)
            self.assertEqual(next(got).at, 1)
            f.expression("smile")
            moods = [p.expression for p in got]
            self.assertEqual((moods[0], moods[-1]), ("neutral", "smile"))
            got = f.speak(voice(20))
            next(got)
            f.stop()
            self.assertEqual(list(got), [])
            after = list(f.speak(voice(0.5)))
            self.assertEqual((len(after), after[0].at, after[0].expression), (28, 0, "smile"))
            self.assertGreater(Image.open(io.BytesIO(after[0].jpeg)).getpixel((150, 150))[2], 150)

    def test_the_page_that_was_loaded_again_takes_over(self):
        old = self.face()
        old.start({"neutral": GREY})
        new = self.face()
        new.start({"neutral": GREY})
        with mock.patch.object(face.heads, "points_of", return_value=None):
            self.assertEqual(len(list(new.speak(voice(0.5)))), 28)
            self.assertRaises(OSError, lambda: list(old.speak(voice(0.5))))


class Lips(unittest.TestCase):
    def test_a_known_distance_is_found(self):
        luck = np.random.default_rng(4)
        words = np.convolve(luck.random(3000) > 0.9, np.hanning(17), "same").clip(0, 1)  # 30 seconds of syllables
        for late in (-20, 0, 7, 30):
            seconds, match = lips.distance(np.roll(words, late) + luck.random(3000) * 0.2, words)
            self.assertAlmostEqual(seconds, late / 100, delta=0.012)
            self.assertGreater(match, 0.6)
        half = np.where(np.arange(3000) < 1500, np.nan, np.roll(words, 7))
        self.assertAlmostEqual(lips.distance(half, words)[0], 0.07, delta=0.012)  # he looked away for half of the time
        self.assertLess(lips.distance(luck.random(3000), words)[1], 0.3)  # a mouth that moves by itself
        self.assertEqual(lips.distance(np.full(3000, np.nan), words), (0.0, 0.0))

    def test_one_picture_after_the_other(self):
        """Three minutes of a page are more than the main memory of a PC: never more than two of its pictures at a time, and those that nobody wants are not unpacked."""
        alive, most, unpacked = weakref.WeakSet(), 0, 0

        class Picture(np.ndarray):
            __hash__ = object.__hash__

        class Film:
            def __init__(self, file):
                self.n = -1

            def grab(self):
                self.n += 1
                return self.n < 100

            def get(self, what):
                return self.n * 20.0

            def retrieve(self):
                nonlocal unpacked
                unpacked += 1
                picture = np.zeros((8, 8, 3), np.uint8).view(Picture)
                alive.add(picture)
                return True, picture

            def release(self):
                pass
        with mock.patch.object(lips.cv2, "VideoCapture", Film), mock.patch.object(lips, "_begins", return_value=0.5):
            times = []
            for at, _ in lips.pictures(Path("lesson.webm"), [(1, 2)]):
                times.append(at)
                most = max(most, len(alive))
        self.assertEqual((len(times), times[0], unpacked), (100, 0.5, 50))
        self.assertLessEqual(most, 2)

    @needs_a_face
    def test_on_a_film_of_the_stand_in(self):
        """The face speaks 0.12 seconds too late, and only the seconds that are asked for count."""
        f, luck = face.PracticeFace(320), np.random.default_rng(2)
        f.start({"neutral": Image.open(KIT / "photos/head_front.png")})
        begins = np.cumsum(luck.uniform(0.25, 0.5, 14))
        sound = voice(7, *((b, b + luck.uniform(0.08, 0.2)) for b in begins))
        pictures = [np.asarray(Image.open(io.BytesIO(p.jpeg))) for p in f.speak(sound)]
        with tempfile.TemporaryDirectory() as folder:
            room = Path(folder)
            write_clip(room / "face.mp4", pictures, (320, 320), 25)
            (room / "voice.raw").write_bytes(sound)
            for late in (0, 0.12):
                subprocess.run([lips.imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-itsoffset", str(late), "-i", room / "face.mp4", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", room / "voice.raw",
                                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "pcm_s16le", room / "film.mkv"], check=True)
                found = lips.check(room / "film.mkv", [(0.5, 6)])
                self.assertAlmostEqual(found["seconds"], late, delta=0.03)
                self.assertGreater(found["match"], 0.5)
                self.assertAlmostEqual(found["seen"], 5.5, delta=0.1)


class TheHead(unittest.TestCase):
    def test_a_moving_mouth_does_not_move_the_head(self):
        """He comes nearer by 5 percent, leans by 3 degrees, goes to the right and opens his mouth: only the first three count."""
        start = np.random.default_rng(1).uniform(0.3, 0.7, (468, 3)).astype(np.float32)
        turn = 1.05 * np.exp(1j * np.radians(3))
        now = (start[:, 0] + 1j * start[:, 1]) * turn + 0.02
        points = np.stack([now.real, now.imag, start[:, 2]], 1)
        points[[head.CHIN, head.LOWER_LIP]] += (0, 0.08, 0)
        first = Head(x=0.5, y=0.4, size=0.5, angle=1)
        got, at = head.moved(points, start, first), complex(0.5, 0.4) * turn + 0.02
        for a, b in ((got.x, at.real), (got.y, at.imag), (got.size, 0.525), (got.angle, 4)):
            self.assertAlmostEqual(a, b, 3)


class BestPicture(unittest.TestCase):
    @needs_a_face
    def test_the_best_picture_of_an_expression(self):
        """Open eyes and closed lips, as far away from the calm face as it goes; for "neutral" the calmest one."""
        mouth = face.Mouth(face.on_wall(Image.open(KIT / "photos/head_front.png"), 384))
        calm, spoken = Image.fromarray(mouth.opened(0)), Image.fromarray(mouth.opened(1))
        turned = calm.transform(calm.size, Image.Transform.QUAD, (0, 0, 0, 384, 384, 372, 384, 12))  # a little different, the lips closed
        self.assertEqual(step.best([calm, spoken, turned, calm], "smile"), 2)
        self.assertIn(step.best([calm, spoken, turned, calm], "neutral"), (0, 3))
        # Beside a closed eye it does not count, also when it looks open itself: there the lids are half transparent.
        with mock.patch.object(step, "_eyes", side_effect=[1.0] * 4 + [0.1] + [1.0] * 8):
            self.assertEqual(step.best([calm] * 3 + [turned] + [calm] * 6 + [turned] + [calm] * 2, "smile"), 10)
        self.assertIsNone(step.best([GREY, GREY], "smile"))


class Starts(Folder):
    def test_where_each_mood_begins(self):
        """Without a real clip it is the close-up. The clips of practice mode never count."""
        folder, close_up, best = self.data, Image.new("RGBA", (64, 64), (10, 20, 30, 255)), Image.new("RGBA", (64, 64), (90, 80, 70, 255))
        for name, picture in (("face.png", close_up), ("smile/start.png", best), ("waiting/start.png", best)):
            (folder / name).parent.mkdir(exist_ok=True)
            picture.save(folder / name)
        a = examples.avatar.model_copy(update={
            "poses": [Result(id="face", name="Close-up", state="done", file="face.png")],
            "expressions": [Clip(id=id, name=id, group="Facial expressions", seconds=5, state="done", file=f"{id}/clip.mp4", practice=practice) for id, practice in (("smile", False), ("waiting", True))]})
        got = step.starts(a, folder)
        self.assertEqual(set(got), {e["id"] for e in load("expressions")["expressions"]})
        self.assertEqual({id for id, picture in got.items() if picture.getpixel((5, 5)) == (90, 80, 70, 255)}, {"smile"})


class Film(Folder):
    def test_he_speaks_in_his_own_voice(self):
        """As in a lesson: heard again, kept, and off the graphics card before the face comes. Without a voice of his own the stand-in speaks."""
        (self.data / "voice.wav").write_bytes(b"the voice that I chose")
        a, asked, missing = examples.avatar, [], []
        a = a.model_copy(update={"voice": a.voices[0].id, "voices": [a.voices[0].model_copy(update={"file": "voice.wav", "practice": False})], "others": []})
        text = "Hello, class. What is x?"

        def ask(question: dict) -> dict:
            asked.append(question)
            return {"wav": base64.b64encode(question["shown"].encode()).decode(), "seconds": 1.0, "words": [], "understood": 0.5 if missing else 1.0, "missing": missing, "heard": ""}
        with mock.patch.object(own, "ask", ask), mock.patch.object(store, "there", return_value=True), mock.patch.object(step.HAND, "put_down") as down:
            self.assertEqual(step.spoken(text, a, self.data), ([b"Hello, class.", b"What is x?"], "his own"))
            self.assertEqual(({q["like"] for q in asked}, down.call_count), ({str(self.data / "voice.wav")}, 1))
            step.spoken(text, a, self.data)
            self.assertEqual(len(asked), 2)  # what he has said once is kept
            missing.append("five")
            with self.assertRaisesRegex(SystemExit, "left out “five”"):
                step.spoken("Take away five.", a, self.data)
        stand_in = a.model_copy(update={"voices": [a.voices[0].model_copy(update={"practice": True})]})
        with mock.patch.object(speech.Speech, "there", return_value=True), mock.patch.object(speech.Speech, "speak", lambda self, text, tone="calm": speech.Spoken(text.encode(), 1, ())):
            self.assertEqual(step.spoken(text, stand_in, self.data), ([b"Hello, class.", b"What is x?"], "a stand-in"))

    def test_the_face_and_the_film_get_the_same_sentences(self):
        def wav(rate: int, seconds: float) -> bytes:
            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setparams((1, 2, rate, 0, "NONE", ""))
                w.writeframes(bytes(2 * round(rate * seconds)))
            return out.getvalue()
        for rate in (16000, 48000):  # the face hears 16 kHz, the film has the full sound. Two voices may speak with different rates
            with wave.open(io.BytesIO(step.joined([wav(48000, 1.0), wav(24000, 0.5)], rate))) as w:
                self.assertEqual((w.getframerate(), round(w.getnframes() / rate, 2)), (rate, 2.1))


class TheJob(Folder):
    """face.film, the last job before "ready" at a real place: the program of the face is drawn here, everything around it is real."""

    def setUp(self) -> None:
        super().setUp()
        with_small_models(self.data)
        self.given, self.out, self.asked = self.data / "in", self.data / "out", []
        self.given.mkdir()
        self.out.mkdir()
        (self.given / "voice.wav").write_bytes(b"the voice that I chose")
        for name in ("first.png", "front.png"):
            Image.open(KIT / "photos/head_front.png").save(self.given / name) if FACE_HERE else GREY.save(self.given / name)
        self.job = Job(id="a.face.lips.1", avatar="a", place="modal", kind="face.film", step="face", item="lips", name="Lips and voice", attempt=1, memory_gb=24, minutes=2,
                       inputs={"voice": "voice.wav", "addon": "addon.safetensors", "first": "first.png", "front": "front.png"}, settings={"say": ["Hello, class.", "What is five?"], "names": ["Noa"]})

    def ask(self, question: dict) -> dict:
        self.asked.append(question)
        luck = np.random.default_rng(len(self.asked))
        begins = np.cumsum(luck.uniform(0.25, 0.5, 9))
        with io.BytesIO() as out:
            with wave.open(out, "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(voice(5, *((b, b + luck.uniform(0.08, 0.2)) for b in begins)))
            return {"wav": base64.b64encode(out.getvalue()).decode(), "seconds": 5.0, "words": [], "understood": 1.0, "missing": [], "heard": ""}

    def made(self, film) -> tuple[dict, dict]:
        with mock.patch.object(own, "ask", self.ask), mock.patch.object(step, "film", film), mock.patch.object(step.HAND, "put_down") as down:
            files, checks = step.make(self.job, self.given, self.out)
        self.assertEqual(down.call_count, 1, "the voice leaves the card before the face comes")
        for name in files.values():
            self.assertTrue((self.out / name).stat().st_size > 0, name)
        return files, {c.name: c for c in checks}

    @needs_a_face
    def test_the_film_is_checked_for_words_face_and_lips(self):
        def film(late: float):
            def drawn(sounds, picture, out):
                f = face.PracticeFace(320)
                f.start({"neutral": Image.open(picture)})
                with wave.open(io.BytesIO(step.joined(sounds, 16000))) as w:
                    sound = w.readframes(w.getnframes())
                write_clip(out.with_name("raw.mp4"), [np.asarray(Image.open(io.BytesIO(p.jpeg))) for p in f.speak(sound)], (320, 320), 25)
                (out.parent / "voice.raw").write_bytes(sound)
                subprocess.run([lips.imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-itsoffset", str(late), "-i", out.with_name("raw.mp4"), "-f", "s16le", "-ar", "16000", "-ac", "1",
                                "-i", out.parent / "voice.raw", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", out], check=True)
                return {}
            return drawn
        files, checks = self.made(film(0))
        self.assertEqual(files, {"clip": "lips.mp4", "preview": "lips.webp"})
        self.assertEqual({name: c.ok for name, c in checks.items()}, {"understood words": True, "same face": True, "with the voice": True}, checks)
        self.assertEqual(({q["like"] for q in self.asked}, len(self.asked)), ({str(self.given / "voice.wav")}, 2))
        self.assertIs(self.made(film(0.3))[1]["with the voice"].ok, False, "lips that come 0.3 seconds late are not good")
        with mock.patch.object(step, "SURE", 2):
            loose = self.made(film(0))[1]["with the voice"]
        self.assertEqual((loose.ok, loose.value), (None, None), "what cannot be measured is never called good")

    @needs_a_face
    def test_a_film_without_a_face_is_no_result(self):
        def grey(sounds, picture, out):
            write_clip(out, [np.full((320, 320, 3), 150, np.uint8)] * 40, (320, 320), 25)
        with self.assertRaisesRegex(Exception, "No face is seen"):
            self.made(grey)

    def test_without_the_program_the_job_says_it_in_a_sentence(self):
        with mock.patch.object(own, "ask", self.ask), mock.patch.object(step.HAND, "put_down"), mock.patch.object(store, "there", return_value=False):
            with self.assertRaisesRegex(step.Ended, "The live face is not on this PC yet"):
                step.make(self.job, self.given, self.out)


class TheModel(unittest.TestCase):
    def test_what_is_loaded(self):
        m, ear = store.MODELS["live-face"], store.MODELS["live-face-ear"]
        self.assertFalse([f for f in m.files if "Lite" in f or "LTX" in f])  # never the version for research only
        self.assertEqual((m.with_it, ear.licence, len(m.code[1])), (("live-face-ear",), "apache-2.0", 40))


if __name__ == "__main__":
    unittest.main()
