"""The live face over a long sound, measured as the face server would make it live: every 1.12 seconds of sound, how long the 28 pictures took. Also a film of it all.

    python measure.py <folder of live-face> <folder of live-face-ear> <start.png> <heard.wav, 16 bit, 16 kHz, one channel> <the same sound for the film.wav> <film.mp4> <seconds left>

TRAINER_FACE_STAND_IN=1: the drawn pictures of the tests instead of FlashHead, for practice without a card. TRAINER_FACE_FAST=all or no-fp8: the faster way of the makers (engine.py).
TRAINER_MEASURE_PACED=1: a step waits until its sound would be there, as in a lesson, and everything is compiled before the first one. TRAINER_FACE_KEPT: the folder in which the
face server keeps what was compiled (ways.py), so that this start is short too. The last line is JSON:
{"pictures", "sound_seconds", "work", "per_second", "slowest", "late_steps", "load", "warm", "card_gb", "first", "last", "stand_in", "fast"} or {"problem": one sentence}.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import ways
from engine import PER_SECOND, SIDE, STEP, WARM, Drawn, FlashHead
from PIL import Image


def measure(model: Path, ear: Path, start: Path, heard: Path, voice: Path, out: Path, left: float) -> dict:
    with wave.open(str(heard)) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    stand_in = os.environ.get("TRAINER_FACE_STAND_IN") == "1"
    began = time.time()
    quick = os.environ.get("TRAINER_MEASURE_QUICK") == "1"  # step a: only whether it works, so not compiled; its pictures a second are lower than live
    compiled = os.environ.get("TRAINER_MEASURE_COMPILED") == "1"  # step a with everything: compiled as live, only shorter
    fast, paced = os.environ.get("TRAINER_FACE_FAST", ""), os.environ.get("TRAINER_MEASURE_PACED") == "1"
    pack = ways.Pack(Path(kept), ways.belongs_to(model, fast)) if not stand_in and (kept := os.environ.get("TRAINER_FACE_KEPT", "")) else None
    if pack:
        pack.unpack()
    engine = Drawn() if stand_in else FlashHead(model, ear, live=True, compile=False if quick and not compiled else None, fast=fast)  # live: compiled for the card, as in the face server
    load = round(time.time() - began, 1)
    engine.take("neutral", Image.open(start))
    count, size, steps, warm = -(-len(sound) // STEP), engine.many * STEP, [], 0.0
    if fast or paced:  # the first pictures wait for the compiler: in a lesson he warms up before the class comes in
        one = time.perf_counter()
        for _ in range(WARM):
            engine.step(np.zeros(size, np.float32))
        if not stand_in:
            engine.anew("neutral", Image.open(start))
        warm = round(time.perf_counter() - one, 1)
        if pack:
            pack.keep()
    print("ready", flush=True)
    program = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIDE}x{SIDE}", "-r", str(PER_SECOND), "-i", "-",
                                "-i", str(voice), "-map", "0:v", "-map", "1:a", "-shortest", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                                "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    first = last = None
    work_began = time.time()
    for k in range(0, count, engine.many):
        if time.time() - began > left:
            break  # the wall of the step: what is made is kept
        if paced:
            time.sleep(max(0.0, work_began + k / PER_SECOND - time.time()))
        part = sound[k * STEP: k * STEP + size]
        one = time.perf_counter()
        pictures = engine.step(np.pad(part, (0, size - len(part))))[: count - k]
        steps.append(time.perf_counter() - one)
        first = pictures[0] if first is None else first
        last = pictures[-1]
        program.stdin.write(pictures.tobytes())
        if len(steps) % 50 == 0:
            print(f"{min(count, k + engine.many)} of {count} pictures, {time.time() - work_began:.0f} s", flush=True)
    program.stdin.close()
    program.wait()
    for name, picture in (("first", first), ("last", last)):
        if picture is not None:
            Image.fromarray(picture).save(out.with_name(f"{out.stem}-{name}.png"))
    made = len(steps) * engine.many
    real_time = engine.many / PER_SECOND  # 1.12 s: what one step may take live
    half = len(steps) // 2  # in the second run the questions come only in the second half: both halves are told apart
    halves = [{"per_second": round(len(part) * engine.many / max(sum(part), 1e-9), 1), "slowest": round(max(part), 3), "late_steps": sum(s > real_time for s in part)}
              for part in (steps[:half], steps[half:]) if part]
    late_at = [round(k * real_time, 1) for k, s in enumerate(steps) if s > real_time][:60]  # seconds of the sound
    card = 0.0
    if not stand_in:
        import torch

        card = round(torch.cuda.max_memory_reserved() / 1e9, 2)
    return {"pictures": made, "sound_seconds": round(len(sound) / 16000, 1), "work": round(sum(steps), 1), "per_second": round(made / max(sum(steps), 1e-9), 1),
            "slowest": round(max(steps, default=0), 3), "late_steps": sum(s > real_time for s in steps), "steps": len(steps), "load": load, "warm": warm, "card_gb": card, "fast": None if stand_in else engine.fast,
            "first": f"{out.stem}-first.png", "last": f"{out.stem}-last.png", "stand_in": stand_in, "halves": halves, "late_at": late_at}


if __name__ == "__main__":
    try:
        said = measure(*(Path(a).resolve() for a in sys.argv[1:7]), float(sys.argv[7]))
    except Exception as e:  # noqa: BLE001 - the owner reads one sentence, the rest stands above it
        import traceback

        traceback.print_exc()
        said = {"problem": f"The face could not be measured: {type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"}
    print(json.dumps(said), flush=True)
