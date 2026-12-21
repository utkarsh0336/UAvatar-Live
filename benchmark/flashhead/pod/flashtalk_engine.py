"""SoulX-FlashTalk-14B engine with the same interface as `FlashHead` in fh_stream_server.py.

FlashTalk (Soul-AILab, Apache-2.0 code; built on InfiniteTalk / Wan2.1-I2V-14B) is the streaming, few-step
distillation of InfiniteTalk. Each step denoises `frame_num` frames (33 by default) of which the first
`motion_frames_num` (5) continue the previous chunk, so every call yields 28 new frames = 1.12 s of video at
25 fps, 416x720 (W x H). The vendor documents real-time speed only on 8xH800-class GPUs; one GPU needs >64 GB
VRAM (40 GB with --cpu-offload) and is NOT real-time. Our own speed on any given pod is unmeasured.

Multi-GPU: start with `torchrun --nproc_per_node=N fh_stream_server.py --engine flashtalk ...`. The model is
sequence-parallel, so every rank must call generate() with the same audio at the same time. Rank 0 owns the
socket and broadcasts each step's audio; ranks 1..N-1 run `follow()` and mirror the steps. All ranks use the
same seed, so their noise is identical.

Nothing here starts, stops or provisions cloud resources.
"""
from __future__ import annotations

import os
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np

SR, FPS = 16000, 25
SPF = SR // FPS  # 640 samples per frame
CMD_STOP, CMD_STEP = 0, 1
DEFAULT_PROMPT = ("A woman is talking to the camera in a video call. Only the foreground character is moving, "
                  "the background remains static.")


def valid_frame_num(frame_num: int, motion: int) -> bool:
    """Wan's VAE packs 4 frames per latent after the first, so frame_num must be 4k+1 and exceed the motion."""
    return frame_num > motion and (frame_num - 1) % 4 == 0


def _log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class FlashTalk:
    """Continuous FlashTalk generator (stream audio-encode mode of upstream generate_video.py)."""

    model_type = "flashtalk"
    display_name = "SoulX-FlashTalk 14B"

    def __init__(self, code: Path, ckpt: Path, wav2vec: Path, image: Path, seed: int, *,
                 prompt: str = DEFAULT_PROMPT, cpu_offload: bool = False, frame_num: int | None = None,
                 warm_steps: int = 3, ft=None, torch_mod=None, dist=None):
        t0 = time.time()
        if ft is None:  # real model; tests inject a fake `ft` (flash_talk.inference) module
            os.chdir(code)  # upstream reads flash_talk/configs/infer_params.yaml relative to its tree
            sys.path.insert(0, str(code))
            import torch as torch_mod  # noqa: PLC0415
            from flash_talk import inference as ft  # noqa: PLC0415
        self.torch, self.ft = torch_mod, ft
        self.world = int(os.environ.get("WORLD_SIZE", "1"))
        self.rank = int(os.environ.get("RANK", "0"))
        p = ft.infer_params
        if frame_num is not None:
            # Shorter chunks cut the audio wait and step time but are outside the vendor's trained setting:
            # an experiment to measure, not a default.
            if not valid_frame_num(frame_num, p["motion_frames_num"]):
                raise ValueError(f"frame_num must be 4k+1 and > {p['motion_frames_num']}, got {frame_num}")
            p["frame_num"] = frame_num
        if p["sample_rate"] != SR or p["tgt_fps"] != FPS:
            raise ValueError(f"FlashTalk params {p['sample_rate']} Hz / {p['tgt_fps']} fps; worker needs {SR}/{FPS}")
        self.pipe = ft.get_pipeline(world_size=self.world, ckpt_dir=str(ckpt), wav2vec_dir=str(wav2vec),
                                    cpu_offload=cpu_offload)
        ft.get_base_data(self.pipe, input_prompt=prompt, cond_image=str(image), base_seed=seed)
        self.motion = p["motion_frames_num"]
        self.slice = p["frame_num"] - self.motion
        self.a_end = p["cached_audio_duration"] * FPS
        self.a_start = self.a_end - p["frame_num"]
        n = SR * p["cached_audio_duration"]
        self.dq = deque([0.0] * n, maxlen=n)
        self.height, self.width = p["height"], p["width"]
        self._dist = dist
        if self.world > 1 and self._dist is None:
            import torch.distributed as dist_mod  # noqa: PLC0415  (process group is created by get_pipeline)
            self._dist = dist_mod
        self.load_s = round(time.time() - t0, 1)
        # Followers get their warm-up steps from rank 0's broadcasts, so only rank 0 drives it.
        self.warm_s = self.step_s = 0.0
        self.sample = None
        if self.rank != 0:
            return
        t1 = time.time()
        for _ in range(warm_steps):  # first calls allocate/tune kernels; never inside a call
            self.step(np.zeros(self.slice * SPF, np.float32))
        self.warm_s = round(time.time() - t1, 1)
        t2 = time.time()
        self.sample = self.step(np.zeros(self.slice * SPF, np.float32))[-1]
        self.step_s = round(time.time() - t2, 3)
        _log(f"FlashTalk x{self.world} GPU: load {self.load_s}s, warm-up {self.warm_s}s, step {self.step_s}s for "
             f"{self.slice} frames ({self.slice / max(self.step_s, 1e-6):.1f} fps), {self.width}x{self.height}")

    # -- multi-GPU lockstep -------------------------------------------------------------------------------------
    def _broadcast(self, cmd: int, audio: np.ndarray | None) -> np.ndarray | None:
        """Rank 0 sends (cmd, audio); other ranks receive it. Returns the audio for CMD_STEP."""
        t = self.torch
        dev = getattr(self.pipe, "device", "cuda")
        head = t.tensor([cmd], dtype=t.int64, device=dev)
        self._dist.broadcast(head, src=0)
        if int(head.item()) != CMD_STEP:
            return None
        buf = (t.from_numpy(np.ascontiguousarray(audio, np.float32)).to(dev) if self.rank == 0
               else t.empty(self.slice * SPF, dtype=t.float32, device=dev))
        self._dist.broadcast(buf, src=0)
        return buf.cpu().numpy()

    def follow(self) -> None:
        """Ranks 1..N-1: mirror rank 0's steps until it stops."""
        while True:
            audio = self._broadcast(CMD_STOP, None)
            if audio is None:
                return
            self._local_step(audio)

    def stop(self) -> None:
        if self.world > 1 and self.rank == 0:
            self._broadcast(CMD_STOP, None)

    # -- one chunk ------------------------------------------------------------------------------------------------
    def step(self, audio: np.ndarray) -> np.ndarray:
        """audio: float32, slice*SPF samples -> uint8 BGR frames (slice, H, W, 3) for exactly that audio."""
        audio = np.asarray(audio, np.float32)
        if audio.shape != (self.slice * SPF,):
            raise ValueError(f"step needs {self.slice * SPF} samples, got {audio.shape}")
        if self.world > 1:
            audio = self._broadcast(CMD_STEP, audio)
        return self._local_step(audio)

    def _local_step(self, audio: np.ndarray) -> np.ndarray:
        self.dq.extend(audio.tolist())
        emb = self.ft.get_audio_embedding(self.pipe, np.array(self.dq, dtype=np.float32), self.a_start, self.a_end)
        video = self.ft.run_pipeline(self.pipe, emb)[self.motion:]  # (T, H, W, 3) RGB 0..255 float
        self.torch.cuda.synchronize()
        return video.cpu().numpy()[..., ::-1].astype(np.uint8)
