"""The programs in the container of a call, as stand-ins with known delays, for trainer/gpu/call_try.py: no card, no face, no voice. `python drawn_call.py face|speech|card|ears <port>`

FAKE_CALL (JSON): first, batch: seconds until the first 28 pictures of an answer and each later 28 are drawn; stop: seconds in which it still sends after the stop; lag: pictures by which
the mouth is late; ear: seconds until the ear answers; partials: whether it knows I; dies: after so many answers the face server ends; ears: seconds and GB of each ear that is compared; deaf: one that does not load; vox: seconds until
VoxCPM2 gives its first sound, or what is wrong with it; mishears: {"<voice> <text>": what the ear makes of it}.
It hears only what it has said itself: each word is a burst of 0.25 s, so its words are as sure as its delays."""
from __future__ import annotations

import base64
import io
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

HOW = {"first": 0.4, "batch": 0.9, "stop": 0.0, "lag": 2, "ear": 0.1, "partials": True, "dies": 0, "ears": {"small": [0.06, 1.1], "small.en": [0.05, 1.0], "base.en": [0.02, 0.4], "large-v3-turbo": [0.08, 2.0]}, "vox": 0.03, "mishears": {}, "deaf": ""} | json.loads(os.environ.get("FAKE_CALL") or "{}")
RATE, WORD = 16000, 0.25
MADE: list[tuple[bytes, list[str], str]] = []  # (sound, its words, its language)
BEGINS = {"en": 2000, "hi": 3000, "he": 5000, "es": 6000}  # the first sample of a made sound says its language
ELSEWHERE = Path(tempfile.gettempdir()) / "made-by-vox.jsonl"  # what the stand-in of VoxCPM2 has said, for the ear in the other program


def take(line: socket.socket, n: int) -> bytes:
    out = b""
    while len(out) < n:
        piece = line.recv(n - len(out))
        if not piece:
            raise ConnectionError
        out += piece
    return out


def each(line: socket.socket):
    while True:
        body = take(line, struct.unpack("<I", take(line, 4))[0])
        yield body[:1], body[1:]


def picture(mouth: float) -> bytes:
    from PIL import Image

    a = np.full((96, 96), 90, np.uint8)
    a[56:56 + int(round(18 * mouth)), 34:62] = 10
    out = io.BytesIO()
    Image.fromarray(a).convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def face(line: socket.socket) -> None:
    gate, now, answers = threading.Lock(), {"turn": None, "sound": b"", "whole": False, "off": set(), "seen": None}, [0]

    def send(kind: bytes, body: bytes) -> None:
        with gate:
            line.sendall(struct.pack("<I", len(body) + 1) + kind + body)

    def frame(kind: int, turn: int, k: int, mouth: float) -> None:
        send(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + picture(mouth))

    def listens() -> None:
        at = time.perf_counter()
        try:
            while True:
                at += 0.04
                if now["seen"] is None:
                    frame(0, 0, 0, 0.0)
                time.sleep(max(0.0, at - time.perf_counter()))
        except OSError:
            pass

    def speaks(turn: int) -> None:
        try:
            while not now["whole"]:
                time.sleep(0.002)
            sound = np.abs(np.frombuffer(now["sound"], "<i2").astype(np.float32)) / 12000
            level = [float(np.mean(sound[i:i + 640])) for i in range(0, len(sound), 640)]
            began = time.perf_counter()
            for k in range(len(level)):
                there = began + HOW["first"] + (k // 28) * HOW["batch"]
                while time.perf_counter() < there or turn in now["off"]:
                    if turn in now["off"] and time.perf_counter() >= now["ends"]:
                        now["seen"] = None
                        return
                    time.sleep(0.002)
                now["seen"] = turn
                frame(1, turn, k, min(1.0, 1.4 * level[k - HOW["lag"]]) if k >= HOW["lag"] else 0.0)
        except OSError:
            pass

    send(b"M", json.dumps({"type": "hello", "drawn": True, "renderer": "made up", "can_change": True}).encode())
    threading.Thread(target=listens, daemon=True).start()
    for kind, body in each(line):
        if kind == b"V":
            send(b"M", json.dumps({"type": "avatar", "avatar": json.loads(body)["avatar"], "ok": True}).encode())
        elif kind == b"B":
            answers[0] += 1
            if HOW["dies"] and answers[0] > HOW["dies"]:
                print("the face ends here, as it was told", flush=True)
                os._exit(3)
            now |= {"turn": json.loads(body)["turn"], "sound": b"", "whole": False}
            threading.Thread(target=speaks, args=(now["turn"],), daemon=True).start()
        elif kind == b"A":
            now["sound"] += body[8:]
        elif kind == b"E":
            now["whole"] = True
        elif kind == b"C":
            now["ends"] = time.perf_counter() + HOW["stop"]
            now["off"].add(json.loads(body)["turn"])


def say(text: str, language: str = "en", heard_as: str = "") -> bytes:
    words = text.split()
    one = np.sin(np.arange(int(WORD * RATE)) * 0.2) * (np.arange(int(WORD * RATE)) < 0.18 * RATE)
    loud = [4000 + 97 * (sum(map(ord, w)) + 31 * n) % 8000 for n, w in enumerate(words)]  # no two words alike: with a steady beat nobody could say which mouth belongs to which word
    sound = struct.pack("<h", BEGINS[language] + len(MADE)) * 32 + b"".join((v * one).astype("<i2").tobytes() for v in loud)  # its beginning is its name
    MADE.append((sound, (heard_as or text).split(), language))
    return sound


def hears(line: bytes) -> tuple[list[str], str]:
    """(its words, its language)"""
    out = []
    far = [(base64.b64decode(m[0]), m[1], "he") for m in map(json.loads, ELSEWHERE.read_text("utf-8").splitlines())] if ELSEWHERE.is_file() else []
    for sound, words, language in MADE + far:
        if (at := line.find(sound[:64])) >= 0:
            out.append((at, words[:int((len(line) - at - 64) / 2 / RATE / WORD + 0.25)], language))
    return [w for _, words, _ in sorted(out) for w in words], min(out)[2] if out else "en"


def speech(line: socket.socket) -> None:
    gate, sound, voice, languages = threading.Lock(), {}, "", False

    def send(kind: bytes, id: int, said: dict) -> None:
        with gate:
            body = struct.pack("<I", id) + json.dumps(said).encode()
            line.sendall(struct.pack("<I", len(body) + 1) + kind + body)

    for kind, body in each(line):
        id = struct.unpack_from("<I", body)[0]
        if kind == b"H":
            voice, languages = json.loads(body[4:]).get("voice", ""), bool(json.loads(body[4:]).get("languages"))
            send(b"H", id, {"voice": voice, "ahead": True} | ({"partials": True} if HOW["partials"] else {}))
        elif kind == b"K":
            text = json.loads(body[4:])["text"]
            made = say(text, "es" if voice[:1] == "e" else "en" if text.isascii() else "hi", HOW["mishears"].get(f"{voice} {text}", ""))
            with gate:
                line.sendall(struct.pack("<I", len(made) + 13) + b"W" + struct.pack("<IIf", id, RATE, 1.0) + made)
        elif kind == b"U":
            sound[id] = sound.get(id, b"") + body[4:]
        elif kind == b"I":
            rev, so_far = struct.unpack_from("<I", body, 4)[0], sound.get(id, b"")
            words = hears(so_far)[0]
            heard = " ".join(words)
            threading.Timer(HOW["ear"], send, (b"i", id, {"line": id, "rev": rev, "text": heard, "stable": heard, "to": len(so_far) // 2, "words": [[w, 0.95] for w in words]})).start()
        elif kind == b"R":
            of = struct.unpack_from("<I", body, 4)[0]
            time.sleep(HOW["ear"])
            words, language = hears(sound.get(of, b""))
            send(b"T", id, {"text": " ".join(words)} | ({"language": language} if languages else {}))


def card(line: socket.socket) -> None:
    while True:
        line.sendall(json.dumps({"at": time.time(), "memory_gb": 31.5, "load": 88}).encode() + b"\n")
        time.sleep(0.1)


def ears(line: socket.socket) -> None:
    seconds, more = 0.0, 0.0
    with line.makefile("rwb") as both:
        for ask in map(json.loads, both):
            if "ear" in ask and ask["ear"] == HOW["deaf"]:
                said = {"problem": f"{ask['ear']}/model.bin: another checksum than our own copy"}
            elif "ear" in ask:
                seconds, more = HOW["ears"][ask["ear"]]
                said = {"ear": ask["ear"], "compute": ask["compute"], "load_s": 0.1, "before_gb": 31.5, "memory_gb": 31.5 + more}
            elif "hear" in ask:
                time.sleep(seconds)
                said = {"ms": 1000 * seconds, "text": "made up", "sure": 1.0,
                        "language": max((v, k) for k, v in BEGINS.items() if v <= struct.unpack("<h", base64.b64decode(ask["hear"])[:2])[0])[1]}
            elif "voice" in ask:
                more = 6.0
                said = {"problem": HOW["vox"]} if isinstance(HOW["vox"], str) else {"load_s": 0.1, "before_gb": 31.5, "memory_gb": 37.5, "gpu": "made up"}
            elif "say" in ask:
                time.sleep(HOW["vox"])
                sound = say(ask["say"], "he")
                with ELSEWHERE.open("a", encoding="utf-8") as f:
                    f.write(json.dumps([base64.b64encode(sound[:64]).decode(), ask["say"].split()]) + "\n")
                said = {"first": HOW["vox"], "heard": HOW["vox"], "share": 0.4, "gap": 0.0, "seconds": len(sound) / 2 / RATE, "no_end": False, "sound": base64.b64encode(sound).decode()}
            else:
                said = {"memory_gb": 31.5 + more, "load": 88}
            both.write(json.dumps(said).encode() + b"\n")
            both.flush()


if __name__ == "__main__":
    what = {"face": face, "speech": speech, "card": card, "ears": ears}[sys.argv[1]]

    def one(line: socket.socket) -> None:
        line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with line:
            try:
                what(line)
            except OSError:
                pass

    with socket.create_server(("127.0.0.1", int(sys.argv[2]))) as door:
        print("READY", flush=True)
        while True:
            line = door.accept()[0]
            if sys.argv[1] == "face":  # as the real one: one caller at a time, the next one waits
                one(line)
            else:
                threading.Thread(target=one, args=(line,), daemon=True).start()
