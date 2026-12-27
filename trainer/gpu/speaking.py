"""The step "speaking" of prompt 14: his films for the known sentences of the lesson, and for waiting and listening, from SoulX-FlashTalk-14B.

    python -m trainer gpu fill speaking              the model into the Volume, without a GPU (once)
    python -m trainer gpu practise speaking          the same way in the container without a GPU: the real packages, files and folders, a tiny random network (no film)
    python -m trainer gpu step speaking --try        the first look: ten pieces of 10 to 13 seconds, the most telling ones first
    python -m trainer gpu fetch speaking-try         all of it onto this PC; done/<piece>/film.mp4 is the one to look at

It is booked in step d with two words of its own, each with its wall in the private walls file (steps.d_speaking_try, steps.d_speaking), as d's pictures are. It is not one of
d's two rounds of new clips. One at a time as everything: it runs before, between or after them.

The first half runs on this PC and costs nothing, `on_the_card` in the container (modal_app.speaking)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

from ..steps import speaking_program as program
from . import cloud

TRY, PRACTICE = "speaking-try", "practice-speaking"
SENTENCES = ["s01", "s02", "s03"]
SEEDS = (11, 12)
LOAD = 120.0  # seconds until the model stands on the card: 47 s on the H100 of Run A, from a Volume it is slower. An estimate
AROUND = 90.0  # seconds that Modal counts before and after the work
FRAME = (544, 592)  # the window of his pose "ready": the size for which the seconds of a step are given


# --- on this PC ---
def pose(a, folder: Path, kind: str = "ready") -> Path:
    """The pose that the avatar uses, else its newest try."""
    file = next((p.file for p in a.poses if p.id == kind and p.file), "")
    if file and (folder / file).is_file():
        return folder / file
    if found := sorted(folder.glob(f"poses/{kind}/try-*/pose.png")):
        return found[-1]
    raise cloud.Refused(f"The avatar has no pose {kind}.")


def lesson_sounds(folder: Path) -> dict[str, Path]:
    """The sounds of the newest try of the lesson, by the id of the sentence."""
    for lesson in sorted(folder.glob("lesson/try-*"), reverse=True):
        if found := {f.stem: f for f in sorted((lesson / "lesson-audio").glob("*.wav"))}:
            return found
    raise cloud.Refused("The avatar has no lesson with sounds yet.")


def try_pieces(a, folder: Path, classroom: Path, run: str = TRY) -> list[dict]:
    """The first look: three sentences as one sound with (a) him before the green wall, (b) him in the classroom, (c) his head and chest; and he listens, and he nods, without a
    word. Each with two seeds. First every form once: if the wall comes before the end, all forms are there."""
    from ..steps import speaking

    lines = lesson_sounds(folder)
    if missing := [s for s in SENTENCES if s not in lines]:
        raise cloud.Refused(f"The lesson has no sound for {', '.join(missing)}.")
    ready, close = pose(a, folder), folder / "photos/board_closeup.png"
    if missing := [f.name for f in (classroom, close) if not f.is_file()]:
        raise cloud.Refused(f"A picture for the first look is missing: {', '.join(missing)}")
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    work = speaking.Pieces(root)
    said, places = speaking.one_sound([(s, lines[s]) for s in SENTENCES])
    voice, quiet = work.sound("three-sentences", said), work.sound("quiet", speaking.room(10 * speaking.VOICE, speaking.VOICE, seed=5))
    green, there = work.picture("ready", *speaking.on_the_wall(ready)), work.picture("classroom", speaking.in_the_classroom(ready, classroom))
    near, silent = work.picture("closer", speaking.head_and_chest(close)), quiet | {"level": voice["sound"]}
    forms = [("a-green", green, voice, speaking.SPEAKS), ("b-classroom", there, voice, speaking.SPEAKS), ("listens", green, silent, speaking.LISTENS),
             ("nods", green, silent, speaking.NODS), ("c-closer", near, voice, speaking.SPEAKS)]
    for seed in SEEDS:
        for name, picture, sound, sentence in forms:
            work.add(f"{name}-{seed}", picture, sound, sentence, seed, **({"sentences": places} if sound is voice else {}))
    return work.write()


def measured() -> tuple[float, bool]:
    """The seconds of one step (28 pictures) in the window of his pose: from the films that have come back, else the estimate of the program."""
    found = [json.loads(f.read_text("utf-8")) for f in (cloud.folder() / "runs").glob("speaking-*/came/done/*/result.json")]
    steps = sorted(program.longer(r["a_step"], FRAME, r["size"]) for r in found if r.get("a_step") and not r.get("practice"))
    return (steps[len(steps) // 2], True) if steps else (program.A_STEP, False)


def expected(pieces: list[dict]) -> dict:
    """What it is likely to take and to cost, said before anything begins."""
    a_step, real = measured()
    seconds = LOAD + sum(program.longer(a_step, p["size"], FRAME) * program.steps(program.pictures_for(p["samples"])) + 5 for p in pieces)  # 5: the pictures into the file
    hourly = cloud.per_hour(cloud.rates(), gpu=True)
    return {"pieces": len(pieces), "seconds_of_film": round(sum(p["samples"] for p in pieces) / program.RATE, 1), "seconds_on_the_card": round(seconds),
            "dollars": round((seconds + AROUND) / 3600 * hourly, 2), "from": "measured on this card" if real else "an estimate, nothing is measured on this card yet"}


def left_of(word: str, book: dict) -> float:
    """What the wall of this word (from the private file) still allows: all its runs together stay inside it."""
    if why := cloud.in_order(book, "d", word):
        raise cloud.Refused(why)
    most = cloud.walls()["STEPS"].get(f"d_{word}")
    if not most:
        raise cloud.Refused(f"The wall of this run (steps.d_{word}) is not in the private walls file: nothing starts without it.")
    return max(0.0, most - sum(e.get("dollars") or 0.0 for e in book["steps"] if e.get("step") == "d" and e.get("word") == word))


def on_card(word: str, run: str, make: Callable[[], list[dict]], shown: Callable[[str], None]) -> list[dict]:
    """The pieces, what they are likely to cost, then the card. If this word still runs (its driver was lost), nothing is made or sent again: gpu_step follows it."""
    from . import prompt14

    book = cloud.ledger()
    most = left_of(word, book)
    if not any(e.get("open") and e.get("word") == word for e in book["steps"]):
        said = expected(make())
        shown(json.dumps({"run": run, "expected": said, "wall": round(most, 2)}))
        prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step("d", word, {"run": run}, shown, dollars=most)]


def step(shown: Callable[[str], None] = print, first_look: bool = False) -> list[dict]:
    from ..settings import data
    from . import prompt14

    a, folder = prompt14.avatar()
    if not first_look:
        raise cloud.Refused("The films of the whole lesson wait until the form is chosen from the first look: python -m trainer gpu step speaking --try")
    return on_card("speaking_try", TRY, lambda: try_pieces(a, folder, data() / "classroom/classroom.png"), shown)


def practise(shown: Callable[[str], None] = print) -> dict:
    """The way in the container without a card. It finds what a rented card would find first: a missing package, a missing file, another folder."""
    from ..settings import data
    from . import prompt14

    a, folder = prompt14.avatar()
    some = [p for p in try_pieces(a, folder, data() / "classroom/classroom.png", PRACTICE) if p["id"] in ("a-green-11", "b-classroom-11", "listens-11")]
    (cloud.folder() / "runs" / PRACTICE / "jobs/pieces.json").write_text(json.dumps(some, indent=1), "utf-8")
    prompt14.upload_jobs(PRACTICE, shown)
    return cloud.cpu_step("practice: the way of the films without a card (a tiny random network)", "speaking_try", {"run": PRACTICE, "deadline": 480}, shown)


# --- in the container ---
def on_the_card(root: Path, left: float, programs: list, commit: Callable[[], None], say: Callable[[str], None]) -> dict:
    """Runs steps/speaking_program.py in the Python of the live face. Every line of it goes into the log, every finished piece into the Volume at once."""
    from .. import store

    began, said, whole = time.monotonic(), {"pieces": {}}, False
    if missing := [id for id in ("speaking", "speaking-ear") if not store.there(id)]:
        said["problem"] = f"Not in the Volume, or not whole: {', '.join(missing)}. python -m trainer gpu fill speaking"
    elif not (root / "jobs/pieces.json").is_file():
        said["problem"] = "The pieces are not in the Volume: jobs/pieces.json is missing"
    else:
        with open(root / "program.log", "ab") as log:
            # -P: the folder of the program is not a place for packages (it has a voice.py and others)
            running = subprocess.Popen([str(store.python("face")), "-P", str(Path(program.__file__).resolve()), str(store.folder("speaking")), str(store.folder("speaking-ear")),
                                        str(root), str(max(1.0, left - 5))], stdout=subprocess.PIPE, stderr=log, encoding="utf-8")
            programs.append(running)
            for line in running.stdout:
                say(line.strip())
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if "piece" in m:
                    said["pieces"][m.pop("piece")] = m
                elif "end" in m:
                    whole = True
                else:
                    said |= m
                commit()
            running.wait()
        if not whole and "problem" not in said:
            said["problem"] = f"The program ended with {running.returncode} before all pieces were made. Its last words: {last_words(root / 'program.log')}"
    said |= {"seconds": round(time.monotonic() - began, 1), "practice": os.environ.get("TRAINER_CLIPS_STAND_IN") == "1", "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if said.get("problem"):
        say(said["problem"])
    (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")
    commit()
    return said


def last_words(file: Path) -> str:
    lines = [x.strip() for x in file.read_text("utf-8", errors="replace").splitlines() if x.strip()] if file.is_file() else []
    return lines[-1][:300] if lines else "it said nothing"
