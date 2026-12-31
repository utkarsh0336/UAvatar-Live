"""Public calls with video: a cap, a face that dies in the call, and the private cost log. Fake GPU, clocks that the test sets, no network.

    python -m tests.test_public_video
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tests.test_gpu_manager import Clock as GpuClock
from tests.test_modal_gpu import LIMITS, FakeModal
from tests.test_visitors import SlowTTS, kinds, talk, until, welcome
from uav_backend import costs, llm, private_file
from uav_backend.config import Settings
from uav_backend.conversation import TOLD_LONGER, Turn
from uav_backend.gpu_manager import IST, REASONS, GpuError
from uav_backend.live_provider import DisabledLiveProvider, ModalLiveProvider, StaticLiveProvider, video_for
from uav_backend.modal_gpu import ModalConfig, ModalLedger, ModalManager
from uav_backend.remote_speech import RemoteSTT, RemoteTTS
from uav_backend.speech import Transcript
from uav_backend.visitors import video_full


class Folder(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.clock = GpuClock()

    def manager(self, **cfg):
        c = ModalConfig(key_dir=str(self.dir), **{**LIMITS, "avatars": "nancy,eitan", **cfg}).priced()
        return ModalManager(c, FakeModal(self.clock), ModalLedger(self.dir / "ledger.json", self.clock), background=lambda f: f(), log=lambda *_: None,
                            clock=self.clock, sleep=self.clock.sleep, ready_probe=lambda *a, **k: True, start_reaper=False)


def in_video(provider):
    """A public call whose first picture was shown."""
    c, v, visit, conv, stt = talk()
    conv.live_provider = provider
    conv.live_requested = conv.awaiting_live = True
    conv.live_request_id = "r"
    conv.live_avatar = conv.avatar = SimpleNamespace(hello={"fake": True}, name="fake", close=lambda: None, cancel=lambda *_: None, begin_turn=lambda *_: None,
                                                     push_audio=lambda *_: None, end_turn=lambda *_: None)
    conv.meet_brain("eitan")
    conv.on_live_media({"request_id": "r"})
    until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome")
    return c, v, visit, conv


class Full(Folder):
    def test_what_a_cap_is(self):
        m = self.manager()
        self.assertFalse(video_full(ModalLiveProvider(m)))
        (self.dir / "disabled").touch()
        self.assertTrue(video_full(ModalLiveProvider(m)))
        (self.dir / "disabled").unlink()
        self.assertTrue(video_full(ModalLiveProvider(self.manager(day_cap_usd=0.0))))
        self.assertTrue(video_full(ModalLiveProvider(self.manager(day_cap_usd=0.01))))
        self.assertTrue(video_full(DisabledLiveProvider("disabled")))
        self.assertFalse(video_full(StaticLiveProvider(1)))
        self.assertFalse(video_full(None))

    def test_the_calls_of_a_day(self):
        m = self.manager(max_calls_per_day=1)
        m.acquire("c1", lambda *_: None)
        self.assertEqual(m.refused_now(), "budget")

    def test_a_running_container_is_no_cap(self):
        m = self.manager(max_starts_per_day=1)
        m.acquire("c1", lambda *_: None)
        self.assertEqual(m.refused_now(), "")
        m.release("c1")
        self.assertEqual(m.refused_now(), "")

    def test_what_the_visitor_reads(self):
        for code, public in (("budget", True), ("limits", True), ("disabled", True), ("boot", False)):
            c, v, visit, conv, stt = talk()
            closed = []
            conv.live_provider = SimpleNamespace(close=closed.append)
            conv._live_fail(code, "x")
            said = kinds(conv, "live_status")[-1]
            self.assertEqual(said["message"], "Video calls are full for today" if public else REASONS[code])
            self.assertEqual(said["code"], "full" if public else code)
            self.assertEqual(closed, [conv.session_tag])
        conv.visit = None
        conv._live_fail("budget", "x")
        self.assertEqual((kinds(conv, "live_status")[-1]["message"], len(closed)), (REASONS["budget"], 1))

    def test_no_gpu_for_an_avatar_without_a_live_face(self):
        m = self.manager(portrait="eitan", avatars="")
        p = ModalLiveProvider(m)
        self.assertEqual((video_for(p, ["nancy", "eitan"]), video_for(None, ["nancy"]), video_for(StaticLiveProvider(1), ["nancy"])), (["eitan"], [], ["nancy"]))
        c, v, visit, conv, stt = talk()
        conv.live_provider = p
        conv.meet_brain("nancy")
        conv.enable_live_mode()
        said = kinds(conv, "live_status")[-1]
        self.assertEqual((said["state"], said["code"], m.api.starts), ("failed", "face", 0))

    def test_the_first_visitor_hears_how_long_it_takes(self):
        m = self.manager()
        m.acquire("c1", lambda *_: None)
        m.release("c1")
        c, v, visit, conv, stt = talk()
        conv.live_provider = ModalLiveProvider(m)
        conv._live_status("allocating", "x", 500)
        self.assertEqual(kinds(conv, "live_status")[-1].get("about_s"), round(m.usual_s() * TOLD_LONGER))  # from the ledger: no visitor was here before

    def test_a_new_server_says_what_was_measured_elsewhere(self):
        for told, said in ((0, None), (225, 225)):
            c, v, visit, conv, stt = talk()
            conv.settings.live_gpu_usual_start_s = told
            conv.live_provider = ModalLiveProvider(self.manager())
            conv._live_status("allocating", "x", 500)
            self.assertEqual(kinds(conv, "live_status")[-1].get("about_s"), said)


class Dies(Folder):
    def test_the_call_goes_on_by_voice(self):
        m = self.manager()
        c, v, visit, conv = in_video(ModalLiveProvider(m))
        m.acquire(conv.session_tag, lambda *_: None)
        began, turn = visit.place.began, conv.turn
        conv.on_avatar_event({"type": "lost", "error": "gone"})
        until(lambda: m.pod is None and not m.api.up and not m.terminating, "the lease")  # the next manager reads the same ledger
        said = kinds(conv, "live_status")[-1]
        self.assertEqual((said["state"], said["code"]), ("voice", "lost"))
        self.assertFalse(conv.awaiting_live or conv.live_requested or conv.closed)
        self.assertEqual((visit.place.began, len(kinds(conv, "clock"))), (began, 1))
        self.assertIs(conv.turn, turn)
        self.assertFalse(turn.cancel.is_set() or kinds(conv, "interrupt"))
        self.assertGreater(conv.video_s, 0)

    def test_an_answer_in_the_middle_is_said_to_its_end(self):
        c, v, visit, conv = in_video(StaticLiveProvider(1))
        slow = conv.tts = conv.local_tts = SlowTTS()
        with conv.lock:
            conv.turn_seq += 1
            turn = conv.turn = Turn(conv.turn_seq)
        line = threading.Thread(target=conv.speak_stream, args=(turn, None), kwargs={"sentences": iter(["One.", "Two.", "Three."])})
        line.start()
        until(lambda: turn.chunks_sent == 1 and slow.n == 2, "the first sentence")
        conv._drop_live("gone")
        slow.go.set()
        line.join(5)
        self.assertEqual(turn.chunks_sent, 3)

    def stalled(self):
        """A speech worker behind a line that stalls: it takes every request and never answers. (port, the requests)"""
        srv, got = socket.create_server(("127.0.0.1", 0)), []
        self.addCleanup(srv.close)

        def serve(c):
            with contextlib.suppress(OSError):
                while b := c.recv(65536):
                    got.append(b)

        def accept():
            with contextlib.suppress(OSError):
                while True:
                    threading.Thread(target=serve, args=(srv.accept()[0],), daemon=True).start()
        threading.Thread(target=accept, daemon=True).start()
        return srv.getsockname()[1], got

    def test_the_voice_of_the_server_takes_the_sentence_that_is_under_way_at_the_gpu(self):
        port, got = self.stalled()
        for over in (False, True):
            with self.subTest(call_over=over):
                c, v, visit, conv = in_video(StaticLiveProvider(1))
                made, sent, send = [], [], conv.ws.send_bytes
                here = conv.local_tts = SimpleNamespace(synthesize=lambda text: made.append(text) or np.full(2400, 0.1, np.float32))
                conv.tts = RemoteTTS(port, here, log=lambda *_: None)
                conv.ws.send_bytes = lambda b: (sent.append(len(b) - 8), send(b))
                with conv.lock:
                    conv.turn_seq += 1
                    turn = conv.turn = Turn(conv.turn_seq)
                got.clear()
                line = threading.Thread(target=conv.speak_stream, args=(turn, None), kwargs={"sentences": iter(["One.", "Two.", "Three."])})
                line.start()
                until(lambda: got, "the request at the worker")
                began = time.monotonic()
                if over:  # nobody waits for a word any more
                    conv.closed = True
                    turn.cancel.set()
                conv._drop_live("gone")
                line.join(5)
                self.assertLess(time.monotonic() - began, 3)
                self.assertEqual((made, sent), ([], []) if over else (["One.", "Two.", "Three."], [4800] * 3))

    def test_the_ear_of_the_server_takes_the_question_that_is_under_way_at_the_gpu(self):
        port, got = self.stalled()
        c, v, visit, conv = in_video(StaticLiveProvider(1))
        heard = []
        here = conv.local_stt = SimpleNamespace(transcribe=lambda *a, **k: heard.append(1) or Transcript("What sizes does the Brisk Flow come in?", -0.2, 1.0, 0.01))
        conv.stt = RemoteSTT(port, here, log=lambda *_: None)
        conv.start_turn(np.random.default_rng(1).normal(0, 0.1, 32000).astype(np.float32), time.perf_counter(), voiced_ms=1500)
        turn = conv.turn
        until(lambda: got, "the question at the worker")
        conv._drop_live("gone")
        until(lambda: turn.audio_done, "the answer")
        self.assertEqual((len(heard), turn.user_text), (1, "What sizes does the Brisk Flow come in?"))
        self.assertIn("3 ml, 5 ml and 10 ml", [m["text"] for m in kinds(conv, "caption") if m["speaker"] == "avatar"][-1])

    def test_a_full_disk_in_a_start_is_told_and_holds_no_gpu(self):
        for public in (True, False):
            with self.subTest(public=public):
                m = self.manager(idle_seconds=0)
                c, v, visit, conv, stt = talk()
                conv.live_provider = ModalLiveProvider(m)
                conv.meet_brain("eitan")
                if not public:
                    conv.visit = None
                with patch.object(m.ledger, "ready", side_effect=OSError(28, "No space left on device")):
                    conv.enable_live_mode()
                    until(lambda: any(m["state"] == "failed" for m in kinds(conv, "live_status")), "the word for the caller")
                self.assertEqual(kinds(conv, "live_status")[-1]["message"], REASONS["provider"])
                until(lambda: m.pod is None and not m.api.up and not m.terminating, "the lease")  # the next manager reads the same ledger
                self.assertEqual(m.api.starts, 1)
                conv.closed = True

    def test_a_file_that_another_program_looks_at_stops_no_start(self):
        """Windows refuses to change it for a moment; everywhere else such a refusal is a real one."""
        real, file = os.replace, self.dir / "state.json"
        file.write_text("old")
        for windows, busy, new in ((True, 3, "new"), (True, 10 ** 6, "old"), (False, 1, "old")):
            with self.subTest(windows=windows, busy=busy):
                left = [busy]

                def replace(a, b):
                    left[0] -= 1
                    if left[0] >= 0:
                        raise PermissionError(13, "in use")
                    real(a, b)

                file.write_text("old")
                with patch.object(private_file, "WINDOWS", windows), patch.object(os, "replace", replace), contextlib.suppress(PermissionError):
                    private_file.write_whole(file, "new", wait=0.3)
                self.assertEqual(file.read_text(), new)
                if not windows:
                    self.assertEqual(left[0], 0)  # one try

    def test_a_call_that_is_not_public_keeps_its_choice(self):
        c, v, visit, conv = in_video(StaticLiveProvider(1))
        conv.visit = None
        conv._drop_live("gone")
        self.assertTrue(conv.awaiting_live and conv.live_requested)
        self.assertEqual(kinds(conv, "live_status")[-1]["code"], "lost")
        self.assertEqual(kinds(conv, "live_status")[-1]["state"], "failed")

    def test_lost_before_the_first_picture(self):
        m = self.manager()
        c, v, visit, conv, stt = talk()
        conv.live_provider, conv.live_requested, conv.awaiting_live = ModalLiveProvider(m), True, True
        conv.live_avatar = SimpleNamespace(close=lambda: None)
        m.acquire(conv.session_tag, lambda *_: None)
        conv._drop_live("gone")
        self.assertEqual(kinds(conv, "live_status")[-1]["state"], "failed")
        self.assertEqual((m.pod, m.api.up, visit.place.began), (None, [], None))


class Words(unittest.TestCase):
    def test_the_browser_never_reads_the_words_of_the_language_model_s_provider(self):
        c, v, visit, conv, stt = talk()
        said, conv.log = [], lambda text: said.append(text)
        conv.visit, stt.text = None, "Tell me about the weather."

        def refuse(*_):
            raise llm.LLMError("Groq HTTP 429: (TPD): Limit 1000, Used 999; organization org_madeup")
        conv.llm = SimpleNamespace(name="groq", model="x", stream=refuse)
        self.assertIsNone(conv.brain)
        conv.start_turn(np.random.default_rng(1).normal(0, 0.1, 32000).astype(np.float32), time.perf_counter(), voiced_ms=1500)
        until(lambda: kinds(conv, "error"), "the error")
        self.assertEqual(kinds(conv, "error")[-1]["message"], "The answer could not be made. Please ask again.")
        self.assertNotIn("org_madeup", json.dumps(conv.ws.sent))
        self.assertTrue(any("429" in line for line in said))


class Log(Folder):
    def lines(self):
        return [json.loads(x) for x in (self.dir / "costs.jsonl").read_text("utf-8").splitlines()]

    def test_a_day(self):
        m = self.manager()
        log = costs.Costs(str(self.dir / "costs.jsonl"), m.ledger, self.clock)
        m.acquire("c1", lambda *_: None)
        log.flush()
        self.assertAlmostEqual(self.lines()[0]["ledger_usd"], m.ledger.spend_today_month()[0], 3)  # open: the whole reservation
        self.clock.sleep(120)
        m.report_lost("c1")
        llm.requests_sent += 3
        log.call(90)
        log.call()
        x = self.lines()
        self.assertEqual(len(x), 1)
        self.assertEqual(set(x[0]), {"day", *costs.EMPTY})
        p = m.ledger.pods[0]
        self.assertEqual((x[0]["calls"], x[0]["video_min"], x[0]["llm_requests"], x[0]["modal_bill_usd"]), (2, 1.5, 3, None))
        self.assertAlmostEqual(x[0]["gpu_min"], (p["end"] - p["start"]) / 60, 2)
        self.assertAlmostEqual(x[0]["ledger_usd"], p["usd"], 3)
        self.assertAlmostEqual(x[0]["usd_per_call"], x[0]["ledger_usd"] / 2, 3)
        days = costs.read(log.file)
        days[x[0]["day"]]["modal_bill_usd"] = 0.5
        costs.write(log.file, days)
        log.call()
        self.assertEqual((self.lines()[0]["modal_bill_usd"], self.lines()[0]["calls"]), (0.5, 3))
        self.clock.sleep(86400)
        log.call()
        self.assertEqual([d["calls"] for d in self.lines()], [3, 1])

    def test_over_midnight(self):
        noon = datetime(2026, 12, 29, 23, 50, tzinfo=IST).timestamp()
        pod = {"start": noon, "end": noon + 1800, "price_per_hr": 6.0}
        log = costs.Costs(str(self.dir / "costs.jsonl"), SimpleNamespace(pods=[pod]), lambda: noon + 3600)
        log.flush()
        self.assertEqual([(d["day"], d["gpu_min"], d["ledger_usd"]) for d in self.lines()], [("2026-12-29", 10.0, 1.0), ("2026-12-30", 20.0, 2.0)])

    def test_a_broken_file_is_left_alone(self):
        f, said = self.dir / "costs.jsonl", []
        f.write_text("not json\n", "utf-8")
        log = costs.Costs(str(f), None, self.clock, said.append)
        log.call()
        self.assertEqual((f.read_text("utf-8"), len(said)), ("not json\n", 1))
        f.unlink()
        log.flush()
        self.assertEqual(self.lines()[0]["calls"], 1)

    def test_requests_are_counted_where_they_are_sent(self):
        before = llm.requests_sent
        with patch("urllib.request.urlopen", side_effect=llm.urllib.error.URLError("no network")), self.assertRaises(llm.LLMError):
            list(llm.GroqLLM("k", "m", "http://127.0.0.1:9").stream([], threading.Event(), llm.StreamStats()))
        self.assertEqual(llm.requests_sent, before + 1)

    def test_only_when_it_is_wanted(self):
        self.assertEqual(costs.where(Settings(costs_file="x"), {}), "")
        on = Settings(public_calls=True, visitors_file=str(self.dir / "v.json"))
        self.assertEqual(costs.where(on, {}), str(self.dir / "costs.jsonl"))
        self.assertEqual(costs.where(Settings(public_calls=True, costs_file="x"), {}), "x")
        self.assertEqual(costs.where(Settings(live_gpu="modal"), {"LIVE_GPU_KEY_DIR": str(self.dir)}), str(self.dir / "costs.jsonl"))

    def test_the_command(self):
        env = {"UAV_ENV_FILE": str(self.dir / "none"), "PUBLIC_CALLS": "1", "COSTS_FILE": str(self.dir / "costs.jsonl")}
        with patch.dict(os.environ, env):
            def run(*a):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = costs.main(list(a))
                return code, out.getvalue()
            self.assertIn("still empty", run()[1])
            days = {(datetime.now(IST).date().fromordinal(datetime.now(IST).date().toordinal() - n)).isoformat(): dict(costs.EMPTY) for n in range(40)}
            costs.write(env["COSTS_FILE"], days)
            self.assertEqual(len(run()[1].splitlines()), 31)
            today = max(days)
            self.assertTrue(run("bill", today, "1.25")[1].splitlines()[-1].endswith("1.25"))
            self.assertEqual(run("bill", "x", "1")[0], 2)


if __name__ == "__main__":
    unittest.main()
