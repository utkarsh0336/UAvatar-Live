"""SoulX-FlashHead live avatar server: the same wire protocol as benchmark/musetalk/pod/mt_stream_server.py,
so the UAvatar-Live backend and browser are unchanged. One caller at a time, 127.0.0.1 only (reached via SSH tunnel).

FlashHead generates the WHOLE face (expressions, head motion, blinks, lips) from one portrait + audio, in chunks of
`slice` frames (24 for Lite) that continue from the previous chunk's motion. This server runs one continuous
generator: silence while idle (a living listener), the turn's TTS audio while Nancy speaks, so idle and speech are
one unbroken motion stream.

  backend -> server: B {"turn"} | A <u32 turn><u32 seq> PCM16 16 kHz | E {"turn"} | C {"turn"} | P {...} | S {...}
                     V {"avatar": id}  optional, before the first turn: the picture and listening clips of this avatar ("" = the
                     one the server started with). Only when hello says "can_change". Answer: M {"type":"avatar","avatar","ok"};
                     from V until then no frame is sent, and after "ok" every frame shows that avatar
  server -> backend: F <u8 kind><u32 turn><u32 k><u32 base><f64 t> JPEG (kind 0 idle, 1 turn frame k) | M event | P

Turn frame k shows the mouth for audio frame k - av_shift (av_shift > 0 delays the mouth, in frames).
Nothing here starts, stops or provisions cloud resources.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import re
import socket
import struct
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

SR, FPS = 16000, 25
SPF = SR // FPS  # 640 samples per frame


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class FlashHead:
    """Continuous FlashHead generator (stream audio-encode mode of upstream generate_video.py)."""

    def __init__(self, code: Path, ckpt: Path, wav2vec: Path, image: Path, model_type: str, seed: int):
        t0 = time.time()
        self.model_type = model_type
        os.chdir(code)  # upstream reads flash_head/configs/infer_params.yaml relative to its tree
        sys.path.insert(0, str(code))
        import torch
        from flash_head.inference import get_audio_embedding, get_base_data, get_infer_params, get_pipeline, run_pipeline
        if os.environ.get("UAV_FLASHHEAD_EAGER", "0") == "1":
            # Private first-frame checks can skip the long autotune startup; model weights/precision are unchanged.
            from flash_head.src.pipeline import flash_head_pipeline
            flash_head_pipeline.COMPILE_MODEL = False
            flash_head_pipeline.COMPILE_VAE = False
        self.torch, self._emb, self._run = torch, get_audio_embedding, run_pipeline
        self.pipe = get_pipeline(world_size=1, ckpt_dir=str(ckpt), model_type=model_type, wav2vec_dir=str(wav2vec))
        self._base = lambda img: get_base_data(self.pipe, cond_image_path_or_dir=str(img), base_seed=seed, use_face_crop=False)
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
        for _ in range(3):  # first call compiles/tunes kernels (~30-150 s); never inside a call
            self.step(np.zeros(self.slice * SPF, np.float32))
        self.warm_s = round(time.time() - t1, 1)
        t2 = time.time()
        self.sample = self.step(np.zeros(self.slice * SPF, np.float32))[-1]  # colour reference for the idle library
        self.step_s = round(time.time() - t2, 3)
        log(f"FlashHead {model_type}: load {self.load_s}s, warm-up {self.warm_s}s, step {self.step_s}s "
            f"for {self.slice} frames ({self.slice / max(self.step_s, 1e-6):.0f} fps)")

    def set_image(self, image: Path) -> None:
        """Another person on the loaded (and compiled) model: upstream's get_base_data sets the picture, the seed and the first motion anew; the voice
        heard before goes too, so nothing of the last person is left."""
        self._base(image)
        self.dq.extend([0.0] * self.dq.maxlen)
        self.sample = self.step(np.zeros(self.slice * SPF, np.float32))[-1]

    def step(self, audio: np.ndarray) -> np.ndarray:
        """audio: float32, slice*SPF samples -> uint8 BGR frames (slice, H, W, 3) for exactly that audio."""
        self.dq.extend(audio.tolist())
        emb = self._emb(self.pipe, np.array(self.dq, dtype=np.float32), self.a_start, self.a_end)
        video = self._run(self.pipe, emb)[self.motion:]
        self.torch.cuda.synchronize()
        return video.cpu().numpy()[..., ::-1].astype(np.uint8)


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


class IdleLib:
    """Pre-rendered living idle (LivePortrait clips of the same portrait: blinks, breathing, small head motion).
    FlashHead's own silent output is nearly still; these clips play while Nancy listens. Each clip plays forward
    then backward, so every clip ends where it started and the next one joins without a jump."""

    XF = 6
    face_enabled = False  # set per instance only for a hash-verified Nancy face library

    def __init__(self, d: Path, size: int, colour_ref: np.ndarray | None = None, hd_on: bool = False,
                 anchor: Path | None = None):
        idx = json.loads((d / "index.json").read_text())
        self.clips, self.hd, self.states = [], [], []
        self.state = "idle"
        self.face_enabled = False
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


class Session:
    IDLE_LOW = 12  # generate the next idle chunk when fewer frames than this are queued (keeps idle latency low)

    def __init__(self, conn: socket.socket, fh: FlashHead, args):
        self.c, self.fh, self.args = conn, fh, args
        self.send_lock, self.lock = threading.Lock(), threading.Condition()
        self.alive = True
        self.idle_q: deque[bytes] = deque()
        self.last_idle: np.ndarray | None = None
        self.last_jpeg: bytes | None = None
        self.turn: dict | None = None      # active turn state
        self.pending: dict | None = None   # begun, not yet started by the generator
        self.cancelled: set[int] = set()
        self.n_idle_sent = 0
        self.lib = fh.lib
        self.idle_source = getattr(fh, "idle_source", "FlashHead silence")
        self.xfading = False
        self.avatars = getattr(fh, "avatars", None)
        self.want: str | None = None       # the avatar that V asked for, until the generator has it
        self.pace_lock = threading.Lock()  # held while an idle frame is chosen and sent: none of the old face is under way

    # ---- io ----
    def send(self, typ: bytes, payload: bytes):
        with self.send_lock:
            self.c.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)

    def event(self, **kw):
        kw.setdefault("t", time.time())
        self.send(b"M", json.dumps(kw).encode())

    def frame(self, kind, turn, k, jpeg):
        self.send(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + jpeg)

    def enc(self, img: np.ndarray) -> bytes:
        """512 frame -> wire bytes: HD WebP (portrait texture, same pass as the idle library) or 512 JPEG."""
        if self.fh.hd is not None:
            return cv2.imencode(".webp", self.fh.hd.one(img), [cv2.IMWRITE_WEBP_QUALITY, self.args.webp_q])[1].tobytes()
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, self.args.jpeg_q])[1].tobytes()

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
                        self.pending = {"turn": msg["turn"], "audio": np.zeros(0, np.int16), "end": False, "k": 0,
                                        "pos": 0, "t_begin": time.time(), "t_first_audio": None,
                                        "emotion": msg.get("emotion"), "batches": []}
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
                elif typ == b"V" and self.avatars is not None:
                    who = str(json.loads(p).get("avatar") or "")
                    with self.pace_lock, self.lock:
                        free = self.turn is None and self.pending is None and self.want is None
                        if free:
                            self.want = who
                            self.idle_q.clear()
                            self.last_idle = self.last_jpeg = None
                            self.lock.notify_all()
                    if not free:
                        self.event(type="avatar", avatar=who, ok=False, problem="only before the first turn")
        except (ConnectionError, OSError):
            pass
        self.alive = False
        with self.lock:
            self.lock.notify_all()

    def pacer(self):
        """Idle frames at 25 fps whenever no turn owns the stream."""
        t_next = time.perf_counter()
        while self.alive:
            t_next += 1 / FPS
            with self.pace_lock:
                with self.lock:
                    speaking = self.turn is not None or self.want is not None
                    if self.lib is not None and not speaking and not self.idle_q and not self.xfading:
                        f, hdb = self.lib.next()
                        self.last_idle = f
                        self.idle_q.append(hdb if hdb is not None else self.enc(f))
                    jpeg = self.idle_q.popleft() if (self.idle_q and not speaking) else None
                    if jpeg is not None:
                        self.last_jpeg = jpeg
                        self.lock.notify_all()
                    jpeg = jpeg or (None if speaking else self.last_jpeg)
                if jpeg is not None:
                    try:
                        self.frame(0, 0, 0, jpeg)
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
        fh = self.fh
        need = fh.slice * SPF
        while self.alive:
            if self.want is not None:
                self._change()
                continue
            with self.lock:
                if self.turn is None and self.pending is not None:  # a turn starts at a chunk boundary
                    self.turn, self.pending = self.pending, None
                    self.idle_q.clear()  # unshown idle frames are dropped; speech starts now
                st = self.turn
                audio = None
                if st is not None:
                    if st["turn"] in self.cancelled:
                        self._finish(st, True)
                        continue
                    audio = self._turn_audio(st, need)
                    if audio is None:
                        self.lock.wait(0.02)
                        continue
                elif self.lib is not None or len(self.idle_q) >= self.IDLE_LOW:
                    self.lock.wait(0.02)
                    continue
            tg = time.time()
            if st is not None and st["k"] == 0:
                st["t_generate_started"] = tg
            frames = fh.step(audio if audio is not None else np.zeros(need, np.float32))
            if fh.detail is not None and fh.hd is None:
                frames = fh.detail(frames)
            tgen = time.time() - tg
            if st is None:
                jp = list(self.enc_many(frames))
                with self.lock:
                    if self.want is None:  # else these are pictures of the avatar before
                        self.idle_q.extend(jp)
                        self.last_idle = frames[-1]
                continue
            # speech: frames up to the end of the turn's (shifted) audio are turn frames; the rest continue as idle
            total = -(-(len(st["audio"]) + self.args.av_shift * SPF) // SPF) if st["end"] else None
            tail, send, k0 = [], [], st["k"]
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
                    break
                try:
                    self.frame(1, st["turn"], k, jb)
                except OSError:
                    self.alive = False
                    return
                if k == 0:
                    st["t_first_frame"] = time.time()
                    self.event(type="first_frame", turn=st["turn"],
                               audio_rx_to_first_frame_ms=round((st["t_first_frame"] - (st["t_first_audio"] or st["t_begin"])) * 1000, 1),
                               audio_rx_to_generate_ms=round((st["t_generate_started"] - (st["t_first_audio"] or st["t_begin"])) * 1000, 1),
                               feat_ms=0, first_batch_ms=round(tgen * 1000, 1), batch=len(frames))
                st["k"] += 1
            st["pos"] += need
            st["batches"].append([len(frames), round(tgen * 1000, 1)])
            if tail and self.lib is not None:  # speech -> idle crossfade, encoded here (off the pacer)
                with self.lock:
                    self.xfading = True
                    lib_fr = [self.lib.next() for _ in range(IdleLib.XF)]
                xf = [cv2.addWeighted(tail[0], 1 - (i + 1) / (IdleLib.XF + 1), lf, (i + 1) / (IdleLib.XF + 1), 0)
                      for i, (lf, _) in enumerate(lib_fr)]
                xb = list(self.enc_many(xf))
                with self.lock:
                    self.idle_q.extend(xb)
                    self.last_idle = lib_fr[-1][0]
                    self.xfading = False
                tail = []
            with self.lock:
                if tail:
                    self.idle_q.extend(self.enc(f) for f in tail)
                    self.last_idle = tail[-1]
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
        try:
            self.event(type="avatar", avatar=who, ok=not problem, **({"problem": problem} if problem else {"idle": self.idle_source}))
        except OSError:
            self.alive = False
        if problem:
            self.alive = False  # `want` stays: no picture goes out any more on this connection; the backend closes it
        else:
            self.want = None

    def _finish(self, st, cancelled):
        """Caller holds self.lock."""
        self.turn = None
        self.cancelled.discard(st["turn"]) if not cancelled else None
        rec = {"type": "turn_done", "turn": st["turn"], "frames": st["k"], "cancelled": cancelled,
               "audio_s": round(len(st["audio"]) / SR, 3), "batches": st["batches"][-40:]}
        if "t_first_frame" in st and st["t_first_audio"]:
            rec["audio_rx_to_first_frame_ms"] = round((st["t_first_frame"] - st["t_first_audio"]) * 1000, 1)
        threading.Thread(target=self._safe_event, args=(rec,), daemon=True).start()
        log(json.dumps({k: v for k, v in rec.items() if k != "batches"}))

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
                       first_batch=self.fh.slice, batch=self.fh.slice, step_s=self.fh.step_s,
                       **({"can_change": True} if self.avatars is not None else {}), **capability)
        except OSError:
            return
        ths = [threading.Thread(target=f, daemon=True) for f in (self.pacer, self.reader, self.generator)]
        for t in ths:
            t.start()
        ths[1].join()
        self.alive = False
        ths[2].join()  # the generator lets go of the model before the next call takes it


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
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--av-shift", type=int, default=0, help="frames the mouth is delayed against the audio")
    ap.add_argument("--jpeg-q", type=int, default=92)
    ap.add_argument("--no-detail", action="store_true", help="send FlashHead frames without texture re-injection")
    ap.add_argument("--hd-ref", type=Path, default=None, help="high-res portrait crop (same framing) -> HD output")
    ap.add_argument("--hd-size", type=int, default=1024)
    ap.add_argument("--webp-q", type=int, default=80)
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--idle-lib", type=Path, default=None, help="LivePortrait idle clips (index.json) for listening")
    ap.add_argument("--avatars", type=Path, default=None,
                    help="folder with one folder for each avatar (portrait.png, portrait_hd.png, idle-lib/): a call may choose one")
    ap.add_argument("--cache-idle-chunks", type=int, choices=range(0, 13), default=0,
                    help="opt-in: pre-render silent motion before serving, without extra work during calls")
    args = ap.parse_args()
    args.image, args.ckpt, args.wav2vec = args.image.resolve(), args.ckpt.resolve(), args.wav2vec.resolve()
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
        fh = FlashHead(args.code.resolve(), args.ckpt, args.wav2vec, args.image, args.model_type, args.seed)

    def dress(image: Path, hd_ref: Path | None, clips: Path | None) -> tuple:
        """Everything of one person beside the model: (detail, hd, lib, idle_source). The model already shows `image`."""
        detail, hd = None if args.no_detail else Detail(cv2.imread(str(image))), None
        if hd_ref and hd_ref.exists():
            from detail_hd import DetailHD
            hd = DetailHD(cv2.imread(str(hd_ref)), args.hd_size, threads=max(4, (os.cpu_count() or 8) - 4))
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
    fh.avatars = None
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
