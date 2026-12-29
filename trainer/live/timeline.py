"""The timeline of a lesson: the exact second of every sentence, group of strokes, movement and view (PLAN.md, section 10).

One camera that never moves, as in a class that is filmed for YouTube (the owner, 29 December 2026): the teacher stands beside his board the whole
time, and between two pictures there is never a cut. So
    - he stands either before the class or at the board. He turns, and then he speaks: a student sees his lips, or his back and his hand
    - everything on the board comes from his hand. What he points at he underlines; nothing glows or writes itself
    - from one line to the next only his hand goes, and he turns the page with it

The ways between two poses come from movements.json. While he turns, the voice may be silent for longer than a second, as in a real class. Which neutral
movement fills the rest is chosen in prompt 7 (rules and chooser): here only the movements that a step needs are placed.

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
REACH = 0.5  # his hand goes from one line to the next in so many seconds
LONG_LINE, STEP_BACK = 9, 1.0  # after a line of more signs than this he has to step back to its beginning, and that takes so many
SWEEP = 0.7  # and turns the page in so many
MARK = 1.0  # an underline or a circle
WORD_LATE = 0.6  # so long after its words a stroke may come, when his hand comes from another place and a silence would be longer
HAND = 1.6  # the hand may write so much faster than the lesson says, to keep up with the voice
FACING = 3.0  # between two things on the board he turns to the class only for so many seconds of speaking; a shorter word he says at the board
AWAY = 0.4  # so long before the end of the turn to the board his lips are out of sight, and so long after the beginning of the turn to the class
MARKS = ("board.point", "board.underline", "board.circle")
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


def pose_for(step: LessonStep) -> str:
    """Where he has to be for this step: at the height of its line, or before the class."""
    if step.event == "board.write":
        return f"write{step.height or height_of(step.line or 1)}"
    if step.event in MARKS:
        return f"write{height_of(step.line or 1)}"
    return "write2" if step.event == "board.new_page" else "ready"


def facing(lesson: Lesson) -> set[str]:
    """The sentences that he says to the class. A short word between two things on the board he says without turning round."""
    out, run, came = set(), [], False  # came: he was at the board before this run
    for step in [*lesson.steps, None]:
        if step is not None and step.event not in BOARD:
            run.append(step)
            continue
        if not came or step is None or sum(s.seconds + s.wait for s in run) >= FACING:
            out |= {s.id for s in run}
        run, came = [], True
    return out


def plan(lesson: Lesson) -> list[Cue]:
    """Every cue of the lesson, sorted by its second."""
    cues: list[Cue] = []
    pose, voice_free = "ready", 0.0
    body_free = moving = 0.0  # body_free: from here on he may go; moving: the last movement ends
    to_the_class, back = facing(lesson), REACH  # back: so long he needs to the next line

    def go(need: str, step: str) -> float:
        """He goes there as soon as he may. Gives the second at which he is there."""
        nonlocal moving, pose, back
        at = max(body_free, moving)
        if pose.startswith("write") and need.startswith("write"):  # only his hand goes
            at += back
        else:
            there = way(pose, need)
            if pose != "ready" and need == "ready":  # what he says at the board is over before the class sees his lips
                at = max(at, voice_free - sum(w.seconds for w in there[:-1]) / FASTER - AWAY)
            for w in there:
                speed = FASTER if w.group in MAY_HURRY else 1.0
                cues.append(Cue(at=round(at, 3), seconds=round(w.seconds / speed, 3), step=step, what="movement", id=w.id, speed=speed,
                                why=f"the way from “{w.start}” to “{w.end}”"))
                at += w.seconds / speed
        moving, pose, back = at, need, REACH
        return at

    def write(at: float, seconds: float, step: str, id: str, why: str = "") -> None:
        cues.append(Cue(at=round(at, 3), seconds=round(seconds, 3), step=step, what="write", id=id, why=why))

    for step in lesson.steps:
        if not cues:
            cues.append(Cue(at=0, seconds=0, step=step.id, what="view", id="board", why="one camera, which never moves"))
        normal = voice_free + (PAUSE if voice_free else 0)
        stood = pose
        need = "ready" if step.id in to_the_class else pose_for(step) if step.event in BOARD and step.event != "board.show" else pose
        arrived = go(need, step.id)
        begin = max(normal, arrived)
        if step.event == "board.write" and step.parts:  # the first strokes come at the latest with the end of their words, and his lips are out of sight
            seen = arrived - way("turned", need)[0].seconds / FASTER - AWAY if stood == "ready" else 0
            begin = max(normal, seen, arrived - step.parts[0].at - step.parts[0].speech_seconds)
        if step.event in MARKS and stood != "ready":
            begin = max(normal, arrived - min(WORD_LATE, step.seconds / 2))
        end = begin + step.seconds
        if step.say or step.audio:
            cues.append(Cue(at=round(begin, 3), seconds=step.seconds, step=step.id, what="say", id=step.audio))
        body_free = end if need == "ready" else begin  # what he says at the board does not hold his hand up
        if step.event == "board.write":
            pen = arrived
            for n, part in enumerate(step.parts):
                start = max(begin + part.at, pen)  # with its word; never before he is there, never over the strokes before
                until = begin + step.parts[n + 1].at + step.parts[n + 1].speech_seconds * 0.5 if n + 1 < len(step.parts) else end
                took = max(min(part.write_seconds, until - start), part.write_seconds / HAND)  # a faster hand, so that the next group keeps its word
                write(start, took, step.id, str(n))
                pen = start + took
            body_free = moving = max(moving, pen)  # the next sentence may begin while the last strokes are made
            back = STEP_BACK if sum(len(p.write.replace(" ", "")) for p in step.parts) > LONG_LINE else REACH
        elif step.event in MARKS:
            write(max(begin, arrived), MARK, step.id, "0", "his hand shows what he speaks of")
            body_free = moving = max(begin, arrived) + MARK
        elif step.event == "board.new_page":
            cues.append(Cue(at=round(begin, 3), seconds=0, step=step.id, what="page", id="new", why="a new page, turned by his hand"))
            body_free = moving = begin + SWEEP
            end = max(end if step.audio else 0, moving - PAUSE)  # he turns the page, and then he goes on speaking
        if step.event == "ask.class" and step.wait:
            cues.append(Cue(at=round(end, 3), seconds=step.wait, step=step.id, what="wait", why="a question to the class"))
            end += step.wait
            body_free = max(body_free, end)
        voice_free = end
    return sorted(cues, key=lambda c: (c.at, c.what != "view"))


def heights(lesson: Lesson, cues: list[Cue]) -> list[tuple[float, str]]:
    """From one line to the next only his hand goes, and no movement says so: from which second on he stands in which writing pose."""
    steps, first = {s.id: s for s in lesson.steps}, {}
    for c in cues:
        if c.what in ("write", "page"):
            first.setdefault(c.step, c.at)
    return [(round(max(0.0, at - REACH), 3), pose_for(steps[id])) for id, at in first.items()]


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
    """Every time without a voice: from, to and the reason ("" if there is none). A question to the class gives its waiting time; else he turns round, turns the page, or his hand is
    still at work or on its way back after a long line, a moment longer than a breath."""
    said = sorted((c.at, c.at + c.seconds) for c in cues if c.what == "say")
    turns = {w.id for w in movements() if w.start != w.end}
    out = []
    for (_, a), (b, _) in zip(said, said[1:]):
        if b - a <= 0.01:
            continue
        inside = [c for c in cues if a - 0.05 <= c.at <= b]
        waited, turned = sum(c.seconds for c in inside if c.what == "wait"), sum(max(0, min(b, c.at + c.seconds) - max(a, c.at)) for c in cues if c.what == "movement" and c.id in turns)
        page, hand = any(c.what == "page" for c in inside), any(c.what == "write" and c.at < b + WORD_LATE + 0.01 and c.at + c.seconds > a for c in cues)
        most = waited + turned + (SWEEP + 2 * REACH if page else 0) + (REACH if hand else 0) + MOST_SILENCE + (PAUSE if waited or turned or page else 0.1)
        why = "" if b - a > most else "a question to the class" if waited else "a new page" if page else "he turns round" if turned else "his hand is at work" if hand else ""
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
    from .rules import AtRandom, full
    made = {p["id"]: p["ready_made"] or STAND_IN.get(p["id"], "") for p in load("poses")["poses"]}
    cues = full(Lesson(**load("sample_lesson")), AtRandom(0))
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
