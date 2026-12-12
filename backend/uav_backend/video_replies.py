"""Video replies: render each finished spoken reply into a clip, one render per session at a time.

Flow for one turn (driven by conversation.py in "video" mode):
    transcribing → preparing (LLM + Kokoro, audio held back) → rendering → ready (clip URL sent) | failed

Rules (Video replies acceptance prompt):
* One render per session at a time. A newer turn waits while an older job still runs on the GPU.
* Cancelling a turn drops it if it has not reached the worker yet, asks the worker to cancel if the worker
  supports it, and otherwise lets the job finish and DISCARDS its late result (kept on disk, labelled stale).
* The clip carries the reply's own audio. Nothing else is played for that turn.

Renderers:
* FixtureClipRenderer — LOCAL FIXTURE, not InfiniteTalk: the still portrait plus the reply audio, with a
  burned-in "FIXTURE" label. Used only to test the browser flow; it never counts as an InfiniteTalk reply.
* infinitetalk_remote.InfiniteTalkRemoteRenderer — the real worker (Avtar it_server.py contract) on a GPU pod.
"""
from __future__ import annotations

import json
import secrets
import shutil
import subprocess
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

import numpy as np

# InfiniteTalk asserts when the audio embedding is not longer than one 81-frame clip (3.24 s at 25 fps).
MIN_RENDER_AUDIO_S = 3.5


@dataclass
class RenderJob:
    job_id: str
    turn_id: int
    job_dir: Path            # local folder: speech.wav, ref.png, job.json, results
    text: str
    emotion: str = "neutral"
    audio_s: float = 0.0
    pad_s: float = 0.0       # trailing silence added to reach MIN_RENDER_AUDIO_S (speech itself unchanged)
    cancel: threading.Event = field(default_factory=threading.Event)


@dataclass
class RenderResult:
    ok: bool
    clip: Path | None = None
    error: str = ""
    cancelled_before_start: bool = False
    render_s: float | None = None        # time inside the renderer (upload + queue + generate + download)
    generate_s: float | None = None      # worker-reported generation time (server.json), if any
    info: dict = field(default_factory=dict)


class ClipRenderer(Protocol):
    name: str
    label: str          # shown in the UI and metrics, e.g. "InfiniteTalk" or "Local fixture (not InfiniteTalk)"
    is_fixture: bool

    def render(self, job: RenderJob) -> RenderResult:
        """Blocking. Must watch job.cancel: return cancelled_before_start=True if it could withdraw the job."""
        ...


def write_wav_24k(path: Path, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm.tobytes())


class ClipStore:
    """Unguessable token → local clip path, served by server.py at /api/clip/<token>.mp4.

    A clip can be bound to an owner (the visitor's access session). Then only that owner gets it, even with the token.
    The call drops its tokens when it ends, so an old link stops working.
    """

    def __init__(self) -> None:
        self._clips: dict[str, tuple[Path, str | None]] = {}
        self._lock = threading.Lock()

    def add(self, path: Path, owner: str | None = None) -> str:
        token = secrets.token_urlsafe(16)
        with self._lock:
            self._clips[token] = (path, owner)
        return token

    def get(self, token: str, owner: str | None = None) -> Path | None:
        with self._lock:
            item = self._clips.get(token)
        if item is None:
            return None
        path, want = item
        if want is not None and want != owner:
            return None
        return path

    def drop(self, token: str) -> None:
        with self._lock:
            self._clips.pop(token, None)


class VideoReplyQueue:
    """Per-session render queue: at most one job on the renderer, at most one waiting.

    Callbacks run on the queue's worker thread:
        on_state(turn_id, state, detail)   state ∈ {"rendering", "ready", "failed"}
        on_result(job, result)             only for jobs whose turn is still valid
    """

    def __init__(self, renderer: ClipRenderer, on_state: Callable[[int, str, dict], None],
                 on_result: Callable[[RenderJob, RenderResult], None], log=print):
        self.renderer = renderer
        self.on_state, self.on_result, self.log = on_state, on_result, log
        self._cv = threading.Condition()
        self._pending: RenderJob | None = None
        self._running: RenderJob | None = None
        self._stale: set[str] = set()
        self._closed = False
        self.history: list[dict] = []   # one record per finished job (incl. stale/cancelled), for tests and logs
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # ----- called from the conversation -----
    def submit(self, job: RenderJob) -> None:
        with self._cv:
            if self._pending is not None:  # an older waiting turn was superseded: it never reaches the renderer
                self._record(self._pending, "superseded_before_start")
            self._pending = job
            waiting = self._running is not None
            self._cv.notify_all()
        self.on_state(job.turn_id, "rendering",
                      {"waiting_for_previous": waiting, "renderer": self.renderer.label,
                       "fixture": self.renderer.is_fixture})

    def cancel(self, turn_id: int) -> str:
        """Invalidate a turn's render. Returns what happened: none | dropped_pending | cancel_requested."""
        with self._cv:
            if self._pending is not None and self._pending.turn_id == turn_id:
                self._record(self._pending, "cancelled_before_start")
                self._pending = None
                return "dropped_pending"
            if self._running is not None and self._running.turn_id == turn_id:
                self._stale.add(self._running.job_id)
                self._running.cancel.set()   # renderer withdraws it if not yet started; otherwise result is discarded
                return "cancel_requested"
        return "none"

    @property
    def busy(self) -> bool:
        with self._cv:
            return self._running is not None

    def close(self) -> None:
        """End of call: invalidate everything. A job already on the GPU finishes there; its result is discarded."""
        with self._cv:
            self._closed = True
            if self._pending is not None:
                self._record(self._pending, "cancelled_before_start")
                self._pending = None
            if self._running is not None:
                self._stale.add(self._running.job_id)
                self._running.cancel.set()
            self._cv.notify_all()

    def wait_idle(self, timeout: float) -> bool:
        end = time.monotonic() + timeout
        with self._cv:
            while self._running is not None or self._pending is not None:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cv.wait(left)
        return True

    # ----- worker -----
    def _loop(self) -> None:
        while True:
            with self._cv:
                while self._pending is None and not self._closed:
                    self._cv.wait()
                if self._pending is None:  # closed and nothing waiting
                    return
                job, self._pending = self._pending, None
                self._running = job
            t0 = time.perf_counter()
            try:
                res = self.renderer.render(job)
            except Exception as e:  # noqa: BLE001 - keep the session alive
                res = RenderResult(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}")
            if res.render_s is None:
                res.render_s = time.perf_counter() - t0
            with self._cv:
                stale = job.job_id in self._stale
                self._stale.discard(job.job_id)
            try:
                self._finish(job, res, stale)
            finally:
                with self._cv:  # idle only after the result was delivered or discarded
                    self._running = None
                    self._cv.notify_all()

    def _finish(self, job: RenderJob, res: RenderResult, stale: bool) -> None:
        if res.cancelled_before_start:
            self._record(job, "cancelled_before_start", res)
        elif stale:
            self._record(job, "stale_result_discarded", res)
            self.log(f"render {job.job_id} (turn {job.turn_id}) finished after its turn was invalidated: "
                     f"result discarded (ok={res.ok}, {res.render_s:.1f}s)")
        else:
            self._record(job, "delivered" if res.ok else "failed", res)
            self.on_result(job, res)

    def _record(self, job: RenderJob, outcome: str, res: RenderResult | None = None) -> None:
        rec = {"job_id": job.job_id, "turn_id": job.turn_id, "outcome": outcome,
               "ok": None if res is None else res.ok,
               "render_s": None if res is None or res.render_s is None else round(res.render_s, 2),
               "error": None if res is None else (res.error or None)}
        self.history.append(rec)
        try:
            (job.job_dir / "outcome.json").write_text(json.dumps(rec, indent=1))
        except OSError:
            pass


# ---------------------------------------------------------------- local fixture (NOT InfiniteTalk)
FIXTURE_LABEL = "Local fixture (not InfiniteTalk)"


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH")
    return exe


class BoundedRenderer:
    """Server-wide limit in front of the one shared renderer: at most `max_active` renders at once (the GPU worker runs
    one job at a time) and at most `max_waiting` jobs from all sessions waiting behind it. A job beyond that fails at
    once with a "busy" message instead of piling up. A waiting job that its session cancels leaves without rendering.
    The renderer only uses a worker that is already running; nothing here can create or start a GPU.
    """

    def __init__(self, inner: ClipRenderer, max_active: int = 1, max_waiting: int = 1):
        self.inner = inner
        self.name, self.label, self.is_fixture = inner.name, inner.label, inner.is_fixture
        self.max_waiting = max_waiting
        self._slots = threading.Semaphore(max_active)
        self._lock = threading.Lock()
        self.waiting = 0

    def render(self, job: RenderJob) -> RenderResult:
        if self._slots.acquire(blocking=False):
            return self._run(job)
        with self._lock:
            if self.waiting >= self.max_waiting:
                return RenderResult(ok=False, error="busy: the video renderer is serving other callers; try again later")
            self.waiting += 1
        try:
            while not self._slots.acquire(timeout=0.5):
                if job.cancel.is_set():
                    return RenderResult(ok=False, cancelled_before_start=True)
        finally:
            with self._lock:
                self.waiting -= 1
        return self._run(job)

    def _run(self, job: RenderJob) -> RenderResult:
        try:
            if job.cancel.is_set():
                return RenderResult(ok=False, cancelled_before_start=True)
            return self.inner.render(job)
        finally:
            self._slots.release()


class FixtureClipRenderer:
    """Still portrait + the reply audio, burned-in label "FIXTURE · not InfiniteTalk".

    Like the real worker it cannot stop a job that has started (so stale-result rejection is exercised);
    it can withdraw a job during the simulated queue wait. `fail_turns` makes chosen turns fail.
    """

    name = "fixture"
    label = FIXTURE_LABEL
    is_fixture = True

    def __init__(self, portrait: Path, render_delay_s: float = 3.0, queue_wait_s: float = 0.3,
                 fail_turns: set[int] | None = None, size: tuple[int, int] = (896, 448)):
        self.portrait = Path(portrait)
        self.render_delay_s = render_delay_s
        self.queue_wait_s = queue_wait_s
        self.fail_turns = fail_turns or set()
        self.size = size
        self._frame: Path | None = None

    def _labelled_frame(self, out_dir: Path) -> Path:
        if self._frame and self._frame.exists():
            return self._frame
        from PIL import Image, ImageDraw, ImageFont, ImageOps

        w, h = self.size
        im = ImageOps.fit(Image.open(self.portrait).convert("RGB"), (w, h), centering=(0.5, 0.3))
        d = ImageDraw.Draw(im)
        try:
            font = ImageFont.truetype("arial.ttf", 22)
        except OSError:
            font = ImageFont.load_default()
        text = "FIXTURE · not InfiniteTalk · still image + reply audio"
        d.rectangle([0, h - 40, w, h], fill=(180, 20, 20))
        d.text((14, h - 33), text, fill=(255, 255, 255), font=font)
        path = out_dir / "fixture_frame.png"
        im.save(path)
        self._frame = path
        return path

    def render(self, job: RenderJob) -> RenderResult:
        t0 = time.perf_counter()
        if job.cancel.wait(self.queue_wait_s):
            return RenderResult(ok=False, cancelled_before_start=True, error="withdrawn before start")
        time.sleep(self.render_delay_s)  # "running": like the GPU worker, not interruptible from here on
        if job.turn_id in self.fail_turns:
            (job.job_dir / "render.log").write_text("fixture: simulated render failure\n")
            return RenderResult(ok=False, error="Simulated render failure (fixture)",
                                render_s=time.perf_counter() - t0)
        frame = self._labelled_frame(job.job_dir.parent)
        out = job.job_dir / "native.mp4"
        cmd = [ffmpeg_exe(), "-y", "-v", "error", "-loop", "1", "-framerate", "25", "-i", str(frame),
               "-i", str(job.job_dir / "speech.wav"), "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        (job.job_dir / "render.log").write_text(p.stderr or "ok\n")
        if p.returncode != 0 or not out.is_file():
            return RenderResult(ok=False, error="fixture ffmpeg failed", render_s=time.perf_counter() - t0)
        return RenderResult(ok=True, clip=out, render_s=time.perf_counter() - t0,
                            info={"renderer": self.label, "width": self.size[0], "height": self.size[1]})
