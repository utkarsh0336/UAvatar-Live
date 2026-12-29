"""Local Pro-only portrait test. Use an approved idle GPU, no network and no shared writes."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
import sys
import time
import wave


def soften_cyan(chunk, side):
    """Reduce cold highlights near the mouth for a centered square portrait."""
    import numpy as np

    pixels = np.fromfile(chunk, dtype=np.uint8).reshape(-1, side, side, 3)
    left, top = side * 35 // 100, side * 42 // 100
    area = pixels[:, top:side*65//100, left:side*65//100]
    # Feather the correction in space and colour. Leave dark detail and warm skin intact.
    y, x = np.ogrid[:area.shape[1], :area.shape[2]]
    distance = ((x+left-side*.49)/(.145*side))**2 + ((y+top-side*.535)/(.104*side))**2
    mask = np.clip(2-2*distance, 0, 1).astype(np.float32)
    rgb = area.astype(np.float32)
    red, green, blue = rgb.transpose(3, 0, 1, 2)
    amount = mask * np.clip((rgb.min(axis=3)-105)/58, 0, 1)
    amount *= np.clip((np.minimum(green, blue+6)-red+8)/16, 0, 1)
    neutral = rgb.mean(axis=3, keepdims=True)*.96 + np.array([4, 1, -3], dtype=np.float32)
    area[:] = np.rint(rgb + amount[..., None]*(neutral-rgb)).clip(0, 255).astype(np.uint8)
    return pixels


def export_video(folder, wav, grade=False):
    """Mux a complete set of saved RGB chunks with the original voice, offline."""
    report = json.loads((folder / "timing.json").read_text())
    frames = report["frames"]
    side = report.get("side", 512)
    parts = []
    count = 0
    for start, size, _ in report["parts"]:
        part = folder / f"part-{start:04}.rgb"
        if start != count or part.stat().st_size != size * side * side * 3:
            raise ValueError(f"Incomplete frames at {start}")
        parts.append(part)
        count += size
    if count != frames or not count:
        raise ValueError("Incomplete render")
    with wave.open(str(wav)) as audio:
        if audio.getnframes() * 25 < count * audio.getframerate():
            raise ValueError("Short audio")
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-n", "-filter_threads", "1",
           "-threads", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-video_size", f"{side}x{side}",
           "-framerate", "25", "-i", "pipe:0", "-i", str(wav), "-t", str(count / 25),
           "-c:v", "libx264", "-threads", "3", "-crf", "14", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(folder / ("warm.mp4" if grade else "sofia.mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ff:
        with ff.stdin:
            for part in parts:
                if grade:
                    ff.stdin.write(soften_cyan(part, side))
                else:
                    with part.open("rb") as raw:
                        shutil.copyfileobj(raw, ff.stdin)
        if ff.wait():
            raise RuntimeError("Video export failed. Saved RGB chunks retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder with flash_head code and models")
    parser.add_argument("picture", type=Path)
    parser.add_argument("speech", type=Path, help="16 kHz mono signed 16-bit WAV")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=10, choices=range(1, 11))
    parser.add_argument("--grade", action="store_true", help="Soften cyan highlights around the mouth")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--close", action="store_true", help="Tighter camera framing for facial detail")
    parser.add_argument("--original", type=Path, help="Optional higher sample rate WAV for the MP4")
    parser.add_argument("--approved", action="store_true", help="Owner confirmed exclusive GPU use")
    args = parser.parse_args()
    if not args.approved:
        parser.error("Get approval for the graphics card first.")
    source, picture, speech, output = [p.resolve() for p in (args.source, args.picture, args.speech, args.output)]
    repo = Path(__file__).resolve().parents[3]
    if output == repo or repo in output.parents:
        parser.error("Use a private output folder outside the repository")
    original = (args.original or speech).resolve()
    output.mkdir(exist_ok=True, parents=True)
    if list(output.glob("part-*.rgb")):
        parser.error("Use a fresh output directory. Keep the completed frames.")
    sys.dont_write_bytecode = True
    watch = output.parent / "stop-gpu"
    model = source / "models/SoulX-FlashHead-1_3B"
    ear = source / "models/wav2vec2-base-960h"
    if not (model / "Model_Pro").is_dir() or not (model / "VAE_Wan").is_dir():
        parser.error("Missing Pro network or Wan VAE")
    # Use a private working directory for the upstream code and its relative files.
    code = output / "code"
    shutil.copytree(source / "flash_head", code / "flash_head",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)

    class ModelPath(str):
        def __truediv__(self, child):
            return code if child == "code" else Path(self) / child

    if watch.exists():
        sys.exit("Stop requested")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "trainer/gpu/face_server"))
    import numpy as np
    from PIL import Image
    from engine import FlashHead
    import torch
    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    free, total = torch.cuda.mem_get_info()
    print("Free MiB", free // 2**20, flush=True)
    if free < 5600 * 2**20:
        sys.exit("Not enough free memory")
    torch.cuda.set_per_process_memory_fraction(min(.86, (free - 256 * 2**20) / total))
    with wave.open(str(speech)) as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
            parser.error("Expected mono PCM16 at 16 kHz")
        samples = np.frombuffer(wav.readframes(args.seconds * 16000), "<i2").astype(np.float32) / 32768
    count = len(samples) // 640
    if count != args.seconds * 25:
        parser.error("Short audio")
    started = time.perf_counter()
    with torch.no_grad():
        engine = FlashHead(ModelPath(str(model)), ear, seed=args.seed, live=False, compile=False)
        print("Pro loaded", round(time.perf_counter()-started, 2), flush=True)
        if watch.exists():
            return
        with Image.open(picture) as photo:
            if args.close:
                w, h = photo.size
                side = round(min(w, h) * .84)
                left, top = (w - side) // 2, (h - side) // 2
                photo = photo.crop((left, top, left + side, top + side))
            engine.take("neutral", photo)
        torch.cuda.synchronize()
        began = time.perf_counter()
        report = {"setup": began - started, "fps": 25, "parts": [], "seed": args.seed, "close": args.close}
        size = 640 * engine.many
        for offset in range(0, count, engine.many):
            if watch.exists():
                return
            before = time.perf_counter()
            audio = samples[offset*640:offset*640+size]
            frames = engine.step(np.pad(audio, (0, size-len(audio))))[:count-offset]
            assert frames.shape == (min(engine.many, count-offset),512,512,3)
            path = output / f"part-{offset:04}.rgb"
            frames.tofile(path)
            report["parts"].append([offset,len(frames),time.perf_counter()-before])
            report.update(frames=offset+len(frames), seconds=time.perf_counter()-began,
                          peak_mib=torch.cuda.max_memory_allocated() / 2**20)
            (output / "timing.json").write_text(json.dumps(report, indent=2))
            print("Frames", report["frames"], "seconds", round(report["seconds"],2), flush=True)
    del engine
    torch.cuda.empty_cache()
    if not watch.exists():
        export_video(output, original, args.grade)


if __name__ == "__main__":
    main()
