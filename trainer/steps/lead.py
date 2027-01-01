"""A leading film: a real adult makes a large movement (turning to the board, raising the arm, pointing), and the avatar follows it (steps/clips_led_program.py, VACE).

Nothing of that person goes anywhere: on this PC their joints are read from the film (MediaPipe, the small networks of the checks), and only these points are kept and travel. For a
clip they are laid onto the avatar: as large as the avatar, at the avatar's place, and at the first and the last picture exactly on his two poses. Then they are drawn as the
coloured sticks that VACE knows. Never tried with the real model: whether the movement looks better than one without a leader, nobody knows yet."""
from __future__ import annotations

import colorsys
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..checks import seeing
from ..settings import no_window
from ..video import cv2

SIDE, RATE, LONGEST = 640, 16, 8  # the film as it is looked at: pixels, pictures a second (as the video model), seconds
LOST = 0.2  # so many pictures without a whole person are filled from their neighbours
SEEN = (11, 12, 23, 24)  # shoulders and hips: without them nobody can lay the points onto the avatar
JOINTS = 33
# MediaPipe's points in the order of OpenPose, which VACE learned; -1 is the neck, between the shoulders
OPENPOSE = (0, -1, 12, 14, 16, 11, 13, 15, 24, 26, 28, 23, 25, 27, 5, 2, 8, 7)
LIMBS = ((1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16), (0, 15), (15, 17))
COLOURS = ((255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255),
           (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85))
FINGERS = tuple((0 if n % 4 == 1 else n - 1, n) for n in range(1, 21))  # each finger from the wrist
WRISTS = (15, 16)


class Unfit(ValueError):
    """In one sentence, why this film cannot lead."""


# --- from the film to the points, once, on this PC ---
def pictures(film: Path) -> np.ndarray:
    """Number x side x side x 3: 16 a second, whole, with black beside it."""
    fit = f"fps={RATE},scale={SIDE}:{SIDE}:force_original_aspect_ratio=decrease,pad={SIDE}:{SIDE}:(ow-iw)/2:(oh-ih)/2"
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-t", str(LONGEST + 1), "-i", str(film), "-an", "-vf", fit, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdin=subprocess.DEVNULL, capture_output=True, creationflags=no_window())
    if done.returncode or len(done.stdout) < SIDE * SIDE * 3:
        raise Unfit("This is not a film that can be read.")
    return np.frombuffer(done.stdout, np.uint8).reshape(-1, SIDE, SIDE, 3)


def read(film: Path) -> dict:
    """{"points": number x 33 x 3 (x and y as shares of the side, and how sure), "hands": for each picture its hands, 21 x 2 each}."""
    shown = pictures(film)
    if not 1 <= len(shown) / RATE <= LONGEST:
        raise Unfit(f"The film is {len(shown) / RATE:.1f} seconds long. It needs 1 to {LONGEST} seconds: only this one movement.")
    for n in np.linspace(0, len(shown) - 1, 5).astype(int):
        if len(seeing.faces(Image.fromarray(shown[n])) or ()) > 1:
            raise Unfit("There is more than one person in the film.")
    points, hands = [], []
    for picture in map(Image.fromarray, shown):
        body = seeing.body(picture)
        whole = body is not None and min(body.points[list(SEEN), 2]) > 0.5
        points.append(np.column_stack([body.points[:JOINTS, :2] / SIDE, body.points[:JOINTS, 2]]) if whole else None)
        hands.append([(hand / SIDE) for hand in seeing.hands(picture) or ()] if whole else [])
    there = [n for n, p in enumerate(points) if p is not None]
    if len(there) < (1 - LOST) * len(points):
        raise Unfit(f"Shoulders and hips of one person are not seen in {len(points) - len(there)} of {len(points)} pictures. Film them from the knees up, in front of a plain wall, in good light.")
    filled = np.stack([[np.interp(range(len(points)), there, [points[n][j, k] for n in there]) for k in range(3)] for j in range(JOINTS)])  # joints x 3 x pictures
    return {"points": filled.transpose(2, 0, 1).round(4).tolist(), "hands": [[h.round(4).tolist() for h in found] for found in hands]}


# --- from the points to the sticks of one clip ---
def _middle(points: np.ndarray, *which: int) -> np.ndarray:
    return points[list(which), :2].mean(0)


def _frame(points: np.ndarray) -> tuple[np.ndarray, float]:
    """Where somebody stands and how large they are: the middle of the hips, and from there to the middle of the shoulders."""
    hips = _middle(points, 23, 24)
    return hips, max(1e-3, float(np.linalg.norm(_middle(points, 11, 12) - hips)))


def fitted(lead: dict, first: np.ndarray, last: np.ndarray, many: int) -> tuple[np.ndarray, list[list[np.ndarray]]]:
    """The points of the leader for `many` pictures, on the avatar: `first` and `last` are his own 33 points in the two poses, as shares of the side. At both ends every joint
    lies exactly on him; in the first and the last quarter it goes over to the leader, who has other arms."""
    points, times = np.asarray(lead["points"], float), np.linspace(0, len(lead["points"]) - 1, many)
    low, part = np.floor(times).astype(int), (times % 1)[:, None, None]
    way = points[low] * (1 - part) + points[np.minimum(low + 1, len(points) - 1)] * part
    (at_0, size_0), (at_1, size_1), (own_0, high_0), (own_1, high_1) = map(_frame, (way[0], way[-1], first, last))
    t = np.linspace(0, 1, many)
    size, move_from, move_to = high_0 / size_0 * (1 - t) + high_1 / size_1 * t, at_0 * (1 - t)[:, None] + at_1 * t[:, None], own_0 * (1 - t)[:, None] + own_1 * t[:, None]
    lay = lambda p, n: (p - move_from[n]) * size[n] + move_to[n]  # noqa: E731
    out = way.copy()
    for n in range(many):
        out[n, :, :2] = lay(way[n, :, :2], n)
    for end, own, near in ((0, first, np.clip(1 - 4 * t, 0, 1)), (-1, last, np.clip(4 * t - 3, 0, 1))):
        out[:, :, :2] += near[:, None, None] * (own[:JOINTS, :2] - out[end, :, :2])
    hands = [[lay(np.asarray(h, float), n) for h in lead["hands"][round(float(times[n]))]] for n in range(many)]
    for n, found in enumerate(hands):  # each hand hangs on its wrist, also where the wrist was moved onto the avatar
        for i, h in enumerate(found):
            wrist = min((out[n, w, :2] - h[0] for w in WRISTS), key=np.linalg.norm)
            found[i] = h + wrist
    return out, hands


def drawn(points: np.ndarray, hands: list[np.ndarray], side: int) -> np.ndarray:
    """One picture of coloured sticks on black, as OpenPose draws them."""
    picture, wide = np.zeros((side, side, 3), np.uint8), max(2, round(side / 128))
    body = [(*((_middle(points, 11, 12) if i < 0 else points[i, :2]) * side), float(min(points[11, 2], points[12, 2]) if i < 0 else points[i, 2])) for i in OPENPOSE]
    for (a, b), colour in zip(LIMBS, COLOURS):
        if min(body[a][2], body[b][2]) > 0.3:
            (x0, y0, _), (x1, y1, _) = body[a], body[b]
            stick = cv2.ellipse2Poly((int((x0 + x1) / 2), int((y0 + y1) / 2)), (int(np.hypot(x1 - x0, y1 - y0) / 2), wide), int(np.degrees(np.arctan2(y1 - y0, x1 - x0))), 0, 360, 1)
            cv2.fillConvexPoly(picture, stick, colour)
    picture = (picture * 0.6).astype(np.uint8)
    for (x, y, sure), colour in zip(body, COLOURS):
        if sure > 0.3:
            cv2.circle(picture, (int(x), int(y)), wide, colour, -1)
    for hand in hands:
        at = [(int(x * side), int(y * side)) for x, y in hand]
        for n, (a, b) in enumerate(FINGERS):
            cv2.line(picture, at[a], at[b], tuple(int(255 * c) for c in colorsys.hsv_to_rgb(n / len(FINGERS), 1, 1)), max(1, wide // 2), cv2.LINE_AA)
        for p in at:
            cv2.circle(picture, p, max(1, wide // 2), (0, 0, 255), -1)
    return picture


def sticks(lead: dict, first: Path, last: Path, many: int, side: int) -> np.ndarray:
    """number x side x side x 3 for one clip. The avatar's own points come from his two poses."""
    own = []
    for file in (first, last):
        with Image.open(file) as p:
            cut = p.convert("RGBA")
        wall = Image.new("RGBA", cut.size, (0, 0xB1, 0x40, 255))
        wall.alpha_composite(cut)
        body = seeing.body(wall.convert("RGB"))
        if body is None:
            raise Unfit("The joints of the avatar are not found in his pose: this movement cannot be led.")
        own.append(np.column_stack([body.points[:JOINTS, :2] / cut.width, body.points[:JOINTS, 2]]))
    points, hands = fitted(lead, *own, many)
    return np.stack([drawn(p, h, side) for p, h in zip(points, hands)])


def reaches(shown: np.ndarray) -> list[int]:
    """Left, top, right, bottom of everything that is drawn: so the clip gets room for an arm that is in neither of the two poses."""
    used = shown.any((0, 3))
    rows, columns = np.flatnonzero(used.any(1)), np.flatnonzero(used.any(0))
    return [int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1] if len(rows) else [0, 0, 0, 0]
