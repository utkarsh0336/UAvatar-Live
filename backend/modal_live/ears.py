"""Ears side by side, and the voice VoxCPM2, on the card of a call: how long each needs for a sentence, and how much of the card it takes. Only beside a measuring run (UAV_LIVE_METER=1 in
live_app.py); no call uses it.

    python ears.py <port> --models <folder whisper> --backend-src <folder with uav_backend> [--voice <folder VoxCPM2>] [--cpu]

One JSON a line, both ways, one question after the other:
    {"ear": "small", "compute": "float16"}   loads it (the one before goes away)  -> {"ear", "compute", "load_s", "before_gb", "memory_gb"}
    {"hear": <PCM16, 16 kHz, base64>}        hears one sentence                   -> {"ms", "text", "language", "sure"}
    {"voice": {"<name>": <PCM16, 16 kHz, base64>}}   loads VoxCPM2 in a program of its own, with these computer voices to speak like  -> {"load_s", "before_gb", "memory_gb", "gpu"}
    {"say": "...", "as": "<name>"}           one sentence, given out in pieces    -> {"first", "heard", "share", "gap", "seconds", "no_end", "sound": <16 kHz, base64>}  (benchmark/voices/manners_speak.py)
    {"now": true}                                                                 -> {"memory_gb", "load"}
A fault is an answer too: {"problem": "..."}. It never ends the program, because with it the card of the whole run would end.

faster-whisper-small (Systran, revision 536b0662742c, MIT) is the ear for English, Hindi, Hebrew and Spanish together. It and small.en come from our own copies and nowhere else: this program never loads
anything from the net, and it hears with no file whose checksum is another one.
"""
from __future__ import annotations

import argparse
import base64
import gc
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

FILES = {
    "small": {"config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
              "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"},
    "small.en": {"config.json": "666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae", "model.bin": "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a",
                 "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df", "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"},
}


class Voice:
    """VoxCPM2 as a call would have to use it: every sentence comes in pieces of 0.16 s (benchmark/voices/manners_speak.py, which runs in a Python of its own). It speaks like a short sound; here
    always one of a computer voice, never of a person."""

    def __init__(self, model: Path, python: str, program: Path, card=None) -> None:
        self.model, self.words, self.card = model, [python, "-X", "utf8", str(program), str(model)], card or (lambda: {})
        self.room, self.likes, self.program = Path(tempfile.mkdtemp(prefix="voice-")), {}, None

    def load(self, likes: dict[str, str]) -> dict:
        if not (self.model / "model.safetensors").is_file():
            return {"problem": "VoxCPM2 is not on the Volume uavatar-models: python -m trainer gpu fill voice"}
        for name, sound in likes.items():
            self.likes[name] = str(self.room / f"{name}.wav")
            with wave.open(self.likes[name], "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(base64.b64decode(sound))
        before, began = self.card().get("memory_gb"), time.perf_counter()
        if self.program is None:  # without the libraries of the ear: this Python brings its own
            self.program = subprocess.Popen(self.words, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", env={k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"})
            self._write("Hello. This sentence only warms it up.", next(iter(self.likes)))
            self.ready = json.loads(self.program.stdout.readline() or '{"problem": "the program of VoxCPM2 ended"}')
            if "problem" in self.ready or "problem" in (said := json.loads(self.program.stdout.readline() or '{"problem": "the program of VoxCPM2 ended"}')):
                self.end()
                return {"problem": self.ready.get("problem") or said["problem"]}
            for name in self.likes:
                self.say("This one too.", name)  # a new voice is worked out at its first sentence
        return {"load_s": round(time.perf_counter() - began, 1), "before_gb": before, "memory_gb": self.card().get("memory_gb"), "gpu": self.ready.get("gpu", "")}

    def _write(self, text: str, like: str) -> None:
        self.program.stdin.write(json.dumps({"name": "one", "say": text, "like": self.likes[like], "to": str(self.room / "said.wav")}) + "\n")
        self.program.stdin.flush()

    def say(self, text: str, like: str) -> dict:
        import numpy as np

        if self.program is None:
            return {"problem": "VoxCPM2 is not loaded"}
        self._write(text, like)
        said = json.loads(self.program.stdout.readline() or '{"problem": "the program of VoxCPM2 ended"}')
        if "problem" in said:
            return said
        with wave.open(str(self.room / "said.wav")) as w:
            rate, sound = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
        few = len(sound) * 16000 // rate
        wide = max(1, rate // 16000)
        sound = np.convolve(sound, np.ones(wide) / wide, "same")  # what 16 kHz cannot hold would come back as another tone
        out = np.interp(np.arange(few) * rate / 16000, np.arange(len(sound)), sound).astype("<i2").tobytes()
        return {k: said[k] for k in ("first", "heard", "share", "gap", "seconds", "no_end") if k in said} | {"sound": base64.b64encode(out).decode()}

    def end(self) -> None:
        if self.program:
            self.program.kill()
            self.program.wait()
            self.program = None


def wrong(models: Path, name: str) -> str:
    """"" or the file of models/<name> that is not the one that was checked. base.en and large-v3-turbo are compared by fill() in live_app.py."""
    for file, want in FILES.get(name, {}).items():
        try:
            with open(models / name / file, "rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != want:
                    return f"{name}/{file}: another checksum than our own copy"
        except OSError:
            return f"{name}/{file} is not there"
    return ""


class Ears:
    def __init__(self, models: Path, cpu: bool = False, card=None) -> None:
        self.models, self.cpu, self.ear = models, cpu, None
        self.card, self.voice = card or (lambda: {}), None

    def take(self, name: str, compute: str) -> dict:
        from uav_backend.speech import WhisperSTT

        self.ear = None
        gc.collect()
        if not (self.models / name / "model.bin").is_file():  # faster-whisper would look for it in the net
            return {"problem": f"{name} is not there"}
        if why := wrong(self.models, name):
            return {"problem": why}
        device = "cpu" if self.cpu else "cuda"
        before, began = self.card().get("memory_gb"), time.perf_counter()
        ear = WhisperSTT(str(self.models / name), device, compute, escalate_dir="")
        if ear.device != device:  # it goes to the processor by itself: then its seconds would be told as those of the card
            return {"problem": f"{name} did not start on the card"}
        self.ear = ear
        self.hear(bytes(32000))  # the libraries of the card load with the first sentence: that is no time of an ear
        return {"ear": name, "compute": compute, "load_s": round(time.perf_counter() - began, 1), "before_gb": before, "memory_gb": self.card().get("memory_gb")}

    def hear(self, sound: bytes) -> dict:
        """The last hearing of a call, with its own code: an ear of many languages chooses among the four by itself (speech.py hears), and nobody tells it what was spoken before."""
        import numpy as np

        began = time.perf_counter()
        if self.ear.model.model.is_multilingual:
            said = self.ear.hears(np.frombuffer(sound, "<i2").astype(np.float32) / 32768)
        else:
            said = self.ear.transcribe(sound, 16000)
        return {"ms": round((time.perf_counter() - began) * 1000, 1), "text": said.text, "language": said.language or "en", "sure": round(said.avg_logprob, 2)}

    def answer(self, ask: dict) -> dict:
        try:
            if "ear" in ask:
                return self.take(str(ask["ear"]), str(ask.get("compute") or "float16"))
            if "hear" in ask:
                return self.hear(base64.b64decode(ask["hear"])) if self.ear else {"problem": "no ear is loaded"}
            if self.voice and "voice" in ask:
                return self.voice.load(ask["voice"])
            if self.voice and "say" in ask:
                return self.voice.say(str(ask["say"]), str(ask["as"]))
            return self.card()
        except Exception as e:  # noqa: BLE001 - a full card, a broken file: said, and the next question comes
            return {"problem": f"{type(e).__name__}: {e}"[:300]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int)
    ap.add_argument("--models", required=True, type=Path)
    ap.add_argument("--backend-src", required=True, type=Path)
    ap.add_argument("--voice", type=Path, help="the folder of VoxCPM2")
    ap.add_argument("--cpu", action="store_true", help="to try this program on a PC; its times then say nothing about the card")
    a = ap.parse_args()
    sys.path.insert(0, str(a.backend_src.resolve()))
    os.environ["HF_HUB_OFFLINE"] = "1"
    if a.cpu:
        ears = Ears(a.models, True)
    else:
        from card_meter import now
        ears = Ears(a.models, card=now)
        if a.voice:
            ears.voice = Voice(a.voice, "/opt/voxcpm-env/bin/python", a.backend_src.resolve().parent / "benchmark/voices/manners_speak.py", now)
    with socket.create_server(("127.0.0.1", a.port)) as door:
        print("EARS READY", flush=True)
        while True:
            line, _ = door.accept()  # one after the other: two ears at once would measure each other
            try:
                with line, line.makefile("rwb") as both:
                    for ask in both:
                        both.write(json.dumps(ears.answer(json.loads(ask))).encode() + b"\n")
                        both.flush()
            except (OSError, ValueError):
                pass


if __name__ == "__main__":
    sys.exit(main())
