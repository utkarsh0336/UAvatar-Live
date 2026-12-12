"""InfiniteTalk renderer: talks to the warm worker (Avtar it_server.py contract) on a GPU pod.

Worker contract (Avtar scripts/cloud/pod/it_server.py @ InfiniteTalk 50aa0a9, vendored unchanged in logic under
benchmark/infinitetalk/pod/):
    <ROOT>/srv/READY          model loaded            <ROOT>/srv/alive   heartbeat {"pid","t","state"}
    <ROOT>/srv/<id>.job       JSON {"dir": <job dir>, "prompt": <text>}  — the worker renames it to <id>.running
    <job dir>/ref.png, <job dir>/speech.wav     inputs (speech.wav = original Kokoro 24 kHz audio = soundtrack)
    <job dir>/native.mp4, <job dir>/server.json  outputs ({"ok", "generate_s", "frames", "peak_vram_gb", ...})
The worker has no cancel: a job can be withdrawn only while <id>.job still exists (not yet picked up).
On a job error the worker writes server.json with ok=false and exits (code 3).

Two transports share the renderer logic: SshPod (real pod, ssh/scp with a per-pod key) and LocalPod (a folder,
used with fake_worker.py to test the contract without a GPU).
"""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .video_replies import RenderJob, RenderResult

# Avtar demo prompt used with the verified InfiniteTalk path (demo_generate.sh), unchanged.
AVTAR_DEMO_PROMPT = (
    "A professional news presenter speaking to the camera in a calm, uniform and gentle way, like a journalist "
    "reading the news: composed face, relaxed natural expression that is never exaggerated, steady eyes with only "
    "occasional natural blinks, small subtle head movement, precise natural lip movements, consistent face, "
    "photorealistic, high detail, soft studio lighting."
)
DEFAULT_ROOT = "/root/uav-it"


@dataclass
class PodStatus:
    phase: str                  # done | running | queued | lost
    server: dict | None         # server.json when done
    ready: bool
    alive: dict | None          # heartbeat (it_server.py only beats while idle, not during a render)
    proc: bool | None = None    # worker process running (None = unknown)


class SshPod:
    """ssh/scp to the pod's public SSH port with a key made for this pod only. Never prints the key."""

    def __init__(self, host: str, port: int, key: Path, known_hosts: Path, root: str = DEFAULT_ROOT,
                 user: str = "root", timeout_s: int = 60):
        self.host, self.port, self.key, self.user = host, int(port), Path(key), user
        self.known_hosts, self.root, self.timeout_s = Path(known_hosts), root.rstrip("/"), timeout_s

    def _opts(self, port_flag: str) -> list[str]:
        return ["-i", str(self.key), port_flag, str(self.port), "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={self.known_hosts}",
                "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15", "-o", "LogLevel=ERROR"]

    def ssh_argv(self, command: str) -> list[str]:
        return ["ssh", *self._opts("-p"), f"{self.user}@{self.host}", command]

    def run(self, command: str, timeout: int | None = None) -> tuple[int, str]:
        p = subprocess.run(self.ssh_argv(command), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout or self.timeout_s)
        return p.returncode, (p.stdout or "") + (p.stderr or "")

    def put(self, local: Path, remote: str) -> None:
        p = subprocess.run(["scp", "-q", *self._opts("-P"), str(local), f"{self.user}@{self.host}:{remote}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if p.returncode != 0:
            raise RuntimeError(f"upload failed: {p.stderr.strip()[:200]}")

    def get(self, remote: str, local: Path) -> None:
        p = subprocess.run(["scp", "-q", *self._opts("-P"), f"{self.user}@{self.host}:{remote}", str(local)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if p.returncode != 0:
            raise RuntimeError(f"download failed: {p.stderr.strip()[:200]}")

    # ---- contract operations ----
    def job_dir(self, job_id: str) -> str:
        return f"{self.root}/jobs/{job_id}"

    def stage(self, job: RenderJob) -> None:
        d = self.job_dir(job.job_id)
        rc, out = self.run(f"mkdir -p {shlex.quote(d)}")
        if rc != 0:
            raise RuntimeError(f"mkdir on pod failed: {out.strip()[:200]}")
        self.put(job.job_dir / "ref.png", f"{d}/ref.png")
        self.put(job.job_dir / "speech.wav", f"{d}/speech.wav")

    def enqueue(self, job: RenderJob, prompt: str) -> None:
        spec = json.dumps({"dir": self.job_dir(job.job_id), "prompt": prompt})
        srv = f"{self.root}/srv"
        # write then rename: the worker only globs *.job, so it never sees a half-written file
        cmd = (f"printf %s {shlex.quote(spec)} > {srv}/{job.job_id}.job.tmp && "
               f"mv {srv}/{job.job_id}.job.tmp {srv}/{job.job_id}.job")
        rc, out = self.run(cmd)
        if rc != 0:
            raise RuntimeError(f"enqueue failed: {out.strip()[:200]}")

    def withdraw(self, job_id: str) -> bool:
        rc, _ = self.run(f"rm {self.root}/srv/{job_id}.job 2>/dev/null")
        return rc == 0

    def status(self, job_id: str) -> PodStatus:
        d, s = self.job_dir(job_id), f"{self.root}/srv"
        cmd = (f"if [ -f {d}/server.json ]; then echo PHASE=done; echo SERVER=$(cat {d}/server.json | tr -d '\\n'); "
               f"elif [ -f {s}/{job_id}.running ]; then echo PHASE=running; "
               f"elif [ -f {s}/{job_id}.job ]; then echo PHASE=queued; else echo PHASE=lost; fi; "
               f"echo ALIVE=$(cat {s}/alive 2>/dev/null | tr -d '\\n'); [ -f {s}/READY ] && echo READY=1; "
               f"pgrep -f '[i]t_server.py' >/dev/null && echo PROC=1 || echo PROC=0; true")
        rc, out = self.run(cmd)
        if rc != 0:
            raise RuntimeError(f"status failed: {out.strip()[:200]}")
        return parse_status(out)

    def fetch(self, job: RenderJob) -> None:
        d = self.job_dir(job.job_id)
        self.get(f"{d}/native.mp4", job.job_dir / "native.mp4")

    def fetch_logs(self, job: RenderJob) -> None:
        d = self.job_dir(job.job_id)
        for name in ("server.json", "server_r0.json"):
            try:
                self.get(f"{d}/{name}", job.job_dir / name)
            except RuntimeError:
                pass
        rc, out = self.run(f"tail -n 400 {self.root}/logs/it_server.log 2>/dev/null", timeout=60)
        (job.job_dir / "it_server_tail.log").write_text(out, encoding="utf-8")


class LocalPod:
    """Same operations on a local folder (no GPU, no network): used with fake_worker.py in tests."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def job_dir(self, job_id: str) -> str:
        return str(self.root / "jobs" / job_id)

    def stage(self, job: RenderJob) -> None:
        d = Path(self.job_dir(job.job_id))
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(job.job_dir / "ref.png", d / "ref.png")
        shutil.copy2(job.job_dir / "speech.wav", d / "speech.wav")

    def enqueue(self, job: RenderJob, prompt: str) -> None:
        srv = self.root / "srv"
        tmp = srv / f"{job.job_id}.job.tmp"
        tmp.write_text(json.dumps({"dir": self.job_dir(job.job_id), "prompt": prompt}))
        tmp.replace(srv / f"{job.job_id}.job")

    def withdraw(self, job_id: str) -> bool:
        try:
            (self.root / "srv" / f"{job_id}.job").unlink()
            return True
        except FileNotFoundError:
            return False

    def status(self, job_id: str) -> PodStatus:
        d, s = Path(self.job_dir(job_id)), self.root / "srv"
        alive = None
        try:
            alive = json.loads((s / "alive").read_text())
        except (OSError, ValueError):
            pass
        if (d / "server.json").is_file():
            return PodStatus("done", json.loads((d / "server.json").read_text()), (s / "READY").is_file(), alive)
        phase = "running" if (s / f"{job_id}.running").is_file() else "queued" if (s / f"{job_id}.job").is_file() \
            else "lost"
        return PodStatus(phase, None, (s / "READY").is_file(), alive)

    def fetch(self, job: RenderJob) -> None:
        shutil.copy2(Path(self.job_dir(job.job_id)) / "native.mp4", job.job_dir / "native.mp4")

    def fetch_logs(self, job: RenderJob) -> None:
        src = Path(self.job_dir(job.job_id)) / "server.json"
        if src.is_file():
            shutil.copy2(src, job.job_dir / "server.json")


def parse_status(out: str) -> PodStatus:
    kv: dict[str, str] = {}
    for line in out.splitlines():
        k, sep, v = line.partition("=")
        if sep and k in ("PHASE", "SERVER", "ALIVE", "READY", "PROC"):
            kv[k] = v.strip()

    def js(v: str | None) -> dict | None:
        try:
            return json.loads(v) if v else None
        except ValueError:
            return None

    proc = None if "PROC" not in kv else kv["PROC"] == "1"
    return PodStatus(kv.get("PHASE", "lost"), js(kv.get("SERVER")), kv.get("READY") == "1", js(kv.get("ALIVE")), proc)


class InfiniteTalkRemoteRenderer:
    name = "infinitetalk"
    label = "InfiniteTalk"
    is_fixture = False

    def __init__(self, pod, prompt: str = AVTAR_DEMO_PROMPT, poll_s: float = 2.0, max_s: float = 1800.0,
                 heartbeat_stale_s: float = 120.0, log=print):
        self.pod, self.prompt, self.poll_s, self.max_s = pod, prompt, poll_s, max_s
        self.heartbeat_stale_s, self.log = heartbeat_stale_s, log

    def render(self, job: RenderJob) -> RenderResult:
        t0 = time.perf_counter()
        marks: dict[str, float] = {}

        def mark(k: str) -> None:
            marks[k] = round(time.perf_counter() - t0, 2)

        if job.cancel.is_set():
            return RenderResult(ok=False, cancelled_before_start=True, error="cancelled before upload")
        self.pod.stage(job)
        mark("uploaded_s")
        if job.cancel.is_set():
            return RenderResult(ok=False, cancelled_before_start=True, error="cancelled before enqueue")
        self.pod.enqueue(job, self.prompt)
        mark("enqueued_s")
        withdraw_tried = False
        lost_polls = 0
        ssh_errors = 0
        dead_polls = 0
        while True:
            if time.perf_counter() - t0 > self.max_s:
                self.pod.fetch_logs(job)
                return RenderResult(ok=False, error=f"render timed out after {self.max_s:.0f}s", info=marks)
            if job.cancel.is_set() and not withdraw_tried:
                withdraw_tried = True
                if self.pod.withdraw(job.job_id):
                    return RenderResult(ok=False, cancelled_before_start=True, error="withdrawn from worker queue",
                                        info=marks)
                self.log(f"render {job.job_id}: already running on the GPU; it cannot be cancelled, "
                         "its result will be discarded")
            try:
                st = self.pod.status(job.job_id)
                ssh_errors = 0
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:  # transient network/ssh trouble
                ssh_errors += 1
                if ssh_errors >= 6:
                    return RenderResult(ok=False, error=f"lost contact with the pod: {e}", info=marks)
                time.sleep(self.poll_s)
                continue
            if st.phase == "running" and "started_s" not in marks:
                mark("started_s")
            if st.phase == "done":
                mark("worker_done_s")
                srv = st.server or {}
                self.pod.fetch_logs(job)
                if not srv.get("ok"):
                    return RenderResult(ok=False, error=str(srv.get("error") or "worker reported failure")[:300],
                                        info={**marks, "server": srv})
                self.pod.fetch(job)
                mark("downloaded_s")
                clip = job.job_dir / "native.mp4"
                return RenderResult(ok=clip.is_file(), clip=clip, generate_s=srv.get("generate_s"),
                                    error="" if clip.is_file() else "clip missing after download",
                                    info={**marks, "server": srv, "renderer": self.label})
            # Like Avtar demo_generate.sh: judge the worker by its process, not the heartbeat time
            # (it_server.py does not beat while a render runs).
            dead_polls = dead_polls + 1 if st.proc is False else 0
            if dead_polls >= 3:
                self.pod.fetch_logs(job)
                return RenderResult(ok=False, error="InfiniteTalk worker process exited", info=marks)
            if st.phase == "lost":
                lost_polls += 1
                if lost_polls >= 3:
                    self.pod.fetch_logs(job)
                    return RenderResult(ok=False, error="job disappeared from the worker queue", info=marks)
            else:
                lost_polls = 0
            time.sleep(self.poll_s)
