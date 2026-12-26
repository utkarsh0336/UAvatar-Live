"""Step 3: the eight poses of trainer/data/poses.json. Every movement begins and ends in one of them, so they all share one frame: same size and place of the head,
same line of the hips, same light. Else the clips jump at every join.

The picture model changes a picture well and starts a new one badly: its people stand anywhere and are a little different each time. So it always gets a picture in
which the person stands in the right place already, and changes only what is wrong:

    facing the class, beside the board, close-up        a photo of the avatar that shows nearly this pose, put into the frame
    writing at height 2                                 the same, but its wall turns green first: the arm must be cut out
    turned to the board, and the other three heights    the finished "writing at height 2"

Where the arm hangs low, its round raised shoulder is wiped away first, and a photo with hanging arms shows how the new one looks.

When somebody writes, the arm is cut out and turned until the tip of the stylus has the right height (figure.py), and the model makes one real arm of it: words alone
do not move a hand up or down by some centimetres.

Four tries with different seeds; the one that passes every check and lies closest to the frame stays.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks import limit, photos, result, seeing
from ..contract import Check, Job
from ..jobs.plan import BEGINS
from ..lists import load
from ..tools import HAND
from . import figure as f
from . import light
from .figure import SIDE, WIDE, Head, Outline, Unclear
from .pictures import seeds

CLASS = Head(305, 332, 205)  # where the head stands in the frame of a clip, the same for everybody: as in Eitan's cut-outs, but the elbow keeps away from the edge
CLOSE = Head(480, 480, 480)  # in the close-up: so large that the shoulders go out of the picture on both sides
BOARD = Outline(top=147, middle=301, wide=0, shoulders=528)  # seen from behind
DOWN = -load("poses")["clip_frame"]["covers"]["top"]  # a point of the stage lies so much lower in the frame
HEIGHT = {p["id"]: p["tip_y"] + DOWN for p in load("poses")["poses"] if p.get("tip_y")} | {"turned": 550 + DOWN}  # "at chest height, ready to write"
FOLD = {"turned": 0.2}  # the forearm stays more upright than in the lower ones, where it goes along
TO_CLASS = ("ready", "aside")  # these and the close-up face the class. In the others he is seen from behind

# "Change only" is what keeps the person in place. With the text of the whole pose the model makes a new picture, the person in its middle and smaller
GREEN = " The background becomes one single completely flat green colour (#00B140) without any shadow: the wall, the room and the smart board are gone."
STAYS = " The background stays one single completely flat green colour without any shadow."
CHANGE = {
    "ready": "Change only the arms and the mouth: both hands are relaxed in front of the belly, the right hand holds a white stylus loosely. Calm, friendly face, mouth closed,"
             " eyes into the camera.",
    "aside": "Change only the shoulders and the wall: the shoulders are turned a little to the right side of the picture. Both arms hang down relaxed as before. The head stays"
             " exactly where it is and the face looks into the camera, calm and friendly, mouth closed.",
    "face": "Change only the mouth and the wall: the face is neutral and friendly, mouth closed, eyes into the camera.",
    "write2": "Change only the wall. The {person} writes in the air with the white stylus in the right hand.",
}
KEEP = " Keep the {person}, the face, the hair, the clothes, the size and the place in the picture exactly as in the picture. Photo of a real camera, sharp, natural skin."
TWO_HANDS = " There is only one stylus. The {person} has exactly two arms and two hands with five fingers each."
ONE_HAND = " There is only one stylus and only one hand with five fingers: the left arm hangs down in front of the body and cannot be seen."
GLUED = ("The picture was cut out and glued together roughly. Make it one real photo: a natural right arm in its sleeve exactly where the glued arm is, smooth at the"
         " shoulder and at the elbow, and the hand holds the white stylus like a pen, exactly where it is now.")

SHOULDER = (" The upper arm hangs low, so the right shoulder is low and relaxed as in the second picture: it slopes evenly down from the collar into a narrow smooth sleeve, and both"
            " shoulders have the same height. The shirt lies flat there: no puffed sleeve, no round lump at the shoulder. Only the shoulder is taken from the second picture.")


@dataclass
class Try:
    file: Path
    checks: list[Check]
    larger: float = 1  # so much the picture had to be scaled for the frame

    @property
    def score(self) -> tuple[int, float]:
        """The larger, the better: first the checks that did not fail, then how close it is to what was asked for."""
        apart = sum(c.value / c.limit.max for c in self.checks if c.name in ("size of the head", "place of the head", "tip of the stylus", "light", "beard") and c.value is not None)
        blurred, doubts = max(0.0, self.larger - 1), sum(c.ok is None and c.value is not None for c in self.checks)
        return -sum(c.ok is False for c in self.checks), max((c.value or 0 for c in self.checks if c.name == "same face"), default=0) - 0.05 * apart - blurred - 0.3 * doubts


class Pose:
    def __init__(self, job: Job, given: Path, out: Path) -> None:
        self.id, self.out = job.item, out
        self.board = self.id not in (*TO_CLASS, "face")
        self.given = {name: given / file for name, file in job.inputs.items()}
        ready = _figure(self.given.pop("light")) if "light" in self.given else None
        self.clothes = None if ready is None or self.id == "face" else f.tone(ready, skin=False)
        self.base = _figure(self.given.pop("base")) if "base" in self.given else None
        self.low = self.given.pop("low_arm", None)
        front = photos.open_photo(self.given.pop("front")) if "front" in self.given else None
        self.front = front and photos.face_print(front)
        like = ready if ready is not None else front and np.array(front.convert("RGBA"))  # the first pose gets the light of the front photo, all others that of the first pose
        self.ready = ready if self.id == "aside" else None  # both face the class in the same frame: the light has to be the same place by place
        self.skin = None if like is None or (self.board and ready is None) else f.tone(like, skin=True)
        self.person = str(job.settings.get("person", "person"))
        self.starts: dict[str, Path] = {}
        self.line: tuple[int, float, float] | None = None  # of the shoulder, when the arm hangs lower than in the photo
        self.wanted: Head | Outline = BOARD if self.board else CLOSE if self.id == "face" else CLASS

    # --- the picture from which the model starts ---
    def begin(self, number: int, seed: int) -> Path:
        """The first two tries begin with one photo, the others with the next one, if there are two that show nearly this pose."""
        some = BEGINS.get(self.id, ("base",))
        name = some[(number - 1) // 2 % len(some)]
        if name not in self.starts:
            file = self.out / f"start-{name}.png"
            if self.board:
                figure = f.down(self.place(self._alone(name, file, seed)) if self.base is None else self.base)
                self.wanted, arm = f.outline(figure), f.arm(figure)
                self.hoped = arm.tip
                if abs(arm.tip[1] - HEIGHT[self.id]) > 6:
                    raised = figure
                    figure, self.hoped = f.bend(figure, arm, HEIGHT[self.id], FOLD.get(self.id, 0.6))
                    self.line = f.shoulder_line(raised, arm, HEIGHT[self.id], FOLD.get(self.id, 0.6))
                    if self.low:
                        figure = f.low_shoulder(figure, arm, HEIGHT[self.id], FOLD.get(self.id, 0.6))
                    if self.line:
                        figure = f.lowered(figure, self.line)
                figure = f.wider(figure)
            else:  # with its wall: that one goes together with everything else
                figure = f.down(self.place(np.array(photos.open_photo(self.given[name]).convert("RGBA")), WIDE))
            f.on_green(figure).save(file)
            self.starts[name] = file
        return self.starts[name]

    def _alone(self, name: str, file: Path, seed: int) -> np.ndarray:
        """The person of a photo in front of a green wall, and nothing else is different."""
        with Image.open(self.given[name]) as p:
            size = [16 * round(length * WIDE / (p.width * p.height) ** 0.5 / 16) for length in p.size]
            photo = p.convert("RGB").resize(size, Image.LANCZOS)
        self._ask(CHANGE["write2"] + GREEN + KEEP, self.given[name], seed, size, file)
        with Image.open(file) as p:
            figure = f.pieces(f.cut(p, flat=False))[0]
        return f.coloured_like(figure, photo)

    def _ask(self, text: str, picture: Path, seed: int, size: Sequence[int], to: Path, *more: Path) -> None:
        HAND.ask("pictures", {"text": text.format(person=self.person), "pictures": [str(p) for p in (picture, *more)], "seed": seed, "width": size[0], "height": size[1], "to": str(to)})

    def _upper_body(self) -> Path:
        """Of the photo from behind with hanging arms: more of the body would only shrink the shoulder."""
        to = self.out / "low-arm.png"
        if not to.exists():
            p = photos.open_photo(self.low).convert("RGB")
            p.crop((0, 0, p.width, min(p.height, round(1.1 * p.width)))).save(to)
        return to

    # --- the frame ---
    def place(self, figure: np.ndarray, side: int = SIDE) -> np.ndarray:
        """Puts the head where every pose of this kind has it."""
        self.larger, right, below = self._way(figure)
        return f.move(figure, self.larger, right, below, side)

    def _way(self, figure: np.ndarray) -> tuple[float, float, float]:
        if isinstance(to := self.wanted, Head):
            head = _face(figure)
            scale = to.size / head.size
            return scale, to.x - scale * head.x, to.y - scale * head.y
        head = f.outline(figure)
        scale = to.wide / head.wide if to.wide else to.size / head.size  # as soon as the pose has a head of its own: with another arm the shoulders look different
        return scale, to.middle - scale * head.middle, to.top - scale * head.top

    def _apart(self, figure: np.ndarray) -> tuple[float, float]:
        """From the frame: the size of the head in percent, its place in pixels."""
        if isinstance(self.wanted, Head):
            head = _face(figure)
            return 100 * abs(head.size / self.wanted.size - 1), float(np.hypot(head.x - self.wanted.x, head.y - self.wanted.y))
        head = f.outline(figure)
        return 100 * abs(head.wide / self.wanted.wide - 1), float(np.hypot(head.middle - self.wanted.middle, head.top - self.wanted.top))

    def make(self, number: int, seed: int) -> Try:
        file, raw = self.out / f"try-{number}.png", self.out / f"made-{number}.png"
        try:
            text = GLUED if self.board else CHANGE[self.id]
            text += (STAYS if self.board else GREEN) + KEEP + (ONE_HAND if self.board else TWO_HANDS if self.id == "ready" else "")
            start, more = self.begin(number, seed), []
            if self.low:
                text, more = text + SHOULDER, [self._upper_body()]
            self._ask(text, start, seed, (WIDE, WIDE), raw, *more)
            with Image.open(raw) as p, Image.open(start) as before:
                figure, around = f.pieces(f.cut(p))
                outside, figure = f.cut_off(figure), f.coloured_like(f.soft(f.clean(figure), p), before)
                beard = None if self.board else f.beard(np.array(before.convert("RGBA")))
            figure = f.down(self.place(f.calm(figure) if self.board else figure), 0.05)
            if self.id == "face":
                figure = f.aside(figure)
            if self.line:  # the picture model paints the shoulder a little higher again
                figure = f.lowered(figure, self.line)
            figure = f.lit_like(figure, self.skin, self.clothes, hand=f.tip_near(figure[..., 3] > 127, self.hoped) if self.board else None)
            if self.ready is not None:
                figure = light.same_light(figure, _place(figure), self.ready, _place(self.ready))
            Image.fromarray(figure).save(file)
            return Try(file, self.check(figure, around, outside, beard), self.larger)
        except Unclear as e:
            return Try(file, [result("pose", "clear", False, None, f"The picture is not clear: {e}")])

    # --- the checks ---
    def check(self, figure: np.ndarray, around: float, outside: float, beard: float | None) -> list[Check]:
        """`around`: what lay beside the person. `outside`: how much of the picture's edge the person touched before it came into the frame: there something is missing.
        `beard`: how it is in the photo. The score of the face stays high when the beard is gone, but in the lesson he would look like somebody else."""
        picture, solid = f.on_green(figure), figure[..., 3] > 127
        seen = photos.see(picture)
        checks = [self._side(seen)]
        if not self.board and self.front is not None:
            mine = seeing.face_print(picture, seen.face) if seen.face else None
            score = None if mine is None else seeing.same(self.front, mine)
            head = _face(figure)
            checks += [_most("same face", score, "This looks like another person: face score {:.2f}, at least {limit:.2f}"), _most("mouth", head.open, "The mouth is open"),
                       _most("head upright", head.tilt, "The head is tilted by {:.0f} degrees")]
            if beard is not None and (own := f.beard(figure)) is not None:
                checks.append(_most("beard", abs(own - beard), "The beard is not the one in the photo, or there is a new one"))
        checks.append(_most("hands at the board" if self.board else "hands", None if seen.hands is None else len(seen.hands), "{} hands in the picture"))
        tip = f.tip_near(solid, self.hoped) if self.board else None
        if self.board or self.id == "ready":  # a doubt: the best try has one, but a narrow light fold must not end everything
            hands = [*(seen.hands or []), *([f.about(tip, 0.3 * CLASS.size)] if tip else [])]  # from behind the program does not always find the hand
            count = f.styluses(picture, hands, CLASS.size)
            checks.append(result("pose", "one stylus", True if count == 1 else None, count, "" if count == 1 else f"The program sees {count or 'no'} styluses in the hands. Look at them"))
        percent, pixels = self._apart(figure)
        checks += [_most("size of the head", percent, "The head is {:.1f} percent larger or smaller than in the other poses"),
                   _most("place of the head", pixels, "The head is {:.0f} pixels away from its place")]
        if self.board:
            checks.append(_most("tip of the stylus", abs(tip[1] - HEIGHT[self.id]), "The tip of the stylus is {:.0f} pixels too high or too low") if tip
                          else result("pose", "tip of the stylus", False, None, "The tip of the stylus is not where it should be"))
        apart = [] if self.id == "ready" or self.clothes is None else [np.abs(f.tone(figure, skin=False) - self.clothes).max()]
        if self.id != "ready" and self.skin is not None:
            own = f.bare(figure, self.skin, tip or self.hoped) if self.board else f.tone(figure, skin=True)
            apart.append(255 if own is None else np.abs(own - (f.as_light_as(self.skin, own) if self.board else self.skin)).max())
        if self.ready is not None:
            apart = [light.apart(figure, _place(figure), self.ready, _place(self.ready))]
        if apart:
            checks.append(_most("light", float(max(apart)), "The light is different from the other poses"))
        checks.append(_most("background", around, "Something lies around beside the person"))
        if self.id == "ready":
            checks.append(_most("two arms", float(solid[-1].sum() / max(1, solid.sum(axis=1).max())), "Something hangs beside the body: perhaps two more arms"))
        if not solid[-1].any():
            say = "The person does not reach the lower edge"
        elif self.id == "face":
            say = "" if solid[-1, 0] and solid[-1, -1] and not solid[0].any() else "The shoulders do not go out of the picture on both sides"
        else:
            say = "The person touches the edge of the picture" if max(outside, f.cut_off(figure)) > 0.005 else ""
        checks.append(result("pose", "inside the frame", not say, None, say))
        return checks

    def _side(self, seen: photos.Seen) -> Check:
        if self.board:
            ok = not seen.turn or seen.turn[1] < 0.5  # the mesh does not believe a face from behind
            return result("pose", "right side", ok, None, "" if ok else "The face looks into the camera, not at the board")
        ok = seen.view in ("front", "45_right", "45_left") if self.id == "aside" else seen.view == "front"
        return result("pose", "right side", ok, round(seen.turn[0], 1) if seen.turn else None, "" if ok else "The face does not look into the camera")


def _most(name: str, value: float | None, say: str) -> Check:
    """One number against its limit in checks.json. None: it could not be measured on this device."""
    allowed = limit("pose", name)
    ok = None if value is None else (allowed.max is None or value <= allowed.max) and (allowed.min is None or value >= allowed.min)
    return result("pose", name, ok, value, "" if ok or ok is None else say.format(value, limit=allowed.min))


def _face(figure: np.ndarray) -> Head:
    if head := f.face(figure):
        return head
    raise Unclear("no face looks into the camera")


def _place(figure: np.ndarray) -> light.Head:
    head = _face(figure)
    return head.x, head.y, head.size


def _figure(file: Path) -> np.ndarray:
    with Image.open(file) as p:
        return np.array(p.convert("RGBA"))


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    pose = Pose(job, given, out)
    best = max((pose.make(n, seed) for n, seed in enumerate(seeds(job), 1)), key=lambda t: t.score)
    if best.file.exists():
        best.file.replace(out / "pose.png")
    return {"pose": "pose.png"}, best.checks
