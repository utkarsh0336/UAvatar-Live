"""Makes clips with the whole Wan2.2 I2V A14B on a large rented card: not 4 bit, 20 steps with guidance instead of four with the add-on (the owner's decision of
27 December 2026: some clips of the 4 bit way look robotic). The same lines of JSON as clips_program.py, so trainer/steps/clips.py does not know the difference:

    {"text": "...", "first": "in/a.png", "last": "in/b.png", "frames": 81, "size": 640, "seed": 1, "to": "out/raw.npy", "window": [l, t, r, b]}   → {"seconds", "memory_gb", "spent"}

trainer/tools.py takes this program instead of the other one when TRAINER_CLIPS=full (on Modal). It needs about 75 GB of graphics memory: both halves of the model
stay on the card, in 16 bit. Only the window in which he moves is made; around it the green wall goes on, as in clips_program.py.

TRAINER_CLIPS_STAND_IN=1: the same way with a tiny model of random numbers, on the processor, 5 pictures and 2 steps. For practice only: it proves the way, never a clip.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "TOKENIZERS_PARALLELISM": "false"}  # transformers 5 would fetch a layer of the reader of the text from the internet (step a, Modal, 27 December)
import numpy as np
from PIL import Image

try:
    import torch
except ModuleNotFoundError:  # the tests of the service read the parts without the model; this program itself always runs with torch
    torch = None

STEPS, GUIDE = 20, 3.5  # always these: "steps" of a job is the folder of the 4-bit program for going on after a power cut, never a number here. The makers: 40 steps and 3.5 for both halves (Wan2.2 configs/wan_i2v_A14B.py); the owner wants 20
# The makers' own words against what nobody wants in a clip (Wan2.2, wan/configs/shared_config.py, sample_neg_prompt), word for word
AGAINST = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，"
           "毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")
GREEN = (0, 0xB1, 0x40)
OFF = 4  # pixels at the edge of a window that are not kept, as in clips_program.py
STAND_IN = os.environ.get("TRAINER_CLIPS_STAND_IN") == "1"
CARD = "cpu" if STAND_IN or torch is None or not torch.cuda.is_available() else "cuda"
# Larger inside the model: at 640 a hand is three of its tokens wide and the stylus less than one. The poses are 960, so it works at 1.5 times the job's size and every
# finished picture is made small again with an area filter: what comes after (finish.py, held.py, the joins, the player) gets 640 as before.
LARGER = os.environ.get("TRAINER_CLIPS_LARGER", "1") != "0"
BIG, MOST = 1.5, 960


def _plain_text(kind: str = "pipeline_wan_i2v") -> None:
    """The pipeline cleans the sentence with the package ftfy, which the environment of the clips does not have (its own program never needed it). Our sentences are
    plain English: only entities and spaces are cleaned, as the pipeline does after ftfy."""
    import html
    import importlib
    import re

    wan = importlib.import_module(f"diffusers.pipelines.wan.{kind}")
    wan.basic_clean = lambda text: html.unescape(html.unescape(text)).strip()
    wan.prompt_clean = lambda text: re.sub(r"\s+", " ", wan.basic_clean(text)).strip()


def pipeline(model: Path):
    """Each part goes straight from the disk to the card, in 16 bit; the pages of the model are 32 bit, and the main memory never holds it as a whole."""
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanTransformer3DModel
    _plain_text()
    from transformers import UMT5EncoderModel

    if STAND_IN:
        return stand_in(model)
    halves = [WanTransformer3DModel.from_pretrained(model / name, torch_dtype=torch.bfloat16, device_map=CARD) for name in ("transformer", "transformer_2")]
    reader = UMT5EncoderModel.from_pretrained(model / "text_encoder", torch_dtype=torch.bfloat16, device_map=CARD)
    vae = AutoencoderKLWan.from_pretrained(model / "vae", torch_dtype=torch.float32).to(CARD)  # the makers decode in 32 bit
    return WanImageToVideoPipeline.from_pretrained(model, transformer=halves[0], transformer_2=halves[1], text_encoder=reader, vae=vae, torch_dtype=torch.bfloat16)


def stand_in(model: Path):
    """The parts of the real pipeline with the settings of Wan2.2 A14B, but tiny and of random numbers. The reader of the text and the scheduler are the real ones."""
    from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanImageToVideoPipeline, WanTransformer3DModel
    from transformers import AutoTokenizer, UMT5Config, UMT5EncoderModel
    _plain_text()

    torch.manual_seed(0)
    half = dict(patch_size=(1, 2, 2), num_attention_heads=2, attention_head_dim=12, in_channels=36, out_channels=16, text_dim=32, freq_dim=256, ffn_dim=32, num_layers=2,
                cross_attn_norm=True, qk_norm="rms_norm_across_heads", rope_max_seq_len=1024)  # as long as the real one: the window is up to 40 patches high
    halves = [WanTransformer3DModel(**half).eval() for _ in range(2)]
    vae = AutoencoderKLWan(base_dim=3, z_dim=16, dim_mult=[1, 1, 1, 1], num_res_blocks=1, temperal_downsample=[False, True, True]).eval()
    reader = UMT5EncoderModel(UMT5Config(d_model=32, d_ff=37, num_layers=2, num_heads=4, vocab_size=256384, d_kv=8, relative_attention_num_buckets=8)).eval()
    words = AutoTokenizer.from_pretrained(model / "tokenizer")
    when = UniPCMultistepScheduler.from_pretrained(model / "scheduler")
    return WanImageToVideoPipeline(tokenizer=words, text_encoder=reader, vae=vae, scheduler=when, transformer=halves[0], transformer_2=halves[1], boundary_ratio=0.9,
                                   image_encoder=None, image_processor=None)


def picture(file: str, size: int) -> Image.Image:
    """A cut-out in front of the green wall, as clips_program.py makes it."""
    with Image.open(file) as p:
        cut = p.convert("RGBA")
    wall = Image.new("RGBA", cut.size, (*GREEN, 255))
    wall.alpha_composite(cut)
    return wall.convert("RGB").resize((size, size), Image.BICUBIC)


def whole(clip: np.ndarray, size: int, window: list[int]) -> np.ndarray:
    """number x height x width x 3 of the window → of the whole picture: around the window the wall goes on as it is near its edge (clips_program.whole)."""
    left, top, right, bottom = window
    cut = [OFF * (edge > 0) for edge in (left, size - right, top, size - bottom)]
    clip = clip[:, cut[2]:clip.shape[1] - cut[3], cut[0]:clip.shape[2] - cut[1]]
    return np.pad(clip, ((0, 0), (top + cut[2], size - bottom + cut[3]), (left + cut[0], size - right + cut[1]), (0, 0)), mode="edge")


def inside(size: int, window: list[int], larger: bool = True) -> tuple[int, list[int]]:
    """The size at which the model works and the window in it: 1.5 times the job's, the window outwards to multiples of 16, never beyond 960."""
    if not larger:
        return size, list(window)
    work = min(MOST, math.ceil(size * BIG / 16) * 16)
    k = work / size
    left, top, right, bottom = window
    return work, [int(left * k) // 16 * 16, int(top * k) // 16 * 16, min(work, math.ceil(right * k / 16) * 16), min(work, math.ceil(bottom * k / 16) * 16)]


def smaller(clip: np.ndarray, size: int) -> np.ndarray:
    """Every picture to the size of the job, each new pixel the mean of the area it covers."""
    if clip.shape[1] == size and clip.shape[2] == size:
        return clip
    return np.stack([np.asarray(Image.fromarray(f).resize((size, size), Image.BOX)) for f in clip])


class Clips:
    WAYS = ((True, False), (True, True), (False, False))  # (at 1.5 times the size, the reader of the text leaves the card): each when the one before did not fit
    STEPS = STEPS

    def __init__(self, model: Path) -> None:
        began = time.monotonic()
        self.pipe = self.pipeline(model)
        self.pipe.set_progress_bar_config(disable=True)
        self.load = round(time.monotonic() - began, 1)

    def pipeline(self, model: Path):
        return pipeline(model)

    def asked(self, m: dict, first: Image.Image, last: Image.Image, box: tuple[int, int, int, int], work: int, many: int) -> dict:
        """What the model gets besides the words: clips_led_program.py gives more."""
        return {"image": first, "last_image": last, "guidance_scale": GUIDE, "guidance_scale_2": GUIDE}

    def make(self, m: dict) -> dict:
        began = time.monotonic()
        if CARD == "cuda":
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
        size = m["size"]
        window = m.get("window") or [0, 0, size, size]
        if m["frames"] % 4 != 1 or any(edge % 16 for edge in (size, *window)):
            raise ValueError("A clip has 4 times something plus 1 pictures, and its size is 16 times something")
        # at 640 the card held 72 to 74 of 96 GB. If 960 does not fit: the reader of the text leaves the card after reading and the pictures are decoded in tiles; then 640
        ways = self.WAYS if LARGER and m.get("larger", True) else self.WAYS[-1:]
        said = []
        for n, (big, leaves) in enumerate(ways):
            try:
                clip, made_at = self._made(m, size, window, big, leaves)
                break
            except Exception as e:  # noqa: BLE001 - the card's memory, or the reader that left it: the next way, the last one says what broke
                if n == len(ways) - 1 or not (leaves or _out_of_memory(e)):
                    raise
                said.append(f"{'reader away, tiles' if leaves else 'as it is'} at {inside(size, window, big)[0]}: {type(e).__name__}")
                if CARD == "cuda":
                    torch.cuda.empty_cache()
        np.save(m["to"], smaller(clip, size))
        gb = torch.cuda.max_memory_reserved() / 2**30 if CARD == "cuda" else 0
        return {"seconds": round(time.monotonic() - began, 1), "memory_gb": round(gb, 2), "made_at": made_at, "spent": {"load": self.load, "steps": self.STEPS, "not_fitted": said}}

    def _made(self, m: dict, size: int, window: list[int], big: bool, leaves: bool) -> tuple[np.ndarray, int]:
        """The clip at the size the model works at, the whole picture: number x work x work x 3, and that size."""
        work, (left, top, right, bottom) = inside(size, window, big)
        first, last = (picture(m[k], work).crop((left, top, right, bottom)) for k in ("first", "last"))
        p, words, reader = self.pipe, {"prompt": m["text"], "negative_prompt": AGAINST}, None
        try:
            if leaves:
                embeds, against = p.encode_prompt(prompt=m["text"], negative_prompt=AGAINST, do_classifier_free_guidance=True, num_videos_per_prompt=1, max_sequence_length=512,
                                                  device=p.text_encoder.device)
                words, reader = {"prompt_embeds": embeds, "negative_prompt_embeds": against}, p.text_encoder
                p.text_encoder = None  # the pipeline takes its place from its first part: without the reader that is the card
                embeds, against = (e.to(CARD) if hasattr(e, "to") else e for e in (embeds, against))  # a reader that waits on the processor has read there
                reader.to("cpu")
                if hasattr(p.vae, "enable_tiling"):
                    p.vae.enable_tiling()
                if CARD == "cuda":
                    torch.cuda.empty_cache()
            many = 5 if STAND_IN else m["frames"]
            made = p(**self.asked(m, first, last, (left, top, right, bottom), work, many), **words, height=bottom - top, width=right - left, num_frames=many,
                     num_inference_steps=2 if STAND_IN else self.STEPS, generator=torch.Generator("cpu").manual_seed(m["seed"]), output_type="np").frames[0]
        finally:
            if reader is not None:
                p.text_encoder = reader.to(CARD)
                if hasattr(p.vae, "disable_tiling"):
                    p.vae.disable_tiling()
        if not np.isfinite(made).all():
            raise ValueError("The clip is broken: it has places without a colour")
        clip = (np.clip(made, 0, 1) * 255).round().astype(np.uint8)
        if STAND_IN:  # random numbers cannot be cut out: what goes on is the first picture fading into the last, so that the rest of the way runs. Never a clip.
            ends = [np.asarray(e, dtype=np.float32) for e in (first, last)]
            clip = np.stack([(ends[0] * (1 - t) + ends[1] * t).round().astype(np.uint8) for t in np.linspace(0, 1, 5)])  # 5 pictures: the finishing on a processor is slow
        return whole(clip, work, [left, top, right, bottom]), work


def _out_of_memory(e: Exception) -> bool:
    return torch is not None and isinstance(e, torch.cuda.OutOfMemoryError) or "out of memory" in str(e).lower()


def main(make, answer) -> None:
    torch.set_grad_enabled(False)
    clips = make()
    answer({"ready": True, "gpu": torch.cuda.get_device_name(0) if CARD == "cuda" else "stand-in on the processor"})
    for line in sys.stdin:
        try:
            out = clips.make(json.loads(line))
        except torch.cuda.OutOfMemoryError:
            out = {"problem": "The graphics memory is not enough"}
        except Exception as e:  # one bad clip must not end the program
            import traceback

            traceback.print_exc()  # into the log of the container
            where = traceback.extract_tb(e.__traceback__)[-1]
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0] + f" ({Path(where.filename).name}, line {where.lineno})"}
        if CARD == "cuda":
            torch.cuda.empty_cache()
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(lambda: Clips(Path(sys.argv[1])), lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
