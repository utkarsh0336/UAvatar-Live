"""Offline Sofia render. No provisioning, downloads, or automatic startup.

Use only in a prepared, approved, single-card FlashTalk environment.
Supply local SoulX-FlashTalk code, SoulX-FlashTalk-14B weights,
TencentGameMate/chinese-wav2vec2-base, portrait and a 16 kHz mono PCM WAV.
Output must be a fresh private directory outside the public repository.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import wave


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("code", "ckpt", "wav2vec", "image", "wav", "out"):
        parser.add_argument("--" + name, required=True, type=lambda x: Path(x).resolve())
    parser.add_argument("--approved-48gb", action="store_true")
    args = parser.parse_args()
    if not args.approved_48gb:
        parser.error("Separate permission required for the 48 GB run")
    repo = Path(__file__).resolve().parents[3]
    if args.out == repo or repo in args.out.parents or args.out.exists():
        parser.error("Use a fresh private output folder outside the repository")
    if not all(p.is_dir() for p in (args.code, args.ckpt, args.wav2vec)):
        parser.error("Supply the three local directories")
    if not args.image.is_file() or not shutil.which("ffmpeg"):
        parser.error("Need the image and ffmpeg")
    with wave.open(str(args.wav)) as src:
        if src.getparams()[:3] != (1, 2, 16000) or not src.getnframes():
            parser.error("Expected nonempty mono PCM16 at 16 kHz")
        samples = src.readframes(src.getnframes())
    if os.environ.get("WORLD_SIZE", "1") != "1":
        parser.error("Single card only")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      OMP_NUM_THREADS="3", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="3")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(repo / "benchmark/flashhead/pod"))
    import numpy as np
    import torch
    from flashtalk_engine import FlashTalk, SPF, FPS
    torch.set_num_threads(3)
    if torch.cuda.device_count() != 1 or torch.cuda.mem_get_info()[0] < 44 * 1024**3:
        parser.error("Need one idle 48 GB card")
    signal = np.frombuffer(samples, "<i2").astype(np.float32) / 32768
    args.out.mkdir(parents=True)
    stop = args.out / "stop-gpu"
    start = time.perf_counter()
    with torch.inference_mode():
        ft = FlashTalk(args.code, args.ckpt, args.wav2vec, args.image, 42)
        began = time.perf_counter()
        report = {"setup_s": began - start, "fps": FPS, "parts": []}
        try:
            size = ft.slice * SPF
            for index, pos in enumerate(range(0, len(signal), size)):
                if stop.exists():
                    return
                block = signal[pos:pos + size]
                frames = ft.step(np.pad(block, (0, size - len(block))))
                count = (len(block) + SPF - 1) // SPF
                if frames.shape != (ft.slice, ft.height, ft.width, 3):
                    raise ValueError("Unexpected frame dimensions")
                name = f"part-{index:05d}.bgr"
                frames[:count].tofile(args.out / name)
                report["parts"].append([name, count])
                report["render_s"] = time.perf_counter() - began
                (args.out / "timing.json").write_text(json.dumps(report, indent=2))
        finally:
            ft.stop()
        shape = f"{ft.width}x{ft.height}"
        del ft
        torch.cuda.empty_cache()
    cmd = ["ffmpeg", "-nostdin", "-n", "-loglevel", "error", "-filter_threads", "1",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", shape, "-r", str(FPS),
           "-i", "pipe:0", "-i", str(args.wav), "-c:v", "libx264", "-threads", "3",
           "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
           "-movflags", "+faststart", str(args.out / "Sofia-FlashTalk.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        with proc.stdin:
            for name, _ in report["parts"]:
                with (args.out / name).open("rb") as src:
                    shutil.copyfileobj(src, proc.stdin)
        if proc.wait():
            raise RuntimeError("Encoding failed. Frame files preserved.")


if __name__ == "__main__":
    main()
