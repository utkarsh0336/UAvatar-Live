"""LOCAL TEST DOUBLE of it_server.py's file protocol (no model, no GPU). Not InfiniteTalk.

Same files as the real worker: <root>/srv/{READY,alive,<id>.job -> <id>.running}, <job dir>/{native.mp4,server.json}.
The "video" is the job's ref.png as a still with speech.wav as soundtrack (ffmpeg). Used by backend tests to check
the contract (paths, job JSON, withdraw, retrieval, logs) before any pod exists.

    python fake_worker.py <root> [--gen-s 2] [--fail-on-text FAIL]
"""
import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--gen-s", type=float, default=2.0)
    ap.add_argument("--max-jobs", type=int, default=100)
    ap.add_argument("--fail-ids", default="", help="comma list of job ids to fail")
    a = ap.parse_args()
    srv = Path(a.root) / "srv"
    srv.mkdir(parents=True, exist_ok=True)
    (Path(a.root) / "logs").mkdir(exist_ok=True)
    beat = lambda s: (srv / "alive").write_text(json.dumps({"pid": os.getpid(), "t": time.time(), "state": s,
                                                            "model": "fake"}))
    beat("loading")
    (srv / "READY").write_text(json.dumps({"load_s": 0.0, "t": time.time(), "gpus": 0, "model": "fake"}))
    fail = {x for x in a.fail_ids.split(",") if x}
    n = 0
    while n < a.max_jobs:
        beat("idle")
        jobs = sorted(srv.glob("*.job"))
        if not jobs:
            if (srv / "STOP").exists():
                return
            time.sleep(0.2)
            continue
        run = jobs[0].with_suffix(".running")
        jobs[0].rename(run)
        spec = json.loads(run.read_text())
        d = Path(spec["dir"])
        beat("busy")
        t1 = time.time()
        time.sleep(a.gen_s)
        res = {"ok": False, "load_s": 0.0, "job_index": n, "gpus": 0, "model": "fake", "prompt": spec.get("prompt")}
        if run.stem in fail:
            res["error"] = "rank 0: RuntimeError: simulated failure (fake worker)"
        else:
            cmd = [shutil.which("ffmpeg") or "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "25",
                   "-i", str(d / "ref.png"), "-i", str(d / "speech.wav"), "-vf", "scale=448:-2", "-c:v", "libx264",
                   "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(d / "native.mp4")]
            subprocess.run(cmd, check=True)
            res.update(ok=True, generate_s=round(time.time() - t1, 1), total_s=round(time.time() - t1, 1), frames=0)
        (d / "server.json").write_text(json.dumps(res))
        run.unlink()
        n += 1


if __name__ == "__main__":
    main()
