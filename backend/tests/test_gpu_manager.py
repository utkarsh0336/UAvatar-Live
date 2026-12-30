"""LivePodManager against a fake RunPod API, fake provisioner and controllable clock (no network, no spend).
Covers the STAGING-CHECKS.md fixture scenarios. Run: python -m tests.test_gpu_manager"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from uav_backend.gpu_manager import BundleProvisioner, GpuConfig, GpuError, LivePodManager, SpendLedger

PASSED = []


def check(cond: bool, label: str) -> None:
    if not cond:
        print("FAIL", label)
        sys.exit(1)
    PASSED.append(label)
    print("ok  ", label)


class Clock:
    def __init__(self, t: float = 1_800_000_000.0):
        self.t, self.lock = t, threading.Lock()

    def __call__(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        with self.lock:
            self.t += dt
        time.sleep(0.0005)


class FakeApi:
    def __init__(self, clock: Clock, boot_s: float = 20, fail_create: str = "", lose_response: bool = False,
                 lose_and_drop: bool = False, delete_fails: int = 0):
        self.clock, self.boot_s = clock, boot_s
        self.pods: dict[str, dict] = {"foreign1": {"id": "foreign1", "name": "someone-else", "status": "RUNNING"}}
        self.fail_create, self.lose_response, self.lose_and_drop = fail_create, lose_response, lose_and_drop
        self.delete_fails, self.creates, self.deletes, self.n = delete_fails, 0, [], 0
        self.lock = threading.Lock()

    def create_pod(self, spec: dict) -> dict:
        with self.lock:
            self.creates += 1
            if self.fail_create:
                raise GpuError(self.fail_create, "no_stock")
            self.n += 1
            pid = f"pod{self.n}"
            if not self.lose_and_drop:
                self.pods[pid] = {"id": pid, "name": spec["name"], "status": "RUNNING", "t": self.clock(),
                                  "cost": 0.89, "spec": spec}
            if self.lose_response or self.lose_and_drop:
                self.lose_response = self.lose_and_drop = False
                e = GpuError("timed out", "provider")
                e.ambiguous = True
                raise e
            return {"id": pid, "cost": 0.89}

    def get_pod(self, pid: str):
        p = self.pods.get(pid)
        if p is None:
            return None
        out = dict(p)
        if self.clock() - p.get("t", 0) >= self.boot_s:
            out["ssh"] = {"direct": {"host": "1.2.3.4", "port": 2222}}
        return out

    def list_pods(self):
        return list(self.pods.values())

    def delete_pod(self, pid: str) -> None:
        if self.delete_fails > 0:
            self.delete_fails -= 1
            raise GpuError("HTTP 500", "provider")
        self.deletes.append(pid)
        self.pods.pop(pid, None)

    def mine(self) -> list[str]:
        return [k for k in self.pods if k != "foreign1"]


class FakeProv:
    def __init__(self, clock: Clock, setup_s: float = 60, fail: bool = False):
        self.clock, self.setup_s, self.fail, self.started = clock, setup_s, fail, {}

    def step(self, p) -> str:
        if p.pod_id not in self.started:
            self.started[p.pod_id] = self.clock()
            return "running"
        if self.fail:
            return "failed"
        return "ready" if self.clock() - self.started[p.pod_id] >= self.setup_s else "running"


class FakeTunnel:
    def poll(self):
        return None

    def terminate(self):
        pass


LIMITS = dict(price_per_hr=0.89, day_cap_usd=3.0, month_cap_usd=30.0, max_starts_per_day=4, approved_until="2099-12-31")


def make(tmp: Path, clock: Clock, api: FakeApi, prov: FakeProv | None = None, **cfg) -> LivePodManager:
    c = GpuConfig(key_dir=str(tmp), **{**LIMITS, **cfg})

    def keygen(name):
        k = tmp / f"id_{name}"
        Path(str(k) + ".pub").write_text("ssh-ed25519 AAAA test")
        return k
    return LivePodManager(c, api, SpendLedger(tmp / "ledger.json", clock), log=lambda m: None, clock=clock,
                          sleep=clock.sleep, tunnel_factory=lambda p: FakeTunnel(), ready_probe=lambda *a, **k: True,
                          keygen=keygen, provisioner=prov or FakeProv(clock), start_reaper=False)


def nostatus(*a):
    pass


def run_until(m: LivePodManager, clock: Clock, t_end: float) -> None:
    while clock() < t_end:
        m._reap_once()
        clock.sleep(1.0)


def t_zero_cost(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api, price_per_hr=0, day_cap_usd=0)
    try:
        m.acquire("c1", nostatus)
        check(False, "limits missing must refuse")
    except GpuError as e:
        check(e.code == "limits" and api.creates == 0, "missing spending limits: refused, no create (fail closed)")
    m2 = make(tmp / "k", clock, api)
    (tmp / "k" / "disabled").write_text("")
    try:
        m2.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "disabled" and api.creates == 0, "kill switch file: refused, no create")
    m3 = make(tmp / "idle", clock, api)
    m3.acquire("c1", nostatus)
    m3.release("c1")
    took = m3.ledger.pods[0]["ready_s"]
    m3.acquire("c2", nostatus)
    check(took > 0 and m3.ledger.pods[0]["ready_s"] == took, "the seconds of a start are kept in the ledger, once")
    m3.release("c2")
    (tmp / "idle" / "disabled").write_text("")
    m3._reap_once()
    check(m3.pod is None and m3.ledger.pods[0]["reason"] == "kill switch", "kill switch file: an idle pod waits for nobody")


def t_lifecycle_60s(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api)
    phases = []
    m.acquire("c1", lambda s, msg, eta: phases.append(s))
    check(api.creates == 1 and m.pod.phase == "ready", "cold start creates one pod and reaches ready")
    check(phases[:3] == ["allocating", "loading", "connecting"], f"real phases reported in order: {phases[:3]}")
    spec = api.pods[m.pod.pod_id]["spec"]
    check(spec.get("stopAt") and spec["env"].get("UAV_SELF_DELETE_AT") and "mounts" not in spec,
          "pod spec has stopAt + in-pod self-delete, no persistent storage")
    pid = m.pod.pod_id
    T = clock()
    m.release("c1")
    check(abs(m.pod.deadline - (T + 60)) < 1e-6, "end at T: deadline persisted at T+60")
    run_until(m, clock, T + 45)
    m.acquire("c2", nostatus)
    check(api.creates == 1 and m.pod.pod_id == pid and m.pod.deadline is None, "rejoin at T+45 reuses the same pod")
    run_until(m, clock, T + 70)
    check(pid in api.pods, "old T+60 timer ignored while the second call is active")
    R = clock()
    m.release("c2")
    run_until(m, clock, R + 59)
    check(pid in api.pods, "pod still present at R+59")
    run_until(m, clock, R + 61.5)
    check(pid not in api.pods and m.pod is None, "termination requested and confirmed by R+61")
    led = json.loads((tmp / "ledger.json").read_text())[0]
    check(led["end"] and led["term_requested"] and led["deadline"] and led["term_requested"] >= led["deadline"],
          "ledger records deadline, request and provider confirmation separately")
    check("foreign1" in api.pods, "unrelated pod untouched")


def t_concurrency(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api)
    errs = []

    def go(cid):
        try:
            m.acquire(cid, nostatus)
        except GpuError as e:
            errs.append(e.code)
    ts = [threading.Thread(target=go, args=("same",)) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check(api.creates == 1 and not errs, "double click / simultaneous starts of one call: one pod")
    go("other")
    check(errs == ["busy"] and api.creates == 1, "second visitor gets an honest busy, no second pod")


def t_lost_create(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock, lose_response=True)
    m = make(tmp, clock, api)
    m.acquire("c1", nostatus)
    check(api.creates == 1 and len(api.mine()) == 1 and m.pod.pod_id == api.mine()[0],
          "lost create response: reconciled by name, adopted, no duplicate pod")
    clock2 = Clock()
    api2 = FakeApi(clock2, lose_and_drop=True)
    m2 = make(tmp / "b", clock2, api2)
    try:
        m2.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "provider" and not api2.mine(), "ambiguous create with no pod: error, nothing leaked")
    m2.acquire("c1", nostatus)
    check(len(api2.mine()) == 1 and m2.pod.gen == 2, "retry after lost create: new generation, one pod")


def t_failures(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock, fail_create="There are no longer any instances available")
    m = make(tmp / "a", clock, api)
    try:
        m.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "no_stock" and m.pod is None, "no stock: specific error, no pod")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "b", clock, api, FakeProv(clock, setup_s=10_000), boot_timeout_s=300)
    try:
        m.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "timeout", "models still loading past boot timeout: timeout error")
    T = clock()
    run_until(m, clock, T + 61.5)
    check(not api.mine(), "timed-out start is cleaned up 60 s later (no leaked pod)")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "c", clock, api, FakeProv(clock, fail=True))
    try:
        m.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "boot", "setup failure on the pod: boot error")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "d", clock, api, day_cap_usd=0.9)
    try:
        m.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "budget" and api.creates == 0, "budget below worst case of one pod: refused before create")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "x", clock, api, approved_until="2020-01-01")
    try:
        m.acquire("c1", nostatus)
    except GpuError as e:
        check(e.code == "budget" and api.creates == 0, "expired spending approval: refused before create")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "e", clock, api, max_starts_per_day=1)
    m.acquire("c1", nostatus)
    m.release("c1")
    run_until(m, clock, clock() + 62)
    try:
        m.acquire("c2", nostatus)
    except GpuError as e:
        check(e.code == "budget" and api.creates == 1, "daily start cap enforced")


def t_last_day_and_ledger(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    for n, day in enumerate(("2099-1-1", "31-12-2099", "2099/12/31", "20991231", "2099-02-30", " 2099-12-31", "tomorrow")):
        try:
            make(tmp / f"d{n}", clock, api, approved_until=day).acquire("c1", nostatus)
            check(False, f"a last day written as {day!r} must refuse")
        except GpuError as e:
            check(e.code == "limits" and api.creates == 0, f"last day {day!r}: refused before create")
    left = threading.Event()
    left.set()
    try:
        make(tmp / "left", clock, api).acquire("c1", nostatus, left)
    except GpuError as e:
        check(e.code == "cancelled" and api.creates == 0, "who has left already starts no pod")
    for text in ("", '[{"id"', "{}", "[1]"):
        (tmp / "ledger.json").write_text(text)
        try:
            SpendLedger(tmp / "ledger.json", clock)
            check(False, "a damaged ledger must not count as nothing spent")
        except ValueError as e:
            check("ledger.json cannot be read" in str(e), f"damaged ledger {text!r}: it says so")


def t_cancel_and_leases(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "a", clock, api)
    ev = threading.Event()

    def status(s, msg, eta):
        if s == "loading":
            ev.set()
    try:
        m.acquire("c1", status, ev)
    except GpuError as e:
        check(e.code == "cancelled", "cancel during allocation stops the wait")
    T = clock()
    check(m.pod is not None and m.pod.deadline is not None, "cancelled start: pod gets the idle deadline")
    run_until(m, clock, T + 61.5)
    check(not api.mine(), "late/abandoned allocation terminated after 60 s")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "b", clock, api)
    m.acquire("c1", nostatus)
    T = clock()
    for _ in range(30):  # heart-beating call keeps its lease (silence or mute still heart-beat)
        m.heartbeat("c1")
        m._reap_once()
        clock.sleep(2)
    check(m.pod is not None and "c1" in m.pod.calls, "heart-beating call keeps the pod")
    run_until(m, clock, clock() + 45 + 61.5)
    check(not api.mine(), "tab closed / connection lost: lease expires at 45 s, pod ends 60 s later")


def t_restart(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api)
    m.acquire("c1", nostatus)
    m.release("c1")
    D = m.pod.deadline
    pid = m.pod.pod_id
    clock.sleep(20)
    m2 = make(tmp, clock, api)  # backend restart
    check(m2.pod and m2.pod.pod_id == pid and abs(m2.pod.deadline - D) < 1e-6, "restart: pod re-adopted, deadline kept")
    run_until(m2, clock, D - 1)
    check(pid in api.pods, "restart: no early termination")
    run_until(m2, clock, D + 1.5)
    check(pid not in api.pods, "restart: terminated at the original deadline")
    # restart while a create response was lost: state says 'creating', the pod exists at the provider
    clock = Clock()
    api = FakeApi(clock)
    d = tmp / "lost"
    m = make(d, clock, api)
    real = api.create_pod

    def crash(spec):
        real(spec)
        raise KeyboardInterrupt  # process died after the request reached the provider
    api.create_pod = crash
    try:
        m.acquire("c1", nostatus)
    except KeyboardInterrupt:
        pass
    api.create_pod = real
    m2 = make(d, clock, api)
    check(m2.pod is not None and m2.pod.pod_id == api.mine()[0], "restart after lost create: pod adopted by name")
    run_until(m2, clock, clock() + 61.5)
    check(not api.mine(), "adopted pod cleaned up on its idle deadline")


def t_delete_errors_and_race(tmp: Path) -> None:
    clock = Clock()
    api = FakeApi(clock, delete_fails=8)
    m = make(tmp / "a", clock, api)
    m.acquire("c1", nostatus)
    pid = m.pod.pod_id
    m.release("c1")
    run_until(m, clock, clock() + 61.5)
    check(pid in api.pods and (tmp / "a" / "alerts.log").is_file(), "provider delete errors: retried, alert written")
    run_until(m, clock, clock() + 30)
    check(pid not in api.pods, "unresolved termination retried until confirmed")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp / "b", clock, api)
    m.acquire("c1", nostatus)
    old = m.pod
    m.release("c1")
    run_until(m, clock, clock() + 59)
    with m.lock:  # cleanup decision fences the pod at the deadline
        m.pod, m.terminating = None, old
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("port", m.acquire("c2", nostatus)))
    th.start()
    time.sleep(0.05)
    check(api.creates == 1, "request during cleanup waits; no second pod while the old one is clearing")
    m._terminate(old, "idle")
    m.terminating = None
    th.join(5)
    check(api.creates == 2 and old.pod_id not in api.pods and len(api.mine()) == 1,
          "after the old pod is confirmed gone, one new pod serves the call")


def t_retry_and_diagnosis(tmp: Path) -> None:
    """Staging 14 Dec: a slow setup timed out at 600 s; three Retry clicks failed at once; the setup log was lost."""
    clock = Clock()
    api = FakeApi(clock)

    class DiagProv(FakeProv):
        def diagnose(self, p):
            return "== 590s fh_env_ok\n-- logs/fh_weights.log\ndownloading Model_Lite"

    logs = []
    m = make(tmp / "a", clock, api, DiagProv(clock, setup_s=700), boot_timeout_s=600)
    m.log = logs.append
    try:
        m.acquire("c1", nostatus)
        check(False, "first start times out")
    except GpuError as e:
        check(e.code == "timeout", "setup slower than 600 s: first wait times out")
    check((tmp / "a" / f"setup-{m.pod.pod_id}.log").is_file() and any("setup log | downloading" in x for x in logs),
          "on timeout the pod's setup log is kept on the VPS and in the web log")
    m.release("c1")
    m.acquire("c2", nostatus)  # Retry 2 s later: the same pod finishes at 700 s and serves the call
    check(m.pod.phase == "ready" and api.creates == 1, "Retry keeps waiting for the loading pod instead of failing at once")
    clock2 = Clock()
    api2 = FakeApi(clock2)
    m2 = make(tmp / "b", clock2, api2, FakeProv(clock2, setup_s=10_000), boot_timeout_s=300, boot_extra_max_s=200)
    for cid in ("c1", "c2", "c3", "c4"):
        try:
            m2.acquire(cid, nostatus)
        except GpuError:
            pass
        m2.release(cid)
    check(clock2() - m2.pod.created <= 300 + 200 + 5 if m2.pod else True,
          "repeated retries never wait past created + boot timeout + extra cap")


def t_flashtalk_multi_gpu(tmp: Path) -> None:
    env = {"LIVE_GPU_RENDERER": "flashtalk", "LIVE_GPU_GPU_COUNT": "8", "LIVE_GPU_GPU_TYPE": "NVIDIA H100 80GB HBM3"}
    c = GpuConfig.from_env(lambda k, d: env.get(k, d))
    check(c.renderer == "flashtalk" and c.gpu_count == 8, "env selects the FlashTalk renderer on 8 GPUs")
    check(BundleProvisioner(c)._setup_env() == "UAV_RENDERER=flashtalk UAV_GPUS=8", "setup gets renderer + GPU count")
    check(BundleProvisioner(GpuConfig(renderer="x; rm -rf /"))._setup_env() == "UAV_RENDERER=flashhead UAV_GPUS=1",
          "unknown renderer falls back to FlashHead (nothing from config reaches the shell)")
    check(GpuConfig().gpu_count == 1 and GpuConfig().renderer == "flashhead", "defaults unchanged: 1 GPU FlashHead")
    clock = Clock()
    api = FakeApi(clock)
    m = make(tmp, clock, api, gpu_count=8, renderer="flashtalk", price_per_hr=35.12, day_cap_usd=40,
             month_cap_usd=100)
    try:
        make(tmp / "low", clock, api, gpu_count=8, price_per_hr=35.12, day_cap_usd=20).acquire("c0", nostatus)
        check(False, "8-GPU hour above the day cap must refuse")
    except GpuError as e:
        check(e.code == "limits" or "cap" in str(e), "8-GPU pod refused when its worst case exceeds the day cap")
    m.acquire("c1", nostatus)
    spec = next(p["spec"] for p in api.pods.values() if "spec" in p)
    check(spec["gpu"]["count"] == 8, "pod spec asks for 8 GPUs")
    check("dataCenterIds" in spec, "a configured data center is sent")
    class OneOut(FakeApi):
        def create_pod(self, spec):
            if spec["gpu"]["id"] == "A":
                raise GpuError("none left", "no_stock")
            return super().create_pod(spec)
    api4 = OneOut(clock)
    make(tmp / "fb", clock, api4, gpu_type="A, B").acquire("c5", nostatus)
    got = [p["spec"]["gpu"]["id"] for p in api4.pods.values() if "spec" in p]
    check(got == ["B"], "out-of-stock GPU type falls back to the next one in the list")
    m2 = make(tmp / "anydc", clock, FakeApi(clock), data_center="")
    check("dataCenterIds" not in m2._spec("n", "k"), "empty data center = any region")
    api3 = FakeApi(clock)  # FakeApi bills $0.89/h; approve only $0.50/h
    m3 = make(tmp / "price", clock, api3, price_per_hr=0.5)
    try:
        m3.acquire("c9", nostatus)
        check(False, "pod above the approved rate must be refused")
    except GpuError as e:
        check(e.code == "budget" and api3.deletes, "pod billed above the approved rate is deleted at once")


def main() -> int:
    tests = [t_zero_cost, t_lifecycle_60s, t_concurrency, t_lost_create, t_failures, t_last_day_and_ledger, t_cancel_and_leases, t_restart,
             t_delete_errors_and_race, t_retry_and_diagnosis, t_flashtalk_multi_gpu]
    for t in tests:
        with tempfile.TemporaryDirectory() as d:
            t(Path(d))
    print(f"{len(PASSED)} gpu manager checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
