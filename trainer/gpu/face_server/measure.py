"""The live face over a long sound, measured as the face server would make it live: every 1.12 seconds of sound, how long the 28 pictures took. Also a film of it all.

    python measure.py <folder of live-face> <folder of live-face-ear> <start.png> <heard.wav, 16 bit, 16 kHz, one channel> <the same sound for the film.wav> <film.mp4> <seconds left>

TRAINER_FACE_STAND_IN=1: the drawn pictures of the tests instead of FlashHead, for practice without a card. The last line is JSON:
{"pictures", "sound_seconds", "work", "per_second", "slowest", "late_steps", "load", "card_gb", "first", "last", "stand_in"} or {"problem": one sentence}.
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
from engine import PER_SECOND, SIDE, STEP, Drawn, FlashHead
from PIL import Image


def measure(model: Path, ear: Path, start: Path, heard: Path, voice: Path, out: Path, left: float) -> dict:
    with wave.open(str(heard)) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    stand_in = os.environ.get("TRAINER_FACE_STAND_IN") == "1"
    began = time.time()
    quick = os.environ.get("TRAINER_MEASURE_QUICK") == "1"  # step a: only whether it works, so not compiled; its pictures a second are lower than live
    compiled = os.environ.get("TRAINER_MEASURE_COMPILED") == "1"  # step a with everything: compiled as live, only shorter
    engine = Drawn() if stand_in else FlashHead(model, ear, live=True, compile=False if quick and not compiled else None)  # live: compiled for the card, as in the face server
    load = round(time.time() - began, 1)
    engine.take("neutral", Image.open(start))
    count, size, steps = -(-len(sound) // STEP), engine.many * STEP, []
    program = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIDE}x{SIDE}", "-r", str(PER_SECOND), "-i", "-",
                                "-i", str(voice), "-map", "0:v", "-map", "1:a", "-shortest", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                                "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    first = last = None
    work_began = time.time()
    for k in range(0, count, engine.many):
        if time.time() - began > left:
            break  # the wall of the step: what is made is kept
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
    card = 0.0
    if not stand_in:
        import torch

        card = round(torch.cuda.max_memory_reserved() / 1e9, 2)
    return {"pictures": made, "sound_seconds": round(len(sound) / 16000, 1), "work": round(sum(steps), 1), "per_second": round(made / max(sum(steps), 1e-9), 1),
            "slowest": round(max(steps, default=0), 3), "late_steps": sum(s > real_time for s in steps), "steps": len(steps), "load": load, "card_gb": card,
            "first": f"{out.stem}-first.png", "last": f"{out.stem}-last.png", "stand_in": stand_in}


if __name__ == "__main__":
    try:
        said = measure(*(Path(a).resolve() for a in sys.argv[1:7]), float(sys.argv[7]))
    except Exception as e:  # noqa: BLE001 - the owner reads one sentence, the rest stands above it
        import traceback

        traceback.print_exc()
        said = {"problem": f"The face could not be measured: {type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"}
    print(json.dumps(said), flush=True)
