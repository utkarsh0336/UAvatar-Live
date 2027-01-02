"""ModalManager against a fake Modal and a clock that the test moves: no network, no package `modal`, no spend. Run: python -m tests.test_modal_gpu"""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tests.test_gpu_manager import Clock
from uav_backend import modal_gpu
from uav_backend.gpu_manager import IST, GpuError
from uav_backend.modal_gpu import ModalCloud, ModalConfig, ModalLedger, ModalManager

KEYS = {"MODAL_TOKEN_ID": "ak-madeupmadeup1", "MODAL_TOKEN_SECRET": "as-madeupmadeup2", "UAV_MODAL_PROXY_KEY": "wk-madeupmadeup3", "UAV_MODAL_PROXY_SECRET": "ws-madeupmadeup4"}
# made-up prices and limits: 1.2 dollars an hour, a life of 30 + 5 minutes = 0.7 dollars at most
LIMITS = dict(card_per_s=1 / 3600, cpu_core_per_s=0.025 / 3600, memory_gib_per_s=0.01 / 3600, cpu_cores=4, memory_gib=10, day_cap_usd=3, month_cap_usd=30, max_starts_per_day=4,
              max_calls_per_day=20, max_pod_minutes=30, idle_seconds=180, approved_until="2099-12-31", portrait="nancy", boot_timeout_s=600)


class FakeDriver:
    parts = {"container": 9.0, "loading": 7.3}

    def __init__(self, cloud, clock, boot_s, fails):
        self.cloud, self.clock, self.t0, self.boot_s, self.fails, self.problem, self.code = cloud, clock, clock(), boot_s, fails, "made-up reason" if fails else "", None

    @property
    def state(self):
        age = self.clock() - self.t0
        return "failed" if self.fails and age > 10 else "ready" if age >= self.boot_s else self.cloud.works if age > 5 else "waiting"

    def poll(self):
        return self.code

    def close(self):
        self.code = 0
        if not self.cloud.sticks:
            self.cloud.up = []

    def dies(self):
        self.code, self.cloud.up = 1, []


class FakeModal:
    def __init__(self, clock, boot_s=60, fails=False, sticks=False, stop_fails=0):
        self.clock, self.boot_s, self.fails, self.sticks, self.stop_fails = clock, boot_s, fails, sticks, stop_fails
        self.up, self.starts, self.stops, self.most, self.drivers, self.works = [], 0, 0, 0, [], "loading"
        self.before_start = lambda: None

    def running(self):
        return list(self.up)

    def start(self, name, end_at):
        self.before_start()
        self.starts += 1
        self.up.append(f"ap-{self.starts}")
        self.most = max(self.most, len(self.up))
        self.drivers.append(FakeDriver(self, self.clock, self.boot_s, self.fails))
        return self.drivers[-1]

    def stop(self):
        if self.stop_fails > 0:
            self.stop_fails -= 1
            raise GpuError(f"HTTP 500 for {KEYS['MODAL_TOKEN_SECRET']}", "provider")
        self.stops += 1
        self.up = []


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir, self.clock, self.logs = Path(self.tmp.name), Clock(), []
        self.modal = FakeModal(self.clock)

    def make(self, modal=None, **cfg):
        self.modal = modal or self.modal
        c = ModalConfig(key_dir=str(self.dir), **{**LIMITS, **cfg}).priced()
        return ModalManager(c, self.modal, ModalLedger(self.dir / "ledger.json", self.clock), background=lambda f: f(), log=self.logs.append, clock=self.clock,
                            sleep=self.clock.sleep, ready_probe=lambda *a, **k: True, start_reaper=False)

    def call(self, m, who="c1", cancel=None):
        said = []
        m.acquire(who, lambda s, msg, eta: said.append(s), cancel)
        return said

    def refused(self, m, code, who="c1"):
        with self.assertRaises(GpuError) as e:
            self.call(m, who)
        self.assertEqual(e.exception.code, code, str(e.exception))
        return str(e.exception)

    def until(self, m, seconds, beat=""):
        end = self.clock() + seconds
        while self.clock() < end:
            if beat:
                m.heartbeat(beat)
            m._reap_once()
            self.clock.sleep(1)

    def book(self):
        return json.loads((self.dir / "ledger.json").read_text())


class Lifecycle(Case):
    def test_start_idle_end_and_the_money(self):
        m = self.make()
        self.assertAlmostEqual(m.cfg.price_per_hr, 1.2)  # card 1 + 4 cores 0.1 + 10 GiB 0.1
        seen = []
        self.modal.before_start = lambda: seen.append(self.book()[-1])
        self.assertEqual(self.call(m), ["allocating", "loading", "connecting"])
        self.assertAlmostEqual(seen[0]["reserved_usd"], 0.7)  # in the file before the start
        self.assertAlmostEqual(m.ledger.spend_today_month()[0], 0.7)
        began = self.book()[0]["start"]
        m.release("c1")
        self.until(m, 178)
        self.assertEqual(len(self.modal.up), 1)
        self.until(m, 5)
        self.assertEqual((self.modal.up, m.pod), ([], None))
        line = self.book()[0]
        self.assertAlmostEqual(line["usd"], (line["end"] - began) / 3600 * 1.2, 3)
        self.assertLess(m.ledger.spend_today_month()[0], 0.1)

    def test_next_caller_gets_the_same_container(self):
        m = self.make()
        self.call(m)
        m.release("c1")
        self.until(m, 100)
        self.call(m, "c2")
        self.until(m, 200, "c2")
        self.assertEqual((self.modal.starts, len(self.modal.up)), (1, 1))

    def test_lease_ends_without_heartbeat(self):
        m = self.make()
        self.call(m)
        self.until(m, 300, "c1")
        self.assertEqual(len(self.modal.up), 1)
        self.until(m, 45 + 180 + 5)
        self.assertEqual(self.modal.up, [])

    def test_longest_life_in_a_running_call(self):
        m = self.make()
        self.call(m)
        self.until(m, 30 * 60 + 5, "c1")
        self.assertEqual(self.modal.up, [])
        self.assertIn("lifetime", self.book()[0]["reason"])

    def test_asked_twice_is_one_start(self):
        m, codes = self.make(), []

        def go(who):
            try:
                self.call(m, who)
            except GpuError as e:
                codes.append(e.code)
        ts = [threading.Thread(target=go, args=("same",)) for _ in range(3)]
        [t.start() for t in ts], [t.join() for t in ts]
        go("other")
        self.assertEqual((self.modal.starts, codes), (1, ["busy"]))

    def test_call_hours_keep_it_warm(self):
        now = datetime.fromtimestamp(self.clock(), IST).replace(hour=10, minute=0, second=0)
        self.clock.t = now.timestamp()
        m = self.make(warm_hours="09:30-10:20")
        self.call(m)
        m.release("c1")
        self.until(m, 900)
        self.assertEqual(len(self.modal.up), 1)
        self.until(m, 320)
        self.assertEqual(self.modal.up, [])

    def leaves_early(self, m):
        stop, said = threading.Event(), []
        with self.assertRaises(GpuError):
            m.acquire("c1", lambda s, text, eta: (said.append((s, text)), stop.set() if s == "loading" else None), stop)
        return said

    def test_the_first_compiling_goes_on_without_its_caller(self):
        for keep, ends in ((True, 480 + 180), (False, 180)):
            with self.subTest(keep=keep):
                self.modal = FakeModal(self.clock, boot_s=480)
                self.modal.works = "compiling"
                m = self.make(keep_compiled=keep)
                began = self.clock()
                said = self.leaves_early(m)
                self.assertEqual(said[-1][0], "loading")  # a word that the page knows
                self.assertIn("first time", said[-1][1])
                self.until(m, ends - 30)
                self.assertEqual(len(self.modal.up), 1)
                self.until(m, 60)
                self.assertEqual(self.modal.up, [])
                self.assertLess(self.clock() - began, ends + 60)

    def test_who_left_while_it_compiled_comes_back_to_the_same_container(self):
        self.modal = FakeModal(self.clock, boot_s=520)
        self.modal.works = "compiling"
        m = self.make(keep_compiled=True, max_starts_per_day=1)
        self.leaves_early(m)
        self.until(m, 580)  # longer than the start and shorter than start and idle time
        self.call(m, "c2")
        self.assertEqual((self.modal.starts, len(self.modal.up)), (1, 1))
        m.release("c2")
        self.until(m, 185)
        self.assertEqual((self.modal.starts, self.modal.up, m.ledger.open_ids()), (1, [], []))

    def test_compiling_without_end_is_ended(self):
        self.modal.boot_s, self.modal.works = 10_000, "compiling"
        m = self.make(keep_compiled=True)
        self.leaves_early(m)
        self.until(m, 600 + 180 + 5)
        self.assertEqual((self.modal.up, self.modal.starts), ([], 1))

    def test_the_seconds_of_a_start(self):
        m, etas = self.make(), []
        m.acquire("c1", lambda s, text, eta: etas.append((s, eta)))
        line = self.book()[0]
        self.assertEqual((line["parts"], m.usual_s()), ({"container": 9.0, "loading": 7.3}, line["ready_s"]))
        self.assertGreater(etas[0][1], 500)  # nothing measured yet: the longest that it may take
        self.assertTrue(any("loading 7.3" in x for x in self.logs))
        m.release("c1")
        self.until(m, 185)
        etas.clear()
        m.acquire("c2", lambda s, text, eta: etas.append((s, eta)))
        self.assertAlmostEqual(etas[0][1], line["ready_s"], delta=1)
        m.ledger.pods[:] = [{"ready_s": s} for s in (725.8, 184.8, 262.1, None, 191.9, 224.4, 234.8, 187.9, 178.5, None, 186.7)]
        self.assertEqual(m.usual_s(), 187.9)  # the middle one of the last five that got ready

    def test_one_try_without_a_call(self):
        m = self.make()
        with contextlib.redirect_stdout(io.StringIO()):
            said = modal_gpu.try_once(m)
        self.assertEqual((said["parts"]["loading"], self.modal.starts, self.modal.up, m.ledger.open_ids()), (7.3, 1, [], []))
        m = self.make(FakeModal(self.clock, fails=True))
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(GpuError):
            modal_gpu.try_once(m)
        self.assertEqual((self.modal.up, m.ledger.open_ids()), ([], []))

    def test_cancelled_start_ends_after_the_idle_time(self):
        m, stop = self.make(), threading.Event()
        with self.assertRaises(GpuError) as e:
            m.acquire("c1", lambda s, *_: stop.set() if s == "loading" else None, stop)
        self.assertEqual(e.exception.code, "cancelled")
        self.until(m, 185)
        self.assertEqual(self.modal.up, [])

    def test_it_ends_with_the_call(self):
        """LIVE_GPU_IDLE_SECONDS=0, the owner's word: the GPU starts with a call and ends in the moment the caller hangs up."""
        m = self.make(idle_seconds=0)
        self.call(m)
        self.until(m, 100, "c1")
        self.assertEqual(len(self.modal.up), 1)  # it stays through the call
        hung_up = self.clock()
        m.release("c1")  # no reaper ran
        self.assertEqual((self.modal.up, m.pod, m.terminating, m.ledger.open_ids()), ([], None, None, []))
        self.assertLess(self.book()[0]["end"] - hung_up, 1)
        self.assertEqual(self.book()[0]["reason"], "call c1 ended")
        self.call(m, "c2")  # the next caller gets one of his own
        m.release("c1")  # an old word about a call that is over
        self.assertEqual((self.modal.starts, len(self.modal.up)), (2, 1))
        m.release("c2")
        self.assertEqual((self.modal.up, self.modal.most), ([], 1))

    def test_hung_up_while_it_starts(self):
        for state in ("loading", "compiling"):
            with self.subTest(state=state):
                m, stop = self.make(FakeModal(self.clock), idle_seconds=0, keep_compiled=True), threading.Event()
                self.modal.works = state
                with self.assertRaises(GpuError) as e:
                    m.acquire("c1", lambda s, *_: stop.set() if s == "loading" else None, stop)
                self.assertEqual((e.exception.code, self.modal.up, m.pod, m.ledger.open_ids()), ("cancelled", [], None, []))

    def test_a_caller_who_vanished(self):
        m = self.make(idle_seconds=0)
        self.call(m)
        self.until(m, 47)  # nobody says that he is there: after 45 s his place is over, and with it the container
        self.assertEqual((self.modal.up, m.pod, m.ledger.open_ids(), self.modal.stops), ([], None, [], 0))

    def test_whose_call_may_start_it(self):
        def c(**env):
            return ModalConfig.from_env(lambda k, d: env.get(k, d)).faces()
        self.assertEqual((c(LIVE_GPU_PORTRAIT="eitan"), c(LIVE_GPU_PORTRAIT="eitan", LIVE_GPU_AVATARS="eitan, nancy")), (["eitan"], ["eitan", "nancy"]))


class Refusals(Case):
    def test_every_missing_limit(self):
        for name in ("card_per_s", "cpu_core_per_s", "memory_gib_per_s", "day_cap_usd", "month_cap_usd", "max_starts_per_day", "max_calls_per_day", "max_pod_minutes"):
            for value in (0, float("nan")):
                with self.subTest(name=name, value=value):
                    self.assertIn(name, self.refused(self.make(**{name: value}), "limits"))
        for value in (-1, float("nan")):
            self.assertIn("idle_seconds", self.refused(self.make(idle_seconds=value), "limits"))
        self.refused(self.make(approved_until=""), "limits")
        self.refused(self.make(portrait=""), "limits")
        self.assertEqual(self.modal.starts, 0)

    def test_an_empty_env_has_no_limits(self):
        miss = ModalConfig.from_env(lambda k, d: d).limits_missing()
        for name in ("card_per_s", "day_cap_usd", "month_cap_usd", "max_starts_per_day", "max_calls_per_day", "max_pod_minutes", "approved_until"):
            self.assertIn(name, miss)

    def test_the_settings_of_the_face(self):
        def c(**env):
            return ModalConfig.from_env(lambda k, d: env.get(k, d))
        self.assertEqual((c().face_way, c().keep_compiled, c().boot_timeout_s), ("", False, 900))
        self.assertEqual((c().wire, c(LIVE_GPU_WIRE="JPEG ").wire), ("h264", "jpeg"))
        self.assertEqual((c().route, c(LIVE_GPU_ROUTE="AP-South ").route), ("us-east", "ap-south"))
        new = c(LIVE_GPU_FACE_WAY="no-fp8", LIVE_GPU_KEEP_COMPILED="1", LIVE_GPU_BOOT_TIMEOUT_S="700")
        self.assertEqual((new.face_way, new.keep_compiled, new.boot_timeout_s), ("no-fp8", True, 700))
        self.assertEqual(c(LIVE_GPU_MAX_POD_MINUTES="16").max_pod_minutes, 16)
        for wrong in ({"LIVE_GPU_FACE_WAY": "fast"}, {"LIVE_GPU_WIRE": "mp4"}, {"LIVE_GPU_ROUTE": "india"}, {"LIVE_GPU_MAX_POD_MINUTES": "15"}):  # a life shorter than a start
            with self.assertRaises(ValueError):
                c(**wrong)

    def test_day_month_and_date(self):
        self.assertIn("daily", self.refused(self.make(day_cap_usd=0.69), "budget"))
        self.assertIn("monthly", self.refused(self.make(month_cap_usd=0.69), "budget"))
        self.assertIn("expired", self.refused(self.make(approved_until="2020-01-01"), "budget"))
        self.assertEqual((self.modal.starts, (self.dir / "ledger.json").exists()), (0, False))

    def test_the_last_day_is_a_real_day(self):
        for text in ("2099-1-1", "31-12-2099", "31/12/2099", "2099/12/31", "20991231", "2099-02-30", " 2099-12-31", "tomorrow"):
            with self.subTest(text):
                self.assertIn("approved_until", self.refused(self.make(approved_until=text), "limits"))
        today = datetime.fromtimestamp(self.clock(), IST).strftime("%Y-%m-%d")
        self.assertEqual(self.modal.starts, 0)
        m = self.make(approved_until=today)
        self.call(m)  # the day itself still counts
        m.release("c1")
        self.until(m, 185)
        self.clock.sleep(86400)
        self.assertIn("expired", self.refused(m, "budget"))

    def test_a_warm_container_takes_nobody_new_after_the_last_day(self):
        today = datetime.fromtimestamp(self.clock(), IST)
        m = self.make(approved_until=today.strftime("%Y-%m-%d"), max_pod_minutes=2000, day_cap_usd=1000, month_cap_usd=1000, idle_seconds=86400)
        self.call(m)
        self.assertEqual(m.refused_now(), "")
        self.clock.sleep(86400)
        self.call(m)  # the caller who has it goes on
        m.release("c1")
        self.assertEqual((m.refused_now(), m.full_by()), ("budget", "last day of the approval"))
        self.assertIn("expired", self.refused(m, "budget", "c2"))

    def test_who_has_left_starts_nothing(self):
        gone = threading.Event()
        m = self.make()
        m.terminating = SimpleNamespace(pod_id="before")

        def wait(seconds):  # he hangs up in the last second of waiting for the container before
            self.clock.sleep(seconds)
            m.terminating = None
            gone.set()
        m.sleep = wait
        with self.assertRaises(GpuError) as e:
            self.call(m, cancel=gone)
        self.assertEqual((e.exception.code, self.modal.starts, m.ledger.starts_today()), ("cancelled", 0, 0))
        m, late = self.make(), threading.Event()
        with patch.object(self.modal, "running", lambda: late.set() or []), self.assertRaises(GpuError) as e:  # ... while Modal's list is asked
            self.call(m, cancel=late)
        self.assertEqual((e.exception.code, self.modal.starts, m.ledger.starts_today()), ("cancelled", 0, 0))

    def test_a_list_of_calls_that_is_none(self):
        for text in ("[]", "null", "{}", '{"day": 1, "calls": 3}'):
            with self.subTest(text):
                m = self.make()
                (self.dir / "calls.json").write_text(text)
                self.assertEqual((m.refused_now(), m.full_by()), ("limits", "calls a day"))
                self.assertIn("calls.json", self.refused(m, "limits"))
        self.assertEqual(self.modal.starts, 0)

    def test_what_was_spent_counts(self):
        m = self.make(day_cap_usd=0.75)
        self.call(m)
        self.until(m, 600, "c1")
        m.release("c1")
        self.until(m, 185)
        self.refused(m, "budget", "c2")

    def test_starts_and_calls_a_day(self):
        m = self.make(max_starts_per_day=1)
        self.call(m)
        m.release("c1")
        self.until(m, 185)
        self.assertIn("start cap", self.refused(m, "budget", "c2"))
        m = self.make(max_calls_per_day=1)
        self.assertIn("call cap", self.refused(m, "budget", "c2"))
        self.clock.sleep(86400)
        self.call(m, "c2")

    def test_kill_switch(self):
        m = self.make()
        (self.dir / "disabled").write_text("")
        self.refused(m, "disabled")
        self.assertEqual(self.modal.starts, 0)

    def test_unknown_face_and_something_unknown_running(self):
        self.refused(self.make(face="flashhead-lite"), "disabled")
        self.modal.up = ["ap-unknown"]
        self.refused(self.make(), "provider")
        self.assertEqual(self.modal.starts, 0)


class Trouble(Case):
    def test_it_does_not_come_up(self):
        m = self.make(FakeModal(self.clock, fails=True))
        self.assertIn("made-up reason", self.refused(m, "boot"))
        self.assertEqual((self.modal.up, m.pod, m.ledger.open_ids()), ([], None, []))

    def test_it_takes_too_long(self):
        m = self.make(FakeModal(self.clock, boot_s=10_000))
        self.refused(m, "timeout")
        self.assertEqual((self.modal.up, m.ledger.open_ids()), ([], []))

    def test_two_starts_that_never_got_ready_are_enough_for_a_day(self):
        m = self.make(FakeModal(self.clock, fails=True))
        self.refused(m, "boot")
        self.refused(m, "boot")
        self.assertIn("never got ready", self.refused(m, "budget"))
        self.assertEqual((self.modal.starts, m.refused_now(), m.full_by()), (2, "budget", "failed starts"))
        self.modal.fails = False
        self.clock.sleep(86400)
        self.call(m)
        m.release("c1")
        self.until(m, 185)
        self.call(m, "c2")

    def test_a_failed_start_counts_also_when_the_reaper_sees_it_first(self):
        m = self.make(FakeModal(self.clock, fails=True))

        def wait(seconds):  # as on the server: the reaper looks every second, the waiting caller every two
            for _ in range(int(seconds)):
                self.clock.sleep(1)
                m._reap_once()
        m.sleep = wait
        for _ in range(2):
            self.refused(m, "boot")
        self.assertEqual([p.get("failed") for p in self.book()], [True, True])
        self.assertIn("never got ready", self.refused(m, "budget"))
        self.assertEqual(self.modal.starts, 2)

    def test_a_full_disk_keeps_no_container_alive_and_starts_none(self):
        m = self.make()
        self.call(m)
        with patch.object(Path, "write_text", side_effect=OSError(28, "No space left on device")):
            m.release("c1")
            for _ in range(200):
                with contextlib.suppress(OSError):  # as the loop of the reaper does
                    m._reap_once()
                self.clock.sleep(1)
            self.assertEqual((self.modal.up, m.pod, m.terminating), ([], None, None))
            with self.assertRaises(OSError):  # its cost cannot be written down first
                self.call(m, "c2")
        self.assertEqual(self.modal.starts, 1)

    def test_ready_there_but_the_ports_do_not_answer(self):
        m, began = self.make(), self.clock()
        m.ready_probe = lambda *a, **k: False
        self.refused(m, "timeout")
        self.assertEqual(self.modal.up, [])
        self.assertLess(self.clock() - began, 60 + 90 + 10)

    def test_it_dies_in_a_call(self):
        m = self.make()
        self.call(m)
        self.modal.drivers[0].dies()
        m._reap_once()
        self.assertEqual((m.pod, m.ledger.open_ids()), (None, []))
        self.call(m)  # Retry of the caller: a new one, alone
        self.assertEqual((self.modal.starts, self.modal.most), (2, 1))

    def test_video_lost_ends_it_at_once(self):
        m = self.make()
        self.call(m)
        m.report_lost("somebody else")
        self.assertEqual(len(self.modal.up), 1)
        m.report_lost("c1")
        self.assertEqual((self.modal.up, m.ledger.open_ids()), ([], []))

    def test_server_restarts_in_a_call(self):
        self.call(self.make())
        self.modal.sticks = True  # the hard case: Modal has not noticed yet
        m = self.make()
        self.refused(m, "provider", "c2")
        self.assertEqual(self.modal.most, 1)
        m._reap_once()
        self.assertEqual((self.modal.up, m.ledger.open_ids()), ([], []))
        self.call(m, "c2")
        self.assertEqual((m.gen, self.modal.most), (2, 1))

    def test_a_long_pause_of_the_server_costs_no_more_than_its_limit(self):
        self.call(self.make())
        self.modal.up = []
        self.clock.sleep(20 * 3600)
        m = self.make()
        m._reap_once()
        self.assertAlmostEqual(self.book()[0]["usd"], 0.7, 2)

    def test_a_stop_that_fails(self):
        m = self.make(FakeModal(self.clock, sticks=True, stop_fails=8))
        self.call(m)
        m.release("c1")
        self.until(m, 182)
        self.assertTrue(any("ALERT" in line for line in self.logs))
        self.assertTrue((self.dir / "alerts.log").is_file())
        self.assertEqual(len(m.ledger.open_ids()), 1)
        self.refused(m, "provider", "c2")
        self.assertEqual(self.modal.starts, 1)
        self.until(m, 30)
        self.assertEqual((self.modal.up, m.ledger.open_ids()), ([], []))
        self.assertFalse([line for line in self.logs if "madeup" in line])


class Cloud(Case):
    """The real ModalCloud with a made-up `python -m modal`."""
    apps = [{"app_id": "ap-1", "description": "mine", "state": "ephemeral"}, {"app_id": "ap-2", "description": "other", "state": "deployed"},
            {"app_id": "ap-3", "description": "mine", "state": "stopped"}]
    boxes = [{"container_id": "ta-1", "app_id": "ap-1"}, {"container_id": "ta-2", "app_id": "ap-2"}]

    def cloud(self, code=0, text=None):
        self.asked = []

        def run(words, env, **kw):
            self.asked.append((words[3:], env))
            said = text if text is not None else json.dumps(self.apps if words[3] == "app" else self.boxes) if words[4] == "list" else ""
            return SimpleNamespace(returncode=code, stdout=said, stderr=said)
        return ModalCloud(ModalConfig(key_dir=str(self.dir), modal_app="mine"), self.logs.append, env={**KEYS, "MODAL_PROFILE": "x"}, run=run)

    def test_only_its_own_and_the_app_first(self):
        c = self.cloud()
        self.assertEqual(c.running(), ["ap-1", "ta-1"])
        c.stop()
        self.assertEqual([w[-1] for w, _ in self.asked if "stop" in w], ["ap-1", "ta-1"])
        words, env = self.asked[0]
        self.assertFalse([k for k in KEYS.values() if k in " ".join(words)])
        self.assertTrue(env["MODAL_CONFIG_PATH"].endswith("no-config.toml") and "MODAL_PROFILE" not in env)

    def test_an_error_is_never_nothing_runs_and_hides_keys(self):
        for c in (self.cloud(1, f"bad token {KEYS['MODAL_TOKEN_ID']}"), self.cloud(0, "no list")):
            with self.assertRaises(GpuError) as e:
                c.running()
            self.assertNotIn("madeup", str(e.exception))

    def test_proof(self):
        said = modal_gpu.proof(self.cloud())
        self.assertFalse(said["nothing_runs"])
        self.assertEqual(len(said["apps_running"]), 2)

    def test_stop_and_proof_with_a_setting_that_cannot_be_read(self):
        made = []

        def cloud(cfg):
            made.append(self.cloud())
            made[-1].cfg = cfg
            return made[-1]
        for wrong in ({"LIVE_GPU_MAX_POD_MINUTES": "15"}, {"LIVE_GPU_WIRE": "mp4"}, {"LIVE_GPU_DAY_CAP_USD": "3 # a day"}):
            with self.subTest(wrong), patch.dict(os.environ, {"LIVE_GPU_MODAL_APP": "mine", "LIVE_GPU_KEY_DIR": str(self.dir), **wrong}), patch.object(modal_gpu, "ModalCloud", cloud):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(modal_gpu.main(["stop"]), 1)  # the made-up list still shows them
                    self.assertEqual([w[-1] for w, _ in self.asked if "stop" in w], ["ap-1", "ta-1"])
                    self.assertEqual(modal_gpu.main(["proof"]), 1)
                self.assertIn("nothing_runs", out.getvalue())
                self.assertIn("ALERT", err.getvalue())
                n = len(made)
                with self.assertRaises(ValueError):  # what could cost money does not go on
                    modal_gpu.main(["try", "--yes"])
                self.assertEqual(len(made), n)

    def test_proof_without_a_key_is_polite(self):
        out = io.StringIO()
        with patch.dict(os.environ, {k: "" for k in KEYS}), contextlib.redirect_stdout(out):
            self.assertEqual(modal_gpu.main(["proof"]), 2)
        self.assertIn("No proof: MODAL_TOKEN_ID and MODAL_TOKEN_SECRET not set", out.getvalue())

    def test_the_program_and_its_lines(self):
        c, given = self.cloud(), {}
        code = f"import sys;print('{{\"live\":\"ready\"}}',flush=True);print('{KEYS['MODAL_TOKEN_ID']}',flush=True);sys.stdin.read()"

        def popen(words, env, **kw):
            given.update(words=words, env=env)
            return subprocess.Popen([sys.executable, "-c", code], **kw)
        c.popen, c.cfg.face_way, c.cfg.keep_compiled = popen, "all", True
        d = c.start("x", 1.0)
        self.assertEqual([given["env"][f"UAV_LIVE_{k}"] for k in ("START", "END_AT", "FAST", "KEEP")], ["x", "1.0", "all", "1"])
        for _ in range(100):
            if len(self.logs) == 2:
                break
            threading.Event().wait(0.05)
        self.assertEqual((d.state, d.poll()), ("ready", None))
        d.close()
        self.assertIsNotNone(d.poll())
        d.program.stdout.close()
        self.assertFalse([x for x in self.logs + given["words"] if "madeup" in x])


    def test_the_images_and_models_get_the_same_settings(self):
        c = self.cloud()
        c.cfg.face_way, given = "no-fp8", []
        c.run = lambda words, env, **kw: given.append((words, env)) or SimpleNamespace(returncode=0)
        self.assertEqual(c.app(["build", "--yes"]), 0)
        words, env = given[0]
        self.assertEqual((words[1:], env["UAV_LIVE_FAST"], env["UAV_LIVE_APP"], env["UAV_LIVE_END_AT"]), ([str(modal_gpu.APP_FILE), "build", "--yes"], "no-fp8", "mine", "0.0"))
        self.assertEqual((env["UAV_LIVE_WIRE"], env["UAV_LIVE_ROUTE"]), ("h264", "us-east"))
        self.assertEqual(env["UAV_LIVE_LANGUAGES"], "", "the ear for four languages is off until it is chosen")
        c.cfg.ear_languages = "large-v3-turbo"
        c.app(["build", "--yes"])
        self.assertEqual(given[1][1]["UAV_LIVE_LANGUAGES"], "large-v3-turbo")

    def test_the_ear_for_four_languages_is_one_that_is_known(self):
        self.assertEqual([modal_gpu.ModalConfig.from_env({"LIVE_GPU_EAR_LANGUAGES": v}.get).ear_languages for v in (" Large-v3-Turbo ", "small", "")], ["large-v3-turbo", "small", ""])
        with self.assertRaisesRegex(ValueError, "LIVE_GPU_EAR_LANGUAGES"):
            modal_gpu.ModalConfig.from_env({"LIVE_GPU_EAR_LANGUAGES": "base.en"}.get)  # it knows English only

    def test_the_parts_come_through(self):
        lines = ['{"live": "loading", "parts": {"container": 9.0}}', '{"live": "ready", "parts": {"container": 9.0, "loading": 7.3}}']
        d = modal_gpu.Driver(SimpleNamespace(stdout=iter(lines)), self.logs.append)
        for _ in range(100):
            if d.state == "ready" and "loading" in d.parts:
                break
            threading.Event().wait(0.02)
        self.assertEqual((d.state, d.parts), ("ready", {"container": 9.0, "loading": 7.3}))


class Provider(Case):
    def test_live_gpu_modal(self):
        from uav_backend.config import Settings
        from uav_backend.live_provider import DisabledLiveProvider, ModalLiveProvider, make_live_provider
        with patch.dict(os.environ, {**{k: "" for k in KEYS}, "LIVE_GPU_KEY_DIR": str(self.dir)}):
            self.assertIsInstance(make_live_provider(Settings(live_gpu="modal"), self.logs.append), DisabledLiveProvider)
        with patch.dict(os.environ, {**KEYS, "LIVE_GPU_KEY_DIR": str(self.dir)}), patch.object(ModalCloud, "running", lambda self: []):
            p = make_live_provider(Settings(live_gpu="modal"), self.logs.append)
            self.assertIsInstance(p, ModalLiveProvider)
            with self.assertRaises(GpuError) as e:
                p.open("c1", lambda *a: None)
            self.assertEqual(e.exception.code, "limits")
            p.m.stopped = True
            p.m.reaper.join(5)
        self.assertNotIn("modal", sys.modules)
        self.assertFalse([x for x in self.logs if "madeup" in x])


    def test_a_wrong_day_or_a_damaged_ledger_is_no_video_and_the_log_says_why(self):
        from uav_backend.config import Settings
        from uav_backend.live_provider import DisabledLiveProvider, make_live_provider
        for place in ("modal", "runpod"):
            for day, ledger, why in (("2099-1-1", None, "YYYY-MM-DD"), ("tomorrow", None, "YYYY-MM-DD"), ("2099-12-31", "", "ledger.json"), ("2099-12-31", "{}", "ledger.json")):
                with self.subTest((place, day, ledger)), patch.dict(os.environ, {**KEYS, "RUNPOD_API_KEY": "madeup", "LIVE_GPU_KEY_DIR": str(self.dir), "LIVE_GPU_APPROVED_UNTIL": day}):
                    (self.dir / "ledger.json").unlink(missing_ok=True)
                    if ledger is not None:
                        (self.dir / "ledger.json").write_text(ledger)
                    self.logs.clear()
                    self.assertIsInstance(make_live_provider(Settings(live_gpu=place), self.logs.append), DisabledLiveProvider)
                    self.assertIn(why, self.logs[-1])


class Watchdog(Case):
    @classmethod
    def setUpClass(cls):
        file = Path(__file__).resolve().parents[2] / "deploy/hostinger/live_modal_watchdog.py"
        if not file.is_file():
            raise unittest.SkipTest("the image of the website does not hold the watchdog")
        spec = importlib.util.spec_from_file_location("live_modal_watchdog", file)
        cls.dog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dog)

    def look(self, *flags, more=""):
        (self.dir / "env").write_text("LIVE_GPU_MAX_POD_MINUTES=30\n" + more + "".join(f"{k}={v}\n" for k, v in KEYS.items()))
        with contextlib.redirect_stdout(io.StringIO()):
            return self.dog.main([str(self.dir / "env"), str(self.dir), *flags], make=lambda cfg, env: self.modal, clock=self.clock, sleep=self.clock.sleep)

    def test_the_files_that_the_guide_copies_are_enough(self):
        """31 December 2026: the code had got one file more, the guide did not name it, and the watchdog of the live server stood still for a minute."""
        repo = Path(__file__).resolve().parents[2]
        line = next(x for x in (repo / "deploy/hostinger/DEPLOY.md").read_text("utf-8").splitlines() if "cp --parents deploy/hostinger/live_modal_watchdog.py" in x)
        names = re.search(r"uav_backend/\{([a-z_,]+)\}\.py", line)[1].split(",")
        for name in ("deploy/hostinger/live_modal_watchdog.py", *(f"backend/uav_backend/{n}.py" for n in names)):
            (self.dir / "dog" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / "dog" / name).write_bytes((repo / name).read_bytes())
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        got = subprocess.run([sys.executable, str(self.dir / "dog/deploy/hostinger/live_modal_watchdog.py")], env=env, capture_output=True, text=True, timeout=60)
        self.assertNotIn("Traceback", got.stderr)
        self.assertEqual(got.returncode, 2)  # nothing was named: it prints how it is used

    def test_it_leaves_a_call_alone_and_ends_what_a_dead_server_left(self):
        m = self.make()
        self.call(m)
        self.until(m, 300, "c1")
        self.assertEqual((self.look("--all-idle"), len(self.modal.up)), (0, 1))
        self.clock.sleep(150)  # docker compose down: nobody says "alive" any more
        self.assertEqual((self.look("--dry-run"), len(self.modal.up)), (0, 1))
        self.assertEqual((self.look(), self.modal.up), (0, []))

    def test_unknown_idle_and_a_stop_that_fails(self):
        self.modal.up = ["ap-lost"]
        self.assertEqual((self.look(), self.modal.up), (0, []))
        m = self.make()
        self.call(m)
        m.release("c1")
        self.assertEqual((self.look(), len(self.modal.up)), (0, 1))
        self.assertEqual((self.look("--all-idle"), self.modal.up), (0, []))
        self.modal.up, self.modal.stop_fails = ["ap-9"], 99
        self.clock.sleep(4000)
        self.assertEqual(self.look(), 1)
        self.assertFalse(list(self.dir.glob("*.log")))  # never into the folder that the container may write
        logs = self.dir / "logs"
        logs.mkdir()
        self.modal.stop_fails = 99
        with unittest.mock.patch.dict(os.environ, LOGS_DIRECTORY=str(logs)):
            self.assertEqual(self.look(), 1)
        self.assertIn("NOT PROVEN", (logs / "alerts.log").read_text())
        self.assertNotIn("madeup", (logs / "watchdog.log").read_text())

    def test_a_setting_that_cannot_be_read_does_not_blind_it(self):
        logs = self.dir / "logs"
        logs.mkdir()
        for wrong in ("LIVE_GPU_MAX_POD_MINUTES=15\n", "LIVE_GPU_WIRE=mp4\n", "LIVE_GPU_DAY_CAP_USD=three\n"):
            with self.subTest(wrong), patch.dict(os.environ, LOGS_DIRECTORY=str(logs)):
                (logs / "alerts.log").unlink(missing_ok=True)
                self.modal.up = ["ap-lost"]
                self.assertEqual((self.look(more=wrong), self.modal.up), (0, []))
                self.assertIn("cannot be read", (logs / "alerts.log").read_text())
        m = self.make()
        self.call(m)
        self.until(m, 300, "c1")
        self.assertEqual((self.look(more=wrong), len(self.modal.up)), (0, 1))  # a call that runs goes on
        for _ in range(1700):  # older than the life in the ledger, and the server says "alive" all the time
            m._say_alive()
            self.clock.sleep(1)
        self.assertEqual((self.look(more=wrong), len(self.modal.up)), (0, 1))
        self.clock.sleep(200)
        m._say_alive()
        self.assertEqual((self.look(more=wrong), self.modal.up), (0, []))

    def test_a_remark_behind_a_setting_is_no_part_of_it(self):
        (self.dir / "env").write_text("A=2 # a day\nB=\"x # y\" # z\nC='q'\nD=a#b\nE= # nothing\n#F=1\n G = h \n")
        self.assertEqual(self.dog.env(str(self.dir / "env")), {"A": "2", "B": "x # y", "C": "q", "D": "a#b", "E": "", "G": "h"})
        self.modal.up = ["ap-lost"]
        self.assertEqual((self.look(more="LIVE_GPU_DAY_CAP_USD=3 # a day\n"), self.modal.up), (0, []))

    def test_the_service_is_not_root(self):
        text = (Path(__file__).resolve().parents[2] / "deploy/hostinger/systemd/uavatar-staging-modal-watchdog.service").read_text("utf-8")
        for line in ("User=10001", "NoNewPrivileges=yes", "LogsDirectory=", "BindReadOnlyPaths=/srv/uavatar-live-staging/private/live-gpu:"):
            self.assertIn("\n" + line, text)

    def test_alive_is_never_half_written(self):
        m = self.make()
        self.clock.sleep(20)
        real, seen = os.replace, []
        with unittest.mock.patch("os.replace", lambda a, b: (seen.append((Path(b).name, float(Path(a).read_text()), float(Path(b).read_text()))), real(a, b))):
            m._say_alive()
        self.assertEqual([(n, new > old) for n, new, old in seen], [("alive", True)])


class Bridge(unittest.IsolatedAsyncioTestCase):
    """The part that runs at Modal, with an empty stand-in for the package `modal`."""

    @classmethod
    def setUpClass(cls):
        file = Path(__file__).resolve().parents[1] / "modal_live/live_app.py"
        if not file.is_file():
            raise unittest.SkipTest("the image of the website does not hold the app for Modal")
        same = lambda *a, **k: lambda x: x  # noqa: E731
        stub = MagicMock()
        stub.App.return_value.cls = stub.App.return_value.function = stub.concurrent = stub.enter = stub.exit = stub.asgi_app = same
        spec = importlib.util.spec_from_file_location("live_app", file)
        cls.app = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"modal": stub}):
            spec.loader.exec_module(cls.app)

    async def talk(self, path, came, ports, state=None):
        said, box = [], asyncio.Queue()
        for m in ({"type": "websocket.connect"}, *came):
            box.put_nowait(m)

        async def send(m):
            said.append(m)
            if m.get("bytes") or m.get("text"):
                box.put_nowait({"type": "websocket.disconnect"})
        await asyncio.wait_for(self.app.bridge({"type": "websocket", "path": path}, box.get, send, ports, state or self.app.State()), 5)
        return said

    async def test_bytes_state_and_closed_doors(self):
        async def echo(r, w):
            w.write(b"back " + await r.read(100))
            await w.drain()
        server = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        said = await self.talk("/tcp/face", [{"type": "websocket.receive", "bytes": b"hello"}], {"face": port})
        self.assertEqual([m.get("bytes") for m in said if m["type"] == "websocket.send"], [b"back hello"])
        server.close()
        for path in ("/tcp/unknown", "/", "/tcp/face"):
            self.assertEqual([m["type"] for m in await self.talk(path, [], {"face": 1})], ["websocket.close"])
        state = self.app.State()
        self.assertIn('"loading"', (await self.talk("/tcp/hold", [], {}, state))[1]["text"])
        state.ready = {"face", "speech"}
        self.assertIn('"ready"', (await self.talk("/tcp/hold", [], {}, state))[1]["text"])
        state.problem = "face ended"
        self.assertIn('"failed"', (await self.talk("/tcp/hold", [], {}, state))[1]["text"])

    def test_the_programs_of_the_container(self):
        with tempfile.TemporaryDirectory() as d, patch.object(self.app, "BIG", Path(d)):
            (Path(d) / "portraits/nancy").mkdir(parents=True)
            (Path(d) / "portraits/nancy/portrait.png").write_bytes(b"x")
            with patch.dict(os.environ, {"UAV_LIVE_PORTRAIT": "nancy", "UAV_LIVE_EAR": "large-v3-turbo", "UAV_LIVE_KEEP": "", "UAV_LIVE_WIRE": ""}):
                said = self.app.programs()
                with patch.dict(os.environ, {"UAV_LIVE_KEEP": "1", "UAV_LIVE_WIRE": "h264"}), patch.object(self.app, "FAST", "no-fp8"):
                    new = self.app.programs()["face"][0]
        face, speech = said["face"][0], said["speech"][0]
        self.assertFalse({"--fast", "--compiled", "--wire"} & set(face))
        self.assertEqual(new[new.index("--wire") + 1], "h264")
        self.assertEqual((new[new.index("--fast") + 1], new[new.index("--compiled") + 1]), ("no-fp8", str(Path(d) / "compiled")))
        self.assertEqual(face[face.index("--avatars") + 1], str(Path(d) / "portraits"))
        self.assertEqual(speech[speech.index("--ear") + 1], "large-v3-turbo")
        self.assertEqual({Path(n).name for n in self.app.SPEECH if "turbo" in n}, {"config.json", "model.bin", "preprocessor_config.json", "tokenizer.json", "vocabulary.json"})

    def test_the_parts_of_a_start(self):
        state, clock, kept = self.app.State(), Clock(), []

        class Log:
            def __iter__(self):
                for wait, line in ((2, "10:00:00 STEP unpacking"), (3, "10:00:03 STEP loading"), (7, "10:00:10 STEP compiling"), (0, "?"), (400, "10:07:00 STEP packing"),
                                   (9, "10:07:09 STEP clips"), (4, "10:07:13 READY port 8790"), (50, "10:08:00 session 1 connected")):
                    if line == "?":
                        seen.append(state.said()["live"])
                    clock.sleep(wait)
                    yield line + "\n"
        seen = []
        with contextlib.redirect_stdout(io.StringIO()):
            self.app.follow("face", SimpleNamespace(stdout=Log(), wait=lambda: 1), "READY port", state, lambda: kept.append(1), clock)
        self.assertEqual((seen, kept), (["compiling"], [1]))
        self.assertEqual(state.parts, {"loading": 9.0, "unpacking": 3.0, "compiling": 400.0, "packing": 9.0, "clips": 4.0})
        self.assertEqual(state.ready, {"face"})
        self.assertIn("face ended (1)", state.said()["problem"])

    def test_ready_needs_both(self):
        state = self.app.State()
        for name, line in (("speech", "SPEECH READY port 8792"), ("face", "READY port 8790")):
            self.assertEqual(state.said()["live"], "loading")
            program = SimpleNamespace(stdout=iter([line]), wait=lambda: seen.append(state.said()) or 0)
            seen = []
            with contextlib.redirect_stdout(io.StringIO()):
                self.app.follow(name, program, line, state)
            state.problem = ""
        self.assertEqual((seen[0]["live"], set(seen[0]["parts"])), ("ready", {"speech", "loading"}))

    def test_a_second_container_of_the_same_start_loads_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            book = Path(d) / "starts/app"
            self.assertEqual([self.app.first_time(s, book) for s in ("g1", "g1", "g2")], [True, False, True])
            state, begun = self.app.State(), []
            live = self.app.Live()
            with patch.object(self.app, "BIG", Path(d)), patch.object(self.app, "NAME", "app"), patch.object(self.app, "STATE", state), \
                    patch.object(self.app.threading, "Thread", lambda **k: SimpleNamespace(start=lambda: None)), \
                    patch.object(self.app, "programs", lambda: begun.append(1) or {}), patch.dict(os.environ, {"UAV_LIVE_START": "g2"}):
                live.begin()
        self.assertEqual((begun, state.said()["live"]), ([], "failed"))

    def test_the_two_images(self):
        def words(fast):
            image = self.app.modal.Image.debian_slim.return_value = MagicMock()
            for name in ("apt_install", "run_commands", "add_local_file"):
                getattr(image, name).return_value = image
            self.app._image(fast)
            return " ".join(str(c) for c in image.mock_calls)
        new, before = words("no-fp8"), words("")
        self.assertIn("requirements-face-fast.txt", new)
        self.assertNotIn("flash_attn", new)
        self.assertTrue("av==19.0.2" in new and "av==19.0.2" in before)
        self.assertTrue("flash_attn" in before and "requirements-face-fast" not in before)
        self.assertTrue((Path(__file__).resolve().parents[2] / "trainer/requirements-face-fast.txt").is_file())

    def test_other_line_ends_are_no_other_image(self):
        """31 December 2026: one file had LF in one folder and CRLF in the other, and Modal built everything anew while a caller waited."""
        with tempfile.TemporaryDirectory() as d:
            unix, windows = Path(d) / "a/r.txt", Path(d) / "b/r.txt"
            for f, text in ((unix, b"torch==1\npillow\n"), (windows, b"torch==1\r\npillow\r\n")):
                f.parent.mkdir()
                f.write_bytes(text)
            self.assertEqual(self.app._same(unix).read_bytes(), self.app._same(windows).read_bytes())
            self.assertEqual((self.app._same(windows), self.app._same(unix).name, unix.read_bytes()), (windows, "r.txt", b"torch==1\npillow\n"))
            gone = Path(d) / "gone.txt"  # in the container
            self.assertEqual(self.app._same(gone), gone)
            windows.chmod(0o664)  # as `git archive` writes it: for Modal another file (on Windows there is no 664, and Modal reads 644)
            self.assertEqual((self.app._same(windows).read_bytes(), self.app._same(windows) == windows), (windows.read_bytes(), os.name == "nt"))
            if os.name != "nt":
                self.assertEqual({self.app._same(x).stat().st_mode & 0o7777 for x in (unix, windows)}, {0o644})

    def test_the_container_ends_before_its_owner(self):
        """The line that waits for the server's word is still there when everything else is over: no traceback in the log."""
        gate, broke, begun = threading.Event(), [], []

        async def over(*a):
            pass
        real = threading.Thread
        with patch.object(self.app, "tunnel", over), patch.object(self.app.sys, "stdin", SimpleNamespace(read=gate.wait)), \
                patch.object(self.app.threading, "Thread", lambda **k: begun.append(real(**k)) or begun[-1]), patch.object(threading, "excepthook", broke.append):
            asyncio.run(self.app._live("", {"ports": {}, "end_at": 0}, {}))
            gate.set()
            begun[0].join(5)
        self.assertEqual((broke, begun[0].is_alive()), ([], False))

    async def test_the_tunnel_starts_one_container_only(self):
        try:
            from aiohttp import web
        except ModuleNotFoundError:
            self.skipTest("no aiohttp here")
        came, said, breaks = [], [], []

        async def door(request):
            came.append(request.path)
            if breaks:
                return web.Response(status=500)
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if request.path == "/tcp/hold":
                await ws.send_str('{"live": "ready", "parts": {"loading": 7.3}}')
                await asyncio.sleep(0.3)
            else:
                await ws.send_bytes(b"hello")
            await ws.close()
            return ws
        site = web.Application()
        site.router.add_get("/tcp/{name}", door)
        runner = web.AppRunner(site)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        self.addAsyncCleanup(runner.cleanup)
        url = f"http://127.0.0.1:{runner.addresses[0][1]}"
        with contextlib.closing(__import__("socket").create_server(("127.0.0.1", 0))) as s:
            port = s.getsockname()[1]

        async def use(wait):
            await asyncio.sleep(wait)
            r, w = await asyncio.open_connection("127.0.0.1", port)
            got = await r.read(10)
            w.close()
            return got
        with patch.dict(os.environ, KEYS), patch.object(self.app, "say", lambda **k: said.append(k)):
            _, got = await asyncio.gather(self.app.tunnel(url, {"face": port}, 20, asyncio.Event(), {"app": 1.0}), use(0.2))
            self.assertEqual((got, came), (b"hello", ["/tcp/hold", "/tcp/face"]))
            self.assertEqual(said[0]["parts"].keys(), {"app", "container", "loading"})
            self.assertEqual(said[-1]["live"], "failed")  # the container went away: nobody asks for another one
            came.clear(), said.clear(), breaks.append(1)
            real = asyncio.wait
            with patch.object(self.app.asyncio, "wait", lambda what, timeout=None, **k: real(what, timeout=min(timeout or 9, 0.5), **k)):
                _, got = await asyncio.gather(self.app.tunnel(url, {"face": port}, 20, asyncio.Event()), use(0.2))
        self.assertEqual((got, came), (b"", ["/tcp/hold"] * 3))
        self.assertIn("3 times", said[-1]["problem"])

    def test_the_watch_in_the_container(self):
        clock, ended = Clock(), []
        self.app.watch(clock() + 60, lambda: ended.append(clock()), clock, clock.sleep)
        self.assertEqual(len(ended), 1)
        self.app.watch(0, lambda: ended.append(0), clock, clock.sleep)
        self.assertEqual(ended[1:], [0])


if __name__ == "__main__":
    unittest.main()
