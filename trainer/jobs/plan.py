"""What an avatar needs minus what is there = the jobs, in their order. "Go on" after a stop is nothing but planning again.

Nothing here reads a file of the avatar or knows what runs: the same avatar always gives the same list.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from functools import cache

from ..contract import Avatar, Job, Lesson, Phase, PlaceId, Result
from ..lists import load
from ..live import rules, timeline
from ..live.chooser import AtRandom
from ..names import OPTIONAL, OTHERS, PICTURES

# Seconds of one try on an RTX 5090, with loading, checking and saving, and gigabytes on the card. From the time table of the plan: prompts 9 to 14 measure them.
SECONDS = {"picture.make": 40, "voice.make": 60, "look.train": 3600, "pose.make": 60, "voice.read": 600, "clip.make": 115, "voice.train": 1500, "voice.prove": 300,
           "face.film": 120, "lesson.make": 300}
MEMORY_GB = {"look.train": 12, "voice.train": 16, "face.film": 24}  # all others 8
# The same on an RTX 3050, with loading, checking and saving. Pictures and poses: prompt 9, with four tries. Clips: prompt 10, one try with making, masks and finishing,
# 310 seconds for 17 pictures and 740 for 81, about the average over all 96. The voice: prompt 11 (1.7 s for one sentence and about 1 s to hear it; the training
# calculated from four steps). What is not in here it cannot do yet.
ON_DESKTOP = {"picture.make": 130, "pose.make": 130, "clip.make": 620, "voice.make": 45, "voice.read": 400, "voice.train": 500, "voice.prove": 90, "lesson.make": 180}
# On Modal (RTX PRO 6000, the whole Wan2.2 with 20 steps and guidance, made at 960 and made small again). Measured in December 2026: nine clips in 56.5 minutes with
# everything. Before that run 420 was calculated from the clips at 640. What is not in here was never measured at Modal
ON_MODAL = {"clip.make": 377}
GUESS = {"clip.make": 4}  # so many tries until one is good; all others one
MOST_TRIES = {"clip.make": load("checks")["tries"]["clip"]}  # then it is given up; all others 4
# Where a pose begins at a real place (steps/poses.py): the photos that show nearly this pose, with a straight head. The other poses begin with "write2".
BEGINS = {"ready": ("board_explaining",), "write2": ("board_writing",), "face": ("board_closeup", "head_neutral"), "aside": ("body_front",)}
LOW_ARM = ("turned", "write3", "write4")  # they also see a photo in which the arm hangs down
# Practice mode: the cut-out of the kit that stands for a pose which the kit does not have.
STAND_IN = {"turned": "cutouts/write.png", "write1": "cutouts/write.png", "write3": "cutouts/write.png", "write4": "cutouts/write.png", "aside": "cutouts/point.png"}

WHOLE = "body_front"
LISTS = {"checking": ("pictures", "voices"), "training": ("poses", "movements", "expressions", "others")}


def plan(a: Avatar, phase: Phase, place: PlaceId, failed: bool = False) -> list[Job]:
    """Everything that is open in this phase. What has failed waits until I say "go on": `failed` counts it too, because a new run tries it again."""
    return [
        Job(id=f"{a.id}.{step}.{r.id}.{r.tries + 1}", avatar=a.id, place=place, kind=kind, step=step, item=r.id, name=r.name, attempt=r.tries + 1, needs=needs, inputs=inputs,
            settings=settings | ({"wrong": r.again} if r.again else {}), memory_gb=MEMORY_GB.get(kind, 8), minutes=round(seconds(kind, place) / 60, 2))
        for step, kind, r, needs, inputs, settings in (_checking(a, place) if phase == "checking" else _training(a, place))
        if (failed or r.state != "failed") and not is_there(r, place)]


def is_there(r: Result, place: PlaceId) -> bool:
    """A stand-in from practice mode counts only in practice mode, and where a real place is tried with stand-ins (steps.stands_in)."""
    return r.state == "done" and (place == "practice" or not r.practice or os.environ.get("TRAINER_STAND_IN") == "1")


def there(a: Avatar, place: PlaceId) -> set[str]:
    """What other jobs can use, for example "poses/write2"."""
    return {f"{name}/{r.id}" for names in LISTS.values() for name in names for r in getattr(a, name) if is_there(r, place)}


def seconds(kind: str, place: PlaceId) -> float:
    """Expected for one job. In practice mode one job stands for all the tries that a good clip needs."""
    if place == "desktop":
        return ON_DESKTOP.get(kind, 0)
    return ON_MODAL.get(kind, SECONDS[kind]) if place == "modal" else SECONDS[kind] * (GUESS.get(kind, 1) if place == "practice" else 1)


def until_good(kind: str, place: PlaceId) -> float:
    """Expected seconds until one try is good enough."""
    return seconds(kind, place) * (1 if place == "practice" else GUESS.get(kind, 1))


def home(job: Job) -> tuple[str, str]:
    """The list of the avatar and the folder to which the result of a job belongs. Each try has a folder of its own in it."""
    if job.kind == "clip.make":
        return ("movements", f"clips/{job.item}") if job.step == "movements" else ("expressions", f"expressions/{job.item}")
    if job.item in OTHERS:
        return "others", OTHERS[job.item][2]
    name = {"picture.make": "pictures", "voice.make": "voices", "pose.make": "poses"}[job.kind]
    return name, f"{name}/{job.item}"


@cache
def short() -> frozenset[str]:
    """What is made for an avatar with `short`: these movements, and the calm face."""
    return frozenset((*load("movements")["short"], load("expressions")["expressions"][0]["id"]))


def wanted(a: Avatar, r: Result, place: PlaceId = "practice") -> bool:
    """Whether he needs this movement or expression: all of them, or with `short` only those, and what is there besides. A stand-in from practice mode is not there for a real place."""
    if r.id in a.without and not r.file:
        return False
    return not a.short or r.id in short() or r.state == "running" or bool(r.file) and (not r.practice or is_there(r.model_copy(update={"state": "done"}), place))


@cache
def movements_in_order() -> list[dict]:
    """First the twelve that carry a short lesson, then what the sample lesson cannot do without, then what may fill it, then all others."""
    moves, lesson = load("movements"), Lesson(**load("sample_lesson"))
    first = [*moves["first_test"], *(c.id for c in timeline.plan(lesson)), *(c.id for c in rules.full(lesson, AtRandom()))]
    place = {id: n for n, id in reversed(list(enumerate(first)))}
    return sorted(moves["movements"], key=lambda m: place.get(m["id"], len(first)))


type Row = tuple[str, str, Result, list[str], dict[str, str], dict]  # step, kind, what it makes, needs, inputs (files of the avatar), settings


def dressed(clothes: str) -> str:
    """"shirt navy" in the words for the picture model; "": he wears what my photos show, or nobody knows this word."""
    texts, (piece, _, colour) = load("picture_texts"), clothes.partition(" ")
    return texts["clothes"][piece].format(colour=texts["colours"][colour]) if piece in texts["clothes"] and colour in texts["colours"] else ""


def _checking(a: Avatar, place: PlaceId) -> Iterator[Row]:
    """Step 2: the pictures that I did not upload, and four voices to choose from."""
    texts, own, made = load("picture_texts"), {p.id: p.file for p in a.pictures if p.by_me}, {p.id: p for p in a.pictures}
    from ..service.overview import best_photo

    wears, photo_of = dressed(a.clothes), {name: photo.file for name in PICTURES if (photo := best_photo(a, name))}
    for p in texts["pictures"] if wears else []:
        end = texts["end_for_board_pictures" if p["id"].startswith("board") else "end"]
        mine = {name: photo_of[name] for name in dict.fromkeys((*[n for n in (p["id"], *p["use_first"]) if n in photo_of][:2], "head_front")) if name in photo_of}
        if p["id"] == "head_front" or place == "practice":  # from my photos, in the other clothes. A stand-in shows the old ones
            files, needs, start = mine, [], texts["start_other"]
        else:  # everything else follows what was made first, or each picture would invent clothes of its own
            first = ["head_front", *[WHOLE] * (WHOLE in p["use_first"])]
            files, needs, start = {n: made[n].file for n in reversed(first)}, [f"pictures/{n}" for n in first], texts["start_dressed"]
        yield "check", "picture.make", made[p["id"]], needs, files, {"text": f"{start} {p['text']} {end}".format(person=a.look, clothes=wears)}
    for p in [] if wears else texts["pictures"]:
        near = [*[name for name in p["use_first"] if name in own][:2], "head_front"]  # the picture model gets one to three pictures of the person
        files, needs = {name: own.get(name, "") for name in near}, []
        if place != "practice" and WHOLE in p["use_first"]:  # only this one shows the trousers and the shoes: without it they are others in every picture
            files, needs = {WHOLE: made[WHOLE].file} | files, [f"pictures/{WHOLE}"]
        end = texts["end_for_board_pictures" if p["id"].startswith("board") else "end"]
        yield "check", "picture.make", made[p["id"]], needs, files, {"text": f"{texts['start']} {p['text']} {end}".format(person=a.look)}
    for v in a.voices:
        yield "check", "voice.make", v, [], {}, {"about": v.about, "say": v.says, "names": [a.name]}


def _training(a: Avatar, place: PlaceId) -> Iterator[Row]:
    """Steps 3 to 7. The twelve movements of the first test come first: they carry a short lesson."""
    moves, faces, texts = load("movements"), load("expressions"), load("poses")
    pictures, poses, other = ({r.id: r for r in some} for some in (a.pictures, a.poses, a.others))
    clips, words, facing = {m.id: m for m in a.movements}, moves["words"][a.look], {p["id"]: p["look"] for p in texts["poses"]}
    voice = next((v.file for v in a.voices if v.id == a.voice), "")  # the one that I chose: all the others follow its sound

    def clip(step: str, r: Result, start: str, end: str, frames: int, text: str) -> Row:
        files = {"first": poses[start].file, "last": poses[end].file, "front": pictures["head_front"].file}
        if place != "practice":  # his face is compared with the middle of two photos
            files["front_body"] = pictures["body_front"].file
        return step, "clip.make", r, [f"poses/{p}" for p in dict.fromkeys((start, end))], files, {
            "text": text, "frames": frames, "frames_per_second": moves["frames_per_second"], "size": 640, "seed": r.tries + 1}

    if place == "practice":  # names.OPTIONAL: no tool makes it at a real place yet, and nothing there waits for it
        yield "look", "look.train", other["look"], [], {id: pictures[id].file for id in PICTURES}, {}
    for p in texts["poses"]:
        needs = []
        if place == "practice":
            files = {n: pictures[n].file for n in p["from_pictures"]}
            if a.example and (ready_made := p["ready_made"] or STAND_IN.get(p["id"])):
                files = {"ready_made": ready_made} | files
        else:  # they share one frame and one light
            begins = BEGINS.get(p["id"])
            files = {n: pictures[n].file for n in begins} if begins else {"base": poses["write2"].file}
            files["front"] = pictures["head_front"].file
            if p["id"] != "ready":
                if p["id"] in LOW_ARM:
                    files["low_arm"] = pictures["body_135_right"].file
                needs, files["light"] = ["poses/ready"] + ([] if begins else ["poses/write2"]), poses["ready"].file
        yield "look", "pose.make", poses[p["id"]], needs, files, {"text": p["text"].format(person=a.look), "background": texts["background"], "person": a.look}
    yield "voice", "voice.read", other["voice_text"], [], {"voice": voice}, {}
    for m in movements_in_order():
        row = clip("movements", clips[m["id"]], m["from"], m["to"], m["frames"], f"{m['text'].format(**words)} {moves['add_to_every_text']}")
        if m.get("there_and_back"):  # the video model would have to invent the middle, a face or a hand that points: steps/look_back.py makes a picture of it from a photo
            points = m["group"] == "point"
            if not points:
                row[4]["half"] = pictures["head_45_right"].file
            if photo := pictures["board_pointing" if points else "board_looking_back"].file:
                row[4]["looking"] = photo
            if points and place != "practice":
                row[4]["low"] = poses["ready"].file
                row[3].append("poses/ready")
            row[5].update(there_and_back=True, person=a.look, point=m["height"] if points else 0)
        if place != "practice" and (m.get("half_way") or m.get("backwards")):  # from the front to the back the stylus went to pieces: it gets a picture of the person half turned
            there_ = m.get("backwards") if m.get("backwards") not in a.without else None  # the turn was left out: then the way back is a movement of its own
            if there_ and not clips[m["id"]].tries and not clips[m["id"]].again:  # the same turn, made already: only the order of its pictures is another
                file = clips[there_].file
                row[3].append(f"movements/{there_}")
                row[4]["turn"] = f"{file.rpartition('/')[0]}/raw.mkv" if file else ""
            else:
                row[4].update(half=pictures["body_45_right"].file, writing=poses["write2"].file)
                row[3].append("poses/write2")
                row[5].update(half_way=True, person=a.look)
        if place != "practice" and (m["group"] == "back" or facing[m["from"]] != facing[m["to"]]):  # his face is seen half from the side: it is compared with photos from there
            row[4].update(turned_head=pictures["head_45_right"].file, turned_body=pictures["body_45_right"].file)
        if wanted(a, clips[m["id"]], place):
            yield row
    yield "voice", "voice.train", other["voice_addon"], ["others/voice_text"], {"voice": voice, "sound": other["voice_text"].file}, {}
    yield "voice", "voice.prove", other["voice_test"], ["others/voice_addon"], {"voice": voice, "addon": other["voice_addon"].file}, {}
    for e, r in ((e, r) for e, r in zip(faces["expressions"], a.expressions) if wanted(a, r, place)):
        yield clip("face", r, "face", "face", 81, f"{e['text'].format(**words)} {faces['add_to_every_text']}")
    faces_ = {"front": pictures["head_front"].file, "front_body": pictures["body_front"].file} if place != "practice" else {"last": poses["face"].file}
    yield "face", "face.film", other["lips"], ["others/voice_addon", "poses/face"], {"addon": other["voice_addon"].file, "first": poses["face"].file, "voice": voice} | faces_, {
        "frames": 81, "frames_per_second": moves["frames_per_second"], "say": [s.format(name=a.name) for s in load("voice")["lips_text"]], "names": a.name.split()}
    everything = [f"{name}/{r.id}" for name in LISTS["training"] for r in getattr(a, name) if r.id != "lesson" and (place == "practice" or r.id not in OPTIONAL)
                  and (name not in ("movements", "expressions") or wanted(a, r, place))]
    yield "teach", "lesson.make", other["lesson"], everything, {"voice": voice, "addon": other["voice_addon"].file}, {}
