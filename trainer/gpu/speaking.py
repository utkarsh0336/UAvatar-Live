"""The step "speaking" of prompt 14: his films for the known sentences of the lesson, and for waiting and listening, from SoulX-FlashTalk-14B.

    python -m trainer gpu fill speaking              the model into the Volume, without a GPU (once)
    python -m trainer gpu practise speaking          the same way in the container without a GPU: the real packages, files and folders, a tiny random network (no film)
    python -m trainer gpu step speaking --try [--cost]     the second look: four pieces from his calm start picture. (The first one, ten pieces, is the run speaking-try.)
    python -m trainer gpu fetch speaking-try-2       all of it onto this PC; done/<piece>/film.mp4 is the one to look at
    python -m trainer gpu step speaking [--seeds 11,12] [--films a,b] [--cost]     every film of the lesson (steps/speaking_lesson.py): first each once, then what he says with
                                                     the second seed, as far as the wall allows. --cost says only what it is likely to cost. The lesson has one
                                                     camera; <avatar>/speaking/near.json: these sentences are filmed from near too
    python -m trainer gpu fetch speaking-lesson-01   all of it onto this PC (the number is that of the lesson)
    python -m trainer.steps.speaking_finish raw <run> <run>/repaired     mouth, seams and blinks, on this PC
    python -m trainer gpu films [s05-s07-board=12] [s17-close=again] [--cameras 1|2]     into the lesson, speaking.json beside it; another seed, or a word, for a film.
                                                     --cameras 1: the lesson stays on camera 1, whole; the films for that are among them

AptAvatar, to be tested against it (the owner, 29 December 2026): the same four pieces, only for the judges. No lesson uses it, and FlashTalk stays in place:

    python -m trainer gpu step apt --try --cost      what it is likely to cost, and whether the licence of its weights is confirmed. It starts nothing
    python -m trainer gpu fill speaking-films        refused until the licence is confirmed (trainer/store.py licence_says), and so are the next two
    python -m trainer gpu practise apt
    python -m trainer gpu step apt --try             only with the wall that the owner gives for it (steps.t_apt_try)
    python -m trainer gpu fetch apt-try-1

FlashTalk is booked in step d with two words of its own, each with its wall in the private walls file (steps.d_speaking_try, steps.d_speaking), as d's pictures are. It is not one of
d's two rounds of new clips. One at a time as everything: it runs before, between or after them.

The first half runs on this PC and costs nothing, `on_the_card` in the container (modal_app.speaking)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Iterable

from .. import store
from ..steps import speaking_program as program
from . import cloud

TRY, PRACTICE, LESSON = "speaking-try-2", "practice-speaking", "speaking-lesson-"  # and the number of the lesson: its sentences are in the films
APT_TRY, APT_PRACTICE = "apt-try-1", "practice-apt"
MODEL = {"talk": "speaking", "apt": "speaking-films"}  # the network of a piece: its id in trainer/store.py
SENTENCES = ["s01", "s02", "s03"]
SEEDS = (11, 12)
LOOKS = (("board", 21), ("board", 22), ("close", 21), ("waits", 21))  # the second look: which camera, or how he waits; the seed
START = "speaking/start.png"  # in the folder of the avatar: his calm start picture, in the frame of his poses. No stylus, the hands loosely together
LOAD = 65.0  # seconds until the model stands on the card. Measured: 62.7
AROUND = 90.0  # seconds that Modal counts before and after the work. Measured: about 60
LAST = 50.0  # seconds that stay for the last film on its way into the Volume
NEAR = "speaking/near.json"  # in the folder of the avatar: sentences that are filmed from near too, ["s01", "s23"]. Without it there is one camera (the owner, 29 December 2026)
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


def begins_with(a, folder: Path) -> Path:
    """What every speaking, waiting and listening film begins with: his calm start picture if there is one, else his pose. What is wrong in it is wrong in every film: with the
    stylus in his hand the model let it bend and vanish, and scribbles on the skin moved with him."""
    return folder / START if (folder / START).is_file() else pose(a, folder)


def newest_lesson(folder: Path) -> Path:
    for lesson in sorted(folder.glob("lesson/try-*"), reverse=True):
        if any((lesson / "lesson-audio").glob("*.wav")):
            return lesson
    raise cloud.Refused("The avatar has no lesson with sounds yet.")


def lesson_sounds(folder: Path) -> dict[str, Path]:
    """The sounds of the newest try of the lesson, by the id of the sentence."""
    return {f.stem: f for f in sorted((newest_lesson(folder) / "lesson-audio").glob("*.wav"))}


def try_pieces(a, folder: Path, run: str = TRY, network: str = "talk") -> list[dict]:
    """The second look: three sentences as one sound from camera 1 with two seeds, the greeting from the near camera (its pictures cost most), and he waits without a word. Pictures,
    sentences and quiet ends are those of the lesson, so what is good here is good there. The most telling one first: if the wall comes before the end, it is there.
    `network` "apt": the same sounds, pictures and seeds for AptAvatar, with what his hands do in every step (steps/speaking_moves.py)."""
    from ..steps import speaking, speaking_moves
    from ..steps import speaking_lesson as films

    lines = lesson_sounds(folder)
    if missing := [s for s in SENTENCES if s not in lines]:
        raise cloud.Refused(f"The lesson has no sound for {', '.join(missing)}.")
    picture, root = begins_with(a, folder), cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    work = speaking.Pieces(root)
    said, places = speaking.one_sound([(s, lines[s]) for s in SENTENCES])
    hello, place = speaking.one_sound([(SENTENCES[0], lines[SENTENCES[0]])])
    voice, quiet = work.sound("three-sentences", said), work.sound("quiet", speaking.room(6 * speaking.VOICE, speaking.VOICE, seed=5))
    says, begins = {"board": (voice, places), "close": (work.sound("greeting", hello), place)}, {}
    for view in ("board", "close"):
        start, more, _ = films.start(view, picture)
        begins[view] = work.picture(f"start-{view}", start) | more
    for what, seed in LOOKS:
        if what == "waits":
            work.add(f"waits-{seed}", begins["board"], quiet | {"level": voice["sound"]}, films.WAITS, seed)
        else:
            work.add(f"{what}-{seed}", begins[what], says[what][0], speaking.SPEAKS, seed, sentences=says[what][1])
    if network == "apt":
        for n, p in enumerate(work.all):
            moves = speaking_moves.of(program.pictures_for(p["samples"]), p.get("sentences", []), near=p["id"].startswith("close"), first=3 * n)  # the second seed begins with another one
            p |= {"network": network, "moves": moves, "sentence": moves[0]}
    return work.write()


def measured() -> tuple[float, bool]:
    """The seconds of one step (28 pictures) in the window of his pose: from the films that have come back, else the estimate of the program."""
    found = [json.loads(f.read_text("utf-8")) for f in (cloud.folder() / "runs").glob("speaking-*/came/done/*/result.json")]
    steps = sorted(program.longer(r["a_step"], FRAME, r["size"]) for r in found if r.get("a_step") and not r.get("practice"))
    return (steps[len(steps) // 2], True) if steps else (program.FlashTalk.a_step, False)


def expected(pieces: list[dict]) -> dict:
    """What it is likely to take and to cost, said before anything begins."""
    network = program.NETWORKS[pieces[0].get("network", "talk") if pieces else "talk"]
    a_step, real = measured() if network is program.FlashTalk else (network.a_step, False)
    seconds = LOAD + sum(program.longer(a_step, p["size"], FRAME) * program.steps(program.pictures_for(p["samples"]), network.shape) + 5 for p in pieces)  # 5: the pictures into the file
    hourly = cloud.per_hour(cloud.rates(), gpu=True)
    return {"pieces": len(pieces), "seconds_of_film": round(sum(p["samples"] for p in pieces) / program.RATE, 1), "seconds_on_the_card": round(seconds),
            "dollars": round((seconds + AROUND) / 3600 * hourly, 2), "from": "measured on this card" if real else "an estimate, nothing is measured on this card yet"}


def left_of(word: str, book: dict, step: str = "d") -> float:
    """What the wall of this word (from the private file) still allows: all its runs together stay inside it."""
    if why := cloud.in_order(book, step, word):
        raise cloud.Refused(why)
    if step == "t":
        cloud.settle(step, word)
        book = cloud.ledger()
    most = cloud.walls()["STEPS"].get(f"{step}_{word}")
    if not most:
        raise cloud.Refused(f"The wall of this run (steps.{step}_{word}) is not in the private walls file: nothing starts without it.")
    return max(0.0, most - sum(e.get("dollars") or 0.0 for e in book["steps"] if e.get("step") == step and e.get("word") == word))


def on_card(word: str, run: str, make: Callable[[], list[dict]], shown: Callable[[str], None], step: str = "d") -> list[dict]:
    """The pieces, what they are likely to cost, then the card. If this word still runs (its driver was lost), nothing is made or sent again: gpu_step follows it."""
    from . import prompt14

    most = left_of(word, cloud.ledger(), step)
    if not _runs(word):
        said = expected([p for p in make() if not has_come(run, p)])
        shown(json.dumps({"run": run, "expected": said, "wall": round(most, 2)}))
        if said["dollars"] > most:
            shown("That is more than the wall still allows. The wall ends it: the films at the end of the list are then not made. Every film before them is whole.")
        prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step(step, word, {"run": run}, shown, dollars=most)]


def apt(shown: Callable[[str], None] = print, only_cost: bool = False) -> list[dict]:
    """The test of AptAvatar: the pieces that FlashTalk had, once. Its licence is asked before anything else, so an unconfirmed one costs nothing; only the estimate comes without it."""
    from . import prompt14

    a, folder = prompt14.avatar()
    if only_cost:
        try:
            licence = store.licence_says(MODEL["apt"])
        except (store.Refused, *store.STOPPED) as e:
            licence = f"not confirmed: {e}"
        return [expected(try_pieces(a, folder, APT_TRY, "apt")) | {"licence": licence}]
    confirmed(MODEL["apt"])
    return on_card("apt_try", APT_TRY, lambda: try_pieces(a, folder, APT_TRY, "apt"), shown, "t")


def confirmed(id: str) -> str:
    """The licence of this model, read on its page now. Nothing is filled, practised or started without it."""
    try:
        return store.licence_says(id)
    except (store.Refused, *store.STOPPED) as e:
        raise cloud.Refused(str(e)) from None


def lesson_run(folder: Path) -> str:
    return LESSON + newest_lesson(folder).name.rpartition("-")[2]


def has_come(run: str, piece: dict) -> bool:
    """This film is on this PC already, whole and real. The program on the card does not make it again."""
    file = cloud.folder() / "runs" / run / "came/done" / piece["id"] / "result.json"
    said = json.loads(file.read_text("utf-8")) if file.is_file() else {"problem": "it has not come"}
    return not said.get("problem") and not said.get("practice")


def lesson_pieces(a, folder: Path, seeds: Iterable[int] = SEEDS, root: Path | None = None, only: Iterable[str] = ()) -> list[dict]:
    """Every film of the newest lesson: its sentences to the class, the ready answers, and how he waits and listens. What has come of an earlier order stays in the list."""
    from ..contract import Lesson
    from ..steps import speaking_lesson as films

    at, run = newest_lesson(folder), lesson_run(folder)
    root = root or cloud.folder() / "runs" / run / "jobs"
    told = Lesson.model_validate_json((at / "lesson.json").read_bytes())
    if missing := [s for s in told.sounds() if "question" not in s and not (at / s).is_file()]:
        raise cloud.Refused(f"The lesson has no sound {missing[0]}.")
    before = json.loads((root / "pieces.json").read_text("utf-8")) if (root / "pieces.json").is_file() else []
    near = set(json.loads((folder / NEAR).read_text("utf-8"))) if (folder / NEAR).is_file() else set()
    if unknown := near - {s.id for s in told.steps if films.to_the_class(s)}:
        raise cloud.Refused(f"{NEAR} names {', '.join(sorted(unknown))}: the lesson has no such sentence to the class.")
    made = films.pieces(root, told, at, begins_with(a, folder), seeds, near)
    if only:  # these films, in this order; what has come stays in the list, because it is the list of the lesson too
        if unknown := set(only) - {p["film"] for p in made}:
            raise cloud.Refused(f"The lesson has no film {', '.join(sorted(unknown))}. It has: {', '.join(dict.fromkeys(p['film'] for p in made))}")
        made = sorted((p for p in made if p["film"] in only), key=lambda p: list(only).index(p["film"])) + [p for p in made if p["film"] not in only and has_come(run, p)]
    made += [p for p in before if p["id"] not in {m["id"] for m in made} and has_come(run, p)]
    (root / "pieces.json").write_text(json.dumps(made, indent=1, ensure_ascii=False), "utf-8")
    return made


def step(shown: Callable[[str], None] = print, first_look: bool = False, seeds: Iterable[int] = SEEDS, only_cost: bool = False, only: Iterable[str] = ()) -> list[dict]:
    from . import prompt14

    a, folder = prompt14.avatar()
    if first_look:
        word, run, make = "speaking_try", TRY, lambda: try_pieces(a, folder)
        if only_cost:
            return [expected(make())]
    else:
        word, run, make = "speaking", lesson_run(folder), lambda: lesson_pieces(a, folder, seeds, only=only)
        if only_cost:
            with tempfile.TemporaryDirectory(prefix="speaking-") as room:
                return [expected([p for p in lesson_pieces(a, folder, seeds, Path(room), only) if not has_come(run, p)])]
    return on_card(word, run, make, shown)


def _runs(word: str) -> bool:
    return any(e.get("open") and e.get("word") == word for e in cloud.ledger()["steps"])


def films(words: list[str], shown: Callable[[str], None] = print) -> dict:
    """The films go into the lesson of the avatar, cut out on this PC: the ones that it has repaired (runs/<run>/repaired, steps/speaking_finish.py), else as they came. `words`: <film>=<seed>, <film>=good or
    <film>=again, and --cameras 1 or 2."""
    from ..steps import speaking_lesson
    from ..steps.speaking_finish import REPAIRED
    from . import prompt14

    _, folder = prompt14.avatar()
    run = cloud.folder() / "runs" / lesson_run(folder)
    if not (run / "jobs/pieces.json").is_file():
        raise cloud.Refused("The films of the lesson have not been made yet: python -m trainer gpu step speaking")
    chosen, said, cameras, words = {}, {}, None, list(words)
    at_once, words = 1 + ("--two" in words), [w for w in words if w != "--two"]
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
        made = speaking_lesson.take_in(at, run / "jobs", [run / REPAIRED, run / "came/done"], chosen, said, shown, cameras, at_once)
    except ValueError as e:
        raise cloud.Refused(str(e)) from None
    return {"lesson": at.name, "cameras": made["cameras"], "films": {e["id"]: {k: e[k] for k in ("cameras", "seed", "seconds", "word", "practice", "blinks")} for e in made["films"]}}


def practise(shown: Callable[[str], None] = print) -> dict:
    """The way of the lesson's films in the container without a card. It finds what a rented card would find first: a missing package, a missing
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


def practise_apt(shown: Callable[[str], None] = print) -> dict:
    from . import prompt14

    confirmed(MODEL["apt"])
    a, folder = prompt14.avatar()
    made = try_pieces(a, folder, APT_PRACTICE, "apt")
    (cloud.folder() / "runs" / APT_PRACTICE / "jobs/pieces.json").write_text(json.dumps([p for p in made if p["id"].startswith("close")], indent=1, ensure_ascii=False), "utf-8")
    prompt14.upload_jobs(APT_PRACTICE, shown)
    return cloud.cpu_step("practice: the way of AptAvatar without a card (a tiny random network)", "apt_try", {"run": APT_PRACTICE, "deadline": 480}, shown)


# --- in the container ---
def on_the_card(root: Path, left: float, programs: list, commit: Callable[[], None], say: Callable[[str], None]) -> dict:
    """Runs steps/speaking_program.py in the Python of the live face. Every line of it goes into the log, every finished piece into the Volume at once."""
    began, said, whole = time.monotonic(), {"pieces": {}}, False
    jobs = root / "jobs/pieces.json"
    network = next((p.get("network", "talk") for p in json.loads(jobs.read_text("utf-8"))), "talk") if jobs.is_file() else "talk"  # one for the whole run
    model = MODEL[network]
    if missing := [id for id in (model, "speaking-ear") if not store.there(id)]:
        said["problem"] = f"Not in the Volume, or not whole: {', '.join(missing)}. python -m trainer gpu fill {model}"
    elif not jobs.is_file():
        said["problem"] = "The pieces are not in the Volume: jobs/pieces.json is missing"
    else:
        with open(root / "program.log", "ab") as log:
            # -P: the folder of the program is not a place for packages (it has a voice.py and others)
            running = subprocess.Popen([str(store.python("face")), "-P", str(Path(program.__file__).resolve()), str(store.folder(model)), str(store.folder("speaking-ear")),
                                        str(root), str(max(1.0, left - LAST)), network], stdout=subprocess.PIPE, stderr=log, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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
