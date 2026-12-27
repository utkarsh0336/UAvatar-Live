"""The step "speaking" of prompt 14: his films for the known sentences of the lesson, and for waiting and listening, from SoulX-FlashTalk-14B.

    python -m trainer gpu fill speaking              the model into the Volume, without a GPU (once)
    python -m trainer gpu practise speaking          the same way in the container without a GPU: the real packages, files and folders, a tiny random network (no film)
    python -m trainer gpu step speaking --try        the first look: ten pieces of 10 to 13 seconds, the most telling ones first
    python -m trainer gpu fetch speaking-try         all of it onto this PC; done/<piece>/film.mp4 is the one to look at
    python -m trainer gpu step speaking [--seeds 11,12] [--cost]     every film of the lesson, from two cameras (steps/speaking_lesson.py): first each once, then what he says
                                                     with the second seed, as far as the wall allows. --cost says only what it is likely to cost
    python -m trainer gpu fetch speaking-lesson-01   all of it onto this PC (the number is that of the lesson)
    python -m trainer gpu films [s05-s07-board=12] [s17-close=again] [--cameras 1|2]     into the lesson, speaking.json beside it; another seed, or a word, for a film.
                                                     --cameras 1: the lesson stays on camera 1, whole; the films for that are among them

It is booked in step d with two words of its own, each with its wall in the private walls file (steps.d_speaking_try, steps.d_speaking), as d's pictures are. It is not one of
d's two rounds of new clips. One at a time as everything: it runs before, between or after them.

The first half runs on this PC and costs nothing, `on_the_card` in the container (modal_app.speaking)."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

from ..steps import speaking_program as program
from . import cloud

TRY, PRACTICE, LESSON = "speaking-try", "practice-speaking", "speaking-lesson-"  # and the number of the lesson: its sentences are in the films
SENTENCES = ["s01", "s02", "s03"]
SEEDS = (11, 12)
LOAD = 65.0  # seconds until the model stands on the card. Measured: 62.7
AROUND = 90.0  # seconds that Modal counts before and after the work. Measured: about 60
LAST_CUT = 150.0  # seconds that the last films may still take to be cut out when the card has filmed the last one. What is not cut out then, the PC does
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


def newest_lesson(folder: Path) -> Path:
    for lesson in sorted(folder.glob("lesson/try-*"), reverse=True):
        if any((lesson / "lesson-audio").glob("*.wav")):
            return lesson
    raise cloud.Refused("The avatar has no lesson with sounds yet.")


def lesson_sounds(folder: Path) -> dict[str, Path]:
    """The sounds of the newest try of the lesson, by the id of the sentence."""
    return {f.stem: f for f in sorted((newest_lesson(folder) / "lesson-audio").glob("*.wav"))}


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

    most = left_of(word, cloud.ledger())
    if not _runs(word):
        said = expected([p for p in make() if not has_come(run, p)])
        shown(json.dumps({"run": run, "expected": said, "wall": round(most, 2)}))
        if said["dollars"] > most:
            shown("That is more than the wall still allows. The wall ends it: the films at the end of the list are then not made. Every film before them is whole.")
        prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step("d", word, {"run": run}, shown, dollars=most)]


def lesson_run(folder: Path) -> str:
    return LESSON + newest_lesson(folder).name.rpartition("-")[2]


def has_come(run: str, piece: dict) -> bool:
    """This film is on this PC already, whole and real. The program on the card does not make it again."""
    file = cloud.folder() / "runs" / run / "came/done" / piece["id"] / "result.json"
    said = json.loads(file.read_text("utf-8")) if file.is_file() else {"problem": "it has not come"}
    return not said.get("problem") and not said.get("practice")


def lesson_pieces(a, folder: Path, seeds: Iterable[int] = SEEDS, root: Path | None = None) -> list[dict]:
    """Every film of the newest lesson: its sentences to the class, the ready answers, and how he waits and listens. What has come of an earlier order stays in the list."""
    from ..contract import Lesson
    from ..steps import speaking_lesson as films

    at, run = newest_lesson(folder), lesson_run(folder)
    root = root or cloud.folder() / "runs" / run / "jobs"
    told = Lesson.model_validate_json((at / "lesson.json").read_bytes())
    if missing := [s for s in told.sounds() if "question" not in s and not (at / s).is_file()]:
        raise cloud.Refused(f"The lesson has no sound {missing[0]}.")
    before = json.loads((root / "pieces.json").read_text("utf-8")) if (root / "pieces.json").is_file() else []
    made = films.pieces(root, told, at, pose(a, folder), seeds)
    made += [p for p in before if p["id"] not in {m["id"] for m in made} and has_come(run, p)]
    (root / "pieces.json").write_text(json.dumps(made, indent=1, ensure_ascii=False), "utf-8")
    return made


def step(shown: Callable[[str], None] = print, first_look: bool = False, seeds: Iterable[int] = SEEDS, only_cost: bool = False) -> list[dict]:
    from ..settings import data
    from . import prompt14

    a, folder = prompt14.avatar()
    if first_look:
        word, run, make = "speaking_try", TRY, lambda: try_pieces(a, folder, data() / "classroom/classroom.png")
    else:
        word, run, make = "speaking", lesson_run(folder), lambda: lesson_pieces(a, folder, seeds)
        if only_cost:
            with tempfile.TemporaryDirectory(prefix="speaking-") as room:
                return [expected([p for p in lesson_pieces(a, folder, seeds, Path(room)) if not has_come(run, p)])]
    return on_card(word, run, make, shown)


def _runs(word: str) -> bool:
    return any(e.get("open") and e.get("word") == word for e in cloud.ledger()["steps"])


def films(words: list[str], shown: Callable[[str], None] = print) -> dict:
    """After the fetch: the films go into the lesson of the avatar. What was not cut out in the container is cut out on this PC. `words`: <film>=<seed>, <film>=good or
    <film>=again, and --cameras 1 or 2."""
    from ..steps import speaking_lesson
    from . import prompt14

    _, folder = prompt14.avatar()
    run = cloud.folder() / "runs" / lesson_run(folder)
    if not (run / "jobs/pieces.json").is_file():
        raise cloud.Refused("The films of the lesson have not been made yet: python -m trainer gpu step speaking")
    chosen, said, cameras, words = {}, {}, None, list(words)
    if "--cameras" in words:
        at = words.index("--cameras")
        if words[at + 1:at + 2] not in (["1"], ["2"]):
            raise cloud.Refused("--cameras 1 or --cameras 2")
        cameras = int(words[at + 1])
        del words[at:at + 2]
    for word in words:
        film, _, what = word.partition("=")
        if what.isdigit():
            chosen[film] = int(what)
        elif what in ("good", "again"):
            said[film] = what
        else:
            raise cloud.Refused(f"“{word}” is not understood: s17-close=12 takes another seed, s17-close=again leaves the film out, s17-close=good takes it back.")
    at = newest_lesson(folder)
    try:
        made = speaking_lesson.take_in(at, run / "jobs", run / "came/done", chosen, said, shown, cameras)
    except ValueError as e:
        raise cloud.Refused(str(e)) from None
    return {"lesson": at.name, "cameras": made["cameras"], "films": {e["id"]: {k: e[k] for k in ("cameras", "seed", "seconds", "word", "practice", "blinks")} for e in made["films"]}}


def practise(shown: Callable[[str], None] = print) -> dict:
    """The way of the lesson's films in the container without a card, with the cut-out beside it. It finds what a rented card would find first: a missing package, a missing
    file, another folder."""
    from . import prompt14

    a, folder = prompt14.avatar()
    root = cloud.folder() / "runs" / PRACTICE / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    made = lesson_pieces(a, folder, SEEDS[:1], root)
    some = [min((p for p in made if p["view"] == view and p["what"] == "speak"), key=lambda p: p["samples"], default=None) for view in ("board", "close")]  # the shortest of each camera
    (root / "pieces.json").write_text(json.dumps([p for p in some if p], indent=1, ensure_ascii=False), "utf-8")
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
        with open(root / "program.log", "ab") as log, _cutting(root, programs, left, say, said["pieces"], commit):
            # -P: the folder of the program is not a place for packages (it has a voice.py and others)
            running = subprocess.Popen([str(store.python("face")), "-P", str(Path(program.__file__).resolve()), str(store.folder("speaking")), str(store.folder("speaking-ear")),
                                        str(root), str(max(1.0, left - LAST_CUT / 3))], stdout=subprocess.PIPE, stderr=log, encoding="utf-8")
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


@contextlib.contextmanager
def _cutting(root: Path, programs: list, left: float, say: Callable[[str], None], pieces: dict, commit: Callable[[], None]):
    """While the card films, the processors cut out what has come (steps/speaking_lesson.py). Whatever happens to this program, the films themselves are safe in done/."""
    if not any("film" in p for p in json.loads((root / "jobs/pieces.json").read_text("utf-8"))):  # the first look is only looked at
        yield
        return
    began = time.monotonic()
    with open(root / "cut.log", "ab") as log:
        behind = ["nice", "-n", "10"] if os.name == "posix" else []  # the card never waits for it
        few = {"TRAINER_AT_ONCE": "2", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}  # of the 4 processors: with all of them the container would be held back, also the card
        cutter = subprocess.Popen([*behind, sys.executable, "-m", "trainer.steps.speaking_lesson", str(root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, encoding="utf-8",
                                  cwd=Path(__file__).resolve().parents[2], env=os.environ | few)
    programs.append(cutter)

    def hear() -> None:
        for line in cutter.stdout:
            say(line.strip())
            with contextlib.suppress(ValueError):
                m = json.loads(line)
                pieces.setdefault(m.pop("cut"), {})["cut"] = m
                commit()

    ear = threading.Thread(target=hear, daemon=True)
    ear.start()
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            cutter.stdin.close()  # no film comes any more
        try:
            cutter.wait(timeout=max(1.0, min(LAST_CUT, left - (time.monotonic() - began))))
        except subprocess.TimeoutExpired:
            cutter.kill()
            say("What is not cut out yet, the PC does: python -m trainer gpu films")
        ear.join(timeout=5)


def last_words(file: Path) -> str:
    lines = [x.strip() for x in file.read_text("utf-8", errors="replace").splitlines() if x.strip()] if file.is_file() else []
    return lines[-1][:300] if lines else "it said nothing"
