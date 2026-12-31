"""The face server: its start (the faster way, the pack of what was compiled), the pictures that are sent while the next ones are made, the face that goes on
listening until the first picture of an answer is there, and the pictures as one H.264 stream.
Stand-ins for torch and FlashHead: no card, no network. That the pack makes a start short, and the speed itself, only a real card can show."""
from __future__ import annotations

import importlib.util
import json
import os
import pickle
import socket
import struct
import sys
import tarfile
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

SOURCE = Path(__file__).resolve().parents[2] / "benchmark/flashhead/pod/fh_stream_server.py"
CARD = {"torch": "2.9.1", "vllm": "", "card": "a card", "code": "abc", "way": "pro no-fp8", "kept": 1}


def server():
    if not SOURCE.is_file():
        raise unittest.SkipTest("the image of the website does not hold the face server")
    try:
        spec = importlib.util.spec_from_file_location("fh_start", SOURCE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except ModuleNotFoundError as e:
        raise unittest.SkipTest(f"no {e.name} here") from None
    mod.said = []
    mod.log = mod.said.append
    return mod


class Case(unittest.TestCase):
    def setUp(self):
        self.fh = server()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.packs = self.dir / "packs"
        p = patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)

    def start(self, writes=10, **other):
        """One start: unpack, compile `writes` files if they are not there, keep. -> (short, written)"""
        c = self.fh.Compiled(self.packs, CARD | other, self.dir / "here")
        short = c.unpack()
        self.assertEqual(os.environ["TORCHINDUCTOR_CACHE_DIR"], str(self.dir / "here"))
        for i in range(writes):
            (self.dir / "here/fx").mkdir(exist_ok=True)
            (self.dir / f"here/fx/{i}").write_text(str(i))
        return short, c.keep()


class Pack(Case):
    def test_compiled_once(self):
        self.assertEqual([self.start(), self.start(), self.start()], [(False, True), (True, False), (True, False)])
        self.assertEqual([p.suffix for p in self.packs.iterdir()], [".tar"])

    def test_another_card_torch_code_or_way(self):
        self.start()
        for other in ({"card": "b"}, {"torch": "2.10"}, {"code": "def"}, {"way": "pro all"}, {"kept": 2}):
            self.assertEqual((self.start(**other), self.start(**other)), ((False, True), (True, False)))
        self.assertEqual((self.start(), len(list(self.packs.iterdir()))), ((True, False), 6))  # and the first one is still there

    def test_a_broken_pack(self):
        self.start()
        pack = next(self.packs.iterdir())
        whole = pack.read_bytes()
        for bad in (b"no tar", b"", whole[: len(whole) // 3 + 100]):
            pack.write_bytes(bad)
            self.assertTrue(self.start()[1], bad[:10])
            self.assertEqual(self.start(), (True, False))

    def test_a_pack_that_did_not_hold_most_of_it(self):
        self.start()
        self.assertEqual((self.start(30), self.start(30)), ((True, True), (True, False)))

    def test_nobody_sees_half_a_pack(self):
        real, seen = tarfile.TarFile.add, []

        def add(tar, *a, **k):
            seen.append([p.suffix for p in self.packs.iterdir()])
            return real(tar, *a, **k)
        with patch.object(tarfile.TarFile, "add", add):
            self.start()
        self.assertEqual(set(seen[0]), {".part"})
        with patch.object(self.fh.os, "replace", side_effect=OSError):  # the call goes on
            self.assertEqual(self.start(card="b"), (False, False))
        self.assertEqual([p.suffix for p in self.packs.iterdir()], [".tar"])

    def test_nothing_out_of_the_folder_and_no_unknown_card(self):
        self.start()
        pack = next(self.packs.iterdir())
        (self.dir / "x").write_text("x")
        with tarfile.open(pack, "w") as tar:
            tar.add(self.dir / "x", arcname="../out")
        self.assertEqual(self.start()[0], False)
        self.assertFalse((self.dir / "out").exists())
        self.assertEqual(self.start(card=""), (False, False))


class Load(Case):
    """FlashHead with made-up modules in the place of torch and the makers' code."""

    def load(self, fast, packs=None, image=Path("a/portrait.png")):
        did = self.did = []
        torch = types.ModuleType("torch")
        torch.bfloat16, torch.cuda = "bf16", SimpleNamespace(synchronize=lambda: None)
        made = types.ModuleType("flash_head.src.pipeline.flash_head_pipeline")
        made.USE_FP8_GEMM = made.COMPILE_MODEL = made.COMPILE_VAE = True
        made.match_and_blend_colors_torch = lambda pictures, start, much: (pictures, start, much)
        made.WanModelAudioProject = type("Net", (), {"from_pretrained": staticmethod(lambda *a, **k: k)})
        pipe = SimpleNamespace(param_dtype="bf16", vae=SimpleNamespace(encode=lambda x: x), reset_person_name=lambda who: did.append(("face", who)))
        inference = types.ModuleType("flash_head.inference")

        def get_pipeline(**k):
            did.append(("pipeline", self.fh.said[-1], os.environ.get("FLASHHEAD_LOSSY_ACCEL"), made.USE_FP8_GEMM))
            return pipe

        class Video(np.ndarray):
            def cpu(self):
                return self

            def numpy(self):
                return np.asarray(self)
        inference.get_pipeline = get_pipeline

        def get_base_data(p, cond_image_path_or_dir, **k):
            what = Path(cond_image_path_or_dir)
            did.append(("picture", sorted(f.name for f in what.glob("*.png")) if what.is_dir() else what.name))
        inference.get_base_data = get_base_data
        inference.get_infer_params = lambda: {"sample_rate": 16000, "tgt_fps": 25, "motion_frames_num": 5, "frame_num": 33, "cached_audio_duration": 8}
        inference.get_audio_embedding = lambda *a: None
        inference.run_pipeline = lambda *a: np.full((33, 2, 2, 3), 9.7, np.float32).view(Video)
        parts = {"torch": torch, "flash_head.inference": inference, "flash_head.src.pipeline.flash_head_pipeline": made}
        for name in ("flash_head", "flash_head.src", "flash_head.src.pipeline"):
            parts[name] = types.ModuleType(name)
            parts[name].__path__ = []
        parts["flash_head"].inference, parts["flash_head.src"].pipeline = inference, parts["flash_head.src.pipeline"]
        parts["flash_head.src.pipeline"].flash_head_pipeline = made
        here, path = os.getcwd(), list(sys.path)
        setting = patch.object(self.fh, "_setting_of_vllm", side_effect=lambda on: did.append(("vllm", on)) or __import__("contextlib").nullcontext())
        about = patch.object(self.fh, "about", lambda code, way: CARD | {"way": way})
        compiled = self.fh.Compiled
        with patch.dict(sys.modules, parts), setting, about, patch.object(self.fh, "Compiled", lambda p, what: compiled(p, what, self.dir / "here")):
            try:
                model = self.fh.FlashHead(self.dir, self.dir, self.dir, image, "pro", 42, fast, packs)
            finally:
                os.chdir(here)
                sys.path[:] = path
        self.made = made
        return model

    def steps(self):
        return [s.removeprefix("STEP ") for s in self.fh.said if s.startswith("STEP ")]

    def test_as_before(self):
        model = self.load("")
        self.assertEqual(self.made.match_and_blend_colors_torch(1, 2, 3), (1, 2, 3))  # untouched
        self.assertEqual(self.did[:2], [("vllm", False), ("pipeline", "STEP loading", None, True)])
        self.assertEqual(self.steps(), ["loading", "compiling"])
        self.assertEqual((model.sample.dtype, int(model.sample[0, 0, 0])), (np.uint8, 9))

    def test_a_second_picture_with_a_serious_face(self):
        person = self.dir / "eitan"
        person.mkdir()
        draw = lambda name, side: (person / name).write_bytes(self.fh.cv2.imencode(".png", np.full((side, side, 3), len(name), np.uint8))[1].tobytes())  # noqa: E731
        draw("portrait.png", 8)
        faces = lambda: [d[1] for d in self.did if d[0] == "face"]  # noqa: E731
        model = self.load("", image=person / "portrait.png")
        model.feel("serious")
        self.assertEqual((self.did[2], faces()), (("picture", "portrait.png"), []))  # there is none: as it was
        draw("portrait_serious.png", 6)
        self.assertEqual(self.load("", image=person / "portrait.png").moods, {})  # another size
        draw("portrait_serious.png", 8)
        model = self.load("", image=person / "portrait.png")
        self.assertEqual(self.did[2], ("picture", ["plain.png", "serious.png"]))  # both are ready before the first call, the plain one first
        plain = model.mark()
        for mood in ("", "glad", "serious", "serious", "neutral", ""):
            model.feel(mood)
        self.assertEqual(faces(), ["serious", "plain"])  # only a change begins anew
        model.pipe.latent_motion_frames = SimpleNamespace(clone=lambda: model.pipe.latent_motion_frames)
        before = model.state()
        model.feel("serious")
        self.assertNotEqual(model.mark(), plain)  # its beginnings are kept under another name
        model.back(before)
        self.assertEqual((model.mood, model.mark(), faces()[-1]), ("", plain, "plain"))
        model.feel("serious")
        model.set_image(person / "portrait.png")  # the next caller
        self.assertEqual(model.mood, "")

    def test_the_faster_ways_and_their_repairs(self):
        for fast in ("no-fp8", "all"):
            model = self.load(fast)
            self.assertEqual(self.did[:2], [("vllm", fast == "all"), ("pipeline", "STEP loading", "1", fast == "all")])
            f = SimpleNamespace(float=lambda: "32 bit")
            self.assertEqual(self.made.match_and_blend_colors_torch(f, f, 0.5), ("32 bit", "32 bit", 0.5))
            self.assertEqual(self.made.WanModelAudioProject.from_pretrained("x"), {"torch_dtype": "bf16"})
            self.assertEqual(model.pipe.vae.encode(SimpleNamespace(to=lambda kind: f"in {kind}")), "in bf16")
            self.assertEqual(int(model.sample[0, 0, 0]), 10)

    def test_the_packages_that_are_not_needed(self):
        with patch.dict(sys.modules):
            self.fh._not_needed()
            import mediapipe  # noqa: F401
            from xfuser.core.distributed import get_sp_group
            from xfuser.core.long_ctx_attention import xFuserLongContextAttention
            self.assertEqual((get_sp_group, xFuserLongContextAttention), (None, None))

    def test_the_parts_of_a_start(self):
        with patch.object(self.fh.Compiled, "keep", autospec=True, side_effect=lambda c: (c.here / "x").write_text("x") and self.keep(c)):
            for want in (["compiling"], ["warming", "recording"]):
                self.fh.said.clear()
                self.load("no-fp8", self.packs)
                self.assertEqual(self.steps(), ["unpacking", "loading", *want, "packing"])

    def setUp(self):
        super().setUp()
        self.keep = self.fh.Compiled.keep


class Model:
    slice, hd, detail, lib, model_type, load_s, step_s, sample = 4, None, None, None, "pro", 0, 0, None
    idle_source = "stand-in"

    def __init__(self, lib, breaks=False):
        self.lib, self.breaks, self.threads, self.n = lib, breaks, set(), 0

    def step(self, audio):
        self.threads.add(threading.get_ident())
        if self.breaks:
            raise RuntimeError("out of memory")
        time.sleep(0.10)
        self.n += 1
        return np.full((self.slice, 4, 4, 3), self.n, np.uint8)


class Sending(Case):
    def talk(self, overlap, chunks=12, breaks=False, cancel_after=None):
        """-> (pictures of the turn, events, seconds, the model, the thread of the call)"""
        lib = SimpleNamespace(next=lambda: (np.zeros((4, 4, 3), np.uint8), b"idle"))
        model, (ours, theirs), me = Model(lib, breaks), socket.socketpair(), []
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)

        def run():
            me.append(threading.get_ident())
            try:
                self.fh.Session(theirs, model, SimpleNamespace(av_shift=0, overlap=overlap)).run()
            except RuntimeError as e:
                me.append(str(e))
            theirs.close()

        def tx(kind, body):
            ours.sendall(struct.pack("<I", len(body) + 1) + kind + body)
        ours.settimeout(20)
        frames, events, began, file = [], [], time.time(), ours.makefile("rb")
        self.addCleanup(file.close)
        with patch.object(self.fh.Session, "enc", lambda s, img: time.sleep(0.02) or bytes([int(img[-1, -1, -1])])):
            t = threading.Thread(target=run)
            t.start()
            tx(b"B", b'{"turn": 1}')
            tx(b"A", struct.pack("<II", 1, 0) + b"\1\0" * (640 * 4 * chunks))
            tx(b"E", b'{"turn": 1}')
            while True:
                try:
                    head = file.read(4)
                except ConnectionError:  # Windows says it so when the server had not read everything
                    break
                if len(head) < 4:
                    break
                body = file.read(struct.unpack("<I", head)[0])
                if body[:1] == b"F" and body[1] == 1:
                    frames.append((struct.unpack("<I", body[6:10])[0], body[-1]))
                    if cancel_after and len(frames) == cancel_after:
                        tx(b"C", b'{"turn": 1}')
                elif body[:1] == b"M":
                    events.append(json.loads(body[1:]))
                    if events[-1]["type"] == "turn_done":
                        break
            seconds = time.time() - began
            ours.shutdown(socket.SHUT_WR)
            t.join(15)
            self.assertFalse(t.is_alive())
        return frames, events, seconds, model, me

    def test_the_same_pictures_in_the_same_order_and_sooner(self):
        slow, fast = self.talk(False), self.talk(True)
        self.assertEqual(slow[0], fast[0])
        self.assertEqual([k for k, _ in fast[0]], list(range(48)))
        self.assertEqual([e["frames"] for e in fast[1] if e["type"] == "turn_done"], [48])
        self.assertLess(fast[2], slow[2] * 0.8)  # 0.10 s of model and 0.08 s of sending: beside each other, not one after the other

    def test_the_model_is_used_by_the_thread_that_loaded_it(self):
        for overlap in (False, True):
            _, _, _, model, me = self.talk(overlap, 2)
            self.assertEqual(model.threads, {me[0]})

    def test_an_interruption(self):
        for overlap in (False, True):
            frames, events, *_ = self.talk(overlap, cancel_after=6)
            self.assertLess(len(frames), 13)
            self.assertEqual([(e["cancelled"], e["frames"]) for e in events if e["type"] == "turn_done"], [(True, len(frames))])

    def test_a_model_that_breaks_closes_the_line(self):
        frames, events, seconds, _, me = self.talk(True, breaks=True)
        self.assertEqual((frames, [e["type"] for e in events], me[1]), ([], ["hello"], "out of memory"))
        self.assertLess(seconds, 5)


class Counting:
    """Listening pictures 1, 2, 3 ... as shades: which one was sent can be seen in it."""

    def __init__(self, size=4):
        self.n, self.size = 0, size

    def next(self):
        self.n += 1
        return np.full((self.size, self.size, 3), self.n % 100, np.uint8), None


class Line(Case):
    """A session with its backend: `got` holds every picture as (seconds, kind, turn, k, picture)."""

    def open(self, model, **args):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.session = self.fh.Session(b, model, SimpleNamespace(**{"av_shift": 0, "jpeg_q": 90} | args))
        self.ours, self.got, self.events = a, [], []
        got, events = self.got, self.events

        def read():
            with a.makefile("rb") as file, __import__("contextlib").suppress(OSError):
                while len(head := file.read(4)) == 4:
                    body = file.read(struct.unpack("<I", head)[0])
                    if body[:1] == b"F":
                        got.append((time.perf_counter(), *struct.unpack("<BII", body[1:10]), body[22:]))
                    elif body[:1] == b"M":
                        events.append(json.loads(body[1:]))
        threads = [threading.Thread(target=t, daemon=True) for t in (read, self.session.run)]
        for t in threads:
            t.start()

        def end():
            a.shutdown(socket.SHUT_RDWR)
            threads[1].join(10)
            b.close()
        self.addCleanup(end)

    def tx(self, kind, body):
        self.ours.sendall(struct.pack("<I", len(body) + 1) + kind + body)

    def say(self, turn, pictures, hold=False, **more):
        self.tx(b"B", json.dumps({"turn": turn, **({"hold": True} if hold else {}), **more}).encode())
        self.tx(b"A", struct.pack("<II", turn, 0) + b"\1\0" * (640 * pictures))
        self.tx(b"E", b'{"turn": %d}' % turn)

    def until(self, f, what, s=10):
        end = time.time() + s
        while not f():
            self.assertLess(time.time(), end, what)
            time.sleep(0.01)

    def done(self, turn):
        return any(e["type"] == "turn_done" and e["turn"] == turn for e in self.events)


class Listening(Line):
    """He goes on listening until his first picture is ready."""

    def setUp(self):
        super().setUp()
        p = patch.object(self.fh.Session, "enc", lambda s, img: bytes([int(img[-1, -1, -1])]))
        p.start()
        self.addCleanup(p.stop)

    def model(self, seconds=0.5, lib=True):
        m = Model(Counting() if lib else None)
        m.step = lambda audio: time.sleep(seconds) or np.full((4, 4, 4, 3), 200 if audio.any() else 50, np.uint8)
        return m

    def test_no_standstill_and_no_picture_out_of_its_place(self):
        for overlap in (False, True):
            self.open(self.model(), overlap=overlap)
            self.until(lambda: len(self.got) > 5, "listening")
            asked = time.perf_counter()
            self.say(1, 16)
            self.until(lambda: self.done(1), "the turn")
            self.until(lambda: self.got[-1][1] == 0, "listening again")
            first = next(i for i, g in enumerate(self.got) if g[1] == 1)
            waited = [g for g in self.got[:first] if g[0] > asked]
            self.assertGreater(len(waited), 8)  # half a second of listening pictures while the model works
            before = [g[4][0] for g in self.got[:first]]
            self.assertEqual(before, list(range(1, first + 1)))  # each one once, in its order
            last = max(i for i, g in enumerate(self.got) if g[1] == 1)
            self.assertEqual([g[1:4] for g in self.got[first:last + 1]], [(1, 1, k) for k in range(16)])
            self.assertAlmostEqual(self.got[first][4][0], round(before[-1] * 6 / 7 + 200 / 7), delta=1)  # it begins as the picture that was seen last

    def test_an_interruption_before_the_first_picture(self):
        self.open(self.model(), overlap=True)
        self.until(lambda: len(self.got) > 3, "listening")
        self.say(1, 16)
        time.sleep(0.15)
        self.tx(b"C", b'{"turn": 1}')
        self.until(lambda: self.done(1), "the end of the turn")
        n = len(self.got)
        self.until(lambda: len(self.got) > n + 5, "listening goes on")
        self.assertEqual([g[4][0] for g in self.got], list(range(1, len(self.got) + 1)))  # nothing of the turn, nothing left out
        self.say(2, 4)
        self.until(lambda: self.done(2), "the next turn")
        self.assertEqual({g[2] for g in self.got if g[1] == 1}, {2})

    def test_an_answer_that_is_held(self):
        """Drawn while the caller may still go on: he listens until G. After C the model stands where it stood before, and nobody saw a picture."""
        for overlap in (False, True):
            model = self.model(0.2)
            model.now, model.steps, step = 0, [], model.step

            def draw(audio):
                model.steps.append(model.now)
                model.now += 1
                return step(audio)
            model.step, model.state, model.back = draw, lambda: model.now, lambda s: setattr(model, "now", s)
            self.open(model, overlap=overlap)
            self.until(lambda: any(e["type"] == "hello" for e in self.events), "hello")
            self.assertTrue(next(e for e in self.events if e["type"] == "hello")["can_hold"])
            self.say(1, 4, hold=True)
            time.sleep(0.6)
            self.assertEqual((model.steps, {g[1] for g in self.got}), ([0], {0}))
            self.tx(b"C", b'{"turn": 1}')
            self.until(lambda: self.done(1), "the end of the dropped turn")
            self.say(2, 4, hold=True)
            time.sleep(0.6)
            self.assertEqual((model.steps, {g[1] for g in self.got}), ([0, 0], {0}))
            went = time.perf_counter()
            self.tx(b"G", b'{"turn": 2}')
            self.until(lambda: self.done(2), "the turn")
            shown = [g for g in self.got if g[1] == 1]
            self.assertLess(shown[0][0] - went, 0.15)  # not the time of drawing again
            self.assertEqual([g[2:4] for g in shown], [(2, k) for k in range(4)])
            self.assertGreater(next(e for e in self.events if e["type"] == "first_frame")["held_ms"], 200)
            idle = [g[4][0] for g in self.got[:self.got.index(shown[0])]]
            self.assertEqual(idle, list(range(1, len(idle) + 1)))  # he listened on, no picture left out

    def test_the_face_of_a_turn(self):
        """Told before the first picture of the turn is drawn; a turn without a mood goes back to the portrait."""
        model, did = self.model(0.05), []
        step = model.step
        model.step, model.feel = lambda audio: did.append("draw") or step(audio), lambda mood: did.append(mood)
        self.open(model, overlap=True)
        self.until(lambda: self.events, "hello")
        self.assertTrue(self.events[0]["can_feel"])
        for turn, mood in ((1, "serious"), (2, "")):
            self.say(turn, 8, **({"mood": mood} if mood else {}))
            self.until(lambda: self.done(turn), "the turn")
        self.assertEqual(did, ["serious", "draw", "draw", "", "draw", "draw"])

    def test_beginnings_that_are_kept(self):
        """--keep. The model's state is a number here: how many times it has drawn."""
        model, folder, name = self.model(0.3), self.dir / "begins", "ab" * 20
        model.now, model.mark, steps, step = 0, lambda: "m", [], model.step

        def draw(audio):
            steps.append(model.now)
            model.now += 1
            return step(audio)
        model.step, model.state, model.back = draw, lambda: model.now, lambda s: setattr(model, "now", s)
        model.begins = self.fh.Beginnings(model, folder, lambda got, f: f.write_bytes(pickle.dumps(got)), lambda f: pickle.loads(f.read_bytes()))
        self.open(model, overlap=True)
        self.until(lambda: self.events, "hello")
        self.assertTrue(self.events[0]["can_keep"])
        self.tx(b"Y", bytes.fromhex(name) + b"\1\0" * (640 * 4))
        self.until(lambda: list(folder.glob("*.pt")), "the file")
        self.assertEqual((steps, model.now, {g[1] for g in self.got}), ([0], 0, {0}))  # nobody saw it, and the model stands where it stood
        for turn, begin, want in ((1, name, [0, 1]), (2, "cd" * 20, [0, 1, 2, 3])):  # the first pictures of turn 1 are there, those of turn 2 are drawn
            asked = time.perf_counter()
            self.tx(b"B", json.dumps({"turn": turn, "begin": begin}).encode())
            self.tx(b"A", struct.pack("<II", turn, 0) + b"\1\0" * (640 * 8))
            self.tx(b"E", b'{"turn": %d}' % turn)
            self.until(lambda: self.done(turn), "the turn")
            shown = [g for g in self.got if g[2] == turn and g[1] == 1]
            self.assertEqual([g[3] for g in shown], list(range(8)))
            self.assertEqual(shown[0][0] - asked < 0.2, begin == name)
            self.assertEqual(steps, want)  # the next pictures go on from the state after the kept ones
        again = self.fh.Beginnings(model, folder, None, lambda f: pickle.loads(f.read_bytes()))  # the next start of the server
        again.reading.join(5)
        self.assertEqual(list(again.kept), [f"m-{name}"])
        model.mark = lambda: "other"  # another person or model: not these pictures
        again.take(name, np.zeros(4 * 640, np.float32))
        self.assertEqual(len(steps), 5)

    def test_an_interruption_while_he_speaks(self):
        """The model still works on pictures that nobody will see: he listens again at once."""
        for overlap in (False, True):
            self.open(self.model(), overlap=overlap)
            self.say(1, 40)
            self.until(lambda: sum(g[1] for g in self.got) >= 4, "the turn")
            time.sleep(0.1)
            cut = time.perf_counter()
            self.tx(b"C", b'{"turn": 1}')
            self.until(lambda: self.done(1), "its end")
            self.assertGreater(time.perf_counter() - cut, 0.25)   # so long the model went on
            self.say(2, 8)
            self.until(lambda: self.done(2), "the next turn")
            after = [g for g in self.got if g[0] > cut + 0.02]
            self.assertLess(after[0][0] - cut, 0.15)
            first = next(i for i, g in enumerate(after) if g[1] == 1)
            self.assertEqual({g[2] for g in after if g[1] == 1}, {2})
            shades = [g[4][0] for g in after[:first]]
            self.assertEqual(shades, list(range(shades[0], shades[0] + first)))
            self.assertEqual([g[3] for g in after if g[1] == 1], list(range(8)))

    def test_an_answer_right_after_an_answer(self):
        self.open(self.model(0.2), overlap=True)
        self.say(1, 8)
        self.until(lambda: any(g[1] == 1 for g in self.got), "the first turn")
        self.say(2, 8)
        self.until(lambda: self.done(2), "the second turn")
        self.assertEqual([g[2:4] for g in self.got if g[1] == 1], [(t, k) for t in (1, 2) for k in range(8)])

    def test_without_clips_the_pictures_that_wait_are_still_shown(self):
        self.open(self.model(0.12, lib=False), overlap=True)
        self.until(lambda: len(self.got) > 5, "listening")
        self.say(1, 8)
        self.until(lambda: self.done(1), "the turn")
        self.assertEqual({g[4][0] for g in self.got if g[1] == 0}, {50})
        self.assertEqual([g[3] for g in self.got if g[1] == 1], list(range(8)))


class Wire(Line):
    """--wire h264."""

    def setUp(self):
        super().setUp()
        try:
            self.fh.Wire()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"no H.264 here: {e!r}")
        import av
        self.av = av

    def model(self):
        m = Model(Counting(64))
        m.step = lambda audio: time.sleep(0.1) or np.full((4, 64, 64, 3), 200, np.uint8)
        return m

    def shades(self, got, reader=None):
        reader = reader or self.av.CodecContext.create("h264", "r")
        out = []
        for g in got:
            frames = reader.decode(self.av.Packet(g[4]))
            self.assertEqual(len(frames), 1)  # none waits for the next one
            out.append(int(frames[0].to_ndarray(format="bgr24")[32, 32, 1]))
        return out

    def test_one_stream_for_listening_and_speaking(self):
        self.open(self.model(), wire="h264", overlap=True)
        self.until(lambda: len(self.got) > 5, "listening")
        self.say(1, 16)
        self.until(lambda: self.done(1), "the turn")
        n = len(self.got)
        self.until(lambda: len(self.got) > n + 5, "listening again")
        got = list(self.got)
        self.assertEqual(self.events[0]["wire"], "h264")
        self.assertTrue(all(g[4][:4] == b"\0\0\0\1" for g in got))
        self.assertEqual([g[4][4] & 31 == 7 for g in got[:4]], [True, False, False, False])  # the first one is whole
        seen = self.shades(got)
        first = next(i for i, g in enumerate(got) if g[1] == 1)
        for shade, n in zip(seen[:first], range(1, first + 1)):
            self.assertAlmostEqual(shade, n, delta=4)
        self.assertAlmostEqual(seen[first + 12], 200, delta=4)

    def test_a_cancelled_picture_is_never_made(self):
        self.open(self.model(), wire="h264", overlap=True)
        self.say(1, 40)
        self.until(lambda: sum(g[1] for g in self.got) > 5, "the turn")
        self.tx(b"C", b'{"turn": 1}')
        self.until(lambda: self.done(1), "its end")
        n = len(self.got)
        self.until(lambda: len(self.got) > n + 5, "listening")
        got = list(self.got)
        self.assertGreaterEqual(self.session.wire.n, len(got))
        self.assertLessEqual(self.session.wire.n, len(self.got) + 1)
        self.assertLess(self.shades(got)[-1], 100)

    def test_it_breaks_in_a_call(self):
        self.open(self.model(), wire="h264", overlap=True)
        self.until(lambda: len(self.got) > 3, "listening")
        self.session.wire.make = lambda picture: 1 / 0
        self.until(lambda: self.got[-1][4][:2] == b"\xff\xd8", "JPEG")
        self.say(1, 8)
        self.until(lambda: self.done(1), "the turn")
        self.assertEqual({g[4][:2] for g in self.got if g[1] == 1}, {b"\xff\xd8"})
        self.assertEqual(sum("JPEG from here on" in str(x) for x in self.fh.said), 1)

    def test_another_avatar_begins_with_a_whole_picture(self):
        model = self.model()
        model.avatars = SimpleNamespace(wear=lambda who: None)
        self.open(model, wire="h264", overlap=True)
        self.until(lambda: len(self.got) > 3, "listening")
        self.tx(b"V", b'{"avatar": "eitan"}')
        self.until(lambda: any(e["type"] == "avatar" and e["ok"] for e in self.events), "the change")
        self.until(lambda: sum(g[4][4] & 31 == 7 for g in self.got) == 2, "a whole picture")
        self.shades(list(self.got))  # and all of it opens

    def test_hd_and_its_ready_clips(self):
        import cv2
        wire = self.fh.Wire()
        picture = np.zeros((1024, 1024, 3), np.uint8)
        picture[:, :, 2] = np.linspace(0, 255, 1024, dtype=np.uint8)
        picture[:, :, 0] = np.linspace(0, 255, 1024, dtype=np.uint8)[:, None]
        ready = cv2.imencode(".webp", picture, [cv2.IMWRITE_WEBP_QUALITY, 95])[1].tobytes()
        reader = self.av.CodecContext.create("h264", "r")
        for p in (picture, ready):
            back = reader.decode(self.av.Packet(wire.make(p)))[0].to_ndarray(format="bgr24")
            self.assertLess(np.abs(back.astype(int) - picture).mean(), 3)  # the colours too

    def test_not_in_this_build(self):
        with patch.dict(sys.modules, {"av": None}), self.assertRaises(ImportError):
            self.fh.Wire()


if __name__ == "__main__":
    unittest.main()
