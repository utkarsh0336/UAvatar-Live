"""Makes a clip whose movement a real adult has shown: Wan2.2-VACE-Fun-A14B gets the first picture, the last picture, and between them the coloured sticks of steps/lead.py. The same
lines of JSON as clips_full_program.py, and one more: "poses": a file with number x size x size x 3.

NEVER TRIED WITH THE REAL MODEL (1 January 2027). Written from the pages of its makers and of diffusers: the mask is black where a picture is given and stays, white where the model
makes one; steps and strength are first guesses. The pages of the makers say 50 steps, strength 5, a shift of 12 and the change between the two halves at 0.875.

The two halves are 69 GB in 16 bit. With the reader of the text (11 GB) there is no room to work on a card of 96 GB, so the reader always leaves the card after reading, and the
pictures are decoded in tiles. Reader, packer of the pictures and the list of words are those of the whole Wan2.2 (clips-full), which are the same ones.

TRAINER_CLIPS_STAND_IN=1: the same way with a tiny model of random numbers on the processor, as in clips_full_program.py: it proves the way, never a clip.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO"}  # nothing from the internet, as clips_full_program.py sets it too

import numpy as np
from PIL import Image

import clips_full_program as full  # beside this file
from clips_names import VIDEO, renamed

torch = full.torch
STEPS, GUIDE, SHIFT, CHANGE = 30, 5.0, 12.0, 0.875
GREY = (128, 128, 128)
# Their files have the names of the original Wan; the two that only VACE has come after the common ones
NAMES = [*VIDEO, (r"\bbefore_proj\.", "proj_in."), (r"\bafter_proj\.", "proj_out.")]
SHAPE = dict(patch_size=(1, 2, 2), num_attention_heads=40, attention_head_dim=128, in_channels=16, out_channels=16, text_dim=4096, freq_dim=256, ffn_dim=13824, num_layers=40,
             cross_attn_norm=True, qk_norm="rms_norm_across_heads", eps=1e-6, added_kv_proj_dim=None, vace_layers=[0, 5, 10, 15, 20, 25, 30, 35], vace_in_channels=96)


def half(file: Path):
    """One of the two halves, each number straight from the disk to the card. `strict`: a name that does not fit ends the program at once, before it costs hours."""
    from accelerate import init_empty_weights
    from diffusers import WanVACETransformer3DModel
    from safetensors import safe_open

    with init_empty_weights():
        made = WanVACETransformer3DModel(**SHAPE)
    exact = tuple(getattr(made, "_keep_in_fp32_modules", None) or ())
    with safe_open(file, "pt", device=full.CARD) as there:
        weights = {(name := renamed(old, NAMES)): there.get_tensor(old).to(torch.float32 if any(e in name for e in exact) else torch.bfloat16) for old in there.keys()}
    made.load_state_dict(weights, strict=True, assign=True)
    return made.to(full.CARD).eval()


def pipeline(led: Path, whole: Path):
    from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanVACEPipeline
    from transformers import AutoTokenizer, UMT5EncoderModel
    full._plain_text("pipeline_wan_vace")
    if full.STAND_IN:
        return stand_in(whole)
    halves = [half(led / name / "diffusion_pytorch_model.safetensors") for name in ("high_noise_model", "low_noise_model")]
    reader = UMT5EncoderModel.from_pretrained(whole / "text_encoder", torch_dtype=torch.bfloat16)  # on the processor: it comes to the card only to read
    vae = AutoencoderKLWan.from_pretrained(whole / "vae", torch_dtype=torch.float32).to(full.CARD)
    return WanVACEPipeline(tokenizer=AutoTokenizer.from_pretrained(whole / "tokenizer"), text_encoder=reader, vae=vae, transformer=halves[0], transformer_2=halves[1], boundary_ratio=CHANGE,
                           scheduler=UniPCMultistepScheduler.from_pretrained(whole / "scheduler", flow_shift=SHIFT))


def stand_in(whole: Path):
    """Tiny, of random numbers, with the shape of the real one. The reader of the text is tiny too; the list of words and the scheduler are the real ones."""
    from diffusers import UniPCMultistepScheduler, WanVACEPipeline, WanVACETransformer3DModel

    other = full.stand_in(whole)
    torch.manual_seed(0)
    small = SHAPE | dict(num_attention_heads=2, attention_head_dim=12, text_dim=32, ffn_dim=32, num_layers=2, vace_layers=[0, 1])
    halves = [WanVACETransformer3DModel(**small).eval() for _ in range(2)]
    return WanVACEPipeline(tokenizer=other.tokenizer, text_encoder=other.text_encoder, vae=other.vae, transformer=halves[0], transformer_2=halves[1], boundary_ratio=CHANGE,
                           scheduler=UniPCMultistepScheduler.from_pretrained(whole / "scheduler", flow_shift=SHIFT))


def given(first: Image.Image, last: Image.Image, poses: list[Image.Image]) -> tuple[list[Image.Image], list[Image.Image]]:
    """What VACE sees and its mask: the two pictures stay as they are (black), between them are the sticks, and there it makes the pictures (white)."""
    keep, make = Image.new("L", first.size, 0), Image.new("L", first.size, 255)
    return [first, *poses[1:-1], last], [keep, *[make] * (len(poses) - 2), keep]


class Led(full.Clips):
    WAYS = ((True, True), (False, True))  # the reader of the text always leaves the card
    STEPS = STEPS

    def __init__(self, led: Path, whole: Path) -> None:
        self.folders = led, whole
        super().__init__(led)

    def pipeline(self, model: Path):
        return pipeline(*self.folders)

    def asked(self, m: dict, first: Image.Image, last: Image.Image, box: tuple[int, int, int, int], work: int, many: int) -> dict:
        poses = np.load(m["poses"])
        poses = [Image.fromarray(poses[n]).resize((work, work), Image.BICUBIC).crop(box) for n in np.linspace(0, len(poses) - 1, many).round().astype(int)]
        video, mask = given(first, last, poses)
        return {"video": video, "mask": mask, "conditioning_scale": 1.0, "guidance_scale": GUIDE, "guidance_scale_2": GUIDE}


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    full.main(lambda: Led(Path(sys.argv[1]), Path(sys.argv[2])), lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
