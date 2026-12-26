"""A film of the live face, not live: a starting picture and a sound become an MP4. `python -m trainer.steps.face film <text>` starts this program.

    python film.py <folder of live-face> <folder of live-face-ear> <start.png> <heard.wav, 16 bit, 16 kHz, one channel> <the same sound for the film.wav> <film.mp4>

The last line that it prints is JSON: {"seconds", "pictures", "load", "work", "card_gb", "pieces"} or {"problem": one sentence}.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from engine import PER_SECOND, SIDE, STEP, FlashHead
from PIL import Image


def film(model: Path, ear: Path, start: Path, heard: Path, voice: Path, out: Path) -> dict:
    import torch

    if not torch.cuda.is_available():
        return {"problem": "There is no NVIDIA graphics card that this program can use."}
    with wave.open(str(heard)) as w:
        sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    engine = FlashHead(model, ear, live=False)
    engine.take("neutral", Image.open(start))
    count, size, began = -(-len(sound) // STEP), engine.many * STEP, time.time()
    program = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIDE}x{SIDE}", "-r", str(PER_SECOND), "-i", "-", "-i", str(voice),
                                "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)],
                               stdin=subprocess.PIPE)
    for k in range(0, count, engine.many):
        part = sound[k * STEP: k * STEP + size]
        program.stdin.write(engine.step(np.pad(part, (0, size - len(part))))[: count - k].tobytes())
        print(f"{min(count, k + engine.many)} of {count} pictures, {time.time() - began:.0f} s", flush=True)
    program.stdin.close()
    if program.wait():
        return {"problem": "The film could not be written."}
    return {"seconds": round(count / PER_SECOND, 2), "pictures": count, "load": engine.seconds_to_load, "work": round(time.time() - began, 1),
            "card_gb": round(torch.cuda.max_memory_reserved() / 1e9, 2), "pieces": bool(engine.pipe.vae.use_tiling)}


if __name__ == "__main__":
    try:
        said = film(*(Path(a).resolve() for a in sys.argv[1:7]))
    except Exception as e:  # noqa: BLE001 - the owner reads one sentence, the rest stands above it
        import traceback

        traceback.print_exc()
        small = "out of memory" in str(e).lower()
        said = {"problem": "The graphics card has too little memory for the live face." if small else f"The film did not work: {type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"}
    print(json.dumps(said), flush=True)
