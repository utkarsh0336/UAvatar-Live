"""Where a Live Video Call gets its GPU renderer (and GPU speech) from. Replaceable, like the other vendor pieces.

  StaticLiveProvider   ports that are already open on 127.0.0.1: a local FAKE renderer, or a pod reached through an
                       SSH tunnel the operator opened (LIVE_AVATAR=musetalk). Never starts anything.
  RunPodLiveProvider   on-demand pod through LivePodManager (LIVE_GPU=runpod): spending caps, idle termination,
                       failure recovery. OFF unless explicitly configured.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from .gpu_manager import GpuError

StatusFn = Callable[[str, str, "float | None"], None]   # (state, message, eta_s)


@dataclass
class LiveEndpoints:
    stream_port: int
    speech_port: int | None      # None: keep the backend's own CPU Whisper/Kokoro
    label: str                   # shown next to "AI-generated"; "" in production, e.g. "benchmark" otherwise


class LiveProvider(Protocol):
    name: str

    def open(self, call_id: str, on_status: StatusFn) -> LiveEndpoints: ...   # blocks; raises GpuError
    def close(self, call_id: str) -> None: ...
    def lost(self, call_id: str) -> None: ...


class StaticLiveProvider:
    name = "static"

    def __init__(self, stream_port: int, speech_port: int | None = None, label: str = "benchmark"):
        self.ep = LiveEndpoints(stream_port, speech_port, label)

    def open(self, call_id: str, on_status: StatusFn) -> LiveEndpoints:
        on_status("ready", "Nancy's video is ready.", None)
        return self.ep

    def close(self, call_id: str) -> None:
        pass

    def lost(self, call_id: str) -> None:
        pass


class RunPodLiveProvider:
    name = "runpod"

    def __init__(self, manager, label: str = ""):
        self.m, self.label = manager, label

    def open(self, call_id: str, on_status: StatusFn) -> LiveEndpoints:
        port = self.m.acquire(call_id, on_status)
        return LiveEndpoints(port, self.m.cfg.local_speech_port, self.label)

    def close(self, call_id: str) -> None:
        self.m.release(call_id)

    def lost(self, call_id: str) -> None:
        self.m.report_lost(call_id)


def make_live_provider(settings, log=print) -> LiveProvider | None:
    """None = Live Video Call is not offered on this server."""
    if settings.live_gpu == "runpod":
        import os

        from .gpu_manager import GpuConfig, LivePodManager, RunPodApi, SpendLedger
        cfg = GpuConfig.from_env(lambda k, d: os.environ.get(k, d))
        from pathlib import Path
        mgr = LivePodManager(cfg, RunPodApi(os.environ.get("RUNPOD_API_KEY", "")),
                             SpendLedger(Path(cfg.key_dir) / "ledger.json"), log=log)
        return RunPodLiveProvider(mgr)
    if settings.live_avatar == "musetalk":
        return StaticLiveProvider(settings.live_avatar_port, settings.live_speech_port or None,
                                  label=settings.live_label)
    return None


__all__ = ["GpuError", "LiveEndpoints", "LiveProvider", "StaticLiveProvider", "RunPodLiveProvider",
           "make_live_provider"]
