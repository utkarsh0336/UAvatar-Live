"""The fixed rules of choice_rules.json: the first rule that fits wins, timed to its word, and every choice is written down with its reason.

The timeline (timeline.py) places what a step needs: the ways between poses, the strokes, pointing, the new page. Here every other second of
the body is filled, so that nothing is ever without a plan: a movement with a meaning where a rule asks for it, else a neutral one from the
chooser. Expressions and the mood of the lesson come from here too, and so do the reactions to the class while a lesson runs (`react`).

    python -m trainer.live.rehearse [lesson.json]      the whole plan of a lesson as a table
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..contract import Cue, Lesson
from ..lists import load
from . import timeline
from .chooser import AtRandom, Chooser, Moment
from .chooser import chooser as of_this_device

GAP = 0.05  # a shorter time between two movements is no gap: the next picture follows
MOST = 81 / 16  # one clip that starts and ends in the same pose: 81 pictures at 16 a second
MEANING_AGAIN = 20.0  # a movement with a meaning not again within so many seconds
LAST = 3  # and no movement again within the last three, where the pose has enough others
CLOSE_UP_AFTER = 15.0  # speaking without anything on the board for longer: close-up
THINK_AFTER = 1.0  # "thinking" only after one second
CHEERFUL = ("smile", "big_smile", "surprise", "laugh", "praise_1", "praise_2")  # off in a serious lesson
NOD = ("yes", "big_smile", "praise_1", "praise_2", "go_on")  # never before an answer of a student is checked
TALK_WITH = {"speak.together": "talk_together", "speak.apart": "talk_apart", "speak.bigger": "talk_bigger", "speak.smaller": "talk_smaller",
             "speak.equal": "talk_equal", "speak.steps": "talk_steps"}


@dataclass(frozen=True)
class Move:
    id: str
    group: str
    start: str
    end: str
    meaning: str


def moves() -> dict[str, Move]:
    return {m["id"]: Move(m["id"], m["group"], m["from"], m["to"], m.get("meaning", "")) for m in load("movements")["movements"]}


def off_in(mood: str) -> tuple[str, ...]:
    """What a lesson of this mood never shows (choice_rules.json, the rule "mood.serious")."""
    if mood != "serious":
        return ()
    rule = next(r for r in load("choice_rules")["rules"] if r["event"] == "mood.serious")
    return tuple(rule["off"])


def neutral(pose: str, group: str) -> list[str]:
    """The movements that the chooser may take here: without a meaning, from this pose to this pose."""
    return [m.id for m in moves().values() if m.group == group and not m.meaning and m.start == pose == m.end]


class Body:
    """Remembers what he did, for the limits of repeating."""

    def __init__(self, chooser: Chooser, mood: str) -> None:
        self.chooser, self.mood, self.done = chooser, mood, []  # done: (second, movement id)
        self.all = moves()

    def allowed(self, ids: list[str], at: float) -> list[str]:
        """The limits of repeating: never twice in a row, and not within the last three where the pose has enough others. A meaning not within 20 s."""
        last = [id for _, id in self.done[-LAST:]]
        ids = [i for i in ids if i not in off_in(self.mood)]
        fresh = [i for i in ids if not self.all[i].meaning or not any(id == i and at - t < MEANING_AGAIN for t, id in self.done)]
        not_last = [i for i in fresh if not last or i != last[-1]]
        not_three = [i for i in not_last if i not in last]
        return not_three if len(not_three) >= 1 and len(ids) > LAST else not_last or fresh

    def neutral(self, pose: str, group: str, at: float, moment: Moment) -> tuple[str, str]:
        options = self.allowed(neutral(pose, group), at) or neutral(pose, group)
        if not options:
            raise ValueError(f"No neutral movement of the group “{group}” starts and ends in the pose “{pose}”.")
        if len(options) == 1:
            return options[0], f"the only neutral {group} movement in “{pose}”"
        return self.chooser.choose(options, moment), f"neutral {group}, chosen by {self.chooser.name}"

    def meaning(self, id: str, pose: str, group: str, at: float, moment: Moment, why: str) -> tuple[str, str]:
        """A movement with a meaning, or a neutral one where the limits forbid it."""
        if id in self.allowed([id], at):
            return id, why
        chosen, _ = self.neutral(pose, group, at, moment)
        return chosen, f"{why}; within {MEANING_AGAIN:.0f} s already or not in this mood, so a neutral one"

    def did(self, at: float, id: str) -> None:
        self.done.append((at, id))


def full(lesson: Lesson, chooser: Chooser | None = None) -> list[Cue]:
    """The whole plan of a lesson: the timeline, every second of the body, the expressions and the views."""
    cues = timeline.plan(lesson)
    end = timeline.length(cues)
    body = Body(chooser or of_this_device(_seed(lesson)), lesson.mood)
    steps = {s.id: s for s in lesson.steps}
    said = sorted((c for c in cues if c.what == "say"), key=lambda c: c.at)
    waits = [c for c in cues if c.what == "wait"]
    writing = [c for c in cues if c.what == "write"]
    placed = sorted((c for c in cues if c.what == "movement"), key=lambda c: c.at)
    ways = {id: (m.start, m.end) for id, m in moves().items()}

    def doing(t: float) -> tuple[str, Cue | None]:
        """What happens at this second: "write", "say" (with its cue), "wait" or ""."""
        if any(c.at <= t < c.at + c.seconds for c in writing):
            return "write", None
        if s := next((c for c in said if c.at <= t < c.at + c.seconds), None):
            return "say", s
        if w := next((c for c in waits if c.at <= t < c.at + c.seconds), None):
            return "wait", w
        return "", None

    def board(t: float) -> tuple[str, ...]:
        """The lines on the board at this second, for the chooser."""
        page_from = max([c.at for c in cues if c.what == "page" and c.at <= t] or [0])
        return tuple(steps[c.step].parts[int(c.id)].write for c in writing
                     if page_from <= c.at <= t and c.id.isdigit() and steps[c.step].event == "board.write" and int(c.id) < len(steps[c.step].parts))

    out: list[Cue] = []
    pose, free = "ready", 0.0
    for c in [*placed, None]:
        until = c.at if c else end
        if until - free > GAP:
            out += _fill(free, until, pose, lesson, steps, said, body, doing, board)
        if c:
            body.did(c.at, c.id)
            pose, free = ways[c.id][1], max(free, c.at + c.seconds)
    cues = sorted([*cues, *out], key=lambda c: c.at)
    cues += [c.model_copy(update={"seconds": round(min(c.seconds, end - c.at), 3)}) for c in _expressions(lesson, cues)]
    cues += _close_ups(cues)
    return sorted(cues, key=lambda c: (c.at, c.what != "view"))


def _fill(a: float, b: float, pose: str, lesson: Lesson, steps, said, body: Body, doing, board) -> list[Cue]:
    """Movements that start and end in `pose`, from `a` to `b`. A sentence that begins inside starts a new one, timed to its word."""
    cuts = sorted({a, b, *(s.at for s in said if a < s.at < b)})
    out = []
    for x, y in zip(cuts, cuts[1:]):
        n = max(1, math.ceil((y - x) / MOST - 1e-9))
        for k in range(n):
            at, seconds = x + k * (y - x) / n, (y - x) / n
            what, cue = doing(at + 0.01)
            step = steps[cue.step] if cue is not None else None
            first = k == 0 and cue is not None and what == "say" and abs(cue.at - x) < 0.01  # at the first word of a sentence
            moment = Moment(step.say if step else "", step.seconds if step else 0, board(at), lesson.mood, tuple(i for _, i in body.done[-LAST:]))
            id, why = _choose(pose, what, step, first, at, moment, body, lesson, steps, cue)
            out.append(Cue(at=round(at, 3), seconds=round(seconds, 3), step=(cue.step if cue is not None else _step_at(at, said, lesson)), what="movement", id=id, why=why))
            body.did(at, id)
    return out


def _choose(pose, what, step, first, at, moment, body: Body, lesson, steps, cue) -> tuple[str, str]:
    if pose.startswith("write"):
        h = pose.removeprefix("write")
        asked = (step is not None and step.event == "ask.class") or what == "wait"
        if asked and (not body.done or body.done[-1][1] != f"back_{h}"):
            return f"back_{h}", "board.line_done: a question follows, he looks back at the class"
        versions = [f"write{h}_{v}" for v in (1, 2, 3)]
        last = next((i for _, i in reversed(body.done) if i in versions), versions[-1])
        return versions[(versions.index(last) + 1) % 3], "board.write: one version after the other"
    if what == "wait":
        return body.neutral(pose, "wait", at, moment)
    if what == "say" and step is not None:
        if pose == "aside":
            if step.event == "board.show" and first:
                return body.meaning("talk_aside_3", pose, "talk", at, moment, "board.show")
            return body.neutral(pose, "talk", at, moment)
        if pose == "ready":
            if first and step.event in TALK_WITH:
                return body.meaning(TALK_WITH[step.event], pose, "talk", at, moment, step.event)
            if first and step.event == "ask.class":
                return body.meaning(body.chooser.choose([f"ask_{i}" for i in (1, 2, 3) if f"ask_{i}" in body.allowed([f"ask_{i}"], at)] or ["ask_1"], moment),
                                    pose, "talk", at, moment, "ask.class")
            return body.neutral(pose, "talk", at, moment)
    return body.neutral(pose, "wait", at, moment)


def _step_at(t: float, said, lesson: Lesson) -> str:
    before = [s for s in said if s.at <= t]
    return before[-1].step if before else lesson.steps[0].id


def _expressions(lesson: Lesson, cues: list[Cue]) -> list[Cue]:
    """lesson.start and lesson.end smile, a question to the class waits, a step may ask for its own; a serious lesson is serious throughout."""
    said = {c.step: c for c in cues if c.what == "say"}
    out = []
    if lesson.mood == "serious":
        out.append(Cue(at=0, seconds=MOST, step=lesson.steps[0].id, what="expression", id="serious", why="mood.serious"))
    for step in lesson.steps:
        if step.id not in said:
            continue
        want, why = (step.expression, "the lesson asks for it") if step.expression else {"lesson.start": ("smile", "lesson.start"), "lesson.end": ("smile", "lesson.end"),
                                                                                       "ask.class": ("waiting", "ask.class")}.get(step.event, ("", ""))
        if not want:
            continue
        if want in off_in(lesson.mood):
            want, why = "serious", f"{why}; a serious lesson: serious instead"
        out.append(Cue(at=said[step.id].at, seconds=MOST, step=step.id, what="expression", id=want, why=why))
    return out


def _close_ups(cues: list[Cue]) -> list[Cue]:
    """While he speaks in the board view without anything new on the board for more than 15 seconds: the close-up, until the board is needed again."""
    out, view, last_board = [], "", 0.0
    for c in sorted(cues, key=lambda c: (c.at, c.what != "view")):
        if c.what == "view":
            view = c.id
        if c.what in ("write", "page") or (c.what == "movement" and c.id.startswith(("point_", "underline_", "circle_", "swipe_"))):
            if view == "close" and out and out[-1].id == "close":
                out.append(Cue(at=c.at, seconds=0, step=c.step, what="view", id="board", why="the board is needed again"))
                view = "board"
            last_board = c.at + c.seconds
        if c.what == "say" and view == "board" and c.at - last_board > CLOSE_UP_AFTER:
            out.append(Cue(at=c.at, seconds=0, step=c.step, what="view", id="close", why=f"speaking without the board for more than {CLOSE_UP_AFTER:.0f} s"))
            view = "close"
    return out


def _seed(lesson: Lesson) -> int:
    return sum(ord(ch) for ch in lesson.id)


# --- while the lesson runs: the class ---
def react(event: str, pose: str, mood: str, checked: bool = False, waited: float = 0.0, body: Body | None = None) -> list[tuple[str, str, str]]:
    """What he does when the class does something: (what, id, why), "movement" or "expression". An answer of a student that is not checked yet
    gets no nod, no smile and no praise."""
    body = body or Body(AtRandom(0), mood)
    off = off_in(mood)
    if event == "student.speaks":
        h = pose.removeprefix("write")
        options = neutral(pose, "listen") or ([f"back_{h}"] if h != pose else neutral(pose, "wait"))  # at the board he looks back over the shoulder
        return [("movement", body.chooser.choose(options, Moment(mood=mood)), "student.speaks, from the present pose"), ("expression", "listening", "student.speaks")]
    if event == "answer.preparing":
        if waited < THINK_AFTER:
            return []
        thinks = [("movement", body.chooser.choose(["think_1", "think_2"], Moment(mood=mood)), "answer.preparing, after one second")] if pose == "ready" else []
        return [*thinks, ("expression", "thinking", "answer.preparing")]
    if event == "class.silent":
        return [("movement", body.chooser.choose([f"ask_{i}" for i in (1, 2, 3)], Moment(mood=mood)), "class.silent"), ("expression", "go_on", "class.silent")]
    if event in ("answer.right", "answer.wrong", "answer.yes", "answer.no"):
        if not checked:
            return [("expression", "thinking", f"{event}: not checked yet")]
        out = {"answer.right": [("movement", "praise_1", "answer.right"), ("expression", "big_smile", "answer.right")],
               "answer.wrong": [("movement", "talk_open", "answer.wrong"), ("expression", "check_that", "answer.wrong")],
               "answer.yes": [("expression", "yes", "answer.yes")], "answer.no": [("expression", "no", "answer.no")]}[event]
        return [(what, "talk_open" if what == "movement" and id in off else "serious" if id in off else id, why if id not in off else f"{why}; a serious lesson")
                for what, id, why in out]
    raise ValueError(f"No rule for “{event}”.")
