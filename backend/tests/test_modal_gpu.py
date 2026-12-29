"""ModalManager against a fake Modal and a clock that the test moves: no network, no package `modal`, no spend. Run: python -m tests.test_modal_gpu"""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import io
import json
import os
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
    def __init__(self, cloud, clock, boot_s, fails):
        self.cloud, self.clock, self.t0, self.boot_s, self.fails, self.problem, self.code = cloud, clock, clock(), boot_s, fails, "made-up reason" if fails else "", None

    @property
    def state(self):
        age = self.clock() - self.t0
        return "failed" if self.fails and age > 10 else "ready" if age >= self.boot_s else "loading" if age > 5 else "waiting"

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
        self.up, self.starts, self.stops, self.most, self.drivers = [], 0, 0, 0, []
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

    def test_cancelled_start_ends_after_the_idle_time(self):
        m, stop = self.make(), threading.Event()
        with self.assertRaises(GpuError) as e:
            m.acquire("c1", lambda s, *_: stop.set() if s == "loading" else None, stop)
        self.assertEqual(e.exception.code, "cancelled")
        self.until(m, 185)
        self.assertEqual(self.modal.up, [])


class Refusals(Case):
    def test_every_missing_limit(self):
        for name in ("card_per_s", "cpu_core_per_s", "memory_gib_per_s", "day_cap_usd", "month_cap_usd", "max_starts_per_day", "max_calls_per_day", "max_pod_minutes"):
            for value in (0, float("nan")):
                with self.subTest(name=name, value=value):
                    self.assertIn(name, self.refused(self.make(**{name: value}), "limits"))
        self.refused(self.make(approved_until=""), "limits")
        self.refused(self.make(portrait=""), "limits")
        self.assertEqual(self.modal.starts, 0)

    def test_an_empty_env_has_no_limits(self):
        miss = ModalConfig.from_env(lambda k, d: d).limits_missing()
        for name in ("card_per_s", "day_cap_usd", "month_cap_usd", "max_starts_per_day", "max_calls_per_day", "max_pod_minutes", "approved_until"):
            self.assertIn(name, miss)

    def test_day_month_and_date(self):
        self.assertIn("daily", self.refused(self.make(day_cap_usd=0.69), "budget"))
        self.assertIn("monthly", self.refused(self.make(month_cap_usd=0.69), "budget"))
        self.assertIn("expired", self.refused(self.make(approved_until="2020-01-01"), "budget"))
        self.assertEqual((self.modal.starts, (self.dir / "ledger.json").exists()), (0, False))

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
        c.popen = popen
        d = c.start("x", 1.0)
        for _ in range(100):
            if len(self.logs) == 2:
                break
            threading.Event().wait(0.05)
        self.assertEqual((d.state, d.poll()), ("ready", None))
        d.close()
        self.assertIsNotNone(d.poll())
        d.program.stdout.close()
        self.assertFalse([x for x in self.logs + given["words"] if "madeup" in x])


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


class Watchdog(Case):
    @classmethod
    def setUpClass(cls):
        file = Path(__file__).resolve().parents[2] / "deploy/hostinger/live_modal_watchdog.py"
        if not file.is_file():
            raise unittest.SkipTest("the image of the website does not hold the watchdog")
        spec = importlib.util.spec_from_file_location("live_modal_watchdog", file)
        cls.dog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dog)

    def look(self, *flags):
        (self.dir / "env").write_text("LIVE_GPU_MAX_POD_MINUTES=30\n" + "".join(f"{k}={v}\n" for k, v in KEYS.items()))
        with contextlib.redirect_stdout(io.StringIO()):
            return self.dog.main([str(self.dir / "env"), str(self.dir), *flags], make=lambda cfg, env: self.modal, clock=self.clock, sleep=self.clock.sleep)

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
            with patch.dict(os.environ, {"UAV_LIVE_PORTRAIT": "nancy", "UAV_LIVE_EAR": "large-v3-turbo"}):
                said = self.app.programs()
        face, speech = said["face"][0], said["speech"][0]
        self.assertEqual(face[face.index("--avatars") + 1], str(Path(d) / "portraits"))
        self.assertEqual(speech[speech.index("--ear") + 1], "large-v3-turbo")
        self.assertEqual({Path(n).name for n in self.app.SPEECH if "turbo" in n}, {"config.json", "model.bin", "preprocessor_config.json", "tokenizer.json", "vocabulary.json"})

    def test_the_watch_in_the_container(self):
        clock, ended = Clock(), []
        self.app.watch(clock() + 60, lambda: ended.append(clock()), clock, clock.sleep)
        self.assertEqual(len(ended), 1)
        self.app.watch(0, lambda: ended.append(0), clock, clock.sleep)
        self.assertEqual(ended[1:], [0])


if __name__ == "__main__":
    unittest.main()
