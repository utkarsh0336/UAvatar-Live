"""The step "late" of prompt 14: his finished speaking films go once more through the whole Wan 2.2 (steps/late_program.py), which draws teeth, fingers, eyelids, hair and cloth again.
The movement, the lips and the timing stay those of the film. The films are in the Volume already, in the run that filmed them; only small lists and start pictures go up.

    python -m trainer gpu practise late                          the same way in the container without a GPU, with a tiny random network (no film)
    python -m trainer gpu step late --try --from speaking-try-2  the first look: one film with a seam at three strengths, the near camera at two
    python -m trainer gpu step late --from speaking-lesson-01 [--films s01-close,s02-s03-board] [--sigma 0.55] [--steps 6] [--high 960] [--near 832] [--repaired] [--cost]
                                                                 every film that the lesson plays, from its beginning; the wall cuts the end. --cost: only what it is likely to cost
                                                                 --repaired: films that this PC has repaired, <private>/rented/modal/runs/<run>/repaired/<film>/raw.mkv, go up and are
                                                                 taken instead of those in the Volume; a film without one there is taken from the Volume as before
    python -m trainer gpu fetch late-speaking-try-2              everything onto this PC
    python -m trainer gpu late sheet late-speaking-try-2         before and after beside each other, for the eye: pictures, films with his voice, numbers
    python -m trainer gpu films --late                           after the fetch: the finished films take the place of the others in the lesson; the others stay where they are

It is booked in step d with two words of its own, each with its wall in the private walls file (steps.d_late_try, steps.d_late). It is not one of d's two rounds of new clips.
The first half runs on this PC and costs nothing, `on_the_card` in the container (modal_app.late)."""
from __future__ import annotations

import functools
import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..checks.clips import GREEN
from ..steps import late_program as program
from ..video import cv2
from . import cloud, speaking

RUN, PRACTICE, ORDERS = "late-", "practice-late", "late.json"  # late-<the run that filmed>
MOUTHS = "mouths.json"
SIGMA, STEPS = 0.55, 6  # chosen by eye from the first look: at 0.40 greenish teeth stayed that are nearly gone at 0.55
HIGH, NEAR = 960, 832  # the longer edge at which he is made: from camera 1, where his face is small, and from the near camera
SEED = 21
LOOK = "speaking-try-2"  # the run of the first look
START = "speaking/start.png"  # in the folder of the avatar: the calm start picture of his films, larger than the films. The films before it began with his pose
WITH_STYLUS = "speaking-try"  # the only run in which he holds one
LOAD = 75.0  # seconds until half the model and the reader of the words stand on the card: both halves and the reader took about 100 in step b
AROUND = 90.0  # seconds that Modal counts before and after the work, as in speaking.py
A_FILM = 4.0  # seconds beside the network and the picture packer: reading, writing, into the Volume
KEEP = ("sigma", "steps", "high", "sentence", "first", "many", "seed", "guide", "source")  # a film with the same of all these is not made again

TALKS = "A {person}, a teacher, talks to the class and looks into the camera with a calm and friendly face. "
QUIET = "A {person}, a teacher, stands before the class, listens calmly, breathes and blinks now and then, the lips stay closed. "
REAL = ("Filmed with a real camera, sharp, in even light: natural skin with fine pores, single hairs, clear eyes and eyelids, natural white teeth behind the lips, "
        "cloth with its weave and its folds. ")
HANDS = "The hands move calmly, with five clear separate fingers each. "
STYLUS = "The right hand holds one thin white stylus. "
STILL = "Only the {person} moves, the background stays still."


# --- on this PC ---
def sentence(piece: dict, person: str, stylus: bool = False) -> str:
    """What the model reads: what is seen and how real footage looks. Never a movement that is not in the film."""
    quiet = "lips stay closed" in piece["sentence"]
    near = "whole" not in piece  # the near camera shows his head and chest, no hands
    return ((QUIET if quiet else TALKS) + REAL + ("" if near else HANDS + (STYLUS if stylus else "")) + STILL).format(person=person)


def came(run: str) -> Path:
    return cloud.folder() / "runs" / run / "came/done"


def source(run: str) -> list[dict]:
    """The pieces of the run that filmed, each with what the card said about it. Only whole, real films that are on this PC: so they were looked at, and they are in the Volume too."""
    file = cloud.folder() / "runs" / run / "jobs/pieces.json"
    if not file.is_file():
        raise cloud.Refused(f"There is no run {run} with speaking films on this PC.")
    out = []
    for piece in json.loads(file.read_text("utf-8")):
        if speaking.has_come(run, piece) and (came(run) / piece["id"] / "raw.mkv").is_file():
            result = json.loads((came(run) / piece["id"] / "result.json").read_text("utf-8"))
            if result.get("pictures", 0) and not result.get("word"):
                out.append(piece | {"pictures": result["pictures"]})
    if not out:
        raise cloud.Refused(f"No film of {run} is on this PC: python -m trainer gpu fetch {run}")
    return out


def of_the_lesson(pieces: list[dict], lesson: dict) -> list[dict]:
    """The films that the lesson really plays (speaking.json), one seed of each, in the order in which they were filmed: his sentences from the beginning, then how he listens and
    waits, then the answers. A film with the word "again" is left out. Without speaking.json: the first seed of each film."""
    plays = {f["id"]: f for f in lesson.get("films", [])}
    cameras, seen, out = lesson.get("cameras", 2), set(), []
    for piece in pieces:
        film = piece.get("film")
        if not film:
            out.append(piece)
            continue
        entry = plays.get(film, {})
        if film in seen or cameras not in piece.get("cameras", [cameras]) or entry.get("word") == "again" or entry.get("seed", piece["seed"]) != piece["seed"]:
            continue
        seen.add(film)
        out.append(piece)
    return out


def raw_size(piece: dict) -> tuple[int, int]:
    return (piece["whole"]["side"],) * 2 if piece.get("whole") else tuple(piece["size"])


def start_picture(piece: dict, run: str, begins: Iterable[Path], size: tuple[int, int]) -> Image.Image:
    """The clean start picture, as large as the model works, the whole picture. The film was made from a small copy of it; the first of `begins` that gives the same picture is taken
    instead: the model gives all pictures the sharpness of the first one. For the near camera the copy is as large as the original already."""
    with Image.open(cloud.folder() / "runs" / run / "jobs" / piece["picture"]) as p:
        small = p.convert("RGB")
    whole, wall = piece.get("whole"), Image.new("RGB", raw_size(piece), GREEN)
    wall.paste(small, tuple(whole["window"][:2]) if whole else (0, 0))
    for file in begins if whole else ():
        if file.is_file():
            with Image.open(file) as p:
                cut = p.convert("RGBA").resize(size, Image.LANCZOS)
            back = Image.new("RGBA", size, (*GREEN, 255))
            back.alpha_composite(cut)
            large = back.convert("RGB")
            if np.abs(np.asarray(large.resize(wall.size, Image.BOX), np.float32) - np.asarray(wall, np.float32)).mean() < 3:
                return large
    return wall.resize(size, Image.LANCZOS)


def repaired(run: str, pieces: list[dict]) -> list[dict]:
    """The films that this PC has repaired take the place of those of the card. Each must have the pictures of the film it was made from, one for one: his voice belongs to them."""
    folder, out = cloud.folder() / "runs" / run / "repaired", []
    for piece in pieces:
        file = folder / piece["id"] / "raw.mkv"
        if file.is_file():
            look = cv2.VideoCapture(str(file))
            size = int(look.get(cv2.CAP_PROP_FRAME_WIDTH)), int(look.get(cv2.CAP_PROP_FRAME_HEIGHT))
            look.release()
            many = sum(1 for _ in program.pictures_of(imageio_ffmpeg.get_ffmpeg_exe(), file, (16, 16))) if size == raw_size(piece) else 0
            if many != piece["pictures"]:
                raise cloud.Refused(f"The repaired film {piece['id']} is not the same film: {size[0]} x {size[1]} with {many or 'not counted'} pictures, the film of the card has "
                                    f"{raw_size(piece)[0]} x {raw_size(piece)[1]} with {piece['pictures']}.")
            piece = piece | {"repaired": str(file), "source": "repaired " + hashlib.sha256(file.read_bytes()).hexdigest()[:12]}
        out.append(piece)
    if not any("repaired" in p for p in out):
        raise cloud.Refused(f"None of these films lies repaired on this PC: {folder}{os.sep}<film>{os.sep}raw.mkv")
    return out


def worked_at(run: str, piece: dict, high: int) -> tuple[int, int]:
    """The size of the part that the model makes, from the film itself: what it costs goes with that."""
    film = Path(piece.get("repaired") or came(run) / piece["id"] / "raw.mkv")
    left, top, right, bottom = program.box(_around(film, tuple(edge // 4 for edge in raw_size(piece)), film.stat().st_mtime), program.larger(raw_size(piece), high))
    return right - left, bottom - top


@functools.lru_cache(maxsize=None)
def _around(film: Path, size: tuple[int, int], _: float) -> tuple[float, float, float, float]:
    return program.around(program.pictures_of(imageio_ffmpeg.get_ffmpeg_exe(), film, size))


def order(run: str, piece: dict, id: str, sigma: float, steps: int, high: int, many: int = 0, stylus: bool = False, person: str = "person") -> dict:
    many = min(many, piece["pictures"]) if many else piece["pictures"]
    film = f"{RUN}{run}/jobs/films/{piece['id']}.mkv" if piece.get("repaired") else f"{run}/done/{piece['id']}/raw.mkv"
    return {"id": id, "of": piece["id"], "film": film, "source": piece.get("source", "as the card made it"), "size": list(raw_size(piece)), "first": 0, "many": many, "sentence": sentence(piece, person, stylus),
            "sigma": sigma, "steps": steps, "seed": SEED, "high": high, "made": list(worked_at(run, piece, high))}


FIRST_LOOK = (("board-21", 0.40, 5, 960, 157), ("close-21", 0.40, 5, 832, 81), ("board-21", 0.55, 6, 960, 157), ("close-21", 0.55, 6, 832, 81), ("board-21", 0.25, 4, 960, 157))
PASSES = [["compiled", 672, 848, 81, 1]]  # last, if there is time: would the whole lesson be cheaper with it?


def first_look(run: str, person: str, mended: bool = False) -> list[dict]:
    """157 pictures from camera 1 are two whole chunks with a seam at 3.04 to 3.24 s, in the middle of the moments that are bad there; from the near camera the greeting."""
    pieces = {p["id"]: p for p in source(run)}
    if missing := {id for id, *_ in FIRST_LOOK} - set(pieces):
        raise cloud.Refused(f"The first look needs the films {', '.join(sorted(missing))} of {run}.")
    if mended:
        pieces = {p["id"]: p for p in repaired(run, [pieces[id] for id in dict.fromkeys(id for id, *_ in FIRST_LOOK)])}
    out = [order(run, pieces[id], f"{id}-s{round(100 * sigma)}", sigma, steps, high, many, person=person) for id, sigma, steps, high, many in FIRST_LOOK]
    return [*out, {"id": "passes", "passes": PASSES}]


def chosen(run: str, films: Iterable[str] | None, lesson: dict, sigma: float, steps: int, high: int, person: str, mended: bool = False, near: int = NEAR) -> list[dict]:
    pieces = source(run)
    if films:
        wanted = list(films)
        some = [next((p for p in pieces if w in (p["id"], p.get("film"))), None) for w in wanted]
        if missing := [w for w, p in zip(wanted, some) if p is None]:
            raise cloud.Refused(f"{run} has no finished film {', '.join(missing)} on this PC. It has: {', '.join(p['id'] for p in pieces)}")
    else:
        some = of_the_lesson(pieces, lesson)
    return [order(run, p, p["id"], sigma, steps, high if p.get("whole") else near, stylus=run == WITH_STYLUS, person=person) for p in (repaired(run, some) if mended else some)]


def write(run: str, to: str, orders: list[dict], begins: Iterable[Path] = ()) -> Path:
    """<private>/rented/modal/runs/<to>/jobs, all that goes up: the list, each start picture once, and the films that this PC has repaired."""
    root, pieces, made = cloud.folder() / "runs" / to / "jobs", {p["id"]: p for p in source(run)}, {}
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    for o in orders:
        if "passes" in o:
            continue
        piece = pieces[o["of"]]
        size = program.larger(raw_size(piece), o["high"])
        name = f"{Path(piece['picture']).stem}-{size[0]}x{size[1]}.png"
        if name not in made:
            made[name] = start_picture(piece, run, begins, size)
            made[name].save(root / name)
        o["start"] = name
        if o["source"].startswith("repaired"):
            (root / "films").mkdir(exist_ok=True)
            shutil.copyfile(cloud.folder() / "runs" / run / "repaired" / o["of"] / "raw.mkv", root / "films" / f"{o['of']}.mkv")
    (root / ORDERS).write_text(json.dumps(orders, indent=1, ensure_ascii=False), "utf-8")
    return root


def measured() -> tuple[float, float, bool]:
    """Seconds of a pass at the size of late_program.TOKENS, seconds of everything else for a million pixels of film, and whether films have come back to know it from."""
    network, rest = [], []
    for file in (cloud.folder() / "runs").glob(f"{RUN}*/came/done/*/result.json"):
        r = json.loads(file.read_text("utf-8"))
        if r.get("practice") or not r.get("passes") or not r.get("box"):
            continue
        wide, high = r["box"][2] - r["box"][0], r["box"][3] - r["box"][1]
        chunks = r["chunks"] if not r.get("word") else r["chunks"][:max(1, r["passes"] // max(1, r["steps"]))]
        weight = sum((program.places(wide, high, n) / program.TOKENS) ** program.STEEPER for n in chunks) * r["passes"] / len(chunks)
        network.append(r["spent"]["network"] / weight)
        rest.append((r["seconds"] - r["spent"]["network"]) / (sum(chunks) * wide * high / 1e6))
    middle = lambda x: sorted(x)[len(x) // 2]  # noqa: E731
    return (middle(network), middle(rest), True) if network else (program.A_PASS, program.PACKER, False)


def seconds(o: dict, speed: tuple[float, float, bool]) -> float:
    if "passes" in o:
        return sum(program.pass_seconds(*p[-4:-1], a_pass=speed[0]) * p[-1] * (8 if p[0] == "compiled" else 1) for p in o["passes"])
    return A_FILM + program.film_seconds(tuple(o["made"]), o["many"], o["steps"], o.get("guide", 1) > 1, speed[0], program.TOKENS, speed[1])


def expected(orders: list[dict]) -> dict:
    """What it is likely to take and to cost, said before anything begins; and until which film the wall reaches."""
    speed, hourly = measured(), cloud.per_hour(cloud.rates(), gpu=True)
    each = [seconds(o, speed) for o in orders]
    film = sum(o["many"] for o in orders if "many" in o) / program.RATE
    total = LOAD + sum(each)
    return {"films": sum("many" in o for o in orders), "of_them_repaired": sum(o.get("source", "").startswith("repaired") for o in orders), "seconds_of_film": round(film, 1), "seconds_on_the_card": round(total), "dollars": round((total + AROUND) / 3600 * hourly, 2),
            "dollars_for_a_second_of_film": round(sum(s for s, o in zip(each, orders) if "many" in o) / 3600 * hourly / max(film, 0.01), 4),
            "from": "measured on this card" if speed[2] else "an estimate from the clips of steps b and d; no late pass is measured yet"}


def table(run: str, orders: list[dict]) -> list[dict]:
    """What one second of film costs at each size and number of steps, for the films of these orders."""
    speed, hourly, out = measured(), cloud.per_hour(cloud.rates(), gpu=True), []
    pieces = {p["id"]: p for p in source(run)}  # where he stands is the same in a repaired film
    films = [o for o in orders if "many" in o]
    long = sum(o["many"] for o in films) / program.RATE
    for high in (960, 832, 768, 640):
        sizes = {o["id"]: list(worked_at(run, pieces[o["of"]], high)) for o in films}
        for steps in (3, 4, 5, 6):
            took = sum(seconds(o | {"made": sizes[o["id"]], "steps": steps}, speed) for o in films)
            out.append({"high": high, "steps": steps, "dollars_a_second": round(took / 3600 * hourly / long, 4), "all_of_it": round((took + LOAD + AROUND) / 3600 * hourly, 2)})
    return out


def reaches(orders: list[dict], dollars: float) -> dict:
    """How many of the films this wall is likely to pay, in their order."""
    hourly, speed = cloud.per_hour(cloud.rates(), gpu=True), measured()
    left, done = min(cloud.seconds_for(dollars, hourly), cloud.LONGEST * cloud.ESTIMATE["d"]) - 60 - LOAD, []
    for o in orders:
        if (s := seconds(o, speed)) > left:
            break
        left -= s
        done.append(o["id"])
    return {"films": len(done), "of": len(orders), "last": done[-1] if done else None}


def step(shown: Callable[[str], None] = print, first: bool = False, run: str = "", films: Iterable[str] | None = None, sigma: float = SIGMA, steps: int = STEPS, high: int = HIGH, near: int = NEAR,
         mended: bool = False, only_cost: bool = False) -> list[dict]:
    from . import prompt14

    program.sigmas(sigma, steps)  # a strength for which half the model is not enough is refused here, not on the card
    a, folder = prompt14.avatar()
    run = run or (LOOK if first else "")
    if not run:
        raise cloud.Refused("From which run are the films? --from speaking-lesson-01")
    word, to = "late_try" if first else "late", RUN + run
    make = (lambda: first_look(run, a.look, mended)) if first else (lambda: chosen(run, films, _lesson(folder), sigma, steps, high, a.look, mended, near))
    if only_cost:
        orders = make()
        return [expected(orders)] + ([] if first else [{"sizes": table(run, orders)}])
    most = speaking.left_of(word, cloud.ledger())
    if not speaking._runs(word):  # else its driver was lost: nothing is made or sent again, gpu_step follows it
        orders = [o for o in make() if not finished(to, o)]
        if not orders:
            raise cloud.Refused("All these films are on this PC already, made with the same settings.")
        root = write(run, to, orders, _begins(a, folder))
        up = [f for f in (root / "films").glob("*.mkv")]
        shown(json.dumps({"run": to, "expected": expected(orders), "wall": round(most, 2), "the_wall_reaches": reaches(orders, most),
                          "repaired_films_that_go_up": {"films": len(up), "megabytes": round(sum(f.stat().st_size for f in up) / 1e6)}}))
        prompt14.upload_jobs(to, shown)
    return [cloud.gpu_step("d", word, {"run": to}, shown, dollars=most)]


def _begins(a, folder: Path) -> tuple[Path, Path]:
    return folder / START, speaking.pose(a, folder)


def _lesson(folder: Path) -> dict:
    from ..names import SPEAKING

    file = speaking.newest_lesson(folder) / SPEAKING
    return json.loads(file.read_text("utf-8")) if file.is_file() else {}


def same(o: dict, result: dict) -> bool:
    """This very film was made already, whole and real."""
    if result.get("problem") or result.get("word") or result.get("practice"):
        return False
    return "passes" in o and bool(result.get("passes")) or "many" in o and all(result.get("order", {}).get(k) == o.get(k) for k in KEEP)


def finished(run: str, o: dict) -> bool:
    file = came(run) / o["id"] / "result.json"
    return file.is_file() and same(o, json.loads(file.read_text("utf-8")))


def practise(shown: Callable[[str], None] = print) -> dict:
    """The way in the container without a card: the real packages, folders and films, 13 pictures of each and a tiny random network."""
    from . import prompt14

    a, folder = prompt14.avatar()
    orders = [o | {"many": 13, "steps": 2} for o in first_look(LOOK, a.look) if o["id"] in ("board-21-s40", "close-21-s40")]
    write(LOOK, PRACTICE, [*orders, {"id": "passes", "passes": [[64, 64, 9, 2]]}], _begins(a, folder))
    prompt14.upload_jobs(PRACTICE, shown)
    return cloud.cpu_step("practice: the way of the late pass without a card (a tiny random network)", "late_try", {"run": PRACTICE, "deadline": 480}, shown)


def films(words: list[str], shown: Callable[[str], None] = print) -> dict:
    """After the fetch: `gpu films --late [...]`. Every film with a finished late pass takes the place of the one it was made from; the rest is the film that this PC has
    repaired (runs/<run>/repaired), else the one of the card. The lesson keeps its list.
    runs/late-<run>/mouths.json, {"<piece>": [[first, last], ...]}: in these pictures his mouth stays the one of the film before the late pass (steps/speaking_finish.py, `mouths`).
    The other words are those of `gpu films`: <film>=<seed>, <film>=good, <film>=again, --cameras 1 or 2."""
    from ..steps import speaking_lesson
    from ..steps.speaking_finish import REPAIRED, mouths
    from . import prompt14

    _, folder = prompt14.avatar()
    run = speaking.lesson_run(folder)
    root, late = cloud.folder() / "runs" / run, came(RUN + run)
    chosen_, said, cameras, words = {}, {}, None, list(words)
    at_once, words = 1 + ("--two" in words), [w for w in words if w != "--two"]
    if "--cameras" in words:
        at = words.index("--cameras")
        if words[at + 1:at + 2] not in (["1"], ["2"]):
            raise cloud.Refused("--cameras 1 or --cameras 2")
        cameras = int(words[at + 1])
        del words[at:at + 2]
    for w in words:
        film, _, what = w.partition("=")
        if what.isdigit():
            chosen_[film] = int(what)
        elif what in ("good", "again"):
            said[film] = what
        else:
            raise cloud.Refused(f"“{w}” is not understood: s17-close=12, s17-close=again, s17-close=good or --cameras 1")
    if not (root / "jobs/pieces.json").is_file():
        raise cloud.Refused(f"The films of the lesson have not been made yet: there is no run {run} on this PC.")
    pieces = json.loads((root / "jobs/pieces.json").read_text("utf-8"))
    file = cloud.folder() / "runs" / (RUN + run) / MOUTHS
    kept = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    both, before, taken = cloud.folder() / "runs" / (RUN + run) / "lesson", [root / REPAIRED, root / "came/done"], {}
    for piece in pieces:
        own, new, to = next((f / piece["id"] for f in before if (f / piece["id"] / "result.json").is_file()), None), late / piece["id"], both / piece["id"]
        file = new / "result.json"
        r = json.loads(file.read_text("utf-8")) if file.is_file() else {"problem": "not made"}
        if r.get("problem") or r.get("word") or r.get("practice") or r.get("pictures") != r.get("of") or not own:
            shutil.rmtree(to, ignore_errors=True)
            continue
        of = {"late": speaking_lesson.mark(new / "raw.mkv"), "mouths": kept.get(piece["id"], [])}
        there = json.loads((to / "result.json").read_text("utf-8")).get("made_of", {}) if (to / "result.json").is_file() and (to / "raw.mkv").is_file() else None
        if there != of and not (there == {} and not of["mouths"] and speaking_lesson.mark(to / "raw.mkv") == of["late"]):
            shutil.rmtree(to, ignore_errors=True)
            to.mkdir(parents=True)
            if of["mouths"]:
                shown(f"{piece['id']}: {mouths(new / 'raw.mkv', own / 'raw.mkv', of['mouths'], to / 'raw.mkv')} mouths stay as they were before the late pass")
            else:
                shutil.copy2(new / "raw.mkv", to / "raw.mkv")  # with its time: so the lesson sees that it is another film, and cuts it out again
            (to / "result.json").write_text(json.dumps(json.loads((own / "result.json").read_text("utf-8")) | {"made_of": of}), "utf-8")
        taken.setdefault(piece["film"], piece["seed"])
    if not taken:
        raise cloud.Refused(f"No finished late pass of {run} is on this PC: python -m trainer gpu fetch {RUN}{run}")
    try:
        made = speaking_lesson.take_in(speaking.newest_lesson(folder), root / "jobs", [both, *before], taken | chosen_, said, shown, cameras, at_once)
    except ValueError as e:
        raise cloud.Refused(str(e)) from None
    return {"with_the_late_pass": sorted(f for f, seed in taken.items() if chosen_.get(f, seed) == seed), "films": len(made["films"])}


# --- in the container ---
def on_the_card(root: Path, left: float, programs: list, commit: Callable[[], None], say: Callable[[str], None]) -> dict:
    """Gives steps/late_program.py one film after the other. Every finished film stands in the Volume before the next one begins; one that breaks does not stop the next."""
    from .. import store

    began = time.monotonic()
    end, said, practice = began + left, {"films": {}}, os.environ.get("TRAINER_CLIPS_STAND_IN") == "1"
    left_now = lambda: end - time.monotonic()  # noqa: E731
    if not store.there("clips-full"):
        said["problem"] = "Not in the Volume, or not whole: clips-full. python -m trainer gpu fill clips-full"
    elif not (root / "jobs" / ORDERS).is_file():
        said["problem"] = f"The list of the films is not in the Volume: jobs/{ORDERS} is missing"
    else:
        running, starts = None, 0
        with open(root / "program.log", "ab") as log:
            for o in json.loads((root / "jobs" / ORDERS).read_text("utf-8")):
                to = root / "done" / o["id"]
                if (to / "result.json").is_file() and same(o, json.loads((to / "result.json").read_text("utf-8"))):
                    continue
                to.mkdir(parents=True, exist_ok=True)
                if left_now() > 20 and (running is None or running.poll() is not None) and starts < 3:  # a film that ends the whole program costs one more loading, twice at most
                    starts += 1
                    running = subprocess.Popen([str(store.python("clips")), str(Path(program.__file__).resolve()), str(store.folder("clips-full")), imageio_ffmpeg.get_ffmpeg_exe()],
                                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    programs.append(running)
                    line = running.stdout.readline()
                    say(line.strip() or "the program did not begin")
                    said |= json.loads(line) if line.strip() else {}
                    commit()
                if left_now() <= 20:
                    out = {"word": "not begun", "problem": "The time of this run is over"}
                elif running is None or running.poll() is not None:
                    out = {"word": "broken", "problem": f"The program ended before this film. Its last words: {speaking.last_words(root / 'program.log')}"}
                else:
                    out = _ask(running, o, root, to, left_now() - 10)
                    if out is None:  # it is gone: ended by the wall, or it broke as a whole
                        try:
                            running.wait(timeout=10)  # its pipe closes a moment before it has ended: without this the next film goes to a program that is gone
                        except subprocess.TimeoutExpired:
                            running.kill()
                            running.wait()
                        out = {"word": "broken", "problem": "The time of this run was over" if left_now() <= 20 else
                               f"The program ended in this film. Its last words: {speaking.last_words(root / 'program.log')}"}
                part = to / "result.json.part"
                part.write_text(json.dumps({"id": o["id"], "practice": practice, "order": {k: o[k] for k in (*KEEP, "of") if k in o}} | out, indent=1, ensure_ascii=False), "utf-8")
                os.replace(part, to / "result.json")
                said["films"][o["id"]] = {k: out[k] for k in ("word", "problem", "pictures", "of", "seconds", "a_pass", "memory_gb", "passes") if out.get(k)}
                say(json.dumps({"film": o["id"]} | said["films"][o["id"]], ensure_ascii=False))
                commit()
            if running is not None and running.poll() is None:
                try:
                    running.stdin.close()
                    running.wait(timeout=20)
                except (OSError, subprocess.TimeoutExpired):
                    running.kill()
                    running.wait()
            for one in programs:
                one.stdout.close()
        if starts and "ready" not in said:
            said["problem"] = f"The model did not load. Its last words: {speaking.last_words(root / 'program.log')}"
    said |= {"seconds": round(time.monotonic() - began, 1), "practice": practice, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if said.get("problem"):
        say(said["problem"])
    (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")
    commit()
    return said


def _ask(running: subprocess.Popen, o: dict, root: Path, to: Path, left: float) -> dict | None:
    """One line in, one out. The names of the files become places in the Volume here. None: the program is gone."""
    line = {"passes": o["passes"], "left": left} if "passes" in o else \
        {k: o[k] for k in (*KEEP, "size") if k in o} | {"film": str(root.parent / o["film"]), "start": str(root / "jobs" / o["start"]) if o.get("start") else "", "to": str(to), "left": left}
    try:
        running.stdin.write(json.dumps(line, ensure_ascii=False) + "\n")
        running.stdin.flush()
        answer = running.stdout.readline()
    except OSError:
        return None
    return json.loads(answer) if answer.strip() else None
