"""A stand-in for the face server that shows recorded pictures of the real face model: for looking at the call page with real moving lips, without a GPU. Not a live model.

    python -m tests.film_face_server <port> <folder>        then the website's server with LIVE_AVATAR=musetalk LIVE_AVATAR_PORT=<port>

The folder is private and never in git. It holds portrait.png (what is shown while he listens), index.json ([{"id", "text", "frames", "seconds", "shift", "pieces"}]) and for each
id voice.wav (24 kHz, what the model heard) and 00000.jpg ... (what it made of it). `shift`: the mouth comes that many pictures after the sound (--av-shift). `pieces`: the
sentences that the voice made one by one, in samples at 16 kHz; [] = one.
A sentence is known by its sound: the voice says the same words the same way every time. For a sound that is not in the folder the portrait stands still, and the log says so.
The times are those of tests/late_face_server.py: 28 pictures at once after 1.01 s, the first six of an answer mixed with the last listening picture, 25 a second while he listens.
As in the real one (fh_stream_server.py) an answer that was not stopped fades back into listening over six pictures: his head is not where it was in the portrait.
Only the avatar in the folder is shown: for another one the answer is no, so nobody gets his face.
"""
from __future__ import annotations

import io
import json
import socketserver
import struct
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from uav_backend.avatar import resample_24k_to_16k

from .late_face_server import BATCH, DRAWS_S

WHO, FRAME, MIX, ALIKE = "eitan", 640, 6, 0.9  # samples at 16 kHz for one picture; pictures that are mixed; how alike two sounds are that count as the same


class Films:
    def __init__(self, folder: Path):
        self.folder, self.takes = folder, []  # (id, sample at which a sentence begins, the sound from there to its end)
        self.about = {x["id"]: x for x in json.loads((folder / "index.json").read_text("utf-8")) if x["seconds"] and (folder / x["id"] / "voice.wav").is_file()}
        for id_, x in self.about.items():
            with wave.open(str(folder / id_ / "voice.wav"), "rb") as w:
                sound, at = resample_24k_to_16k(np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768), 0
            for n in x.get("pieces") or [len(sound)]:
                self.takes.append((id_, at, sound[at:at + n]))
                at += n
        self.portrait = self.jpeg(Image.open(folder / "portrait.png").convert("RGB"))

    @staticmethod
    def jpeg(picture) -> bytes:
        out = io.BytesIO()
        (picture if isinstance(picture, Image.Image) else Image.fromarray(picture)).save(out, "JPEG", quality=95)
        return out.getvalue()

    def find(self, sound: np.ndarray, whole: bool) -> tuple[str, int] | None:
        """(id, sample) of the sentence that begins with this sound. `whole`: this is all of it, so its length counts too."""
        best, found = ALIKE, None
        for id_, at, take in self.takes:
            if len(take) < len(sound) - 2 or whole and abs(len(take) - len(sound)) > 2:
                continue
            a, b = sound[:len(take)], take[:len(sound)]
            alike = float(a @ b) / (float(np.linalg.norm(a) * np.linalg.norm(b)) or 1.0)
            if alike > best:
                best, found = alike, (id_, at)
        return found

    def picture(self, id_: str, sample: int) -> bytes:
        """What the model showed at this sample of its sound."""
        x = self.about[id_]
        k = min(max(round(sample / FRAME) + x["shift"], 0), x["frames"] - 1)
        return (self.folder / id_ / f"{k:05d}.jpg").read_bytes()

    def mixed(self, before: bytes, now: bytes, much: float) -> bytes:
        a, b = (np.asarray(Image.open(io.BytesIO(p)).convert("RGB"), np.float32) for p in (before, now))
        return self.jpeg((a * much + b * (1 - much)).round().astype(np.uint8))


class Turn:
    """The sound of an answer as it arrives, and for each sentence of it the film that belongs to it."""

    def __init__(self, number: int, films: Films):
        self.number, self.films, self.sound, self.end = number, films, 0, False
        self.parts: list[tuple[int, tuple[str, int] | None]] = []  # (the first sample in this answer, what Films.find said)
        self.seq = None
        self.shift = next((x["shift"] for x in films.about.values()), 0)

    def hear(self, seq: int, pcm: np.ndarray, whole: bool) -> None:
        if seq != self.seq:  # a new sentence
            self.seq, found = seq, self.films.find(pcm / 32768, whole)
            self.parts.append((self.sound, found))
            print(f"turn {self.number}: " + (f"pictures of {found[0]}" + (f" from {found[1] / 16000:.1f} s" if found[1] else "") if found else
                                             f"no pictures for this sound (sentence {seq}); the portrait stands still"), flush=True)
        self.sound += len(pcm)

    def ready(self, k: int) -> bool:
        return self.end or self.sound // FRAME + self.shift - k >= BATCH

    def over(self, k: int) -> bool:
        return self.end and (k - self.shift) * FRAME >= self.sound

    def picture(self, k: int) -> tuple[int, bytes]:
        """(which part, the picture)"""
        sample = (k - self.shift) * FRAME
        n = max([i for i, (at, _) in enumerate(self.parts) if at <= max(sample, 0)], default=-1)
        if n < 0 or self.parts[n][1] is None:
            return -1, self.films.portrait
        at, (id_, begins) = self.parts[n]
        while n and self.parts[n - 1][1] == (id_, begins - (at - self.parts[n - 1][0])):  # the next sentence of the same film: it goes on without a cut
            n -= 1
            at, (id_, begins) = self.parts[n][0], self.parts[n][1]
        return n, self.films.picture(id_, sample - at + begins)


class Face(socketserver.StreamRequestHandler):
    folder: Path
    WHOLE = BATCH * FRAME  # the backend cuts a sentence into messages of this many samples (StreamingAvatarClient.PIECE); a shorter first one is a whole sentence

    def send(self, typ: bytes, body: bytes) -> None:
        with self.gate:
            self.wfile.write(struct.pack("<I", len(body) + 1) + typ + body)

    def show(self, kind: int, turn: int, k: int, data: bytes) -> None:
        self.send(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + data)

    def event(self, **what) -> None:
        self.send(b"M", json.dumps(what).encode())

    def handle(self) -> None:
        self.films = Films(self.folder)  # anew for each call: films that were finished since then are in it
        print(f"call: {len(self.films.about)} films", flush=True)
        self.gate, self.turn, self.alive, self.seen, self.fade = threading.Lock(), None, True, False, []
        self.event(type="hello", renderer="recorded FlashHead (stand-in)", can_change=True, can_feel=True, moods=["serious"])
        for f in (self.listening, self.speaking):
            threading.Thread(target=f, daemon=True).start()
        try:
            while h := self.rfile.read(4):
                body = self.rfile.read(struct.unpack("<I", h)[0])
                typ, p, turn = body[:1], body[1:], self.turn
                if typ == b"P":
                    self.send(b"P", p)
                elif typ == b"V":
                    ok = json.loads(p).get("avatar") in ("", None, WHO)
                    self.event(type="avatar", ok=ok, **({} if ok else {"problem": "the stand-in has recorded pictures of Jarvis only"}))
                elif typ == b"B":
                    self.turn = Turn(json.loads(p)["turn"], self.films)
                elif typ == b"A" and turn and turn.number == struct.unpack("<I", p[:4])[0]:
                    pcm = np.frombuffer(p[8:], "<i2")
                    turn.hear(struct.unpack("<I", p[4:8])[0], pcm, len(pcm) < self.WHOLE)
                elif typ == b"E" and turn and turn.number == json.loads(p)["turn"]:
                    turn.end = True
                elif typ == b"C" and turn and turn.number == json.loads(p)["turn"]:
                    self.turn, self.seen = None, False
        except OSError:
            pass
        self.alive = False

    def listening(self) -> None:
        at = time.perf_counter()
        try:
            while self.alive:
                at += 1 / 25
                if not self.seen:
                    self.show(0, 0, 0, self.fade.pop(0) if self.fade else self.films.portrait)
                time.sleep(max(0, at - time.perf_counter()))
        except OSError:
            pass

    def speaking(self) -> None:
        try:
            while self.alive:
                t = self.turn
                if t is None or not t.ready(0):
                    time.sleep(0.005)
                    continue
                k, due = 0, time.perf_counter()
                part, last, since = None, self.films.portrait, 0  # what is shown, the picture before the last cut, and where that cut was
                shown = last
                while self.turn is t and not t.over(k):
                    if not t.ready(k):
                        time.sleep(0.005)
                        due = max(due, time.perf_counter())
                        continue
                    batch = []
                    for i in range(k, k + BATCH):
                        if t.over(i):
                            break
                        now, data = t.picture(i)
                        if now != part:
                            part, last, since = now, shown, i  # another film: mixed too, or he would jump
                        if i - since < MIX and data is not last:
                            data = self.films.mixed(last, data, (MIX - i + since) / (MIX + 1))
                        shown = data
                        batch.append(data)
                    due += DRAWS_S
                    time.sleep(max(0, due - time.perf_counter()))
                    for data in batch:
                        if self.turn is not t:
                            break
                        self.seen = True
                        self.show(1, t.number, k, data)
                        k += 1
                if self.turn is t:
                    self.fade = [self.films.mixed(shown, self.films.portrait, 1 - (i + 1) / (MIX + 1)) for i in range(MIX)] if shown is not self.films.portrait else []
                    self.turn = None
                self.seen = False
        except OSError:
            pass


def server(port: int, folder: Path) -> socketserver.ThreadingTCPServer:
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", port), type("Face", (Face,), {"folder": folder}))
    srv.daemon_threads = True
    return srv


if __name__ == "__main__":
    Films(Path(sys.argv[2]))  # a folder that is not whole is said now, not in the call
    print(f"stand-in: recorded FlashHead pictures on 127.0.0.1:{sys.argv[1]}, not a live model", flush=True)
    server(int(sys.argv[1]), Path(sys.argv[2])).serve_forever()
