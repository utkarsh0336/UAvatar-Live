"""Offline checks for the on-demand live GPU manager (fake RunPod API, fake clock, no network, no spend):
`python -m tests.test_gpu_manager` from backend/."""
from __future__ import annotations

import tempfile
import threading
from pathlib import Path

from uav_backend.gpu_manager import GpuConfig, GpuError, LivePodManager, SpendLedger

passed = 0


def check(cond: bool, label: str) -> None:
    global passed
    if not cond:
        raise AssertionError(label)
    passed += 1
    print(f"  ok  {label}")


class Clock:
    def __init__(self, t: float = 1_797_000_000.0):
        self.t = t
        self.lock = threading.Lock()

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:  # simulated time: sleeping advances the clock
        with self.lock:
            self.t += s


class FakeApi:
    def __init__(self, clock: Clock, boot_s: float = 40, fail_create: str | None = None):
        self.clock, self.boot_s, self.fail_create = clock, boot_s, fail_create
        self.pods: dict[str, dict] = {}
        self.created: list[dict] = []
        self.deleted: list[str] = []

    def create_pod(self, spec):
        if self.fail_create:
            raise GpuError(self.fail_create)
        pid = f"pod{len(self.created) + 1}"
        self.created.append(spec)
        self.pods[pid] = {"id": pid, "t0": self.clock(), "status": "RUNNING", "cost": 0.89}
        return {"id": pid, "cost": 0.89}

    def get_pod(self, pid):
        p = self.pods.get(pid)
        if p is None:
            return None
        if self.clock() - p["t0"] >= self.boot_s:
            return {**p, "ssh": {"direct": {"host": "203.0.113.7", "port": 40022}}}
        return dict(p)

    def delete_pod(self, pid):
        self.deleted.append(pid)
        self.pods.pop(pid, None)


class FakeTunnel:
    def __init__(self):
        self.alive = True

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.alive = False


def make(tmp: Path, clock: Clock, api: FakeApi, **cfg) -> LivePodManager:
    c = GpuConfig(key_dir=str(tmp), **cfg)
    key = tmp / "id_test"
    key.write_text("k")
    Path(str(key) + ".pub").write_text("ssh-ed25519 AAAATEST uav-live-pod")
    m = LivePodManager(c, api, SpendLedger(tmp / "ledger.json", clock), log=lambda *a: None, clock=clock,
                       sleep=clock.sleep, tunnel_factory=lambda p: FakeTunnel(),
                       ready_probe=lambda port, speech=False: True, keygen=lambda: key, start_reaper=False)
    return m


def test_start_reuse_idle(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api)
    states = []
    port = m.acquire("call1", lambda s, msg, eta: states.append(s))
    check(port == m.cfg.local_port, "acquire returns the local tunnel port")
    check(states[0] == "starting" and states[-1] == "ready", f"status starting -> ready ({states})")
    spec = api.created[0]
    check(spec["gpu"]["id"] == "NVIDIA GeForce RTX 4090" and spec["cloud"] == "SECURE", "pod spec: RTX 4090, Secure")
    check(spec["ports"] == ["22/tcp"] and "stopAt" in spec, "only SSH exposed; RunPod stopAt set as a backstop")
    check(spec["env"]["PUBLIC_KEY"].startswith("ssh-ed25519"), "per-pod public key passed to the pod")
    check(spec["gpu"]["minCudaVersion"] == "12.8", "CUDA floor pinned")
    m.acquire("call2", lambda *a: None)
    check(len(api.created) == 1, "a second call reuses the ready pod")
    m.release("call1")
    m.release("call2")
    clock.sleep(60)
    m._reap_once()
    check(api.deleted == [], "pod kept during the idle grace period (1 of 2 min)")
    m.acquire("call3", lambda *a: None)
    clock.sleep(10 * 60)
    m._reap_once()
    check(api.deleted == [], "pod in use is never idle-terminated")
    m.release("call3")
    clock.sleep(121)
    m._reap_once()
    check(api.deleted == ["pod1"], "idle pod terminated after 2 min")
    check(m.ledger.open_ids() == [], "ledger closes the pod")
    day, month = m.ledger.spend_today_month()
    check(0.2 < day < 0.25, f"spend counted from start to terminate (${day:.3f})")


def test_caps(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api, day_cap_usd=0.5, max_pod_minutes=60, price_per_hr=0.89)
    try:
        m.acquire("c", lambda *a: None)
        check(False, "day cap refuses a pod whose worst case exceeds it")
    except GpuError as e:
        check("daily GPU cap" in str(e) and not api.created, "day cap refuses before any pod is created")
    m2 = make(tmp, clock, api, day_cap_usd=5, month_cap_usd=0.8, max_pod_minutes=60)
    try:
        m2.acquire("c", lambda *a: None)
        check(False, "month cap")
    except GpuError as e:
        check("monthly GPU cap" in str(e), "month cap refuses too")


def test_lifetime_and_boot_failure(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api, max_pod_minutes=30)
    m.acquire("c", lambda *a: None)
    clock.sleep(31 * 60)
    m._reap_once()
    check(api.deleted == ["pod1"], "pod terminated at its lifetime cap even while a call holds it")

    clock2 = Clock()
    api2 = FakeApi(clock2, boot_s=10_000)
    m2 = make(Path(tempfile.mkdtemp()), clock2, api2, boot_timeout_s=300)
    try:
        m2.acquire("c", lambda *a: None)
        check(False, "boot timeout raises")
    except GpuError as e:
        check("not ready" in str(e), "boot timeout raises GpuError")
    check(api2.deleted == ["pod1"], "a pod that never became ready is terminated")

    clock3 = Clock()
    api3 = FakeApi(clock3, fail_create="There are no longer any instances available")
    m3 = make(Path(tempfile.mkdtemp()), clock3, api3)
    try:
        m3.acquire("c", lambda *a: None)
        check(False, "capacity error raises")
    except GpuError:
        check(m3.ledger.pods == [], "no capacity: nothing recorded, nothing to pay")


def test_only_own_pods(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    api.pods["foreign"] = {"id": "foreign", "t0": 0, "status": "RUNNING"}
    m = make(tmp, clock, api)
    from uav_backend.gpu_manager import PodState
    m._terminate(PodState("foreign", 0, Path("")), "test")
    check("foreign" not in api.deleted, "never terminates a pod it did not create")
    # orphan from an earlier run (recorded open in the ledger) is cleaned up
    m.ledger.add("pod-old", 0.89)
    api.pods["pod-old"] = {"id": "pod-old", "t0": 0, "status": "RUNNING"}
    m._reap_once()
    check("pod-old" in api.deleted and m.ledger.open_ids() == [], "orphaned own pod terminated after a restart")


def test_report_lost(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api)
    m.acquire("c", lambda *a: None)
    m.report_lost("c")
    check(api.deleted == ["pod1"] and m.pod is None, "lost renderer: pod dropped; next live call starts fresh")
    m.acquire("d", lambda *a: None)
    check(len(api.created) == 2, "next call gets a new pod")


if __name__ == "__main__":
    for t in (test_start_reuse_idle, test_caps, test_lifetime_and_boot_failure, test_only_own_pods, test_report_lost):
        with tempfile.TemporaryDirectory() as d:
            t(Path(d))
    print(f"\n{passed} gpu manager checks passed")
