"""Prompt 14 on Modal: the steps a to f of part 4 of the owner's orders. The lead session starts every GPU step by hand; nothing here starts one by itself.
They were made for the first test with one teacher. Every kind of work for every teacher goes through the button (modal_place.py); here `--avatar <id>` says for whom.

    a  one very short run of each kind: the clip back_2 (9 pictures: the picture model, the whole Wan 2.2, the finishing), then ONE live container:
       the face for half a minute, two answers, a one-sentence film, one call through the live bridge
    b  all twelve clips of the first test, with the whole Wan 2.2 model, 20 steps with guidance, in one run (the middles first, Wan loaded once)
    c  ONE run: the live face for ten minutes in his own voice over the chosen clips, the first word of ten answers, the same face, the film,
       and the recording of HIS TALK (two minutes, two questions, one interruption)
    d  new tries for the clips that the judges sent back, with a better sentence or pose, at most two rounds; then the film again if one of them is in it
    e  "Talk with Eitan": the live lesson on the card for the owner, at most 20 minutes
    f  100 steps of the voice add-on, only if its wall is left; the look add-on has no trainer yet

The dollar walls of the steps and of the month are the owner's budget: only in <private>/rented/modal/walls.json (cloud.walls), never in git.
The twelve new clips do not go into the avatar by themselves: they wait in <private>/rented/modal/runs/<run>/, beside the old ones, until the owner chooses
(python -m trainer gpu choose up_2=<run>,down_2=old,...). The name of a run holds its day, for example b-twelve-20270104 (cloud.run_name).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from ..contract import Avatar, Job
from ..jobs import plan
from ..lists import load
from ..settings import REPO, data, no_window
from . import card, cloud

FILL = ["clips-full", "pictures", "cutout", "between", "tip", "live-face", "live-face-ear", "voice", "small", "speech", "answers"]
SHORT = "back_2"  # step a: a clip that needs a picture of its middle, so that the picture model runs once too
UPLOADED = ("avatar.json", "kit.json", "poses", "clips", "cutouts", "lesson", "voices", "photos")  # what the run needs of an avatar
FACES = ("head_front.png", "board_closeup.png")  # the photos that the service and the face may fall back on; the others stay on this PC
SAMPLE = ("practice", "classroom")  # into /work/data, and from there into the data folder of the container  # the shortest of the twelve: 17 pictures


FIRST = "eitan"  # for whom the steps were made. `--avatar <id>` of `python -m trainer gpu` (TRAINER_WHO, cloud.who) says another one


def avatar(name: str = "") -> tuple[Avatar, Path]:
    name = name or cloud.who()
    folder = data() / "avatars" / name
    if not (folder / "avatar.json").is_file():
        raise cloud.Refused(f"There is no avatar “{name}” on this PC. Here are: {', '.join(sorted(f.parent.name for f in folder.parent.glob('*/avatar.json'))) or 'none'}.")
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    if a.person == "real" and not (a.consent and a.consent.rented):
        raise cloud.Refused(f"{a.name} is a real person, and the consent form does not allow rented machines: nothing of them leaves this PC.")
    return a, folder


def named(base: str, step: str, word: str = "jobs", clips: list[str] | None = None) -> str:
    """The name of a run: what it is, for whom (if not for the first), and its day."""
    return cloud.run_name(base if cloud.who() == FIRST else f"{base}-{cloud.who()}", step, word, clips)


def twelve() -> list[str]:
    """The movements of the first test, every turn before the one that plays it backwards."""
    ids = list(load("movements")["first_test"])
    backwards = {m["id"]: m["backwards"] for m in load("movements")["movements"] if m.get("backwards")}
    for later, first in backwards.items():
        if later in ids and first in ids and ids.index(later) < ids.index(first):
            ids.remove(later)
            ids.insert(ids.index(first) + 1, later)
    return ids


CHANGEABLE = ("both_ways", "back_text", "half_way")  # settings that a --changes file may set for a clip: the way back made too, instead of the way there backwards; half_way false: a turn in one piece


KEEP = (" Calm friendly face, the lips are closed. Keep the face, the hair, the beard, the clothes, the feet and the place and the size of the {person} exactly as in the first"
        " picture. The background stays one single completely flat green colour without any shadow. Photo of a real camera, sharp, natural skin with fine pores.")
MIDDLES = {  # d: the picture of the middle of a clip, the photos of the avatar that help the picture model, and (third) the clip's own pictures that help
    "talk_open": ("The {person} of the first picture opens both hands in front of the body at the height of the waist, palms up, the five fingers of each hand apart and clearly"
                  " visible; the right hand still holds the one thin white stylus between the thumb and the fingers." + KEEP, ("board_explaining",)),
    "ask_1": ("The {person} of the first picture moves the left hand a little out to the side at the height of the waist, open, palm up, as if inviting somebody to answer, the five"
              " fingers apart and clear, the elbow close to the body, the eyebrows a little raised. The right hand with the one thin white stylus stays as it is." + KEEP, ("board_explaining",)),
    "listen_3": ("The {person} of the first picture listens: the head is tilted a little and lowered in a nod, the shoulders are a little lower. The hands stay exactly as they are,"
                 " with the one thin white stylus." + KEEP, ("head_listening", "board_listening")),
    # the clips that go from one pose to another: the place on the way (first -> middle -> last); the clip's own pictures that help stand third
    "to_board_1": ("The {person} of the first picture stands half turned to the board on the right: both hands are visible; the right hand holds the one whole thin white stylus"
                   " at the chest with five clear fingers around it; the left hand hangs down open and clear." + KEEP, (), ("half", "writing", "last")),
    "up_2": ("The {person} of the first picture holds the right hand with the one thin white stylus half way between the chest and the writing height; the knuckles, the five"
             " fingers and the whole stylus are clear, the sleeve has its folds." + KEEP, (), ("last",)),
    "point_2": ("The {person} of the first picture points with the stretched left arm to the right side of the picture at the height of the chin: the index finger is stretched,"
                " the cuff and the four closed fingers are clear; the right hand with the one thin white stylus rests at the belly. The shirt has no breast pocket, as in the"
                " first picture." + KEEP, ("board_pointing",), ("looking",)),
    "back_2": ("The {person} of the first picture writes at the board and looks back a quarter over the right shoulder into the camera: his own face with a clear nose; the tip"
               " of the one thin white stylus stays at the board; the left hand is out of sight." + KEEP, ("board_looking_back",), ("looking", "half")),
    "step_aside": ("The {person} of the first picture lowers both hands: they are parted and sinking to the sides, the right hand holds the one thin white stylus, the weight"
                   " is on one leg." + KEEP, (), ("last",)),
}
SEEDS = (1, 2, 3, 4, 5, 6)


def middle_jobs(a: Avatar, folder: Path, ids: list[str], run: str = "d-pictures") -> Path:
    """d --pictures: for each clip one job that makes a picture of its middle with each seed, from the pose in which it begins and ends; nothing is refused, all are kept."""
    if strange := [i for i in ids if i not in MIDDLES]:
        raise cloud.Refused(f"No picture of the middle is planned for {', '.join(strange)}: only for {', '.join(MIDDLES)}.")
    rows = {r.id: (inputs, settings) for step, kind, r, needs, inputs, settings in plan._training(a, "modal") if kind == "clip.make" and step == "movements"}
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    for n, id in enumerate(ids, 1):
        inputs, settings = rows[id]
        text, photos, own = (*MIDDLES[id], ())[:3]
        files = {"first": folder / inputs["first"], "front": folder / inputs["front"]} | {p: folder / "photos" / f"{p}.png" for p in photos} \
            | {k: folder / inputs[k] for k in own if inputs.get(k)}
        files = {k: v for k, v in files.items() if v.is_file()}
        if not {"first", "front"} <= set(files):
            raise cloud.Refused(f"The pose or the front photo of {id} is missing.")
        to = root / f"{n:02d}-{id}"
        (to / "in").mkdir(parents=True)
        for name, file in files.items():
            shutil.copyfile(file, to / "in" / f"{name}{file.suffix}")
        job = Job(id=f"{a.id}.middles.{id}.{run}", avatar=a.id, place="modal", kind="pose.make", step="movements", item=id, name=f"The middle of {id}", attempt=1, needs=[],
                  inputs={name: f"{name}{file.suffix}" for name, file in files.items()},
                  settings={"candidates": True, "text": text, "photos": [p for p in (*photos, *own) if p in files], "seeds": list(SEEDS), "person": settings.get("person", "person")},
                  memory_gb=24, minutes=round(len(SEEDS) * 20 / 60, 2))
        (to / "job.json").write_text(job.model_dump_json(indent=1), "utf-8")
    return root


def with_middle(wanted: dict, settings: dict, into: Path, same: bool = True) -> dict:
    """A middle chosen by the owner (--changes "middle": file): it goes into the job as middle.png. `same`: the clip begins and ends in one pose, so it makes its way there
    and its way back through it; otherwise it is the place on the way, first -> middle -> last (one middle of to_board_1 serves to_class_1, one of up_2 serves down_2)."""
    if not wanted.get("middle"):
        return {}
    source = Path(wanted["middle"])
    if not source.is_file():
        raise cloud.Refused(f"The picture of the middle is not there: {source}")
    shutil.copyfile(source, into / "middle.png")
    settings |= {"there_and_back": True, "both_ways": True} if same else {"through_middle": True}
    return {"middle": "middle.png"}


def changed(settings: dict, wanted: dict) -> dict:
    """The settings of a clip with what a --changes file wants: a sentence (ended as the plan ends every sentence), a seed, and only the settings of CHANGEABLE."""
    rest, settings = load("movements")["add_to_every_text"], dict(settings)  # camera, wall, light, closed mouth, the last picture
    ended = lambda text: text if rest in text else f"{text.rstrip()} {rest}"  # noqa: E731
    if wanted.get("text"):
        settings["text"] = ended(wanted["text"])
    settings["seed"] = int(wanted.get("seed", settings.get("seed", 1)))
    settings |= {k: v for k, v in wanted.get("settings", {}).items() if k in CHANGEABLE}
    if settings.get("back_text"):
        settings["back_text"] = ended(settings["back_text"])
    return settings


def clip_jobs(a: Avatar, folder: Path, ids: list[str], run: str, changes: dict | None = None, frames: int | None = None) -> Path:
    """The folders of the jobs, as trainer/service/runs.py makes them, in <private>/rented/modal/runs/<run>/jobs. `changes`: {clip: {"text": ..., "first": file, "last": file}}
    for a new try with a better sentence or pose picture."""
    rows = {r.id: (step, kind, r, needs, inputs, settings) for step, kind, r, needs, inputs, settings in plan._training(a, "modal") if kind == "clip.make" and step == "movements"}
    moves = {m["id"]: m for m in load("movements")["movements"]}
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    names = {id: f"{n:02d}-{id}" for n, id in enumerate(ids, 1)}
    for id in ids:
        step, kind, r, needs, inputs, settings = rows[id]
        inputs, settings, wanted = dict(inputs), dict(settings), (changes or {}).get(id, {})
        settings = changed(settings, wanted)
        if settings.get("half_way") is False:  # in one piece from the first to the last picture: no picture of him half turned is made, so nothing of it is sent
            inputs = {k: v for k, v in inputs.items() if k not in ("half", "writing", "turn")}
        if frames:  # step a: the same kind of clip, very short
            settings["frames"] = min(int(settings.get("frames", frames)), frames)
        later = {}
        if (first := moves[id].get("backwards")) in names and not wanted:  # the same turn as one in this run, backwards: no picture is made for it
            for name in ("half", "writing"):
                inputs.pop(name, None)
            settings.pop("half_way", None)
            inputs["turn"] = ""
            later["turn.mkv"] = f"{names[first]}/out/raw.mkv"
        job = Job(id=f"{a.id}.{step}.{id}.{run}", avatar=a.id, place="modal", kind=kind, step=step, item=id, name=r.name, attempt=r.tries + 1, needs=[], inputs={},
                  settings=settings, memory_gb=80, minutes=round(plan.seconds(kind, "modal") / 60, 2))
        to = root / names[id]
        (to / "in").mkdir(parents=True)
        for name, file in inputs.items():
            if name == "turn":
                job.inputs[name] = "turn.mkv"
                continue
            source = Path(wanted[name]) if name in ("first", "last") and wanted.get(name) else folder / file
            if not file and name not in wanted or not source.is_file():
                raise cloud.Refused(f"A file for the clip {id} is missing: {name}.")
            job.inputs[name] = f"{name}{source.suffix}"
            shutil.copyfile(source, to / "in" / job.inputs[name])
        if extra := with_middle(wanted, job.settings, to / "in", moves[id]["from"] == moves[id]["to"]):
            job.inputs |= extra
            for name in ("looking", "half", "writing", "turn"):  # the chosen picture is the middle: nothing else makes one
                job.inputs.pop(name, None)
        (to / "job.json").write_text(job.model_dump_json(indent=1), "utf-8")
        if later:
            (to / "needs.json").write_text(json.dumps(later), "utf-8")
    return root


def upload_jobs(run: str, shown: Callable[[str], None] = print) -> None:
    """With the print of each order beside it: so what was made from another order under the same name is made again and not taken (card.same_as_done)."""
    for job in (cloud.folder() / "runs" / run / "jobs").glob("*/job.json"):
        (job.parent / card.ORDER).write_text(card.print_of(job.parent), "utf-8", newline="")
    said = cloud.run_app("upload", {"from": str(cloud.folder() / "runs" / run / "jobs"), "to": f"runs/{run}/jobs"}, 1800, shown)
    if "problem" in said:
        raise cloud.Refused(said["problem"])


def upload_avatar(folder: Path, shown: Callable[[str], None] = print) -> None:
    """Only what the live lesson needs: the poses, the clips, the cut-outs, the lesson and the voices; of the photos only the two faces it may fall back on.
    Into /work/avatars/<id>."""
    def needed(where: str, names: list[str]) -> set[str]:
        out = {n for n in names if n in ("events.jsonl", "raw.mkv") or n.endswith((".part", ".mkv"))}
        if Path(where) == Path(folder):
            out |= {n for n in names if n not in UPLOADED}
        if Path(where).name == "photos":
            out |= {n for n in names if n not in FACES}
        return out

    with tempfile.TemporaryDirectory(prefix="trainer-modal-") as room:
        copy = Path(room) / folder.name
        shutil.copytree(folder, copy, ignore=needed)
        said = cloud.run_app("upload", {"from": str(copy), "to": f"avatars/{folder.name}"}, 1800, shown)
        if "problem" in said:
            raise cloud.Refused(said["problem"])
        for name in SAMPLE:  # the sample files of the kit that the service checks when it starts: no photo of a person
            if (data() / name).is_dir():
                said = cloud.run_app("upload", {"from": str(data() / name), "to": f"data/{name}"}, 600, shown)
    if "problem" in said:
        raise cloud.Refused(said["problem"])


def fetch(run: str, shown: Callable[[str], None] = print) -> dict:
    """Everything of the run into <private>/rented/modal/runs/<run>/, and whether every file opens. Never while a step runs: nobody looks at results then."""
    with cloud.one_at_a_time():
        if cloud.ours_run(cloud.proof(tries=1, volumes=False)):
            raise cloud.Refused("A step still runs at Modal: its results are fetched when it has ended.")
        to = cloud.folder() / "runs" / run / "came"
        said = cloud.run_app("download", {"from": f"runs/{run}", "to": str(to)}, 3600, shown)
    bad = [str(f.relative_to(to)) for f in to.rglob("*") if f.is_file() and not opens(f)]
    return {"folder": str(to), "files": said.get("files", 0), "do_not_open": bad}


def opens(file: Path) -> bool:
    """A film is decoded to the end, a picture is read, a JSON is parsed."""
    try:
        if file.suffix in (".mp4", ".mkv", ".wav"):
            import imageio_ffmpeg

            done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(file), "-f", "null", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  encoding="utf-8", errors="replace", timeout=600, creationflags=no_window())
            return done.returncode == 0 and not done.stderr.strip()
        if file.suffix in (".png", ".jpg", ".webp"):
            from PIL import Image

            with Image.open(file) as picture:
                picture.load()
            return True
        if file.suffix == ".json":
            json.loads(file.read_text("utf-8"))
        return True
    except Exception:  # noqa: BLE001 - it does not open, that is the answer
        return False


# --- the steps ---
def fill(ids: list[str] | None = None, shown: Callable[[str], None] = print) -> dict:
    """The models into the Volume, by a function without a GPU. The licence of the model that is to be tested is asked here already: a container that only refuses costs cents too."""
    from . import speaking, trials

    if speaking.MODEL["apt"] in (ids or FILL):
        speaking.confirmed(speaking.MODEL["apt"])
    for id in ids or FILL:  # the same for an ear that nobody said yes to
        if id.startswith("ear-") and (why := trials.ear_missing(id.removeprefix("ear-"))):
            raise cloud.Refused(why)
    return cloud.cpu_step("fill " + ", ".join(ids or FILL), "fill", {"ids": ids or FILL}, shown)


def practise(shown: Callable[[str], None] = print, parts: tuple[str, ...] = ("clips", "measure", "live")) -> list[dict]:
    """The way of every step without a GPU, with the stand-ins: a clip from a tiny random model, the drawn face, the live bridge. Nothing of it is a result."""
    a, folder = avatar()
    done = []
    if "clips" in parts:
        clip_jobs(a, folder, ["up_2", "down_2"], "practice-clips")  # the turns need the picture model, too large for a processor
        upload_jobs("practice-clips", shown)
        done.append(cloud.cpu_step("practice: two clips with the stand-in", "jobs", {"run": "practice-clips"}, shown))
    if "measure" in parts or "live" in parts:
        upload_avatar(folder, shown)
    if "measure" in parts:
        done.append(cloud.cpu_step("practice: the way of c without a card (the drawn face, the recorder with text only)", "measure",
                                   {"run": "practice-measure", "minutes": 0.5, "record": True}, shown))
    if "live" in parts:
        done.append(practise_live(shown))
    return done


def practise_live(shown: Callable[[str], None] = print, minutes: float = 4) -> dict:
    """The live bridge without a GPU: the service in the container answers through the tunnel on this PC."""
    ports = {"service": free_port(), "face": free_port()}
    checked: dict = {}

    def looked(line: str) -> None:
        shown(line)
        if '"live": "open"' in line:  # asked beside, so that the lines of the tunnel go on being read
            threading.Thread(target=lambda: checked.update(service=_ask_through(ports["service"], minutes * 60 - 30)), daemon=True).start()

    entry = cloud.cpu_step("practice: the live bridge and the tunnel", "live", {"run": "practice-live", "ports": ports, "deadline": minutes * 60}, looked)
    entry["through_the_tunnel"] = checked.get("service", "not reached")
    return entry


def _ask_through(port: int, seconds: float) -> str:
    """The first page of the service in the container, through the tunnel. Then the tunnel is closed."""
    import time
    import urllib.request

    said, end = "no answer", time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/avatars", timeout=20) as r:
                said = f"{r.status} {r.read(200).decode('utf-8', 'replace')}"
                break
        except OSError as e:
            said = type(e).__name__
            time.sleep(5)
    if (program := cloud.RUNNING.get("live")) and program.stdin:
        program.stdin.close()
    return said


def free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


A_CLIP = 0.5  # the share of the wall of a for the clip (about 340 s); the rest of the wall for the live container (about 420 s)
FILM_CLIPS = ("to_board_1", "write2_1")  # as in live_measure.py
LOOK_WAITS = ("The look add-on waits: no tool runs the job look.train (trainer/tools.py has no program for it; trainer/jobs/plan.py only plans it). "
              "It comes with prompt 15.")


def voice_jobs(a: Avatar, folder: Path, run: str) -> Path:
    """Step f: the training text in his chosen voice, then 100 steps of the voice add-on on it, in one run (the second job takes the reading of the first).
    They go to the function `voices` of modal_app.py: only its image has the Python of the voice."""
    rows = {kind: (step, kind, r, needs, inputs, settings) for step, kind, r, needs, inputs, settings in plan._training(a, "modal") if kind in ("voice.read", "voice.train")}
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    for n, kind in enumerate(("voice.read", "voice.train"), 1):
        step, kind, r, needs, inputs, settings = rows[kind]
        to = root / f"{n:02d}-{r.id}"
        (to / "in").mkdir(parents=True)
        job = Job(id=f"{a.id}.{step}.{r.id}.{run}", avatar=a.id, place="modal", kind=kind, step=step, item=r.id, name=r.name, attempt=r.tries + 1, needs=[], inputs={},
                  settings=dict(settings) | ({"exact": 100} if kind == "voice.train" else {}), memory_gb=80, minutes=round(plan.seconds(kind, "modal") / 60, 2))
        for name, file in inputs.items():
            if name == "sound":  # made by the first job of this run
                job.inputs[name] = "reading.zip"
                (to / "needs.json").write_text(json.dumps({"reading.zip": f"01-{rows['voice.read'][2].id}/out/reading.zip"}), "utf-8")
                continue
            if not file or not (folder / file).is_file():
                raise cloud.Refused(f"A file for {kind} is missing: {name}.")
            job.inputs[name] = f"{name}{Path(file).suffix}"
            shutil.copyfile(folder / file, to / "in" / job.inputs[name])
        (to / "job.json").write_text(job.model_dump_json(indent=1), "utf-8")
    return root


LOOKED_AT = ("movements", "expressions")  # a person looks at these first, and then `choose` takes them


def enter(raw: dict, folder: Path, name: str, item: str, where: str, done: Path, word: str = "", notes: str = "") -> str:
    """What one job of a run made becomes the next try of this part of the avatar, and is used from now on. The tries before it stay. `raw`: avatar.json; it is not written here."""
    result = json.loads((done / "result.json").read_text("utf-8")) if (done / "result.json").is_file() else {}
    row = next(r for r in raw[name] if r["id"] == item)
    number = 1 + max([int(row.get("tries") or 0), *(int(t.name.removeprefix("try-")) for t in (folder / where).glob("try-*") if t.name.removeprefix("try-").isdigit())])
    to = folder / where / f"try-{number:02d}"
    part = to.with_name(to.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(done / "out", part, ignore=shutil.ignore_patterns("raw.mkv", "*.part"))
    for paper in ("job.json", "result.json"):
        if (done / paper).is_file():
            shutil.copyfile(done / paper, part / paper)
    part.replace(to)
    files = dict(result.get("files") or {"clip": "clip.mp4", "preview": "clip.webp"})
    preview = files.pop("preview", "")
    row.update(file=f"{where}/{to.name}/{next(iter(files.values()))}", state="done", practice=bool(result.get("practice")), tries=number, refused=0, word=word, again=notes, problem="",
               checks=result.get("checks", []), at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    if preview and (to / preview).is_file():
        row["preview"] = f"{where}/{to.name}/{preview}"
    return to.name


def home(run: str, shown: Callable[[str], None] = print) -> dict:
    """The run onto this PC, and everything of it that nobody has to look at first into the avatar: the voice add-on and its reading, voices, pictures, poses. A job that broke
    off, whose checks say no, whose files do not open, or that is in the avatar already is named and not taken."""
    from ..checks import problem
    from ..contract import JobResult

    a, folder = avatar()
    came = fetch(run, shown)
    raw, said = json.loads((folder / "avatar.json").read_text("utf-8")), {}
    for done in sorted((Path(came["folder"]) / "done").glob("*")):
        if not (done / "job.json").is_file() or ".before-" in done.name:
            continue
        job = Job.model_validate_json((done / "job.json").read_bytes())
        name, where = plan.home(job)
        item = f"{name}/{job.item}"
        result = JobResult.model_validate_json((done / "result.json").read_bytes()) if (done / "result.json").is_file() else None
        before = next((r for r in raw.get(name, []) if r["id"] == job.item), None)
        if job.avatar != a.id:
            said[item] = f"not taken: it is of {job.avatar}"
        elif name in LOOKED_AT:
            said[item] = f"to be looked at, then: python -m trainer gpu choose {job.item}={run}"
        elif not result or result.error or not result.files:
            said[item] = f"not taken: {result.error if result and result.error else 'it was not finished'}"
        elif wrong := problem(result.checks):
            said[item] = f"not taken: {wrong}"
        elif bad := [f for f in came["do_not_open"] if f.replace("\\", "/").startswith(f"done/{done.name}/")]:
            said[item] = f"not taken: {bad[0]} does not open. Fetch it again"
        elif before is None:
            said[item] = "not taken: the avatar has no such part"
        elif before.get("file") and (folder / before["file"]).parent.joinpath("job.json").is_file() \
                and json.loads((folder / before["file"]).parent.joinpath("job.json").read_text("utf-8")).get("id") == job.id:
            said[item] = f"there already, as {Path(before['file']).parent.name}"
        else:
            said[item] = "taken as " + enter(raw, folder, name, job.item, where, done)
    from ..files import write
    write(folder / "avatar.json", raw)
    return {"folder": came["folder"], "files": came["files"], "do_not_open": came["do_not_open"], "avatar": said}


def choose(words: list[str]) -> dict:
    """After b (or d) is fetched and judged: clip=run takes the new try of that run into the avatar as its next try and uses it; clip=old keeps what it has.
    The old tries stay. Then c and e use what is chosen (it goes up with the avatar)."""
    a, folder = avatar()
    book, said = cloud.own(cloud.ledger()), {}
    runs = [str(s.get("run") or "b-twelve") for s in book["steps"] if s.get("step") == "b"] or ["b-twelve"]
    if not cloud.ran(book, "b", "jobs") or not any((cloud.folder() / "runs" / run / "came").is_dir() for run in runs) or "b" not in book.get("judged", {}):
        raise cloud.Refused(f"First b, its fetch and the judges: python -m trainer gpu fetch {runs[-1]}, then python -m trainer gpu judge b good|bad. "
                            "None of the clips of prompt 10 is final, so the old ones never stand in for b.")
    raw = json.loads((folder / "avatar.json").read_text("utf-8"))
    for word in ",".join(words).split(","):
        clip, _, run = word.partition("=")
        if not clip or not run:
            continue
        if run == "old":
            said[clip] = "old"
            continue
        done = next((d for d in (cloud.folder() / "runs" / run / "came" / "done").glob(f"*-{clip}") if (d / "out").is_dir()), None)
        if done is None or not (done / "out" / "clip.mp4").is_file():
            raise cloud.Refused(f"{run} has no finished {clip} on this PC: python -m trainer gpu fetch {run}")
        notes = (done / "out" / "notes.txt").read_text("utf-8").strip()[:300] if (done / "out" / "notes.txt").is_file() else ""  # a retouched clip says so
        name = part_of(raw, clip)
        said[clip] = f"{run} as {enter(raw, folder, name, clip, f'{FOLDERS[name]}/{clip}', done, 'good', notes)}"
    (folder / "avatar.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), "utf-8")
    if taken := [clip for clip, how in said.items() if how != "old"]:  # the word "good" through the service too: the part takes the clip out of its marked items,
        from ..contract import Look  # so a later "gpu again" of other clips does not put "again" back on it (talk_open, 27 December)

        service = _service()
        for clip in taken:
            service.look(a.id, Look(item=f"{part_of(raw, clip)}/{clip}", word="good"))
    cloud.keep_own(cloud.ledger(), chosen=said, chosen_from_b=True)  # c may begin: the choice was made from b's tries
    return said


FOLDERS = {"movements": "clips", "expressions": "expressions"}


def part_of(raw: dict, clip: str) -> str:
    """"movements" or "expressions": their names never meet."""
    for name in FOLDERS:
        if any(r["id"] == clip for r in raw.get(name, [])):
            return name
    raise cloud.Refused(f"The avatar has no clip {clip}.")


def _service():
    """The trainer's service with only its store: its word on one result works as from the page of module 1, but no run starts and nothing unfinished is thrown away."""
    from ..service.avatars import Service
    from ..service.store import Store

    service = Service.__new__(Service)
    service.store = Store()
    service.store.build()
    return service


def send_back(reasons: dict[str, str]) -> dict:
    """The owner's rule after the judges: what one of them recognises as made goes back, and what does not pass is not shown. Each clip gets "again" with the judges' reason
    through the trainer's own word on one result (Service.look, as the page of module 1 sends it): it waits for a new try and is no longer "good", so the school pages,
    the film and the lesson leave it out. Its file stays on the disk. Only the store of the service is used: no run starts, nothing unfinished is thrown away."""
    from ..contract import Look

    a, folder = avatar()
    raw = json.loads((folder / "avatar.json").read_text("utf-8"))
    service, said = _service(), {}
    for clip, why in reasons.items():
        try:
            service.look(a.id, Look(item=f"{part_of(raw, clip)}/{clip}", word="again", wrong=why.strip()[:300]))
            said[clip] = "again"
        except Exception as e:  # noqa: BLE001 - one that is refused is said, the others go on
            said[clip] = f"refused: {getattr(getattr(e, 'problem', None), 'say', '') or e}"
    return said


def step(name: str, shown: Callable[[str], None] = print, clips: list[str] | None = None, changes: dict | None = None, minutes: float = 10,
         command: list[str] | None = None, compiled: bool = False, clip_only: bool = False, pictures: list[str] | None = None,
         talk: bool = False) -> list[dict]:
    """One step of the lead session. Each piece runs in its wall and ends with everything stopped and the proof."""
    a, folder = avatar()
    if name == "a":  # each kind once and very short: the picture model (a middle), the whole video model, the finishing; then in ONE live container the face, two answers, a short film and the bridge
        run = named("a-clip", "a")
        clip_jobs(a, folder, [SHORT], run, frames=9)
        upload_jobs(run, shown)
        if clip_only:  # a again for its clip only, before b: what is left of a's wall (the order allows it only while b has not begun)
            return [cloud.gpu_step("a", "jobs", {"run": run}, shown)]
        upload_avatar(folder, shown)
        return [cloud.gpu_step("a", "jobs", {"run": run}, shown, dollars=A_CLIP * cloud.STEPS["a"]),
                live("a", None, shown, minutes=0, measure={"minutes": 0.5, "compiled": compiled})]
    if name == "b":
        run = named("b-twelve", "b")
        clip_jobs(a, folder, twelve(), run)
        upload_jobs(run, shown)
        return [cloud.gpu_step("b", "jobs", {"run": run}, shown)]
    if name == "c":  # ONE run: ten minutes of the face, the answers, the same face, the film, and the recording of HIS TALK
        if not (REPO / "trainer/live/students.py").is_file():
            raise cloud.Refused("Step c waits for the recorder of HIS TALK (trainer/live/students.py of M20): merge main into this copy first.")
        if why := cloud.in_order(cloud.ledger(), "c"):  # the face over the best clips: only after b, its fetch, the judges and the choice
            raise cloud.Refused(why)
        upload_avatar(folder, shown)
        return [cloud.gpu_step("c", "measure", {"run": named("c-live", "c", "measure"), "minutes": minutes, "record": True, "compiled": True}, shown)]
    if name == "d":
        book = cloud.ledger()
        if pictures:  # one short run of the picture model with its own wall inside d; not one of the two rounds
            if why := cloud.in_order(book, "d", "pictures"):
                raise cloud.Refused(why)
            most = cloud.walls()["STEPS"].get("d_pictures")
            if not most:
                raise cloud.Refused("The wall of d's pictures (steps.d_pictures) is not in the private walls file: nothing starts without it.")
            run = named("d-pictures", "d", "pictures", pictures)  # a new folder each time: the candidates chosen before stay where --changes names them
            middle_jobs(a, folder, pictures, run)
            upload_jobs(run, shown)
            return [cloud.gpu_step("d", "pictures", {"run": run, "clips": pictures}, shown, dollars=most)]
        if talk:  # HIS TALK alone, for the judges of the talk and the owner's page: four talks in one start, with its own wall inside d; not one of the two rounds
            if why := cloud.in_order(book, "d", "talk"):
                raise cloud.Refused(why)
            most = cloud.walls()["STEPS"].get("d_talk")
            if not most:
                raise cloud.Refused("The wall of d's talk (steps.d_talk) is not in the private walls file: nothing starts without it.")
            upload_avatar(folder, shown)  # a new folder each time: the recordings that were judged before stay where they are
            return [cloud.gpu_step("d", "talk", {"run": named("d-talk", "d", "talk"), "minutes": 0, "only": "talk"}, shown, dollars=most)]
        if not clips:
            raise cloud.Refused("Step d needs the clips that the judges sent back: --clips wait_1,ask_1")
        if clips == ["film"]:  # after the new tries are fetched, judged and chosen: the film again, if one of its clips was made again
            measured = cloud.folder() / "runs" / (cloud.last_run("c", "measure") or "c-live") / "came/measured.json"
            seen = set(json.loads(measured.read_text("utf-8")).get("film", {}).get("clips", {})) if measured.is_file() else set(FILM_CLIPS)
            again = {c for s in cloud.own(cloud.ledger())["steps"] if s["step"] == "d" and s["word"] == "jobs" for c in s.get("clips", [])}
            if not seen & again:
                raise cloud.Refused(f"No clip of the film ({', '.join(sorted(seen))}) was made again: the film stays.")
            upload_avatar(folder, shown)
            return [cloud.gpu_step("d", "measure", {"run": named("d-film", "d", "measure"), "minutes": 0, "only": "film"}, shown)]
        run = named("d-again", "d", "jobs", clips)
        clip_jobs(a, folder, clips, run, changes)
        upload_jobs(run, shown)
        return [cloud.gpu_step("d", "jobs", {"run": run, "clips": clips}, shown)]
    if name == "e":
        return [live("e", command, shown, minutes=cloud.LIVE_MINUTES)]
    if name == "f":  # 100 steps of each add-on that has a trainer in this repository: the voice (voice.read, then voice.train). The look has none: said, not faked
        run = named("f-voice", "f", "voices")
        voice_jobs(a, folder, run)
        upload_jobs(run, shown)
        done = [cloud.gpu_step("f", "voices", {"run": run}, shown)]
        done.append({"look": LOOK_WAITS})
        return done
    raise cloud.Refused(f"There is no step {name}: a to f.")


def live(name: str, command: list[str] | None, shown: Callable[[str], None] = print, minutes: float = 20, wait: Callable[[], None] | None = None,
         practice: bool = False, measure: dict | None = None) -> dict:
    """The live bridge on the card and the tunnel on this PC. `command` runs while it is open, with TRAINER_FACE and TRAINER_REMOTE pointing through the tunnel;
    without one it stays open until Enter is pressed, the minutes are over, or the wall is reached."""
    import os
    import threading

    ports = {"service": free_port(), "face": free_port()}
    done: dict = {}

    def looked(line: str) -> None:
        shown(line)
        if '"live": "open"' in line and "began" not in done:
            done["began"] = True
            threading.Thread(target=use, daemon=True).start()

    def use() -> None:
        env = os.environ | {"TRAINER_FACE": f"127.0.0.1:{ports['face']}", "TRAINER_REMOTE": f"http://127.0.0.1:{ports['service']}"}
        shown(f"Open: the service on the card answers at http://127.0.0.1:{ports['service']}, the face at 127.0.0.1:{ports['face']}.")
        try:
            if command:
                done["command"] = subprocess.run(command, env=env, creationflags=no_window()).returncode
            elif wait:
                wait()
            elif measure is not None:  # step a: the service on the card answers through the tunnel once, then it ends
                done["through_the_tunnel"] = _ask_through(ports["service"], 180)
            else:
                shown("Press Enter to end it.")
                sys.stdin.readline()
        finally:
            if (program := cloud.RUNNING.get("live")) and program.stdin:
                program.stdin.close()

    seconds = minutes * 60
    if practice:  # the same way without a card, with the stand-ins: a few cents of the practice dollar
        entry = cloud.cpu_step(f"practice: the way of {name} without a card", "live", {"run": f"practice-{name}", "ports": ports, "deadline": seconds + 240}
                               | ({"measure": measure} if measure else {}), looked)
        return entry | {k: done[k] for k in ("command", "through_the_tunnel") if k in done}
    book = cloud.ledger()
    parts, r = cloud.bill_parts(), cloud.rates()
    so_far = cloud.spent(book, parts["all"], parts["volumes"])
    most = cloud.wall(name, so_far, book, cloud.stored_dollars(book, r, parts))
    hourly = cloud.per_hour(cloud.rates(), gpu=True)
    dollars = most if measure else min(most, (seconds + 240) / 3600 * hourly / cloud.SHARE)  # the minutes, and four for starting; a: what is left of its wall
    entry = cloud.gpu_step(name, "live", {"run": named(f"{name}-live", name, "live"), "ports": ports} | ({"measure": measure} if measure else {}), looked, dollars=dollars)
    return entry | {k: done[k] for k in ("command", "through_the_tunnel") if k in done}
