"""What the calls cost and what stops them: start of the GPU, warm time, every cap on the visitor's side, the counts of the log and the morning report.

    python -m tests.test_costs

A fake Modal, clocks that the test sets, a made-up company, stand-ins for ear, voice and language model. No network but 127.0.0.1.
"""
from __future__ import annotations

import base64
import contextlib
import http.client
import io
import json
import os
import socket
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tests.sales_eval import FakeSTT, say
from tests.test_gpu_manager import Clock as GpuClock
from tests.test_modal_gpu import KEYS
from tests.test_public_video import Folder, in_video
from tests.test_visitors import FIX, NOON, Clock, Mouth, kinds, talk, until, visitors, welcome
from uav_backend import costs, live_provider
from uav_backend.brain import FIXED, Brain
from uav_backend.config import Settings
from uav_backend.gpu_manager import IST
from uav_backend.knowledge import Pack
from uav_backend.live_provider import ModalLiveProvider, check_hours, make_live_provider
from uav_backend.llm import LLMError
from uav_backend.modal_gpu import ModalCloud
from uav_backend.profiles import load
from uav_backend.server import App, serve
from uav_backend.visitors import full_by
from uav_backend.ws import WebSocket


class Model:
    """Counts how often it is asked."""
    name = model = "stand-in"

    def __init__(self, reply="TALK The sky scatters blue light.", fails=False):
        self.asked, self.reply, self.fails = 0, reply, fails

    def stream(self, messages, cancel, stats):
        self.asked += 1
        if self.fails:
            raise LLMError("429")
        yield self.reply


def with_model(model):
    """A public call as the server makes it: the language model also names the topic (BRAIN_TOPICS)."""
    c, v, visit, conv, stt = talk()
    pack, before = Pack("made-up", json.loads(FIX.read_text("utf-8"))), conv.brain_for
    conv.llm, conv.brain_for = model, lambda a: (Brain(load()[a], [pack], topics=True), before(a)[1])
    welcome(conv)
    return conv, stt


class Start(Folder):
    def test_only_a_call_asks_for_the_gpu(self):
        """The page, the queue and the refused visitor start nothing; the first word of a video call does, once."""
        (self.dir / "spm").mkdir()
        (self.dir / "spm" / "cards.json").write_text(FIX.read_text("utf-8"), "utf-8")
        m = self.manager()
        s = Settings(port=0, knowledge="spm", knowledge_dir=str(self.dir), public_calls=True, live_gpu="modal", costs_file=str(self.dir / "costs.jsonl"))
        with patch.object(live_provider, "make_live_provider", lambda *a, **k: ModalLiveProvider(m)), patch("uav_backend.server.log", lambda *_: None):
            srv = serve(s, App(s, FakeSTT(), Mouth(), Model()))
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()

            def ask(cookie=""):
                h = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                h.request("GET", "/api/access", headers={"Cookie": cookie})
                r = h.getresponse()
                said = json.loads(r.read()), (r.getheader("Set-Cookie") or "").split(";")[0]
                h.close()
                return said

            def line(path, cookie):
                sock = socket.create_connection(("127.0.0.1", port), timeout=8)
                sock.sendall((f"GET {path} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nCookie: {cookie}\r\n"
                              f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
                f = sock.makefile("rb")
                self.assertIn(b" 101 ", f.readline())
                while f.readline() not in (b"\r\n", b""):
                    pass
                return WebSocket(sock, f, mask_outgoing=True)
            said, cookie = ask()
            self.assertTrue(said["live_video"])
            self.assertEqual(said["public_calls"]["video"], said["public_calls"]["avatars"])  # both have a live face here
            waiting = line("/ws/wait", cookie)
            self.assertIn("turn", waiting.recv()[1].decode())
            ask(cookie)
            self.assertEqual((m.api.starts, m.ledger.pods), (0, []))
            call = line("/ws", cookie)
            waiting.close()
            self.assertEqual(m.api.starts, 0)
            call.send_text(json.dumps({"type": "hello", "avatar": "eitan", "mode": "live"}))
            until(lambda: m.api.starts, "the start")
            until(lambda: m.pod is None and not m.api.up, "the end of the container", 20)  # nothing listens on the port of the fake: the face does not answer
            self.assertEqual((m.api.starts, m.ledger.pods[0]["ready_s"]), (1, 60.0))
            call.sock.shutdown(2)
            until(lambda: not srv.app.active, "the end of the call")

            m.cfg.idle_seconds, m.sleep, m.cfg.boot_timeout_s = 0, lambda _: time.sleep(0.01), 10 ** 6  # the next one is slow, and its caller leaves
            srv.app.visitors.ended.clear()
            call = line("/ws", cookie)
            call.send_text(json.dumps({"type": "hello", "avatar": "eitan", "mode": "live"}))
            until(lambda: m.api.starts == 2, "the second start")
            self.assertEqual(len(m.api.up), 1)
            call.sock.shutdown(2)  # the tab is closed: no word of goodbye, and no reaper runs here
            until(lambda: m.pod is None and not m.api.up, "the end of the container", 5)
            self.assertEqual((m.api.starts, m.ledger.open_ids()), (2, []))

    def test_the_wait_is_a_measured_one_or_none(self):
        c, v, visit, conv, stt = talk()

        def first(state):
            with patch.object(conv, "live_provider", SimpleNamespace(open=lambda tag, status, cancel: status(state, "x", 600.0) or (_ for _ in ()).throw(LLMError()), close=lambda *_: None)):
                conv.live_cold = None
                with contextlib.suppress(LLMError):
                    conv._live_worker(conv.live_request_id, threading.Event())
            said = kinds(conv, "live_status")[-1]
            self.assertNotIn("eta_s", said)  # the time until the start is given up is no measure
            return said.get("about_s")
        self.assertIsNone(first("allocating"))
        for s in (90, 95, 400):
            v.started(s, cold=True)
        self.assertIsNone(first("connecting"))
        for s in (4, 5, 6):
            v.started(s, cold=False)
        self.assertEqual((first("allocating"), first("loading"), first("connecting")), (round(95 * 1.25), round(95 * 1.25), round(5 * 1.25)))  # a little more than the usual time
        conv.visit = None
        conv._live_status("loading", "x", 600.0)
        self.assertEqual(kinds(conv, "live_status")[-1]["eta_s"], 600.0)  # other calls as before

    def test_the_seconds_of_a_start_are_kept_once(self):
        m = self.manager()
        m.acquire("c1", lambda *_: None)
        m.release("c1")
        self.clock.sleep(100)
        m.acquire("c2", lambda *_: None)
        self.assertEqual([p["ready_s"] for p in json.loads((self.dir / "ledger.json").read_text())], [60.0])


class Warm(Folder):
    def reap(self, m, seconds):
        end = self.clock() + seconds
        while self.clock() < end:
            m._reap_once()
            self.clock.sleep(1)

    def at(self, hour, minute=0):
        self.clock.t = datetime.fromtimestamp(self.clock(), IST).replace(hour=hour, minute=minute, second=0).timestamp()

    def test_a_public_call_leaves_nothing_running(self):
        for env, public, seconds in (({}, True, 0), ({}, False, 60), ({"LIVE_GPU_IDLE_SECONDS": "90"}, True, 90)):
            with patch.dict(os.environ, {**KEYS, "LIVE_GPU_KEY_DIR": str(self.dir), **env}), patch.object(ModalCloud, "running", lambda self: []):
                p = make_live_provider(Settings(live_gpu="modal", public_calls=public), lambda *_: None)
                self.assertEqual(p.m.cfg.idle_seconds, seconds)
                p.m.stopped = True
                p.m.reaper.join(5)

    def test_hours_that_cannot_be_read(self):
        for good in ("", "10:00-12:30", "9:05 - 12:30, 15:00-23:59"):
            check_hours(good)
        for bad in ("10-12", "22:00-24:00", "22:00-02:00", "12:00-12:00", "10:00", "morning"):
            with self.assertRaises(ValueError, msg=bad):
                check_hours(bad)
        said = []
        with patch.dict(os.environ, {**KEYS, "LIVE_GPU_KEY_DIR": str(self.dir), "LIVE_GPU_WARM_HOURS": "10-12"}):
            self.assertEqual(make_live_provider(Settings(live_gpu="modal"), said.append).name, "disabled")
        self.assertIn("LIVE_GPU_WARM_HOURS", said[0])

    def test_call_hours_stay_under_the_longest_life_and_the_dollars(self):
        self.at(10)
        m = self.manager(warm_hours="09:30-18:00", day_cap_usd=1.4)  # one start may cost 0.7
        m.acquire("c1", lambda *_: None)
        m.release("c1")
        self.reap(m, 25 * 60)
        self.assertEqual(len(m.api.up), 1)
        self.reap(m, 10 * 60)
        self.assertEqual((m.api.up, m.api.starts), ([], 1))  # after 30 minutes, and nobody starts a new one for an empty line
        self.assertEqual(m.full_by(), "")
        m.acquire("c2", lambda *_: None)
        m.release("c2")
        self.reap(m, 31 * 60)
        self.assertEqual((m.full_by(), m.api.starts), ("dollars a day", 2))

    def test_the_kill_switch_ends_an_idle_container_at_once(self):
        self.at(10)
        m = self.manager(warm_hours="09:30-18:00")
        m.acquire("c1", lambda *_: None)
        m.heartbeat("c1")
        (self.dir / "disabled").touch()
        self.reap(m, 20)
        self.assertEqual(len(m.api.up), 1)  # a call that runs goes on
        m.release("c1")
        self.reap(m, 2)
        self.assertEqual((m.api.up, m.ledger.pods[0]["reason"]), ([], "kill switch"))


class Caps(Folder):
    def test_each_cap_refuses_a_start_and_the_call_goes_on_by_voice(self):
        def spent(m):
            m.acquire("before", lambda *_: None)
            m.report_lost("before")
        for name, cfg, before in (("dollars a day", {"day_cap_usd": 0.69}, None), ("dollars a month", {"month_cap_usd": 0.69}, None), ("starts a day", {"max_starts_per_day": 1}, spent),
                                  ("calls a day", {"max_calls_per_day": 1}, spent), ("last day of the approval", {"approved_until": "2020-01-01"}, None),
                                  ("a limit is not set", {"max_pod_minutes": 0}, None), ("kill switch", {}, lambda m: (self.dir / "disabled").touch())):
            with self.subTest(name):
                for f in self.dir.iterdir():
                    f.unlink()
                m = self.manager(**cfg)
                if before:
                    before(m)
                starts, provider = m.api.starts, ModalLiveProvider(m)
                self.assertEqual(full_by(provider), name)
                c, v, visit, conv, stt = talk()
                conv.live_provider = provider
                conv.on_message({"type": "hello", "avatar": "eitan", "mode": "live"})
                until(lambda: kinds(conv, "live_status"), "the refusal")
                self.assertEqual((kinds(conv, "live_status")[-1]["message"], m.api.starts), ("Video calls are full for today", starts))
                conv.on_message({"type": "live_voice_only"})
                until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome by voice")
                self.assertFalse(conv.closed or conv.awaiting_live)
                self.assertIsNotNone(visit.place.began)
                conv.closed = True

    def test_the_longest_life_ends_in_the_middle_of_a_call(self):
        m = self.manager(max_pod_minutes=1, boot_timeout_s=100)
        m.api.boot_s = 10
        c, v, visit, conv = in_video(ModalLiveProvider(m))
        m.acquire(conv.session_tag, lambda *_: None)
        driver, close = m.api.drivers[0], m.api.drivers[0].close
        driver.close = lambda: (close(), conv.on_avatar_event({"type": "lost", "error": "gone"}))  # the page's line to the face breaks with the container
        while m.api.up:
            m.heartbeat(conv.session_tag)
            m._reap_once()
            self.clock.sleep(1)
        until(lambda: kinds(conv, "live_status")[-1]["state"] == "voice", "the voice")
        self.assertIn("lifetime", m.ledger.pods[0]["reason"])
        self.assertLessEqual(m.ledger.pods[0]["usd"], m.ledger.pods[0]["reserved_usd"])
        self.assertEqual((m.pod, m.ledger.open_ids(), m.api.starts, conv.closed), (None, [], 1, False))
        conv.turn = None
        ear = conv.stt = conv.local_stt = FakeSTT()
        self.assertGreater(say(conv, ear, "What sizes does the Brisk Flow come in?").chunks_sent, 0)  # he still answers


class Counts(Folder):
    def test_who_is_refused_counts_once_a_day_and_limit(self):
        c, told = Clock(), []
        v = visitors(c)
        v.count = lambda field, what: told.append((field, what))
        a, b = v.address("203.0.113.7"), v.address("203.0.113.8")
        for _ in range(3):
            v.refused(a, v.refusal(None, a))
        v.join("anna", a)
        v.claim("anna", a).began = c.t
        v.join("ben", b)
        for _ in range(2):
            v.refused(b, v.join("ben", b))
        c.t += 100
        v.done(v.places[0])
        c.t += 10
        v.claim("ben", b)
        self.assertEqual(told, [("refused", "cookie"), ("queue_s", 0), ("refused", "busy"), ("queue_s", 100)])
        c.t = NOON + 86400
        v.refused(a, v.refusal(None, a))
        self.assertEqual(told[-1], ("refused", "cookie"))
        self.assertEqual(len(told), 5)

    def test_lanes_and_products(self):
        model = Model()
        conv, stt = with_model(model)
        for text, lane, product in (("What sizes does the Brisk Flow come in?", "card", "brisk-flow-flush-syringe"), ("And what is the code of the 5 ml?", "card", "brisk-flow-flush-syringe"),
                                    ("How much does the Corvane cost?", "refused", "corvane-iv-cannula"), ("Who are you?", "fixed", ""), ("Thank you.", "fixed", ""),
                                    ("Do you have an ISO certificate?", "card", ""), ("Why is the sky blue?", "open", "")):
            before = {k: dict(x) for k, x in conv.asked.items()}
            say(conv, stt, text)
            new = {k: {n: x[n] - before[k].get(n, 0) for n in x if x[n] != before[k].get(n, 0)} for k, x in conv.asked.items()}
            self.assertEqual(new, {"turns": {lane: 1}, "products": {product: 1} if product else {}}, text)
        model.reply = "TOPIC morra-gloves sterile"
        say(conv, stt, "Would what protects our hands be all right in the theatre?")  # the language model named the topic: the card counts, not open talk
        self.assertEqual((conv.asked["turns"]["card"], conv.asked["products"]["morra-gloves"]), (4, 1))
        model.fails = True
        say(conv, stt, "Why is the sea green?")
        self.assertEqual((conv.asked["turns"]["open"], conv.asked["turns"]["no_model"]), (2, 1))
        self.assertLessEqual(set(FIXED), costs.NOT_ANSWERED)

    def test_the_requests_of_a_call(self):
        """Ten turns as visitors may speak them, two of them open: two requests. One request for each open turn, and one more for each pause in it."""
        model = Model()
        conv, stt = with_model(model)
        for text in ("Hello.", "What is the Brisk Flow for?", "What sizes does it come in?", "What is the code of the 5 ml?", "How much does it cost?", "Is it sterile?",
                     "Do you have an ISO certificate?", "Why is the sky blue?", "How can I reach your team?", "Thank you."):
            say(conv, stt, text)
        self.assertEqual((sum(conv.asked["turns"].values()), model.asked), (10, 2))
        for n in range(10):
            say(conv, stt, f"Why is the sky blue on day {n} of a journey?")
        self.assertEqual(model.asked, 12)  # the worst call: ten turns, ten requests
        stt.text, told = "Why is the grass green?", conv.asked["turns"].copy()
        conv.start_turn(np.full(24000, 0.01, "float32"), 0.0, 1200, spec_sample=1)
        until(lambda: model.asked == 13, "the answer that is prepared in a pause")
        conv.drop_speculative()
        self.assertEqual(conv.asked["turns"], told)  # a request, but no turn that anybody heard


class Morning(Folder):
    def test_the_log_and_the_report(self):
        file = self.dir / "costs.jsonl"
        self.clock.t = datetime(2026, 12, 29, 10, 0, tzinfo=IST).timestamp()
        m = self.manager()
        log = costs.Costs(str(file), m.ledger, self.clock)
        for what in ("day", "day", "full"):
            log.count("refused", what)
        for s in (0, 0, 70.4, 130):
            log.count("queue_s", s)
        m.acquire("c1", lambda *_: None)
        self.clock.sleep(120)
        m.release("c1")
        self.clock.sleep(181)
        m._reap_once()
        log.call(110, [62.3], {"turns": {"card": 3, "open": 1, "no_model": 1}, "products": {"brisk-flow-flush-syringe": 2, "morra-gloves": 1}})
        log.call(0, [], {"turns": {"card": 1, "refused": 2}, "products": {f"made-up-{n:02}": 1 for n in range(12)} | {"morra-gloves": 4}}, "dollars a day")
        log.call(60, [4.0], None, "calls a day")  # it had its video: the limit counts for the next
        day = costs.read(file)["2026-12-29"]
        self.assertEqual((day["calls"], day["refused"], day["voice_only"], day["queue_s"], day["picture_s"], day["starts"], day["cold_s"]),
                         (3, {"day": 2, "full": 1}, {"dollars a day": 1}, [0, 0, 70, 130], [62, 4], 1, [60.0]))
        self.assertEqual((day["turns"], day["products"]["morra-gloves"]), ({"card": 4, "open": 1, "no_model": 1, "refused": 2}, 5))
        text = costs.report(costs.read(file), "2026-12-29")
        for part in ("3, 2 with video (2.8 minutes)", "3: calls of the day used up 2, queue full 1", "1: dollars a day 1", "2 of 4 waited: middle 130 s, longest 130 s", "middle 62 s, longest 62 s",
                     "1, ready after 60 s", "7: approved card 4, fixed answer 0, open talk 1, refused 2", "1 turns without its answer", "  1. morra gloves  5", "  2. brisk flow flush syringe  2", " 10. ",
                     f"{day['ledger_usd']:.2f}; for one call", "not filled in"):
            self.assertIn(part, text)
        self.assertNotIn(" 11. ", text)
        self.assertNotIn("made up 11", text)
        self.assertIn("Calls                   0, 0 with video", costs.report({}, "2026-12-30"))

    def test_the_month(self):
        days = {d: {**costs.EMPTY, "ledger_usd": 1.0} for d in ("2026-11-30", "2026-12-01", "2026-12-28", "2026-12-29", "2026-12-30")}
        self.assertIn("Dollars of the month    3.00", costs.report(days, "2026-12-29"))

    def test_no_word_and_no_address_of_a_caller(self):
        file = self.dir / "costs.jsonl"
        log = costs.Costs(str(file), None, self.clock)
        conv, stt = with_model(Model())
        conv.visit.v.count = log.count
        address = conv.visit.v.address("203.0.113.7")
        conv.visit.v.refused(address, conv.visit.v.refusal("b", address))
        for text in ("My name is Zebedee Quux, what sizes does the Brisk Flow come in?", "Zebedee wants to know why the sky is blue", "Has Zebedee ordered the Corvane, and what does it cost?"):
            say(conv, stt, text)
        log.call(0, [], conv.asked)
        whole = file.read_text("utf-8") + costs.report(costs.read(file), log.day())
        for secret in ("ebedee", "uux", "sky", "203.0.113", address, "ordered"):
            self.assertNotIn(secret, whole)
        self.assertIn("brisk-flow-flush-syringe", whole)

    def test_the_command(self):
        env = {"UAV_ENV_FILE": str(self.dir / "none"), "PUBLIC_CALLS": "1", "COSTS_FILE": str(self.dir / "costs.jsonl")}

        def run(*a):
            out = io.StringIO()
            with patch.dict(os.environ, env), contextlib.redirect_stdout(out):
                return costs.main(list(a)), out.getvalue().strip()
        code, path = run("morning", "2026-12-29")
        self.assertEqual((code, Path(path)), (0, self.dir / "reports" / "2026-12-29.txt"))
        self.assertTrue(Path(path).read_text("utf-8").startswith("Report of 2026-12-29"))
        code, path = run("morning")
        self.assertLess(Path(path).stem, datetime.now(IST).strftime("%Y-%m-%d"))
        self.assertEqual((run("morning", "x")[0], run("morning", "2026-12-29", "x")[0]), (2, 2))
        env = {"UAV_ENV_FILE": str(self.dir / "none"), "PUBLIC_CALLS": "0", "LIVE_GPU": ""}
        self.assertEqual(run("morning")[0], 2)  # nothing is kept while the calls are off


if __name__ == "__main__":
    unittest.main()
