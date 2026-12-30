"""On-demand GPU for the Live Video Call: one dedicated RunPod Pod, created when an admitted live call asks for it and
terminated 60 s after the last live call ended. OFF unless LIVE_GPU=runpod; fails closed when a spending limit is
missing, the kill switch file exists, or a cap would be exceeded.

Pieces (all injectable, so tests run against a fake API and a fake clock):
  RunPodApi       thin REST v2 client (create / get / list / delete pods). The key comes from the environment only.
  SpendLedger     JSON file of every pod this manager created: price, start, deadline, termination request and
                  provider confirmation. Gives spend and starts today / this month (IST calendar).
  LivePodManager  acquire(call) -> local tunnel port (reusing or starting the pod), heartbeat(call), release(call),
                  reaper thread (lease expiry, 60 s idle deadline, lifetime cap, orphan cleanup), status().

Durability: the pod record (owner, pod id, generation, deadlines) is persisted in state.json under a cross-process
file lock, so a backend restart keeps the idle deadline and reconciles a create whose response was lost.
Nothing here ever touches a pod it did not create: terminate only accepts ids recorded in the ledger, and an
ambiguous create is adopted only by its unique generation name.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

try:  # Linux (the VPS container): real cross-process lock. Windows dev runs: in-process lock only.
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

IST = timezone(timedelta(hours=5, minutes=30))
POD_PREFIX = "uav-live-stg-"

# Safe, specific reasons the browser may show (never provider bodies or keys).
REASONS = {
    "disabled": "Live video is switched off on this server right now.",
    "limits": "Live video spending limits are not configured, so no GPU can be started.",
    "budget": "Today's live video budget is used up. Please try again later or use voice.",
    "busy": "Nancy is already in a video call. Please try again in a few minutes, or use voice.",
    "no_stock": "No suitable GPU is free at the provider right now. Please retry in a minute.",
    "timeout": "Nancy's video took too long to start.",
    "boot": "Nancy's video server failed while starting.",
    "provider": "The GPU provider did not respond correctly.",
    "cancelled": "Video start was cancelled.",
    "lost": "Nancy's video connection was lost.",
    "face": "This avatar has no video on this server right now.",
    "media": "Video frames did not reach your browser.",
}


FULL = ("budget", "limits", "disabled")  # a cap or the kill switch, not a fault


class GpuError(RuntimeError):
    """The live GPU cannot be provided right now. `code` selects the safe reason shown to the visitor."""

    def __init__(self, msg: str, code: str = "provider", cap: str = ""):
        super().__init__(msg)
        self.code, self.cap = code, cap  # cap: which limit it was, for the morning report (costs.py)


def is_day(text: str) -> bool:
    """A real day as YYYY-MM-DD. The last day is compared as text, so written in another way (2026-12-9, tomorrow) it would never be over."""
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


# --------------------------------------------------------------------------------------------------------------
@dataclass
class GpuConfig:
    gpu_type: str = "NVIDIA GeForce RTX 4090"
    gpu_count: int = 1                       # FlashTalk-14B needs 8 (H100/H800-class) for real time
    renderer: str = "flashhead"              # flashhead | flashtalk (bundle must contain that renderer)
    cloud: str = "SECURE"                    # SECURE | COMMUNITY
    data_center: str = "EU-RO-1"
    network_volume_id: str = ""              # optional volume mode; default is volume-less bundle mode
    bundle_path: str = ""                    # bundle mode: tgz copied to the pod and set up there (no storage)
    image: str = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204"
    container_disk_gb: int = 30
    min_cuda: str = "12.8"
    price_per_hr: float = 0.0                # USD; must be set (the cap check uses max(this, provider price))
    max_pod_minutes: int = 60                # hard lifetime of one pod
    idle_seconds: float = 60.0               # terminate this long after the last live lease ended
    lease_ttl_s: float = 45.0                # a call that stops heart-beating loses its lease (reconnect window)
    max_sessions: int = 1                    # simultaneous video sessions per pod (measured capacity)
    day_cap_usd: float = 0.0                 # 0 = not configured = fail closed
    month_cap_usd: float = 0.0
    max_starts_per_day: int = 0
    approved_until: str = ""                 # YYYY-MM-DD (IST, inclusive): spending approval expiry; "" = fail closed
    cleanup_margin_min: float = 5.0          # added to the worst case of a new pod in the cap check, and to stopAt
    boot_timeout_s: int = 600                # create -> renderer and speech worker READY
    boot_retry_grace_s: int = 240            # a retry on a pod still loading waits at least this long more...
    boot_extra_max_s: int = 600              # ...but never past created + boot_timeout_s + this (lifetime cap applies)
    remote_port: int = 8790
    local_port: int = 18790
    remote_speech_port: int = 8792
    local_speech_port: int = 18792
    key_dir: str = "/data/live-gpu"          # per-pod keys, known_hosts, ledger, state, lock, kill switch

    @staticmethod
    def from_env(get: Callable[[str, str], str]) -> "GpuConfig":
        c = GpuConfig()
        for f, typ in (("gpu_type", str), ("gpu_count", int), ("renderer", str), ("cloud", str), ("data_center", str), ("network_volume_id", str),
                       ("bundle_path", str), ("image", str), ("container_disk_gb", int), ("min_cuda", str),
                       ("price_per_hr", float), ("max_pod_minutes", int), ("idle_seconds", float),
                       ("lease_ttl_s", float), ("max_sessions", int), ("day_cap_usd", float),
                       ("month_cap_usd", float), ("max_starts_per_day", int), ("approved_until", str), ("cleanup_margin_min", float),
                       ("boot_timeout_s", int), ("boot_retry_grace_s", int), ("boot_extra_max_s", int),
                       ("remote_port", int), ("local_port", int),
                       ("remote_speech_port", int), ("local_speech_port", int), ("key_dir", str)):
            v = get("LIVE_GPU_" + f.upper(), "")
            if v != "":
                setattr(c, f, typ(v))
        return c

    def limits_missing(self) -> list[str]:
        miss = [n for n in ("price_per_hr", "day_cap_usd", "month_cap_usd", "max_starts_per_day")
                if not getattr(self, n) or getattr(self, n) <= 0]
        return miss + ([] if is_day(self.approved_until) else ["approved_until"])


# --------------------------------------------------------------------------------------------------------------
class RunPodApi:
    def __init__(self, api_key: str, base: str = "https://api.runpod.io/v2", timeout: float = 30):
        if not api_key:
            raise GpuError("RUNPOD_API_KEY is not set", "disabled")
        self._key, self.base, self.timeout = api_key, base.rstrip("/"), timeout

    def _req(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=self.timeout) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode(errors="replace")
            if e.code == 404:
                return None
            code = "no_stock" if ("no longer any instances" in detail or "not enough" in detail.lower()) else "provider"
            raise GpuError(f"RunPod {method} {path}: HTTP {e.code} {detail}", code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            err = GpuError(f"RunPod {method} {path}: {e}", "provider")
            err.ambiguous = True  # the request may have reached the provider
            raise err from None

    def create_pod(self, spec: dict) -> dict:
        return self._req("POST", "/pods", spec)

    def get_pod(self, pod_id: str) -> dict | None:
        return self._req("GET", f"/pods/{pod_id}")

    def list_pods(self) -> list[dict]:
        r = self._req("GET", "/pods")
        if isinstance(r, list):
            return r
        if isinstance(r, dict):
            return next((v for v in r.values() if isinstance(v, list)), [])
        return []

    def delete_pod(self, pod_id: str) -> None:
        self._req("DELETE", f"/pods/{pod_id}")


# --------------------------------------------------------------------------------------------------------------
class SpendLedger:
    """Every pod this manager created. Cost = price_per_hr x (end or now - start); an unconfirmed pod counts to now."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self.path, self.clock = path, clock
        self.lock = threading.Lock()
        try:
            self.pods: list[dict] = json.loads(path.read_text()) if path.is_file() else []
            broken = not isinstance(self.pods, list) or not all(isinstance(p, dict) for p in self.pods)
        except ValueError:
            broken = True
        if broken:
            raise ValueError(f"{path.name} cannot be read, so nobody knows what was spent: no GPU starts until it is repaired")

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.pods, indent=1))
        os.replace(tmp, self.path)

    def add(self, pod_id: str, price: float, name: str = "", gen: int = 0) -> None:
        with self.lock:
            self.pods.append({"id": pod_id, "name": name, "gen": gen, "price_per_hr": price, "start": self.clock(),
                              "deadline": None, "term_requested": None, "end": None, "reason": None})
            self._save()

    def mark(self, pod_id: str, **kv) -> None:
        with self.lock:
            for p in self.pods:
                if p["id"] == pod_id and p["end"] is None:
                    p.update(kv)
            self._save()

    def ready(self, pod_id: str, seconds: float) -> None:
        """How long the start took; only the first time counts."""
        with self.lock:
            for p in self.pods:
                if p["id"] == pod_id and p["end"] is None:
                    p.setdefault("ready_s", round(seconds, 1))
            self._save()

    def close(self, pod_id: str, reason: str = "") -> None:
        self.mark(pod_id, end=self.clock(), **({"reason": reason} if reason else {}))

    def owns(self, pod_id: str) -> bool:
        return any(p["id"] == pod_id for p in self.pods)

    def open_ids(self) -> list[str]:
        return [p["id"] for p in self.pods if p["end"] is None]

    def spend(self, since: float) -> float:
        now = self.clock()
        total = 0.0
        for p in self.pods:
            a, b = max(p["start"], since), (p["end"] or now)
            if b > a:
                total += (b - a) / 3600 * p["price_per_hr"]
        return total

    def _bounds(self) -> tuple[float, float]:
        n = datetime.fromtimestamp(self.clock(), IST)
        day0 = n.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        mon0 = n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
        return day0, mon0

    def spend_today_month(self) -> tuple[float, float]:
        d0, m0 = self._bounds()
        return self.spend(d0), self.spend(m0)

    def starts_today(self) -> int:
        d0, _ = self._bounds()
        return sum(1 for p in self.pods if p["start"] >= d0)


# --------------------------------------------------------------------------------------------------------------
@dataclass
class PodState:
    pod_id: str
    gen: int
    name: str
    created: float
    key: str
    ip: str = ""
    ssh_port: int = 0
    phase: str = "allocating"        # allocating | loading | connecting | ready
    setup_started: bool = False
    idle_since: float | None = None
    deadline: float | None = None
    calls: dict = field(default_factory=dict)   # call id -> last heartbeat (not persisted: leases end on restart)
    tunnel: object = None

    def persist(self) -> dict:
        return {k: getattr(self, k) for k in ("pod_id", "gen", "name", "created", "key", "ip", "ssh_port", "phase",
                                             "setup_started", "idle_since", "deadline")}


class LivePodManager:
    def __init__(self, cfg: GpuConfig, api, ledger: SpendLedger, log=print, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, tunnel_factory=None, ready_probe=None,
                 keygen=None, provisioner=None, start_reaper: bool = True, reap_every_s: float = 1.0):
        self.cfg, self.api, self.ledger, self.log = cfg, api, ledger, log
        self.clock, self.sleep = clock, sleep
        self.tunnel_factory = tunnel_factory or self._ssh_tunnel
        self.ready_probe = ready_probe or self._probe_hello
        self.keygen = keygen or self._keygen
        self.provisioner = provisioner or BundleProvisioner(cfg, log)
        self.dir = Path(cfg.key_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.lock = threading.RLock()
        self.pod: PodState | None = None
        self.terminating: PodState | None = None
        self.gen = 0
        self.stopped = False
        self.reap_every_s = reap_every_s
        self._recover()
        self.reaper = threading.Thread(target=self._reap_loop, daemon=True)
        if start_reaper:
            self.reaper.start()

    # ---- cross-process lock + persistence ----
    @contextmanager
    def _locked(self):
        with self.lock:
            if fcntl is None:
                yield
                return
            with open(self.dir / "lock", "a+") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)

    def _save(self, creating: dict | None = None) -> None:
        st = {"gen": self.gen, "pod": self.pod.persist() if self.pod else None, "creating": creating,
              "terminating": self.terminating.pod_id if self.terminating else None, "saved": self.clock()}
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        os.replace(tmp, self.state_path)

    def _recover(self) -> None:
        """Backend (re)start: adopt the persisted pod if the provider still has it, keep its idle deadline, and
        reconcile a create whose response was lost (found by its unique generation name)."""
        if not self.state_path.is_file():
            return
        try:
            st = json.loads(self.state_path.read_text())
        except ValueError:
            self.log("live gpu: state.json unreadable; orphan cleanup will handle open ledger pods")
            return
        self.gen = int(st.get("gen") or 0)
        cr = st.get("creating")
        if cr and not st.get("pod"):
            pod = self._find_by_name(cr["name"])
            if pod:
                self.log(f"live gpu: adopted pod {pod['id']} from a create whose response was lost")
                if not self.ledger.owns(pod["id"]):
                    self.ledger.add(pod["id"], self._price(pod), cr["name"], cr["gen"])
                st["pod"] = PodState(pod["id"], cr["gen"], cr["name"], cr.get("t", self.clock()),
                                     cr.get("key", "")).persist()
        p = st.get("pod")
        if p:
            if self.api.get_pod(p["pod_id"]) is None:
                self.log(f"live gpu: persisted pod {p['pod_id']} is gone at the provider")
                self.ledger.close(p["pod_id"], "gone after restart")
            else:
                ps = PodState(**{k: v for k, v in p.items() if k in PodState.__dataclass_fields__})
                ps.phase = "loading" if ps.setup_started else "allocating"
                now = self.clock()
                if ps.idle_since is None:  # leases do not survive a restart; reconnecting calls re-acquire
                    ps.idle_since, ps.deadline = now, now + self.cfg.idle_seconds
                self.pod = ps
                self.log(f"live gpu: re-adopted pod {ps.pod_id} gen {ps.gen}; deadline in "
                         f"{max(0.0, ps.deadline - now):.0f}s unless a call arrives")
        self._save()

    def _find_by_name(self, name: str) -> dict | None:
        try:
            return next((p for p in self.api.list_pods() if p.get("name") == name), None)
        except GpuError as e:
            self.log(f"live gpu: list pods failed during reconcile: {e}")
            return None

    def _price(self, res: dict) -> float:
        return max(self.cfg.price_per_hr, float(res.get("cost") or res.get("costPerHr") or 0))

    # ---- public ----
    def status(self) -> dict:
        d, m = self.ledger.spend_today_month()
        p = self.pod
        return {"pod": p.pod_id if p else None, "gen": p.gen if p else None, "phase": p.phase if p else None,
                "calls": len(p.calls) if p else 0, "deadline_in_s": round(p.deadline - self.clock(), 1)
                if p and p.deadline else None, "terminating": bool(self.terminating),
                "spend_today_usd": round(d, 3), "spend_month_usd": round(m, 3), "starts_today": self.ledger.starts_today(),
                "day_cap_usd": self.cfg.day_cap_usd, "month_cap_usd": self.cfg.month_cap_usd,
                "max_starts_per_day": self.cfg.max_starts_per_day, "disabled": self._disabled()}

    def _disabled(self) -> bool:
        return (self.dir / "disabled").exists()

    def acquire(self, call_id: str, on_status: Callable[[str, str, float | None], None],
                cancel: threading.Event | None = None) -> int:
        """Block until a ready pod serves this call; returns the local tunnel port. Raises GpuError (with code)."""
        cancel = cancel or threading.Event()
        while True:
            with self._locked():
                if self._disabled():
                    raise GpuError("kill switch file present", "disabled")
                if self.terminating is None:
                    p = self.pod
                    if p is not None and call_id not in p.calls and len(p.calls) >= self.cfg.max_sessions:
                        raise GpuError("pod at session capacity", "busy")
                    if p is not None and call_id not in p.calls:
                        self._check_last_day()  # a container that still waits from yesterday
                    if p is None:
                        if cancel.is_set():
                            raise GpuError("cancelled before the start", "cancelled")
                        self._check_caps()
                        p = self._create(cancel)
                    p.calls[call_id] = self.clock()
                    p.idle_since = p.deadline = None
                    self.ledger.mark(p.pod_id, deadline=None)
                    self._save()
                    break
            on_status("allocating", "Waiting for the previous video server to shut down.", None)
            if cancel.is_set():
                raise GpuError("cancelled while waiting for cleanup", "cancelled")
            self.sleep(1.0)
        cold = p.phase != "ready"
        try:
            self._wait_ready(p, on_status, cancel)
        except GpuError:
            self.release(call_id)  # an abandoned or failed start falls under the normal 60 s idle rule
            raise
        if cold:
            self.ledger.ready(p.pod_id, self.clock() - p.created)
        return self.cfg.local_port

    def refused_now(self) -> str:
        """Why a cap or the kill switch would refuse a video call now (the code of the reason), else "". It changes nothing."""
        return self._refusal()[0]

    def full_by(self) -> str:
        """Which limit that is, else ""."""
        return self._refusal()[1]

    def _refusal(self) -> tuple[str, str]:
        if self._disabled():
            return "disabled", "kill switch"
        for check in (self._check_caps if self.pod is None else self._check_last_day, self._check_calls):
            try:
                check()
            except GpuError as e:
                if e.code in FULL:
                    return e.code, e.cap
        return "", ""

    def heartbeat(self, call_id: str) -> None:
        with self.lock:
            p = self.pod
            if p and call_id in p.calls:
                p.calls[call_id] = self.clock()

    def release(self, call_id: str) -> None:
        with self._locked():
            p = self.pod
            if p and call_id in p.calls:
                p.calls.pop(call_id)
                self._maybe_idle(p, f"call {call_id} ended")

    def report_lost(self, call_id: str) -> None:
        """The call lost its renderer: drop its lease and the pod's readiness (re-checked on the next acquire)."""
        with self._locked():
            p = self.pod
            if p:
                p.phase = "connecting" if p.setup_started else p.phase
                if p.tunnel is not None and getattr(p.tunnel, "poll", lambda: 0)() is None:
                    p.tunnel.terminate()
                p.tunnel = None
                p.calls.pop(call_id, None)
                self._maybe_idle(p, f"renderer lost in call {call_id}")

    def shutdown(self) -> None:
        """Backend stop: the pod is left to its persisted deadline (the restarted backend or the watchdog ends it)."""
        self.stopped = True
        p = self.pod
        if p and p.tunnel is not None and getattr(p.tunnel, "poll", lambda: 0)() is None:
            p.tunnel.terminate()

    # ---- caps ----
    def _check_calls(self) -> None:
        """Only Modal counts the calls of a day."""

    def _check_last_day(self) -> None:
        if datetime.fromtimestamp(self.clock(), IST).strftime("%Y-%m-%d") > self.cfg.approved_until:
            raise GpuError(f"spending approval expired on {self.cfg.approved_until}", "budget", "last day of the approval")

    def _check_caps(self) -> None:
        missing = self.cfg.limits_missing()
        if missing:
            raise GpuError(f"spending limits not configured: {', '.join(missing)}", "limits", "a limit is not set")
        self._check_last_day()
        d, m = self.ledger.spend_today_month()
        worst = self.cfg.price_per_hr * (self.cfg.max_pod_minutes + self.cfg.cleanup_margin_min) / 60
        if d + worst > self.cfg.day_cap_usd:
            raise GpuError(f"daily cap: ${d:.2f} spent + up to ${worst:.2f} > ${self.cfg.day_cap_usd:.2f}", "budget", "dollars a day")
        if m + worst > self.cfg.month_cap_usd:
            raise GpuError(f"monthly cap: ${m:.2f} spent + up to ${worst:.2f} > ${self.cfg.month_cap_usd:.2f}",
                           "budget", "dollars a month")
        if self.ledger.starts_today() >= self.cfg.max_starts_per_day:
            raise GpuError(f"start cap: {self.ledger.starts_today()} pods started today", "budget", "starts a day")

    # ---- lifecycle ----
    def _spec(self, name: str, pubkey: str, gpu_type: str | None = None) -> dict:
        """POST /pods body. stopAt makes RunPod stop the pod after its lifetime even if this backend is gone."""
        c = self.cfg
        stop_at = datetime.fromtimestamp(self.clock() + (c.max_pod_minutes + c.cleanup_margin_min) * 60,
                                         timezone.utc)
        spec = {"name": name, "cloud": c.cloud, "image": c.image,
                "gpu": {"id": gpu_type or c.gpu_type.split(",")[0].strip(), "count": c.gpu_count,
                        "minCudaVersion": c.min_cuda},
                "disk": c.container_disk_gb, "ports": ["22/tcp"],
                "env": {"PUBLIC_KEY": pubkey, "UAV_LIVE": "1",
                        "UAV_SELF_DELETE_AT": str(int(self.clock() + (c.max_pod_minutes + c.cleanup_margin_min) * 60))},
                "stopAt": stop_at.isoformat().replace("+00:00", "Z")}
        if c.data_center:  # "" = any data center with stock (8-GPU SXM pods are scarce per region)
            spec["dataCenterIds"] = [c.data_center]
        if c.network_volume_id:
            spec["mounts"] = {"network": [{"volumeId": c.network_volume_id, "path": "/workspace"}]}
        return spec

    def _create(self, cancel: threading.Event | None = None) -> PodState:
        self.gen += 1
        name = f"{POD_PREFIX}g{self.gen}-{secrets.token_hex(3)}"
        key = str(self.keygen(name))
        creating = {"name": name, "gen": self.gen, "t": self.clock(), "key": key}
        self._save(creating)  # persisted before the request: a lost response is reconciled by name
        pub = Path(key + ".pub").read_text().strip()
        types = [t.strip() for t in self.cfg.gpu_type.split(",") if t.strip()] or [self.cfg.gpu_type]
        try:
            for i, gt in enumerate(types):  # comma list = fallbacks when a type is out of stock
                try:
                    res = self.api.create_pod(self._spec(name, pub, gt))
                    break
                except GpuError as e:
                    if e.code != "no_stock" or i == len(types) - 1:
                        raise
                    self.log(f"live gpu: no {gt} in stock; trying {types[i + 1]}")
        except GpuError as e:
            if not getattr(e, "ambiguous", False):
                self._save()
                raise
            self.log(f"live gpu: create of {name} ambiguous ({e}); reconciling by name")
            res = None
            for _ in range(5):
                res = self._find_by_name(name)
                if res:
                    break
                self.sleep(3.0)
            if not res:
                self._save()
                raise GpuError(f"create of {name} failed and no such pod exists", "provider") from None
        if not res or not res.get("id"):
            self._save()
            raise GpuError(f"RunPod did not create a pod: {str(res)[:200]}", "provider")
        pid = res["id"]
        self.ledger.add(pid, self._price(res), name, self.gen)
        self.pod = PodState(pid, self.gen, name, self.clock(), key)
        self._save()
        self.log(f"live gpu: created pod {pid} {name} ({self.cfg.gpu_type}, {self.cfg.cloud}, "
                 f"${self._price(res)}/h)")
        billed = float(res.get("cost") or res.get("costPerHr") or 0)
        if billed > self.cfg.price_per_hr * 1.03:  # the cap check assumed the configured rate: never run above it
            self._terminate(self.pod, f"price ${billed}/h above the approved ${self.cfg.price_per_hr}/h")
            raise GpuError(f"pod price ${billed}/h is above the approved ${self.cfg.price_per_hr}/h", "budget")
        return self.pod

    def _wait_ready(self, p: PodState, on_status, cancel: threading.Event) -> None:
        if p.phase == "ready":
            t_end = self.clock() + 60
        else:  # a Retry on a pod that is still loading keeps waiting for it instead of failing at once
            base = p.created + self.cfg.boot_timeout_s
            t_end = min(max(base, self.clock() + self.cfg.boot_retry_grace_s), base + self.cfg.boot_extra_max_s)
        last = None
        while True:
            if cancel.is_set():
                raise GpuError("cancelled by the caller", "cancelled")
            if self.pod is not p:
                raise GpuError("pod was terminated while starting", "boot")
            if self.clock() > t_end:
                self._diagnose(p, "timeout")
                raise GpuError(f"pod {p.pod_id} not ready after {self.clock() - p.created:.0f}s (phase {p.phase})",
                               "timeout")
            if p.phase != last:
                msg = {"allocating": "Allocating a GPU for Nancy's video.",
                       "loading": "Loading Nancy's video models on the GPU.",
                       "connecting": "Connecting Nancy's video.",
                       "ready": "Connecting Nancy's video."}[p.phase]
                on_status(p.phase if p.phase != "ready" else "connecting", msg,
                          max(0.0, t_end - self.clock()) if p.phase in ("allocating", "loading") else None)
                last = p.phase
            if p.phase == "allocating":
                info = self.api.get_pod(p.pod_id)
                if info is None:
                    raise GpuError(f"pod {p.pod_id} disappeared while starting", "boot")
                st = str(info.get("status") or info.get("desiredStatus") or "")
                if st in ("ERROR", "TERMINATED", "EXITED"):
                    raise GpuError(f"pod {p.pod_id} is {st} while starting", "boot")
                ip, port = _ssh_endpoint(info)
                if ip and port:
                    p.ip, p.ssh_port = ip, port
                    p.phase = "loading"
                    with self._locked():
                        self._save()
            elif p.phase == "loading":
                s = self.provisioner.step(p)  # uploads + starts setup once, then reports progress
                if not p.setup_started and s != "waiting":
                    p.setup_started = True
                    with self._locked():
                        self._save()
                if s == "failed":
                    self._diagnose(p, "setup failed")
                    raise GpuError(f"pod {p.pod_id} setup failed", "boot")
                if s == "ready":
                    p.phase = "connecting"
            elif p.phase in ("connecting", "ready"):
                tun = p.tunnel
                if tun is None or tun.poll() is not None:
                    p.tunnel = self.tunnel_factory(p)
                elif self.ready_probe(self.cfg.local_port) and self.ready_probe(self.cfg.local_speech_port,
                                                                               speech=True):
                    if p.phase != "ready":
                        self.log(f"live gpu: pod {p.pod_id} ready after {self.clock() - p.created:.0f}s")
                    p.phase = "ready"
                    return
            self.sleep(2.0)

    def _diagnose(self, p: PodState, why: str) -> None:
        """Keep the pod's setup log on the VPS before the pod is deleted (it is lost with the pod otherwise)."""
        fn = getattr(self.provisioner, "diagnose", None)
        if fn is None or not p.ip:
            return
        try:
            text = fn(p) or ""
        except Exception as e:  # noqa: BLE001 - diagnosis must never break the start path
            text = f"(could not read the setup log: {type(e).__name__})"
        try:
            (self.dir / f"setup-{p.pod_id}.log").write_text(f"{why}\n{text}", encoding="utf-8")
        except OSError:
            pass
        for line in text.splitlines()[-12:]:
            self.log(f"live gpu: {p.pod_id} setup log | {line[:200]}")

    def _maybe_idle(self, p: PodState, why: str) -> None:
        if not p.calls and p.idle_since is None:
            now = self.clock()
            p.idle_since, p.deadline = now, now + self.cfg.idle_seconds
            self.ledger.mark(p.pod_id, deadline=p.deadline)
            self._save()
            self.log(f"live gpu: pod {p.pod_id} idle ({why}); termination at +{self.cfg.idle_seconds:g}s "
                     f"unless a call is admitted")

    def _terminate(self, p: PodState, why: str) -> bool:
        """Request termination of this (already fenced) pod and confirm it at the provider."""
        if p.tunnel is not None and getattr(p.tunnel, "poll", lambda: 0)() is None:
            p.tunnel.terminate()
        if not self.ledger.owns(p.pod_id):
            self.log(f"live gpu: refusing to terminate {p.pod_id}: not in the ledger")
            return True
        self.ledger.mark(p.pod_id, term_requested=self.clock(), reason=why)
        for attempt in range(6):
            try:
                self.api.delete_pod(p.pod_id)
                if self.api.get_pod(p.pod_id) is None:
                    self.ledger.close(p.pod_id, why)
                    d, m = self.ledger.spend_today_month()
                    self.log(f"live gpu: terminated pod {p.pod_id} ({why}); confirmed gone; "
                             f"spend today/month ${d:.2f}/${m:.2f}")
                    return True
            except GpuError as e:
                self.log(f"live gpu: terminate {p.pod_id} attempt {attempt + 1} failed: {e}")
            self.sleep(min(2.0 * (attempt + 1), 10.0))
        self.log(f"ALERT live gpu: pod {p.pod_id} not confirmed gone; still billing; will retry")
        with open(self.dir / "alerts.log", "a") as fh:
            fh.write(f"{datetime.now(IST).isoformat()} pod {p.pod_id} not confirmed gone ({why})\n")
        return False

    def _reap_once(self) -> None:
        now = self.clock()
        victim, why = None, ""
        with self._locked():
            p = self.pod
            if p is not None:
                for cid, seen in list(p.calls.items()):
                    if now - seen > self.cfg.lease_ttl_s:
                        p.calls.pop(cid)
                        self.log(f"live gpu: lease of call {cid} expired (no heartbeat {now - seen:.0f}s)")
                self._maybe_idle(p, "leases expired") if not p.calls else None
                if now - p.created > self.cfg.max_pod_minutes * 60:
                    victim, why = p, f"lifetime cap {self.cfg.max_pod_minutes} min"
                elif not p.calls and self._disabled():
                    victim, why = p, "kill switch"  # no next caller is let in, so it waits for nobody
                elif not p.calls and p.deadline is not None and now >= p.deadline:
                    victim, why = p, f"idle {self.cfg.idle_seconds:g}s"
                if victim:  # fence: no new admission can reach this pod from here on
                    self.pod, self.terminating = None, victim
                    self._save()
        if victim:
            ok = self._terminate(victim, why)
            with self._locked():
                self.terminating = None
                self._save()
            if not ok:
                return
        for pid in self.ledger.open_ids():  # recorded as open but no longer tracked: confirm and close out
            if (self.pod is None or pid != self.pod.pod_id) and (self.terminating is None
                                                                  or pid != self.terminating.pod_id):
                self._terminate(PodState(pid, 0, "", 0, ""), "orphan from an earlier run")

    def _reap_loop(self) -> None:
        while not self.stopped:
            try:
                self._reap_once()
            except Exception as e:  # noqa: BLE001  keep the reaper alive
                self.log(f"live gpu: reaper error: {e}")
            self.sleep(self.reap_every_s)

    # ---- defaults (real mode) ----
    def _keygen(self, name: str) -> Path:
        k = self.dir / f"id_{name}"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(k)], check=True)
        return k

    def _ssh_tunnel(self, p: PodState):
        return subprocess.Popen(
            ["ssh", "-N", *_ssh_opts(self.dir, p), "-o", "ExitOnForwardFailure=yes",
             "-L", f"127.0.0.1:{self.cfg.local_port}:127.0.0.1:{self.cfg.remote_port}",
             "-L", f"127.0.0.1:{self.cfg.local_speech_port}:127.0.0.1:{self.cfg.remote_speech_port}",
             "-p", str(p.ssh_port), f"root@{p.ip}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @staticmethod
    def _probe_hello(port: int, speech: bool = False) -> bool:
        """True when the speech worker answers a ping, or the streaming server accepts a connection and sends its
        hello header (the server tolerates a client that disconnects right after)."""
        if speech:
            from .remote_speech import probe
            return probe(port)
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
                s.settimeout(3)
                head = s.recv(5)
                return len(head) == 5 and head[4:5] in (b"M", b"F")
        except OSError:
            return False


def _ssh_endpoint(info: dict) -> tuple[str, int]:
    """Public IP and port mapped to 22 (REST: publicIp + portMappings; MCP-style: ssh.direct)."""
    direct = ((info.get("ssh") or {}).get("direct") or {})
    if direct.get("host") and direct.get("port"):
        return direct["host"], int(direct["port"])
    ip, pm = info.get("publicIp"), info.get("portMappings") or {}
    port = pm.get("22") or pm.get(22)
    return (ip, int(port)) if ip and port else ("", 0)


def _ssh_opts(d: Path, p: PodState) -> list[str]:
    return ["-i", p.key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={d / ('known_hosts_' + p.pod_id)}", "-o", "ServerAliveInterval=10",
            "-o", "ConnectTimeout=10"]


class BundleProvisioner:
    """Bundle mode: copy the bundle to the fresh pod over SSH, start its setup (setup_eval.sh: pinned weights,
    speech models, both servers) plus the in-pod self-delete guard, then poll the setup log."""

    def __init__(self, cfg: GpuConfig, log=print):
        self.cfg, self.log = cfg, log
        self._stamps: dict[str, str] = {}

    def _ssh(self, p: PodState, cmd: str, timeout: float = 60) -> subprocess.CompletedProcess:
        return subprocess.run(["ssh", *_ssh_opts(Path(self.cfg.key_dir), p), "-p", str(p.ssh_port), f"root@{p.ip}",
                               cmd], capture_output=True, text=True, timeout=timeout)

    def _setup_env(self) -> str:
        """Renderer selection for setup_eval.sh/boot.sh (SSH sessions do not see the pod-spec env)."""
        r = self.cfg.renderer if self.cfg.renderer in ("flashhead", "flashtalk") else "flashhead"
        return f"UAV_RENDERER={r} UAV_GPUS={max(1, int(self.cfg.gpu_count))}"

    def step(self, p: PodState) -> str:
        """waiting (ssh not up yet) | running | ready | failed"""
        try:
            if not p.setup_started:
                if self._ssh(p, "true", 20).returncode != 0:
                    return "waiting"
                r = subprocess.run(["scp", "-q", *_ssh_opts(Path(self.cfg.key_dir), p), "-P", str(p.ssh_port),
                                    self.cfg.bundle_path, f"root@{p.ip}:/root/mt_bundle.tgz"],
                                   capture_output=True, text=True, timeout=300)
                if r.returncode != 0:
                    self.log(f"live gpu: bundle upload to {p.pod_id} failed: {r.stderr[-200:]}")
                    return "waiting"
                r = self._ssh(p, GUARD + "cd /root && tar -xzf mt_bundle.tgz && cd uav-mt && "
                              "sed -i 's/\\r$//' *.sh && (" + self._setup_env() + " nohup bash setup_eval.sh > logs_setup_eval.log 2>&1 "
                              "< /dev/null &) && echo STARTED", 120)
                if "STARTED" not in r.stdout:
                    self.log(f"live gpu: setup start on {p.pod_id} failed: {r.stderr[-200:]}")
                    return "failed"
                return "running"
            r = self._ssh(p, "L=/root/uav-mt/logs_setup_eval.log; grep -oE 'EVAL_READY|_FAIL|MISMATCH' $L | tail -1; "
                             "echo '#'; grep '^== ' $L | tail -1", 30)
            out, _, stamp = r.stdout.partition("#")
            out, stamp = out.strip(), stamp.strip()
            if stamp and stamp != self._stamps.get(p.pod_id):  # setup progress in the web log ("== 212s fh_env_ok")
                self._stamps[p.pod_id] = stamp
                self.log(f"live gpu: {p.pod_id} setup {stamp.lstrip('= ')}")
            return "ready" if out == "EVAL_READY" else "failed" if out else "running"
        except subprocess.TimeoutExpired:
            return "waiting" if not p.setup_started else "running"

    def diagnose(self, p: PodState) -> str:
        """Last lines of the setup log and of each step's log (no secrets are written to these logs)."""
        r = self._ssh(p, "cd /root/uav-mt 2>/dev/null && { tail -n 15 logs_setup_eval.log; for f in logs/*.log; do "
                         "echo \"-- $f\"; tail -n 4 \"$f\"; done; df -h /root | tail -1; } 2>&1 | cut -c1-200", 30)
        return r.stdout


# In-pod backstop: the pod deletes itself at UAV_SELF_DELETE_AT (lifetime + margin) with its own pod-scoped key,
# independent of this backend, the VPS and RunPod's stopAt (which only stops).
GUARD = ("cat > /root/guard.sh <<'EOF'\n#!/bin/sh\nwhile [ $(date +%s) -lt ${UAV_SELF_DELETE_AT:-0} ]; do sleep 10; done\n"
         "for i in $(seq 1 60); do curl -s -o /dev/null -X DELETE -H \"Authorization: Bearer $RUNPOD_API_KEY\" "
         "https://api.runpod.io/v2/pods/$RUNPOD_POD_ID; sleep 20; done\nEOF\n"
         "U=$(tr '\\0' '\\n' < /proc/1/environ | grep ^UAV_SELF_DELETE_AT=); export $U; "
         "(nohup sh /root/guard.sh > /root/guard.log 2>&1 < /dev/null &); ")
