"""MuseTalk 1.5 streaming avatar server for one UAvatar-Live benchmark (one caller at a time).

Listens on 127.0.0.1 only. The UAvatar-Live backend reaches it through an SSH tunnel. Nothing here starts,
stops or provisions cloud resources.

Wire format, both directions: <u32 length><u8 type><payload>, where length counts type + payload.
  backend -> server
    b'B' JSON {"turn": n}                  a reply turn begins
    b'A' <u32 turn><u32 seq> PCM16 16 kHz  one TTS chunk of that turn, in order
    b'E' JSON {"turn": n}                  no more audio for the turn
    b'C' JSON {"turn": n}                  cancel (barge-in): stop at once
    b'P' JSON {"t": x}                     ping; echoed back as b'P'
    b'S' JSON {"state": s}                 caller-side state: idle | listening | thinking (silent behaviour)
  server -> backend
    b'F' <u8 kind><u32 turn><u32 k><u32 base><f64 t_sent> JPEG   kind 0 = idle, 1 = turn frame k
    b'M' JSON event / timing record
    b'P' JSON ping echo

Idle frames stream at 25 fps from the prepared base loop, so the call never freezes. Turn frames are sent as soon as
they are generated (the browser schedules them against the turn's audio). Base frames continue across turns: turn frame
k uses base index b0 + k, and idle resumes after the last turn frame.

--fake: no torch. It draws an audio-driven mouth box with a simulated batch delay. Used only for the local
rehearsal of transport, timing and interruption; it is never reported as MuseTalk.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pickle
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from still_idle import StillIdle, StillIdleState  # noqa: E402
from lib_idle import IdleLibrary, LibraryIdleState  # noqa: E402

FPS = 25
SR = 16000
SPF = SR // FPS  # 640 audio samples per video frame
CTX_FRAMES = 25  # left audio context kept for whisper features at chunk starts (1.0 s)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class Avatar:
    """Prepared base loop: frames, face boxes, blend masks, VAE latents (from prep_avatar.py)."""

    def __init__(self, d: Path, need_latents: bool):
        meta = json.loads((d / "avatar.json").read_text())
        self.n = meta["frames"]
        self.pingpong = meta.get("cycle") == "ping-pong"   # second half = first half reversed
        self.segments = meta.get("segments") or {}  # emotion -> [start, end) forward frames (InfiniteTalk clips)
        if (d / "frames").is_dir():
            self.frames = [cv2.imread(str(d / "frames" / f"{i:08d}.png")) for i in range(self.n)]
        else:  # compact bundle: decode the base video and rebuild the ping-pong cycle, then check reference frames
            cap, raw = cv2.VideoCapture(str(d / meta["video_file"])), []
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                raw.append(f)
            self.frames = raw + raw[::-1]
            assert len(self.frames) == self.n, (len(self.frames), self.n)
            for ref in sorted((d / "ref_frames").glob("*.png")):
                diff = float(np.abs(cv2.imread(str(ref)).astype(int) - self.frames[int(ref.stem)].astype(int)).mean())
                log(f"decoded frame {int(ref.stem)} vs prepared: mean abs diff {diff:.3f}")
                assert diff < 1.0, "decoded base frames differ from the prepared ones"
        self.masks = [cv2.imread(str(d / "masks" / f"{i:08d}.png"), cv2.IMREAD_GRAYSCALE) for i in range(self.n)]
        with open(d / "coords.pkl", "rb") as f:
            self.coords = pickle.load(f)
        with open(d / "mask_coords.pkl", "rb") as f:
            self.mask_coords = pickle.load(f)
        self.latents = None
        if need_latents:
            import torch
            self.latents = torch.load(d / "latents.pt", map_location="cpu")
        self.idle_jpeg = [encode(f) for f in self.frames]
        self.idle_source = "raw base (talking clip)"
        self.idle_mid: list[bytes] = []
        self.walker: IdleWalker | None = None
        self.src_id = hashlib.sha256(b"".join(self.idle_jpeg[:: max(1, self.n // 8)])).hexdigest()[:16]
        log(f"avatar {d.name}: {self.n} frames {self.frames[0].shape[1]}x{self.frames[0].shape[0]}")


class IdleWalker:
    """Natural idle without visible looping ("video texture" over the listening frames).

    The base is one 149-frame clip played forward then reversed (ping-pong), so the old idle repeated exactly every
    11.9 s and half of it was reversed motion. The walker plays only FORWARD frames, at native 25 fps (no slow-down,
    no interpolation), and at random segment ends jumps to another point whose frame is as close to the next frame as
    an ordinary frame step is (no visible cut). Recently shown frames are avoided, so segments come in a new order
    each time. Speech still starts from the walker's current base frame, so there is no pose jump."""

    def __init__(self, idle_jpeg: list[bytes], forward_n: int, seed: int | None = None):
        self.n = forward_n
        small = [cv2.resize(cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_GRAYSCALE), (112, 56),
                            interpolation=cv2.INTER_AREA).astype(np.float32) for j in idle_jpeg[:forward_n]]
        S = np.stack(small).reshape(forward_n, -1)
        D = np.stack([np.abs(S - S[i]).mean(-1) for i in range(forward_n)])  # frame-to-frame visual distance (row by row: n^2 x pixels would not fit in RAM for long bases)
        step = np.array([D[i, i + 1] for i in range(forward_n - 1)])
        self.thr = float(np.percentile(step, 90))  # a jump may be no larger than a 90th-percentile natural step
        self.jumps = []
        for i in range(forward_n):
            nxt = min(i + 1, forward_n - 1)
            c = [j for j in range(forward_n - 1) if abs(j - nxt) > 12 and D[nxt, j] <= self.thr]
            self.jumps.append(sorted(c, key=lambda j: D[nxt, j]))
        far = [[j for j in range(forward_n - 1) if abs(j - min(i + 1, forward_n - 1)) > 12] for i in range(forward_n)]
        self.best = [min(far[i], key=lambda j: D[min(i + 1, forward_n - 1), j]) for i in range(forward_n)]
        self.rng = np.random.default_rng(seed)
        self.recent: list[int] = []
        self.seg_left = self._seg()
        self.n_jump_points = sum(1 for c in self.jumps if c)

    def _seg(self) -> int:
        return int(self.rng.integers(25, 100))   # 1-4 s of continuous native motion between jumps

    def next(self, c: int, cycle_n: int, seg: list | None = None) -> int:
        """seg = [a, b): emotion segment of the base; the path stays inside it while an invisible jump allows."""
        f = c if c < self.n else cycle_n - 1 - c  # a reversed-half index (after speech) maps to its forward frame
        self.recent = (self.recent + [f])[-150:]
        self.seg_left -= 1
        inside = (lambda j: seg[0] <= j < seg[1]) if seg else (lambda j: True)
        must = f >= self.n - 2 or (seg is not None and f + 1 >= seg[1])
        if (self.seg_left <= 0 or must) and self.jumps[f]:
            fresh = [j for j in self.jumps[f] if all(abs(j - r) > 6 for r in self.recent[-100:])]
            pool = [j for j in (fresh or self.jumps[f]) if inside(j)] or fresh or self.jumps[f]
            j = int(pool[int(self.rng.integers(0, min(len(pool), 4)))])
            self.seg_left = self._seg()
            return j
        if must:                                   # clip end without an invisible jump: closest-looking frame
            self.seg_left = self._seg()
            return int(self.best[f])
        return f + 1


def make_idle_mid(av) -> None:
    """--idle-slow: half-speed listening loop. The talking base moves its head/jaw like speech even with the mouth
    closed; showing every base frame twice as long (with a 50/50 blend in between) makes the listener calmer while
    the cursor stays on real base frames, so speech still starts and ends without a pose jump."""
    t0 = time.time()
    dec = [cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR) for j in av.idle_jpeg]
    av.idle_mid = [encode(cv2.addWeighted(dec[i], 0.5, dec[(i + 1) % av.n], 0.5, 0)) for i in range(av.n)]
    av.idle_source += ", half speed"
    log(f"idle half-speed blends: {av.n} in {time.time() - t0:.2f}s")


def encode(img, q=88) -> bytes:
    ok, b = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return b.tobytes()


def blend(av: Avatar, bi: int, face) -> np.ndarray:
    """MuseTalk's get_image_blending (PIL paste with the prepared mask), done with numpy for speed."""
    from musetalk.utils.blending import get_image_blending  # noqa: E402  (imported lazily: real mode only)
    x1, y1, x2, y2 = av.coords[bi]
    face = cv2.resize(face.astype(np.uint8), (x2 - x1, y2 - y1))
    return get_image_blending(av.frames[bi].copy(), face, [x1, y1, x2, y2], av.masks[bi], av.mask_coords[bi])


class Engine:
    """Real MuseTalk 1.5: whisper-tiny features -> UNet (single step) -> VAE decode, fp16 on CUDA."""

    def __init__(self, models: Path, device: str):
        import torch
        from transformers import WhisperModel
        sys.path.insert(0, str(models.parent))
        os.chdir(models.parent)  # MuseTalk loads models/... relative paths
        from musetalk.utils.utils import load_all_model
        from musetalk.utils.audio_processor import AudioProcessor
        self.torch = torch
        self.device = torch.device(device)
        t0 = time.time()
        self.vae, self.unet, self.pe = load_all_model(unet_model_path=str(models / "musetalkV15/unet.pth"),
                                                      vae_type="sd-vae",
                                                      unet_config=str(models / "musetalkV15/musetalk.json"),
                                                      device=self.device)
        half = self.device.type == "cuda"
        self.dtype = torch.float16 if half else torch.float32
        self.pe = self.pe.to(self.device, self.dtype)
        self.vae.vae = self.vae.vae.to(self.device, self.dtype)
        self.unet.model = self.unet.model.to(self.device, self.dtype)
        self.ap = AudioProcessor(feature_extractor_path=str(models / "whisper"))
        self.whisper = WhisperModel.from_pretrained(str(models / "whisper")).to(self.device, self.dtype).eval()
        self.whisper.requires_grad_(False)
        self.timesteps = torch.tensor([0], device=self.device)
        self.load_s = time.time() - t0
        log(f"models loaded in {self.load_s:.1f}s on {self.device} ({self.dtype})")

    def prompts(self, audio16: np.ndarray):
        """Per-frame whisper prompts for this audio (MuseTalk get_whisper_chunk, same padding 2/2)."""
        feats = self.ap.feature_extractor(audio16.astype(np.float32), return_tensors="pt",
                                          sampling_rate=SR).input_features
        with self.torch.no_grad():
            return self.ap.get_whisper_chunk([feats], self.device, self.dtype, self.whisper, len(audio16), fps=FPS,
                                             audio_padding_length_left=2, audio_padding_length_right=2)

    def generate(self, prompts, latents):
        t = self.torch
        with t.no_grad():
            feat = self.pe(prompts.to(self.device, self.dtype))
            lat = t.cat(latents, 0).to(self.device, self.dtype)
            pred = self.unet.model(lat, self.timesteps, encoder_hidden_states=feat).sample
            return self.vae.decode_latents(pred.to(self.device, self.dtype))  # list of BGR uint8 256x256

    def warmup(self, av: Avatar):
        t0 = time.time()
        a = (np.random.default_rng(0).standard_normal(SR) * 0.05).astype(np.float32)
        p = self.prompts(a)
        for bs in (4, 8, 16):
            self.generate(p[:bs], [av.latents[i % av.n] for i in range(bs)])
        if self.device.type == "cuda":
            self.torch.cuda.synchronize()
        log(f"warmup {time.time() - t0:.2f}s")

    def listening_idle(self, av: Avatar, cache: Path | None, batch: int = 16) -> None:
        """Replace the raw base frames of the idle loop with MuseTalk renders on silent audio.

        The base is a talking clip, so its raw frames show a moving mouth. Rendering every base frame on silence
        closes the mouth while the base keeps its blinks and head motion, and makes idle and speech frames come from
        the same renderer (no texture change at turn start/end). Cached as JPEGs; reused when the cache matches.
        """
        t0 = time.time()
        key = f"{av.n}-{av.src_id}"
        if cache and (cache / "key.txt").is_file() and (cache / "key.txt").read_text() == key:
            av.idle_jpeg = [(cache / f"{i:05d}.jpg").read_bytes() for i in range(av.n)]
            av.idle_source = "listening (cached MuseTalk silence render)"
            log(f"listening idle loaded from cache in {time.time() - t0:.2f}s")
            return
        todo = av.n // 2 if av.pingpong else av.n  # ping-pong: second half is the first half reversed
        # silence prompts are the same for every frame; whisper takes at most 30 s, so build 2 s and repeat its middle
        p1 = self.prompts(np.zeros(2 * FPS * SPF, np.float32))
        p = p1[FPS:FPS + 1].repeat(todo, *([1] * (p1.dim() - 1)))
        out = []
        for k in range(0, todo, batch):
            ks = list(range(k, min(todo, k + batch)))
            faces = self.generate(p[ks], [av.latents[i] for i in ks])
            out += [encode(blend(av, i, f)) for i, f in zip(ks, faces)]
        if av.pingpong:
            out = out + out[::-1]
        av.idle_jpeg, av.idle_source = out, "listening (MuseTalk silence render)"
        if cache:
            cache.mkdir(parents=True, exist_ok=True)
            for i, j in enumerate(out):
                (cache / f"{i:05d}.jpg").write_bytes(j)
            (cache / "key.txt").write_text(key)
        log(f"listening idle rendered: {av.n} frames in {time.time() - t0:.2f}s")


class Session:
    def __init__(self, conn: socket.socket, av: Avatar, eng: Engine | None, out: Path, args):
        self.c, self.av, self.eng, self.out, self.args = conn, av, eng, out, args
        self.send_lock = threading.Lock()
        self.state_lock = threading.Lock()
        self.base = 0              # next idle base index
        self.half = False          # --idle-slow: next idle frame is the blend between base and base+1
        self.active: int | None = None   # turn currently owning the stream
        self.cancelled: set[int] = set()
        self.jobs: queue.Queue = queue.Queue()
        self.turns: dict[int, dict] = {}
        self.alive = True
        self.still = None
        if getattr(av, "still", None):
            lib = getattr(av, "lib", None)
            self.still = LibraryIdleState(av.still, lib) if lib else StillIdleState(av.still)

    # ---- io ----
    def send(self, typ: bytes, payload: bytes):
        with self.send_lock:
            self.c.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)

    def event(self, **kw):
        kw.setdefault("t", time.time())
        self.send(b"M", json.dumps(kw).encode())

    def frame(self, kind, turn, k, base, jpeg):
        self.send(b"F", struct.pack("<BIIId", kind, turn, k, base, time.time()) + jpeg)

    def recv_exact(self, n):
        b = bytearray()
        while len(b) < n:
            x = self.c.recv(n - len(b))
            if not x:
                raise ConnectionError("closed")
            b += x
        return bytes(b)

    # ---- threads ----
    def idle_loop(self):
        t_next = time.perf_counter()
        while self.alive:
            t_next += 1 / FPS
            with self.state_lock:
                idle = self.active is None
                b = self.base
                mid = False
                jpeg = None
                if idle and self.still is not None:
                    jpeg, b, _ = self.still.next()  # neutral hold (blinks, breathing) or settling after a reply
                    self.base = b
                    if jpeg is None:
                        jpeg = self.av.idle_jpeg[b]
                elif idle:
                    if self.av.walker is not None:
                        self.base = self.av.walker.next(self.base, self.av.n)
                    elif self.av.idle_mid and not self.half:
                        self.half = True          # show base b now, the b/b+1 blend next tick
                    else:
                        mid, self.half = bool(self.av.idle_mid), False
                        self.base = (self.base + 1) % self.av.n
            if idle:
                try:
                    self.frame(0, 0, 0, b, jpeg or (self.av.idle_mid[b] if mid else self.av.idle_jpeg[b]))
                except OSError:
                    self.alive = False
                    return
            d = t_next - time.perf_counter()
            if d > 0:
                time.sleep(d)
            else:
                t_next = time.perf_counter()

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
                    turn, seg = msg["turn"], self.av.segments.get(msg.get("emotion") or "")
                    with self.state_lock:
                        b0 = (self.base + self.args.lead_frames) % self.av.n
                        if self.still is not None:  # speech starts from the neutral anchor (no pose jump)
                            b0 = (self.still.speech_base() + self.args.lead_frames) % self.av.n
                        if seg:  # each InfiniteTalk clip starts on the reference picture (= the anchor pose)
                            b0 = seg[0] + self.args.lead_frames
                    self.turns[turn] = {"b0": b0, "audio": np.zeros(0, np.int16), "done": 0, "t_begin": time.time(),
                                        "frames": [], "end": False, "seg": seg or None, "emotion": msg.get("emotion")}
                    self.jobs.put(("begin", turn, None))
                elif typ == b"A":
                    turn, seq = struct.unpack("<II", p[:8])
                    self.jobs.put(("audio", turn, (seq, np.frombuffer(p[8:], "<i2").copy(), time.time())))
                elif typ == b"E":
                    self.jobs.put(("end", json.loads(p)["turn"], None))
                elif typ == b"S":  # conversation state for the silent behaviour (idle / listening / thinking)
                    state = json.loads(p).get("state", "")
                    with self.state_lock:
                        if hasattr(self.still, "set_presence"):
                            self.still.set_presence(state)
                elif typ == b"C":
                    turn = json.loads(p)["turn"]
                    self.cancelled.add(turn)
                    with self.state_lock:
                        if self.active == turn:
                            self.release(turn)
                    self.event(type="cancelled", turn=turn)
                    self.jobs.put(("end", turn, None))  # worker finishes it as cancelled and saves the partial clip
        except (ConnectionError, OSError):
            pass
        self.alive = False
        self.jobs.put(("quit", 0, None))

    def release(self, turn):
        """Caller holds state_lock. Idle resumes after the turn's last sent frame."""
        st = self.turns.get(turn)
        if st is not None:
            if st.get("path") and st["done"]:
                self.base = st["path"][st["done"] - 1]
            else:
                self.base = (st["b0"] + st["done"]) % self.av.n
            self.half = False
            if self.still is not None:
                self.still.settle_from(self.fwd(self.base))
        self.active = None

    def fwd(self, c: int) -> int:
        """Index in the ping-pong cycle -> the same picture's forward frame index."""
        half = self.av.n // 2 if self.av.pingpong else self.av.n
        return c if c < half else self.av.n - 1 - c

    def speech_base(self, st, j: int) -> int:
        """--speech-forward: frame j of a reply follows a forward-only, non-repeating path (walker jumps between
        similar frames) instead of the ping-pong cycle, so long replies never play the clip backwards."""
        if not (self.args.speech_forward and self.av.walker is not None):
            return (st["b0"] + j) % self.av.n
        path = st.setdefault("path", [])
        while len(path) <= j:
            path.append(self.fwd(st["b0"]) if not path else self.av.walker.next(path[-1], self.av.n, st.get("seg")))
        return path[j]

    def worker(self):
        while self.alive:
            kind, turn, data = self.jobs.get()
            if kind == "quit":
                return
            st = self.turns.get(turn)
            if st is None:
                continue
            if turn in self.cancelled:
                if kind == "end":
                    self.finish(turn, cancelled=True)
                continue
            if kind == "begin":
                continue
            if kind == "audio":
                seq, pcm, t_rx = data
                st["audio"] = np.concatenate([st["audio"], pcm])
                st.setdefault("t_first_audio", t_rx)
                self.render(turn, st, seq)
            elif kind == "end":
                self.finish(turn, cancelled=False)

    def render(self, turn, st, seq):
        total = len(st["audio"]) // SPF
        k0 = st["done"]
        if total <= k0:
            return
        ctx0 = max(0, k0 - CTX_FRAMES)
        local = st["audio"][ctx0 * SPF:].astype(np.float32) / 32768.0
        t0 = time.time()
        if self.eng:
            prompts = self.eng.prompts(local)
            if self.args.lip_smooth:  # centred [1,2,1]/4 over frames: fewer jittery mouth changes, no added delay
                q = self.eng.torch.cat([prompts[:1], prompts, prompts[-1:]], 0)
                prompts = 0.25 * q[:-2] + 0.5 * q[1:-1] + 0.25 * q[2:]
        t_feat = time.time() - t0
        k = k0
        first_bs = self.args.first_batch
        while k < total:
            if turn in self.cancelled or not self.alive:
                return
            bs = first_bs if k == 0 else self.args.batch
            ks = list(range(k, min(total, k + bs)))
            bases = [self.speech_base(st, j) for j in ks]
            tg = time.time()
            if self.eng:
                d = self.args.lip_delay  # frame j shows the mouth for audio frame j - d (measured lead correction)
                faces = self.eng.generate(prompts[[max(0, j - d - ctx0) for j in ks]], [self.av.latents[b] for b in bases])
                imgs = [blend(self.av, b, f) for b, f in zip(bases, faces)]
            else:
                time.sleep(self.args.fake_batch_ms / 1000)
                imgs = [self.fake_frame(b, local, j - ctx0) for b, j in zip(bases, ks)]
            tgen = time.time() - tg
            for j, b, img in zip(ks, bases, imgs):
                if turn in self.cancelled:
                    return
                jpg = encode(img)
                with self.state_lock:
                    if j == 0:
                        self.active = turn
                    if self.active != turn:
                        return
                self.frame(1, turn, j, b, jpg)
                st["frames"].append(jpg)
                st["done"] = j + 1
                if j == 0:
                    st["t_first_frame"] = time.time()
                    self.event(type="first_frame", turn=turn,
                               audio_rx_to_first_frame_ms=round((st["t_first_frame"] - st["t_first_audio"]) * 1000, 1),
                               feat_ms=round(t_feat * 1000, 1), first_batch_ms=round(tgen * 1000, 1), batch=len(ks))
            st.setdefault("batches", []).append([len(ks), round(tgen * 1000, 1)])
            k = ks[-1] + 1

    def fake_frame(self, b, local, li):
        img = self.av.frames[b].copy()
        seg = local[max(0, li * SPF): (li + 1) * SPF]
        lvl = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        x1, y1, x2, y2 = self.av.coords[b]
        cx, cy = (x1 + x2) // 2, y1 + int((y2 - y1) * 0.72)
        cv2.ellipse(img, (cx, cy), ((x2 - x1) // 6, 2 + int(min(1.0, lvl * 8) * (y2 - y1) * 0.12)), 0, 0, 360,
                    (40, 40, 160), -1)
        cv2.putText(img, "FAKE RENDERER (rehearsal)", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        return img

    def finish(self, turn, cancelled):
        st = self.turns.pop(turn, None)
        if st is None:
            return
        with self.state_lock:
            if self.active == turn:
                self.release(turn)
            elif self.active is None and st["done"] == 0:
                pass
        rec = {"type": "turn_done", "turn": turn, "frames": st["done"], "cancelled": cancelled,
               "audio_s": round(len(st["audio"]) / SR, 3), "batches": st.get("batches", [])}
        if "t_first_frame" in st:
            rec["audio_rx_to_first_frame_ms"] = round((st["t_first_frame"] - st["t_first_audio"]) * 1000, 1)
        self.event(**rec)
        log(json.dumps(rec))
        threading.Thread(target=self.save_clip, args=(turn, st, cancelled), daemon=True).start()

    def save_clip(self, turn, st, cancelled):
        if not st["frames"]:
            return
        d = self.out / f"turn{turn:03d}{'_cancelled' if cancelled else ''}"
        d.mkdir(parents=True, exist_ok=True)
        for i, j in enumerate(st["frames"]):
            (d / f"{i:05d}.jpg").write_bytes(j)
        with wave.open(str(d / "audio.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes(st["audio"][: len(st["frames"]) * SPF].tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(d / "%05d.jpg"), "-i",
                        str(d / "audio.wav"), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(self.out / f"{d.name}.mp4")], check=False)

    def run(self):
        # hello goes first: a readiness probe connects, reads the 5-byte header and disconnects at once. A client that
        # is already gone must end only its own session, never the server (BrokenPipe here used to kill it).
        try:
            self.event(type="hello", fake=self.eng is None, frames=self.av.n, idle=self.av.idle_source,
                       load_s=getattr(self.eng, "load_s", None), first_batch=self.args.first_batch,
                       batch=self.args.batch)
        except OSError:
            self.alive = False
            return
        ths = [threading.Thread(target=f, daemon=True) for f in (self.idle_loop, self.reader, self.worker)]
        for t in ths:
            t.start()
        ths[1].join()
        self.alive = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--avatar", required=True, type=Path)
    ap.add_argument("--models", type=Path, help="MuseTalk models/ dir (inside the pinned source tree)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--device", default="cuda:0")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--fake-batch-ms", type=float, default=30)
    ap.add_argument("--first-batch", type=int, default=4)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lead-frames", type=int, default=8)
    ap.add_argument("--raw-idle", action="store_true", help="idle loop = raw base frames (talking mouth); default renders "
                    "the base on silence so Nancy listens with a closed mouth")
    ap.add_argument("--idle-slow", action="store_true", help="(rejected 2026-12-12: looked slow-motion) half-speed idle")
    ap.add_argument("--lip-smooth", action="store_true", help="centred temporal smoothing of audio prompts (A/B 2026-12-12)")
    ap.add_argument("--idle-walk", action="store_true", help="forward-only, non-repeating idle walk at native speed")
    ap.add_argument("--idle-cache", type=Path, help="cache dir for the listening idle frames")
    ap.add_argument("--idle-still", type=int, default=-1, metavar="FRAME",
                    help="neutral listening idle: hold this calm base frame with real blinks and breathing (still_idle.py)")
    ap.add_argument("--blink-frames", default="124,125,126,127", help="base frames of one real blink (eyes closing/closed)")
    ap.add_argument("--lip-delay", type=int, default=0, help="frames the mouth is delayed against the audio (lead fix)")
    ap.add_argument("--speech-forward", action="store_true", help="speech frames follow a forward-only path (no reversal)")
    ap.add_argument("--idle-lib", type=Path, help="with --idle-still: cached alive-idle library (lib_idle.py, index.json)")
    args = ap.parse_args()
    args.avatar, args.out = args.avatar.resolve(), args.out.resolve()
    args.idle_cache = args.idle_cache.resolve() if args.idle_cache else None  # Engine chdirs into the MuseTalk tree
    args.models = args.models.resolve() if args.models else None
    args.out.mkdir(parents=True, exist_ok=True)
    av = Avatar(args.avatar, need_latents=not args.fake)
    eng = None if args.fake else Engine(args.models, args.device)
    if eng:
        eng.warmup(av)
        if not args.raw_idle:
            eng.listening_idle(av, args.idle_cache.resolve() if args.idle_cache else None)
    elif not args.raw_idle and args.idle_cache and (args.idle_cache / "00000.jpg").exists():
        # --fake rehearsal: reuse a listening render cached earlier by a real GPU run (no new rendering)
        av.idle_jpeg = [(args.idle_cache / f"{i:05d}.jpg").read_bytes() for i in range(av.n)]
        av.idle_source = "listening (cached MuseTalk silence render)"
    if args.idle_slow:
        make_idle_mid(av)
    if args.idle_walk:
        t0 = time.time()
        av.walker = IdleWalker(av.idle_jpeg, av.n // 2 if av.pingpong else av.n)
        av.idle_source += ", forward-only walk"
        log(f"idle walker: {av.walker.n} forward frames, {av.walker.n_jump_points} jump points, "
            f"threshold {av.walker.thr:.2f}, built in {time.time() - t0:.2f}s")
    if args.speech_forward and av.walker is None:
        av.walker = IdleWalker(av.idle_jpeg, av.n // 2 if av.pingpong else av.n)
    if args.idle_still >= 0:
        t0 = time.time()
        half = av.n // 2 if av.pingpong else av.n
        frames = [cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR) for j in av.idle_jpeg[:half]]
        box = json.loads((args.avatar / "avatar.json").read_text())["face_box_first"]
        av.still = StillIdle(frames, args.idle_still, [int(x) for x in args.blink_frames.split(",")], box, encode)
        av.idle_source += f", neutral hold on frame {args.idle_still} (blinks, breathing)"
        log(f"still idle: anchor {args.idle_still}, blink ECC {[round(c, 3) for c in av.still.blink_align_cc]}, "
            f"{len(av.still.near)} near-anchor frames, built in {time.time() - t0:.2f}s")
        if args.idle_lib and (args.idle_lib / "index.json").exists():
            t0 = time.time()
            av.lib = IdleLibrary(args.idle_lib.resolve(), encode, log)
            av.idle_source += ", cached alive-idle library (idle / listening / thinking)"
            log(f"idle library loaded in {time.time() - t0:.1f}s")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(1)
    log(f"READY port {args.port} fake={args.fake}")
    (args.out / "READY").write_text(json.dumps({"t": time.time(), "fake": args.fake,
                                                "load_s": getattr(eng, "load_s", None)}))
    n = 0
    while True:
        c, _ = srv.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        n += 1
        log(f"session {n} connected")
        try:
            Session(c, av, eng, args.out / f"session{n:02d}", args).run()
        except Exception as e:  # noqa: BLE001  one broken session never stops the server
            log(f"session {n} error: {e!r}")
        finally:
            c.close()
        log(f"session {n} closed")


if __name__ == "__main__":
    main()
