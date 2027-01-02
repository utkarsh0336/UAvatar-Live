"""Row L11 of docs/STRICT_INTERACTION.md: the measuring of the live call is tested with delays that are known, and its run with the Modal of tests/fake_modal. No card, no face, no voice:
nothing here says how fast the real call is."""
from __future__ import annotations

import ast
import base64
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np

from ..gpu import call_try, cloud
from ..gpu.__main__ import main
from .helper import Folder, drawn
from .modal_here import ModalHere

KNOWN = {"first": 0.4, "batch": 0.9, "stop": 0.12, "lag": 2, "ear": 0.1}


REAL = mock.patch.dict(call_try.WHO, nancy=replace(call_try.WHO["nancy"], real=True))  # as if Nancy were somebody's likeness: what then needs a signed paper


class AtModal(ModalHere, Folder):
    limits = {"steps": dict.fromkeys("abcdef", 0.0) | {"t_call": 3.0}}

    def setUp(self) -> None:
        super().setUp()
        self.papers, self.ears = self.folder(), self.folder()
        change = mock.patch.dict(os.environ, self.modal_env(self.data, **self.limits) | {"TRAINER_CONSENT": str(self.papers), "UAVATAR_EARS": str(self.ears), "FAKE_CALL": json.dumps(KNOWN)})
        change.start()
        self.addCleanup(change.stop)
        for at in (mock.patch.object(call_try, "TRIES", 3),):
            at.start()
            self.addCleanup(at.stop)
        (self.data / "avatars/eitan/photos").mkdir(parents=True)
        (self.data / "avatars/eitan/photos/head_front.png").write_bytes(drawn((300, 300), kind="PNG"))
        for name in ("small", "small.en"):  # as if the copies of this PC had gone there before
            at = self.home / f"volumes/uavatar-live-models/speech/whisper/{name}/model.bin"
            at.parent.mkdir(parents=True)
            at.write_bytes(b"an ear")
            (self.ears / name).mkdir(parents=True)
            (self.ears / name / "model.bin").write_bytes(b"an ear")
        at = self.home / "volumes/uavatar-models/VoxCPM2/checksums.json"
        at.parent.mkdir(parents=True)
        at.write_bytes(b"{}")
        for who in ("nancy", "eitan"):
            at = self.home / f"volumes/uavatar-live-models/portraits/{who}/portrait.png"
            at.parent.mkdir(parents=True)
            at.write_bytes(b"a picture")

    def signed(self, **more) -> None:
        (self.papers / "paper.pdf").write_bytes(b"signed")
        (self.papers / "nancy.json").write_text(json.dumps({"signed": "2027-01-02", "paper": "paper.pdf", "allows": ["generated video", "rented machine"]} | more), "utf-8")

    def measured(self, which: int = 0) -> dict:
        return json.loads(sorted(self.private.glob("runs/call-*/measured.json"))[which].read_text("utf-8"))

    def near(self, block: dict, what: str, at: float, more: float) -> None:
        v = block["numbers"][what]
        self.assertGreaterEqual(v["p50"], at - 0.02, what)
        self.assertLess(v["p50"], at + more, (what, v, block["rows"]))

    def test_the_known_delays_come_out_and_the_card_is_given_back(self) -> None:
        entry = call_try.step(lambda _: None, ("jarvis", "eitan"))[0]
        self.assertEqual((entry["open"], entry["nothing_runs"], self.working()), (False, True, []), self.logs())
        said = self.measured()
        self.assertEqual((said["problem"], sorted(said["blocks"])), ("", ["eitan/all", "eitan/face", "jarvis/all", "jarvis/face"]), self.logs())
        self.assertLessEqual({"app", "container"}, set(said["warm"]["parts"]))
        for name in ("jarvis/face", "jarvis/all"):
            b = said["blocks"][name]
            self.near(b, "sound_to_picture", 0.4, 0.25)
            self.near(b, "stop_to_last", 0.0, 0.16)
            self.assertAlmostEqual(b["per_second"]["p50"], 28 / 0.9, delta=6)
            self.assertGreater(b["listening_per_second"], 18)
            self.assertEqual((b["interval_speaking"]["p50"], b["interval_speaking"]["p95"], b["late"]), (0.04, 0.04, 0), "it is ahead: nothing stops")
            self.assertEqual(b["numbers"]["lips"]["p50"], 80, "two pictures late, as it was told")
            self.assertEqual((b["memory_gb"], b["load"]["p50"]), (31.5, 88))
        b = said["blocks"]["jarvis/all"]
        self.assertTrue(b["partials"])
        self.near(b, "clause_to_words", 0.1, 0.45)  # the ear, and at most one wait until the next question
        self.near(b, "onset_to_words", 0.25, 0.5)
        self.near(b, "onset_to_stop", 0.25, 0.6)
        self.near(b, "end_to_text", 0.1, 0.25)
        self.assertNotIn("clause_to_words", [k for k, v in said["blocks"]["jarvis/face"]["numbers"].items() if v["n"]])
        self.assertEqual(list(said["ears"]), ["small/float16", "small/int8_float16", "large-v3-turbo/float16", "small.en/float16", "base.en/float16"])
        small, base = said["ears"]["small/float16"], said["ears"]["base.en/float16"]
        self.assertEqual({k: (v["n"], v["p50"], v["p95"]) for k, v in small["times"].items()}, dict.fromkeys((f"{way}/{code}" for way in ("listens", "speaks") for code in call_try.LANGUAGES), (1, 0.06, 0.06)))
        self.assertEqual({k: v["p50"] for k, v in base["times"].items()}, {"listens/en": 0.02, "speaks/en": 0.02}, "an English ear is not asked for Hindi")
        self.assertEqual((small["language_right"], small["before_gb"], small["memory_gb"], len(small["texts"])), (dict.fromkeys(call_try.LANGUAGES, [2, 2]), 31.5, 32.6, 4))
        for code, t in said["talks"].items():
            self.assertEqual((t.get("problem"), t["tries"], t["language_right"]), (None, 1, [2, 2]), code)
            self.assertEqual(t["numbers"]["clause_to_words"]["n"], 4, "each word of the person is found in what the ear wrote")
            self.near(t, "onset_to_stop", 0.25, 0.6)
        self.assertEqual((list(said["talks"]), said["talks"]["he"]["voices"]), (["es", "hi", "he"], "VoxCPM2, both"))
        small = said["small sounds"]
        self.assertEqual((small["wrong_stops"], small["missed_stops"]), ([0, 10], [0, 10]), small["rows"])
        voice = said["voice"]
        self.assertEqual({k: v["heard"]["p50"] for k, v in voice["times"].items()}, dict.fromkeys((f"{way}/{code}" for way in ("listens", "speaks") for code in call_try.LANGUAGES), 0.03))
        self.assertEqual((voice["before_gb"], voice["memory_gb"]), (31.5, 37.5))
        self.assertEqual(sorted(said["rows"]), [f"L{n:02}" for n in range(1, 12)])
        self.assertIn("hums that would have stopped him: 0 of 10", said["rows"]["L06"])
        self.assertIn("Hebrew 2 of 2", said["rows"]["L09"])
        self.assertIsNone(entry["verdict"]["good"])
        self.assertFalse((self.private / "call-measured.json").exists(), "numbers of a stand-in are never kept as measured")
        with self.assertRaisesRegex(cloud.Refused, "NOT RUN"):
            call_try.table()
        self.assertTrue((self.home / "volumes/uavatar-live-models/portraits/teacher-eitan/portrait.png").is_file())

    def test_a_face_that_breaks_gives_the_card_back_and_keeps_what_was_measured(self) -> None:
        with mock.patch.dict(os.environ, FAKE_CALL=json.dumps(KNOWN | {"dies": 4})):
            entry = call_try.step(lambda _: None, ("jarvis",))[0]
        said = self.measured()
        self.assertEqual(list(said["blocks"]), ["jarvis/face"], f"it ended before its first numbers: {said['problem']}")
        self.assertTrue(said["problem"])
        self.assertEqual((self.working(), entry["nothing_runs"], len(self.calls())), ([], True, 1))

    def test_a_hum_that_stops_him_is_counted_and_a_lost_voice_costs_only_hebrew(self) -> None:
        how = KNOWN | {"vox": "the card is full", "mishears": {"af_bella Uh-huh.": "Hello there", "am_adam Wait.": "10"} | {f"{call_try.PERSON} {text}": " " for text, _ in call_try.STOPS}}
        def page(work) -> None:  # the face server speaks with one caller at a time: when the page comes, our own line has to be closed
            line = call_try.Face(work.ports["face"])
            self.addCleanup(line.close)
            work.said["page_had_the_line"] = line.hello["type"]
            line.close()
        with mock.patch.object(call_try.Measures, "_pages", page), mock.patch.dict(os.environ, FAKE_CALL=json.dumps(how)), mock.patch.object(call_try, "WAYS", ("all",)), mock.patch.object(call_try, "TRIES", 1):
            call_try.step(lambda _: None, ("jarvis",))
        said = self.measured()
        self.assertEqual(said.get("page_had_the_line"), "hello", said["problem"])
        b = said["blocks"]["jarvis/all"]
        self.assertEqual((b["not_stopped"], b["numbers"]["onset_to_stop"]["n"]), ({"words": [1, 1]}, 0), "he spoke, and the ear wrote nothing: that is a miss, and not a missing number")
        small = said["small sounds"]
        self.assertEqual((small["wrong_stops"], small["missed_stops"]), ([1, 10], [1, 10]), small["rows"])
        self.assertEqual([r["said"] for r in small["rows"] if r["voice"] == "af_bella" and r["does"] == "stop"], ["Uh-huh.", "Actually,", "Wait."])
        self.assertEqual((said["problem"], said["voice"]["problem"], said["talks"]["he"]["problem"]), ("", "the card is full", "no Hebrew voice: the card is full"))
        self.assertEqual((said["talks"]["es"]["language_right"], sorted(said["ears"]["small/float16"]["language_right"])), ([2, 2], ["en", "es", "hi"]))
        self.assertEqual(call_try.more_to_do(said), ["talk he", "voice"], "the next run does only these")
        self.assertIn("NOT RUN: no Hebrew voice: the card is full", call_try.table(said | {"stand_in": False}))

    def test_without_voxcpm_nothing_is_started(self) -> None:
        (self.home / "volumes/uavatar-models/VoxCPM2/checksums.json").unlink()
        with self.assertRaisesRegex(cloud.Refused, "only voice for Hebrew.*gpu fill voice"):
            call_try.step(lambda _: None, ("jarvis",))
        self.assertEqual(self.calls(), [])

    def test_an_ear_without_partial_words_is_said_and_not_made_up(self) -> None:
        with mock.patch.dict(os.environ, FAKE_CALL=json.dumps(KNOWN | {"partials": False, "batch": 1.5})), mock.patch.object(call_try, "WAYS", ("all",)), mock.patch.object(call_try, "TRIES", 1):
            call_try.step(lambda _: None, ("jarvis",))
        b = self.measured()["blocks"]["jarvis/all"]
        self.assertFalse(b["partials"])
        self.assertEqual((b["numbers"]["clause_to_words"], b["numbers"]["onset_to_stop"]), ({"n": 0}, {"n": 0}))

        self.assertLess(b["per_second"]["p50"], 22)
        self.assertGreater(b["late"], 0, "and a card that is too slow is seen: 28 pictures in 1.5 s")
        self.assertAlmostEqual(b["interval_speaking"]["most"], 1.5 - 27 / 25, delta=0.15)

    @REAL
    def test_a_real_person_only_with_her_signed_paper(self) -> None:
        for paper in (None, {"allows": ["generated video"]}, {"paper": "gone.pdf"}, {"signed": ""}):
            if paper is not None:
                self.signed(**paper)
            with self.assertRaisesRegex(cloud.Refused, "signed consent is not there.*--who jarvis,eitan"):
                call_try.step(lambda _: None)
        self.assertEqual((self.calls(), (self.home / "words.txt").exists()), ([], False), "not even a question at Modal")
        self.signed()
        self.assertEqual(call_try.consent("nancy"), "")

    def test_the_limits(self) -> None:
        walls = json.loads((self.private / "walls.json").read_text("utf-8"))
        for steps, why in (({}, "no limit for this test"), ({"t_call": 0.05}, "does not begin: its wall")):
            (self.private / "walls.json").write_text(json.dumps(walls | {"steps": dict.fromkeys("abcdef", 0.0) | steps}), "utf-8")
            with self.assertRaisesRegex(cloud.Refused, why):
                call_try.step(lambda _: None, ("jarvis",))
        self.assertEqual(self.calls(), [])
        (self.private / "walls.json").write_text(json.dumps(walls | {"month": 500.0, "steps": dict.fromkeys("abcdef", 0.0) | {"t_call": 400.0}}), "utf-8")
        with mock.patch.object(cloud, "_run", lambda kind, entry, word, order, shown, what: entry | {"followed": True}):
            entry = call_try.step(lambda _: None, ("jarvis",))[0]
        self.assertLessEqual(entry["deadline_s"], call_try.MOST_MINUTES * 60, "a large limit does not make the run longer")

    def test_this_pc_dies_in_the_middle(self) -> None:
        code = "from trainer.gpu import call_try; call_try.TRIES = 20; call_try.step(print, ('jarvis',))"
        pc = subprocess.Popen([sys.executable, "-X", "utf8", "-c", code], cwd=cloud.REPO, env=dict(os.environ), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.wait(lambda: '"ready"' in self.logs(), 60, say="it was never ready")
        pc.kill()
        pc.wait()
        self.wait(lambda: not self.working(), 40, say="the card does not notice that nobody is there any more")
        self.assertTrue(self.book()[-1]["open"])
        with mock.patch.object(call_try, "WAYS", ("face",)):
            entry = call_try.step(lambda _: None, ("jarvis",))[0]
        old, new = self.book()
        self.assertEqual((old["open"], old["lost"], new["open"], len(self.calls())), (False, True, False, 2), "the old one is settled first, then the next one begins")
        self.assertTrue(0 < old["dollars"] < 0.2, f"at most from its start until now, not its whole limit: {old['dollars']}")
        self.assertLessEqual(old["dollars"] + new["reserved"], 3.0, "both together stay inside the one limit")
        self.assertEqual(list(self.measured(-1)["blocks"]), ["jarvis/face"], entry)

    def test_its_time_is_over_in_the_middle(self) -> None:
        live = call_try.as_live
        with mock.patch.object(call_try, "as_live", lambda order, env: live(order | {"deadline": 42}, env)), mock.patch.object(call_try, "TRIES", 20):
            began = time.monotonic()
            entry = call_try.step(lambda _: None, ("jarvis",))[0]
        self.assertLess(time.monotonic() - began, 60)
        self.assertEqual((self.working(), entry["nothing_runs"]), ([], True))
        self.assertTrue(self.measured()["problem"])


class TheNumbers(unittest.TestCase):
    def setUp(self) -> None:
        at = mock.patch.object(cloud, "cli", side_effect=AssertionError("this asks Modal"))
        at.start()
        self.addCleanup(at.stop)

    def test_the_lag_of_the_lips(self) -> None:
        level = np.repeat([0, 1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 0] * 6, 3).astype(float)
        sound = (np.repeat(level, 640) * 9000 * np.sign(np.sin(np.arange(len(level) * 640)))).astype("<i2").tobytes()
        for lag in (-3, 0, 2, 5):
            self.assertEqual(call_try.lips_lag(np.roll(level, lag), sound), lag * 40)
        self.assertIsNone(call_try.lips_lag(np.zeros(72), sound), "a mouth that stands still says nothing")
        dark = np.full((len(level), 30, 40), 90.0)
        dark[level > 0, 8:20, 6:34] = 10
        self.assertGreater(np.corrcoef(call_try.opening(dark), level)[0, 1], 0.99, "open is more, also when it is open for most of the time")

    def test_the_lips_out_of_the_stream_of_the_real_face(self) -> None:
        """The card sends H.264: every picture comes out again, in its order, and the two pictures by which the mouth is late are found."""
        import imageio_ffmpeg

        level = np.repeat(np.random.default_rng(1).choice([0, 0.3, 0.6, 1], 30), 3)
        sound = (np.repeat(level, 640) * 9000 * np.sign(np.sin(np.arange(len(level) * 640)))).astype("<i2").tobytes()
        films = np.full((len(level), 256, 256, 3), 90, np.uint8)
        for k in range(2, len(level)):
            films[k, 150:150 + int(45 * level[k - 2]), 90:165] = 10
        stream = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "256x256", "-r", "25", "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                                 "-tune", "zerolatency", "-f", "h264", "-"], input=films.tobytes(), capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        greys = call_try.small([stream[:700], stream[700:]], True)
        self.assertEqual(len(greys), len(level))
        mouth = np.stack([g[48:78, 28:68] for g in greys]).astype(np.float32)
        self.assertEqual(call_try.lips_lag(call_try.opening(mouth), sound), 80)

    @REAL
    def test_the_table_lowers_no_target(self) -> None:
        fine = {"n": 20, "p50": 0.1, "p95": 0.2, "most": 0.3}
        names = {name: dict(fine) for name, *_ in call_try.ROWS if not name.startswith("page_")} | {"lips": {"n": 20, "p50": 40, "p95": 120, "most": 120}}
        b = {"at": "2027-01-04 10:00", "tries": 20, "late": 1, "pictures": 1000, "listening_per_second": 25.0, "memory_gb": 33.0, "load": {"n": 9, "p50": 80, "p95": 97}, "numbers": names,
             "per_second": {"n": 20, "p50": 29.0, "p95": 24.1}}
        said = {"blocks": {"jarvis/all": b}, "card": "RTX-PRO-6000", "stand_in": False}
        rows = call_try.table(said).splitlines()
        self.assertTrue(any("pictures a second while he speaks" in r and r.endswith("| FAIL |") for r in rows))
        self.assertTrue(any("lips against sound" in r and "in the pictures" in r and r.endswith("| FAIL |") for r in rows))
        self.assertTrue(any("end of a clause" in r and r.endswith("| PASS |") for r in rows))
        self.assertTrue(any("first attentive picture" in r and r.endswith("| NOT RUN |") for r in rows))
        self.assertEqual((sum("everything" in r and "NOT RUN" in r for r in rows), sum("everything" in r and call_try.NO_CONSENT in r for r in rows)), (3, 2), "Nancy has signed nothing")
        says = {r.split(" | ")[0][2:]: r for r in rows if r.startswith("| L")}
        self.assertIn("FAIL: Jarvis, 24.1 pictures a second while he speaks, lips 120 ms", says["L11"])
        self.assertTrue(all("Nancy not measured, no consent; Eitan NOT RUN" in says[x] for x in ("L01", "L02", "L05", "L11")), says)
        self.assertIn("in the page: NOT RUN", says["L05"])
        self.assertIn("| NOT RUN: the talk of 2 to 5 minutes", says["L10"])
        self.assertEqual(sum(r.startswith(("| small", "| base", "| large")) and r.endswith("| NOT RUN |") for r in rows), 14)
        v = {"n": 20, "p50": 0.1, "p95": 0.14, "most": 0.2}
        heard = {"small/float16": {"times": dict.fromkeys(("listens/en", "listens/hi", "speaks/en", "speaks/hi"), v), "language_right": {"en": [20, 20], "hi": [19, 20]}, "before_gb": 20.0, "memory_gb": 21.1, "face_per_second": 27.5},
                 "base.en/float16": {"problem": "the card is full"}}
        rows = call_try.table(said | {"ears": heard}).splitlines()
        self.assertIn("| small, float16 | hi | 20 | 0.1 | 0.14 | 0.1 | 0.14 | 19 of 20 | 20.0; 21.1 | 27.5 |  |", rows)
        self.assertTrue(any(r.startswith("| small, float16 | he |") and r.endswith("NOT RUN: no voice for it |") for r in rows))
        self.assertTrue(any(r.startswith("| L05 |") and "Jarvis 0.1 / 0.2" in r for r in rows), rows)
        self.assertEqual(sum(r.startswith("| L") and "NOT RUN" in r for r in rows), 11, "in some of them only for Eitan")
        self.assertTrue(any("every Hebrew sound (the person and the avatar) by VoxCPM2" in r for r in rows))
        self.assertTrue(any(r.startswith("| base.en") and r.endswith("NOT RUN: the card is full |") for r in rows))
        with self.assertRaises(cloud.Refused):
            call_try.table(said | {"stand_in": True})

    @REAL
    def test_a_try_that_did_not_stop_him_is_no_missing_number(self) -> None:
        """The page writes it as "stopped": false and no time. Without it the row of the silence would look better than it is."""
        rows = [{"page_onset_to_picture": 0.1, "page_onset_to_silence": 0.1, "stopped": True}] * 3 + [{"page_onset_to_picture": 0.1, "stopped": False}, {"page_onset_to_picture": 0.1}]
        fine = {"n": 20, "p50": 0.1, "p95": 0.2, "most": 0.3}
        block = {"at": "2027-01-04 10:00", "tries": 20, "late": 0, "pictures": 1000, "listening_per_second": 25.0, "memory_gb": 33.0, "load": {"n": 0}, "per_second": {"n": 20, "p50": 29.0, "p95": 26.0}}
        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, TRAINER_CONSENT=room):
            work = call_try.Measures(Path(room), {"face": 1, "speech": 2}, [("nancy", "all"), ("jarvis", "all")], {"blocks": {}}, lambda _: None, [], [], "nancy", ["nancy", "jarvis"])
            for who in ("nancy", "jarvis"):
                work.said["blocks"][f"{who}/all"] = work.mine[f"{who}/all"] = block | {"numbers": {"onset_to_stop": dict(fine)}, "not_stopped": {"words": [0, 20]}}

            def page(words, env, **_) -> None:
                hers = [{k: v for k, v in r.items() if k != "page_onset_to_picture"} for r in rows if r.get("stopped") is not False]
                Path(env["OUT"]).write_text(json.dumps({"tries": rows if env["WHO"] == "Jarvis" else hers}), "utf-8")
            with mock.patch.object(call_try.subprocess, "run", page):
                work._pages()
            his, hers = (work.said["blocks"][f"{who}/all"] for who in ("jarvis", "nancy"))
            self.assertEqual((his["not_stopped"], his["numbers"]["page_onset_to_silence"]["n"]), ({"words": [0, 20], "page": [1, 4]}, 3))
            self.assertEqual(hers["not_stopped"]["page"], [0, 3])
            lines = call_try.table(work.said).splitlines()
            silence = [x for x in lines if "| onset to silence, s" in x]
            self.assertTrue("not stopped: 0 of 3" in silence[0] and "| no PASS: only 3 of 20 |" in silence[0], silence)
            self.assertTrue("not stopped: 1 of 4" in silence[1] and "| FAIL" in silence[1], silence)
            for what in ("first attentive picture", "clause to picture"):
                self.assertEqual([x.rsplit("| ", 1)[1] for x in lines if what in x and "in the page" in x][0], "not measured, no consent |", what)
            row = next(x for x in lines if x.startswith("| L05 |"))
            self.assertIn("| L05 | FAIL: did not stop him: Jarvis, in the page, 1 of 4", row)
            self.assertIn("Nancy not measured, no consent", next(x for x in lines if x.startswith("| L01 |")))
            his["numbers"]["page_onset_to_picture"] = hers["numbers"]["page_onset_to_picture"] = dict(fine)
            first = [x for x in call_try.table(work.said).splitlines() if "first attentive picture" in x]
            self.assertEqual([x.rsplit("| ", 1)[1] for x in first], ["not measured, no consent |", "PASS |"], "without her paper a number of her is no proof either")
            his["not_stopped"] = {"page": [0, 4]}
            self.assertNotIn("L05 | FAIL", call_try.table(work.said))

    def test_the_page_gets_a_python_that_has_the_voice_and_the_look_comes_before_the_card(self) -> None:
        """On a laptop "python" was only the way to a shop: the page would have given no number, and the card would have been paid."""
        asked: list[tuple[str, str]] = []

        def run(words, env, **_):
            asked.append((words[0], env["PYTHONPATH"]))
            if words[0] == "python":
                raise FileNotFoundError(words[0])
            return types.SimpleNamespace(returncode=0 if "site-packages" in env["PYTHONPATH"] else 1, stderr="")
        with tempfile.TemporaryDirectory() as room:
            (Path(room) / "backend/.venv/Lib/site-packages").mkdir(parents=True)
            (Path(room) / "frontend/node_modules/playwright-core").mkdir(parents=True)
            with mock.patch.object(call_try, "REPO", Path(room)), mock.patch.object(call_try.subprocess, "run", run), mock.patch.dict(os.environ, PYTHON="", PYTHONPATH="mine"), \
                    mock.patch.object(call_try.tempfile, "gettempdir", lambda: room), mock.patch.object(call_try.shutil, "which", lambda _: "node"):
                said: list[str] = []
                page = call_try.page_there(said.append)
                self.assertEqual([x[0] for x in asked], ["python", sys.executable, sys.executable, sys.executable], "the last one makes the sounds")
                self.assertEqual((page["PYTHON"], page["PYTHONPATH"].split(os.pathsep)[1], page["GRAPHICS"], len(said)), (sys.executable, "mine", "chip", 1))
                (Path(room) / "uavatar-caller").mkdir()
                (Path(room) / "uavatar-caller/words.json").write_text("{}")
                call_try.page_there(said.append)
                self.assertEqual(len(said), 1, "the sounds are made once")
                with mock.patch.object(call_try, "page_python", dict), self.assertRaisesRegex(cloud.Refused, "Nothing was started"):
                    call_try.page_there(said.append)
                with mock.patch.object(call_try.shutil, "which", lambda _: None), self.assertRaisesRegex(cloud.Refused, "node"):
                    call_try.page_there(said.append)
            seen = {}

            def look(words, env, **_) -> None:
                seen.update(env)
                Path(env["OUT"]).write_text(json.dumps({"tries": [{"page_lips": 12.0}], "graphics": "a chip"}), "utf-8")
            work = call_try.Measures(Path(room), {"face": 1, "speech": 2}, [("jarvis", "all")], {"blocks": {}}, lambda _: None, [], [], "jarvis", ["jarvis"], page)
            work.said["blocks"]["jarvis/all"] = {"numbers": {}}
            with mock.patch.object(call_try.subprocess, "run", look):
                work._pages()
            self.assertEqual((seen["PYTHON"], seen["SAID"], work.said["blocks"]["jarvis/all"]["page_graphics"]), (sys.executable, page["SAID"], "a chip"))

    def test_only_half_of_a_run_is_measured_again(self) -> None:
        self.assertEqual(call_try.numbers([0.1 * n for n in range(1, 21)]), {"n": 20, "p50": 1.0, "p95": 1.9, "most": 2.0})
        said = {"blocks": {f"jarvis/{way}": {"not_stopped": {"page": [0, 20]}, "page_tries": 20} for way in call_try.WAYS}, "ears": {f"{name}/{how}": {"times": {"listens/en": {"n": 20}}} for name, how, _ in call_try.EARS},
                "talks": dict.fromkeys(call_try.TALKS, {"tries": 10}), "small sounds": {"rows": [1]}, "voice": {"times": {"listens/en": {}}}}
        with mock.patch.object(call_try, "measured", lambda: said):
            self.assertIn("already", call_try.step(lambda _: None, ("jarvis",))[0]["nothing"])
            self.assertEqual(call_try.pages_to_do({"blocks": {"jarvis/all": {"not_stopped": {"page": [0, 2]}, "page_tries": 2}}}, ("jarvis", "eitan")), ["jarvis"], "a page that broke off after two tries is not done")

    def test_what_misses_its_target_is_a_fail_in_its_row_and_a_few_tries_are_no_pass(self) -> None:
        """Everything here was once printed without FAIL, or as PASS."""
        def v(p95: float, n: int = 20) -> dict:
            return {"n": n, "p50": p95 / 2, "p95": p95, "most": p95}
        b = {"at": "2027-01-04 10:00", "tries": 20, "late": 0, "pictures": 1000, "listening_per_second": 24.1, "memory_gb": None, "load": {"n": 0}, "per_second": v(26.0), "clauses": 80, "page_tries": 20,
             "not_stopped": {"words": [0, 20], "page": [0, 20]},
             "numbers": {"clause_to_words": v(0.3, 41), "onset_to_stop": v(0.9), "page_onset_to_silence": v(0.95), "page_onset_to_picture": v(0.1, 12), "page_clause_to_picture": v(1.6), "page_lips": v(20, 2), "lips": v(40)}}
        talk = {"tries": 10, "at": b["at"], "numbers": {}, "per_second": v(26.0), "language_right": [4, 20]}
        text = call_try.table({"blocks": {"jarvis/all": b}, "talks": {"hi": talk}, "small sounds": {"rows": [1], "wrong_stops": [6, 10], "missed_stops": [0, 10]}})
        rows = text.splitlines()
        says = {r.split(" | ")[0][2:]: r.split(" | ", 1)[1] for r in rows if r.startswith("| L")}
        for row, why in (("L01", "only 12 of 20 seen"), ("L02", "only 41 of 80 seen"), ("L05", "onset to silence"), ("L06", "6 of 10"), ("L09", "Hindi 4 of 20; Spanish NOT RUN; Hebrew NOT RUN"), ("L11", "24.1 while he listens")):
            self.assertTrue(says[row].startswith("FAIL: ") and why in says[row], (row, says[row]))
        ends = {what: next(r for r in rows if what in r).rsplit("| ", 1)[1] for what in ("while he listens | card", "first attentive picture", "to its word, s; seen only 41 of 80", "clause to picture", "onset to silence, s", "memory of the card")}
        self.assertEqual(ends, dict.fromkeys(ends, "FAIL |") | {"first attentive picture": "FAIL (fewer than 20) |", "memory of the card": "NOT RUN |"})
        self.assertIn("| no PASS: only 2 of 20 |", next(r for r in rows if "lips against sound, ms | in the page" in r))
        self.assertTrue(next(r for r in rows if r.startswith("| Hindi |")).endswith("| FAIL |"))

    def test_numbers_of_a_program_that_was_killed_are_not_paid_twice(self) -> None:
        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", lambda: Path(room)):
            run = Path(room) / "runs/call-20270104-1000"
            run.mkdir(parents=True)
            self.assertEqual(call_try.measured(), {"blocks": {}})
            (run / "so-far.json").write_text(json.dumps({"blocks": {"jarvis/face": {"tries": 20}}, "stand_in": False}), "utf-8")
            self.assertEqual(list(call_try.measured()["blocks"]), ["jarvis/face"])
            (Path(room) / "call-measured.json").write_text(json.dumps({"blocks": {"jarvis/face": {"tries": 7}, "jarvis/all": {"tries": 20}}, "talks": {"es": {"tries": 10}}}), "utf-8")
            os.utime(call_try._papers(), (1, 1))
            self.assertEqual({k: b["tries"] for k, b in call_try.measured()["blocks"].items()}, {"jarvis/face": 20, "jarvis/all": 20}, "what the killed one did not reach stays as it was")
            self.assertIn("es", call_try.measured()["talks"])
            call_try._papers().unlink()
            (run / "so-far.json").write_text(json.dumps({"blocks": {"jarvis/face": {"tries": 20}}, "stand_in": True}), "utf-8")
            self.assertEqual(call_try.measured(), {"blocks": {}}, "a stand-in's numbers never count")
            (run / "so-far.json").write_text(json.dumps({"blocks": {"jarvis/face": {"tries": 20}}, "stand_in": False}), "utf-8")
            (run / "measured.json").write_text("{}", "utf-8")
            self.assertEqual(call_try.measured(), {"blocks": {}}, "that run came to its end: what it kept stands in the other file")

    def test_a_page_with_fewer_tries_does_not_wipe_the_better_one(self) -> None:
        with tempfile.TemporaryDirectory() as room, mock.patch.object(call_try.subprocess, "run", lambda *_, env, **__: Path(env["OUT"]).write_text(json.dumps({"tries": [{"page_lips": 20, "stopped": True}] * 2}), "utf-8")):
            work = call_try.Measures.__new__(call_try.Measures)
            old = {"tries": 20, "numbers": {"page_lips": {"n": 17}}, "page_tries": 17}
            work.pages, work.said, work.root, work.page = ["jarvis"], {"stand_in": False, "blocks": {"jarvis/all": old}}, Path(room), {}
            work.ports, work.shown = {"face": 1, "speech": 2}, lambda _: None
            work._pages()
            self.assertEqual((old["page_tries"], old["numbers"]["page_lips"]["n"]), (17, 17))
            self.assertIn("only 2 tries this time", old["page_problem"])
            old["page_tries"] = 0
            work._pages()
            self.assertEqual((old["page_tries"], old["numbers"]["page_lips"]["n"], "page_problem" in old), (2, 2, False))

    def test_nobody_of_the_three_is_a_real_person(self) -> None:
        with mock.patch.dict(os.environ, TRAINER_CONSENT="nowhere"):
            self.assertEqual([call_try.consent(w) for w in call_try.WHO], ["", "", ""], "pictures made by AI need no paper")

    def test_no_card_when_only_an_ear_without_a_yes_is_left(self) -> None:
        with mock.patch.multiple(call_try, measured=lambda: {"blocks": {f"jarvis/{w}": {} for w in call_try.WAYS}}, ears_to_hear=lambda _: list(call_try.EARS[1:2]), more_to_do=lambda _: [], pages_to_do=lambda *_: [],
                                 portraits=lambda *_: None, ears_there=lambda *_: [], image_there=lambda _: self.fail("nothing is built for nothing")), \
                mock.patch("trainer.gpu.speaking.left_of", lambda *_: 4.0), mock.patch.multiple(cloud, ledger=lambda: {"steps": []}, rates=dict, per_hour=lambda *_, **__: 3.0, gpu_step=lambda *_, **__: self.fail("a card for nothing")):
            self.assertIn("without your yes", call_try.step(lambda _: None, ("jarvis",))[0]["nothing"])

    def test_every_picture_that_misses_is_in_the_row_of_the_whole(self) -> None:
        """L11 was silent about late pictures, the lips in the page and the face alone, and two tries were a PASS."""
        def b(**more: object) -> dict:
            v = {"n": 20, "p50": 30.0, "p95": 26.0, "most": 30.0}
            return {"at": "", "tries": 20, "late": 0, "pictures": 1000, "listening_per_second": 25.0, "memory_gb": 30.0, "load": {"n": 1}, "per_second": v, "numbers": {}} | more
        said = {"blocks": {"jarvis/all": b(late=200, numbers={"page_lips": {"n": 20, "p50": 300, "p95": 400, "most": 400}}), "jarvis/face": b(per_second={"n": 2, "p50": 12.0, "p95": 12.0, "most": 12.0}),
                           "eitan/all": b(tries=2, per_second={"n": 2, "p50": 30.0, "p95": 26.0, "most": 30.0})}}
        row = call_try.for_rows(said)["L11"]
        self.assertTrue(row.startswith("FAIL: Jarvis, 20.0 % late pictures, lips in the page 400 ms; Jarvis, the face alone, 12.0 pictures a second while he speaks. "), row)
        his = call_try.table(said).split("| Eitan, face, ear and voice |")[1].splitlines()
        self.assertTrue(all(r.endswith("| no PASS: only 2 of 20 |") for r in his[:3]), his[:3])

    def test_the_bytes_go_the_near_way_and_each_step_at_modal_has_its_own_yes(self) -> None:
        with mock.patch.dict(os.environ, UAV_LIVE_ROUTE=""):
            self.assertEqual(call_try.as_live({"deadline": 60, "start": "x", "portrait": "y"}, {})[1]["UAV_LIVE_ROUTE"], "ap-south")
        asked: list[str] = []
        ran: list[list[str]] = []

        def run(words, **_):
            ran.append(words)
            return types.SimpleNamespace(returncode=0)
        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, UAVATAR_EARS=room), mock.patch.object(cloud, "cli", lambda *_, **__: "[]"), mock.patch.object(call_try.subprocess, "run", run), \
                mock.patch.object(cloud, "python", lambda: "modal's"), mock.patch.object(cloud, "environment", dict), mock.patch.object(call_try, "measured", lambda: {"blocks": {}}):
            (Path(room) / "small").mkdir()
            with cloud.asking(lambda what: asked.append(what) or False):
                left = call_try.ears_there(list(call_try.EARS[:3]), lambda _: None)
                self.assertEqual(([e[0] for e in left], ran), (["large-v3-turbo"], []), "without a yes nothing is sent, and the others are measured")
                with self.assertRaisesRegex(cloud.Refused, "no yes"):
                    call_try.image_there(lambda _: None)
            self.assertEqual(ran, [])
            with cloud.asking(lambda what: asked.append(what) or True):
                call_try.ears_there(list(call_try.EARS[:3]), lambda _: None)
                call_try.image_there(lambda _: None)
            self.assertEqual([w[4] for w in ran], ["ear", "build"])
            photo = Path(room) / "avatars/eitan/photos/head_front.png"
            photo.parent.mkdir(parents=True)
            photo.write_bytes(b"a picture")
            with mock.patch.object(call_try, "data", lambda: Path(room)), cloud.asking(lambda what: asked.append(what) or False), self.assertRaisesRegex(cloud.Refused, "no yes"):
                call_try.portraits(("eitan",), lambda _: None)
            self.assertIn("made by AI", asked.pop())
            self.assertEqual(len(ran), 2, "his picture stayed here")
            with mock.patch.object(call_try.subprocess, "run", lambda *_, **__: types.SimpleNamespace(returncode=1, stdout="one\ntwo\nno space left")), self.assertRaisesRegex(cloud.Refused, "no space left. No card was started"):
                call_try.image_there(lambda _: None)
        self.assertTrue("GB" in asked[0] and "without a card" in asked[-1], asked)

    def test_an_ear_without_numbers_is_due_and_one_without_a_copy_is_not(self) -> None:
        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, UAVATAR_EARS=room):
            due = {e[0] for e in call_try.ears_to_hear({"ears": {"base.en/float16": {"times": {"listens/en": {"n": 20}}}, "large-v3-turbo/float16": {"problem": "the card is full"}}})}
            self.assertEqual(due, {"large-v3-turbo"})
            (Path(room) / "small").mkdir()
            (Path(room) / "small/model.bin").write_bytes(b"x")
            self.assertEqual({e[0] for e in call_try.ears_to_hear({})}, {"small", "base.en", "large-v3-turbo"})

    def test_its_words(self) -> None:
        with mock.patch("sys.stderr"):
            self.assertEqual(main(["call", "--who", "somebody"]), 1)
            self.assertEqual(main(["call", "--fast"]), 1)


class TheEars(ModalHere, Folder):
    """backend/modal_live/ears.py without a model: a program that stands in the place of faster-whisper."""

    def module(self):
        spec = importlib.util.spec_from_file_location("ears_of_the_card", cloud.REPO / "backend/modal_live/ears.py")
        ears = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ears)
        return ears

    def test_it_hears_with_the_code_of_the_calls_and_a_fault_ends_nothing(self) -> None:
        class Stt:
            def __init__(self, folder, device, compute, escalate_dir=None):
                if "small.en" in folder:
                    raise RuntimeError("CUDA failed with error out of memory")
                self.name, self.device = Path(folder).name, "cpu" if "turbo" in folder else device
                self.model = types.SimpleNamespace(model=types.SimpleNamespace(is_multilingual=self.name == "small"))

            def hears(self, audio):
                return types.SimpleNamespace(text="Hola", language="es", avg_logprob=-0.3)

            def transcribe(self, sound, rate):
                return types.SimpleNamespace(text="Hello", language="", avg_logprob=-0.2)

        ears, home = self.module(), self.folder()
        for name in ("small", "base.en", "small.en", "large-v3-turbo"):
            (home / name).mkdir()
            (home / name / "model.bin").write_bytes(b"x")
        with mock.patch.dict(sys.modules, {"uav_backend": types.ModuleType("uav_backend"), "uav_backend.speech": types.SimpleNamespace(WhisperSTT=Stt)}), mock.patch.object(ears, "FILES", {}):
            e, sound = ears.Ears(home, card=lambda: {"memory_gb": 20.5}), base64.b64encode(bytes(64000)).decode()
            self.assertEqual(e.answer({"hear": "AAAA"}), {"problem": "no ear is loaded"})
            self.assertEqual({k: v for k, v in e.answer({"ear": "small", "compute": "int8_float16"}).items() if k != "load_s"}, {"ear": "small", "compute": "int8_float16", "before_gb": 20.5, "memory_gb": 20.5})
            self.assertEqual({k: v for k, v in e.answer({"hear": sound}).items() if k != "ms"}, {"text": "Hola", "language": "es", "sure": -0.3})
            self.assertEqual(e.answer({"ear": "base.en"})["ear"], "base.en")
            self.assertEqual(e.answer({"hear": sound})["language"], "en", "an English ear says nothing about the language")
            self.assertIn("did not start on the card", e.answer({"ear": "large-v3-turbo"})["problem"])
            self.assertIn("out of memory", e.answer({"ear": "small.en"})["problem"])
            self.assertIn("is not there", e.answer({"ear": "another"})["problem"])
            self.assertEqual(e.answer({"hear": "AAAA"}), {"problem": "no ear is loaded"}, "never the numbers of the ear before under another name")
            self.assertEqual(e.answer({"now": True}), {"memory_gb": 20.5})
            self.assertNotIn("sound", e.answer({"say": "x", "as": "him"}), "without --voice there is none")

    def test_the_voice_speaks_through_a_program_of_its_own(self) -> None:
        """The words that go to benchmark/voices/manners_speak.py and come back, with a program in its place."""
        ears, home = self.module(), self.folder()
        program = home / "speaks.py"
        program.write_text("""import json, sys, wave
print(json.dumps({"ready": True, "gpu": "none"}), flush=True)
for ask in map(json.loads, sys.stdin):
    if ask["say"] == "broken":
        print(json.dumps({"name": ask["name"], "problem": "no sound"}), flush=True)
        continue
    with wave.open(ask["like"]) as r, wave.open(ask["to"], "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"\\x10\\x00" * 48000)
        like = r.getnframes()
    print(json.dumps({"name": ask["name"], "first": 0.1, "heard": 0.2, "share": 0.5, "gap": 0.0, "pieces": 6, "seconds": like, "no_end": False}), flush=True)
""", "utf-8")
        voice = ears.Voice(home, sys.executable, program, lambda: {"memory_gb": 9.0})
        likes = {"him": base64.b64encode(bytes(3200)).decode(), "person": base64.b64encode(bytes(6400)).decode()}
        self.assertIn("gpu fill voice", voice.load(likes)["problem"])
        (home / "model.safetensors").write_bytes(b"x")
        self.addCleanup(voice.end)
        self.assertEqual({k: v for k, v in voice.load(likes).items() if k != "load_s"}, {"before_gb": 9.0, "memory_gb": 9.0, "gpu": "none"})
        said = voice.say("שלום", "person")
        sound = np.frombuffer(base64.b64decode(said.pop("sound")), "<i2")
        self.assertEqual((said["heard"], said["seconds"], len(sound), int(sound[8000])), (0.2, 3200, 16000, 16), "it speaks like the one that was asked for, and comes back at 16 kHz")
        self.assertEqual(voice.say("broken", "him")["problem"], "no sound")
        self.assertIn("sound", voice.say("once more", "him"))

    def test_what_is_written_twice_is_equal(self) -> None:
        text = (cloud.REPO / "backend/uav_backend/language.py").read_text("utf-8")
        self.assertEqual(call_try.LANGUAGES, ast.literal_eval(re.search(r"^LANGUAGES = (\(.*?\))", text, re.M)[1]))
        self.assertEqual(set(call_try.HEARD), set(call_try.LANGUAGES))
        app, folder = (cloud.REPO / "backend/modal_live/live_app.py").read_text("utf-8"), call_try.LIVE.parent
        for name in ("manners_speak", "manners_measure", "sound", "voxcpm_first", "voice_program", "voice_loop"):
            self.assertIn(f'"{name}"', app)
        self.assertTrue((folder / "ears.py").is_file())

    def test_only_our_own_copy(self) -> None:
        """Another file is refused on this PC, before anything is sent or paid, and once more beside the card."""
        home = self.folder()
        for file in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"):
            (home / "small").mkdir(exist_ok=True)
            (home / "small" / file).write_bytes(b"something else")
        ears = self.module()
        self.assertIn("another checksum", ears.wrong(home, "small"))
        self.assertIn("is not there", ears.wrong(home, "small.en"))
        with mock.patch.dict(os.environ, self.modal_env(self.data, **AtModal.limits) | {"UAVATAR_EARS": str(home)}):
            with self.assertRaisesRegex(cloud.Refused, "small did not get to the Volume: small/config.json: another checksum.*Nothing was started"):
                call_try.ears_there([call_try.EARS[0]], lambda _: None)
            self.assertFalse((self.home / f"volumes/{call_try.VOLUME}/speech").exists())
            right = {"small": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (home / "small").iterdir()}}
            code = f"import sys; sys.path.insert(0, {str(call_try.LIVE.parent)!r}); import ears; ears.FILES = {right!r}; import live_app; sys.exit(live_app.main(['ear', {str(home)!r}, 'small', '--yes']))"
            done = subprocess.run([cloud.python(), "-X", "utf8", "-c", code], cwd=cloud.REPO, env=cloud.environment(), capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual(sorted(p.name for p in (self.home / f"volumes/{call_try.VOLUME}/speech/whisper/small").iterdir()), ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"])
            self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
