"""The face, the ear and the voice of the avatar that was called: the real face server and the real speech worker with stand-ins for the models, over real sockets on
loopback. No GPU, no network, no spend. Seconds on a real card are not measured here."""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from uav_backend.live_avatar import LiveAvatarError, StreamingAvatarClient
from uav_backend.live_provider import StaticLiveProvider
from uav_backend.modal_gpu import ModalConfig
from uav_backend.remote_speech import RemoteSTT, RemoteTTS, hint_line, pack_names, worker_device
from uav_backend.speech import STT_PROMPT, Transcript, WhisperSTT
from uav_backend.voice_choice import SPEED, Mixed

REPO = Path(__file__).resolve().parents[2]


def module(file: str):
    path = REPO / file
    if not path.is_file():
        raise unittest.SkipTest(f"the image of the website does not hold {path.name}")
    try:
        spec = importlib.util.spec_from_file_location(path.stem + "_choice", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except ModuleNotFoundError as e:
        raise unittest.SkipTest(f"no {e.name} here") from None
    mod.log = lambda *a: None
    return mod


def accept(test, serve) -> int:
    srv = socket.create_server(("127.0.0.1", 0))
    test.addCleanup(srv.close)

    def loop():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            serve(c)
    threading.Thread(target=loop, daemon=True).start()
    return srv.getsockname()[1]


class Clips:
    """A listening library with one picture: the number of its avatar."""

    def __init__(self, n):
        self.n = n

    def next(self):
        return np.full((4, 4, 3), self.n, np.uint8), bytes([self.n])


class Head:
    """The stand-in for FlashHead: its pictures show the number in the portrait file."""
    slice, hd, detail, model_type, load_s, step_s = 4, None, None, "pro", 0, 0

    def __init__(self, first):
        self.breaks, self.images = False, []
        self.set_image(first)

    def set_image(self, image):
        if self.breaks:
            raise RuntimeError("out of memory")
        self.images.append(image)
        self.n = int(Path(image).read_text())

    def step(self, audio):
        time.sleep(0.01)
        return np.full((self.slice, 4, 4, 3), self.n, np.uint8)


class Face(unittest.TestCase):
    def setUp(self):
        self.fh = module("benchmark/flashhead/pod/fh_stream_server.py")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, n in (("nancy", 1), ("eitan", 2), ("third", 3)):
            (root / name).mkdir()
            (root / name / "portrait.png").write_text(str(n))
        self.first = (root / "nancy/portrait.png", None, None)
        self.head = Head(self.first[0])
        self.avatars = self.fh.Avatars(self.head, root, self.first, lambda image, hd, clips: (None, None, Clips(int(image.read_text())), "stand-in"))
        self.avatars.put_on("nancy", (None, None, Clips(1), "stand-in"))
        self.head.avatars = self.avatars
        p = patch.object(self.fh.Session, "enc", lambda s, img: bytes([int(img[0, 0, 0])]))
        p.start()
        self.addCleanup(p.stop)

        def serve(c):
            if self.avatars.now is None:
                self.avatars.wear("")
            self.fh.Session(c, self.head, SimpleNamespace(av_shift=0)).run()
            c.close()
        self.port = accept(self, serve)

    def call(self, avatar, speak=True):
        """Every picture that the browser would get in this call."""
        shown, events = [], []
        c = StreamingAvatarClient(self.port, lambda b: shown.append((b[4], b[-1])), events.append, log=lambda *a: None, avatar=avatar)
        self.addCleanup(c.close)
        time.sleep(0.2)
        if speak:
            c.begin_turn(1, "calm")
            c.push_audio(1, 0, np.zeros(9600, np.float32), 0.0)
            c.end_turn(1)
            end = time.time() + 5
            while not any(e.get("type") == "turn_done" for e in events) and time.time() < end:
                time.sleep(0.02)
            self.assertTrue(any(kind == 1 for kind, _ in shown))
        c.close()
        time.sleep(0.1)
        return {n for _, n in shown}

    def test_two_calls_two_faces_one_server(self):
        self.assertEqual(self.call("nancy"), {1})
        self.assertEqual(len(self.head.images), 1)  # the one it started with: nothing was loaded again
        self.assertEqual(self.call("eitan"), {2})  # not one picture of the avatar before
        self.assertEqual(self.call("eitan"), {2})
        self.assertEqual(self.call(""), {1})
        self.assertEqual(len(self.head.images), 3)
        self.assertEqual(self.call("third"), {3})
        self.assertLessEqual(len(self.avatars.looks), 2)

    def test_the_old_message_flow_still_works(self):
        self.assertEqual(self.call(None), {1})
        self.head.avatars = None  # a server with one picture: a newer backend sends it nothing new
        self.assertEqual(self.call("nancy"), {1})
        with self.assertRaises(LiveAvatarError) as no:  # never the picture of Nancy for a caller of Jarvis
            self.call("eitan")
        self.assertEqual(no.exception.code, "face")

    def test_no_picture_no_other_face(self):
        for bad in ("nobody", "../nancy", "NANCY"):
            with self.assertRaises(LiveAvatarError):
                self.call(bad)
        self.assertEqual(self.call("eitan"), {2})

    def test_a_change_that_breaks(self):
        self.head.breaks = True
        with self.assertRaises(LiveAvatarError):
            self.call("eitan")
        self.assertIsNone(self.avatars.now)
        self.head.breaks = False
        self.assertEqual(self.call(None), {1})

    def test_not_in_the_middle_of_a_call(self):
        events = []
        c = StreamingAvatarClient(self.port, lambda b: None, events.append, log=lambda *a: None, avatar="nancy")
        self.addCleanup(c.close)
        c.begin_turn(1, "calm")
        c.push_audio(1, 0, np.zeros(2400, np.float32), 0.0)
        time.sleep(0.1)
        c._send(b"V", b'{"avatar": "eitan"}')
        time.sleep(0.3)
        self.assertEqual((c.shown["ok"], self.avatars.now), (False, "nancy"))


class Ear:
    def __init__(self):
        self.heard = []

    def transcribe(self, pcm16, rate, *, hints=""):
        self.heard.append(hints)
        return Transcript("hello")


class Voice:
    sample_rate, voice = 24000, "af_heart"
    k = SimpleNamespace(get_voices=lambda: ["af_heart", "am_michael"])

    def __init__(self):
        self.said = []

    def synthesize(self, text):
        return self.synthesize_styled(text)[0]

    def synthesize_styled(self, text, voice=""):
        self.said.append(voice or self.voice)
        return np.zeros(240, np.float32), 0.0


class Speech(unittest.TestCase):
    def setUp(self):
        self.w = module("benchmark/musetalk/pod/speech_worker.py")
        self.ear, self.voice, self.spare_ear, self.spare_voice, self.logs = Ear(), Voice(), Ear(), Voice(), []
        self.port = accept(self, lambda c: threading.Thread(target=self.w.serve, args=(c, self.ear, self.voice), daemon=True).start())

    def tts(self, voice, port=None):
        t = RemoteTTS(port or self.port, self.spare_voice, self.logs.append, voice=voice)
        self.addCleanup(t.close)
        return t

    def stt(self, hints, port=None):
        s = RemoteSTT(port or self.port, self.spare_ear, self.logs.append, hints=hints)
        self.addCleanup(s.close)
        return s

    def test_hints_and_voice_belong_to_one_call(self):
        a, b, plain = self.stt("Suction Catheter."), self.stt("Insulin Syringe."), self.stt("")
        for s in (a, b, a, plain):
            self.assertEqual(s.transcribe(b"\0\0" * 160, 16000).text, "hello")
        self.assertEqual(self.ear.heard, ["Suction Catheter.", "Insulin Syringe.", "Suction Catheter.", ""])
        a.close()  # a connection that broke: the next one says them again
        a.transcribe(b"\0\0" * 160, 16000)
        self.assertEqual(self.ear.heard[-1], "Suction Catheter.")
        for v in ("am_michael", "af_heart", ""):
            self.tts(v).synthesize("hi")
        self.assertEqual((self.voice.said, self.spare_voice.said, self.logs), (["am_michael", "af_heart", "af_heart"], [], []))
        self.assertEqual(worker_device(self.port), "unknown")

    def test_a_voice_that_is_not_there_is_the_spare(self):
        t = self.tts("bm_other")
        t.synthesize("hi")
        self.assertEqual((self.voice.said, len(self.spare_voice.said), t.used_remote, t.enabled), ([], 1, False, False))

    def test_an_older_worker(self):
        def old(c):
            def run():
                try:
                    while True:
                        n = struct.unpack("<I", self.w.rx(c, 4))[0]
                        body = self.w.rx(c, n)
                        rid = body[1:5]
                        out = {b"S": b"T" + rid + json.dumps(vars(Transcript("old"))).encode(),
                               b"K": b"W" + rid + struct.pack("<If", 24000, 1.0) + b"\0\0"}.get(body[:1], b"X" + rid + b'{"error": "unknown request type"}')
                        c.sendall(struct.pack("<I", len(out)) + out)
                except (ConnectionError, OSError):
                    c.close()
            threading.Thread(target=run, daemon=True).start()
        port = accept(self, old)
        self.assertEqual(self.stt("Names.", port).transcribe(b"\0\0", 16000).text, "old")
        nancy, jarvis = self.tts("af_heart", port), self.tts("am_michael", port)
        nancy.synthesize("hi")
        jarvis.synthesize("hi")
        self.assertEqual((nancy.used_remote, jarvis.used_remote), (True, False))  # never Nancy's voice for Jarvis

    def test_the_large_ear_or_the_small_one(self):
        def make(on):
            return lambda folder, device, kind: SimpleNamespace(device=on(Path(folder).name))
        self.assertEqual(self.w.gpu_ear(make(lambda n: "cuda"), Path("w"), "large-v3-turbo")[1], "large-v3-turbo")
        self.assertEqual(self.w.gpu_ear(make(lambda n: "cpu" if "large" in n else "cuda"), Path("w"), "large-v3-turbo")[1], "base.en")

        def missing(folder, *a):
            if "large" in folder:
                raise OSError("no file")
            return SimpleNamespace(device="cuda")
        self.assertEqual(self.w.gpu_ear(missing, Path("w"), "large-v3-turbo")[1], "base.en")

    def test_the_chosen_voice_is_made_on_the_card(self):
        """kokoro-best: two voices as one, with its pace and its loudness, and the same class as on this computer."""
        made = []

        def create(text, voice, speed, lang):
            made.append((text, float(voice[0]), speed))
            return np.sin(np.arange(24000) * 2 * np.pi * 180 / 24000).astype(np.float32), 24000
        styles = {"am_michael": 1.0, "am_fenrir": 2.0}

        def kokoro():
            return SimpleNamespace(sample_rate=24000, voice="af_heart", lock=threading.Lock(), synthesize=lambda text: self.fail("the plain voice"),
                                   k=SimpleNamespace(get_voices=lambda: list(styles), get_voice_style=lambda n: np.full(4, styles[n], np.float32), create=create))
        here = Mixed(kokoro(), {"am_michael": .7, "am_fenrir": .3}, frozenset({"It is for SPM."}))
        port = accept(self, lambda c: threading.Thread(target=self.w.serve, args=(c, self.ear, kokoro()), daemon=True).start())
        far = RemoteTTS(port, here, self.logs.append, voice=here.far)
        self.addCleanup(far.close)
        sound = far.synthesize("It is for SPM.")
        self.assertTrue(far.used_remote)
        self.assertEqual(made, [("It is for S P M.", made[0][1], SPEED["names"])])
        self.assertAlmostEqual(made[0][1], 1.3, 5)
        np.testing.assert_allclose(sound, here.make("It is for S P M.")[0], atol=1e-3)
        self.assertEqual(far.rest("It is for SPM."), here.rest("It is for SPM."))
        many = len(made)
        far.synthesize("It is for SPM.")  # a card: now it lies ready here
        self.assertEqual((len(made), far.used_remote), (many, False))
        for wrong in ("mix:am_michael=0.7,nobody=0.3", "mix:am_michael=0.7", "mix:", "mix:am_michael=x"):
            self.assertRaises(ValueError, self.w.speaker, kokoro(), wrong)
        old = RemoteTTS(self.port, here, self.logs.append, voice=here.far)  # a worker without this voice: this computer makes it
        self.addCleanup(old.close)
        self.assertGreater(len(old.synthesize("Another one.")), 0)
        self.assertFalse(old.used_remote)

    def test_hints_reach_the_prompt(self):
        asked = []
        stt = WhisperSTT.__new__(WhisperSTT)
        stt.lock, stt.escalate, stt.model = threading.Lock(), None, SimpleNamespace(transcribe=lambda a, **k: (asked.append(k["initial_prompt"]) or [], None))
        stt.transcribe(b"\0\0" * 32000, 16000, hints="Suction Catheter.")
        stt.transcribe(b"\0\0" * 32000, 16000)
        self.assertEqual(asked, [f"Suction Catheter. {STT_PROMPT}", STT_PROMPT])

    def test_names_of_the_cards(self):
        def pack(name, *products):
            return SimpleNamespace(company_title=lambda: name, title=lambda p: p.replace("-", " "), by=["company", *products])
        self.assertEqual(hint_line(pack_names([pack("One", "a-b", "c"), pack("Two", "d")])), "One, Two, a b, d, c.")
        self.assertEqual((hint_line([]), hint_line(["", "x", "x"])), ("", "x."))
        self.assertLessEqual(len(hint_line(f"product {i}" for i in range(500))), 400)


class Settings(unittest.TestCase):
    def test_back_to_the_processor(self):
        with patch.dict("os.environ", {"LIVE_GPU_EAR": "cpu", "LIVE_GPU_VOICE": ""}):
            ep = StaticLiveProvider(1, 2).ep
            self.assertEqual((ep.ear, ep.voice), (False, True))
        with patch.dict("os.environ", {"LIVE_GPU_EAR": "base.en", "LIVE_GPU_VOICE": "CPU"}):
            ep = StaticLiveProvider(1, 2).ep
            self.assertEqual((ep.ear, ep.voice), (True, False))
        self.assertEqual(ModalConfig.from_env(lambda k, d: d).ear, "large-v3-turbo")
        with self.assertRaises(ValueError):
            ModalConfig.from_env(lambda k, d: "tiny" if k == "LIVE_GPU_EAR" else d)

    def test_the_call_asks_for_its_own_avatar(self):
        from uav_backend import conversation
        for part, ear, voice, own in ((None, True, True, "voice"), ("jarvis", True, True, "voice"), ("jarvis", False, True, "voice"), ("jarvis", False, False, "voice"), ("jarvis", True, True, SimpleNamespace(here_only=True))):
            made = {}
            pack = SimpleNamespace(company_title=lambda: "One", title=lambda p: p, by=["catheter"])
            brain = SimpleNamespace(profile=SimpleNamespace(id="eitan", voice="am_michael"), packs=[pack]) if part else None
            ep = SimpleNamespace(stream_port=1, speech_port=2, label="", ear=ear, voice=voice)

            def client(*a, **k):
                made["avatar"] = k["avatar"]
                return SimpleNamespace(hello={}, close=lambda: None)
            conv = SimpleNamespace(live_provider=SimpleNamespace(open=lambda *a: ep), session_tag="s", closed=False, live_request_id="r", ws=SimpleNamespace(send_bytes=None),
                                   on_avatar_event=None, log=lambda *a: None, brain=brain, local_stt="ear", local_tts=own, live_started_at=0.0, lock=threading.RLock(),
                                   turn=None, _live_status=lambda *a, **k: None, _live_fail=lambda *a: self.fail(a), _apply_pending_live=lambda: None)
            with patch.object(conversation, "StreamingAvatarClient", client), patch("uav_backend.remote_speech.worker_device", lambda p: "cuda"):
                conversation.Conversation._live_worker(conv, "r", threading.Event())
            _, stt, tts, _ = conv.pending_live
            self.assertEqual(made["avatar"], "eitan" if part else "")
            self.assertEqual(stt.conn.first if ear else stt, ({"hints": "One, catheter."} if part else None) if ear else "ear")
            if own != "voice":  # chosen by the owner (voice_choice.py): the worker of the card does not have it
                self.assertIs(tts, own)
                continue
            self.assertEqual(tts.conn.first if voice else tts, ({"voice": "am_michael"} if part else None) if voice else "voice")


def opened_on_the_card() -> set[str]:
    """What the worker beside the card opens of this package: read out of the code, so that no list has to remember it. Of speech.py, language.py and interim.py also what they import or read
    only when it is needed; of the others what they import at the start (brain.py and expressive.py are for the lanes of the server, not for the worker)."""
    home, found = REPO / "backend/uav_backend", {"__init__.py"}
    worker = (REPO / "benchmark/musetalk/pod/speech_worker.py").read_text("utf-8")
    due = re.findall(r"from uav_backend\.(\w+) import", worker)
    while due:
        if (name := f"{due.pop()}.py") in found:
            continue
        found.add(name)
        tree = ast.parse((home / name).read_text("utf-8"))
        for node in ast.walk(tree) if name in ("speech.py", "language.py", "interim.py") else tree.body:
            if isinstance(node, ast.ImportFrom) and node.level:
                due += [node.module] if node.module else [a.name for a in node.names]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r"[\w-]+\.(json|txt|csv|bin)", node.value) and (home / node.value).is_file():
                found.add(node.value)
    return found


class Image(unittest.TestCase):
    """No docker here: only that every file that the Dockerfile copies is there and not kept out by .dockerignore."""

    def test_no_file_of_the_ear_and_the_voice_is_forgotten(self):
        """Three lists copy single files for the worker beside the card: the run at Modal, the image of the website, and the bundle for a rented computer."""
        docker, bundle = REPO / "deploy/hostinger/Dockerfile", REPO / "benchmark/musetalk/pod/build_bundle.sh"
        if not docker.is_file():
            self.skipTest("not in the image")
        opened = opened_on_the_card()
        self.assertLessEqual({"speech.py", "language.py", "language_words.json", "speakable.py", "interim.py"}, opened)
        app = (REPO / "backend/modal_live/live_app.py").read_text("utf-8")
        lists = {"live_app.py": set(re.findall(r'"([\w.]+\.(?:py|json))"', app[(at := app.index("    speech = [")):app.index("is_file()", at)])),
                 "Dockerfile": set(re.findall(r"backend/uav_backend/([\w.]+)", next(x for x in docker.read_text("utf-8").splitlines() if x.startswith("COPY") and x.endswith("/opt/live/backend/uav_backend/")))),
                 "build_bundle.sh": set(re.findall(r"\$R/uav_backend/([\w.]+)", bundle.read_text("utf-8")))}
        self.assertEqual({name: sorted(opened - files) for name, files in lists.items()}, dict.fromkeys(lists, []), "opened by the worker and not copied")

    def test_what_modal_needs_is_in_the_image(self):
        file = REPO / "deploy/hostinger/Dockerfile"
        if not file.is_file():
            self.skipTest("not in the image")
        text, ignored = file.read_text("utf-8"), (REPO / ".dockerignore").read_text("utf-8").splitlines()
        copied = {Path(w).name for line in text.splitlines() if line.startswith("COPY") and "/opt/live" in line for w in line.split()[1:-1]}
        for line in text.splitlines():
            if line.startswith("COPY ") and "--from" not in line:
                for source in line.split()[1:-1]:
                    self.assertTrue((REPO / source).exists(), source)
                    if source.startswith("benchmark/"):
                        self.assertIn("!" + source, ignored)
        app = (REPO / "backend/modal_live/live_app.py").read_text("utf-8")
        needed = {Path(n).name for n in re.findall(r'"((?:benchmark|trainer)/[^"]+)"', app)} | {"__init__.py", "speech.py", "voices.py", "voice_choice.py", "speakable.py", "interim.py", "language.py", "language_words.json", "live_app.py"}
        self.assertEqual(copied, needed)
        guide = (REPO / "deploy/hostinger/DEPLOY.md").read_text("utf-8").replace("\\\n", " ")
        packed = next(line for line in guide.splitlines() if line.startswith("tar ") and " -czf " in line).split(" -czf ")[1].split()[1:]
        for line in text.splitlines():
            if line.startswith("COPY ") and "--from" not in line:
                for source in line.split()[1:-1]:
                    self.assertTrue(any(source == p or source.startswith(p + "/") for p in packed), f"{source} is not in the bundle of DEPLOY.md, so the image cannot be built")


if __name__ == "__main__":
    unittest.main()
