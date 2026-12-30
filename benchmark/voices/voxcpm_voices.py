"""VoxCPM2: a voice from a description only, never from a person. Needs the graphics card (5.5 GB) and is started only when the card is free.

    python -m benchmark.voices.voxcpm_voices choose      three voices for each avatar say who they are and one hard line; the table is for choosing, --take writes the choice
    python -m benchmark.voices.voxcpm_voices take eitan=2-1 nancy=1-1
    python -m benchmark.voices.voxcpm_voices make        all lines in the voice that was taken: its first clip is the reference, a few words in front say the feeling
                                                         (make 5 7: only these lines, all tries new)
    python -m benchmark.voices.voxcpm_voices first       time to the first sound, piece by piece (voxcpm_first.py)

It speaks with the program of the Avatar Trainer (trainer/steps/voice_program.py), which hears every sentence at once; a line with a wrong word or name is made again.
"""
from __future__ import annotations

import base64
import io
import json
import os
import statistics
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

from .hear import compare
from .lines import AVATARS, FEELING, FOLDER, lines, note, room, said
from .sound import manner, save, trimmed

TRAINER = Path(os.environ.get("TRAINER_DATA") or "trainer-data-is-not-set")
REPO = Path(__file__).resolve().parents[2]
PYTHON, MODEL = TRAINER / "envs/voxcpm/Scripts/python.exe", TRAINER / "models/VoxCPM2"
ABOUT = {
    "eitan": ["A man of about thirty-five with a warm, calm and helpful voice, speaking at a relaxed natural pace, American English",
              "A calm, friendly man in his mid thirties with a clear medium-low voice, like talking to a colleague on a video call, neutral English",
              "A man of thirty-five with a soft, low and trustworthy voice, natural and relaxed, not like an announcer, American English"],
    "nancy": ["A woman of about thirty with a warm, friendly and natural voice, speaking at a relaxed pace, American English",
              "A friendly woman of thirty with a bright, clear and smiling voice, like talking to a good customer on a video call, neutral English",
              "A woman in her early thirties with a soft, gentle and warm voice, natural and close, not like an announcer, American English"],
}
HELLO = "Hello, it is nice to meet you. I am here to help, so take your time and ask me anything you like."  # the reference of the voice: no fact, no name
TRIES = 4


def written(sentence: str) -> str:
    return said(sentence).replace("Vein", "Vane")  # it says "Easy Vine" in 7 of 8 tries with a code behind it, and in none of 7 when it reads "Vane", which sounds as it should


class Program:
    """voice_program.py in its own Python, one line in and one line out."""

    def __init__(self) -> None:
        room(7)
        env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}  # nothing is written into the folder of the trainer
        self.run = subprocess.Popen([str(PYTHON), str(REPO / "trainer/steps/voice_program.py"), str(MODEL)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", env=env)
        self.hello = self._read()

    def _read(self) -> dict:
        if not (line := self.run.stdout.readline()):
            raise SystemExit("VoxCPM2 ended by itself: see above")
        return json.loads(line)

    def say(self, text: str, about: str, seed: int, like: Path | None = None) -> tuple[np.ndarray, int, dict]:
        self.run.stdin.write(json.dumps({"say": text, "about": about, "seed": seed} | ({"like": str(like)} if like else {})) + "\n")
        self.run.stdin.flush()
        m = self._read()
        if "problem" in m:
            raise RuntimeError(m["problem"])
        with wave.open(io.BytesIO(base64.b64decode(m.pop("wav")))) as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate(), m

    def close(self) -> None:
        self.run.stdin.close()
        self.run.wait(60)


def choose(p: Program) -> None:
    names = next(line for line in lines() if line["feeling"] == "names")
    for avatar, ways in ABOUT.items():
        for n, about in enumerate(ways, 1):
            for seed in (1, 2):
                clip = FOLDER / f"raw/voxcpm-choose/{avatar}/{n}-{seed}.wav"
                sound, rate, m = p.say(HELLO, about, seed)
                save(clip, sound, rate)
                hard, rate2, m2 = p.say(said(names["says"][0]), FEELING["names"], 1, clip)
                save(clip.with_name(f"{n}-{seed}-names.wav"), hard, rate2)
                h, h2, a, b = compare(HELLO, m["heard"]), compare(names["says"][0], m2["heard"], names["must"]), manner(sound, rate, len(HELLO.split())), manner(hard, rate2, 14)
                note("voxcpm-choose", {f"{avatar}/{n}-{seed}": {"about": about, "hello": h | a, "names": h2 | b, "made": m["made"], "memory_gb": m["memory_gb"]}})
                print(f"{avatar} {n}-{seed}: hello {'right' if h['right'] else h['missing']}, names {'right' if h2['right'] else h2}, {a['hertz']} Hz (names {b['hertz']}), moves {a['moves']}, "
                      f"{a['words_a_second']} words/s, quietest {a['quietest_db']} dB", flush=True)


def take(which: dict[str, str]) -> None:
    for avatar, clip in which.items():
        data = (FOLDER / f"raw/voxcpm-choose/{avatar}/{clip}.wav").read_bytes()
        (FOLDER / f"raw/reference-{avatar}.wav").write_bytes(data)
        print(f"{AVATARS[avatar]}: {clip}")


def make(p: Program, only: list[str]) -> None:
    for avatar in AVATARS:
        like = FOLDER / f"raw/reference-{avatar}.wav"
        for line in lines():
            if only and str(line["id"]) not in only:
                continue
            text = " ".join(map(written, line["says"]))
            for n in range(1, TRIES + 1):
                sound, rate, m = p.say(text, FEELING[line["feeling"]], n, like)
                save(FOLDER / f"raw/voxcpm2/{avatar}/{line['id']}-{n}.wav", sound, rate)
                h = compare(" ".join(line["says"]), m["heard"], line["must"])
                note("voxcpm2", {f"{avatar}/{line['id']}-{n}": {"seconds": m["seconds"], "took": m["made"], "memory_gb": m["memory_gb"]} | h})
                print(f"{avatar} {line['id']}-{n}: {'right' if h['right'] else (h['missing'], h['names_wrong'])}, {m['seconds']} s in {m['made']} s | {m['heard']}", flush=True)
                if h["right"] and n >= 2 and not only:  # two at least, so that the manner can be compared too
                    break
    note("voxcpm2", {"about": {"where": p.hello.get("gpu"), "memory_gb": p.hello.get("memory_gb")}})


def first() -> int:
    room(7)
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
    texts = {f"{a}/{line['id']}": {"say": written(line["says"][0]), "about": FEELING[line["feeling"]], "like": str(FOLDER / f"raw/reference-{a}.wav")} for a in AVATARS for line in lines()}
    out = subprocess.run([str(PYTHON), str(Path(__file__).with_name("voxcpm_first.py")), str(MODEL)], input=json.dumps(texts), stdout=subprocess.PIPE, encoding="utf-8", env=env)
    if out.returncode:
        return out.returncode
    found = json.loads(out.stdout.splitlines()[-1])
    middle = {k: round(statistics.median(r[k] for r in found["each"].values()), 3) for k in ("first", "heard", "share")}
    note("voxcpm2", {"first": found | {"middle": middle}})
    print(json.dumps(middle), "memory", found["memory_gb"], "GB")
    return 0


def main(args: list[str]) -> int:
    if args[0] == "take":
        take(dict(a.split("=") for a in args[1:]))
        return 0
    if args[0] == "first":
        return first()
    p = Program()
    print(p.hello, flush=True)
    try:
        choose(p) if args[0] == "choose" else make(p, args[1:])
    finally:
        p.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
