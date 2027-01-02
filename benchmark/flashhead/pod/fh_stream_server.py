"""SoulX-FlashHead live avatar server: the same wire protocol as benchmark/musetalk/pod/mt_stream_server.py,
so the UAvatar-Live backend and browser are unchanged. One caller at a time, 127.0.0.1 only (reached via SSH tunnel).

FlashHead generates the WHOLE face (expressions, head motion, blinks, lips) from one portrait + audio, in chunks of
`slice` frames (24 for Lite) that continue from the previous chunk's motion. This server runs one continuous
generator: silence while idle (a living listener), the turn's TTS audio while Nancy speaks, so idle and speech are
one unbroken motion stream.

  backend -> server: B {"turn"} | A <u32 turn><u32 seq> PCM16 16 kHz | E {"turn"} | C {"turn"} | P {...} | S {...}
                     B {"turn","hold":true}  (when hello says "can_hold"): it is drawn at once, but the listening pictures go on until G {"turn"}; after C nobody ever saw it
                     B {"turn","settles":true}  (when hello says "can_settle"): after its last picture come up to 14 more, drawn in silence, numbered on
                     B {"turn","mood":"serious"}  (when hello says "can_feel"): he speaks from his picture with that face, if he has one (portrait_serious.png)
                     Y <20 bytes name> PCM16  the first sound of a sentence that is said often, B {"turn","begin": the name in hex} when it begins an answer
                     (only when hello says "can_keep", see --keep)
                     R {"turn_id","phase","reaction","emotion","intensity","expires_ms"}  (when hello says "can_react"): what fits while he listens. The next listening clip
                     is one that is made for it, if the last clip ends in time; clips are never cut. docs/REACTIONS.md
                     V {"avatar": id}  optional, before the first turn: the picture and listening clips of this avatar ("" = the
                     one the server started with). Only when hello says "can_change". Answer: M {"type":"avatar","avatar","ok"};
                     from V until then no frame is sent, and after "ok" every frame shows that avatar
  server -> backend: F <u8 kind><u32 turn><u32 k><u32 base><f64 t> JPEG (kind 0 idle, 1 turn frame k) | M event | P
                     with --wire h264 (hello says it) the pictures of all F together are one H.264 stream, so the backend opens every one in this order

Turn frame k shows the mouth for audio frame k - av_shift (av_shift > 0 delays the mouth, in frames).
Nothing here starts, stops or provisions cloud resources.

Its log tells how far the start is: a line "STEP loading", "STEP compiling" ... when a part begins, and "READY port" only when everything is
compiled and warm (backend/modal_live/live_app.py measures the seconds between them).
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import types
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

SR, FPS = 16000, 25
SPF = SR // FPS  # 640 samples per frame


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# --- the faster way of FlashHead's makers, with the repairs of trainer/gpu/face_server/engine.py, where it was measured (29 December 2026) ---
WAYS = ("", "no-fp8", "all")  # "": as before. "no-fp8": the faster way without its multiplications in 8 bit. "all": with them


def _not_needed() -> None:
    """The makers' code names packages that only several cards together or the search for a face in a photo need. Here empty ones stand in."""
    empty = {"xfuser.core.distributed": ("get_sequence_parallel_rank", "get_sequence_parallel_world_size", "get_sp_group"),
             "xfuser.core.long_ctx_attention": ("xFuserLongContextAttention",)}
    for name in ("xfuser", "xfuser.core", *empty, "mediapipe"):
        module = sys.modules[name] = types.ModuleType(name)
        module.__path__ = []
        for what in empty.get(name, ()):
            setattr(module, what, None)


def _setting_of_vllm(on: bool):
    """The 8 bit is a part of vLLM, and its parts are only made while a setting of vLLM is there."""
    if not on:
        return contextlib.nullcontext()
    from vllm.config import DeviceConfig, VllmConfig, set_current_vllm_config

    return set_current_vllm_config(VllmConfig(device_config=DeviceConfig(device="auto")))


def _faster(fast: str) -> None:
    """Before the network is loaded."""
    import torch
    from flash_head.src.pipeline import flash_head_pipeline as made

    made.USE_FP8_GEMM = fast == "all"
    match, network = made.match_and_blend_colors_torch, made.WanModelAudioProject
    # In 16 bit this turns an even wall green by 4 steps of 255 and lets the light flicker. In 32 bit nothing moves.
    made.match_and_blend_colors_torch = lambda pictures, start, much: match(pictures.float(), start.float(), much)
    network.from_pretrained = functools.partial(network.from_pretrained, torch_dtype=torch.bfloat16)


# --- what PyTorch compiled, kept for the next start ---
KEPT = 1  # raise it when something here changes what is compiled


def about(code: Path, way: str) -> dict:
    """What a pack belongs to. Another torch, card, code or way: another name, so it is never taken for this one."""
    from importlib.metadata import PackageNotFoundError, version

    def of(package: str) -> str:
        try:
            return version(package)
        except PackageNotFoundError:
            return ""
    try:
        card = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=30).stdout.strip()
        commit = (code / ".git/HEAD").read_text().strip()  # a checkout of one commit: the line is its number
    except (OSError, subprocess.TimeoutExpired):
        card = commit = ""
    return {"torch": of("torch"), "vllm": of("vllm"), "card": card, "code": commit, "way": way, "kept": KEPT}


class Compiled:
    """The folder in which PyTorch keeps what it compiled (TORCHINDUCTOR_CACHE_DIR), as one tar in `packs`. Missing, broken or of something else:
    it is compiled as without a pack, and a new one is written, first under a name of its own, so nobody ever reads half a pack."""

    def __init__(self, packs: Path, what: dict, here: Path | None = None):
        self.here = here or Path(tempfile.gettempdir()) / "compiled"
        self.known = all(what.get(k) for k in ("torch", "card", "code"))
        self.pack = packs / f"{hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:16]}.tar"
        self.found = 0  # files that came out of the pack

    def _files(self) -> int:
        return sum(f.is_file() for f in self.here.rglob("*"))

    def _empty(self) -> None:
        shutil.rmtree(self.here, ignore_errors=True)
        self.here.mkdir(parents=True, exist_ok=True)

    def unpack(self) -> bool:
        """Before torch is loaded. True: there is something, so the start is short."""
        self._empty()
        os.environ.update(TORCHINDUCTOR_CACHE_DIR=str(self.here), TORCHINDUCTOR_FX_GRAPH_CACHE="1")
        if not self.known:
            log("compiled pack: torch, card or code is not known, so none is used")
        elif self.pack.is_file():
            try:
                with tarfile.open(self.pack) as tar:
                    tar.extractall(self.here, filter="data")
                self.found = self._files()
            except (OSError, EOFError, tarfile.TarError) as e:
                log(f"compiled pack: broken ({type(e).__name__}); it compiles and writes a new one")
                self._empty()
        return self.found > 0

    def keep(self) -> bool:
        """After the warm-up. A pack that already held nearly all of it stays."""
        now = self._files()
        if not self.known or not now or now <= self.found * 1.1:
            return False
        part = self.pack.with_name(f"{self.pack.stem}-{os.getpid()}-{time.time_ns()}.part")
        try:
            self.pack.parent.mkdir(parents=True, exist_ok=True)
            for old in self.pack.parent.glob("*.part"):  # of a container that ended while it wrote
                if time.time() - old.stat().st_mtime > 3600:
                    old.unlink(missing_ok=True)
            with tarfile.open(part, "w") as tar:
                tar.add(self.here, arcname=".")
            size = part.stat().st_size
            os.replace(part, self.pack)
        except OSError as e:  # the call matters more: the next start compiles again
            log(f"compiled pack: not written ({type(e).__name__})")
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)
            return False
        log(f"compiled pack: written, {now} files, {size / 1e6:.0f} MB")
        return True


class FlashHead:
    """Continuous FlashHead generator (stream audio-encode mode of upstream generate_video.py)."""

    def __init__(self, code: Path, ckpt: Path, wav2vec: Path, image: Path, model_type: str, seed: int, fast: str = "", packs: Path | None = None):
        """`fast`: one of WAYS. `packs`: the folder that keeps what was compiled; None: every start compiles."""
        compiled = None
        if packs is not None:
            log("STEP unpacking")
            compiled = Compiled(packs, about(code, f"{model_type} {fast}"))
        short = compiled is not None and compiled.unpack()
        log("STEP loading")
        t0 = time.time()
        self.model_type, self.fast = model_type, fast
        if fast:
            os.environ["FLASHHEAD_LOSSY_ACCEL"] = "1"  # the makers' code reads it once, while it is imported
            _not_needed()
        os.chdir(code)  # upstream reads flash_head/configs/infer_params.yaml relative to its tree
        sys.path.insert(0, str(code))
        import torch
        if fast:
            _faster(fast)
        from flash_head.inference import get_audio_embedding, get_base_data, get_infer_params, get_pipeline, run_pipeline
        if os.environ.get("UAV_FLASHHEAD_EAGER", "0") == "1":
            # Private first-frame checks can skip the long autotune startup; model weights/precision are unchanged.
            from flash_head.src.pipeline import flash_head_pipeline
            flash_head_pipeline.COMPILE_MODEL = False
            flash_head_pipeline.COMPILE_VAE = False
        self.torch, self._emb, self._run = torch, get_audio_embedding, run_pipeline
        with _setting_of_vllm(fast == "all"):
            self.pipe = get_pipeline(world_size=1, ckpt_dir=str(ckpt), model_type=model_type, wav2vec_dir=str(wav2vec))
        if fast:
            encode = self.pipe.vae.encode  # the pictures come in 32 bit now
            self.pipe.vae.encode = lambda pictures: encode(pictures.to(self.pipe.param_dtype))
        log("STEP warming" if short else "STEP compiling")

        def base(img) -> None:
            show = lambda what: get_base_data(self.pipe, cond_image_path_or_dir=str(what), base_seed=seed, use_face_crop=False)  # noqa: E731
            self.image, self.mood, self.moods = Path(img), "", moods(Path(img))
            if not self.moods:
                return show(img)
            with tempfile.TemporaryDirectory() as d:  # the makers' code makes every PNG of a folder ready, and begins with the first by name
                for name, file in {"plain": self.image, **self.moods}.items():
                    shutil.copyfile(file, Path(d) / f"{name}.png")
                show(d)
        self._base = base
        self._base(image)
        p = get_infer_params()
        assert p["sample_rate"] == SR and p["tgt_fps"] == FPS, p
        self.motion = p["motion_frames_num"]
        self.slice = p["frame_num"] - self.motion
        self.a_end = p["cached_audio_duration"] * FPS
        self.a_start = self.a_end - p["frame_num"]
        self.dq = deque([0.0] * (SR * p["cached_audio_duration"]), maxlen=SR * p["cached_audio_duration"])
        self.load_s = round(time.time() - t0, 1)
        t1 = time.time()
        for i in range(3):  # first call compiles/tunes kernels (~30-150 s); never inside a call
            self.step(np.zeros(self.slice * SPF, np.float32))
            if short and i == 0:
                log("STEP recording")  # the first call reads what was compiled, the next ones record the graphs: two parts, so that it shows where a short start is long
        self.warm_s = round(time.time() - t1, 1)
        t2 = time.time()
        self.sample = self.step(np.zeros(self.slice * SPF, np.float32))[-1]  # colour reference for the idle library
        self.step_s = round(time.time() - t2, 3)
        log(f"FlashHead {model_type}: load {self.load_s}s, warm-up {self.warm_s}s, step {self.step_s}s "
            f"for {self.slice} frames ({self.slice / max(self.step_s, 1e-6):.0f} fps)")
        if compiled is not None:
            log("STEP packing")
            compiled.keep()

    def set_image(self, image: Path) -> None:
        """Another person on the loaded (and compiled) model: upstream's get_base_data sets the picture, the seed and the first motion anew; the voice
        heard before goes too, so nothing of the last person is left."""
        self._base(image)
        self.dq.extend([0.0] * self.dq.maxlen)
        self.sample = self.step(np.zeros(self.slice * SPF, np.float32))[-1]

    def feel(self, mood: str) -> None:
        """Before a turn: the picture that he speaks from. The model keeps the face it began with: from the smiling portrait he said "I am sorry to hear that"
        with a broad smile. Another mood than before begins at that picture; the same one, or a mood without a picture, changes nothing."""
        mood = mood if mood in self.moods else ""
        if mood != self.mood:
            self.pipe.reset_person_name(mood or "plain")
            self.mood = mood

    def mark(self) -> str:
        """Whose pictures these are, with which face, and from which model."""
        return hashlib.sha1(self.moods.get(self.mood, self.image).read_bytes() + f"{self.model_type} {self.fast}".encode()).hexdigest()[:12]

    def state(self) -> tuple | None:
        """What the next pictures go on from: the last movement and the sound heard before. None: this version of the makers' code has the movement under another name."""
        last = getattr(self.pipe, "latent_motion_frames", None)
        return None if last is None else (last.clone(), tuple(self.dq), self.mood)

    def back(self, state: tuple) -> None:
        self.feel(state[2])
        self.pipe.latent_motion_frames = state[0].clone()
        self.dq.extend(state[1])

    def step(self, audio: np.ndarray) -> np.ndarray:
        """audio: float32, slice*SPF samples -> uint8 BGR frames (slice, H, W, 3) for exactly that audio."""
        self.dq.extend(audio.tolist())
        emb = self._emb(self.pipe, np.array(self.dq, dtype=np.float32), self.a_start, self.a_end)
        video = self._run(self.pipe, emb)[self.motion:]
        self.torch.cuda.synchronize()
        if self.fast:
            video = video.round()  # else every value is cut down to the next whole one
        return video.cpu().numpy()[..., ::-1].astype(np.uint8)


def moods(image: Path) -> dict[str, Path]:
    """The same person with another face, in the same place of the picture: portrait_serious.png beside portrait.png. One that does not fit is left out."""
    found = {}
    for mood in ("serious",):
        file = image.with_name(f"portrait_{mood}.png")
        if file.is_file():
            plain, other = cv2.imread(str(image)), cv2.imread(str(file))
            if plain is not None and other is not None and plain.shape == other.shape:
                found[mood] = file
            else:
                log(f"{file.name} is not used: no picture, or another size than the portrait")
    return found


class Beginnings:
    """--keep: the first pictures of sentences that are said often (the cards), drawn while nobody needs the model, with the state of the model after them. When such a sentence
    begins an answer, its pictures are there at once and not after a second of drawing, and the next ones go on from that state. Never tried with a real model (30 December 2026)."""
    MOST = 40  # 22 MB each

    def __init__(self, fh, folder: Path, save, load):
        self.fh, self.folder, self.save, self.kept = fh, folder, save, {}
        folder.mkdir(parents=True, exist_ok=True)

        def read() -> None:
            for f in sorted(folder.glob("*.pt"), key=lambda f: -f.stat().st_mtime)[:self.MOST]:
                try:
                    self.kept.setdefault(f.stem, load(f))
                except Exception as e:  # noqa: BLE001 - it is drawn when it is needed
                    log(f"beginning {f.name} not read: {e!r}")
        self.reading = threading.Thread(target=read, daemon=True)
        self.reading.start()

    def take(self, begin: str | None, audio: np.ndarray) -> np.ndarray:
        got = self.kept.get(f"{self.fh.mark()}-{begin}") if begin else None
        if got is None:
            return self.fh.step(audio)
        self.fh.back(got[1])
        return got[0].copy()

    def draw(self, begin: str, audio: np.ndarray) -> None:
        name, before = f"{self.fh.mark()}-{begin}", self.fh.state()
        if name in self.kept or before is None or len(self.kept) >= self.MOST:
            return
        frames = self.fh.step(audio)
        self.kept[name] = got = (frames, self.fh.state())
        self.fh.back(before)

        def write() -> None:
            part = self.folder / f"{name}.part"
            self.save(got, part)
            part.replace(self.folder / f"{name}.pt")
        threading.Thread(target=write, daemon=True).start()


class Detail:
    """FlashHead Lite's VAE decoder loses fine texture (pores, lashes, hair strands): its frames measure about half the
    detail of the portrait, so speech looked softer than the idle clips. Each generated frame gets the portrait's own
    fine texture back: optical flow (frame -> portrait) warps the portrait's high-frequency luma onto the frame,
    used only where the warped portrait matches the frame (an open mouth / teeth keep FlashHead's own detail),
    plus a mild luma sharpen elsewhere. CPU, ~20 ms a frame, run on a thread pool."""

    def __init__(self, ref: np.ndarray, sigma=2.0, sharpen=0.35):
        self.s, self.sh = sigma, sharpen
        ry = cv2.cvtColor(ref, cv2.COLOR_BGR2YCrCb)[..., 0].astype(np.float32)
        self.rb = cv2.GaussianBlur(ry, (0, 0), sigma)
        self.rdet = ry - self.rb
        self.g0 = self.rb.clip(0, 255).astype(np.uint8)
        h, w = ry.shape
        self.gx, self.gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        self.pool = ThreadPoolExecutor(6)

    def one(self, f: np.ndarray) -> np.ndarray:
        if f.shape[:2] != self.rb.shape:
            return f
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        y = cv2.cvtColor(f, cv2.COLOR_BGR2YCrCb)
        fy = y[..., 0].astype(np.float32)
        fb = cv2.GaussianBlur(fy, (0, 0), self.s)
        fdet = fy - fb
        flow = dis.calc(fb.clip(0, 255).astype(np.uint8), self.g0, None)
        mx, my = self.gx + flow[..., 0], self.gy + flow[..., 1]
        wb = cv2.remap(self.rb, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        wd = cv2.remap(self.rdet, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        c = np.clip(1 - (np.abs(cv2.GaussianBlur(fb - wb, (0, 0), 2.5)) - 5) / 10, 0, 1)
        det = (1 - c) * fdet * (1 + self.sh) + c * np.where(np.abs(wd) > np.abs(fdet), wd, fdet)
        y[..., 0] = np.clip(fb + det, 0, 255).astype(np.uint8)
        return cv2.cvtColor(y, cv2.COLOR_YCrCb2BGR)

    def __call__(self, frames: np.ndarray) -> list:
        return list(self.pool.map(self.one, frames))


class Clear:
    """For FlashHead Pro in place of Detail. Pro's pictures are nearly as sharp as the portrait before they are packed, and the portrait's texture, moved
    pixel by pixel, makes laugh lines, jaw and collar jagged. So: the same light sharpening everywhere. And the model now and then paints green teeth (they
    are in its picture before any colour step, in 32 bit too): no pixel may be greener than both its red and its blue, except where the portrait itself is
    green, such as a tie. CPU, about 3 ms a picture."""

    def __init__(self, ref: np.ndarray, sharpen=0.25, reach=25):
        b, g, r = cv2.split(ref)
        green = (cv2.subtract(g, cv2.max(r, b)) > 3).astype(np.uint8)
        green = cv2.morphologyEx(green, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))  # single pixels are no tie
        self.sh, self.free = sharpen, cv2.dilate(green, np.ones((2 * reach + 1, 2 * reach + 1), np.uint8)) > 0  # he moves
        self.pool = ThreadPoolExecutor(6)

    def one(self, f: np.ndarray) -> np.ndarray:
        if f.shape[:2] != self.free.shape:
            return f
        b, g, r = cv2.split(f)
        y = cv2.cvtColor(cv2.merge((b, np.where(self.free, g, cv2.min(g, cv2.max(r, b))), r)), cv2.COLOR_BGR2YCrCb)
        y[..., 0] = cv2.addWeighted(y[..., 0], 1 + self.sh, cv2.GaussianBlur(y[..., 0], (0, 0), 1.0), -self.sh, 0)
        return cv2.cvtColor(y, cv2.COLOR_YCrCb2BGR)

    def __call__(self, frames: np.ndarray) -> list:
        return list(self.pool.map(self.one, frames))


LOOK = {"lite": Detail, "pro": Clear}  # what every picture of the model gets before it is sent


class IdleLib:
    """Pre-rendered living idle (LivePortrait clips of the same portrait: blinks, breathing, small head motion).
    FlashHead's own silent output is nearly still; these clips play while Nancy listens. Each clip plays forward
    then backward, so every clip ends where it started and the next one joins without a jump."""

    XF = 6
    face_enabled = False  # set per instance only for a hash-verified Nancy face library
    fits: list = []  # of each clip, if its index.json says so: for which reactions it is made, "fits": ["warm_smile"]. Such a clip comes only when it is asked for
    wanted: tuple | None = None  # (reaction, until when)
    points: dict | None = None  # where the face is in these clips (index.json, "points"): then the page may move it a little (frontend/src/session/steer.ts). Only with the yes of whom it shows

    def __init__(self, d: Path, size: int, colour_ref: np.ndarray | None = None, hd_on: bool = False,
                 anchor: Path | None = None):
        idx = json.loads((d / "index.json").read_text())
        self.clips, self.hd, self.states, self.fits = [], [], [], []
        self.state = "idle"
        self.face_enabled = False
        self.points = idx.get("points") if isinstance(idx.get("points"), dict) else None
        if idx.get("face_profile") == "nancy-sales-face-v1":
            if anchor is None or hashlib.sha256(anchor.read_bytes()).hexdigest() != idx.get("anchor_sha256"):
                raise ValueError("Face library must use the exact speaking-portrait bytes.")
            self.face_enabled = True
        for seg in idx["segments"]:
            filename = seg["file"]
            clip = (d / filename).resolve()
            if (clip.parent != d.resolve() or Path(filename).name != filename
                    or clip.suffix.lower() != ".mp4"):
                raise ValueError("Idle library entries must be direct local MP4 files.")
            cap, fr = cv2.VideoCapture(str(clip)), []
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                fr.append(cv2.resize(f, (size, size), interpolation=cv2.INTER_AREA) if f.shape[:2] != (size, size) else f)
            cap.release()
            if len(fr) > 2 * self.XF:
                self.clips.append(np.stack(fr))
                self.states.append(seg.get("state", "idle"))
                self.fits.append(frozenset(map(str, seg.get("fits") or ())))
                hdp = d / (Path(seg["file"]).stem + ".hd")
                self.hd.append(_read_hd(hdp) if (hd_on and hdp.exists()) else None)
        assert self.clips, "empty idle library"
        if self.face_enabled and not {"idle", "listening", "thinking"}.issubset(self.states):
            raise ValueError("Face library needs all three validated presence states.")
        gain0 = (idx.get("hd") or {}).get("colour_gain")
        if hd_on and gain0:  # HD clips were rendered with this gain; the 512 copies (blends) get the same
            g = np.array(gain0, np.float32)
            self.clips = [np.clip(c.astype(np.float32) * g, 0, 255).astype(np.uint8) for c in self.clips]
            colour_ref = None
        self.hd_ok = hd_on and all(h is not None and len(h) == len(c) for h, c in zip(self.hd, self.clips))
        if colour_ref is not None:  # match the clips' colour to FlashHead's output (same look idle <-> speech)
            face = (slice(90, 300), slice(170, 345))
            lib_mean = np.mean([c[len(c) // 2][face].reshape(-1, 3).mean(0) for c in self.clips], 0)
            gain = colour_ref[face].reshape(-1, 3).mean(0) / np.maximum(lib_mean, 1)
            gain = np.clip(gain, 0.9, 1.1).astype(np.float32)
            self.clips = [np.clip(c.astype(np.float32) * gain, 0, 255).astype(np.uint8) for c in self.clips]
            log(f"idle library colour gain {np.round(gain, 3).tolist()}")
        self.rng = np.random.default_rng(7)
        self.state = "idle"
        self.cur, self.i = self._pick(), 0
        log(f"idle library: {len(self.clips)} clips, {sum(len(c) for c in self.clips)} frames, hd={self.hd_ok}")

    def _pick(self):
        candidates = [i for i, state in enumerate(self.states) if state == self.state]
        candidates = candidates or [i for i, state in enumerate(self.states) if state == "idle"]
        if self.can_react:
            (reaction, until), self.wanted = self.wanted or ("", 0.0), None
            made = [i for i, fits in enumerate(self.fits) if reaction in fits] if time.monotonic() < until else []
            candidates = made or [i for i in candidates if not self.fits[i]] or [i for i, fits in enumerate(self.fits) if not fits] or candidates
        j = int(self.rng.choice(candidates or range(len(self.clips))))
        n = len(self.clips[j])
        # Face clips are authored with neutral start/end; do not play a blink backward.
        return [(j, i) for i in (range(n) if self.face_enabled else list(range(n)) + list(range(n - 2, -1, -1)))]


    def next(self):
        """-> (512 frame, pre-encoded HD bytes or None)"""
        if self.i >= len(self.cur):
            self.cur, self.i = self._pick(), 0
        j, i = self.cur[self.i]
        self.i += 1
        return self.clips[j][i], (self.hd[j][i] if self.hd_ok else None)

    def set_presence(self, state):
        if state in ("idle", "listening", "thinking"):
            # Switch at an anchored clip boundary, never jump to a random pose mid-clip.
            self.state = state

    @property
    def can_react(self) -> bool:
        return any(self.fits)

    def react(self, reaction: dict) -> None:
        """Wanted until it is too late for it. In doubt ("still") or when he shall be serious and no clip is made for that: one of the usual clips, which show nothing special."""
        ms = reaction.get("expires_ms")
        ms = ms if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms == ms else 1200
        if reaction.get("phase") in ("listening", "thinking"):
            self.wanted = str(reaction.get("reaction")), time.monotonic() + min(5000, max(100, ms)) / 1000

    set_state = set_presence  # name used by the Nancy face-library worker path


class CachedSilentMotion:
    """Same portrait and same model, rendered once before calls; frees the GPU while the caller speaks."""

    def __init__(self, frames, encode):
        self.frames = list(frames)
        if len(self.frames) < 2:
            raise ValueError("silent motion cache needs at least two frames")
        self.encoded = [encode(f) for f in self.frames]
        self.order = tuple(range(len(self.frames))) + tuple(range(len(self.frames) - 2, 0, -1))
        self.i = 0

    def next(self):
        k = self.order[self.i]
        self.i = (self.i + 1) % len(self.order)
        return self.frames[k], self.encoded[k]


class Avatars:
    """Every folder with a portrait.png is an avatar (portrait_hd.png and idle-lib/ if they are there). The start one is what the command line names."""

    KEEP = 2  # decoded clips are large: only the last two avatars stay in memory

    def __init__(self, fh, folder: Path | None, first: tuple, dress):
        self.fh, self.folder, self.first, self.dress = fh, folder, first, dress  # first: (image, hd_ref, idle_lib) of the start one
        self.looks: dict[str, tuple] = {}
        self.home = first[0].parent.name if folder and first[0].parent.parent == folder else ""  # the start one's own name: calling it changes nothing
        self.now: str | None = self.home  # None = nobody: the last change broke in the middle

    def wear(self, who: str) -> None:
        """Picture on the model, then its own fine texture, HD and clips. ValueError: no such avatar, and nothing was changed."""
        who = who or self.home
        if who == self.now:
            return
        parts = self.first
        if who != self.home:
            home = self.folder / who if self.folder and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", who) else None
            if home is None or not (home / "portrait.png").is_file():
                raise ValueError("no picture of this avatar on the face server")
            parts = home / "portrait.png", home / "portrait_hd.png", home / "idle-lib"
        t0, self.now = time.time(), None
        self.fh.set_image(parts[0])
        self.put_on(who, self.looks.pop(who) if who in self.looks else self.dress(*parts))
        log(f"avatar changed in {time.time() - t0:.1f}s")

    def put_on(self, who: str, look: tuple) -> None:
        self.fh.detail, self.fh.hd, self.fh.lib, self.fh.idle_source = look
        self.looks[who], self.now = look, who
        while len(self.looks) > self.KEEP:
            for part in self.looks.pop(next(iter(self.looks)))[:2]:
                if part is not None:
                    part.pool.shutdown(wait=False)


def _read_hd(p: Path) -> list:
    b, out, o = p.read_bytes(), [], 0
    while o + 4 <= len(b):
        n = struct.unpack_from("<I", b, o)[0]
        out.append(b[o + 4:o + 4 + n])
        o += 4 + n
    return out


class Wire:
    """--wire h264: all pictures of one connection as one H.264 stream, about 1 Mbit/s instead of 6.5 as JPEG 85. Every picture builds on the one before, so each one
    that is made here must be sent, in this order: Session.frame() does both under one lock. No picture waits for the next one."""

    CRF, KBIT, KBIT_HD = 20, 1500, 3000

    def __init__(self):
        import av

        av.CodecContext.create("libx264", "w")  # not in every build of FFmpeg
        self.av, self.encoder, self.n = av, None, 0

    def restart(self) -> None:
        """The next picture is a whole one."""
        self.encoder = None

    def make(self, picture) -> bytes:
        if isinstance(picture, bytes):  # HD clips lie ready as WebP
            picture = cv2.imdecode(np.frombuffer(picture, np.uint8), cv2.IMREAD_COLOR)
        h, w = (n // 2 * 2 for n in picture.shape[:2])
        frame = self.av.VideoFrame.from_ndarray(np.ascontiguousarray(picture[:h, :w]), format="bgr24")
        frame = frame.reformat(format="yuv420p", dst_colorspace="ITU601", dst_color_range="JPEG")
        if self.encoder is None or (self.encoder.width, self.encoder.height) != (w, h):
            kbit = self.KBIT if max(w, h) <= 720 else self.KBIT_HD
            e = self.av.CodecContext.create("libx264", "w")
            e.width, e.height, e.pix_fmt, e.thread_count = w, h, "yuv420p", 1
            e.color_range = 2  # 0 to 255, as in the pictures of the model: x264 takes it from here, not from its own words below
            e.time_base, e.framerate, e.gop_size, e.max_b_frames = Fraction(1, FPS), Fraction(FPS, 1), 1500, 0
            e.options = {"preset": "veryfast", "tune": "zerolatency", "crf": str(self.CRF), "maxrate": f"{kbit}k", "bufsize": f"{kbit // 2}k",
                         "x264-params": "repeat-headers=1:annexb=1:scenecut=0:colormatrix=smpte170m:colorprim=smpte170m:transfer=smpte170m"}
            self.encoder = e
        frame.pts, frame.time_base, frame.pict_type = self.n, Fraction(1, FPS), 0
        self.n += 1
        return b"".join(bytes(p) for p in self.encoder.encode(frame))


class Session:
    SETTLES = 14  # so many pictures after the last word at most, for a page that asked for them (B "settles"). Nothing is drawn for them: they are the rest of the last 28
    IDLE_LOW = 12  # generate the next idle chunk when fewer frames than this are queued (keeps idle latency low)

    def __init__(self, conn: socket.socket, fh: FlashHead, args):
        self.c, self.fh, self.args = conn, fh, args
        self.send_lock, self.lock = threading.Lock(), threading.Condition()
        self.alive = True
        self.idle_q: deque[tuple] = deque()       # listening pictures that wait: (512 frame, what enc() made of it)
        self.last_idle: np.ndarray | None = None  # the listening picture that was sent last
        self.last_sent = None                     # the same, as enc() made it
        self.turn: dict | None = None      # active turn state
        self.pending: dict | None = None   # begun, not yet started by the generator
        self.cancelled: set[int] = set()
        self.n_idle_sent = 0
        self.lib = fh.lib
        self.idle_source = getattr(fh, "idle_source", "FlashHead silence")
        self.xfading = False
        self.avatars = getattr(fh, "avatars", None)
        self.begins: Beginnings | None = getattr(fh, "begins", None)
        self.ahead: deque[tuple] = deque(maxlen=4)  # beginnings to draw when nothing else is to do
        self.want: str | None = None       # the avatar that V asked for, until the generator has it
        self.pace_lock = threading.Lock()  # held while an idle frame is chosen and sent: none of the old face is under way
        self.overlap = bool(getattr(args, "overlap", False))
        self.wire = Wire() if getattr(args, "wire", "jpeg") == "h264" else None

    # ---- io ----
    def send(self, typ: bytes, payload: bytes):
        with self.send_lock:
            self._put(typ, payload)

    def _put(self, typ: bytes, payload: bytes):
        self.c.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)

    def event(self, **kw):
        kw.setdefault("t", time.time())
        self.send(b"M", json.dumps(kw).encode())

    def frame(self, kind, turn, k, picture):
        with self.send_lock:  # an H.264 picture is made in the order in which it is sent, and none is made that is not sent
            if self.wire is not None:
                try:
                    picture = self.wire.make(picture)
                except Exception as e:  # noqa: BLE001  the rest of this call as JPEG
                    log(f"wire: H.264 broke ({e!r}); JPEG from here on")
                    self.wire = None
            if isinstance(picture, np.ndarray):
                picture = self._jpeg(picture)
            self._put(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + picture)

    def _jpeg(self, img: np.ndarray) -> bytes:
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.args.jpeg_q])[1].tobytes()

    def enc(self, img: np.ndarray):
        """512 frame -> what goes out: HD WebP (portrait texture, same pass as the idle library) or 512 JPEG. With --wire h264 the picture itself: frame() packs it."""
        if self.wire is not None:
            return self.fh.hd.one(img) if self.fh.hd is not None else img
        if self.fh.hd is not None:
            return cv2.imencode(".webp", self.fh.hd.one(img), [cv2.IMWRITE_WEBP_QUALITY, self.args.webp_q])[1].tobytes()
        return self._jpeg(img)

    def enc_many(self, frames):
        """ordered lazy iterator; HD frames are processed in parallel"""
        if self.fh.hd is not None:
            return self.fh.hd.pool.map(self.enc, frames)
        return map(self.enc, frames)

    def recv_exact(self, n):
        b = bytearray()
        while len(b) < n:
            x = self.c.recv(n - len(b))
            if not x:
                raise ConnectionError("closed")
            b += x
        return bytes(b)

    # ---- threads ----
    def reader(self):
        try:
            while self.alive:
                n = struct.unpack("<I", self.recv_exact(4))[0]
                body = self.recv_exact(n)
                typ, p = body[:1], body[1:]
                if typ == b"P":
                    self.send(b"P", p)
                elif typ == b"B":
                    msg = json.loads(p)
                    with self.lock:
                        if msg["turn"] in self.cancelled:
                            continue
                        self.pending = {"turn": msg["turn"], "audio": np.zeros(0, np.int16), "end": False, "k": 0, "seen": False,
                                        "pos": 0, "t_begin": time.time(), "t_first_audio": None,
                                        "emotion": msg.get("emotion"), "batches": [], "hold": bool(msg.get("hold")), "held_ms": 0.0, "before": None, "begin": msg.get("begin"), "mood": str(msg.get("mood") or ""), "settles": bool(msg.get("settles"))}
                        self.lock.notify_all()
                elif typ == b"A":
                    turn = struct.unpack("<II", p[:8])[0]
                    pcm = np.frombuffer(p[8:], "<i2")
                    with self.lock:
                        st = self.turn if (self.turn and self.turn["turn"] == turn) else self.pending
                        if st is not None and st["turn"] == turn and turn not in self.cancelled:
                            if st["t_first_audio"] is None:
                                st["t_first_audio"] = time.time()
                            st["audio"] = np.concatenate([st["audio"], pcm])
                            self.lock.notify_all()
                elif typ == b"Y" and self.begins is not None:
                    with self.lock:
                        self.ahead.append((p[:20].hex(), np.frombuffer(p[20:], "<i2")))
                elif typ == b"G":
                    turn = json.loads(p)["turn"]
                    with self.lock:
                        for st in (self.turn, self.pending):
                            if st is not None and st["turn"] == turn:
                                st["hold"] = False
                        self.lock.notify_all()
                elif typ == b"E":
                    turn = json.loads(p)["turn"]
                    with self.lock:
                        for st in (self.turn, self.pending):
                            if st is not None and st["turn"] == turn:
                                st["end"] = True
                        self.lock.notify_all()
                elif typ == b"C":
                    turn = json.loads(p)["turn"]
                    with self.lock:
                        self.cancelled.add(turn)
                        if self.pending and self.pending["turn"] == turn:
                            self.pending = None
                        self.lock.notify_all()
                    self.event(type="cancelled", turn=turn)
                elif typ == b"S" and isinstance(self.lib, IdleLib):
                    with self.lock:
                        self.lib.set_presence(json.loads(p).get("state"))
                elif typ == b"R" and getattr(self.lib, "can_react", False):
                    with self.lock:
                        self.lib.react(json.loads(p))
                elif typ == b"V" and self.avatars is not None:
                    who = str(json.loads(p).get("avatar") or "")
                    with self.pace_lock, self.lock:
                        free = self.turn is None and self.pending is None and self.want is None
                        if free:
                            self.want = who
                            self.idle_q.clear()
                            self.last_idle = self.last_sent = None
                            self.lock.notify_all()
                    if not free:
                        self.event(type="avatar", avatar=who, ok=False, problem="only before the first turn")
        except (ConnectionError, OSError):
            pass
        self.alive = False
        with self.lock:
            self.lock.notify_all()

    def pacer(self):
        """Idle frames at 25 fps until the first picture of a turn is ready, and again from the moment it is cancelled: the model needs a second for its next
        pictures or to end what it has begun, and a face that stands still for so long looks dead."""
        t_next = time.perf_counter()
        while self.alive:
            t_next += 1 / FPS
            with self.pace_lock:
                with self.lock:
                    st = self.turn
                    speaking = self.want is not None or (st is not None and st["seen"] and st["turn"] not in self.cancelled)
                    if self.lib is not None and not speaking and not self.idle_q and not self.xfading:
                        f, hdb = self.lib.next()
                        self.idle_q.append((f, hdb if hdb is not None else self.enc(f)))
                    if self.idle_q and not speaking:
                        self.last_idle, self.last_sent = self.idle_q.popleft()
                        self.lock.notify_all()
                    picture = None if speaking else self.last_sent
                if picture is not None:
                    try:
                        self.frame(0, 0, 0, picture)
                        self.n_idle_sent += 1
                    except OSError:
                        self.alive = False
                        return
            d = t_next - time.perf_counter()
            if d > 0:
                time.sleep(d)
            else:
                t_next = time.perf_counter()

    def _turn_audio(self, st, need: int):
        """float32 audio for the turn's next `need` samples (virtual timeline with av_shift), or None to wait."""
        shift = self.args.av_shift * SPF
        a = st["audio"]
        start = st["pos"] - shift  # index into the real audio
        have = len(a) - start
        if have < need and not st["end"]:
            return None
        out = np.zeros(need, np.float32)
        lo, hi = max(start, 0), min(start + need, len(a))
        if hi > lo:
            out[lo - start: hi - start] = a[lo:hi].astype(np.float32) / 32768.0
        return out

    def generator(self):
        with ThreadPoolExecutor(1) as out:  # with --overlap the pictures are sharpened, encoded and sent while the next ones are made
            self._generate(out)

    def _generate(self, out: ThreadPoolExecutor):
        fh = self.fh
        need = fh.slice * SPF
        feel = getattr(fh, "feel", lambda mood: None)
        under_way = None  # the last pictures of this turn, not all sent yet
        while self.alive:
            if under_way is not None and (under_way.done() or self.turn is None or self.turn["turn"] in self.cancelled):
                under_way.result()
                under_way = None
            if self.want is not None:
                self._change()
                continue
            with self.lock:
                if self.turn is None and self.pending is not None:  # a turn starts at a chunk boundary
                    self.turn, self.pending = self.pending, None
                st = self.turn
                audio = ahead = None
                if st is not None:
                    if st["turn"] in self.cancelled:
                        self._finish(st, True)
                        continue
                    audio = self._turn_audio(st, need)
                    if audio is None:
                        self.lock.wait(0.02)
                        continue
                elif self.ahead and self.lib is not None:
                    ahead = self.ahead.popleft()
                    audio = self._turn_audio({"audio": ahead[1], "pos": 0, "end": False}, need)
                elif self.lib is not None or len(self.idle_q) >= self.IDLE_LOW:
                    self.lock.wait(0.02)
                    continue
            if ahead is not None:
                if audio is not None:
                    feel("")
                    self.begins.draw(ahead[0], audio)
                continue
            tg = time.time()
            if st is not None and st["pos"] == 0:
                st["t_generate_started"] = tg
                st["before"] = getattr(fh, "state", lambda: None)()
                feel(st["mood"])
            if self.begins is not None and st is not None and st["pos"] == 0:
                frames = self.begins.take(st["begin"], audio)
            else:
                frames = fh.step(audio if audio is not None else np.zeros(need, np.float32))
            if st is None:
                frames = self._detailed(frames)
                made = list(zip(frames, self.enc_many(frames)))
                with self.lock:
                    if self.want is None:  # else these are pictures of the avatar before
                        self.idle_q.extend(made)
                continue
            tgen = time.time() - tg
            if under_way is not None:
                under_way.result()  # one after the other, never two
            with self.lock:
                total = -(-(len(st["audio"]) + self.args.av_shift * SPF) // SPF) if st["end"] else None
            st["pos"] += need
            under_way = out.submit(self._speak, st, frames, tgen, total)
            if not self.overlap or (total is not None and st["pos"] >= total * SPF):  # its last pictures: nothing begins before they are out
                under_way.result()
                under_way = None

    def _detailed(self, frames):
        return self.fh.detail(frames) if self.fh.detail is not None and self.fh.hd is None else frames

    def _speak(self, st, frames, tgen: float, total: int | None) -> None:
        """Pictures of a turn, up to the end of its (shifted) audio; the rest continue as idle."""
        if st["turn"] in self.cancelled:
            return  # the listening pictures are going on already
        frames = self._detailed(frames)
        if not st["seen"]:
            ready = time.time()
            with self.lock:
                while st["hold"] and self.alive and st["turn"] not in self.cancelled:  # he listens on: the caller may not have finished
                    self.lock.wait(0.05)
            st["held_ms"] = round((time.time() - ready) * 1000, 1)
            with self.pace_lock, self.lock:  # no listening picture is under way and none comes after this one, so last_idle is what the caller sees now
                if st["turn"] in self.cancelled:
                    return
                st["seen"] = True
                self.idle_q.clear()
        tail, send, k0 = [], [], st["k"]  # tail: what the model drew after the last word, already in silence: it closes the mouth itself
        for i, f in enumerate(frames):
            k = k0 + len(send)
            if total is not None and k >= total:
                tail.append(f)
                continue
            if k < 6 and self.last_idle is not None:  # 6-frame blend from the last idle frame (no pose pop)
                a = (6 - k) / 7
                f = cv2.addWeighted(self.last_idle, a, f, 1 - a, 0)
            send.append(f)
        for f, jb in zip(send, self.enc_many(send)):
            k = st["k"]
            if st["turn"] in self.cancelled:
                return
            try:
                self.frame(1, st["turn"], k, jb)
                if k == 0:
                    st["t_first_frame"] = time.time()
                    self.event(type="first_frame", turn=st["turn"],
                               audio_rx_to_first_frame_ms=round((st["t_first_frame"] - (st["t_first_audio"] or st["t_begin"])) * 1000, 1),
                               audio_rx_to_generate_ms=round((st["t_generate_started"] - (st["t_first_audio"] or st["t_begin"])) * 1000, 1),
                               held_ms=st["held_ms"], feat_ms=0, first_batch_ms=round(tgen * 1000, 1), batch=len(frames))
            except OSError:
                self.alive = False
                return
            st["k"] += 1
        st["batches"].append([len(frames), round(tgen * 1000, 1)])
        ends = tail[:self.SETTLES] if st["settles"] else []
        for i, jb in enumerate(self.enc_many(ends)):  # the page shows them after the sound, so that his face does not stop with the last word
            if st["turn"] in self.cancelled:
                return
            try:
                self.frame(1, st["turn"], total + i, jb)
            except OSError:
                self.alive = False
                return
        tail = tail[len(ends):] or ends[-1:]
        if tail and self.lib is not None:  # speech -> idle crossfade, encoded here (off the pacer)
            with self.lock:
                self.xfading = True
                lib_fr = [self.lib.next() for _ in range(IdleLib.XF)]
            xf = [cv2.addWeighted(tail[0], 1 - (i + 1) / (IdleLib.XF + 1), lf, (i + 1) / (IdleLib.XF + 1), 0)
                  for i, (lf, _) in enumerate(lib_fr)]
            made = list(zip(xf, self.enc_many(xf)))
            with self.lock:
                if st["turn"] not in self.cancelled:
                    self.idle_q.extend(made)
                self.xfading = False
            tail = []
        with self.lock:
            if tail and st["turn"] not in self.cancelled:
                self.idle_q.extend((f, self.enc(f)) for f in tail)
            if total is not None and st["k"] >= total:
                self._finish(st, False)

    def _change(self) -> None:
        """In the generator's thread, so nothing else uses the model."""
        who, problem = self.want, ""
        try:
            self.avatars.wear(who)
        except Exception as e:  # noqa: BLE001  the call gets no video rather than the face of somebody else
            problem = str(e)[:200] or type(e).__name__
            log(f"avatar not changed: {problem}")
        with self.lock:
            self.lib, self.idle_source = self.fh.lib, self.fh.idle_source
        with self.send_lock:
            if self.wire is not None:
                self.wire.restart()  # nothing of the face before is in the first picture of the new one
        try:
            self.event(type="avatar", avatar=who, ok=not problem, **({"problem": problem} if problem else {"idle": self.idle_source, "moods": sorted(getattr(self.fh, "moods", ())),
                                                                                                        **({"can_react": True} if getattr(self.lib, "can_react", False) else {}), **self._points()}))
        except OSError:
            self.alive = False
        if problem:
            self.alive = False  # `want` stays: no picture goes out any more on this connection; the backend closes it
        else:
            self.want = None

    def _finish(self, st, cancelled):
        """In the generator's thread, which holds self.lock."""
        self.turn = None
        if cancelled and not st["seen"] and st["before"] is not None:
            self.fh.back(st["before"])  # nobody saw or heard it, so the next answer does not go on from it
        self.cancelled.discard(st["turn"]) if not cancelled else None
        rec = {"type": "turn_done", "turn": st["turn"], "frames": st["k"], "cancelled": cancelled,
               "audio_s": round(len(st["audio"]) / SR, 3), "batches": st["batches"][-40:]}
        if "t_first_frame" in st and st["t_first_audio"]:
            rec["audio_rx_to_first_frame_ms"] = round((st["t_first_frame"] - st["t_first_audio"]) * 1000, 1)
        threading.Thread(target=self._safe_event, args=(rec,), daemon=True).start()
        log(json.dumps({k: v for k, v in rec.items() if k != "batches"}))

    def _points(self) -> dict:
        points = getattr(self.lib, "points", None)
        return {"points": points} if points else {}

    def _safe_event(self, rec):
        try:
            self.event(**rec)
        except OSError:
            pass

    def run(self):
        capability = ({"motion_profile": "nancy-sales-face-v1",
                       "motion_channels": ["facial_idle", "audio_lips"]}
                      if getattr(self.lib, "face_enabled", False) else {})
        try:
            self.event(type="hello", fake=False, frames=0,
                       renderer=getattr(self.fh, "display_name", f"SoulX-FlashHead {self.fh.model_type.capitalize()}")
                       + (" HD" if self.fh.hd is not None else ""),
                       idle=self.idle_source, load_s=self.fh.load_s,
                       can_hold=True, **({"can_keep": True} if self.begins is not None else {}), first_batch=self.fh.slice, batch=self.fh.slice, step_s=self.fh.step_s,
                       **({"wire": "h264"} if self.wire is not None else {}), **({"can_change": True} if self.avatars is not None else {}),
                       can_settle=True,
                       **({"can_feel": True, "moods": sorted(getattr(self.fh, "moods", ()))} if hasattr(self.fh, "feel") else {}),
                       **({"can_react": True} if getattr(self.lib, "can_react", False) else {}), **self._points(), **capability)
        except OSError:
            return
        ths = [threading.Thread(target=f, daemon=True) for f in (self.pacer, self.reader)]
        for t in ths:
            t.start()
        try:
            # In the thread of the caller, which also loaded and warmed the model: PyTorch keeps the recorded graphs of "max-autotune" for the thread that made them.
            self.generator()
        finally:  # also when the model broke: the backend sees a closed line and the call goes on by voice
            self.alive = False
            with contextlib.suppress(OSError):
                self.c.shutdown(socket.SHUT_RDWR)
            for t in ths:
                t.join(10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", type=Path, required=True, help="SoulX-FlashHead source tree (pinned)")
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--wav2vec", type=Path, required=True)
    ap.add_argument("--image", type=Path, required=True, help="Nancy portrait (consented): 512x512 for FlashHead; FlashTalk centre-crops to 416x720")
    ap.add_argument("--engine", choices=("flashhead", "flashtalk"), default="flashhead",
                    help="flashtalk = SoulX-FlashTalk-14B (InfiniteTalk-derived); launch with torchrun for N GPUs")
    ap.add_argument("--model-type", choices=("lite", "pro"), default="lite", help="FlashHead variant")
    ap.add_argument("--prompt", default=None, help="FlashTalk text prompt (default: neutral talking prompt)")
    ap.add_argument("--cpu-offload", action="store_true", help="FlashTalk single-GPU low-VRAM mode (not real-time)")
    ap.add_argument("--ft-frame-num", type=int, default=None,
                    help="FlashTalk chunk length 4k+1 (vendor 33); shorter = lower latency, unvalidated quality")
    ap.add_argument("--fast", choices=WAYS, default="", help="FlashHead Pro only: the makers' faster way. no-fp8: 26.3 pictures a second on an RTX PRO 6000 "
                    "(29 December 2026); all: with 8 bit too, which needs vLLM")
    ap.add_argument("--compiled", type=Path, default=None, help="folder that keeps what PyTorch compiled, so that the next start does not compile again")
    ap.add_argument("--keep", type=Path, default=None, help="off without it. Folder for the first pictures of sentences that are said often (class Beginnings)")
    ap.add_argument("--overlap", action="store_true", help="make the next pictures of a turn while the last ones are encoded and sent")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--av-shift", type=int, default=0, help="frames the mouth is delayed against the audio")
    ap.add_argument("--jpeg-q", type=int, default=92)
    ap.add_argument("--wire", choices=("jpeg", "h264"), default="jpeg", help="how the pictures travel to the server of the website: each one as a JPEG (WebP with HD), "
                    "or all as one H.264 stream, which needs PyAV with x264; without it they go as JPEG")
    ap.add_argument("--no-detail", action="store_true", help="send FlashHead's pictures as they are: without Detail (lite) or Clear (pro)")
    ap.add_argument("--hd-ref", type=Path, default=None, help="high-res portrait crop (same framing) -> HD output")
    ap.add_argument("--hd-size", type=int, default=1024)
    ap.add_argument("--webp-q", type=int, default=80)
    ap.add_argument("--threads", type=int, default=0, help="for HD pictures. 0 counts the cores of the whole machine, which is too many in a container with a limit")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--idle-lib", type=Path, default=None, help="LivePortrait idle clips (index.json) for listening")
    ap.add_argument("--avatars", type=Path, default=None,
                    help="folder with one folder for each avatar (portrait.png, portrait_hd.png, idle-lib/): a call may choose one")
    ap.add_argument("--cache-idle-chunks", type=int, choices=range(0, 13), default=0,
                    help="opt-in: pre-render silent motion before serving, without extra work during calls")
    args = ap.parse_args()
    args.image, args.ckpt, args.wav2vec = args.image.resolve(), args.ckpt.resolve(), args.wav2vec.resolve()
    if args.threads:
        cv2.setNumThreads(1)  # the pictures are shared out among our own threads already
    if args.wire == "h264":
        try:
            Wire()
        except Exception as e:  # noqa: BLE001  no PyAV, or one without x264
            log(f"wire: no H.264 here ({e!r}); the pictures go as JPEG")
            args.wire = "jpeg"
    if args.engine == "flashtalk":
        from flashtalk_engine import DEFAULT_PROMPT, FlashTalk
        if args.idle_lib or args.hd_ref or not args.no_detail:
            log("flashtalk: idle library, HD and Detail are 512x512 FlashHead tools; disabled for 416x720 output")
        args.idle_lib, args.hd_ref, args.no_detail = None, None, True
        fh = FlashTalk(args.code.resolve(), args.ckpt, args.wav2vec, args.image, args.seed,
                       prompt=args.prompt or DEFAULT_PROMPT, cpu_offload=args.cpu_offload, frame_num=args.ft_frame_num)
        if fh.rank != 0:  # sequence-parallel helper ranks never open a socket
            fh.follow()
            return
    else:
        if args.fast and args.model_type != "pro":
            ap.error("--fast is only for --model-type pro")
        fh = FlashHead(args.code.resolve(), args.ckpt, args.wav2vec, args.image, args.model_type, args.seed, args.fast, args.compiled and args.compiled.resolve())

    def dress(image: Path, hd_ref: Path | None, clips: Path | None) -> tuple:
        """Everything of one person beside the model: (detail, hd, lib, idle_source). The model already shows `image`."""
        detail, hd = None if args.no_detail else LOOK[args.model_type](cv2.imread(str(image))), None
        if hd_ref and hd_ref.exists():
            from detail_hd import DetailHD
            hd = DetailHD(cv2.imread(str(hd_ref)), args.hd_size, threads=args.threads or max(4, (os.cpu_count() or 8) - 4))
            log(f"HD output {args.hd_size}px WebP q{args.webp_q}, {hd.pool._max_workers} threads")
        lib = (IdleLib(clips.resolve(), 512, detail(fh.sample[None])[0] if detail else fh.sample, hd_on=hd is not None, anchor=image)
               if clips and (clips / "index.json").exists() else None)
        source = "LivePortrait idle library" if lib else f"{getattr(fh, 'display_name', 'FlashHead').split()[0]} silence"
        if lib is None and args.cache_idle_chunks:
            fh.lib, fh.hd = None, hd
            enc = Session(None, fh, args).enc  # encoder only; no socket operations
            frames = []
            for _ in range(args.cache_idle_chunks):
                batch = fh.step(np.zeros(fh.slice * SPF, np.float32))
                if detail is not None and hd is None:
                    batch = detail(batch)
                frames.extend(batch)
            lib, source = CachedSilentMotion(frames, enc), "FlashHead cached silent motion"
        return detail, hd, lib, source

    first = (args.image, args.hd_ref, args.idle_lib)
    log("STEP clips")
    fh.avatars = None
    if args.keep and args.engine == "flashhead":
        fh.begins = Beginnings(fh, args.keep.resolve(), fh.torch.save, lambda f: fh.torch.load(f, map_location="cuda", weights_only=False))
    avatars = Avatars(fh, args.avatars and args.avatars.resolve(), first, dress)
    avatars.put_on(avatars.home, dress(*first))
    if args.avatars and args.engine == "flashhead":  # FlashTalk's other ranks would have to change too: not built
        fh.avatars = avatars
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(1)
    log(f"READY port {args.port} fake=False renderer={getattr(fh, 'display_name', 'SoulX-FlashHead-' + args.model_type)}")
    n = 0
    while True:
        c, _ = srv.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        n += 1
        log(f"session {n} connected")
        if avatars.now is None:  # a change broke in the middle: back to the start picture. If that fails too, the server ends and says so
            avatars.wear("")
        try:
            Session(c, fh, args).run()
        except Exception as e:  # noqa: BLE001  one broken session never stops the server
            log(f"session {n} error: {e!r}")
        finally:
            c.close()
        log(f"session {n} closed")


if __name__ == "__main__":
    main()
