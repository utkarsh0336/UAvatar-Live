"""The two engines of the face server. Each takes 1.12 seconds of sound and gives the 28 pictures for it, in one unbroken movement.

`FlashHead` is SoulX-FlashHead with Model_Pro. Model_Lite is never used: a part of it is for research only. `Drawn` is for the tests: the starting picture with a bar for the
loudness; no face moves there. Changed from benchmark/flashhead/pod/fh_stream_server.py of this repository. New: another starting picture while he speaks, and the ways to
save memory on a small card. This runs in an environment of its own (trainer/requirements-face.txt) and knows nothing of the rest of the module.
"""
from __future__ import annotations

import contextlib
import functools
import json
import os
import sys
import time
import types
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

RATE, PER_SECOND, SIDE = 16000, 25, 512
STEP = RATE // PER_SECOND  # of sound for one picture
WARM = 3  # steps before the first lesson: the first two are compiled


class Drawn:
    name, many = "drawn pictures for the tests", 28

    def __init__(self) -> None:
        self.pictures: dict[str, np.ndarray] = {}
        self.now = ""

    def warm(self) -> None:
        pass

    def anew(self, mood: str, picture: Image.Image) -> None:
        self.pictures, self.now = {}, ""
        self.take(mood, picture)

    def take(self, mood: str, picture: Image.Image) -> None:
        self.pictures[mood] = np.asarray(picture.convert("RGB").resize((SIDE, SIDE)))
        self.now = self.now or mood

    def same(self, mood: str, first: str) -> None:
        self.pictures[mood] = self.pictures[first]

    def mood(self, mood: str) -> None:
        self.now = mood if mood in self.pictures else self.now

    def step(self, sound: np.ndarray) -> np.ndarray:
        out = np.repeat(self.pictures[self.now][None], self.many, axis=0).copy()
        for picture, part in zip(out, sound.reshape(self.many, STEP)):
            picture[SIDE - 1 - int(400 * min(1.0, float(np.sqrt((part**2).mean())) * 3)):, :20] = 255
        return out


def _setting_of_vllm(on: bool = True, device: str = "auto"):
    """The 8 bit is a part of vLLM, and its parts are only made while a setting of vLLM is there, as in vLLM's own tests of single parts (default_vllm_config).
    Without it the first run on a card, 29 December 2026, ended while the network was loaded. `device`: "cpu" where there is no card."""
    if not on:
        return contextlib.nullcontext()
    from vllm.config import DeviceConfig, VllmConfig, set_current_vllm_config

    return set_current_vllm_config(VllmConfig(device_config=DeviceConfig(device=device)))


def try_8_bit(model: Path) -> dict:
    """For practice without a card: makes one multiplication of the makers' 8 bit, as the loading does. Nothing is multiplied in 8 bit here: that needs the card."""
    sys.path.insert(0, str(model / "code"))
    import torch
    from flash_head.fp8_gemm import FP8Linear

    with _setting_of_vllm(device="cpu"):
        one = FP8Linear(torch.nn.Linear(8, 8))
    return {"made": type(one).__name__, "way": one._fp8_linear_op.preferred_backend}


def _not_needed() -> None:
    """The code names packages that only several cards together or the search for a face in a photo need. Here empty ones stand in."""
    empty = {"xfuser.core.distributed": ("get_sequence_parallel_rank", "get_sequence_parallel_world_size", "get_sp_group"), "xfuser.core.long_ctx_attention": ("xFuserLongContextAttention",)}
    for name in ("xfuser", "xfuser.core", *empty, "mediapipe"):
        module = sys.modules[name] = types.ModuleType(name)
        module.__path__ = []
        for what in empty.get(name, ()):
            setattr(module, what, None)


class FlashHead:
    name = "SoulX-FlashHead-1.3B Model_Pro"

    def __init__(self, model: Path, ear: Path, seed: int = 42, live: bool = True, compile: bool | None = None, fast: str = "") -> None:
        """`live`: everything stays on the card and is compiled for it, which takes a minute or two. Else the network waits in the main memory while pictures are unpacked.
        `fast`: the faster way of the makers: "all", or "no-fp8" without the multiplications in 8 bit. "": without it. Which one a lesson gets: ways.py."""
        if fast not in ("", "all", "no-fp8"):
            raise ValueError(f"There is no faster way “{fast}”")
        began, code = time.time(), model / "code"
        os.environ["FLASHHEAD_LOSSY_ACCEL"] = "1" if fast else "0"  # the code reads it once, while it is imported
        _not_needed()
        os.chdir(code)  # it reads flash_head/configs/infer_params.yaml from the folder in which it runs
        sys.path.insert(0, str(code))
        import torch
        from flash_head.src.pipeline import flash_head_pipeline as made

        made.COMPILE_MODEL = made.COMPILE_VAE = live if compile is None else compile  # compiling takes a minute or two: a short test leaves it out
        made.USE_FP8_GEMM = fast == "all"
        made.get_cond_image_dict = lambda pictures, crop: pictures  # they come as pictures, not as files
        match, network = made.match_and_blend_colors_torch, made.WanModelAudioProject
        # In 16 bit this turns an even wall green by 4 steps of 255 and lets the light flicker, because colours are rounded to a few coarse values. In 32 bit nothing moves.
        made.match_and_blend_colors_torch = lambda pictures, start, much: match(pictures.float(), start.float(), much)
        network.from_pretrained = functools.partial(network.from_pretrained, torch_dtype=torch.bfloat16)  # 3 GB, not 6
        from flash_head import inference
        from flash_head.utils.utils import resize_and_centercrop

        self.torch, self.inference, self._fit, self.seed, self.live = torch, inference, resize_and_centercrop, seed, live
        with _setting_of_vllm(fast == "all"):
            self.pipe = inference.get_pipeline(world_size=1, ckpt_dir=str(model), model_type="pro", wav2vec_dir=str(ear))
        encode = self.pipe.vae.encode
        self.pipe.vae.encode = lambda pictures: encode(pictures.to(self.pipe.param_dtype))
        p = inference.get_infer_params()
        if (p["sample_rate"], p["tgt_fps"], p["height"], p["width"]) != (RATE, PER_SECOND, SIDE, SIDE):
            raise RuntimeError("This version of FlashHead has another rate or size than this server.")
        self.motion = p["motion_frames_num"]
        self.many = p["frame_num"] - self.motion
        self.end = p["cached_audio_duration"] * PER_SECOND
        self.begin = self.end - p["frame_num"]
        self.heard = deque([0.0] * (RATE * p["cached_audio_duration"]), maxlen=RATE * p["cached_audio_duration"])
        self.first = True
        network, whole = getattr(self.pipe.model, "_orig_mod", self.pipe.model), type(self.pipe.model).__name__
        self.fast = {"asked": fast, "fp8": sum(type(m).__name__ == "FP8Linear" for m in network.modules()), "cudnn_benchmark": bool(torch.backends.cudnn.benchmark), "compiled": whole != type(network).__name__,
                     "fused": bool(fast) and bool(sys.modules[type(network).__module__].FUSED_RMSNORM_ROPE_AVAILABLE)}  # what is really in use, not what was asked for
        if not live:
            self._take_turns()
        self.seconds_to_load = round(time.time() - began, 1)

    def _take_turns(self) -> None:
        """For a card of 8 GB: the network goes into the main memory while the pictures are unpacked and the last ones are packed again."""
        pipe, torch, decode, encode = self.pipe, self.torch, self.pipe.vae.decode, self.pipe.vae.encode

        def unpack(latent):
            pipe.model.to("cpu")
            torch.cuda.empty_cache()
            try:
                return decode(latent)
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                pipe.vae.use_tiling = True  # in pieces of 256 pixels: slower, and much smaller
                return decode(latent)

        def pack(pictures):
            out = encode(pictures)
            torch.cuda.empty_cache()
            pipe.model.to(pipe.device)
            return out

        pipe.vae.decode, pipe.vae.encode = unpack, pack

    def take(self, mood: str, picture: Image.Image) -> None:
        """The starting picture of a mood. The first one also sets the size, the four steps and the seed."""
        pipe = self.pipe
        if self.first:
            self.inference.get_base_data(pipe, {mood: picture.convert("RGB")}, self.seed, False)
            self.first = False
            return
        with self.torch.no_grad():
            seen = (self._fit(picture.convert("RGB"), (SIDE, SIDE)).to(pipe.device, dtype=pipe.param_dtype) / 255 - 0.5) * 2
            pipe.cond_image_tensor_dict[mood] = seen
            pipe.ref_img_latent_dict[mood] = pipe.vae.encode(seen.repeat(1, 1, pipe.frame_num, 1, 1))

    def warm(self) -> None:
        """Everything is compiled before the first lesson, with a picture of nobody: even colours have no spread, and the matching of the colours divides by it."""
        across, down = np.meshgrid(np.linspace(40, 215, SIDE), np.linspace(40, 215, SIDE))
        self.take("warm", Image.fromarray(np.dstack((across, down, (across + down) / 2)).astype(np.uint8)))
        for _ in range(WARM):
            self.step(np.zeros(self.many * STEP, np.float32))

    def anew(self, mood: str, picture: Image.Image) -> None:
        """Forgets every sound and movement, as at the beginning: what was made to warm up is not in the film."""
        self.heard.extend([0.0] * self.heard.maxlen)
        self.first = True
        self.take(mood, picture)

    def same(self, mood: str, first: str) -> None:
        for made in (self.pipe.cond_image_tensor_dict, self.pipe.ref_img_latent_dict):
            made[mood] = made[first]

    def mood(self, mood: str) -> None:
        """From the next pictures on. The movement goes on (latent_motion_frames stay), so there is no jump; its own `reset_person_name` would begin anew."""
        if mood in self.pipe.ref_img_latent_dict:
            self.pipe.ref_img_latent = self.pipe.ref_img_latent_dict[mood]
            self.pipe.original_color_reference = self.pipe.cond_image_tensor_dict[mood]

    def step(self, sound: np.ndarray) -> np.ndarray:
        """`sound`: float, 1.12 seconds. The pictures for exactly this sound, RGB."""
        self.heard.extend(sound.tolist())
        words = self.inference.get_audio_embedding(self.pipe, np.array(self.heard, dtype=np.float32), self.begin, self.end)
        return self.inference.run_pipeline(self.pipe, words)[self.motion:].round().cpu().numpy().astype(np.uint8)


if __name__ == "__main__":  # python engine.py <folder of live-face>: only practice of the 8 bit (trainer/gpu/fast.py)
    print(json.dumps(try_8_bit(Path(sys.argv[1]).resolve())), flush=True)
