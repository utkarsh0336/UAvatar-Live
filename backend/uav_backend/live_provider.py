"""Where a Live Video Call gets its GPU renderer (and GPU speech) from. Replaceable, like the other vendor pieces.

  StaticLiveProvider   ports that are already open on 127.0.0.1: a local FAKE renderer, or a pod reached through an
                       SSH tunnel the operator opened (LIVE_AVATAR=musetalk). Never starts anything.
  RunPodLiveProvider   on-demand pod through LivePodManager (LIVE_GPU=runpod): spending caps, idle termination,
                       failure recovery. OFF unless explicitly configured.
  ModalLiveProvider    the same with a container at Modal through ModalManager (LIVE_GPU=modal).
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
    ear: bool = True             # with a speech_port: False keeps this one on the backend's processor (LIVE_GPU_EAR=cpu, LIVE_GPU_VOICE=cpu)
    voice: bool = True


def on_the_card(get=None) -> dict[str, bool]:
    """LIVE_GPU_EAR and LIVE_GPU_VOICE: "cpu" keeps the processor version, everything else is the worker on the GPU."""
    import os
    get = get or os.environ.get
    return {part: (get(f"LIVE_GPU_{part.upper()}") or "").strip().lower() != "cpu" for part in ("ear", "voice")}


class LiveProvider(Protocol):
    name: str

    def open(self, call_id: str, on_status: StatusFn, cancel=None) -> LiveEndpoints: ...  # blocks; GpuError
    def heartbeat(self, call_id: str) -> None: ...
    def close(self, call_id: str) -> None: ...
    def lost(self, call_id: str) -> None: ...


class StaticLiveProvider:
    name = "static"

    def __init__(self, stream_port: int, speech_port: int | None = None, label: str = "benchmark"):
        self.ep = LiveEndpoints(stream_port, speech_port, label, **on_the_card())

    def open(self, call_id: str, on_status: StatusFn, cancel=None) -> LiveEndpoints:
        import os
        import time
        delay = float(os.environ.get("LIVE_FAKE_START_S", "0") or 0)  # rehearsal only: imitate a GPU cold start
        t_end = time.time() + delay
        while time.time() < t_end:
            if cancel is not None and cancel.is_set():
                raise GpuError("cancelled", "cancelled")
            on_status("loading", "Loading Nancy's video models (rehearsal delay).", t_end - time.time())
            time.sleep(2)
        on_status("connecting", "Connecting Nancy's video.", None)
        return self.ep

    def heartbeat(self, call_id: str) -> None:
        pass

    def close(self, call_id: str) -> None:
        pass

    def lost(self, call_id: str) -> None:
        pass


class RunPodLiveProvider:
    name = "runpod"

    def __init__(self, manager, label: str = ""):
        self.m, self.label = manager, label

    def open(self, call_id: str, on_status: StatusFn, cancel=None) -> LiveEndpoints:
        port = self.m.acquire(call_id, on_status, cancel)
        return LiveEndpoints(port, self.m.cfg.local_speech_port, self.label, **on_the_card())

    def heartbeat(self, call_id: str) -> None:
        self.m.heartbeat(call_id)

    def close(self, call_id: str) -> None:
        self.m.release(call_id)

    def lost(self, call_id: str) -> None:
        self.m.report_lost(call_id)


class ModalLiveProvider(RunPodLiveProvider):
    """The same four calls; the manager behind them is ModalManager."""
    name = "modal"


class DisabledLiveProvider:
    """Live video offered in the UI but refused with a specific reason (no key, kill switch): never allocates."""
    name = "disabled"

    def __init__(self, code: str):
        self.code = code

    def open(self, call_id: str, on_status: StatusFn, cancel=None) -> LiveEndpoints:
        raise GpuError("live GPU disabled on this server", self.code)

    def heartbeat(self, call_id: str) -> None:
        pass

    def close(self, call_id: str) -> None:
        pass

    def lost(self, call_id: str) -> None:
        pass


def make_live_provider(settings, log=print) -> LiveProvider | None:
    """None = Live Video Call is not offered on this server."""
    if settings.live_avatar == "local-fixture":
        if (settings.deploy_mode != "local" or settings.host != "127.0.0.1"
                or settings.live_gpu != "none" or settings.live_speech_port != 0
                or settings.video_renderer != "none" or settings.whisper_device != "cpu"):
            raise ValueError("The local video fixture requires strict loopback and CPU-only speech.")
        import os
        from pathlib import Path
        from .local_video_fixture import start_fixture
        root = Path(os.environ["LOCALAPPDATA"]) / "UAvatarLivePhase2" / "video-rehearsal"
        server = start_fixture(root)
        provider = StaticLiveProvider(server.server_address[1], None, label="rehearsal")
        provider.name = "local-fixture"
        provider.fixture_server = server
        log("live video: local CPU test graphic; no cloud or avatar model")
        return provider
    if settings.live_gpu == "runpod":
        import os

        from .gpu_manager import GpuConfig, LivePodManager, RunPodApi, SpendLedger
        cfg = GpuConfig.from_env(lambda k, d: os.environ.get(k, d))
        from pathlib import Path
        try:
            api = RunPodApi(os.environ.get("RUNPOD_API_KEY", ""))
        except GpuError as e:
            log(f"live gpu: disabled ({e})")
            return DisabledLiveProvider("disabled")
        mgr = LivePodManager(cfg, api, SpendLedger(Path(cfg.key_dir) / "ledger.json"), log=log)
        if cfg.limits_missing():
            log(f"live gpu: spending limits missing ({', '.join(cfg.limits_missing())}); every start is refused")
        return RunPodLiveProvider(mgr)
    if settings.live_gpu == "modal":
        import os
        from pathlib import Path

        from .modal_gpu import ModalCloud, ModalConfig, ModalLedger, ModalManager, hide
        try:
            modal_cfg = ModalConfig.from_env(lambda k, d: os.environ.get(k, d))
            cloud = ModalCloud(modal_cfg, log=log)
        except (GpuError, ValueError) as e:  # ValueError: a setting that is not a number
            log(f"live gpu: disabled ({hide(str(e))})")
            return DisabledLiveProvider("disabled")
        if modal_cfg.limits_missing():
            log(f"live gpu: limits missing ({', '.join(modal_cfg.limits_missing())}); every start is refused")
        return ModalLiveProvider(ModalManager(modal_cfg, cloud, ModalLedger(Path(modal_cfg.key_dir) / "ledger.json"), log=log))
    if settings.live_avatar == "musetalk":
        return StaticLiveProvider(settings.live_avatar_port, settings.live_speech_port or None,
                                  label=settings.live_label)
    return None


__all__ = ["GpuError", "LiveEndpoints", "LiveProvider", "StaticLiveProvider", "RunPodLiveProvider", "ModalLiveProvider",
           "DisabledLiveProvider",
           "make_live_provider"]
