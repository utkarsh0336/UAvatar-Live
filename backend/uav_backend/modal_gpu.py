"""On-demand GPU at Modal for the Live Video Call (LIVE_GPU=modal). The rules of gpu_manager.py (lease, heartbeat, idle end, longest life, caps, kill switch,
reaper) are used as they are; this file holds what is different at Modal:

  ModalConfig     the settings, and the price of a second: card + processor + memory, all from the private env. A limit that is missing refuses every start.
  ModalLedger     writes the whole possible cost of a container BEFORE the start; settles it when Modal's own list shows that nothing runs any more.
  ModalCloud      speaks with Modal through programs of its own: `python -m modal ...` for the lists and the stop, backend/modal_live/live_app.py for the container.
                  This server never imports the package `modal` (Apache 2.0, pinned in trainer/requirements-modal.txt).
  ModalManager    one container, never two. The container lives inside the program live_app.py (not detached): when the program ends, Modal ends the container.

A restart of the server ends that program too, so a container is not taken over after a restart: what is left is stopped and settled, and the next call starts anew.

  python -m uav_backend.modal_gpu proof    Modal's own lists: does anything run? It changes nothing.
  python -m uav_backend.modal_gpu stop     ends every app of this server at Modal, then the proof.
  python -m uav_backend.modal_gpu build --yes                       live_app.py with the settings of this server: the images (no GPU)
  python -m uav_backend.modal_gpu fill --yes                        ... the images and the models into the Volume (no GPU)
  python -m uav_backend.modal_gpu portrait <folder> <name> --yes    ... an avatar (its picture, its clips for listening) into the Volume (no container)
  python -m uav_backend.modal_gpu try --yes      ONE START WITH THE GPU, without a call: every cap counts. It says the seconds of each part, ends it, then the proof.
                                                 Only while the server of this LIVE_GPU_KEY_DIR does not run. The first one compiles and writes the pack.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .gpu_manager import IST, GpuConfig, GpuError, LivePodManager, PodState, SpendLedger, is_day
from .private_file import write_whole

SECRETS = ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET", "UAV_MODAL_PROXY_KEY", "UAV_MODAL_PROXY_SECRET")
APP_FILE = Path(os.environ.get("LIVE_GPU_APP_FILE") or Path(__file__).resolve().parents[1] / "modal_live" / "live_app.py")  # the Docker image sets its own place
FACES = ("flashhead-pro",)  # the faces that live_app.py can run
FACE_WAYS = ("", "no-fp8", "all")  # how it runs: as before, or the makers' faster way without or with 8 bit (benchmark/flashhead/pod/fh_stream_server.py --fast)
WIRES = ("h264", "jpeg")
ROUTES = ("us-east", "us-west", "eu-west", "ap-south")  # modal.com/docs/guide/region-selection, 31 December 2026: without a choice every byte goes over Virginia. No extra price
EARS = ("large-v3-turbo", "base.en", "cpu")  # the Whisper on the card; "cpu": the ear of the server's processor (live_provider.py)
LANGUAGE_EARS = ("", "large-v3-turbo", "small")  # Whispers that know Hindi, Hebrew and Spanish too (speech_worker.py --languages); both have to lie on the Volume
START = "uav-live-modal-"


def hide(text: str, env=None) -> str:
    """Every key of Modal in the environment, and everything that looks like one, becomes ***."""
    env = os.environ if env is None else env
    for name in SECRETS:
        if env.get(name):
            text = text.replace(env[name], "***")
    return re.sub(r"\b(ak|as|wk|ws)-[A-Za-z0-9]{8,}", r"\1-***", text)


# --------------------------------------------------------------------------------------------------------------
@dataclass
class ModalConfig(GpuConfig):
    card_per_s: float = 0.0          # dollars a second of the card
    cpu_core_per_s: float = 0.0      # dollars a second of one processor core
    memory_gib_per_s: float = 0.0    # dollars a second of one GiB of memory
    cpu_cores: float = 4.0           # the container may take no more than this: the price counts the most
    memory_gib: float = 48.0
    max_calls_per_day: int = 0       # video calls of the whole site
    modal_gpu: str = "RTX-PRO-6000"
    modal_app: str = "uavatar-live-gpu"   # one name for each server: whatever has this name belongs to this server
    face: str = "flashhead-pro"
    face_way: str = ""               # one of FACE_WAYS. Another way is another image: `build` first
    ear_languages: str = ""          # one of LANGUAGE_EARS: the ear for English, Hindi, Hebrew and Spanish beside `ear`. It is only used where UAV_INTERACTION has `languages`
    route: str = "us-east"           # over which of Modal's places the bytes go: one of ROUTES, the one nearest to this server
    wire: str = "h264"               # how the pictures come from the container to this server: one of WIRES. h264 is about 1 Mbit/s, jpeg 6.5
    keep_compiled: bool = False      # what PyTorch compiled stays in the Volume, so that only the first start compiles (427 and 557 s in the trainer's runs of 29 December 2026)
    max_failed_starts: int = 2       # so many starts of a day in a row that never got ready, and no other one begins that day
    portrait: str = ""               # the folder of the starting picture in the Volume
    avatars: str = ""                # "eitan,nancy": whose call may start the GPU (each has a folder in the Volume); empty: only `portrait`. The others are called by voice
    ear: str = "large-v3-turbo"
    warm_hours: str = ""             # "10:00-12:30,15:00-16:00" (IST): in them an idle container stays until the end of the window

    @staticmethod
    def from_env(get: Callable[[str, str], str]) -> "ModalConfig":
        c = ModalConfig(**vars(GpuConfig.from_env(get)))
        for f, typ in (("card_per_s", float), ("cpu_core_per_s", float), ("memory_gib_per_s", float), ("cpu_cores", float), ("memory_gib", float),
                       ("max_calls_per_day", int), ("modal_gpu", str), ("modal_app", str), ("face", str), ("face_way", str), ("ear_languages", str), ("wire", str), ("route", str), ("keep_compiled", lambda v: v == "1"),
                       ("max_failed_starts", int), ("portrait", str), ("avatars", str), ("ear", str), ("warm_hours", str)):
            v = get("LIVE_GPU_" + f.upper(), "")
            if v != "":
                setattr(c, f, typ(v))
        c.ear = c.ear.strip().lower()
        if c.ear not in EARS:
            raise ValueError(f"LIVE_GPU_EAR is not one of: {', '.join(EARS)}")
        c.face_way = c.face_way.strip().lower()
        if c.face_way not in FACE_WAYS:
            raise ValueError(f"LIVE_GPU_FACE_WAY is not one of: {', '.join(FACE_WAYS[1:])}, or empty")
        c.ear_languages = c.ear_languages.strip().lower()
        if c.ear_languages not in LANGUAGE_EARS:
            raise ValueError(f"LIVE_GPU_EAR_LANGUAGES is not one of: {', '.join(LANGUAGE_EARS[1:])}, or empty")
        c.wire = c.wire.strip().lower()
        c.route = c.route.strip().lower()
        if c.route not in ROUTES:
            raise ValueError(f"LIVE_GPU_ROUTE is not one of: {', '.join(ROUTES)}")
        if c.wire not in WIRES:
            raise ValueError(f"LIVE_GPU_WIRE is not one of: {', '.join(WIRES)}")
        if get("LIVE_GPU_BOOT_TIMEOUT_S", "") == "":
            c.boot_timeout_s = 900  # the first start compiles for 7 to 10 minutes, beside the start of the container
        if get("LIVE_GPU_MAX_POD_MINUTES", "") == "":
            c.max_pod_minutes = 0  # the longest life is a limit too: without it nothing starts
        if 0 < c.max_pod_minutes * 60 <= c.boot_timeout_s:
            raise ValueError("LIVE_GPU_MAX_POD_MINUTES must be longer than LIVE_GPU_BOOT_TIMEOUT_S (900 s if not set), else a slow start is paid and ends before the call")
        return c.priced()

    @staticmethod
    def to_end(get: Callable[[str, str], str]) -> tuple["ModalConfig", str]:
        """For all that only looks and ends (stop, proof, the watchdog): a setting that cannot be read never keeps a container alive. Then the name of the app
        and the folder are enough, and the second value says what is wrong."""
        try:
            return ModalConfig.from_env(get), ""
        except ValueError as e:
            c = ModalConfig()
            c.modal_app, c.key_dir = get("LIVE_GPU_MODAL_APP", "") or c.modal_app, get("LIVE_GPU_KEY_DIR", "") or c.key_dir
            return c, f"ALERT a setting LIVE_GPU_... cannot be read ({e}): the server starts nothing with it. What runs is ended all the same"

    def priced(self) -> "ModalConfig":
        self.price_per_hr = 3600 * (self.card_per_s + self.cpu_cores * self.cpu_core_per_s + self.memory_gib * self.memory_gib_per_s)
        self.max_sessions = 1  # the face server speaks with one caller
        return self

    def limits_missing(self) -> list[str]:
        names = ("card_per_s", "cpu_core_per_s", "memory_gib_per_s", "cpu_cores", "memory_gib", "day_cap_usd", "month_cap_usd", "max_starts_per_day",
                 "max_calls_per_day", "max_pod_minutes")
        miss = [n for n in names if not (math.isfinite(getattr(self, n)) and getattr(self, n) > 0)]  # NaN would let everything through
        miss += [n for n in ("idle_seconds", "cleanup_margin_min") if not (math.isfinite(getattr(self, n)) and getattr(self, n) >= 0)]  # idle 0: it ends with the call
        return miss + ([] if is_day(self.approved_until) else ["approved_until"]) + ([] if self.portrait else ["portrait"])

    def faces(self) -> list[str]:
        """The avatars (ids of their profiles) whose call may start the GPU."""
        return [a for a in (p.strip() for p in (self.avatars or self.portrait).split(",")) if a]

    def most_seconds(self) -> float:
        return (self.max_pod_minutes + self.cleanup_margin_min) * 60

    def warm_until(self, now: float) -> float:
        """The end of the window of LIVE_GPU_WARM_HOURS in which `now` lies, else 0."""
        t = datetime.fromtimestamp(now, IST)
        for part in filter(None, (p.strip() for p in self.warm_hours.split(","))):
            a, _, b = part.partition("-")
            (h1, m1), (h2, m2) = (map(int, x.split(":")) for x in (a, b))
            if (h1, m1) <= (t.hour, t.minute) < (h2, m2):
                return t.replace(hour=h2, minute=m2, second=0, microsecond=0).timestamp()
        return 0.0


# --------------------------------------------------------------------------------------------------------------
class ModalLedger(SpendLedger):
    """An open line counts with its whole reservation; a settled one with its seconds."""

    def mark(self, pod_id: str, **kv) -> None:
        """A full disk never keeps a container alive: this server knows it all the same, and a line that is still open in the file counts in full. (`reserve` must be written.)"""
        with contextlib.suppress(OSError):
            super().mark(pod_id, **kv)

    def reserve(self, name: str, price: float, seconds: float, gen: int) -> None:
        with self.lock:
            now = self.clock()
            self.pods.append({"id": name, "name": name, "gen": gen, "price_per_hr": price, "start": now, "most_s": seconds, "reserved_usd": seconds / 3600 * price,
                              "deadline": None, "term_requested": None, "end": None, "reason": None})
            self._save()

    def settle(self, name: str, reason: str, seen_running: bool) -> None:
        """`seen_running`: Modal's list still showed it a moment ago, so every second until now counts; else at most the time that its own limit allowed."""
        rec = next((p for p in self.pods if p["id"] == name and p["end"] is None), None)
        if rec:
            now = self.clock()
            end = now if seen_running else min(now, rec["start"] + rec["most_s"])
            self.mark(name, end=end, reason=reason, usd=round((end - rec["start"]) / 3600 * rec["price_per_hr"], 4))

    def spend(self, since: float) -> float:
        now, total = self.clock(), 0.0
        for p in self.pods:
            if p["end"] is None:
                total += max(p["reserved_usd"], (now - p["start"]) / 3600 * p["price_per_hr"])
            else:
                total += max(0.0, p["end"] - max(p["start"], since)) / 3600 * p["price_per_hr"]
        return total


# --------------------------------------------------------------------------------------------------------------
class Driver:
    """The program live_app.py: it holds the container and carries the two local ports to it. Its lines are JSON; `state` is the last one."""

    def __init__(self, program: subprocess.Popen, log: Callable[[str], None]):
        self.program, self.log, self.state, self.problem = program, log, "starting", ""
        self.parts: dict[str, float] = {}  # the seconds of every part of the start that is over
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.program.stdout:
            line = line.strip()
            try:
                said = json.loads(line) if line.startswith("{") else {}
            except ValueError:
                said = {}
            if said.get("live") and said["live"] != self.state:
                self.state, self.problem = str(said["live"]), hide(str(said.get("problem") or ""))
            if isinstance(said.get("parts"), dict):
                self.parts = said["parts"]
            if line:
                self.log(f"live gpu: modal | {hide(line)[:300]}")

    def poll(self):
        return self.program.poll()

    def close(self) -> None:
        """Its input closed is its word to end; it leaves the app, and Modal ends the container."""
        try:
            self.program.stdin.close()
        except OSError:
            pass
        try:
            self.program.wait(20)
        except subprocess.TimeoutExpired:
            self.program.kill()


class ModalCloud:
    def __init__(self, cfg: ModalConfig, log=print, env=None, run=subprocess.run, popen=subprocess.Popen):
        self.cfg, self.log, self.run, self.popen = cfg, log, run, popen
        self.env = dict(os.environ if env is None else env)
        if missing := [n for n in SECRETS[:2] if not self.env.get(n)]:
            raise GpuError(f"{' and '.join(missing)} not set in the private env file", "disabled")
        self.python = self.env.get("LIVE_GPU_MODAL_PYTHON") or sys.executable  # a Python that has the package modal

    def _env(self, **more: str) -> dict[str, str]:
        """Only the token of the environment counts: never a config file of this machine."""
        env = {k: v for k, v in self.env.items() if not k.startswith("MODAL_")}
        return env | {n: self.env[n] for n in SECRETS[:2]} | {"MODAL_CONFIG_PATH": str(Path(self.cfg.key_dir) / "no-config.toml"), "MODAL_LOGLEVEL": "WARNING",
                                                             "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "NO_COLOR": "1"} | more

    def _cli(self, *words: str) -> str:
        try:
            done = self.run([self.python, "-m", "modal", *words], env=self._env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise GpuError(f"modal {' '.join(words[:2])}: {type(e).__name__}", "provider") from None
        if done.returncode:
            last = (done.stderr or done.stdout or "no answer").strip().splitlines()[-1:]
            raise GpuError(f"modal {' '.join(words[:2])} ended with {done.returncode}: {hide(' '.join(last), self.env)[:300]}", "provider")
        return done.stdout

    def _list(self, what: str) -> list[dict]:
        said = self._cli(what, "list", "--json")
        try:
            found = json.loads(said[said.index("["):])
        except ValueError:  # an answer that cannot be read never means "nothing runs"
            raise GpuError(f"modal {what} list gave no list", "provider") from None
        return found

    def lists(self) -> dict:
        """Everything of the account that runs: apps that are not stopped, and containers."""
        apps = [a for a in self._list("app") if str(a.get("state", "")).lower() != "stopped"]
        return {"apps": apps, "containers": self._list("container")}

    def running(self) -> list[str]:
        """What of this server runs: its apps that are not stopped, and their containers."""
        every = self._list("app")
        mine = {a.get("app_id"): str(a.get("state", "")).lower() for a in every if a.get("description", a.get("name")) == self.cfg.modal_app}
        return [i for i, state in mine.items() if state != "stopped"] + [c["container_id"] for c in self._list("container") if c.get("app_id") in mine]

    def stop(self) -> None:
        """The app first: stopping only a container gives its work to a fresh one (seen by the trainer, trainer/gpu/cloud.py)."""
        for ident in self.running():
            self._cli("app" if ident.startswith("ap-") else "container", "stop", "--yes", ident)

    def _settings(self, name: str = "", end_at: float = 0.0) -> dict[str, str]:
        """What live_app.py reads: the same for the images, the models and the container."""
        c = self.cfg
        return self._env(UAV_LIVE_APP=c.modal_app, UAV_LIVE_CARD=c.modal_gpu, UAV_LIVE_CPU=str(c.cpu_cores), UAV_LIVE_MEMORY_GIB=str(c.memory_gib),
                         UAV_LIVE_SECONDS=str(int(c.max_pod_minutes * 60)), UAV_LIVE_START=name, UAV_LIVE_END_AT=str(end_at), UAV_LIVE_FACE=c.face, UAV_LIVE_FAST=c.face_way, UAV_LIVE_WIRE=c.wire, UAV_LIVE_ROUTE=c.route,
                         UAV_LIVE_KEEP="1" if c.keep_compiled else "", UAV_LIVE_PORTRAIT=c.portrait, UAV_LIVE_EAR="base.en" if c.ear == "cpu" else c.ear, UAV_LIVE_LANGUAGES=c.ear_languages)

    def app(self, words: list[str]) -> int:
        """build, fill or portrait of live_app.py. None of them takes a GPU."""
        return self.run([self.python, str(APP_FILE), *words], env=self._settings(), stdin=subprocess.DEVNULL).returncode

    def start(self, name: str, end_at: float) -> Driver:
        if missing := [n for n in SECRETS[2:] if not self.env.get(n)]:
            raise GpuError(f"{' and '.join(missing)} not set in the private env file", "disabled")
        c = self.cfg
        order = {"start": name, "end_at": end_at, "ports": {"face": c.local_port, "speech": c.local_speech_port}}
        try:
            program = self.popen([self.python, str(APP_FILE), "live", json.dumps(order)], env=self._settings(name, end_at), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        except OSError as e:
            raise GpuError(f"the program for Modal did not start: {type(e).__name__}", "provider") from None
        return Driver(program, self.log)


# --------------------------------------------------------------------------------------------------------------
class ModalManager(LivePodManager):
    """`api` is the ModalCloud (tests: a fake). `pod_id` is the name of the start in the ledger; the tunnel of the base class is the Driver."""

    def __init__(self, cfg: ModalConfig, cloud, ledger: ModalLedger, background=None, **kw):
        self.background = background or (lambda f: threading.Thread(target=f, daemon=True).start())
        self._alive = 0.0
        super().__init__(cfg, cloud, ledger, provisioner=object(), **kw)

    # ---- a restart of the server ----
    def _recover(self) -> None:
        """The program that held the container ended with the old server. Nothing is taken over: the reaper stops and settles every open line of the ledger."""
        try:
            self.gen = int(json.loads(self.state_path.read_text()).get("gen") or 0)
        except (OSError, ValueError, AttributeError):
            self.gen = 0
        self.gen = max([self.gen, *(p.get("gen") or 0 for p in self.ledger.pods)])
        if self.ledger.open_ids():
            self.log(f"live gpu: left over from before the restart: {', '.join(self.ledger.open_ids())}; it is stopped and settled before anything starts")
        self._save()
        self._say_alive()

    def _save(self, creating: dict | None = None) -> None:
        """Nothing at Modal is taken over from state.json, so a full disk does not stop the end of a container here either."""
        with contextlib.suppress(OSError):
            super()._save(creating)

    def _say_alive(self) -> None:
        """For the watchdog: this server is there and looks after its container."""
        if self.clock() - self._alive >= 15:
            self._alive = self.clock()
            write_whole(self.dir / "alive", str(self._alive))  # the watchdog must never read half a file

    # ---- caps ----
    def _calls_today(self) -> list[str]:
        try:
            book = json.loads((self.dir / "calls.json").read_text())
        except (OSError, ValueError):
            return []
        if not isinstance(book, dict) or not isinstance(book.get("calls"), list):
            raise GpuError("calls.json is not the list of the calls of today: no video until it is taken away", "limits", "calls a day")
        return book["calls"] if book.get("day") == self._day() else []

    def _check_calls(self, call_id: str = "") -> None:
        calls = self._calls_today()
        if call_id not in calls and len(calls) >= self.cfg.max_calls_per_day:
            raise GpuError(f"call cap: {len(calls)} video calls today", "budget", "calls a day")

    def _day(self) -> str:
        return datetime.fromtimestamp(self.clock(), IST).strftime("%Y-%m-%d")

    def acquire(self, call_id: str, on_status, cancel=None) -> int:
        with self._locked():
            if missing := self.cfg.limits_missing():
                raise GpuError(f"spending limits not configured: {', '.join(missing)}", "limits", "a limit is not set")
            self._check_calls(call_id)
        port = super().acquire(call_id, on_status, cancel)
        with self._locked():  # only a call that got its video counts
            if call_id not in (calls := self._calls_today()):
                write_whole(self.dir / "calls.json", json.dumps({"day": self._day(), "calls": [*calls, call_id]}))
        return port

    def _check_caps(self) -> None:
        if left := self.ledger.open_ids():
            raise GpuError(f"the last container is not proven ended yet ({', '.join(left)})", "provider")
        super()._check_caps()
        today = [p for p in self.ledger.pods if p["start"] >= self.ledger._bounds()[0]][-self.cfg.max_failed_starts:]
        if len(today) >= max(1, self.cfg.max_failed_starts) and all(p.get("failed") for p in today):
            raise GpuError(f"the last {len(today)} starts of today never got ready: look at the log before another one is paid (LIVE_GPU_MAX_FAILED_STARTS)", "budget", "failed starts")

    # ---- lifecycle ----
    def _create(self, cancel: threading.Event | None = None) -> PodState:
        """Called under the lock. Modal's own list is asked first; then the whole cost is written down; then the start."""
        if self.cfg.face not in FACES:
            raise GpuError(f"LIVE_GPU_FACE is not one of: {', '.join(FACES)}", "disabled")
        if there := self.api.running():
            raise GpuError(f"something of this server still runs at Modal and is not in the ledger ({', '.join(there)}): nothing starts. The watchdog ends it", "provider")
        if cancel is not None and cancel.is_set():  # the list takes seconds
            raise GpuError("cancelled before the start", "cancelled")
        self.gen += 1
        now = self.clock()
        name = f"{START}g{self.gen}-{int(now)}"
        self.ledger.reserve(name, self.cfg.price_per_hr, self.cfg.most_seconds(), self.gen)
        self.pod = p = PodState(name, self.gen, name, now, "")
        self._save()
        try:
            p.tunnel = self.api.start(name, now + self.cfg.max_pod_minutes * 60)
        except GpuError:
            self.pod = None
            self._save()
            self.ledger.settle(name, "it did not start", False)  # no program, so no request reached Modal
            raise
        self.log(f"live gpu: started {name} at Modal ({self.cfg.modal_gpu}); its whole possible cost is in the ledger")
        return p

    def usual_s(self) -> float | None:
        """The seconds from the start until all is ready, as measured in the last five starts that got ready (the middle one)."""
        s = sorted([p["ready_s"] for p in self.ledger.pods if p.get("ready_s")][-5:])
        return s[len(s) // 2] if s else None

    def _wait_ready(self, p: PodState, on_status, cancel: threading.Event) -> None:
        said = {"allocating": "Allocating a GPU for the video.", "loading": "Loading the video models on the GPU.", "connecting": "Connecting the video.",
                "compiling": "Preparing the video models on this GPU for the first time. This takes some minutes, only once."}
        until, last, usual = p.created + self.cfg.boot_timeout_s if p.phase != "ready" else self.clock() + 60, None, self.usual_s()
        building = False
        while True:
            if cancel.is_set():
                raise GpuError("cancelled by the caller", "cancelled")
            if self.pod is not p:
                raise GpuError("the container ended while it was starting", "boot")
            d = p.tunnel
            if d.poll() is not None or d.state == "failed":
                why = d.problem or "the program for Modal ended"
                self._end_now(p, f"it did not come up: {why}", failed=True)
                raise GpuError(f"{p.pod_id} did not come up: {why}", "boot")
            if d.state == "starting" and not building and self.clock() - p.created > 60:  # 11 to 15 s in all calls before
                building = True
                self.log(f"live gpu: ALERT {p.pod_id} has no container after 60 s: Modal seems to build the image anew (`python -m uav_backend.modal_gpu build --yes` does it before a call)")
            if self.clock() > until:
                self._end_now(p, f"not ready in time (at Modal: {d.state})", failed=True)
                raise GpuError(f"{p.pod_id} not ready after {self.clock() - p.created:.0f}s (at Modal: {d.state})", "timeout")
            if p.phase != "ready":
                if d.state == "ready" and p.phase != "connecting":
                    until = min(until, self.clock() + 90)  # all is ready there: when the two ports do not answer now, waiting only costs
                p.phase = {"loading": "loading", "compiling": "loading", "ready": "connecting"}.get(d.state, "allocating")
            shown = "connecting" if p.phase == "ready" else p.phase
            text = said["compiling" if d.state == "compiling" else shown]
            if text != last:
                left = until - self.clock() if usual is None or d.state == "compiling" else p.created + usual - self.clock()
                on_status(shown, text, max(0.0, left) if shown != "connecting" else None)
                last = text
            if d.state == "ready" and self.ready_probe(self.cfg.local_port) and self.ready_probe(self.cfg.local_speech_port, speech=True):
                if p.phase != "ready":
                    seconds, parts = round(self.clock() - p.created, 1), dict(getattr(d, "parts", {}))
                    self.ledger.mark(p.pod_id, ready_s=seconds, parts=parts)
                    self.log(f"live gpu: {p.pod_id} ready after {seconds:.0f}s ({', '.join(f'{k} {v}' for k, v in parts.items()) or 'its parts are not known'})")
                p.phase = "ready"
                return
            self.sleep(2.0)

    def _maybe_idle(self, p: PodState, why: str) -> None:
        before = p.idle_since
        super()._maybe_idle(p, why)
        if before is None and p.deadline and (warm := self.cfg.warm_until(self.clock())) > p.deadline:
            p.deadline = warm  # call hours: it waits for the next caller until the window ends (its longest life still counts)
            self.ledger.mark(p.pod_id, deadline=warm)
            self._save()

    def release(self, call_id: str) -> None:
        """LIVE_GPU_IDLE_SECONDS=0: the container is ended in the moment the caller hangs up, also when he leaves while it still starts."""
        super().release(call_id)
        with self._locked():
            p = self.pod
            over = p is not None and not p.calls and p.deadline is not None and self.clock() >= p.deadline
        if over:
            self._end_now(p, f"call {call_id} ended", unless_called=True)

    def report_lost(self, call_id: str) -> None:
        """The video broke in a call: the call goes on as voice, and the container is ended at once, not after the idle time."""
        with self._locked():
            p = self.pod
        if p and call_id in p.calls:
            self._end_now(p, f"the video was lost in call {call_id}")

    def _end_now(self, p: PodState, why: str, unless_called: bool = False, failed: bool = False) -> None:
        """`failed`: it never got ready, which counts for LIVE_GPU_MAX_FAILED_STARTS."""
        with self._locked():
            if self.pod is not p or (unless_called and p.calls):  # a next caller was quicker
                return
            if failed:
                self.ledger.mark(p.pod_id, failed=True)
            self.pod, self.terminating = None, p  # from here on no call reaches it, and a new one waits
            self._save()

        def end() -> None:
            try:
                self._terminate(p, why)
            finally:
                with self._locked():
                    self.terminating = None
                    self._save()
        self.background(end)

    def _terminate(self, p: PodState, why: str) -> bool:
        """The program closes, then Modal's own list decides: only when nothing of this server is in it, the line is settled."""
        self.ledger.mark(p.pod_id, term_requested=self.clock(), reason=why)
        seen = p.tunnel is not None and p.tunnel.poll() is None
        if p.tunnel is not None:
            p.tunnel.close()
        for attempt in range(6):
            try:
                if not self.api.running():
                    self.ledger.settle(p.pod_id, why, seen)
                    d, m = self.ledger.spend_today_month()
                    self.log(f"live gpu: {p.pod_id} ended ({why}); Modal's list shows nothing of this server; spend today/month ${d:.2f}/${m:.2f}")
                    return True
                seen = True
                self.api.stop()
            except GpuError as e:
                self.log(f"live gpu: stop of {p.pod_id}, try {attempt + 1}: {hide(str(e))}")
            self.sleep(min(2.0 * (attempt + 1), 10.0))
        self.log(f"ALERT live gpu: {p.pod_id} is not proven ended at Modal; it may still cost money; it is tried again")
        with open(self.dir / "alerts.log", "a") as fh:
            fh.write(f"{datetime.fromtimestamp(self.clock(), IST).isoformat()} {p.pod_id} not proven ended ({why})\n")
        return False

    def _reap_once(self) -> None:
        self._say_alive()
        p = self.pod
        if p is not None and p.tunnel is not None and (p.tunnel.poll() is not None or p.tunnel.state == "failed"):
            self._end_now(p, f"the container or its connection ended by itself: {p.tunnel.problem or 'no reason given'}", failed=p.phase != "ready")
            return
        if p is not None:
            self._let_it_compile(p)
        super()._reap_once()

    def _let_it_compile(self, p: PodState) -> None:
        """Its caller left while it compiles for the first time: the idle time begins when that is over. Ended before, it would leave no pack, and every
        next caller would pay the same minutes again. Never longer than a start may take. With an idle time of 0 it ends all the same: `try` makes the pack before."""
        with self._locked():
            now, idle = self.clock(), self.cfg.idle_seconds
            if (self.cfg.keep_compiled and p.deadline and not p.calls and p.tunnel is not None and p.tunnel.state == "compiling"
                    and now - p.created < self.cfg.boot_timeout_s and p.deadline - now < max(idle - 15, idle / 2)):
                p.deadline = now + idle
                self.ledger.mark(p.pod_id, deadline=p.deadline)
                self._save()

    def shutdown(self) -> None:
        """Nothing keeps running without this server. The ledger is settled at the next start."""
        self.stopped = True
        if self.pod and self.pod.tunnel is not None:
            self.pod.tunnel.close()


# --------------------------------------------------------------------------------------------------------------
def proof(cloud) -> dict:
    """Modal's own lists, of the whole account."""
    found = cloud.lists()
    return {"at": datetime.now(IST).isoformat(timespec="seconds"), "nothing_runs": not found["apps"] and not found["containers"],
            "apps_running": [f"{a.get('description', a.get('name'))} {a.get('app_id')} {a.get('state')}" for a in found["apps"]],
            "containers": [str(c.get("container_id")) for c in found["containers"]]}


def try_once(m: ModalManager) -> dict:
    """One start without a call, and its end. `m` needs no reaper and ends in the same thread, so that nothing is left when this returns."""
    try:
        m.acquire("try", lambda state, text, eta: print(f"{state}: {text}", flush=True))
    finally:
        if m.pod:
            m._end_now(m.pod, "the try is over")
    line = m.ledger.pods[-1]
    return {k: line.get(k) for k in ("ready_s", "parts", "usd")}


def main(argv: list[str]) -> int:
    if argv not in (["proof"], ["stop"], ["build", "--yes"], ["fill", "--yes"], ["try", "--yes"]) and not (len(argv) == 4 and argv[0] == "portrait" and argv[3] == "--yes"):
        print(__doc__)
        return 2
    try:
        cfg, wrong = ModalConfig.to_end(os.environ.get) if argv in (["stop"], ["proof"]) else (ModalConfig.from_env(os.environ.get), "")
        if wrong:
            print(hide(wrong), file=sys.stderr, flush=True)
        cloud = ModalCloud(cfg)
        if argv[0] in ("build", "fill", "portrait"):
            return cloud.app(argv)
        if argv == ["stop"]:
            cloud.stop()
        if argv[0] == "try":
            try:
                print(json.dumps(try_once(ModalManager(cfg, cloud, ModalLedger(Path(cfg.key_dir) / "ledger.json"), background=lambda f: f(), start_reaper=False))), flush=True)
            except GpuError as e:
                print(f"It did not get ready: {hide(str(e))}", flush=True)
        said = proof(cloud)
    except GpuError as e:
        print(f"No proof: {hide(str(e))}. Nothing was asked for or changed at Modal." if e.code == "disabled" else f"No proof: {hide(str(e))}. Look at Modal's own page.")
        return 2
    print(json.dumps(said, indent=1))
    return 0 if said["nothing_runs"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
