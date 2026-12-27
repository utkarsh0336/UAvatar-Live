"""Makes clips from a first and a last picture with Wan2.2 I2V A14B in four steps, in a Python of its own (envs/clips), never in the service. One JSON line in, one out:

    {"text": "...", "first": "in/a.png", "last": "in/b.png", "frames": 81, "size": 640, "seed": 1, "to": "out/raw.npy"}   → {"seconds": 1500.0, "memory_gb": 5.2, ...}

"window": [left, top, right, bottom] is the part of the picture in which something happens. Only this part is made, just as sharp, and around it stays the green wall.

The model has two parts with 14 billion numbers each, one for the rough picture and one for the fine one. No part is ever loaded as a whole: each has 40 equal layers, and
one layer after the other comes from the disk to the card, gets the add-on for four steps, works, and makes room for the next one. This costs seconds for a clip that takes
minutes, needs almost no main memory, and the add-on is counted in exactly instead of being rounded to 4 bit again. The reader of the text works the same way. What it makes
of a text is kept beside the model: all texts come from fixed lists.

It works without the internet. The pictures come out as they are, without loss: number x height x width x 3, 16 a second.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
import gguf
import numpy as np
import torch
from diffusers import AutoencoderKLWan, WanTransformer3DModel
from diffusers.quantizers.gguf.utils import dequantize_functions
from clips_names import ROUGH, TEXT, VIDEO, addon_names, noise, renamed  # beside this file
from PIL import Image
from safetensors import safe_open

WORDS = 512  # so long is every text for the model, the rest is empty
GREEN = (0, 0xB1, 0x40)
CARD = "cuda"
PLAIN = {gguf.GGMLQuantizationType.F32, gguf.GGMLQuantizationType.F16}
EXACT = ("scale_shift_table", "norm1", "norm2", "norm3", "time_embedder")  # these stay in 32 bit, as in the original
PIECE = 4096  # so many places of a clip go through a layer at once, wherever no place has to see another one


class Weights:
    """A model on the disk. Each weight is read when its turn comes. Not as a mapped file: Windows would keep all of it in the main memory."""

    def __init__(self, file: Path, rules: list[tuple[str, str]], addon: Path | None = None) -> None:
        self.file, self.tensors = file, {renamed(t.name, rules): t for t in gguf.GGUFReader(file).tensors}
        self.addon = safe_open(addon, "pt") if addon else None
        self.changes = set(self.addon.keys()) if addon else set()
        self.reads, self.read = ThreadPoolExecutor(1), {}

    def ahead(self, before: str) -> None:
        """Reads the weights of the next layer from the disk while the card is still at work with this one."""
        for name, t in self.tensors.items():
            if name.startswith(before):
                self.read[name] = self.reads.submit(self._load, t)

    def _load(self, t: gguf.ReaderTensor) -> np.ndarray:
        return np.fromfile(self.file, t.data.dtype, t.data.size, offset=t.data_offset).reshape(t.data.shape)

    def rows(self, name: str, rows: torch.Tensor | None = None) -> torch.Tensor:
        t = self.tensors[name]
        there = self.read.pop(name, None)
        data = torch.from_numpy(there.result() if there else self._load(t) if rows is None else t.data[rows.numpy()]).to(CARD)
        if t.tensor_type in PLAIN:
            return data.float()
        block, size = gguf.GGML_QUANT_SIZES[t.tensor_type]
        shape = (*data.shape[:-1], data.shape[-1] // size * block)
        return dequantize_functions[t.tensor_type](data.view(torch.uint8).reshape(-1, size), block, size).reshape(shape).float()

    def get(self, name: str, shape: torch.Size) -> torch.Tensor:
        weight = self.rows(name).reshape(shape)
        up, down, change = (f"diffusion_model.{n}" if n else "" for n in addon_names(self.tensors[name].name))
        if up in self.changes:
            weight += self.addon.get_tensor(up).to(CARD, torch.float32) @ self.addon.get_tensor(down).to(CARD, torch.float32)
        if change in self.changes:
            weight += self.addon.get_tensor(change).to(CARD, torch.float32).reshape(shape)
        return weight

    def fill(self, part: torch.nn.Module, before: str, dtype: torch.dtype) -> None:
        """Gives a part of the model its weights, one after the other: so the old one goes before the next one comes."""
        for name, shape in [(name, p.shape) for name, p in part.named_parameters()]:  # not the old weights themselves: this list would keep them until its end
            if not name.startswith("blocks."):  # these come later, each when its turn comes
                holder, _, last = name.rpartition(".")
                weight = self.get(before + name, shape).to(torch.float32 if any(e in name for e in EXACT) else dtype)
                setattr(part.get_submodule(holder), last, torch.nn.Parameter(weight, requires_grad=False))


class Layers(torch.nn.Module):
    """Stands for all equal layers of a model. Only one is in the memory; it takes the weights of the next one when its turn comes."""

    def __init__(self, one: torch.nn.Module, weights: Weights, name: str, number: int, dtype: torch.dtype) -> None:
        super().__init__()
        self.one, self.weights, self.name, self.number, self.dtype = one, weights, name, number, dtype

    def forward(self, x: torch.Tensor, *more, **named) -> torch.Tensor:
        for n in range(self.number):
            self.weights.fill(self.one, f"{self.name}.{n}.", self.dtype)
            if n + 1 < self.number:
                self.weights.ahead(f"{self.name}.{n + 1}.")
            x = self.one(x, *more, **named)
        return x


OFF = 4  # pixels at the edge of a window that are not kept


class InPieces(torch.nn.Module):
    """A layer of the video model (WanTransformerBlock of diffusers) with the same result and less memory. Only the first part of a layer looks at all places of the clip at
    the same time. Everything else is done for some places after the other: at once it needs several copies of the whole clip in 32 bit, 0.7 GB each, and does not fit."""

    def __init__(self, layer: torch.nn.Module) -> None:
        super().__init__()
        self.layer = layer

    def named_parameters(self, *more, **named):
        return self.layer.named_parameters(*more, **named)

    def get_submodule(self, name: str) -> torch.nn.Module:
        return self.layer.get_submodule(name)

    def forward(self, x: torch.Tensor, said: torch.Tensor, when: torch.Tensor, turns: tuple[torch.Tensor, torch.Tensor]) -> torch.Tensor:
        """It writes into `x`."""
        layer, each, words = self.layer, self.layer.attn1, self.layer.attn2
        look, see = torch.nn.functional.scaled_dot_product_attention, lambda a, v: v.unflatten(2, (a.heads, -1)).transpose(1, 2)
        shift, scale, much, shift_2, scale_2, much_2 = (layer.scale_shift_table + when.float()).chunk(6, dim=1)
        pieces = [slice(n, n + PIECE) for n in range(0, x.shape[1], PIECE)]

        ask, key, value = (x.new_empty(1, each.heads, x.shape[1], x.shape[2] // each.heads) for _ in range(3))
        for p in pieces:
            part = (layer.norm1(x[:, p].float()) * (1 + scale) + shift).type_as(x)
            for to, made in ((ask, each.norm_q(each.to_q(part))), (key, each.norm_k(each.to_k(part)))):
                to[:, :, p] = turned(see(each, made), *(t[:, p].transpose(1, 2) for t in turns))
            value[:, :, p] = see(each, each.to_v(part))
        seen = look(ask, key, value)
        del ask, key, value
        for p in pieces:
            x[:, p] = (x[:, p].float() + each.to_out[0](seen[:, :, p].transpose(1, 2).flatten(2)) * much).type_as(x)
        del seen

        key, value = see(words, words.norm_k(words.to_k(said))), see(words, words.to_v(said))
        for p in pieces:
            part = look(see(words, words.norm_q(words.to_q(layer.norm2(x[:, p].float()).type_as(x)))), key, value)
            x[:, p] += words.to_out[0](part.transpose(1, 2).flatten(2))
            part = layer.ffn((layer.norm3(x[:, p].float()) * (1 + scale_2) + shift_2).type_as(x))
            x[:, p] = (x[:, p].float() + part.float() * much_2).type_as(x)
        return x


def turned(v: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """Where in the clip a place lies, as angles: each pair of numbers is turned by its own one."""
    a, b, out = v[..., 0::2], v[..., 1::2], torch.empty_like(v)
    out[..., 0::2] = a * cos[..., 0::2] - b * sin[..., 1::2]
    out[..., 1::2] = a * sin[..., 1::2] + b * cos[..., 0::2]
    return out


def in_layers(model: torch.nn.Module, name: str, weights: Weights, dtype: torch.dtype) -> None:
    """The model takes one thing in the place of its list of layers."""
    some = getattr(model, name)
    one = InPieces(some[0]) if name == "blocks" else some[0]
    setattr(model, name, torch.nn.ModuleList([Layers(one, weights, name, len(some), dtype)]))


class Reader:
    """The words of a text as numbers, once for each text."""

    def __init__(self, model: Path) -> None:
        self.model, self.kept = model, model / "texts"
        self.kept.mkdir(exist_ok=True)

    def read(self, text: str) -> torch.Tensor:
        self.keep([text])
        said = torch.from_numpy(np.load(self._file(text))).to(CARD, torch.bfloat16)
        return torch.cat([said, said.new_zeros(WORDS - len(said), said.shape[1])])[None]

    def _file(self, text: str) -> Path:
        return self.kept / f"{hashlib.sha256(text.encode()).hexdigest()[:24]}.npy"

    def keep(self, texts: list[str]) -> None:
        """Many at once take hardly longer than one: most of the time goes into reading the reader from the disk."""
        if new := [t for t in dict.fromkeys(texts) if not self._file(t).is_file()]:
            for text, said in zip(new, self._work(new)):
                part = self._file(text).with_suffix(".part.npy")
                np.save(part, said.cpu().numpy())
                os.replace(part, self._file(text))

    def _work(self, texts: list[str]) -> list[torch.Tensor]:
        from transformers import AutoTokenizer, UMT5Config
        from transformers.models.umt5.modeling_umt5 import UMT5Stack

        config = UMT5Config.from_pretrained(self.model / "text_encoder")
        config.is_decoder = config.use_cache = False
        config.num_layers = config.num_layers or 24
        with torch.device("meta"):
            stack = UMT5Stack(config).eval()
        weights = Weights(next(self.model.glob("umt5-xxl-encoder-*.gguf")), TEXT)
        words = AutoTokenizer.from_pretrained(self.model / "tokenizer")([" ".join(t.split()) for t in texts], padding=True, truncation=True, max_length=WORDS, return_tensors="pt")
        some = weights.rows("token_embd.weight", words.input_ids.flatten()).unflatten(0, words.input_ids.shape)
        in_layers(stack, "block", weights, torch.float32)
        weights.fill(stack.final_layer_norm, "final_layer_norm.", torch.float32)
        stack.embed_tokens = None
        said = stack(inputs_embeds=some, attention_mask=words.attention_mask.to(CARD)).last_hidden_state
        if not said.isfinite().all():
            raise ValueError("The text could not be read")
        return [s[m.bool()] for s, m in zip(said, words.attention_mask.to(CARD))]


class Clips:
    def __init__(self, model: Path) -> None:
        self.model, self.reader = model, Reader(model)
        self.vae = AutoencoderKLWan.from_pretrained(model / "vae", torch_dtype=torch.float16).eval()  # in 32 bit it needs more than 7 GB
        shape = (1, -1, 1, 1, 1)
        self.mean, self.spread = (torch.tensor(v).view(shape).cuda() for v in (self.vae.config.latents_mean, self.vae.config.latents_std))

    def part(self, name: str) -> WanTransformer3DModel:
        """The rough or the fine half of the model, without its layers."""
        with torch.device("meta"):
            net = WanTransformer3DModel.from_config(WanTransformer3DModel.load_config(self.model / "transformer")).eval()
        rope = type(net.rope)(net.config.attention_head_dim, net.config.patch_size, net.config.rope_max_seq_len)
        weights = Weights(next(self.model.glob(f"{name}Noise/*.gguf")), VIDEO, next(self.model.glob(f"*_{name.lower()}_noise_lora_*.safetensors")))
        weights.fill(net, "", torch.bfloat16)
        net.rope = rope.to(CARD)
        in_layers(net, "blocks", weights, torch.bfloat16)
        return net

    def given(self, first: torch.Tensor, last: torch.Tensor, frames: int) -> torch.Tensor:
        """What the model gets beside the noise: the two pictures at their places in an empty clip, and which places are filled."""
        clip = torch.zeros(1, 3, frames, *first.shape[1:], device="cuda", dtype=self.vae.dtype)
        clip[:, :, 0], clip[:, :, -1] = first, last
        packed = (self.vae.encode(clip).latent_dist.mode().float() - self.mean) / self.spread
        there = torch.zeros(1, 4, *packed.shape[2:], device="cuda")  # four pictures lie in one packed one, the first is alone
        there[:, :, 0], there[:, 3, -1] = 1, 1
        return torch.cat([there, packed], 1).bfloat16()

    def make(self, m: dict) -> dict:
        began = time.monotonic()
        spent: dict[str, float] = {}

        def done(what: str) -> None:
            torch.cuda.synchronize()
            spent[what] = round(time.monotonic() - began - sum(spent.values()), 1)
            print(f"{what}: {spent[what]} s, {torch.cuda.max_memory_reserved() / 2**30:.2f} GB", file=sys.stderr, flush=True)
            torch.cuda.empty_cache()

        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        only_what_is_free()
        size = m["size"]
        left, top, right, bottom = window = m.get("window") or (0, 0, size, size)
        if m["frames"] % 4 != 1 or any(edge % 16 for edge in (size, *window)):
            raise ValueError("A clip has 4 times something plus 1 pictures, and its size is 16 times something")
        said = self.reader.read(m["text"])
        done("text")
        first, last = (picture(m[k], size)[:, top:bottom, left:right].cuda() for k in ("first", "last"))
        self.vae.to("cuda")
        given = self.given(first, last, m["frames"])
        self.vae.to("cpu")
        done("pictures in")
        x = torch.randn(1, 16, *given.shape[2:], generator=torch.Generator("cpu").manual_seed(m["seed"])).cuda()
        much = noise()
        net, now, before = None, "", 0
        kept = Path(m["steps"]) if m.get("steps") else None  # after a power cut it goes on behind the last finished step
        if kept and (old := last_step(kept, m)):
            before, x = old[0], old[1].cuda()
            print(f"goes on after step {before}", file=sys.stderr, flush=True)
        for n, (here, there) in enumerate(zip(much, much[1:]), 1):
            if n <= before:
                continue
            if (need := "High" if n <= ROUGH else "Low") != now:
                net = None  # first give the old one away
                net, now = self.part(need), need
            flow = net(torch.cat([x.bfloat16(), given], 1), torch.tensor([here * 1000], device="cuda"), said, return_dict=False)[0]
            x = x + (there - here) * flow.float()
            if kept:
                keep_step(kept, m, n, x)
            done(f"step {n}")
        del net, flow, given
        torch.cuda.empty_cache()
        self.vae.to("cuda")
        x = (x * self.spread + self.mean).to(self.vae.dtype)
        try:
            clip = self.vae.decode(x, return_dict=False)[0]
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            self.vae.clear_cache()
            self.vae.enable_tiling()
            clip = self.vae.decode(x, return_dict=False)[0]
            self.vae.disable_tiling()
        self.vae.to("cpu")
        if not clip.isfinite().all():
            raise ValueError("The clip is broken: it has places without a colour")
        clip = whole(clip[0].float(), size, window)
        np.save(m["to"], ((clip.clamp(-1, 1) + 1) * 127.5).round().byte().permute(1, 2, 3, 0).cpu().numpy())
        done("pictures out")
        return {"seconds": round(time.monotonic() - began, 1), "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2), "spent": spent}


def whole(clip: torch.Tensor, size: int, window: tuple[int, int, int, int]) -> torch.Tensor:
    """Around the window the wall goes on as it is near its edge. Not at the edge itself: the outermost pixels of the picture packer have another green, and a whole corner
    of the wall would get it."""
    left, top, right, bottom = window
    cut = [OFF * (edge > 0) for edge in (left, size - right, top, size - bottom)]
    clip = clip[..., cut[2]:clip.shape[-2] - cut[3], cut[0]:clip.shape[-1] - cut[1]]
    return torch.nn.functional.pad(clip, (left + cut[0], size - right + cut[1], top + cut[2], size - bottom + cut[3]), mode="replicate")


def _same(m: dict) -> str:
    """What has to be the same, or the finished steps belong to another clip."""
    return json.dumps({k: m.get(k) for k in ("text", "frames", "size", "seed", "window")} | {k: hashlib.sha256(Path(m[k]).read_bytes()).hexdigest() for k in ("first", "last")})


def keep_step(file: Path, m: dict, n: int, x: torch.Tensor) -> None:
    new = file.with_name(file.name + ".new")
    with open(new, "wb") as f:
        torch.save({"of": _same(m), "step": n, "x": x.cpu()}, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, file)


def last_step(file: Path, m: dict) -> tuple[int, torch.Tensor] | None:
    try:
        old = torch.load(file, weights_only=True)
        return (old["step"], old["x"]) if old["of"] == _same(m) else None
    except Exception:  # none there, or a broken one: the clip begins again
        return None


def only_what_is_free() -> None:
    """Windows gives a program more than the card has, out of the main memory, and then everything takes ten times as long. With this limit it says "not enough" instead."""
    free, whole = torch.cuda.mem_get_info()
    torch.cuda.set_per_process_memory_fraction(min(1.0, (free + torch.cuda.memory_reserved()) / whole))


def picture(file: str, size: int) -> torch.Tensor:
    """A cut-out in front of the green wall, from -1 to 1."""
    with Image.open(file) as p:
        cut = p.convert("RGBA")
    wall = Image.new("RGBA", cut.size, (*GREEN, 255))
    wall.alpha_composite(cut)
    return torch.from_numpy(np.array(wall.convert("RGB").resize((size, size), Image.BICUBIC))).permute(2, 0, 1).float() / 127.5 - 1


def main(model: Path, answer) -> None:
    torch.set_grad_enabled(False)
    clips = Clips(model)
    answer({"ready": True, "gpu": torch.cuda.get_device_name(0)})
    for line in sys.stdin:
        try:
            out = clips.make(json.loads(line))
        except torch.cuda.OutOfMemoryError:
            out = {"problem": "The graphics memory is not enough"}
        except Exception as e:  # one bad clip must not end the program
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
        torch.cuda.empty_cache()
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(Path(sys.argv[1]), lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
