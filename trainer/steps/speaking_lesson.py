"""The speaking films of a whole lesson: which sentences belong together, what each film is made from, and the way from the raw film to the
one that the lesson plays. No graphics card is needed here. trainer/gpu/speaking.py calls it; frontend/src/teacher/player/speaking.ts plays what comes out.

    <lesson>/speaking.json                       which film holds which sentence, and at which second of it
    <lesson>/speaking/<film>-<view>-<seed>/clip.mp4     colour above, mask below, as every clip
    <lesson>/speaking/<film>-<view>-<seed>/clip.json    as beside every clip, here empty

One camera that never moves (the owner, 29 December 2026): every film shows his whole body beside the board ("board"). Until then there were two, with cuts between two sentences.
The near films of that time ("close": head and chest) still play, laid on the rest of his body, and new ones come only for sentences that somebody names (near.json).
The way of a film: raw from the card; the first half of steps/speaking_finish.py (mouth, seams, blinks), a raw film again; if somebody wants it, the late pass on a card; and here
`finished`: every picture one picture later, a quiet end, cut out.

speaking.json: {"cameras": 1, "films": [...]}. "cameras" is from the time with two of them; the player takes the longest runs, and rather the whole body.
One film: {"id": "s01-close", "cameras": [2], "what": "speak" | "wait" | "listen", "sentences": [{"id": "s01", "at": 0.8, "seconds": 1.68, "text": "Hello, class."}, ...],
"file": "speaking/...", "seconds": 12.4, "seed": 11, "practice": false, "word": "", "place": [left, top, width, height], "camera": [left, top, width], "near": true}. All places are pixels of
the stage. `place`: where the film lies. `camera`: the part of the stage that the near camera shows. `near`: he ends above the lower edge of the stage, so only that camera can
show it. `cameras`: with how many cameras the lesson plays this film. A film with the word "again" is not played. The sentences of an answer come to the player without a name: it knows them by their text."""
from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..checks.clips import GREEN
from ..contract import Lesson, LessonStep
from ..lists import load
from ..live import timeline
from ..live.sentences import ALWAYS
from ..names import SPEAKING, TRACK
from ..video import cv2, read_sound, write_clip
from . import finish, speaking, speaking_cut, speaking_finish

APART = 1.0  # seconds between two sentences that never follow each other
SILENT = 20.0  # seconds of a film in which he waits or listens. There are two of each, so nobody sees one again soon
LEAD = 1.2  # seconds of the sentence before a cut that the next film has too, unseen: so he is in the middle of the lesson at the cut, and does not begin from the resting picture
QUIET_BEFORE = 1.5  # after a longer pause than this he is at rest anyway: the film begins so long before the sentence
GOODBYE = 3.0  # seconds that he still looks at the class at the end
WAITS = ("The teacher stands still before the class, waits calmly and breathes, looks into the camera with a friendly face and calm open eyes that rarely blink, the empty hands "
         "rest together in front of the belly, the lips stay closed. Only the teacher is moving, the background remains static.")
QUIET_FILMS = (("listens-1", "listen", speaking.LISTENS), ("waits-1", "wait", WAITS), ("listens-2", "listen", speaking.NODS), ("waits-2", "wait", WAITS))
RATE = 25


# --- which sentences belong together ---
@dataclass(frozen=True)
class Block:
    """A run of sentences to the class. Between them he does nothing at the board."""

    id: str
    sentences: list[tuple[str, Path]]
    pauses: list[float] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Shot:
    """What one camera sees of a block, as one film with one sound."""

    id: str
    view: str
    sound: np.ndarray
    sentences: list[dict]


def to_the_class(step: LessonStep) -> bool:
    return bool(step.audio) and not step.event.startswith("board.")


def blocks(lesson: Lesson, folder: Path) -> list[Block]:
    """The runs of sentences between two works at the board, each with the pauses that the plan of the lesson really has, also the long one after a question to the class. What
    he says at the board without turning round is in none of them: nobody sees his lips. Then
    the ready answers, which the lesson knows too, one film for each question, and last what he always says around an answer ("Let me see.")."""
    says, seen = {c.step: c for c in timeline.plan(lesson) if c.what == "say"}, timeline.facing(lesson)
    runs: list[list[LessonStep]] = [[]]
    for step in lesson.steps:
        if to_the_class(step) and step.id in says and step.id in seen:
            runs[-1].append(step)
        elif runs[-1]:
            runs.append([])
    out = []
    for run in filter(None, runs):
        files = [(s.id, folder / s.audio) for s in run]
        long = [len(read_sound(f, speaking.VOICE)) / speaking.VOICE for _, f in files]
        pauses = [max(0.05, says[b.id].at - says[a.id].at - n) for a, b, n in zip(run, run[1:], long)]
        out.append(Block("-".join(dict.fromkeys((run[0].id, run[-1].id))), files, pauses, [s.say for s in run]))
    for q in lesson.questions:
        said = [(f"{q.id}-ready", q.ready_sentence_audio, q.ready_sentence), *((f"{q.id}-answer{n}", *x) for n, x in enumerate(zip(q.answer_audio, q.answer), 1)),
                (f"{q.id}-then", q.then_audio, q.then)]
        if some := [(id, folder / f, text) for id, f, text in said if f]:
            out.append(Block(q.id, [(id, f) for id, f, _ in some], [speaking.BETWEEN] * (len(some) - 1), [text for *_, text in some]))
    if lesson.when_not_sure.audio:
        out.append(Block("not-sure", [("not-sure", folder / lesson.when_not_sure.audio)], [], [lesson.when_not_sure.say]))
    kept = {json.loads(f.read_text("utf-8"))["text"]: f.with_suffix(".wav") for f in sorted((folder / "spoken").glob("*.json"))}
    if always := [(f"always-{n}", kept[text], text) for n, text in enumerate(ALWAYS, 1) if text in kept]:  # each for itself: between them he closes his lips and waits
        out.append(Block("always", [(id, f) for id, f, _ in always], [APART] * (len(always) - 1), [text for *_, text in always]))
    return out


# --- the near camera, only where somebody asks for it: the lesson has one camera ---
KEY, PRAISE = ("remember", "most important"), ("well done", "great work", "good work", "good job", "excellent")
SHARE = 1 / 3  # of his sentences to the class are seen close
IN_A_ROW, BETWEEN_CUTS = 2, 2.0  # sentences; seconds


def close_ones(lesson: Lesson) -> set[str]:
    """The sentences for the near camera, the most important ones first, as long as the rules above allow one more. The class must be able to read the board: a question to
    the class is only seen close while nothing stands on it."""
    says = {c.step: c.at for c in timeline.plan(lesson) if c.what == "say"}
    runs, written, asks = [[]], False, []
    for step in lesson.steps:
        if step.event == "board.new_page":
            written = False
        elif step.event == "board.write":
            written = True
        if to_the_class(step) and step.id in says:
            runs[-1].append(step)
            if step.event == "ask.class" and not written:
                asks.append(step)
        elif runs[-1]:
            runs.append([])
    all_ = [s for run in runs for s in run]
    has = lambda words: [s for s in all_ if any(w in s.say.lower() for w in words)]  # noqa: E731
    wanted = [*[s for s in all_ if s.event == "lesson.start"], *[s for s in all_ if s.event == "lesson.end"], *has(KEY), *has(PRAISE), *asks,
              *[run[0] for run in runs if len(run) == 1 and run[0].event == "speak"]]
    out: set[str] = set()
    for step in wanted:
        if step.id not in out and len(out) + 1 <= round(SHARE * len(all_)) and all(_calm(run, out | {step.id}, says) for run in runs if run):
            out.add(step.id)
    return out


def _calm(run: list[LessonStep], close: set[str], says: dict[str, float]) -> bool:
    """Never more than two sentences in a row from near, and never two cuts within two seconds."""
    groups: list[list[LessonStep]] = []
    for step in run:
        if groups and (groups[-1][0].id in close) == (step.id in close):
            groups[-1].append(step)
        else:
            groups.append([step])
    ends = [says[g[0].id] for g in groups[1:]] + [says[run[-1].id] + run[-1].seconds]
    return all((g[0].id not in close or len(g) <= IN_A_ROW) and (len(groups) == 1 or end - says[g[0].id] >= BETWEEN_CUTS) for g, end in zip(groups, ends))


def shots(block: Block, close: set[str], seed: int = 0, last: bool = False) -> list[Shot]:
    """The block as the two cameras film it. The sound of all of them is cut from one sound, so the pauses are real, and every film ends in his quiet look at the class."""
    sound, places = speaking.one_sound(block.sentences, between=block.pauses, seed=seed)
    rate, n, out = speaking.VOICE, len(places), []
    ends = [p["at"] + p["seconds"] for p in places]
    texts = [*block.texts, *[""] * (n - len(block.texts))]
    first = 0
    for i in range(n):
        near = places[i]["id"] in close
        if i + 1 < n and (places[i + 1]["id"] in close) == near:
            continue
        rest = places[first]["at"] - ends[first - 1] if first else 0.0
        begin = 0.0 if not first else places[first]["at"] - QUIET_BEFORE if rest > QUIET_BEFORE else max(places[first - 1]["at"], ends[first - 1] - LEAD)
        after = max(speaking.AFTER, places[i + 1]["at"] - ends[i]) if i + 1 < n else GOODBYE if last else speaking.AFTER
        part = sound[round(begin * rate):round(ends[i] * rate)].copy()
        if first:  # it may begin in the middle of a word
            soft = round(speaking.SOFT * rate)
            part[:soft] *= np.linspace(0, 1, soft, dtype=np.float32)
        ids = [p["id"] for p in places[first:i + 1]]
        whole = len(ids) == n
        out.append(Shot(block.id if whole else "-".join(dict.fromkeys((ids[0], ids[-1]))), "close" if near else "board",
                        np.concatenate([part, speaking.room(round(after * rate), rate, seed=100 + seed)]),
                        [p | {"at": round(p["at"] - begin, 3), "text": t} for p, t in zip(places[first:i + 1], texts[first:i + 1])]))
        first = i + 1
    return out


# --- the pictures that they begin with ---
CLOSE = 528  # pixels of the stage from the upper to the lower edge of the near picture: head and chest
ABOVE = 45  # of them: so much stays free above his hair
CLOSER = 1.1  # pixels of the film for one of the stage. So both cameras are equally sharp on the page
NEAR = (704, 592)  # the size of the near film. He may move his arms a little beyond his sides


def _frame() -> tuple[int, int, int]:
    c = load("poses")["clip_frame"]["covers"]
    return c["left"], c["top"], c["right"] - c["left"]


def _him(pose: Path) -> Image.Image:
    with Image.open(pose) as p:
        return p.convert("RGBA").resize((_frame()[2],) * 2, Image.LANCZOS)


def camera(pose: Path) -> list[int]:
    """The part of the stage that the near camera shows: left, top, width. His head stands left of the middle, as in a film; it never looks over the edge of the stage."""
    (left, top, side), (wide, high) = _frame(), load("poses")["stage"]["size"]
    alpha = np.asarray(_him(pose))[..., 3] > 60
    first = int(np.flatnonzero(alpha.any(1))[0])
    across = np.flatnonzero(alpha[first:first + side // 10].any(0))
    seen = round(CLOSE * wide / high)
    return [round(min(max(0, left + (across[0] + across[-1]) / 2 - 0.4 * seen), wide - seen)), round(min(max(0, top + first - ABOVE), high - CLOSE)), seen]


def start(view: str, pose: Path) -> tuple[Image.Image, dict, dict]:
    """The picture that a film begins with, what the program needs to know of it, and where the film lies in the lesson."""
    seen, (left, top, side) = camera(pose), _frame()
    if view == "board":
        picture, whole = speaking.on_the_wall(pose)
        x, y, right, bottom = whole["window"]
        k = side / whole["side"]
        return picture, {"whole": whole}, {"place": [round(v, 2) for v in (left + x * k, top + y * k, (right - x) * k, (bottom - y) * k)], "camera": seen, "near": False}
    him, (wide, high) = _him(pose), (round(v / CLOSER, 2) for v in NEAR)
    row = seen[1] - top
    a, _, b, _ = him.getchannel("A").crop((0, row, side, round(row + high))).point(lambda v: 255 * (v > 60)).getbbox()
    x = max(0.0, left + (a + b - wide) / 2)
    large = him.resize((round(side * CLOSER),) * 2, Image.LANCZOS)
    wall = Image.new("RGBA", NEAR, (*GREEN, 255))
    layer = Image.new("RGBA", NEAR)
    layer.paste(large, (round((left - x) * CLOSER), round((top - seen[1]) * CLOSER)))
    wall.alpha_composite(layer)
    return wall.convert("RGB"), {}, {"place": [round(x, 2), seen[1], wide, high], "camera": seen, "near": True}


# --- the pieces for the card ---
def pieces(root: Path, lesson: Lesson, folder: Path, pose: Path, seeds: Iterable[int], near: set[str] | None = None) -> list[dict]:
    """Every film of the lesson. What it needs most comes first, in case the wall comes before the end, and each film comes once before any comes with the next seed. `near`: the
    sentences for the near camera; none: camera 1 films the whole lesson; None: the ones that `close_ones` finds.

    First seed: his own sentences as the two cameras see them; then what makes the lesson whole with camera 1 alone (`cameras`: [1]); how he listens and waits; what he always
    says; the ready answers; the second film of listening and of waiting. Next seed: camera 1's own sentences, those of camera 2, the answers, and last what he always says."""
    work = speaking.Pieces(root)
    begins, where = {}, {}
    for view in ("board", "close"):
        picture, more, where[view] = start(view, pose)
        begins[view] = work.picture(f"start-{view}", picture) | more
    close, steps, answers = close_ones(lesson) if near is None else near, {s.id for s in lesson.steps}, {q.id for q in lesson.questions}
    films, loud = [], ""  # (its turn with the first seed, its turn with the next one, ...)
    for n, block in enumerate(blocks(lesson, folder)):
        own, last = block.sentences[0][0] in steps, block.sentences[-1][0] == lesson.steps[-1].id
        cut, whole = shots(block, close, n, last), shots(block, set(), n, last)
        both = len(cut) == 1 and cut[0].view == "board"
        for shot, cameras in [(s, [1, 2] if both else [2]) for s in cut] + [(s, [1]) for s in whole if not both]:
            sound = work.sound(f"{shot.id}-{shot.view}", shot.sound)
            loud = loud or sound["sound"]
            first, again = ((1 if cameras == [1] else 0), (1 if shot.view == "close" else 0)) if own else (4, 2) if block.id in answers else (3, 3)
            films.append((first, again, shot.id, shot.view, sound, speaking.SPEAKS, {"what": "speak", "cameras": cameras, "sentences": shot.sentences}))
    for n, (id, what, sentence) in enumerate(QUIET_FILMS):
        quiet = work.sound(id, speaking.room(round(SILENT * speaking.VOICE), speaking.VOICE, seed=50 + n))
        films.append((2 if id.endswith("1") else 5, None, id, "board", quiet | {"level": loud}, sentence, {"what": what, "cameras": [1, 2], "sentences": []}))
    for turn, seed in enumerate(seeds):
        some = [f for f in films if not turn or f[1] is not None]  # there are two silent ones of each kind already
        for _, _, id, view, sound, sentence, said in sorted(some, key=lambda f: f[min(turn, 1)]):  # the order inside each kind stays
            work.add(f"{id}-{view}-{seed}", begins[view], sound, sentence, seed, film=f"{id}-{view}", view=view, **said, **where[view])
    return work.write()


# --- from the fetched film to the one of the lesson ---
def frames_of(film: Path, window: list[int] | None = None) -> Iterator[np.ndarray]:
    """One picture after the other, RGB: a film of 30 seconds is too large to hold it all."""
    look = cv2.VideoCapture(str(film))
    wide, high = int(look.get(cv2.CAP_PROP_FRAME_WIDTH)), int(look.get(cv2.CAP_PROP_FRAME_HEIGHT))
    look.release()
    program = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(film), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        while len(data := program.stdout.read(wide * high * 3)) == wide * high * 3:
            picture = np.frombuffer(data, np.uint8).reshape(high, wide, 3)
            if window:
                left, top, right, bottom = window
                picture = picture[top:bottom, left:right]
            yield picture
    finally:
        program.kill()
        program.communicate()


def person(rgb: np.ndarray) -> np.ndarray:
    """Where he is, 0 to 255, by the colour of the wall alone: he wears nothing green. Compared with the mask of his own pose: 0.2 of 255 apart on average."""
    more = speaking_cut.more(rgb)
    strong = max(40.0, float(np.percentile(more[::2, ::2], 90)))
    his = cv2.GaussianBlur(np.clip((0.55 - more / strong) / 0.35, 0, 1), (0, 0), 0.8)
    count, names, stats, _ = cv2.connectedComponentsWithStats((his > 0.5).astype(np.uint8))
    if count < 2:
        return np.zeros(his.shape, np.uint8)
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (255 * his * cv2.dilate((names == largest).astype(np.uint8), np.ones((5, 5), np.uint8))).round().astype(np.uint8)


AT_ONCE = 40  # pictures
STEADY = 12  # the light of the wall is compared over so many pictures: a flicker of one picture is not made new by this


def cut(pictures: Iterable[np.ndarray], begins: np.ndarray, said: Callable[[int], None] = lambda n: None) -> Iterator[np.ndarray]:
    """The layers of the film, cut out as every clip is (steps/speaking_cut.py). `begins`: the picture that the film was made from. Its colours are his, whatever the model does to them."""
    way, wall, light = None, 0.0, 1.0
    held: list[tuple[np.ndarray, np.ndarray]] = []  # the last two pictures: layer, colours
    first, many = True, 0
    for some in _by(pictures, AT_ONCE):
        masks = finish._each(person, some)
        if way is None:
            way, wall = finish._mixture(some[0], np.dstack([begins, person(begins)]), masks[0]), finish._wall_light(some[0], masks[0])
        even = []
        for f, m in zip(some, masks):
            now = float(np.clip(wall / max(1.0, finish._wall_light(f, m)), 0.85, 1.18))
            light += (now - light) / STEADY
            even.append(cv2.transform(f, np.column_stack([way[:3].T * light, way[3]])))  # rounded, and between 0 and 255
        here = _around([*(a[..., 3] for a, _ in held), *masks])  # only where he is: the wall beside him is a third of the work
        held += list(zip(finish._each(lambda f, m: _in(here, speaking_cut.layer(np.ascontiguousarray(f[here]), m[here]), m.shape), even, masks), even))
        calm = [_in(here, p, masks[0].shape) for p in speaking_cut.calm([np.ascontiguousarray(a[here]) for a, _ in held], [np.ascontiguousarray(b[here]) for _, b in held])]
        ready = calm[0 if first else 1:-1]  # the last one waits for the picture after it
        for p in ready:
            yield p
        many += len(ready)
        said(many)
        first, held = False, held[-2:]
    if held:
        yield held[-1][0]


def _around(masks: list[np.ndarray], more: int = 32) -> tuple[slice, slice]:
    """The part of the picture in which he is in all of these, with some wall around him."""
    there = np.max(masks, axis=0) > 0
    if not there.any():
        return np.s_[:, :]
    rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
    return np.s_[max(0, rows[0] - more):rows[-1] + 1 + more, max(0, columns[0] - more):columns[-1] + 1 + more]


def _in(here: tuple[slice, slice], part: np.ndarray, whole: tuple[int, int]) -> np.ndarray:
    out = np.zeros((*whole, part.shape[2]), part.dtype)
    out[here] = part
    return out


def _by(pictures: Iterable[np.ndarray], many: int) -> Iterator[list[np.ndarray]]:
    some: list[np.ndarray] = []
    for p in pictures:
        some.append(p)
        if len(some) == many:
            yield some
            some = []
    if some:
        yield some


SHUT = 0.5  # of how far his eyes are usually open
OFTEN = 0.8  # blinks a second. More than that looks nervous: people blink once in two to four seconds while they speak
LONG = 0.4  # seconds. A blink lasts 0.1 to 0.4 s; eyes that stay closed longer look asleep


def blinks(opened: list[float | None], rate: float = RATE) -> dict | None:
    """How often he blinks, and for how long his eyes stay closed at most: {"many", "longest", "at"}, in seconds."""
    known = [v for v in opened if v is not None]
    if len(known) < 0.8 * len(opened) or not known:
        return None
    usual, runs, begin = float(np.median(known)), [], None
    for n, v in enumerate([*opened, usual]):
        shut = v is not None and v < SHUT * usual
        if shut and begin is None:
            begin = n
        elif not shut and begin is not None:
            runs.append((begin, n - begin))
            begin = None
    at, long = max(runs, key=lambda r: r[1], default=(0, 0))
    return {"many": len(runs), "longest": round(long / rate, 2), "at": round(at / rate, 2)}


ABOUT = "about.json"  # beside the film that is cut out: written last, so the film is whole when it is there


def mark(raw: Path) -> list[int]:
    """Which file it was: another film of the same name is cut out again, whether it is newer or older."""
    return [raw.stat().st_size, int(raw.stat().st_mtime)]


def finished(raw: Path, piece: dict, begins: Path, out: Path, said: Callable[[int], None] = lambda n: None) -> dict:
    """The film as the lesson plays it: every picture a little later, until he rests, cut out. Gives the number of its pictures and his blinks. `raw`: beside it lies the
    result.json, which knows how many pictures there are."""
    window, many = (piece.get("whole") or {}).get("window"), 0
    with Image.open(begins) as p:
        first = np.asarray(p.convert("RGB"))
    rest = speaking_finish.quiet(frames_of(raw, window), speaking_finish.spoken(piece))
    if rest.pictures != (of := _read(raw.with_name("result.json")).get("pictures", rest.pictures or 1)):
        raise ValueError(f"The raw film holds {rest.pictures} pictures instead of {of}")
    out.mkdir(parents=True, exist_ok=True)
    (out / ABOUT).unlink(missing_ok=True)
    part = out / "part.mp4"

    def both() -> Iterator[np.ndarray]:
        nonlocal many
        for some in _by(cut(speaking_finish.later(frames_of(raw, window), rest.last), first, said), AT_ONCE):
            many += len(some)
            yield from finish._each(speaking_cut.both, some)

    wide, high = (window[2] - window[0], window[3] - window[1]) if window else piece["size"]
    write_clip(part, both(), (wide, 2 * high), RATE, quality=16, whole_every=RATE // 2)  # he may stop and go on at any place
    (out / TRACK).write_text(json.dumps({"rate": RATE, "tip": [None] * many, "head": [None] * many}), "utf-8")  # no stylus on a stroke, and never the live face
    part.replace(out / "clip.mp4")
    about = {"of": mark(raw), "pictures": many, "blinks": blinks([None if np.isnan(v) else float(v) for v in rest.eyes[:rest.last + 1]])}
    (out / ABOUT).write_text(json.dumps(about), "utf-8")
    return about


def entry(piece: dict, result: dict, file: str, about: dict, before: dict | None = None) -> dict:
    """One line of speaking.json. The word that somebody gave to this very film stays."""
    return {"id": piece["film"], "what": piece["what"], "sentences": piece["sentences"], "file": file, "seconds": round(about.get("pictures", result["pictures"]) / RATE, 2), "seed": piece["seed"],
            "practice": bool(result.get("practice")), "word": before.get("word", "") if before and before.get("file") == file else "",
            "blinks": about.get("blinks"), **{k: piece[k] for k in ("cameras", "place", "camera", "near")}}


def take_in(lesson: Path, jobs: Path, done: Path | list[Path], chosen: dict[str, int], words: dict[str, str], shown: Callable[[str], None] = print, cameras: int | None = None,
            at_once: int = 1) -> dict:
    """Every film that has come goes into the lesson: the chosen seed, else the first one that was filmed to its end and in which he blinks as people do. `done`: where
    the films are, <folder>/<piece>/raw.mkv; of several folders the first one that has a film. `words`: "good" or "again" for a film. `cameras`: 1 or 2, else it stays as it is. `at_once`: so many films are cut out at the same time. Nothing of the
    lesson itself changes, and speaking.json is written last: until then the lesson plays what it had."""
    before, folders = _read(lesson / SPEAKING), done if isinstance(done, list) else [done]
    kept = {e["id"]: e for e in before.get("films", [])}
    all_, out, todo = json.loads((jobs / "pieces.json").read_text("utf-8")), [], []
    for id in dict.fromkeys(p["film"] for p in all_):
        tries = {p["seed"]: p for p in all_ if p["film"] == id}
        came = {}
        for seed, p in tries.items():
            if here := next((f / p["id"] for f in folders if (f / p["id"] / "result.json").is_file() and (f / p["id"] / "raw.mkv").is_file()), None):
                came[seed] = json.loads((here / "result.json").read_text("utf-8")) | {"here": here}
        if id in chosen and chosen[id] not in came:
            raise ValueError(f"The film {id} has not come with the seed {chosen[id]}.")
        seed = chosen.get(id) or _seed(kept.get(id), came)
        if seed is None:
            if id in kept:
                out.append(kept[id])
            shown(f"{id}: no film has come")
            continue
        piece = tries[seed]
        here, name = came[seed]["here"], f"speaking/{piece['id']}/clip.mp4"
        to = (lesson / name).parent
        if _read(to / ABOUT).get("of") != mark(here / "raw.mkv"):
            todo.append((here / "raw.mkv", piece, jobs / piece["picture"], to))
        out.append((piece, came[seed], name, kept.get(id)))
    _cut_out(todo, at_once, shown)
    out = [e if isinstance(e, dict) else entry(e[0], e[1], e[2], _read((lesson / e[2]).parent / ABOUT), e[3]) for e in out]
    known = {e["id"]: e for e in out}
    for id, word in words.items():
        if id not in known:
            raise ValueError(f"There is no film {id}: {', '.join(known)}")
        known[id]["word"] = word
    made = {"cameras": cameras or before.get("cameras", 2), "films": out}
    part = lesson / (SPEAKING + ".part")
    part.write_text(json.dumps(made, indent=1, ensure_ascii=False), "utf-8")
    part.replace(lesson / SPEAKING)
    return made


def _cut_out(todo: list[tuple], at_once: int, shown: Callable[[str], None]) -> None:
    """The longest film first: so two at a time end together."""
    began = time.monotonic()
    todo = sorted(todo, key=lambda t: -t[1].get("samples", 0))
    say = lambda n, t, about: shown(f"{t[1]['film']}: the film with the seed {t[1]['seed']} is cut out, {about['pictures']} pictures ({n} of {len(todo)}, {time.monotonic() - began:.0f} s)")  # noqa: E731
    if at_once < 2:
        for n, t in enumerate(todo, 1):
            say(n, t, finished(*t))
        return
    with ProcessPoolExecutor(at_once) as pool:
        work = {pool.submit(finished, *t): t for t in todo}
        for n, w in enumerate(as_completed(work), 1):
            say(n, work[w], w.result())


def _read(file: Path) -> dict:
    return json.loads(file.read_text("utf-8")) if file.is_file() else {}


def _seed(kept: dict | None, came: dict[int, dict]) -> int | None:
    """Without a choice: the one that is used already, else the best one: filmed to its end, and his eyes never stay closed too long. Of two that are alike the first."""
    if kept and kept.get("seed") in came:
        return kept["seed"]
    def odd(r: dict) -> tuple[bool, bool, bool]:
        eyes = (r.get("finish") or {}).get("blinks") or {"many": 0, "longest": 0}
        return r["pictures"] < r.get("of", 0), eyes["longest"] > LONG, eyes["many"] * RATE > OFTEN * r["pictures"]
    return min(came, key=lambda s: odd(came[s]), default=None)
