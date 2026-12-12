"""Run one named setup/benchmark step on a worker and record timing events.

Usage (on the GPU worker):
  python3 run_step.py --events E.jsonl --run-id R --clock-id C --step NAME \
      [--timeout SEC] [--log FILE] [--flashhead-chunks --run-label L --frames-per-chunk N] -- CMD ARGS...

- Emits step_start / step_end (with exit_code, timed_out) on this process's
  monotonic clock. Durations come only from these paired events.
- With --flashhead-chunks, lines like
  "Generate video chunk-3 done, cost time: 1.23s" printed by FlashHead's
  generate_video.py are recorded as upstream_chunk_reported events. Those
  numbers are FlashHead's own report, not our measurement.
- A timeout kills the step's process group. It does NOT stop GPU billing;
  only stopping/terminating the cloud resource does that.

Standard library only. Exit code: the command's exit code, 124 on timeout.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uavbench.events import EventWriter  # noqa: E402

CHUNK_RE = re.compile(r"Generate video chunk-(\d+) done, cost time: ([0-9]*\.?[0-9]+)s")


def default_clock_id() -> str:
    return f"{socket.gethostname()}-pid{os.getpid()}"


def run(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--events", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--clock-id", help="clock domain id; reuse the same value for every step on one worker boot")
    p.add_argument("--step", required=True)
    p.add_argument("--timeout", type=float, default=None, help="seconds; kills the step when exceeded")
    p.add_argument("--log", help="file to tee combined stdout/stderr into")
    p.add_argument("--flashhead-chunks", action="store_true")
    p.add_argument("--run-label", default="run")
    p.add_argument("--frames-per-chunk", type=int, default=None)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    args = p.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        p.error("a command is required after --")

    clock = args.clock_id or default_clock_id()
    w = EventWriter(args.events, run_id=args.run_id, clock_id=clock)
    w.emit("step_start", step=args.step)

    timed_out = False
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1,
                                start_new_session=(os.name != "nt"))
    except OSError as exc:
        w.emit("step_end", step=args.step, exit_code=127, timed_out=False, error=str(exc)[:200])
        print(f"[run_step] could not start {cmd[0]!r}: {exc}", file=sys.stderr)
        return 127
    log_fh = open(args.log, "a", encoding="utf-8") if args.log else None

    def on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except ProcessLookupError:
            pass

    timer = threading.Timer(args.timeout, on_timeout) if args.timeout else None
    if timer:
        timer.daemon = True
        timer.start()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            if log_fh:
                log_fh.write(line)
                log_fh.flush()
            if args.flashhead_chunks:
                m = CHUNK_RE.search(line)
                if m:
                    cid = int(m.group(1))
                    meta = {"chunk_id": cid, "upstream_cost_s": float(m.group(2)), "run": args.run_label,
                            "phase": f"{args.run_label}:{'first_chunk_in_process' if cid == 0 else 'later_chunks_in_process'}"}
                    if args.frames_per_chunk:
                        meta["frames"] = args.frames_per_chunk
                    w.emit("upstream_chunk_reported", step=args.step, **meta)
        rc = proc.wait()
    finally:
        if timer:
            timer.cancel()
        if proc.stdout:
            proc.stdout.close()
        if log_fh:
            log_fh.close()
    if timed_out:
        rc = 124
    w.emit("step_end", step=args.step, exit_code=rc, timed_out=timed_out)
    print(f"[run_step] {args.step}: exit {rc}{' (TIMED OUT)' if timed_out else ''}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(run())
