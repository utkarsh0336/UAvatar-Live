"""Films the teacher while he says sentences that are known before the lesson, or while he waits and listens, with SoulX-FlashTalk-14B on a large rented card (or, to be tested,
with AptAvatar, which is made of the same parts: see `Apt`). The whole upper body moves with the sound: mouth, breath, eyes, shoulders, hands. trainer/gpu/speaking.py writes
the pieces and runs this in the Python of the live face (envs/face):

    python trainer/steps/speaking_program.py <model> <ear> <folder of the run> <seconds left> [talk | apt]

<run>/jobs/pieces.json is a list; every file in it lies in <run>/jobs:
    {"id", "picture": exactly as large as "size", "sound": 16 kHz, one channel, "sentence", "seed", "size": [wide, high]}      and if wanted
    "whole": {"side": 640, "window": [l, t, r, b]}   only this window of the picture is filmed; around it the green wall goes on, as in clips_program.py
    "level": his voice, 16 kHz                       for a piece without words: the ear hears it after the piece, so that a quiet room stays quiet for it (see `heard`)
    "voice": the same sound as people hear it        then film.mp4 has it too
    "moves": [one sentence for each step]            only for AptAvatar: what his hands and his head do in these pictures (steps/speaking_moves.py)

For every piece at once: <run>/done/<id>/raw.mkv (25 pictures a second, as good as without a loss), film.mp4 to look at, result.json. A piece that breaks leaves its reason
in result.json and the next one begins; what is done stays done when the run begins again. One line of JSON for each piece goes to the caller.

What was checked against the code of the makers (commit 2ba2e1e, trainer/store.py) for this Python (torch 2.11, transformers 4.57.3, diffusers 0.35.1), 27 December 2026:
- Their ear (wav2vec2.py) is the same file, byte for byte, as in SoulX-FlashHead, which runs in this Python: it gives its hidden states with transformers 4.57.3. Only
  version 5 gives none (Run A of 22 December, docs/STATUS.md).
- flash-attn, xformers, xfuser, optimum-quanto, easydict, ftfy, imageio and scikit-image are not in this Python. What is really used of them is small: two forms of the same
  attention (here the one of torch) and a holder of settings. The rest is for several cards, for small numbers or for texts that are broken.
- Nothing is compiled: that took 113 s in Run A and 478 s on this card for the live face, more than it saves in a few films, and every size of picture would pay it again.
- Colours are matched in 32 bit: in 16 bit an even wall turns green and flickers (found with the live face, trainer/gpu/face_server/engine.py).

TRAINER_CLIPS_STAND_IN=1: the same way with a tiny network of random numbers on the processor. The pictures are then only the starting picture with a bar for the loudness:
practice for the way, never a film.
"""
from __future__ import annotations

import contextlib
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types
import wave
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image

RATE, PER_SECOND = 16000, 25
STEP = RATE // PER_SECOND  # of sound for one picture


class Shape(NamedTuple):
    """Pictures that a network makes at once: the first time all are new, then `again` of them are the last ones of before."""
    first: int
    new: int
    again: int


TALK, APT = Shape(33, 28, 5), Shape(73, 64, 9)
OFF = 4  # pixels at the edge of a window that are not kept, as in clips_program.py
GAP = 1.5  # seconds between a silent piece and the voice after it, which only the ear hears
STAND_IN = os.environ.get("TRAINER_CLIPS_STAND_IN") == "1"


# --- without the network ---
def steps(pictures: int, shape: Shape = TALK) -> int:
    """How often the network works for so many pictures."""
    return 1 + max(0, math.ceil((pictures - shape.first) / shape.new))


def pictures_for(samples: int) -> int:
    return math.ceil(samples / STEP)


def longer(before: float, size: tuple[int, int], than: tuple[int, int]) -> float:
    """The seconds of one step for another size: a little more than in proportion, because every place looks at every other one."""
    return before * (size[0] * size[1] / (than[0] * than[1])) ** 1.35


def read(file: Path) -> np.ndarray:
    with wave.open(str(file), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"The sound {file.name} is not 16 kHz with one channel")
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def heard(sound: np.ndarray, level: np.ndarray | None, shape: Shape = TALK) -> tuple[np.ndarray, int]:
    """What the ear gets, and how many pictures of it are the film. The sound becomes as long as the steps are: its own end goes on, never a dead zero.
    `level`: the makers' code brings every sound to the same loudness, and the first layer of the ear does it again. A quiet room alone would become a loud hiss, and the
    mouth would move to it. With his voice a moment later the quiet stays as quiet as it is beside a voice."""
    many = pictures_for(len(sound))
    whole = (shape.first + shape.new * (steps(many, shape) - 1)) * STEP
    out = sound
    while len(out) < whole:
        out = np.concatenate([out, out[::-1][:whole - len(out)]])
    if level is not None:
        quiet = np.resize(sound, round(GAP * RATE))
        out = np.concatenate([out, quiet, level])
        out = np.concatenate([out, np.resize(quiet, -len(out) % STEP)])
    return out.astype(np.float32), many


def whole(pictures: np.ndarray, where: dict | None) -> np.ndarray:
    """number x height x width x 3 of the window → of the whole picture: around it the wall goes on as it is near the edge (clips_program.whole)."""
    if not where:
        return pictures
    side, (left, top, right, bottom) = where["side"], where["window"]
    cut = [OFF * (edge > 0) for edge in (left, side - right, top, side - bottom)]
    pictures = pictures[:, cut[2]:pictures.shape[1] - cut[3], cut[0]:pictures.shape[2] - cut[1]]
    return np.pad(pictures, ((0, 0), (top + cut[2], side - bottom + cut[3]), (left + cut[0], side - right + cut[1]), (0, 0)), mode="edge")


class Film:
    """Pictures into a file while they are made. The colours are kept whole (4:4:4) and the loss is not to be seen (crf 8): the cut-out comes later."""

    def __init__(self, file: Path, size: tuple[int, int]) -> None:
        import imageio_ffmpeg

        self.file, self.many = file, 0
        self.program = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*size), "-r", str(PER_SECOND), "-i", "-",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "fast", "-crf", "8", "-pix_fmt", "yuv444p",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", str(file)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def add(self, pictures: np.ndarray) -> None:
        self.program.stdin.write(pictures.tobytes())
        self.many += len(pictures)

    def close(self) -> None:
        said = self.program.communicate()[1].decode(errors="replace").strip()
        if self.program.returncode:
            raise RuntimeError(f"The film could not be written: {said.splitlines()[-1] if said else 'ffmpeg ended'}")


def into(file: Path, to: Path) -> None:
    """A whole file or none."""
    part = to.with_name(to.name + ".part")
    shutil.copyfile(file, part)
    os.replace(part, to)


def with_sound(raw: Path, voice: Path | None, to: Path) -> None:
    """The film as a person looks at it: H.264 that every player knows, with the sound."""
    import imageio_ffmpeg

    sound = ["-i", str(voice), "-c:a", "aac", "-b:a", "160k", "-shortest"] if voice else []
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-i", str(raw), *sound, "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(to)], check=True)


# --- the packages that this Python does not have ---
def attention(q, k, v, q_lens=None, k_lens=None, dropout_p=0.0, softmax_scale=None, q_scale=None, causal=False, window_size=(-1, -1), deterministic=False, dtype=None, version=None):
    """flash_attention of the makers with the attention of torch: q, k, v are number x length x heads x width. They never use a length, a window or a scale of their own here;
    if they did, this would not be the same, so it is refused."""
    import torch

    whole_length = k_lens is None or all(int(n) == k.shape[1] for n in k_lens)
    if q_lens is not None or not whole_length or softmax_scale is not None or q_scale is not None or causal or dropout_p or tuple(window_size) != (-1, -1):
        raise NotImplementedError("The network asks for a form of attention that is not made here")
    half, out = (torch.float16, torch.bfloat16), q.dtype
    v = v if v.dtype in half or v.device.type == "cpu" else v.to(dtype or torch.bfloat16)
    x = torch.nn.functional.scaled_dot_product_attention(*(t.to(v.dtype).transpose(1, 2) for t in (q, k, v)))
    return x.transpose(1, 2).type(out)


def attention_for_sound(q, k, v, attn_bias=None, op=None):
    """memory_efficient_attention of xformers: the same attention with the same order of the numbers."""
    if attn_bias is not None or op is not None:
        raise NotImplementedError("The network asks for a form of attention that is not made here")
    return attention(q, k, v)


@contextlib.contextmanager
def stand_ins():
    """While the code of the makers is read, these names are there. Then they go again: diffusers and transformers look for some of them to decide what they can do."""
    def none(*_, **__):
        raise NotImplementedError("Only for several cards, or for a network in small numbers")

    names = {
        "xfuser": {}, "xfuser.core": {},
        "xfuser.core.distributed": dict.fromkeys(("get_sequence_parallel_rank", "get_sequence_parallel_world_size", "get_sp_group"), none),
        "xformers": {}, "xformers.ops": {"memory_efficient_attention": attention_for_sound},
        "easydict": {"EasyDict": types.SimpleNamespace},
        "ftfy": {"fix_text": lambda text: text},
        "imageio": {}, "skimage": {}, "skimage.color": {},
        "optimum": {}, "optimum.quanto": dict.fromkeys(("quantize", "freeze", "qint8", "requantize"), none),
    }
    before = {name: sys.modules.get(name) for name in names}
    for name, what in names.items():
        module = sys.modules[name] = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(what)
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], module)
    try:
        yield
    finally:
        for name, module in before.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


# --- the network ---
class FlashTalk:
    name = "SoulX-FlashTalk-14B"
    package, pipeline, maker = "flash_talk", "flash_talk_pipeline", "FlashTalkPipeline"  # where its makers keep it in their code
    shape = TALK
    a_step = 11.0  # seconds on the RTX PRO 6000 for one step of 544 x 592 before the first one is measured: an estimate from the clips of step b

    def __init__(self, model: Path, ear: Path) -> None:
        began, code = time.monotonic(), model / "code"
        import diffusers  # noqa: F401 - both look for packages when they are read, so they come before the stand-ins
        import torch
        import transformers  # noqa: F401

        os.chdir(code)  # it reads <package>/configs/infer_params.yaml from the folder in which it runs
        sys.path.insert(0, str(code))
        if STAND_IN:
            torch.cuda.current_device, torch.cuda.synchronize = lambda: 0, lambda *_: None  # named there without looking whether there is a card
        with stand_ins():
            inference, multitalk_model, made, theirs, clip = (importlib.import_module(f"{self.package}.{part}") for part in (
                "inference", "infinite_talk.modules.multitalk_model", f"src.pipeline.{self.pipeline}", "wan.modules.attention", "wan.modules.clip"))
        for module in (theirs, clip, multitalk_model):  # each has taken the name for itself
            module.flash_attention = attention
        made.COMPILE_MODEL = made.COMPILE_VAE = False
        match = made.match_and_blend_colors_torch
        made.match_and_blend_colors_torch = lambda pictures, start, much: match(pictures.float(), start.float(), much)
        self.torch, self.inference, self.p = torch, inference, inference.infer_params
        p = self.p
        if (p["sample_rate"], p["tgt_fps"], p["frame_num"], p["motion_frames_num"]) != (RATE, PER_SECOND, self.shape.first, self.shape.again):
            raise RuntimeError("This version of the code has other numbers than this program")
        self.pipe = tiny(self, made, multitalk_model, clip, model, ear) if STAND_IN else inference.get_pipeline(1, str(model), str(ear))
        encode, kind = self.pipe.vae.encode, self.pipe.param_dtype
        self.pipe.vae.encode = lambda pictures: encode(pictures.to(kind))
        self.layout = "" if STAND_IN else self._fast_unpacking()
        self.load = round(time.monotonic() - began, 1)

    def _fast_unpacking(self) -> str:
        """The makers of FlashHead found that some versions of torch do not use the fast way of cuDNN for the picture packer on cards of this generation (sm_120), unless its
        numbers lie in another order. They ask torch which way it would take; so does this. If the question is not possible, everything stays."""
        torch = self.torch
        try:
            x, w = torch.empty(1, 8, 3, 8, 8, device="cuda", dtype=torch.bfloat16), torch.empty(8, 8, 3, 3, 3, device="cuda", dtype=torch.bfloat16)
            way = torch._C._select_conv_backend(x, w, torch.empty(8, device="cuda", dtype=torch.bfloat16), [1] * 3, [1] * 3, [1] * 3, False, [0] * 3, 1)
            if way == torch._C._ConvBackend.Cudnn:
                return "as it came"
            torch.nn.utils.convert_conv3d_weight_memory_format(self.pipe.vae.model, torch.channels_last_3d)
            return "channels last"
        except Exception as e:  # noqa: BLE001 - only a matter of speed
            return f"not asked: {type(e).__name__}"

    @property
    def gpu(self) -> str:
        return "stand-in on the processor" if STAND_IN else self.torch.cuda.get_device_name(0)

    def memory(self) -> float:
        return 0.0 if STAND_IN else round(self.torch.cuda.max_memory_reserved() / 2**30, 2)

    def begin(self, picture: Image.Image, sentence: str, seed: int) -> None:
        """The starting picture, the sentence and the seed of a piece. Nothing of the piece before stays."""
        if not STAND_IN:
            self.torch.cuda.empty_cache()
            self.torch.cuda.reset_peak_memory_stats()
        p = self.p
        self.pipe.prepare_params(input_prompt=sentence, cond_image=picture, target_size=(picture.height, picture.width), frame_num=self.shape.first, motion_frames_num=self.shape.again,
                                 sampling_steps=p["sample_steps"], seed=seed, shift=p["sample_shift"], color_correction_strength=p["color_correction_strength"])

    def listen(self, sound: np.ndarray):
        """The whole sound at once: so the ear knows at every place what comes next, and the lips are ready. Live it hears only what was said until now."""
        out = self.inference.get_audio_embedding(self.pipe, sound)
        if out.shape[1] != len(sound) // STEP or out.shape[2:] != (5, 12, 768):
            raise RuntimeError(f"The ear gave {tuple(out.shape)} for {len(sound) // STEP} pictures")
        return out

    def step(self, words, n: int, moves: str = "") -> np.ndarray:
        """The new pictures of step n, RGB. `moves`: what he does in them, for a network that can be told."""
        if moves:
            self.tell(moves)
        first, new, again = self.shape
        made = self.inference.run_pipeline(self.pipe, words[:, n * new:n * new + first].contiguous())[again if n else 0:]
        if not self.torch.isfinite(made).all():
            raise ValueError("The film is broken: it has places without a colour")
        return made.round().clamp(0, 255).to(self.torch.uint8).cpu().numpy()

    def tell(self, moves: str) -> None:
        raise ValueError(f"{self.name} has one sentence for the whole film: it cannot be told what he does in each step")


class Apt(FlashTalk):
    """AptAvatar of TaoLiveAIGC (trainer/store.py names the version), to be tested against FlashTalk (the owner, 29 December 2026); no lesson uses it. It is made of the same parts
    (Wan 2.1, InfiniteTalk, the same ear), so everything above holds for it. What is different, read in its code (commit c3cc19c): 73 pictures at once with 9 of before, two steps
    of the sampler instead of four, and a new sentence for every step, which says with numbers of pictures what he does when."""
    name = "AptAvatar"
    package, pipeline, maker = "AptAvatar", "AptAvatar_pipeline", "TaoAvatarPipeline"
    shape = APT
    a_step = 12.0  # an estimate from the measured FlashTalk: 2.1 times the places in time, half the steps, twice the unpacking. Nothing is measured yet

    def tell(self, moves: str) -> None:
        self.pipe.set_input_prompt(moves)


NETWORKS = {"talk": FlashTalk, "apt": Apt}  # "network" of a piece


def tiny(which: FlashTalk, made, network, clip, model: Path, ear: Path):
    """The pipeline of the makers with all its parts, but tiny and of random numbers, in 32 bit on the processor. The ear and the readers of the words are the real ones."""
    import torch

    settings = importlib.import_module(f"{which.package}.infinite_talk.configs").multitalk_14B
    t5, vae = (importlib.import_module(f"{which.package}.wan.modules.{part}") for part in ("t5", "vae"))

    torch.manual_seed(0)
    settings.param_dtype = settings.t5_dtype = settings.clip_dtype = torch.float32

    def reader(self, text_len, dtype, device, checkpoint_path, tokenizer_path):
        self.text_len, self.dtype, self.device = text_len, dtype, device
        self.model = t5.umt5_xxl(encoder_only=True, dim=32, dim_attn=32, dim_ffn=32, num_heads=2, encoder_layers=1, num_buckets=8).eval()
        self.tokenizer = t5.HuggingfaceTokenizer(name=tokenizer_path, seq_len=text_len, clean="whitespace")

    def eye(self, dtype, device, checkpoint_path, tokenizer_path):
        self.dtype, self.device = dtype, device
        self.model, self.transforms = clip.clip_xlm_roberta_vit_h_14(return_transforms=True, dtype=dtype, device=device, vision_layers=2, text_layers=1, text_dim=64, text_heads=2, vocab_size=64)
        self.model.eval()
        self.tokenizer = clip.HuggingfaceTokenizer(name=tokenizer_path, seq_len=self.model.max_text_len - 2, clean="whitespace")

    made.T5EncoderModel = type("Reader", (made.T5EncoderModel,), {"__init__": reader})
    made.CLIPModel = type("Eye", (made.CLIPModel,), {"__init__": eye})
    vae._video_vae = lambda pretrained_path, z_dim, **_: vae.WanVAE_(dim=8, z_dim=z_dim, dim_mult=[1, 2, 4, 4], num_res_blocks=1, attn_scales=[], temperal_downsample=[False, True, True])
    made.WanModel = types.SimpleNamespace(from_pretrained=lambda *_, **__: network.WanModel(
        dim=48, ffn_dim=64, num_heads=2, num_layers=2, in_dim=36, text_dim=32, intermediate_dim=64, output_dim=768, weight_init=True))
    return getattr(made, which.maker)(config=settings, checkpoint_dir=str(model), wav2vec_dir=str(ear), device="cpu")


# --- the pieces ---
class Work:
    def __init__(self, root: Path, left: float, answer) -> None:
        self.root, self.end, self.answer = root, time.monotonic() + left, answer
        self.a_step, self.size = 0.0, (544, 592)  # the seconds of one step, and for which size: the estimate of the network, and measured from the first piece on
        self.network: FlashTalk | None = None

    def left(self) -> float:
        return self.end - time.monotonic()

    def one(self, piece: dict, to: Path, here: Path) -> dict:
        """`here`: a folder on the disk of the machine. Only a whole film goes to its place in the Volume."""
        began, given = time.monotonic(), self.root / "jobs"
        size = tuple(piece["size"])
        with Image.open(given / piece["picture"]) as p:
            picture = p.convert("RGB")
        if picture.size != size or any(edge % 16 for edge in size):
            raise ValueError(f"The picture is {picture.size}, the piece says {size}; both sides are 16 times something")
        sound = read(given / piece["sound"])
        network, moves = self.network, piece.get("moves")
        ears, many = heard(sound, read(given / piece["level"]) if piece.get("level") else None, network.shape)
        times = steps(many, network.shape)
        if moves and len(moves) != times:
            raise ValueError(f"The piece says for {len(moves)} steps what he does, the film has {times}")
        wanted = longer(self.a_step or network.a_step, size, self.size) * times
        if self.left() < wanted + 20:
            return {"word": "not begun", "problem": f"The time of this run is over: it needs about {wanted:.0f} s, {max(0, self.left()):.0f} s are left"}
        started = picture if not STAND_IN else picture.resize([max(64, 16 * round(edge / 64)) for edge in size])
        network.begin(started, piece["sentence"], int(piece["seed"]))
        words = network.listen(ears)
        side = piece["whole"]["side"] if piece.get("whole") else None
        film, took, short = Film(here / "raw.mkv", (side, side) if side else size), [], False
        try:
            for n in range(times if not STAND_IN else min(2, times)):
                if took and self.left() < 1.5 * max(took) + 15:
                    short = True  # what is there is kept, and the result says so
                    break
                at = time.monotonic()
                new = network.step(words, n, *([moves[n]] if moves else []))
                took.append(time.monotonic() - at)
                if STAND_IN:
                    new = drawn(picture, sound, film.many, len(new))
                film.add(whole(new[:many - film.many], piece.get("whole")))
        finally:
            film.close()
        into(here / "raw.mkv", to / "raw.mkv")
        if not STAND_IN:
            self.a_step, self.size = sorted(took)[len(took) // 2], size
        out = {"word": "cut short" if short else "", "pictures": film.many, "of": many, "seconds": round(time.monotonic() - began, 1), "a_step": round(sorted(took)[len(took) // 2], 2),
               "first_step": round(took[0], 2), "pictures_a_second": round(film.many / max(sum(took), 1e-6), 2), "memory_gb": network.memory(), "practice": STAND_IN}
        try:
            with_sound(here / "raw.mkv", given / piece["voice"] if piece.get("voice") else None, here / "film.mp4")
            into(here / "film.mp4", to / "film.mp4")
        except Exception as e:  # noqa: BLE001 - only the copy to look at; the film itself is there
            out["no_film_to_look_at"] = f"{type(e).__name__}: {e}"[:300]
        return out

    def all(self, pieces: list[dict]) -> None:
        for piece in pieces:
            to = self.root / "done" / piece["id"]
            if (to / "result.json").is_file() and not json.loads((to / "result.json").read_text("utf-8")).get("problem"):
                continue  # done stays done; what broke, or did not begin, is tried again
            to.mkdir(parents=True, exist_ok=True)
            before = (to / "begun").read_text("utf-8").count("\n") if (to / "begun").is_file() else 0
            if before >= 2:  # the whole program ended in this piece twice: the others come first
                out = {"word": "broken", "problem": "The program ended twice while it made this piece: program.log says where"}
            else:
                with open(to / "begun", "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S\n"))
                try:
                    with tempfile.TemporaryDirectory(prefix="speaking-") as here:
                        out = self.one(piece, to, Path(here))
                except Exception as e:  # noqa: BLE001 - one bad piece does not end the others
                    traceback.print_exc()  # into program.log
                    where = traceback.extract_tb(e.__traceback__)[-1]
                    memory = type(e).__name__ == "OutOfMemoryError"
                    out = {"word": "broken", "problem": "The graphics memory is not enough" if memory else
                           f"{type(e).__name__}: {e}".splitlines()[0][:400] + f" ({Path(where.filename).name}, line {where.lineno})"}
            out = {k: piece[k] for k in ("id", "sentence", "seed", "size", "whole", "network", "moves") if k in piece} | out
            part = to / "result.json.part"
            part.write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
            os.replace(part, to / "result.json")
            (to / "begun").unlink(missing_ok=True)
            self.answer({"piece": piece["id"]} | {k: out[k] for k in ("word", "problem", "pictures", "seconds", "a_step", "memory_gb") if out.get(k)})


def drawn(picture: Image.Image, sound: np.ndarray, first: int, many: int) -> np.ndarray:
    """Practice: random numbers are no film. The starting picture stands, with a bar at the left as high as the sound is loud."""
    out = np.repeat(np.asarray(picture)[None], many, axis=0).copy()
    for n, one in enumerate(out):
        part = sound[(first + n) * STEP:(first + n + 1) * STEP]
        one[one.shape[0] - 1 - int(300 * min(1.0, float(np.sqrt((part**2).mean())) * 3 if len(part) else 0)):, :12] = 255
    return out


def main(model: Path, ear: Path, root: Path, left: float, answer, network: str = "talk") -> int:
    work, pieces = Work(root, left, answer), json.loads((root / "jobs/pieces.json").read_text("utf-8"))
    os.environ |= {"HF_HUB_OFFLINE": "1", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "TOKENIZERS_PARALLELISM": "false"}  # before torch is read
    try:
        import torch

        torch.set_grad_enabled(False)
        work.network = NETWORKS[network](model, ear)
    except BaseException as e:  # noqa: BLE001 - without it nothing is made: the reason goes to the caller, the whole of it into program.log
        traceback.print_exc()
        where = traceback.extract_tb(e.__traceback__)[-1]
        answer({"problem": f"The model did not load: {type(e).__name__}: {e}".splitlines()[0][:400] + f" ({Path(where.filename).name}, line {where.lineno})"})
        return 1
    answer({"ready": True, "load": work.network.load, "gpu": work.network.gpu, "memory_gb": work.network.memory(), "packer": work.network.layout, "torch": torch.__version__})
    work.all(pieces)
    answer({"end": True})
    return 0


if __name__ == "__main__":
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), float(sys.argv[4]),
                  lambda m: (to_caller.write(json.dumps(m, ensure_ascii=False) + "\n"), to_caller.flush()), *sys.argv[5:6]))
