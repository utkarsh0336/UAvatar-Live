"""Live (streaming) avatar renderer client: forwards each turn's TTS audio to a streaming avatar server and relays its
frames to the caller's browser. Benchmark wiring only: enabled with LIVE_AVATAR=musetalk, off by default, and the
hosted deployment does not set it.

The avatar server (benchmark/musetalk/pod/mt_stream_server.py) runs on a GPU Pod and is reached through an SSH tunnel
on 127.0.0.1:LIVE_AVATAR_PORT. This client never starts, stops or provisions anything.

Frames go to the browser as binary WebSocket messages:
  <u32 MAGIC><u8 kind><u32 turn><u32 k><u32 base> JPEG    (kind 0 = idle base frame, 1 = frame k of the turn)
Audio messages start with the turn id (a small number), so MAGIC cannot collide with them.

LIVE_PICTURES=small (off by default) is for phones on mobile data: see Lane and SmallPictures.
"""
from __future__ import annotations

import io
import hashlib
import json
import os
import socket
import struct
import threading
import time
from collections import deque
from fractions import Fraction
from typing import Callable

import numpy as np

from .avatar import resample_24k_to_16k
from .sales_motion import CUES, worker_profile
from .ws import WebSocket

FRAME_MAGIC = 0xAF00AF00
FPS = 25


class FaceStream:
    """The face server may send its pictures as one H.264 stream (--wire h264): about 1 Mbit/s on the way from the rented card to here instead of 6.5.
    Every picture builds on the one before, so all of them are opened, in their order, also those that nobody gets to see."""

    START = b"\0\0\0\1"

    def __init__(self):
        import av
        self.av, self.reader = av, av.CodecContext.create("h264", "r")

    def open(self, data: bytes):
        """-> the picture as a frame of PyAV. An error means that nothing after it can be opened either."""
        frames = self.reader.decode(self.av.Packet(data))
        if not frames:
            raise ValueError("no picture in it")
        return frames[-1]

    @staticmethod
    def jpeg(frame, quality: int = 90) -> bytes:
        out = io.BytesIO()
        frame.to_image().save(out, "JPEG", quality=quality)
        return out.getvalue()


class SmallPictures:
    """The pictures of the face server as one H.264 stream (about 0.6 Mbit/s instead of 8), or as few small JPEGs for a browser that cannot play that.
    `level` 0 is the best; a slow line gets less."""

    H264 = ((24, 900), (28, 500), (33, 250))   # crf, highest kbit/s
    JPEG = ((50, 2), (40, 3), (35, 5))         # quality, every n-th picture
    LARGEST = 720

    def __init__(self):
        self.h264, self.level, self.problem = False, 0, ""
        self.readers: dict[str, object] = {}
        self.encoder = None
        self.made = 0
        self.work_s = 0.0

    def set(self, h264: bool | None = None, level: int | None = None) -> None:
        self.h264 = self.h264 if h264 is None else h264 and not self.problem
        self.level = self.level if level is None else min(max(level, 0), len(self.H264) - 1)
        self.encoder = None  # a new one starts with a whole picture

    def every(self) -> int:
        return 1 if self.h264 else self.JPEG[self.level][1]

    def make(self, image) -> bytes:
        """`image`: a JPEG or WebP, or a frame that FaceStream opened."""
        t0 = time.thread_time()
        try:
            out = self._h264(image) if self.h264 else self._jpeg(image)
        except Exception as e:  # noqa: BLE001  no H.264 in this build of PyAV: JPEG for the rest of the call
            if not self.h264:
                raise
            self.problem, self.h264 = repr(e)[:200], False
            out = self._jpeg(image)
        self.made += 1
        self.work_s += time.thread_time() - t0
        return out

    def _jpeg(self, image) -> bytes:
        from PIL import Image
        im, out = Image.open(io.BytesIO(image)).convert("RGB") if isinstance(image, bytes) else image.to_image(), io.BytesIO()
        im.thumbnail((512, 512))
        im.save(out, "JPEG", quality=self.JPEG[self.level][0])
        return out.getvalue()

    def _h264(self, image) -> bytes:
        import av
        frame = image
        if isinstance(image, bytes):
            kind = "webp" if image[:4] == b"RIFF" else "mjpeg"
            if kind not in self.readers:
                self.readers[kind] = av.CodecContext.create(kind, "r")
            frame = self.readers[kind].decode(av.Packet(image))[0]
        k = min(1.0, self.LARGEST / max(frame.width, frame.height))
        w, h = int(frame.width * k) // 2 * 2, int(frame.height * k) // 2 * 2
        frame = frame.reformat(w, h, "yuv420p", dst_color_range="MPEG")
        if self.encoder is None or (self.encoder.width, self.encoder.height) != (w, h):
            crf, kbit = self.H264[self.level]
            e = av.CodecContext.create("libx264", "w")
            e.width, e.height, e.pix_fmt = w, h, "yuv420p"
            e.time_base, e.framerate, e.gop_size, e.max_b_frames, e.thread_count = Fraction(1, FPS), Fraction(FPS, 1), 1500, 0, 1
            # baseline without B pictures: every picture can be shown at once, also by the chip of a phone
            e.options = {"preset": "veryfast", "tune": "zerolatency", "profile": "baseline", "crf": str(crf), "maxrate": f"{kbit}k", "bufsize": f"{kbit // 2}k",
                         "x264-params": "repeat-headers=1:annexb=1:scenecut=0:range=tv:colormatrix=smpte170m:colorprim=smpte170m:transfer=smpte170m"}
            self.encoder = e
        else:
            e = self.encoder
        frame.pts, frame.time_base, frame.pict_type = self.made, Fraction(1, FPS), 0
        return b"".join(bytes(p) for p in e.encode(frame))


class Lane:
    """One WebSocket carries sound, words and pictures in one row: on a slow line a long sentence or a second of pictures holds back all that comes after it,
    also the word that he was interrupted. Here words go at once, sound in pieces, pictures between them, and no more is under way than the line takes in
    about WAIT_S more than its own way. How full the line is, the answers to the pings say (every browser gives them by itself).
    What comes too late to be shown is not sent."""

    WAIT_S = 0.15
    PIECE = 12000        # bytes of sound: a quarter of a second, 24 kHz PCM16
    AHEAD_S = 1.0        # with less sound than this in the browser, sound goes before pictures; after that it takes what the pictures leave
    LEAST, FIRST, MOST = 24_000, 48_000, 400_000   # bytes under way

    def __init__(self, ws: WebSocket, log=print):
        self.ws, self.log = ws, log
        self.pictures = SmallPictures()
        self.cv = threading.Condition()
        self.sounds: deque = deque()     # (turn, message or text)
        self.last_turn = 0
        self.frames: deque = deque()     # (kind, turn, k, base, image)
        self.cuts: deque[int] = deque(maxlen=16)
        self.ended = False
        self.under_way: deque = deque()  # (n, when, bytes sent until then, turn that begins to be seen with it)
        self.n = self.sent = self.arrived = 0
        self.window, self.steady = self.FIRST, False
        self.way = self.rtt = None       # s: the shortest and the last answer
        self.sound_turn, self.sound_from, self.sound_s = None, 0.0, 0.0
        self.seen_from: dict[int, float] = {}   # turn -> when its first picture was there
        self.left_out, self.slow_from, self.slow_last = 0, 0.0, time.monotonic()
        ws.lane = self
        self.thread = threading.Thread(target=self._run, daemon=True, name="lane")
        self.thread.start()

    # ---- from the call ----
    def keeps(self, text: str) -> bool:
        """Only the end of the sound waits for the sound before it."""
        if '"turn_audio_done"' not in text[:40]:
            return False
        with self.cv:
            if self.ended:
                return False
            self.sounds.append((self.last_turn, text))
            self.cv.notify()
        return True

    def sound(self, data: bytes) -> bool:
        head, turn = data[:8], struct.unpack_from("<I", data)[0]
        with self.cv:
            if self.ended:
                return False
            self.last_turn = turn
            for i in range(8, len(data), self.PIECE):
                self.sounds.append((turn, head + data[i:i + self.PIECE]))
            self.cv.notify()
        return True

    def picture(self, kind: int, turn: int, k: int, base: int, image) -> None:
        with self.cv:
            if self.ended or turn in self.cuts:
                return
            if self.frames and self.frames[-1][0] == 0:
                self.frames.pop()  # a listening picture is of use only until the next one
            self.frames.append((kind, turn, k, base, image))
            self.cv.notify()

    def cut(self, turn: int) -> None:
        with self.cv:
            self.cuts.append(turn)
            self.sounds = deque(x for x in self.sounds if x[0] != turn)
            self.frames = deque(x for x in self.frames if not x[0] or x[1] != turn)

    def end(self) -> None:
        """The video is over, the call may go on by voice: what waits of the sound goes out as before."""
        with self.cv:
            if self.ended:
                return
            self.ended = True
            self.cv.notify()
        self.thread.join(timeout=2)
        p = self.pictures
        self.log(f"lane: {p.made} pictures as {'H.264' if p.h264 else 'JPEG'}, {p.work_s * 1000 / max(1, p.made):.1f} ms each, {self.left_out} left out, "
                 f"level {p.level}, way {(self.way or 0) * 1000:.0f} ms{' ' + p.problem if p.problem else ''}")

    # ---- from the browser ----
    def told(self, message: bytes) -> bool:
        if not message.startswith(b'{"type":"pictures"'):
            return False
        with self.cv:
            self.pictures.set(h264=json.loads(message).get("h264") is True)
        return True

    def answered(self, payload: bytes) -> None:
        now = time.monotonic()
        with self.cv:
            turns = []  # a browser may answer only the last of several pings
            while self.under_way:
                n, when, until, turn = self.under_way.popleft()
                turns.append(turn)
                if struct.pack("<I", n) == payload:
                    break
            else:
                return
            came, self.arrived, self.rtt = until - self.arrived, until, now - when
            self.way = min(self.rtt, (self.way or self.rtt) + 0.00005)  # it may become longer, but slowly: a full line is no long line
            for turn in turns:
                if turn is not None:
                    self.seen_from.setdefault(turn, now - self.way / 2)
            if self.rtt > self.way + self.WAIT_S:
                self.window, self.steady = max(self.LEAST, self.window - came // (1 if self.steady else 2)), True
            elif self.sent - self.arrived > self.window // 2:
                self.window = min(self.MOST, self.window + (1500 if self.steady else came))
            self.cv.notify()

    # ---- the thread that sends ----
    def _room(self) -> bool:
        if self.way is None and self.under_way and time.monotonic() - self.under_way[0][1] > 3:
            return True  # something between us and the browser swallows pings: then as before
        return self.sent - self.arrived < self.window

    def _next(self):
        now = time.monotonic()
        if self.sounds and isinstance(self.sounds[0][1], str):
            return self.sounds.popleft()
        if not self._room():
            return None
        ahead = self.sound_s - (now - self.sound_from) if self.sounds and self.sounds[0][0] == self.sound_turn else 0.0
        if self.sounds and (ahead < self.AHEAD_S or not self.frames):
            return self.sounds.popleft()
        while self.frames:
            f = self.frames.popleft()
            if f[0] and f[1] in self.seen_from and self.frames:
                way, rtt = self.way or 0.0, self.rtt or 0.0  # after an outage the last answer says nothing about now
                late = now + way / 2 + min(rtt - way, self.WAIT_S) - (self.seen_from[f[1]] + f[2] / FPS)
                if late > 0.06:
                    self.left_out += 1
                    self._slower()
                    continue
            n = self.pictures.every()
            if n > 1 and (f[2] if f[0] else self.n) % n:
                self.n += 1
                continue
            return f
        self._faster()
        return None

    def _slower(self) -> None:
        """Pictures are left out for some seconds: a slow line, not a short outage."""
        now = time.monotonic()
        if now - self.slow_last > 1.5:
            self.slow_from = now
        elif now - self.slow_from > 2.5:
            self.slow_from = now
            self.pictures.set(level=self.pictures.level + 1)
        self.slow_last = now

    def _faster(self) -> None:
        if self.pictures.level and time.monotonic() - self.slow_last > 15:
            self.slow_last = time.monotonic()
            self.pictures.set(level=self.pictures.level - 1)

    def _run(self) -> None:
        try:
            while True:
                with self.cv:
                    item = None
                    while not self.ended and (item := self._next()) is None:
                        self.cv.wait(0.5)
                    if self.ended:
                        for _, x in self.sounds:
                            self.ws._send_frame(0x1 if isinstance(x, str) else 0x2, x.encode() if isinstance(x, str) else x)
                        self.ws.lane = None
                        return
                self._send(item)
        except Exception as e:  # noqa: BLE001  the line is dead: the reader of the call sees it too
            self.log(f"lane ended: {e!r}")
            self.ended, self.ws.lane = True, None

    def _send(self, item) -> None:
        begins = None
        if len(item) == 2:
            turn, data = item
            if isinstance(data, str):
                return self.ws._send_frame(0x1, data.encode("utf-8"))
            if turn != self.sound_turn:
                self.sound_turn, self.sound_from, self.sound_s = turn, time.monotonic(), 0.0
            self.sound_s += (len(data) - 8) / 2 / 24000
        else:
            kind, turn, k, base, image = item
            try:
                data = struct.pack("<IBIII", FRAME_MAGIC, kind, turn, k, base) + self.pictures.make(image)
            except (OSError, ValueError) as e:  # not a picture: the sound goes on
                return self.log(f"lane: a picture is broken: {e!r}")
            if kind and turn not in self.seen_from:
                begins = turn
                while len(self.seen_from) > 8:
                    self.seen_from.pop(next(iter(self.seen_from)))
        with self.cv:
            self.n += 1
            self.sent += len(data) + 10
            self.under_way.append((self.n, time.monotonic(), self.sent, begins))
        self.ws._send_frame(0x2, data)
        self.ws.ping(struct.pack("<I", self.n))


class LiveAvatarError(RuntimeError):
    code = "lost"   # "face": this server cannot show the avatar that was called


def with_points_of(hello: dict | None, shown: dict) -> dict | None:
    """The page gets the hello. Where the face is in the clips ("points", frontend/src/session/steer.ts) belongs to the face that is shown now, not to the one the server began with."""
    if not hello or not shown.get("ok") or ("points" not in hello and "points" not in shown):
        return hello
    return {**{k: v for k, v in hello.items() if k != "points"}, **({"points": shown["points"]} if shown.get("points") else {})}


class StreamingAvatarClient:
    live = True

    def __init__(self, port: int, send_bytes: Callable[[bytes], None], on_event: Callable[[dict], None],
                 log=print, name: str = "MuseTalk 1.5", host: str = "127.0.0.1", avatar: str | None = None):
        """`avatar`: whose face (the id of the profile; "" = the server's own first one). A server that can change gets it before anything of this
        call is shown; one that cannot has the picture of Nancy only, so for another avatar it is refused."""
        self.name = name
        self.send_bytes, self.on_event, self.log = send_bytes, on_event, log
        try:
            self.sock = socket.create_connection((host, port), timeout=5)
        except OSError as e:
            raise LiveAvatarError(f"live avatar server not reachable on {host}:{port}: {e}") from e
        self.sock.settimeout(None)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.lock = threading.Lock()
        self.closed = self.lost = False
        self.telling = threading.Lock()
        self.rtts: list[float] = []
        self.frames_relayed = 0
        self.sound_at: dict[int, float] = {}    # turn -> when its first sound went to the face server,
        self.picture_at: dict[int, float] = {}  # and when its first picture was here (conversation.py, waited)
        self.hello: dict | None = None
        self.shown: dict | None = None        # the server's answer to the chosen avatar
        self.held = avatar is not None        # no frame goes to the browser until it is known whose face it is
        self.stream: FaceStream | None = None  # used by the thread that reads only: the sound never waits for it
        line = getattr(send_bytes, "__self__", None)
        self.lane = Lane(line, log) if os.environ.get("LIVE_PICTURES", "").strip().lower() == "small" and isinstance(line, WebSocket) else None
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._pinger, daemon=True).start()
        t_end = time.time() + (3 if avatar is None else 15)  # over a tunnel the first answer may take a while
        while self.hello is None and time.time() < t_end and not self.closed:
            time.sleep(0.02)
        if self.hello and self.hello.get("renderer") and not self.hello.get("fake"):
            self.name = str(self.hello["renderer"])[:60]  # the pod says which renderer it runs (e.g. FlashHead Lite)
        if avatar is not None:
            self._choose(avatar)
        if self.hello and self.hello.get("fake"):
            self.name = "FAKE renderer (rehearsal, not MuseTalk)"

    CHANGE_TIMEOUT_S = 60.0  # another picture and its clips; the seconds on a real card are not measured

    def _choose(self, avatar: str) -> None:
        if self.hello is None:
            self.close()
            raise LiveAvatarError("the face server did not say hello")
        if not (self.hello or {}).get("can_change"):
            if avatar not in ("", "nancy") and not (self.hello or {}).get("fake"):
                self._refuse("this face server has one picture only and cannot change it")
            self.held = False
            return
        self._send(b"V", json.dumps({"avatar": avatar}).encode())
        t_end = time.time() + self.CHANGE_TIMEOUT_S
        while self.shown is None and time.time() < t_end and not self.closed:
            time.sleep(0.02)
        if not (self.shown or {}).get("ok"):
            self._refuse("the face server does not show this avatar: " + str((self.shown or {}).get("problem") or "no answer"))

    def _refuse(self, why: str) -> None:
        self.close()
        error = LiveAvatarError(why)
        error.code = "face"
        raise error

    # ---- AvatarRenderer ----
    @property
    def can_hold(self) -> bool:
        return bool((self.hello or {}).get("can_hold"))

    @property
    def can_settle(self) -> bool:
        return bool((self.hello or {}).get("can_settle"))

    @property
    def can_feel(self) -> bool:
        return bool((self.hello or {}).get("can_feel"))

    @property
    def moods(self) -> list:
        """The moods for which this avatar has a picture of its own on the face server: he begins to speak with that face."""
        return ((getattr(self, "shown", None) or {}).get("moods") or (self.hello or {}).get("moods") or []) if self.can_feel else []

    @property
    def can_react(self) -> bool:
        """The face server has listening clips that say for what they are good, and takes a reaction (reactions.py). An older one never says so and gets none."""
        return bool((getattr(self, "shown", None) or self.hello or {}).get("can_react"))

    def react(self, reaction: dict) -> None:
        """For his listening picture: what fits now. No words of the caller, only what the face shall do and how long that is still good."""
        self._send(b"R", json.dumps({k: reaction[k] for k in ("turn_id", "phase", "reaction", "emotion", "intensity", "expires_ms")}).encode())

    @property
    def can_keep(self) -> bool:
        return bool((self.hello or {}).get("can_keep"))

    @staticmethod
    def name_of(voice: str, text: str, sound: np.ndarray) -> str:
        """The sentence and not its samples: another processor makes the same sentence with the same timing, but not with the same samples (measured, 30 December 2026)."""
        return hashlib.sha1(f"{voice}|{text}|{len(sound)}".encode()).hexdigest()

    def draw_ahead(self, name: str, audio_24k: np.ndarray) -> None:
        """The face server draws the beginning of this sentence when it has nothing else to do, and keeps the pictures (fh_stream_server.py --keep, off by default)."""
        self._send(b"Y", bytes.fromhex(name) + self._pcm(audio_24k[:28 * 960 + 8])[:self.PIECE])

    @staticmethod
    def _pcm(audio_24k: np.ndarray) -> bytes:
        return (np.clip(resample_24k_to_16k(audio_24k), -1, 1) * 32767).astype("<i2").tobytes()

    def begin_turn(self, turn_id: int, emotion: str, hold: bool = False, begin: str = "", mood: str = "", settles: bool = False) -> None:
        """`hold` (only where can_hold is true): the caller may still go on. The face server draws already, but he goes on listening until go(); after cancel() nobody ever saw it.
        `mood` (only where can_feel is true): "serious", and he speaks with that face, if there is a picture of it.
        `settles` (only where can_settle is true): the pictures after the last word are sent too, as far as they are drawn anyway."""
        self._send(b"B", json.dumps({"turn": turn_id, "emotion": emotion, **({"hold": True} if hold else {}), **({"begin": begin} if begin else {}), **({"mood": mood} if mood else {}), **({"settles": True} if settles else {})}).encode())

    def go(self, turn_id: int) -> None:
        self._send(b"G", json.dumps({"turn": turn_id}).encode())

    def begin_sales_motion(self, turn_id: int, emotion: str, cue: str) -> None:
        # The cue shares the first audio turn's ordered begin message. Never send text,
        # images, video, or likeness data through this motion extension.
        profile = worker_profile(self.hello)
        if profile is None or not isinstance(cue, str) or cue not in CUES:
            self.begin_turn(turn_id, emotion)
            return
        self._send(b"B", json.dumps({"turn": turn_id, "emotion": emotion,
                                     "motion": {"profile": profile, "cue": cue}}).encode())

    PIECE = 2 * 16000 * 28 // FPS  # bytes: the sound of 28 pictures. The face server begins when it has that much, and a message counts only when all of it is there

    def push_audio(self, turn_id: int, seq: int, audio_24k: np.ndarray, pts_s: float) -> None:
        pcm = self._pcm(audio_24k)
        self._note(self.sound_at, turn_id)
        for i in range(0, len(pcm), self.PIECE):
            self._send(b"A", struct.pack("<II", turn_id, seq) + pcm[i:i + self.PIECE])

    @staticmethod
    def _note(when: dict[int, float], turn_id: int) -> None:
        """Only the first time counts, and only the last few turns."""
        when.setdefault(turn_id, time.perf_counter())
        while len(when) > 8:
            when.pop(next(iter(when)))

    def end_turn(self, turn_id: int) -> None:
        self._send(b"E", json.dumps({"turn": turn_id}).encode())

    def cancel(self, turn_id: int) -> None:
        if self.lane:
            self.lane.cut(turn_id)
        self._send(b"C", json.dumps({"turn": turn_id}).encode())

    def presence(self, state: str) -> None:
        """Conversation state for Nancy's silent behaviour: "idle" | "listening" | "thinking".
        Servers that do not know b'S' ignore it."""
        self._send(b"S", json.dumps({"state": state}).encode())

    def close(self) -> None:
        self.closed = True
        if self.lane:
            self.lane.end()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()

    # ---- io ----
    def _send(self, typ: bytes, payload: bytes) -> None:
        if self.closed:
            return
        try:
            with self.lock:
                self.sock.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)
        except OSError as e:
            self.log(f"live avatar send failed: {e}")
            threading.Thread(target=self._gone, args=(e,), daemon=True).start()  # the caller may hold the lock of the conversation

    def _gone(self, why: OSError) -> None:
        """The line is broken: the call hears it once, from whichever thread sees it first. Before, a sending thread only closed the client, and the page waited for a video that was gone."""
        with self.telling:
            first, self.lost = not self.lost and not self.closed, True
        if first:
            self.log(f"live avatar connection lost: {why}")
            self.on_event({"type": "lost", "error": str(why)})
        self.closed = True

    def _rx(self, n: int) -> bytes:
        b = bytearray()
        while len(b) < n:
            x = self.sock.recv(n - len(b))
            if not x:
                raise ConnectionError("live avatar server closed the connection")
            b += x
        return bytes(b)

    def _reader(self) -> None:
        try:
            while not self.closed:
                n = struct.unpack("<I", self._rx(4))[0]
                body = self._rx(n)
                typ, p = body[:1], body[1:]
                if typ == b"F":
                    image = p[21:]
                    if image[:4] == FaceStream.START:
                        try:
                            self.stream = self.stream or FaceStream()
                            image = self.stream.open(image)
                        except Exception as e:  # noqa: BLE001  the stream cannot be mended: the call goes on by voice, as when the line is lost
                            raise ConnectionError(f"the pictures cannot be opened: {e!r}") from e
                    if self.held:
                        continue
                    kind, turn, k, base, _t = struct.unpack("<BIIId", p[:21])
                    if kind == 1 and not k:
                        self._note(self.picture_at, turn)
                    try:
                        if self.lane:
                            self.lane.picture(kind, turn, k, base, image)
                        else:
                            self.send_bytes(struct.pack("<IBIII", FRAME_MAGIC, kind, turn, k, base) + (image if isinstance(image, bytes) else FaceStream.jpeg(image)))
                        self.frames_relayed += 1
                    except OSError:
                        self.closed = True
                elif typ == b"M":
                    ev = json.loads(p)
                    if ev.get("type") == "hello":
                        self.hello = {**ev, "small_pictures": True} if self.lane else ev  # asks the page what it can play
                    elif ev.get("type") == "avatar":
                        self.held, self.shown = not ev.get("ok"), ev
                        self.hello = with_points_of(self.hello, ev)
                        continue
                    self.on_event(ev)
                elif typ == b"P":
                    self.rtts.append((time.perf_counter() - json.loads(p)["t"]) * 1000)
        except (ConnectionError, OSError) as e:
            self._gone(e)
        self.closed = True
        self.stream = None

    def _pinger(self) -> None:
        while not self.closed:
            self._send(b"P", json.dumps({"t": time.perf_counter()}).encode())
            time.sleep(2.0)

    def rtt_summary(self) -> dict:
        r = sorted(self.rtts)
        if not r:
            return {}
        return {"n": len(r), "median_ms": round(r[len(r) // 2], 1), "max_ms": round(r[-1], 1)}
