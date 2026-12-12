"""On-demand GPU for the Live Video Call: one RunPod Pod, created when a live call asks for it and terminated when
it has been idle for a while. OFF unless LIVE_GPU=runpod is set, and every start is checked against hard spending caps.

Pieces (all injectable, so tests run against a fake API and a fake clock):
  RunPodApi      thin REST v2 client (create / get / delete pods). The key comes from the environment only.
  SpendLedger    JSON file of every pod this manager created: price, start, end. Gives spend today / this month
                 (IST calendar) and the ids the watchdog may terminate.
  LivePodManager acquire(call) -> endpoint (starting a pod if needed, waiting for READY, opening the SSH tunnel),
                 release(call) -> idle timer, reaper thread (idle + lifetime caps), shutdown().

Nothing here ever touches a pod it did not create: terminate() only accepts ids recorded in the ledger.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

IST = timezone(timedelta(hours=5, minutes=30))
POD_PREFIX = "uav-live-"


class GpuError(RuntimeError):
    """The live GPU cannot be provided right now (caps, capacity, API or boot failure). The call stays voice."""


# --------------------------------------------------------------------------------------------------------------
@dataclass
class GpuConfig:
    gpu_type: str = "NVIDIA GeForce RTX 4090"
    cloud: str = "SECURE"                    # SECURE | COMMUNITY
    data_center: str = "EU-RO-1"             # must hold the network volume
    network_volume_id: str = ""              # volume with /workspace/uav-mt (code, venv, weights, avatar, idle cache)
    image: str = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204"
    container_disk_gb: int = 20
    min_cuda: str = "12.8"
    price_per_hr: float = 0.89               # USD; the cap check uses this, never a lower live price
    max_pod_minutes: int = 60                # hard lifetime of one pod
    idle_minutes: float = 2.0                # terminate this long after the last live call ended
    day_cap_usd: float = 3.0
    month_cap_usd: float = 30.0
    boot_timeout_s: int = 420                # create -> server READY
    remote_port: int = 8790                  # MuseTalk streaming server on the pod
    local_port: int = 18790
    remote_speech_port: int = 8792           # GPU Whisper + Kokoro worker on the pod
    local_speech_port: int = 18792
    key_dir: str = "/data/live-gpu"          # per-pod ssh keys + known_hosts + ledger (private volume)

    @staticmethod
    def from_env(get: Callable[[str, str], str]) -> "GpuConfig":
        c = GpuConfig()
        for f, typ in (("gpu_type", str), ("cloud", str), ("data_center", str), ("network_volume_id", str),
                       ("image", str), ("container_disk_gb", int), ("min_cuda", str), ("price_per_hr", float),
                       ("max_pod_minutes", int), ("idle_minutes", float), ("day_cap_usd", float),
                       ("month_cap_usd", float), ("boot_timeout_s", int), ("remote_port", int), ("local_port", int),
                       ("remote_speech_port", int), ("local_speech_port", int),
                       ("key_dir", str)):
            v = get("LIVE_GPU_" + f.upper(), "")
            if v != "":
                setattr(c, f, typ(v))
        return c


# --------------------------------------------------------------------------------------------------------------
class RunPodApi:
    def __init__(self, api_key: str, base: str = "https://api.runpod.io/v2", timeout: float = 30):
        if not api_key:
            raise GpuError("RUNPOD_API_KEY is not set")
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
            raise GpuError(f"RunPod API {method} {path}: HTTP {e.code} {detail}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GpuError(f"RunPod API {method} {path}: {e}") from None

    def create_pod(self, spec: dict) -> dict:
        return self._req("POST", "/pods", spec)

    def get_pod(self, pod_id: str) -> dict | None:
        return self._req("GET", f"/pods/{pod_id}")

    def delete_pod(self, pod_id: str) -> None:
        self._req("DELETE", f"/pods/{pod_id}")


# --------------------------------------------------------------------------------------------------------------
class SpendLedger:
    """Every pod this manager created. Cost = price_per_hr x (end or now - start); a running pod counts to now."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self.path, self.clock = path, clock
        self.lock = threading.Lock()
        self.pods: list[dict] = json.loads(path.read_text()) if path.is_file() else []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.pods, indent=1))
        os.replace(tmp, self.path)

    def add(self, pod_id: str, price: float) -> None:
        with self.lock:
            self.pods.append({"id": pod_id, "price_per_hr": price, "start": self.clock(), "end": None})
            self._save()

    def close(self, pod_id: str) -> None:
        with self.lock:
            for p in self.pods:
                if p["id"] == pod_id and p["end"] is None:
                    p["end"] = self.clock()
            self._save()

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

    def spend_today_month(self) -> tuple[float, float]:
        n = datetime.fromtimestamp(self.clock(), IST)
        day0 = n.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        mon0 = n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
        return self.spend(day0), self.spend(mon0)


# --------------------------------------------------------------------------------------------------------------
@dataclass
class PodState:
    pod_id: str
    created: float
    key: Path
    ip: str = ""
    ssh_port: int = 0
    ready: bool = False
    tunnel: subprocess.Popen | None = None
    calls: set = field(default_factory=set)
    idle_since: float | None = None


class LivePodManager:
    def __init__(self, cfg: GpuConfig, api, ledger: SpendLedger, log=print, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, tunnel_factory=None, ready_probe=None,
                 keygen=None, start_reaper: bool = True):
        self.cfg, self.api, self.ledger, self.log = cfg, api, ledger, log
        self.clock, self.sleep = clock, sleep
        self.tunnel_factory = tunnel_factory or self._ssh_tunnel
        self.ready_probe = ready_probe or self._probe_hello
        self.keygen = keygen or self._keygen
        self.lock = threading.RLock()
        self.pod: PodState | None = None
        self.starting = threading.Event()
        self.stopped = False
        self.reaper = threading.Thread(target=self._reap_loop, daemon=True)
        if start_reaper:
            self.reaper.start()

    # ---- public ----
    def status(self) -> dict:
        d, m = self.ledger.spend_today_month()
        p = self.pod
        return {"pod": p.pod_id if p else None, "ready": bool(p and p.ready), "calls": len(p.calls) if p else 0,
                "spend_today_usd": round(d, 3), "spend_month_usd": round(m, 3),
                "day_cap_usd": self.cfg.day_cap_usd, "month_cap_usd": self.cfg.month_cap_usd}

    def acquire(self, call_id: str, on_status: Callable[[str, str, float | None], None]) -> int:
        """Block until a ready pod serves this call; returns the local tunnel port. Raises GpuError."""
        with self.lock:
            p = self.pod
            if p and p.ready and p.tunnel and p.tunnel.poll() is None:
                p.calls.add(call_id)
                p.idle_since = None
                on_status("ready", "Nancy's video is ready.", None)
                return self.cfg.local_port
            if p is None:
                self._check_caps()
                p = self._create()
            p.calls.add(call_id)
            p.idle_since = None
        try:
            self._wait_ready(p, on_status)
        except GpuError:
            with self.lock:
                p.calls.discard(call_id)
            self._terminate(p, "boot failed")
            raise
        on_status("ready", "Nancy's video is ready.", None)
        return self.cfg.local_port

    def release(self, call_id: str) -> None:
        with self.lock:
            p = self.pod
            if p and call_id in p.calls:
                p.calls.discard(call_id)
                if not p.calls:
                    p.idle_since = self.clock()
                    self.log(f"live gpu: pod {p.pod_id} idle; terminating in {self.cfg.idle_minutes:g} min unless reused")

    def report_lost(self, call_id: str) -> None:
        """The call lost its renderer connection: drop the pod (it is restarted on the next live call)."""
        p = self.pod
        if p:
            self._terminate(p, f"renderer lost during call {call_id}")

    def shutdown(self) -> None:
        self.stopped = True
        if self.pod:
            self._terminate(self.pod, "backend shutdown")

    # ---- caps ----
    def _check_caps(self) -> None:
        d, m = self.ledger.spend_today_month()
        worst = self.cfg.price_per_hr * self.cfg.max_pod_minutes / 60  # a new pod may run to its lifetime cap
        if d + worst > self.cfg.day_cap_usd:
            raise GpuError(f"daily GPU cap: spent ${d:.2f} today, a new pod may add up to ${worst:.2f}, "
                           f"cap ${self.cfg.day_cap_usd:.2f}")
        if m + worst > self.cfg.month_cap_usd:
            raise GpuError(f"monthly GPU cap: spent ${m:.2f}, a new pod may add up to ${worst:.2f}, "
                           f"cap ${self.cfg.month_cap_usd:.2f}")

    # ---- lifecycle ----
    def _spec(self, pubkey: str) -> dict:
        """REST v2 POST /v2/pods body. stopAt makes RunPod itself stop the pod at the lifetime cap, even if this
        backend is gone; the reaper/watchdog then terminates it."""
        c = self.cfg
        stop_at = datetime.fromtimestamp(self.clock() + c.max_pod_minutes * 60 + 120, timezone.utc)
        spec = {"name": f"{POD_PREFIX}{int(self.clock())}", "cloud": c.cloud, "image": c.image,
                "gpu": {"id": c.gpu_type, "count": 1, "minCudaVersion": c.min_cuda},
                "disk": c.container_disk_gb, "ports": ["22/tcp"],
                "env": {"PUBLIC_KEY": pubkey, "UAV_LIVE": "1"},
                "args": "bash -c '/start.sh & bash /workspace/uav-mt/boot.sh; sleep infinity'",
                "stopAt": stop_at.isoformat().replace("+00:00", "Z")}
        if c.network_volume_id:
            spec["mounts"] = {"network": [{"volumeId": c.network_volume_id, "path": "/workspace"}]}
            spec["dataCenterIds"] = [c.data_center]
        return spec

    def _create(self) -> PodState:
        key = self.keygen()
        res = self.api.create_pod(self._spec(Path(str(key) + ".pub").read_text().strip()))
        if not res or not res.get("id"):
            raise GpuError(f"RunPod did not create a pod: {res}")
        pid = res["id"]
        self.ledger.add(pid, max(self.cfg.price_per_hr, float(res.get("cost") or 0)))
        self.pod = PodState(pid, self.clock(), key)
        self.log(f"live gpu: created pod {pid} ({self.cfg.gpu_type}, {self.cfg.cloud}, ${self.cfg.price_per_hr}/h)")
        return self.pod

    def _wait_ready(self, p: PodState, on_status) -> None:
        t_end = p.created + self.cfg.boot_timeout_s
        on_status("starting", "Starting Nancy's video. You can already talk; she answers by voice until then.",
                  max(0.0, t_end - self.clock()) / 3)
        while not p.ready:
            if self.clock() > t_end:
                raise GpuError(f"pod {p.pod_id} not ready after {self.cfg.boot_timeout_s}s")
            if self.pod is not p:
                raise GpuError("pod was terminated while starting")
            if not p.ip:
                info = self.api.get_pod(p.pod_id)
                if info is None:
                    raise GpuError(f"pod {p.pod_id} disappeared while starting")
                if info.get("status") in ("ERROR", "TERMINATED", "EXITED"):
                    raise GpuError(f"pod {p.pod_id} is {info.get('status')} while starting")
                direct = ((info.get("ssh") or {}).get("direct") or {})
                ip, port = direct.get("host"), direct.get("port")
                if ip and port:
                    p.ip, p.ssh_port = ip, int(port)
                    on_status("warming", "Warming up Nancy's video.", None)
            elif p.tunnel is None or p.tunnel.poll() is not None:
                p.tunnel = self.tunnel_factory(p)
            elif self.ready_probe(self.cfg.local_port) and self.ready_probe(self.cfg.local_speech_port, speech=True):
                p.ready = True
                self.log(f"live gpu: pod {p.pod_id} ready after {self.clock() - p.created:.0f}s")
                break
            self.sleep(2.0)

    def _terminate(self, p: PodState, why: str) -> None:
        with self.lock:
            if self.pod is p:
                self.pod = None
        if p.tunnel and p.tunnel.poll() is None:
            p.tunnel.terminate()
        if not self.ledger.owns(p.pod_id):  # never touch a pod this manager did not create
            self.log(f"live gpu: refusing to terminate {p.pod_id}: not in the ledger")
            return
        for attempt in range(5):
            try:
                self.api.delete_pod(p.pod_id)
                if self.api.get_pod(p.pod_id) is None:
                    break
            except GpuError as e:
                self.log(f"live gpu: terminate {p.pod_id} attempt {attempt + 1} failed: {e}")
            self.sleep(3.0)
        self.ledger.close(p.pod_id)
        self.log(f"live gpu: terminated pod {p.pod_id} ({why}); spend today/month "
                 f"${self.ledger.spend_today_month()[0]:.2f}/${self.ledger.spend_today_month()[1]:.2f}")

    def _reap_once(self) -> None:
        p = self.pod
        now = self.clock()
        if p is not None:
            if now - p.created > self.cfg.max_pod_minutes * 60:
                self._terminate(p, f"lifetime cap {self.cfg.max_pod_minutes} min")
            elif p.idle_since is not None and now - p.idle_since > self.cfg.idle_minutes * 60:
                self._terminate(p, f"idle {self.cfg.idle_minutes:g} min")
        # pods recorded as open but no longer tracked (e.g. after a backend restart): close them out
        for pid in self.ledger.open_ids():
            if self.pod is None or pid != self.pod.pod_id:
                self._terminate(PodState(pid, 0, Path("")), "orphan from an earlier backend run")

    def _reap_loop(self) -> None:
        while not self.stopped:
            try:
                self._reap_once()
            except Exception as e:  # noqa: BLE001  keep the reaper alive
                self.log(f"live gpu: reaper error: {e}")
            self.sleep(10.0)

    # ---- defaults (real mode) ----
    def _keygen(self) -> Path:
        d = Path(self.cfg.key_dir)
        d.mkdir(parents=True, exist_ok=True)
        k = d / f"id_live_{int(self.clock())}"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "uav-live-pod", "-f", str(k)], check=True)
        return k

    def _ssh_tunnel(self, p: PodState) -> subprocess.Popen:
        kh = Path(self.cfg.key_dir) / f"known_hosts_{p.pod_id}"
        return subprocess.Popen(
            ["ssh", "-N", "-i", str(p.key), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
             "-o", f"UserKnownHostsFile={kh}", "-o", "ServerAliveInterval=10", "-o", "ExitOnForwardFailure=yes",
             "-o", "ConnectTimeout=10", "-L", f"127.0.0.1:{self.cfg.local_port}:127.0.0.1:{self.cfg.remote_port}",
             "-L", f"127.0.0.1:{self.cfg.local_speech_port}:127.0.0.1:{self.cfg.remote_speech_port}",
             "-p", str(p.ssh_port), f"root@{p.ip}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @staticmethod
    def _probe_hello(port: int, speech: bool = False) -> bool:
        """True when the streaming server (hello event) or the speech worker (ping) answers through the tunnel."""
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
