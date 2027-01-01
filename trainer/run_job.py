"""python -m trainer.run_job <folder>: does one job, the same way on every place.

    job.json      what has to be done
    in/           the files for it
    out/          the files that were made
    result.json   how it ended. It is written last: a folder that has one is complete
"""
from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

from .checks import problem
from .contract import Job, JobResult
from .files import gone, keep, write
from .steps import closer, stands_in, work
from .tools import HAND


def run(folder: Path) -> JobResult:
    """A check that fails is a normal result. What breaks stands in `error`, in one sentence."""
    job, out, began = Job.model_validate_json((folder / "job.json").read_bytes()), folder / "out", time.monotonic()
    (folder / "result.json").unlink(missing_ok=True)
    gone(out)
    out.mkdir()
    HAND.most_gb = 0
    result = JobResult(job=job.id, place=job.place, seconds=0, practice=job.place == "practice" or stands_in())
    try:
        result.files, result.checks = work(job)(job, folder / "in", out)
        if job.kind in ("picture.make", "pose.make") and not problem(result.checks):
            result.closer = closer(out / next(iter(result.files.values())))
        for file in out.rglob("*"):  # before anybody hears that it is finished
            if file.is_file():
                keep(file)
    except Exception as e:
        traceback.print_exc()
        said = str(e).strip().splitlines()
        result.files, result.error = {}, (said[0] if said else type(e).__name__).rstrip(".") + "."
    if HAND.most_gb:  # a tool worked on the graphics card
        result.gpu, result.memory_gb = HAND.gpu, HAND.most_gb
    result.seconds = round(time.monotonic() - began, 3)
    write(folder / "result.json", result.model_dump_json(indent=1).encode())
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    end = run(Path(sys.argv[1]))
    print(end.error or f"Done in {end.seconds:.1f} s: {', '.join(end.files.values())}")
    sys.exit(bool(end.error))
