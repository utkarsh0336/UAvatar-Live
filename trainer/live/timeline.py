"""The timeline of a lesson: the exact second of every sentence, group of strokes, movement and view (PLAN.md, section 10).

The ways between two poses come from movements.json. He starts to turn or to walk while the last sentence still runs, so that the voice is
never silent for more than a second; only after a question to the class, and while a page is turned, it may be longer. Which neutral movement
fills the rest is chosen in prompt 7 (rules and chooser): here only the movements that a step needs are placed.

    python -m trainer.live.timeline [lesson.json]      the table of the sample lesson, or of another one
"""
from __future__ import annotations

import heapq
import json
import sys
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from ..contract import Cue, Lesson, LessonStep
from ..lists import load

PAUSE = 0.35  # seconds between two sentences, as a person breathes
MOST_SILENCE = 1.0  # longer only with a reason
FASTER = 1.3  # turning, walking and raising the stylus may play so much faster, no other movement
MAY_HURRY = ("turn", "walk", "stylus")
EARLY = 0.3  # the arm rises a moment before the word that it points to
RISES = 1.2  # in a clip of pointing his hands come together first (movements.json, point_1 to 4): so late the arm rises
WORD_LATE = 0.6  # so long strokes may come after their words, when he comes from another line and a silence would be longer
HAND = 1.6  # the hand may write so much faster than the lesson says, to keep up with the voice
FACING = 2.0  # he turns to the class only if he can face it so long
POINTING = ("board.point", "board.underline", "board.circle")
BOARD = ("board.write", "board.point", "board.underline", "board.circle", "board.new_page", "board.show")


@dataclass(frozen=True)
class Way:
    id: str
    group: str
    start: str
    end: str
    seconds: float


def movements() -> list[Way]:
    moves = load("movements")
    return [Way(m["id"], m["group"], m["from"], m["to"], m["frames"] / moves["frames_per_second"]) for m in moves["movements"]]


def way(start: str, end: str) -> list[Way]:
    """The shortest way from one pose to another: the first movement of each pair, the version is chosen later. [] if he is there."""
    if start == end:
        return []
    first: dict[tuple[str, str], Way] = {}
    for m in movements():
        if m.start != m.end:
            first.setdefault((m.start, m.end), m)
    best, todo = {start: (0.0, [])}, [(0.0, start, [])]
    while todo:
        took, here, path = heapq.heappop(todo)
        if here == end:
            return path
        for (a, b), m in first.items():
            if a == here and (b not in best or took + m.seconds < best[b][0]):
                best[b] = (took + m.seconds, path + [m])
                heapq.heappush(todo, (took + m.seconds, b, path + [m]))
    raise ValueError(f"No way leads from the pose “{start}” to “{end}”.")


def height_of(line: int) -> int:
    """The writing pose whose stylus is nearest to this line of the board."""
    stage, poses = load("poses")["stage"], {p["id"]: p for p in load("poses")["poses"]}
    y = stage["text_area"]["lines_y"][line - 1]
    return min(range(1, 5), key=lambda h: abs(poses[f"write{h}"]["tip_y"] - y))


def pose_for(step: LessonStep, before: LessonStep | None, pose: str) -> str:
    """Where he has to be for this step. A question right after a line stays at the board: he looks back at the class."""
    if step.event == "board.write":
        return f"write{step.height or height_of(step.line or 1)}"
    if step.event == "board.point":
        return "aside"
    if step.event in ("board.underline", "board.circle", "board.new_page"):
        return "turned"
    if step.event == "ask.class" and before is not None and before.event == "board.write":
        return pose
    if step.event == "board.show":
        return "aside"
    return "ready"


def view_for(step: LessonStep) -> str:
    return "board" if step.event in BOARD or step.event == "ask.class" else "close" if step.event in ("lesson.start", "lesson.end") else ""


def plan(lesson: Lesson) -> list[Cue]:
    """Every cue of the lesson, sorted by its second. Where stepping aside to point, or an underline with the whole arm, would leave the voice
    silent for more than a second, he stays where he is: the target glows, as avatar.json says for a target that is too high, or the stylus
    draws the line from where it is."""
    short: set[str] = set()
    while True:
        cues = _plan(lesson, short)
        late = {c.step for a, b, why in silences(cues) if b - a > MOST_SILENCE and not why for c in cues if c.what == "say" and abs(c.at - b) < 0.01}
        guilty = {s.id for i, s in enumerate(lesson.steps) if s.id in late for s in (s, _held_up_by(lesson.steps[:i], short)) if s and s.event in POINTING and s.id not in short}
        if not guilty:
            return cues
        short |= guilty


def _held_up_by(steps: list[LessonStep], short: set[str]) -> LessonStep | None:
    """What still keeps his arm busy: when he points twice in a row, or says a short sentence after it, it is not always the step just before."""
    return next((s for s in reversed(steps) if s.id not in short and not s.event.startswith("speak")), None)


def _plan(lesson: Lesson, short: set[str]) -> list[Cue]:
    cues: list[Cue] = []
    pose, view, voice_free = "ready", "", 0.0
    body_free = moving = 0.0  # body_free: from here on he may go on; moving: the last movement ends
    before: LessonStep | None = None

    def go(ways: list[Way], ready_at: float, step: str) -> float:
        """The ways, so that he is there at `ready_at` if he can; they never overlap. Gives the second at which he is there."""
        nonlocal moving
        if not ways:
            return max(moving, body_free)
        slow = sum(w.seconds for w in ways)
        speed = FASTER if ready_at - slow < max(body_free, moving) and all(w.group in MAY_HURRY for w in ways) else 1.0
        at = max(body_free, moving, ready_at - slow / speed)
        for w in ways:
            cues.append(Cue(at=round(at, 3), seconds=round(w.seconds / speed, 3), step=step, what="movement", id=w.id, speed=speed,
                            why=f"the way from “{w.start}” to “{w.end}”"))
            at += w.seconds / speed
        moving = at
        return at

    def clip(w: Way, at: float, step: str, why: str) -> None:
        nonlocal moving
        cues.append(Cue(at=round(at, 3), seconds=w.seconds, step=step, what="movement", id=w.id, why=why))
        moving = at + w.seconds

    for i, step in enumerate(lesson.steps):
        after = lesson.steps[i + 1] if i + 1 < len(lesson.steps) else None
        need, normal = pose_for(step, before, pose), voice_free + (PAUSE if cues else 0)
        if step.id in short:
            need = pose if pose != "ready" and not pose.startswith("write") else "turned" if pose.startswith("write") and step.event != "board.point" else pose
            if step.event == "board.point" or pose == "ready":
                need = pose
        if need == "ready" and pose != "ready" and step.event.startswith("speak") and after is not None and after.event in BOARD:
            there_and_back = sum(w.seconds / FASTER for w in way(pose, "ready") + way("ready", "turned"))
            if min(step.seconds, normal + step.seconds - max(moving, body_free)) < there_and_back + FACING:
                need = pose  # a short sentence between two things on the board, or his arm is still busy there: he stays and does not turn away for a moment
        lead = EARLY + RISES if step.event == "board.point" and step.id not in short else 0  # so long before the word his clip begins
        arrived = go(way(pose, need), normal - lead, step.id)
        pose = need
        begin = normal
        if step.event == "board.write" and step.parts:  # the first strokes come at the latest with the end of their words
            begin = max(normal, arrived - step.parts[0].at - step.parts[0].speech_seconds)
            if begin - voice_free > MOST_SILENCE and begin - (voice_free + MOST_SILENCE - 0.05) <= WORD_LATE:
                begin = voice_free + MOST_SILENCE - 0.05  # rather the first strokes a moment after their words than a long silence
        elif step.event in POINTING and step.id not in short:  # he points with the first word, or begins on the way
            begin = max(normal, min(arrived + EARLY, voice_free + MOST_SILENCE - 0.05))
        elif step.event == "board.new_page":
            begin = arrived  # without a sound: he turns the page while the last sentence still runs
        if (wanted := view_for(step)) and wanted != view:
            cues.append(Cue(at=round(begin, 3), seconds=0, step=step.id, what="view", id=wanted, why=step.event))
            view = wanted
        end = begin + step.seconds
        if step.say or step.audio:
            cues.append(Cue(at=round(begin, 3), seconds=step.seconds, step=step.id, what="say", id=step.audio))
        body_free = begin  # while he speaks he may go
        if step.event == "board.write":
            pen = arrived
            for n, part in enumerate(step.parts):
                start = max(begin + part.at, pen)  # with its word; never before he is there, never over the strokes before
                until = begin + step.parts[n + 1].at + step.parts[n + 1].speech_seconds * 0.5 if n + 1 < len(step.parts) else end
                took = max(min(part.write_seconds, until - start), part.write_seconds / HAND)  # a faster hand, so that the next group keeps its word
                cues.append(Cue(at=round(start, 3), seconds=round(took, 3), step=step.id, what="write", id=str(n)))
                pen = start + took
            body_free = moving = max(moving, pen)  # the next sentence may begin while the last strokes are made
        elif step.id in short:
            if step.event == "board.point" or not pose.startswith(("turned", "write")):
                cues.append(Cue(at=round(begin, 3), seconds=step.seconds, step=step.id, what="write", id="glow",
                                why="no time to step aside and point: the target glows"))
            else:
                cues.append(Cue(at=round(begin, 3), seconds=0.8, step=step.id, what="write", id="0", why="no time for the whole arm: the stylus draws it"))
                body_free = moving = max(moving, begin + 0.8)
        elif step.event in POINTING:
            move = _pointing(step, pose)
            start = max(arrived, moving, begin - (lead or EARLY))
            clip(move, start, step.id, step.event)
            if step.event != "board.point":
                cues.append(Cue(at=round(start + EARLY, 3), seconds=0.8, step=step.id, what="write", id="0"))
            body_free = moving
        elif step.event == "board.new_page":
            swipe = next(w for w in movements() if w.id == ("swipe_right" if lesson.direction == "rtl" else "swipe_left"))
            clip(swipe, begin, step.id, "a new page")
            cues.append(Cue(at=round(begin + swipe.seconds / 2, 3), seconds=0, step=step.id, what="page", id="new", why="a new page"))
            body_free = moving
            end = end if step.audio else voice_free
        if step.event == "ask.class" and step.wait:
            cues.append(Cue(at=round(end, 3), seconds=step.wait, step=step.id, what="wait", why="a question to the class"))
            end += step.wait
        voice_free, before = end, step
    return sorted(cues, key=lambda c: (c.at, c.what != "view"))


def _pointing(step: LessonStep, pose: str) -> Way:
    height = height_of(step.line or 1)
    wanted = {"board.point": f"point_{height}", "board.underline": f"underline_{'high' if height <= 2 else 'low'}",
              "board.circle": f"circle_{'high' if height <= 2 else 'low'}"}[step.event]
    return next(w for w in movements() if w.id == wanted)


def teacher(poses: dict[str, str], cutouts: list[dict], example: bool, top: Callable[[str], int | None], size: Callable[[str], tuple[int, int] | None] = lambda f: None,
            tip: Callable[[str], tuple[float, float] | None] = lambda f: None, real: Collection[str] = ()) -> dict:
    """What the player needs of each pose, in pixels of the stage: its picture and where that lies, the point that has to lie on the stroke, where his head begins.
    `poses`: the file of each pose, in the frame of a clip. `cutouts`: the cut-outs of the kit with their tips (avatar.json); a stand-in of practice mode
    shows its whole cut-out, which reaches lower than the frame of a clip, so that he can be moved up to the first line. `top`: the first row of the teacher.
    `real`: the poses that are not from practice mode: there the picture itself counts, its clips begin and end exactly in it. `tip`: where such a picture has the
    tip of the stylus, in shares of its side."""
    from ..jobs.plan import STAND_IN  # the stand-ins of practice mode
    tips, stage, frame = {c["file"]: c.get("tip") for c in cutouts}, load("poses")["stage"], load("poses")["clip_frame"]["covers"]
    out = {}
    for p in load("poses")["poses"]:
        made = None if p["id"] in real else p["ready_made"] or (STAND_IN.get(p["id"]) if example else None)
        whole = made if made in tips and size(made) else None
        file = whole or poses.get(p["id"], "")
        box = [0, 0, *size(whole)] if whole else [frame["left"], frame["top"], frame["right"] - frame["left"], frame["bottom"] - frame["top"]]
        row, high = (top(file), (size(file) or (0, box[3]))[1]) if file else (None, 0)
        at = tips.get(made) if made and example else None
        if p["id"] in real and p["look"] == "board" and (found := tip(file)):
            at = [round(box[0] + found[0] * box[2], 1), round(box[1] + found[1] * box[3], 1)]
        out[p["id"]] = {"file": file, "frame": box, "tip": at, "tip_y": p.get("tip_y"),
                        "top": None if row is None else round(box[1] + row * box[3] / (high or box[3])), "below": box[1] + box[3] - stage["size"][1]}
    return {"stage": stage, "poses": out, "ways": {m.id: [m.start, m.end] for m in movements()}}


def silences(cues: list[Cue]) -> list[tuple[float, float, str]]:
    """Every time without a voice: from, to and the reason ("" if there is none). A question to the class gives its waiting time and one second;
    a new page gives the time to go to the board, turn the page and lift the stylus."""
    said = sorted((c.at, c.at + c.seconds) for c in cues if c.what == "say")
    out = []
    for (_, a), (b, _) in zip(said, said[1:]):
        if b - a <= 0.01:
            continue
        inside = [c for c in cues if a - 0.05 <= c.at <= b]
        waited = sum(c.seconds for c in inside if c.what == "wait")
        why = "a question to the class" if waited and b - a <= waited + MOST_SILENCE + PAUSE else "a new page" if any(c.what == "page" for c in inside) else ""
        out.append((round(a, 3), round(b, 3), why))
    return out


def length(cues: list[Cue]) -> float:
    return max(c.at + c.seconds for c in cues)


def table(cues: list[Cue]) -> str:
    rows = [f"{c.at:8.2f}  {c.seconds:6.2f}  {c.step:5} {c.what:9} {c.id:22} {c.why}".rstrip() for c in cues]
    return "\n".join(["  second  length  step  what      which", *rows, f"{length(cues):8.2f}  the end"])


# For the tests of the pages: the sample lesson with Eitan's cut-outs as practice mode has them (their tips from the kit, the first row of each).
FIXTURE = Path(__file__).parents[2] / "frontend/src/teacher/sample-timeline.json"
KIT_TIPS = [{"file": "cutouts/ready.png", "tip": None}, {"file": "cutouts/write.png", "tip": [766, 275]}, {"file": "cutouts/point.png", "tip": [915, 481]}]
KIT_TOPS = {"cutouts/ready.png": 102, "cutouts/write.png": 103, "cutouts/point.png": 102}
KIT_SIZES = {"cutouts/ready.png": (1536, 864), "cutouts/write.png": (1536, 1024), "cutouts/point.png": (1536, 864)}


def fixture() -> str:
    from ..jobs.plan import STAND_IN
    made = {p["id"]: p["ready_made"] or STAND_IN.get(p["id"], "") for p in load("poses")["poses"]}
    cues = plan(Lesson(**load("sample_lesson")))
    geometry = teacher({id: f"poses/{id}.png" for id in made}, KIT_TIPS, True, lambda f: KIT_TOPS.get(f, 0), KIT_SIZES.get)
    return json.dumps({"cues": [c.model_dump(mode="json") for c in cues], "length": length(cues)} | geometry, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        FIXTURE.write_text(fixture(), "utf-8", newline="\n")
        sys.exit(print(f"{FIXTURE}: {len(FIXTURE.read_text('utf-8')) // 1000} KB"))
    lesson = Lesson.model_validate_json(Path(sys.argv[1]).read_bytes()) if len(sys.argv) > 1 else Lesson(**load("sample_lesson"))
    cues = plan(lesson)
    print(table(cues))
    for a, b, why in silences(cues):
        if b - a > MOST_SILENCE:
            print(f"silent {a:.2f} to {b:.2f}: {why or 'WITHOUT A REASON'}")
