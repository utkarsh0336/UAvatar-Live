"""The picture of the middle of a clip, made from a photo of the person: somebody at the board looks back at the class, or somebody beside the board points at a line.

Both ends of such a clip show the person from behind. The video model would have to invent the face, and it invents somebody else. So it gets a picture of the middle. Nobody can
turn only the head so far: the upper body turns with it, half to the class, and the arm stays at the board. The photo "board_looking_back" shows just that. It is put into the
frame of the pose, the arm opens until the tip of the stylus has the height of the pose, and the body comes nearer until it lies exactly there. The picture model then makes one
photo of it. Where the arm of the photo cannot reach the tip, the picture model turns the upper body of the pose itself.

Pointing is the same: between two pictures with hanging arms the video model invented a black pencil and a hand that points at himself. The photo "board_pointing" shows the finger.
"""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks import limit, photos, seeing
from ..tools import HAND
from ..video import cv2
from . import figure as f
from .finish import finger, stylus
from .poses import CLASS

TRIES = 4
MORE_SKIN, SAME_PLACE = 1.12, 0.8  # good pictures of Eitan had 1.02 and 0.85, those with a bare arm 1.24 and 1.35, those with a moved arm 0.72 and 0.73
NEARER = 130  # pixels. The feet do not walk: further than this the body does not come
EASY = 90, 20, 20  # so many pixels of the body are as much as so many degrees of the upper arm and of the forearm
LOOK = (" Eyes straight into the camera, calm, friendly face with a soft smile, the lips are closed and touch each other, no teeth can be seen. Keep the {person}, the face, the hair and the"
        " beard exactly as they are.")
STAYS = (" The background stays one single completely flat green colour without any shadow. Photo of a real camera, sharp, natural skin with fine pores, natural hair. There is exactly one"
         " right arm, one hand with five fingers and only one white stylus. The left arm hangs down behind the body and cannot be seen.")
TEXT = ("Change the mouth: a calm, soft smile with closed lips instead of the laugh." + LOOK + " The right arm was moved a little: make it one real arm in its sleeve, with natural folds at the elbow and"
        " at the shoulder. Keep the upper body half turned to the camera, the clothes, the arm, the hand and the white stylus exactly at the same place and size as in the first picture." + STAYS)
TURN = ("The {person} of the first picture stands at a board, writes and looks back at the class: the upper body and the head have turned together to the camera, so the chest is half seen"
        " and the neck is natural. The face is the one of the second picture." + LOOK + " Keep the size and the place of the head, the clothes, the hand and the tip of the white stylus exactly where they"
        " are in the first picture." + STAYS)


POINT = ("Change the mouth: a calm, soft smile with closed lips instead of the laugh." + LOOK + " The {person} points at a board with the index finger of the stretched arm at the right side of"
         " the picture: make it one real arm in its sleeve, with natural folds at the shoulder and at the elbow. The other hand rests at the belly and holds one white stylus with a thin"
         " white tip. Keep the body, the clothes, both arms, both hands, the pointing finger and the white stylus exactly at the same place and size as in the picture. The background stays"
         " one single completely flat green colour without any shadow. Photo of a real camera, sharp, natural skin with fine pores, natural hair. There are exactly two arms and two hands"
         " with five fingers each, only one stylus, and nothing is in the hand that points.")
# How low the finger points, in heights of the face below its middle: as high as the head, the chin, the chest, the belly
LOW = {1: 0.1, 2: 0.57, 3: 1.05, 4: 1.5}
SHOULDER = 70  # pixels: how round it is, where the photo has cut it off
ROOM = 14, 925  # the left edge of the person and the tip of the finger stay inside of these columns


def make(pose: Path, looking: Path | None, half: Path | None, front: Path, person: str, seed: int, folder: Path, point: int = 0) -> Path:
    """Of four pictures the one that looks most like the person, if the tip stayed in its place. `looking`: the photo in which the person looks back at the class, or points.
    `half`: the head from half the side. `point`: the height at which the person points, 1 to 4; 0: the person looks back."""
    with Image.open(pose) as p:
        behind = np.array(p.convert("RGBA"))
    face, begin = photos.open_photo(front), folder / "middle-start.png"
    if point:
        if looking is None:
            raise f.Unclear("no photo in which the person points")
        start, wanted = pointing(behind, _cut_out(looking, folder), point)
        text, given, tip_of = POINT, [str(begin)], finger
    else:
        if (ends := stylus(behind)) is None:
            raise f.Unclear("no stylus in the pose")
        wanted, tip_of = ends[0], hand_stylus
        try:
            if looking is None:
                raise f.Unclear("no photo in which the person looks back")
            start, text, given = placed(behind, _cut_out(looking, folder), np.array(face.convert("RGBA"))), TEXT, [str(begin)]
        except f.Unclear:
            start, text, given = behind, TURN, [str(begin), str(half)]
    f.on_green(f.wider(start)).save(begin)
    before, known, good = Image.open(begin).convert("RGB"), photos.face_print(face), []
    for n in range(TRIES):
        raw = folder / f"middle-{n + 1}.png"
        HAND.ask("pictures", {"text": text.format(person=person), "pictures": given, "seed": 100 * seed + n, "width": f.WIDE, "height": f.WIDE, "to": str(raw)})
        with Image.open(raw) as p:
            picture = p.convert("RGB")
        figure, around = f.pieces(f.cut(picture))
        edge = (f.WIDE - f.SIDE) // 2
        figure = f.coloured_like(f.soft(f.clean(figure), picture), before)[:f.SIDE, edge:edge + f.SIDE]
        now, mine, head = tip_of(figure), photos.face_print(f.on_green(figure)), f.face(figure)
        if now is None or mine is None or head is None or math.dist(now[0], wanted) > limit("pose", "tip of the stylus").max or around > limit("pose", "background").max \
                or head.open > limit("pose", "mouth").max or text != TURN and not as_begun(start, figure):
            continue
        good.append((seeing.same(known, mine), n, figure))
    if not good or max(good, key=lambda g: g[0])[0] < limit("pose", "same face").min:
        raise ValueError("No picture of the middle of this clip is good enough")
    Image.fromarray(max(good, key=lambda g: g[0])[2]).save(to := folder / "middle.png")
    return to


def as_begun(start: np.ndarray, figure: np.ndarray) -> bool:
    """The picture model has changed only the mouth and the folds. Of four pictures it gave two a bare forearm, and two an arm in another place: the face says nothing about that."""
    def skin(p: np.ndarray) -> int:
        return int(((f._apart(cv2.GaussianBlur(p[..., :3], (0, 0), 1.5).astype(np.float32), f.tone(p, skin=True)) < 0.2) & (p[..., 3] > 127)).sum())
    a, b = start[..., 3] > 127, figure[..., 3] > 127
    return skin(figure) <= MORE_SKIN * skin(start) and (a & b).sum() >= SAME_PLACE * (a | b).sum()


def _cut_out(photo: Path, folder: Path) -> np.ndarray:
    with Image.open(photo) as p:
        if p.mode == "RGBA" and p.getextrema()[3][0] < 128:  # it is cut out already
            return np.array(p)
    picture = np.asarray(photos.open_photo(photo).convert("RGB"))
    there, back = folder / "photo.npy", folder / "mask.npy"
    np.save(there, picture[None])
    HAND.ask("finish", {"do": "masks", "pictures": str(there), "to": str(back)})
    mask = np.load(back)[0]
    there.unlink()
    back.unlink()
    return np.dstack([picture, mask])


def hand_stylus(figure: np.ndarray):
    """The two ends of the stylus of somebody who shows the face: only at the right of the head, a bright edge of the clothes is no stylus."""
    if (head := f.face(figure)) is None:
        raise f.Unclear("no face looks into the camera")
    right = figure.copy()
    right[:, :int(head.x + 0.6 * head.size)] = 0
    return stylus(right)


def placed(behind: np.ndarray, photo: np.ndarray, front: np.ndarray) -> np.ndarray:
    """The person of the photo in the frame of the pose `behind`: the head as large and as high as in every pose, the tip of the stylus where it is in this pose, and its light."""
    if (head := f.face(photo)) is None:
        raise f.Unclear("no face in the photo that looks back")
    want, scale = stylus(behind)[0], CLASS.size / head.size
    top = int(np.flatnonzero((photo[..., 3] > 127).any(axis=1))[0])
    figure = f.down(f.move(photo, scale, 0, f.outline(behind).top - scale * top))
    if (ends := hand_stylus(figure)) is None:
        raise f.Unclear("no stylus in the photo that looks back")
    arm = dataclasses.replace(f.arm(figure), tip=ends[0])
    upper, fore, nearer = reach(arm, want)
    figure = f.move(f.turned(figure, arm, upper, fore), 1, *nearer)
    return f.lit_like(figure, f.tone(front, skin=True), f.tone(behind, skin=False))


def reach(a: f.Arm, want: f.Point) -> tuple[float, float, tuple[float, float]]:
    """How far the upper arm and the forearm turn, in degrees, and how far the body moves, so that the tip lies at `want` and all three do as little as they can."""
    ways = []
    for upper in (0, *range(-60, -3), *range(4, 61)):  # one or two degrees gain nothing and leave a seam at the armpit
        elbow = f._turned(a.elbow, a.shoulder, upper)
        for fore in range(-60, 61):
            x, y = f._turned((a.tip[0] - a.elbow[0] + elbow[0], a.tip[1] - a.elbow[1] + elbow[1]), elbow, fore)
            right, down = want[0] - x, want[1] - y
            if abs(down) <= 3 and abs(right) <= NEARER:
                ways.append((math.hypot(right / EASY[0], upper / EASY[1], fore / EASY[2]), upper, fore, (right, down)))
    if not ways:
        raise f.Unclear("the arm of the photo does not reach the tip")
    return min(ways)[1:]


# --- pointing ---
def pointing(pose: np.ndarray, photo: np.ndarray, height: int) -> tuple[np.ndarray, f.Point]:
    """The person of the photo in the frame of the pose, the head as large and as high, the finger as low as LOW says, and where its tip lies. Nothing is stretched: the arm turns at the
    shoulder and at the elbow."""
    if (head := f.face(photo)) is None or (to := f.face(pose)) is None:
        raise f.Unclear("no face looks into the camera")
    scale = to.size / head.size
    # first a little further to the left, or the finger would be cut off at the edge
    figure = f.move(photo, scale, to.x - scale * head.x - 60, to.y - scale * head.y, f.WIDE)[:f.SIDE, :]
    whole = np.zeros((f.SIDE, f.SIDE, 4), np.uint8)
    first = int(np.flatnonzero((figure[..., 3] > 127).any(axis=0))[0])
    figure = figure[:, max(0, first - 4):max(0, first - 4) + f.SIDE]
    whole[:, :figure.shape[1]] = figure
    whole = _round_sleeve(f.down(whole))
    arm, want = _pointing_arm(whole), to.y + LOW[height] * to.size
    left, now_at = float(np.flatnonzero((whole[..., 3] > 127).any(axis=0))[0]), f.face(whole).x
    ways = []
    for upper in (0, *range(-60, -3), *range(4, 41)):
        elbow = f._turned(arm.elbow, arm.shoulder, upper)
        for fore in range(-60, 41):
            x, y = f._turned((arm.tip[0] - arm.elbow[0] + elbow[0], arm.tip[1] - arm.elbow[1] + elbow[1]), elbow, fore)
            right = max(ROOM[0] - left, min(to.x - now_at, ROOM[1] - x))  # as near to the place of the pose as the frame allows
            if abs(want - y) <= 3 and x + right <= ROOM[1]:
                ways.append((math.hypot((to.x - now_at - right) / EASY[0], upper / EASY[1], fore / EASY[2]), upper, fore, right))
    if not ways:
        raise f.Unclear("the arm of the photo does not reach this height inside the frame")
    _, upper, fore, right = min(ways, key=lambda w: (w[1] != 0, w[0]))  # if the elbow alone can do it: a turned shoulder leaves a step in the shirt at the armpit
    whole = f.move(f.turned(whole, arm, upper, fore), 1, right, 0)
    whole = f.lit_like(whole, f.tone(pose, skin=True), f.tone(pose, skin=False))
    return with_stylus(whole), finger(whole)[0]


def _pointing_arm(figure: np.ndarray) -> f.Arm:
    """The arm at the right side of the picture that points to the right, from the points of the body and from the edge of the person."""
    body = seeing.body(f.on_green(figure))
    if body is None or min(body.points[i, 2] for i in (11, 13, 15)) < 0.5:
        raise f.Unclear("the arm that points is not clear")
    shoulder, elbow, hand = (tuple(map(float, body.points[i, :2])) for i in (11, 13, 15))
    solid = figure[..., 3] > 127
    ends = [next((b for a, b in f._runs(solid[y]) if a <= shoulder[0] < b), 0) for y in range(f.SIDE)]  # where the body ends at the right; with the sleeve as long as both are one
    far = elbow[0] - 0.03 * f.SIDE
    pit = next((y for y in range(int(0.9 * f.SIDE), int(shoulder[1]), -1) if ends[y] > far), 0)  # from below: the last row in which they are one
    if not pit or pit > 0.88 * f.SIDE:
        raise f.Unclear("the arm that points lies on the body")
    return f.Arm(shoulder, elbow, hand, finger(figure)[0], float(np.median(ends[pit + 3:pit + 30])), float(pit))


def _round_sleeve(figure: np.ndarray) -> np.ndarray:
    """The photo ends in the middle of the sleeve of the other arm, in a straight line. The sleeve gets the edge of a hanging arm: narrow at the shoulder, wide at the elbow,
    and a round shoulder."""
    solid = figure[..., 3] > 127
    first = int(np.flatnonzero(solid.any(axis=0))[0])
    rows = np.flatnonzero(solid[:, first:first + 5].any(axis=1))
    if len(rows) < 0.2 * f.SIDE:
        return figure  # it is whole
    y, x = np.mgrid[:f.SIDE, :f.SIDE]
    edge = first + 0.035 * f.SIDE * (1 - f._soft((y - rows[0]) / (0.36 * f.SIDE)))
    out = figure.copy()
    out[..., 3] = (out[..., 3] * np.where(y >= rows[0] - 0.06 * f.SIDE, np.clip(x - edge, 0, 1), 1)).round()
    high, low, wide = max(0, int(rows[0] - 0.14 * f.SIDE)), int(rows[0] + 0.2 * f.SIDE), int(first + 0.3 * f.SIDE)
    part, round_ = out[high:low, :wide, 3], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * SHOULDER + 1,) * 2)
    more = cv2.copyMakeBorder(part, *(2 * SHOULDER,) * 4, cv2.BORDER_REPLICATE)
    more[:, :2 * SHOULDER] = 0  # only at the left there is really an end
    part[:] = np.minimum(part, cv2.GaussianBlur(cv2.morphologyEx(more, cv2.MORPH_OPEN, round_), (0, 0), 1)[2 * SHOULDER:-2 * SHOULDER, 2 * SHOULDER:-2 * SHOULDER])
    return out


def with_stylus(figure: np.ndarray) -> np.ndarray:
    """A white stylus in the other hand, the one at the belly: it looks out of the fist, up and to the middle. Roughly: the picture model makes it real."""
    colour = f._apart(cv2.GaussianBlur(figure[..., :3], (0, 0), 1.5).astype(np.float32), f.tone(figure, skin=True))
    skin = ((colour < 0.2) & (figure[..., 3] > 127)).astype(np.uint8)
    skin[:int(0.75 * f.SIDE)] = 0
    count, names, of, middles = cv2.connectedComponentsWithStats(cv2.morphologyEx(skin, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)))
    if count < 2 or of[1:, cv2.CC_STAT_AREA].max() < 0.002 * f.SIDE ** 2:
        raise f.Unclear("the hand at the belly is not clear")
    fist = 1 + int(np.argmax(of[1:, cv2.CC_STAT_AREA]))
    along, hand = np.array((-0.3, -0.954)), middles[fist] + (-0.01 * f.SIDE, 0)
    across, end, tip = np.array((along[1], -along[0])), hand, hand + along * 0.15 * f.SIDE

    def shape(wide: float) -> np.ndarray:
        points = [end - across * wide, tip - along * 16 - across * wide, tip - across, tip + across, tip - along * 16 + across * wide, end + across * wide]
        return np.zeros(figure.shape[:2], np.float32) + cv2.fillPoly(np.zeros(figure.shape[:2], np.uint8), [np.round(np.array(points) * 8).astype(np.int32)], 255, cv2.LINE_AA, 3) / 255
    behind = (cv2.dilate((names == fist).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) | (figure[..., 3] < 128)  # the fingers are in front of it
    mask, light = (np.where(behind, 0, shape(wide))[..., None] for wide in (4.5, 2.5))
    return np.dstack([figure[..., :3] * (1 - mask) + (200 + 42 * light) * mask, figure[..., 3:]]).round().astype(np.uint8)
