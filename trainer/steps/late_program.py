"""The late pass: a finished film goes once more through the whole Wan2.2 I2V A14B on a large rented card. The movement, the lips and the timing stay those of the film; the
model draws the small things again: teeth, fingers, eyelids, hair, cloth. trainer/gpu/late.py runs this in the Python of the clips (envs/clips), one JSON line in, one out:

    python trainer/steps/late_program.py <model> <ffmpeg>

    {"film": raw.mkv, "size": [640, 640], "first": 0, "many": 157, "start": "start.png" or "", "sentence": "...", "sigma": 0.4, "steps": 5, "seed": 1, "high": 960,
     "to": folder, "left": seconds}         → {"word": "", "pictures": 157, "of": 157, "seconds": ..., "a_pass": ..., "spent": {...}, "memory_gb": ...}
    {"passes": [[wide, high, pictures, at once], ...], "left": seconds}         → {"passes": [...]}: how long one pass takes, for the plan of the next run

Into the folder: raw.mkv, as large as the film that came in and with as many pictures, so it can take its place everywhere; and large.mkv, as large as the model worked.

How it works (video to video with little noise, the way in which the low-noise half of Wan2.2 is used as a finisher). Checked against diffusers 0.43.0, 27 December 2026:
- The model knows a picture x with the noise e as (1 - sigma) x + sigma e, and its clock is 1000 sigma. Wan2.2 I2V gives everything from 900 on to the first half and the rest to
  the second one (boundary_ratio 0.9 in model_index.json). A film with sigma 0.25 to 0.55 of noise needs only the second half: only that one is loaded.
- "sigma" is where it begins, "steps" is how often the network really works from there to 0: nothing is left out of a longer list, so the cost is known before. The places
  between are shifted as in the scheduler of the makers (flow_shift 3), which gets them and does the steps (UniPC).
- The condition of the model (its first picture, 4 channels of mask and 16 of latents) is made by the pipeline of the makers itself, as for the clips. For the first chunk it is
  the clean start picture of the film, if that shows the same as the film's first picture; for every next one the first of the pictures that it shares with the one before.
- A chunk has at most 81 pictures and shares 5 with the one before. Those 5 are the finished ones: they go into the picture packer in place of the film's own, and their two latents
  are held on their way through all steps. So the next chunk goes on with the same skin and the same cloth, and no seam is seen.
- Colours: 32 bit all the way, and every finished picture gets the mean colours and the contrast of the film's own picture back, he and the green wall each for itself. So
  nothing drifts, however long the film is.
- Only the part of the picture in which he is somewhere in the film is made; around it the wall of the film goes on. Money goes with the number of pixels.

TRAINER_CLIPS_STAND_IN=1: the same way with the tiny random network of clips_full_program.py on the processor. The pictures are then the film's own with a white bar: practice for
the way, never a film.
"""
from __future__ import annotations

import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Iterable, Iterator
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "TOKENIZERS_PARALLELISM": "false"}
import numpy as np
from PIL import Image

try:
    from . import clips_full_program as clips
except ImportError:  # run as a program, in the Python of the clips
    import clips_full_program as clips

torch = clips.torch  # None in the Python of the service, which reads only the parts without the model
STAND_IN, CARD = clips.STAND_IN, clips.CARD
RATE = 25
MOST, AGAIN = (81, 5) if not STAND_IN else (9, 5)  # pictures of a chunk, and how many of them it shares with the one before: both 4 times something plus 1
HALF = 0.9  # of the noise: from here on the first half of the model would have to work
SIDE = 16  # every edge is so many pixels times something: 8 of the picture packer, 2 of the network
ROOM = 24  # pixels around him, at the size of the model
SOFT = 8  # pixels in which what is made goes over into the wall around it
A_PASS, TOKENS, STEEPER = 12.0, 56448, 1.5  # seconds of one pass for so many places (768 x 896, 81 pictures): from the clips of step d on this card (39,000 places 7 s, 65,000 16 s)
PACKER = 0.45  # seconds of the picture packer for a million pixels of film, all three ways together: an estimate until the first film is measured


# --- without the network ---
def chunks(many: int, most: int = MOST, again: int = AGAIN) -> list[tuple[int, int]]:
    """Where each chunk begins, and how many pictures it has: as few chunks as possible, all about equally long, because a pass costs more than in proportion."""
    of, shared, wanted = (most - 1) // 4, (again - 1) // 4, math.ceil((max(1, many) - 1) / 4)
    n = 1
    while wanted + shared * (n - 1) > of * n:
        n += 1
    all_ = wanted + shared * (n - 1)
    out, first = [], 0
    for i in range(n):
        units = all_ // n + (i < all_ % n)
        out.append((first, 4 * units + 1))
        first += 4 * (units - shared)
    return out


def sigmas(begin: float, steps: int, shift: float = 3.0) -> list[float]:
    """The noise at each of the steps, and 0 at the end. Evenly from `begin` to 0 on the clock before the shift, as the scheduler of the makers does it from 1."""
    if not 0 < begin < HALF:
        raise ValueError(f"The strength is a noise between 0 and {HALF}: from there on the other half of the model works")
    t = begin / (shift - (shift - 1) * begin)
    return [shift * x / (1 + (shift - 1) * x) for x in (t * (1 - i / steps) for i in range(steps))] + [0.0]


def before_shift(sigma: float, shift: float) -> float:
    """What the scheduler has to get, so that it makes this noise of it."""
    return sigma / (shift - (shift - 1) * sigma)


def places(wide: int, high: int, pictures: int) -> int:
    """What the network looks at: one place is 16 x 16 pixels of 4 pictures."""
    return (wide // 16) * (high // 16) * ((pictures - 1) // 4 + 1)


def pass_seconds(wide: int, high: int, pictures: int, a_pass: float = A_PASS, of: int = TOKENS) -> float:
    return a_pass * (places(wide, high, pictures) / of) ** STEEPER


def film_seconds(size: tuple[int, int], many: int, steps: int, guide: bool = False, a_pass: float = A_PASS, of: int = TOKENS, packer: float = PACKER) -> float:
    """The seconds on the card for a film of so many pictures, at the size at which the model works."""
    return sum(pass_seconds(*size, n, a_pass, of) * steps * (1 + guide) + packer * size[0] * size[1] * n / 1e6 for _, n in chunks(many))


def larger(size: tuple[int, int], high: int) -> tuple[int, int]:
    """The size at which the whole picture is worked on: the longer side `high` at most, at most 1.5 times as large, both edges 16 times something."""
    k = min(clips.BIG, high / max(size))
    return tuple(max(SIDE, round(edge * k / SIDE) * SIDE) for edge in size)


def greener(pictures):
    """By how much green is stronger than red and blue. Works for numpy and for torch."""
    red, green, blue = pictures[..., 0], pictures[..., 1], pictures[..., 2]
    most = np.maximum(red, blue) if isinstance(red, np.ndarray) else torch.maximum(red, blue)
    return green - most


def has_wall(picture: np.ndarray) -> bool:
    """He stands before the green wall: the two upper corners are green."""
    p, n = picture.astype(np.float32), max(2, picture.shape[1] // 40)
    return bool(min(greener(p[:n, :n]).min(), greener(p[:n, -n:]).min()) > 60)


def around(small: Iterable[np.ndarray]) -> tuple[float, float, float, float]:
    """Where he is at some time in the film, as shares of the picture: left, top, right, bottom. `small`: its pictures, small. Without a wall: everything."""
    him = None
    for picture in small:
        if him is None:
            if not has_wall(picture):
                return 0.0, 0.0, 1.0, 1.0
            him = np.zeros(picture.shape[:2], bool)
        him |= greener(picture.astype(np.float32)) < 40
    if him is None or not him.any():
        return 0.0, 0.0, 1.0, 1.0
    rows, columns = np.flatnonzero(him.any(1)), np.flatnonzero(him.any(0))
    high, wide = him.shape
    return columns[0] / wide, rows[0] / high, (columns[-1] + 1) / wide, (rows[-1] + 1) / high


def box(share: tuple[float, float, float, float], size: tuple[int, int]) -> list[int]:
    """[left, top, right, bottom] of the part that is made, at the size of the model: some room around him, every edge 16 times something."""
    left, top, right, bottom = share
    out = []
    for a, b, edge in ((left, right, size[0]), (top, bottom, size[1])):
        out.append((max(0, math.floor((a * edge - ROOM) / SIDE) * SIDE), min(edge, math.ceil((b * edge + ROOM) / SIDE) * SIDE)))
    return [out[0][0], out[1][0], out[0][1], out[1][1]]


def border(size: tuple[int, int], where: list[int]) -> np.ndarray:
    """How much of each pixel of the box is taken: everything, and at its edges softly less, but not where it ends with the picture itself. Height x width x 1."""
    left, top, right, bottom = where
    one = []
    for a, b, edge in ((top, bottom, size[1]), (left, right, size[0])):
        line, soft = np.ones(b - a, np.float32), (np.arange(SOFT, dtype=np.float32) + 0.5) / SOFT
        if a > 0:
            line[:SOFT] = soft
        if b < edge:
            line[-SOFT:] = np.minimum(line[-SOFT:], soft[::-1])
        one.append(line)
    return (one[0][:, None] * one[1][None])[..., None]


# --- the films on the disk ---
def pictures_of(ffmpeg: str, film: Path, size: tuple[int, int], first: int = 0, many: int = 0) -> Iterator[np.ndarray]:
    """One picture after the other, RGB, in this size (width, height)."""
    wide, high = size
    way = f"select=gte(n\\,{first}),scale={wide}:{high}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv"
    program = subprocess.Popen([ffmpeg, "-v", "error", "-i", str(film), "-vf", way, "-fps_mode", "passthrough", *(["-frames:v", str(many)] if many else []), "-f", "rawvideo", "-pix_fmt",
                                "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        while len(data := program.stdout.read(wide * high * 3)) == wide * high * 3:
            yield np.frombuffer(data, np.uint8).reshape(high, wide, 3)
    finally:
        program.kill()
        program.communicate()


class Film:
    """The finished pictures into two files at once, beside the card: large.mkv as they are, raw.mkv in the size of the film that came. Colours whole (4:4:4), crf 8, as
    speaking_program.py writes them."""

    def __init__(self, ffmpeg: str, here: Path, size: tuple[int, int], small: tuple[int, int]) -> None:
        self.files, self.many = {"large.mkv": here / "large.mkv", "raw.mkv": here / "raw.mkv"}, 0
        how = ["-r", str(RATE), "-c:v", "libx264", "-preset", "fast", "-crf", "8", "-pix_fmt", "yuv444p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-color_range", "tv"]
        way = f"[0:v]split[a][b];[a]scale=out_color_matrix=bt709:out_range=tv[l];[b]scale={small[0]}:{small[1]}:flags=area+accurate_rnd:out_color_matrix=bt709:out_range=tv[s]"
        self.program = subprocess.Popen(
            [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*size), "-r", str(RATE), "-i", "-", "-filter_complex", way,
             "-map", "[l]", *how, str(self.files["large.mkv"]), "-map", "[s]", *how, str(self.files["raw.mkv"])], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.waiting: queue.Queue = queue.Queue(maxsize=4)
        self.hand = threading.Thread(target=self._write, daemon=True)
        self.hand.start()

    def _write(self) -> None:
        while (pictures := self.waiting.get()) is not None:
            try:
                self.program.stdin.write(pictures.tobytes())
            except OSError:
                pass  # it has given up already, and says why when it is closed

    def add(self, pictures: np.ndarray) -> None:
        self.many += len(pictures)
        self.waiting.put(pictures)

    def close(self) -> None:
        self.waiting.put(None)
        self.hand.join()
        said = self.program.communicate()[1].decode(errors="replace").strip()
        if self.program.returncode:
            raise RuntimeError(f"The film could not be written: {said.splitlines()[-1] if said else 'ffmpeg ended'}")


# --- the colours ---
def matched(made, film):
    """`made` with the colours of `film`: both number x height x width x 3, 0 to 255, 32 bit. Every picture for itself; before the green wall he and the wall each for itself."""
    def like(his, other, where) -> tuple:
        """The mean and the contrast of the cells that lie wholly in `where`: cells, not pixels, because what is made is sharper than the film and must stay so."""
        pool = lambda x: torch.nn.functional.avg_pool2d(x, 8)  # noqa: E731
        w = where.float()[:, None]
        cells = (pool(w) > 0.99).float()
        n = cells.sum((2, 3), keepdim=True)
        means = []
        for p in (his, other):
            c = pool(p.permute(0, 3, 1, 2))
            mean = (c * cells).sum((2, 3), keepdim=True) / n.clamp(min=1)
            means.append((mean, (((c - mean) ** 2 * cells).sum((2, 3), keepdim=True) / n.clamp(min=1)).sqrt()))
        (m, s), (m2, s2) = means
        gain = torch.where(n > 20, (s2 / s.clamp(min=1e-3)).clamp(0.92, 1.08), torch.ones_like(s))
        gain = torch.where(s2 > 4, gain, torch.ones_like(gain))  # an even wall has no contrast to compare
        move = torch.where(n > 20, m2 - m * gain, torch.zeros_like(m))
        return gain.permute(0, 2, 3, 1), move.permute(0, 2, 3, 1)

    a, b = greener(made), greener(film)
    wall = (torch.minimum(a[:, 0, 0], b[:, 0, 0]) > 60).float().mean() > 0.5  # the corner of the box: he never is there
    if not wall:
        gain, move = like(made, film, torch.ones_like(a, dtype=torch.bool))
        return made * gain + move
    gain, move = like(made, film, (a < 20) & (b < 20))
    _, wall_move = like(made, film, (a > 80) & (b > 80))
    his = ((80 - a) / 60).clamp(0, 1)[..., None]
    return his * (made * gain + move) + (1 - his) * (made + wall_move)


# --- the network ---
class Late:
    def __init__(self, model: Path) -> None:
        began = time.monotonic()
        self.pipe = pipeline(model)
        self.half, self.vae, self.plan = self.pipe.transformer_2, self.pipe.vae, self.pipe.scheduler
        self.shift = float(self.plan.config.flow_shift)
        self.kind = self.half.dtype
        self.read: dict[str, object] = {}
        self.load = round(time.monotonic() - began, 1)
        self.spent = dict.fromkeys(("words", "pack", "network", "unpack", "colours"), 0.0)

    def words(self, sentence: str):
        """What the model has read. Each sentence once: all films of a lesson have the same two or three."""
        if sentence not in self.read:
            self.read[sentence] = self.pipe.encode_prompt(prompt=sentence, do_classifier_free_guidance=False, num_videos_per_prompt=1, max_sequence_length=512, device=CARD)[0].to(self.kind)
        return self.read[sentence]

    def _took(self, what: str, began: float) -> None:
        if CARD == "cuda":
            torch.cuda.synchronize()
        self.spent[what] += time.monotonic() - began

    def pack(self, pictures):
        """1 x 3 x number x height x width, -1 to 1 → the latents of the network: 1 x 16 x ..., in 32 bit."""
        c = self.vae.config
        mean, std = (torch.tensor(v, device=CARD, dtype=torch.float32).view(1, -1, 1, 1, 1) for v in (c.latents_mean, c.latents_std))
        return (self.vae.encode(pictures.to(self.vae.dtype)).latent_dist.mode().float() - mean) / std

    def unpack(self, latents):
        c = self.vae.config
        mean, std = (torch.tensor(v, device=CARD, dtype=torch.float32).view(1, -1, 1, 1, 1) for v in (c.latents_mean, c.latents_std))
        return self.vae.decode((latents.float() * std + mean).to(self.vae.dtype), return_dict=False)[0].float()

    def chunk(self, film, first, held: int, sentence: str, sigma: float, steps: int, seed: int, guide: float = 1.0):
        """`film`: number x height x width x 3, 0 to 255 on the card; its first `held` pictures are finished already. `first`: the picture that the model begins with, height x width x 3.
        Gives all pictures of the chunk, 0 to 255, 32 bit."""
        many, high, wide, _ = film.shape
        at = time.monotonic()
        words = self.words(sentence)
        against = self.words(clips.AGAINST) if guide > 1 else None
        self._took("words", at)
        at = time.monotonic()
        clean = self.pack((film.permute(3, 0, 1, 2)[None].float() / 127.5 - 1))
        noise = torch.randn(clean.shape, generator=torch.Generator("cpu").manual_seed(seed), dtype=torch.float32).to(CARD)
        way = sigmas(sigma, steps, self.shift)
        x = (1 - way[0]) * clean + way[0] * noise
        x, condition = self.pipe.prepare_latents(first.permute(2, 0, 1)[None].float() / 127.5 - 1, 1, clean.shape[1], high, wide, many, torch.float32, torch.device(CARD), None, x)
        self._took("pack", at)
        kept = (held - 1) // 4 + 1 if held else 0
        self.plan.set_timesteps(sigmas=np.array([before_shift(s, self.shift) for s in way[:-1]]), device=CARD)
        self.plan.set_begin_index(0)
        at = time.monotonic()
        for n, t in enumerate(self.plan.timesteps):
            into = torch.cat([x, condition], dim=1).to(self.kind)
            flow = self.half(hidden_states=into, timestep=t.expand(1), encoder_hidden_states=words, return_dict=False)[0].float()
            if against is not None:
                other = self.half(hidden_states=into, timestep=t.expand(1), encoder_hidden_states=against, return_dict=False)[0].float()
                flow = other + guide * (flow - other)
            x = self.plan.step(flow, t, x, return_dict=False)[0]
            if kept:
                x[:, :, :kept] = (1 - way[n + 1]) * clean[:, :, :kept] + way[n + 1] * noise[:, :, :kept]
        self._took("network", at)
        at = time.monotonic()
        out = (self.unpack(x)[0].permute(1, 2, 3, 0) + 1) * 127.5
        self._took("unpack", at)
        if not torch.isfinite(out).all():
            raise ValueError("The film is broken: it has places without a colour")
        return out

    def passes(self, wanted: list, left: float) -> list[dict]:
        """How long one pass takes: only numbers for the plan, no picture. ["compiled", ...]: the 40 equal layers are compiled first, what that costs is said too."""
        out, end = [], time.monotonic() + left
        for one in wanted:
            wide, high, many, at_once = one[-4:]
            said = {"size": [wide, high], "pictures": many, "at_once": at_once} | ({"compiled": True} if one[0] == "compiled" else {})
            likely = pass_seconds(wide, high, many) * at_once * (8 if one[0] == "compiled" else 1)
            if time.monotonic() + likely > end:
                out.append(said | {"problem": "not begun: the time is over"})
                continue
            try:
                if CARD == "cuda":
                    torch.cuda.empty_cache()
                    torch.cuda.reset_peak_memory_stats()
                if one[0] == "compiled":
                    self.half.compile_repeated_blocks()
                into = torch.randn(at_once, 36, (many - 1) // 4 + 1, high // 8, wide // 8, device=CARD, dtype=self.kind)
                words = next(iter(self.read.values()), None)
                words = (torch.zeros(1, 512, self.half.config.text_dim, device=CARD, dtype=self.kind) if words is None else words).expand(at_once, -1, -1)
                took = []
                for _ in range(3 if one[0] == "compiled" else 1):
                    at = time.monotonic()
                    self.half(hidden_states=into, timestep=torch.full((at_once,), 400, device=CARD), encoder_hidden_states=words, return_dict=False)
                    if CARD == "cuda":
                        torch.cuda.synchronize()
                    took.append(round(time.monotonic() - at, 2))
                out.append(said | {"seconds": took, "memory_gb": memory()})
            except Exception as e:  # noqa: BLE001 - a size that does not fit is an answer too
                out.append(said | {"problem": f"{type(e).__name__}: {e}".splitlines()[0][:200]})
        return out


def pipeline(model: Path):
    """The pipeline of the makers with the second half of the model only. The reader of the words stays on the card too: 11 GB, and there is room."""
    if STAND_IN:
        pipe = clips.stand_in(model)
        pipe.transformer = None
        return pipe
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanTransformer3DModel
    from transformers import UMT5EncoderModel

    clips._plain_text()
    half = WanTransformer3DModel.from_pretrained(model / "transformer_2", torch_dtype=torch.bfloat16, device_map=CARD)
    reader = UMT5EncoderModel.from_pretrained(model / "text_encoder", torch_dtype=torch.bfloat16, device_map=CARD)
    vae = AutoencoderKLWan.from_pretrained(model / "vae", torch_dtype=torch.float32).to(CARD)
    return WanImageToVideoPipeline.from_pretrained(model, transformer=None, transformer_2=half, text_encoder=reader, vae=vae, torch_dtype=torch.bfloat16)


def memory() -> float:
    return round(torch.cuda.max_memory_reserved() / 2**30, 2) if CARD == "cuda" else 0.0


# --- one film ---
SAME = 9.0  # of 255: a start picture that is further away from the film's first one, on average where he is, does not show the same


def begins_with(start: str, first: np.ndarray, size: tuple[int, int]) -> tuple[np.ndarray, float | None]:
    """The clean start picture in the size of the model, if it shows the same as the film's first picture, else that one; and how far they are apart."""
    if not start:
        return first, None
    with Image.open(start) as p:
        clean = np.asarray(p.convert("RGB").resize(size, Image.LANCZOS))
    his = greener(first.astype(np.float32)) < 40 if has_wall(first) else np.ones(first.shape[:2], bool)
    small = lambda p: np.asarray(Image.fromarray(p).resize((size[0] // 8, size[1] // 8), Image.BOX), np.float32)  # noqa: E731
    apart = np.abs(small(clean) - small(first)).mean(-1)
    where = np.asarray(Image.fromarray((his * 255).astype(np.uint8)).resize((size[0] // 8, size[1] // 8), Image.BOX)) > 250
    far = float(apart[where].mean()) if where.any() else 255.0
    return (clean if far <= SAME else first), round(far, 1)


def one(late: Late, m: dict, ffmpeg: str, here: Path, speed: dict) -> dict:
    """`speed`: a_pass and packer as measured until now, for the question whether the next chunk still fits into the time."""
    began, end = time.monotonic(), time.monotonic() + float(m["left"])
    if CARD == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
    film, came, high = Path(m["film"]), tuple(m["size"]), m.get("high", clips.MOST) if not STAND_IN else 320
    size, steps, sigma, guide = larger(came, high), int(m["steps"]), float(m["sigma"]), float(m.get("guide", 1.0))
    small = np.stack(list(pictures_of(ffmpeg, film, tuple(max(2, edge // 4) for edge in came), int(m.get("first", 0)), int(m.get("many") or 0))))
    many = len(small) if not STAND_IN else min(len(small), 13)
    where = box(around(small[:many]), size)
    left, top, right, bottom = where
    wide, tall = right - left, bottom - top
    plan = chunks(many)
    likely = film_seconds((wide, tall), many, steps, guide > 1, speed["a_pass"], speed["of"], speed["packer"])
    about = {"of": many, "worked_at": list(size), "box": where, "chunks": [n for _, n in plan], "sigma": sigma, "steps": steps, "guide": guide}
    if likely + 15 > float(m["left"]):
        return about | {"word": "not begun", "pictures": 0, "problem": f"The time of this run is over: it needs about {likely:.0f} s, {max(0.0, float(m['left'])):.0f} s are left"}
    late.spent = dict.fromkeys(late.spent, 0.0)
    source, held, whole_ones = pictures_of(ffmpeg, film, size, int(m.get("first", 0)), many), None, []
    edge = torch.from_numpy(border(size, where)).to(CARD)
    out, short, chosen, passes = Film(ffmpeg, here, size, came), False, None, 0
    try:
        for n, (first, long) in enumerate(plan):
            at = time.monotonic()
            while len(whole_ones) < long:  # the film's own pictures of this chunk; behind its end the last one stands, and is not kept
                whole_ones.append(next(source, whole_ones[-1] if whole_ones else None))
            whole = torch.from_numpy(np.stack(whole_ones)).to(CARD)
            part = whole[:, top:bottom, left:right].float()
            if held is None:
                clean, far = begins_with(m.get("start", ""), whole_ones[0], size)
                begins, chosen = torch.from_numpy(np.array(clean[top:bottom, left:right])).to(CARD).float(), {"start": "clean" if clean is not whole_ones[0] else "the film's own", "apart": far}
                given, shared = part, 0
            else:
                given, shared, begins = torch.cat([held, part[len(held):]]), len(held), held[0]
            made = late.chunk(given, begins, shared, m["sentence"], sigma, steps, int(m["seed"]) + n, guide)
            passes += steps * (1 + (guide > 1))
            mark = time.monotonic()
            made = matched(made, part).clamp(0, 255)
            if STAND_IN:  # random numbers are no film: his own pictures go on, with a bar that says so
                made = part.clone()
                made[:, :, :SOFT] = 255
            if shared:
                made[:shared] = held
            held = made[long - AGAIN:].clone() if n + 1 < len(plan) else None
            new = min(many, first + long) - (first + shared)
            back = whole[shared:shared + new].float()
            back[:, top:bottom, left:right] = edge * made[shared:shared + new] + (1 - edge) * back[:, top:bottom, left:right]
            ready = back.round().clamp(0, 255).to(torch.uint8).cpu().numpy()
            late._took("colours", mark)
            out.add(ready)
            whole_ones = whole_ones[long - AGAIN:]
            took = time.monotonic() - at
            if n + 1 < len(plan) and time.monotonic() + took * 1.1 + 10 > end:
                short = True  # what is there is kept, and the result says so
                break
    finally:
        source.close()
        out.close()
    if not STAND_IN:
        done = plan[:n + 1]
        # what a pass of the full size would take, measured in this film
        weight = sum((places(wide, tall, long) / TOKENS) ** STEEPER for _, long in done) * steps * (1 + (guide > 1))
        speed |= {"a_pass": late.spent["network"] / weight, "of": TOKENS, "packer": (time.monotonic() - began - late.spent["network"]) / (sum(long for _, long in done) * wide * tall / 1e6)}
    return about | {"word": "cut short" if short else "", "pictures": out.many, "seconds": round(time.monotonic() - began, 1), "passes": passes, "a_pass": round(late.spent["network"] / passes, 2),
                    "spent": {k: round(v, 1) for k, v in late.spent.items()}, "begins_with": chosen, "memory_gb": memory(), "practice": STAND_IN}


def into(file: Path, to: Path) -> None:
    """A whole file or none."""
    import shutil

    part = to.with_name(to.name + ".part")
    shutil.copyfile(file, part)
    os.replace(part, to)


def main(model: Path, ffmpeg: str, answer) -> None:
    import tempfile

    torch.set_grad_enabled(False)
    late, speed = Late(model), {"a_pass": A_PASS, "of": TOKENS, "packer": PACKER}
    answer({"ready": True, "load": late.load, "gpu": torch.cuda.get_device_name(0) if CARD == "cuda" else "stand-in on the processor", "memory_gb": memory(), "torch": torch.__version__})
    for line in sys.stdin:
        m = json.loads(line)
        try:
            if "passes" in m:
                out = {"passes": late.passes(m["passes"], float(m["left"]))}
            else:
                with tempfile.TemporaryDirectory(prefix="late-") as room:  # on the disk of the machine: only whole films go to their place in the Volume
                    out = one(late, m, ffmpeg, Path(room), speed)
                    if out["pictures"]:
                        for name in ("large.mkv", "raw.mkv"):
                            into(Path(room) / name, Path(m["to"]) / name)
        except Exception as e:  # noqa: BLE001 - one bad film must not end the program
            traceback.print_exc()  # into the log of the run
            last = traceback.extract_tb(e.__traceback__)[-1]
            out = {"word": "broken", "problem": "The graphics memory is not enough" if clips._out_of_memory(e) else
                   f"{type(e).__name__}: {e}".splitlines()[0][:400] + f" ({Path(last.filename).name}, line {last.lineno})"}
        if CARD == "cuda":
            torch.cuda.empty_cache()
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(Path(sys.argv[1]), sys.argv[2], lambda m: (to_caller.write(json.dumps(m, ensure_ascii=False) + "\n"), to_caller.flush()))
