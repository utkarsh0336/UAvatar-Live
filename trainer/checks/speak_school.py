"""A whole lesson of the school in another language, spoken by the own voice of an avatar, and before it the 20 test sentences of that language (trainer/data/test_sentences.json).

    python -m school.modules.languages lesson he class8-integers lesson-he.json          the lesson in the form of the contract
    python -m trainer.checks.speak_school lay he lesson-he.json D:/he --voice voice.wav [--addon addon.safetensors]
                                          two folders for `python -m trainer.run_job`: D:/he/prove and D:/he/lesson. They go to the card as they are, nothing is rented here
    python -m trainer.checks.speak_school try he lesson-he.json D:/he                    the same at once on this computer with the stand-in voice: it hums, and every result says so
    python -m trainer.checks.speak_school read D:/he                                     what came back: the share of understood words, and each sentence with a missing word

On the card the ear of that language has to be there (trainer/data/languages.json). Without it the sentences are made and every result says "not checked", never a share.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np

from ..contract import Job, JobResult, Lesson
from ..files import gone, write
from ..languages import CODES, missing_ear
from ..live.sound import wav

RATE = 16000


def lay(language: str, lesson: Path, to: Path, voice: Path | None = None, addon: Path | None = None, practice: bool = False) -> list[Path]:
    """The two jobs as folders. The test sentences stand first: a voice that fails there does not speak the lesson. `lesson`: {"lesson": …, "also": what is said around it}."""
    given = json.loads(lesson.read_text("utf-8"))
    told, also = Lesson.model_validate(given["lesson"]), given.get("also")
    if told.language != language:
        raise ValueError(f"this lesson is in {told.language}, not in {language}")
    out = []
    for name, kind, step in (("prove", "voice.prove", "voice"), ("lesson", "lesson.make", "teach")):
        folder, files = to / name, {"voice": voice, "addon": addon}
        gone(folder)
        (folder / "in").mkdir(parents=True)
        inputs = {k: f"{k}{f.suffix}" for k, f in files.items() if f}
        for k, file in inputs.items():
            shutil.copyfile(files[k], folder / "in" / file)
        if practice and not voice:
            inputs["voice"] = "voice.wav"
            write(folder / "in/voice.wav", base64.b64decode(hum({"shown": "x"})["wav"]))
        if name == "lesson":
            inputs["told"] = "told.json"
            write(folder / "in/told.json", told.model_dump_json(indent=1).encode())
        job = Job(id=f"school.{language}.{name}", avatar="school", place="practice" if practice else "desktop", kind=kind, step=step, item=name, name=f"{told.title} ({language})", attempt=1,
                  inputs=inputs, memory_gb=5.8, minutes=5,  # as for English (jobs/plan.py); for this language nobody has measured it
                  settings={"language": language, **({"also": also} if also else {})})
        write(folder / "job.json", job.model_dump_json(indent=1).encode())
        out.append(folder)
    return out


def hum(q: dict) -> dict:
    """The stand-in voice: a quarter of a second of a deep tone for each word. No ear listens to it, and it says so."""
    words, pieces, at = [], [np.zeros(RATE // 20, np.float32)], 0.05
    for w in q["shown"].split():
        pause = 0.25 if w[-1] in ",.?!:؟،" else 0.03
        pieces += [(0.2 * np.sin(2 * np.pi * 180 * np.arange(RATE // 4) / RATE)).astype(np.float32), np.zeros(round(pause * RATE), np.float32)]
        words.append([w, round(at, 3), 0.25])
        at += 0.25 + pause
    sound = np.concatenate(pieces)
    return {"wav": base64.b64encode(wav(sound, RATE)).decode(), "seconds": len(sound) / RATE, "understood": 0.0, "missing": [], "heard": "", "words": words, "checked": False}


def try_(folders: list[Path]) -> list[JobResult]:
    """Both jobs here, by the same functions as on the card, only with the stand-in voice, and nothing of it is kept among the sentences of an avatar."""
    from unittest import mock

    from ..steps import voice as steps
    done = []
    for folder in folders:
        job = Job.model_validate_json((folder / "job.json").read_bytes())
        (folder / "out").mkdir(exist_ok=True)
        with mock.patch.object(steps, "ask", lambda q: hum(q)), mock.patch("trainer.live.sentences.data", return_value=folder / "kept"):
            files, checks = (steps.prove if job.kind == "voice.prove" else steps.lesson)(job, folder / "in", folder / "out")
        gone(folder / "kept")
        result = JobResult(job=job.id, place="practice", seconds=0, practice=True, files=files, checks=checks)
        write(folder / "result.json", result.model_dump_json(indent=1).encode())
        done.append(result)
    return done


def read(folder: Path) -> str:
    lines = []
    for name in ("prove", "lesson"):
        file = folder / name / "result.json"
        if not file.is_file():
            lines.append(f"{name}: has not run yet")
            continue
        result = JobResult.model_validate_json(file.read_bytes())
        check = result.checks[0] if result.checks else None
        lines.append(f"{name}{' (practice: the stand-in hummed it)' if result.practice else ''}: " + (result.error or (
            f"{check.value:.1%} of the words understood" if check and check.value is not None else check.say if check and check.say else "every word understood")))
        listed = folder / name / "out/test.json"
        if listed.is_file():
            lines += [f"  {s['text']}  →  {s['heard']}  (missing: {', '.join(s['missing'])})" for s in json.loads(listed.read_text("utf-8"))["sentences"] if s["missing"]]
    return "\n".join(lines)


def main(args: list[str]) -> int:
    options = {m[1]: Path(args[i + 1]) for i, a in enumerate(args[:-1]) if (m := re.fullmatch(r"--(voice|addon)", a))}
    plain = [a for i, a in enumerate(args) if not a.startswith("--") and not (i and args[i - 1].startswith("--"))]
    if plain[:1] == ["read"] and len(plain) == 2:
        print(read(Path(plain[1])))
        return 0
    if len(plain) != 4 or plain[0] not in ("lay", "try") or plain[1] not in CODES:
        print(__doc__)
        return 2
    what, language, lesson, to = plain[0], plain[1], Path(plain[2]), Path(plain[3])
    folders = lay(language, lesson, to, options.get("voice"), options.get("addon"), practice=what == "try")
    if what == "try":
        try_(folders)
        print(read(to))
    else:
        print(f"{folders[0]} and {folders[1]} are laid. On the card, one after the other: python -m trainer.run_job <folder>")
    if ear := missing_ear(language):
        print(f"The ear for {language} is not on this computer ({ear.source}, {ear.gb} GB, {ear.licence}): without it nothing of this is checked.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
