"""The whole way of a voice in this window, with the same jobs as in a real run (trainer/run_job.py), without an avatar and without the pages.

    python -m trainer.steps.voice_trial four               the four voices of voice.json say the sample sentence
    python -m trainer.steps.voice_trial calm               the voice “calm” reads the training text, gets its add-on, proves itself and speaks the sample lesson
    python -m trainer.steps.voice_trial calm read prove    only these steps: read, train, prove, lesson. `prove` and `lesson` take the add-on if there is one
    python -m trainer.steps.voice_trial my.wav             the same with any sound of a voice that may be used

What is finished is not made again; delete its folder below <private folder>/trial/voice/ for that. It needs the graphics card alone.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .. import run_job
from ..contract import Job, JobResult
from ..files import write
from ..lists import load
from ..settings import data
from ..tools import HAND

STEPS = {"read": "voice.read", "train": "voice.train", "prove": "voice.prove", "lesson": "lesson.make"}


def job(folder: Path, kind: str, inputs: dict[str, Path], settings: dict) -> JobResult:
    """The result that is there, or a new one."""
    if (folder / "result.json").is_file() and not (r := JobResult.model_validate_json((folder / "result.json").read_bytes())).error:
        return r
    files = {name: f"{name}{file.suffix}" for name, file in inputs.items()}
    (folder / "in").mkdir(parents=True, exist_ok=True)
    for name, file in inputs.items():
        shutil.copyfile(file, folder / "in" / files[name])
    write(folder / "job.json", Job(id=f"trial.{kind}.{folder.name}.1", avatar="trial", place="desktop", kind=kind, step="voice", item=folder.name, name=folder.name, attempt=1,
                                   inputs=files, settings=settings, memory_gb=8, minutes=1).model_dump_json(indent=1).encode())
    return run_job.run(folder)


def say(name: str, r: JobResult) -> None:
    checks = "; ".join(f"{c.name}: {'good' if c.ok else 'NOT GOOD'}{'' if c.value is None else f' ({c.value:.3f})'}{f', {c.say}' if c.say else ''}" for c in r.checks)
    print(f"{name:8} {r.seconds:7.1f} s  {r.memory_gb or 0:4.1f} GB  {r.error or checks}", flush=True)


def main(args: list[str]) -> int:
    room, lists = data() / "trial/voice", load("voice")
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    if args[0] == "four":
        for v in lists["voices"]:
            say(v["id"], job(room / "four" / v["id"], "voice.make", {}, {"about": v["description"], "say": lists["sample_sentence"], "names": ["Eitan"]}))
        print(f"Listen to them: {room / 'four'}\\<name>\\out\\voice.wav")
        return 0
    voice = Path(args[0]) if args[0].endswith(".wav") else room / "four" / args[0] / "out/voice.wav"
    if not voice.is_file():
        print(f"There is no voice “{args[0]}” yet. First: python -m trainer.steps.voice_trial four")
        return 2
    mine, bad = room / voice.parent.parent.name if voice.name == "voice.wav" else room / voice.stem, 0
    for step in args[1:] or STEPS:
        inputs = {"voice": voice}
        if step == "train":
            inputs["sound"] = mine / "read/out/reading.zip"
        elif step != "read" and (addon := mine / "train/out/addon.safetensors").is_file():
            inputs["addon"] = addon
        if missing := [f for f in inputs.values() if not f.is_file()]:
            print(f"{step}: {missing[0]} is missing.")
            return 1
        say(step, r := job(mine / step, STEPS[step], inputs, {}))
        bad += bool(r.error) or not all(c.ok for c in r.checks)
    print(json.dumps({"folder": str(mine)}))
    return int(bool(bad))


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    finally:
        HAND.put_down()
