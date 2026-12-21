"""FlashTalk smoke render through the live worker's own engine: fixed WAV in, MP4 + timing JSON out.

Feeds the WAV to `FlashTalk.step` in the same 28-frame slices the live worker uses (silence-padded), so the
render and the per-step timings come from the integration code, not upstream's demo script. Output is an
OFFLINE RENDER for human review (likeness, lip sync, look vs the InfiniteTalk reference); it is not a live call
and its timings are not call latency.

  python ft_smoke.py --code SoulX-FlashTalk --ckpt models/SoulX-FlashTalk-14B --wav2vec models/chinese-wav2vec2-base \
      --image nancy_416x720.png --wav sales_reply_16k.wav --out out/      [torchrun --nproc_per_node=8 for 8 GPUs]

Nothing here starts, stops or provisions cloud resources.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

from flashtalk_engine import DEFAULT_PROMPT, FPS, SPF, SR, FlashTalk


def read_wav_16k_mono(p: Path) -> np.ndarray:
    with wave.open(str(p), "rb") as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{p}: need 16 kHz mono PCM16, got {w.getframerate()} Hz x{w.getnchannels()}")
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0


def percentile(xs, q):
    return float(np.percentile(np.asarray(xs), q)) if xs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", type=Path, required=True)
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--wav2vec", type=Path, required=True)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--wav", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    ap.add_argument("--cpu-offload", action="store_true")
    ap.add_argument("--frame-num", type=int, default=None)
    ap.add_argument("--lead-silence-chunks", type=int, default=2, help="listening motion before the reply")
    args = ap.parse_args()
    for name in ("code", "ckpt", "wav2vec", "image", "wav", "out"):
        setattr(args, name, getattr(args, name).resolve())
    audio = read_wav_16k_mono(args.wav)  # before chdir inside the engine

    ft = FlashTalk(args.code, args.ckpt, args.wav2vec, args.image, args.seed, prompt=args.prompt,
                   cpu_offload=args.cpu_offload, frame_num=args.frame_num)
    if ft.rank != 0:
        ft.follow()
        return 0
    n = ft.slice * SPF
    pad = (-len(audio)) % n
    speech = np.concatenate([audio, np.zeros(pad, np.float32)]).reshape(-1, n)
    chunks = [np.zeros(n, np.float32)] * args.lead_silence_chunks + list(speech) + [np.zeros(n, np.float32)]
    args.out.mkdir(parents=True, exist_ok=True)
    raw = args.out / "frames.bgr"
    steps = []
    with open(raw, "wb") as f:
        for c in chunks:
            t = time.perf_counter()
            frames = ft.step(c)
            steps.append(time.perf_counter() - t)
            f.write(frames.tobytes())
    ft.stop()
    chunk_s = ft.slice / FPS
    full_audio = np.concatenate(chunks)
    wav_out = args.out / "audio_used.wav"
    with wave.open(str(wav_out), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(full_audio, -1, 1) * 32767).astype(np.int16).tobytes())
    mp4 = args.out / "flashtalk_smoke.mp4"
    label = "FlashTalk offline smoke render - not a live call"
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{ft.width}x{ft.height}", "-r", str(FPS), "-i", str(raw), "-i", str(wav_out)]
    tail = ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4)]
    vf = f"drawtext=text='{label}':x=8:y=8:fontsize=14:fontcolor=white:box=1:boxcolor=black@0.6"
    # The render is paid for by now: a missing font must not lose it. Fall back to an unlabelled file + sidecar.
    burned = subprocess.run(base + ["-vf", vf] + tail).returncode == 0
    if not burned:
        subprocess.run(base + tail, check=True)
        (args.out / "LABEL.txt").write_text(label + "\n")
    raw.unlink()
    warm = steps[1:] or steps
    report = {
        "kind": "offline smoke render (not a live call)", "label_burned_in": burned,
        "gpus": ft.world, "frame_num": ft.slice + ft.motion, "new_frames_per_step": ft.slice,
        "resolution": f"{ft.width}x{ft.height}", "load_s": ft.load_s, "warm_up_s": ft.warm_s,
        "chunk_video_s": chunk_s, "steps": len(steps),
        "step_s_median": percentile(warm, 50), "step_s_p95": percentile(warm, 95), "step_s_max": max(warm),
        "real_time_factor_median": percentile(warm, 50) / chunk_s,
        "realtime_capable": percentile(warm, 95) < chunk_s,
        # one chunk of audio must exist before its step can start; excludes STT, LLM, TTS and network
        "first_frame_after_audio_start_s_estimate": chunk_s + percentile(warm, 50),
        "steps_s": [round(s, 4) for s in steps],
        "host": platform.node(), "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "inputs": {"image": args.image.name, "wav": args.wav.name, "seed": args.seed, "prompt": args.prompt},
    }
    (args.out / "timing.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "steps_s"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
