"""What the small networks see in a picture: faces (YuNet, SFace and the face mesh of MediaPipe), the body (MediaPipe pose) and hands (MediaPipe palm and hand).

Everything runs with OpenCV on the processor. The steps before and after the MediaPipe networks follow the examples of opencv_zoo (Apache 2.0), made short:
one affine warp into the network and its inverse back. The Python package of MediaPipe is not used: Windows may block its library (Smart App Control
did so on the laptop), and OpenCV is there anyway. Each network is loaded once and used by one thread at a time.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from functools import cache
from threading import Lock

import numpy as np
from PIL import Image

from ..small_models import file

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402

cv2.setNumThreads(max(1, (os.cpu_count() or 2) // 2))  # half of the processors: the pages, the service and the worker go on beside a check

FACES, PRINTS, MESH = "face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx", "face_landmarks_detector.tflite"
PERSON, POSE = "person_detection_mediapipe_2023mar.onnx", "pose_estimation_mediapipe_2023mar.onnx"
PALM, HAND = "palm_detection_mediapipe_2023feb.onnx", "handpose_estimation_mediapipe_2023feb.onnx"


@dataclass
class Face:
    row: np.ndarray
    """The 15 numbers of YuNet in pixels of the picture: box x, y, w, h; right eye, left eye, nose, mouth right, mouth left (x, y each); score."""

    @property
    def height(self) -> float:
        return float(self.row[3])


@dataclass
class Body:
    points: np.ndarray
    """39 points of MediaPipe pose: x and y in pixels of the picture, then visibility 0 to 1. 0 nose, 7 and 8 ears, 11 and 12 shoulders, 23 and 24 hips, 27 and 28 feet."""

    def x(self, i: int) -> float:
        return float(self.points[i, 0])

    def y(self, i: int) -> float:
        return float(self.points[i, 1])


# --- the networks, once each ---
OPENING = Lock()


def _loaded(name: str):
    """The network, or None while its file is missing. Each file is loaded once; the folder of models may change (in the tests)."""
    path = file(name)
    if not path:
        return None
    with OPENING:  # several photos are checked side by side, and OpenCV cannot read two networks at the same moment
        return _opened(name, str(path))


@cache
def _opened(name: str, path: str):
    if name == FACES:
        net = cv2.FaceDetectorYN.create(str(path), "", (640, 640), 0.6)  # a fixed input of 640 x 640, faces between 10 and 300 pixels
    elif name == PRINTS:
        net = cv2.FaceRecognizerSF.create(str(path), "")
    elif name.endswith(".tflite"):
        net = cv2.dnn.readNetFromTFLite(str(path))
    else:
        net = cv2.dnn.readNetFromONNX(str(path))
    return net, Lock()


def ready(*names: str) -> bool:
    return all(_loaded(n) for n in names)


def _forward(name: str, blob: np.ndarray) -> list[np.ndarray]:
    net, lock = _loaded(name)
    with lock:
        net.setInput(blob)
        return list(net.forward(net.getUnconnectedOutLayersNames()))


def _sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(np.asarray(x, np.float64), -100, 100)))


# --- faces ---
def faces(picture: Image.Image) -> list[Face] | None:
    """All faces, the surest first. The search runs on a copy of at most 640 pixels: so it does not see faces in hands and ears. None: YuNet is missing."""
    if not ready(FACES):
        return None
    small = picture.copy()
    small.thumbnail((640, 640))
    square = np.zeros((640, 640, 3), np.uint8)
    square[: small.height, : small.width] = np.asarray(small)[..., ::-1]
    net, lock = _loaded(FACES)
    with lock:
        found = net.detect(square)[1]
    if found is None:
        return []
    found = found.copy()
    found[:, :14] *= picture.width / small.width
    first, *others = (Face(row) for row in sorted(found, key=lambda r: -r[14]))
    return [first, *(face for face in others if not _ear(face, first))]


def _ear(face: Face, of: Face) -> bool:
    """From the side a large ear looks a little like a face: it is much smaller than the real one, touches it, and the network is not sure of it."""
    (x, y, w, h), (fx, fy, fw, fh), more = face.row[:4], of.row[:4], 0.1 * of.row[2]
    return face.row[14] < 0.8 and h < 0.5 * fh and x < fx + fw + more and x + w > fx - more and y > fy and y + h < fy + fh


def face_print(picture: Image.Image, face: Face) -> np.ndarray | None:
    """SFace: 128 numbers for this face. Two prints of one person have a cosine of about 0.4 and more."""
    if not ready(PRINTS):
        return None
    net, lock = _loaded(PRINTS)
    bgr = np.ascontiguousarray(np.asarray(picture)[..., ::-1])
    with lock:
        return net.feature(net.alignCrop(bgr, face.row)).copy()


def same(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a.ravel(), b.ravel()
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def mesh(picture: Image.Image, face: Face) -> tuple[np.ndarray, float] | None:
    """The face mesh of MediaPipe: 468 points (x and y in pixels of the picture, and the depth), and how sure it is that it sees a face at all, 0 to 1.
    From 135 degrees and from behind that is near 0. None: the mesh is missing."""
    if not ready(MESH):
        return None
    x, y, w, h = face.row[:4]
    side = max(w, h) * 1.5
    k = 256 / side
    warp = np.float32([[k, 0, 128 - (x + w / 2) * k], [0, k, 128 - (y + h / 2) * k]])
    crop = cv2.warpAffine(np.asarray(picture), warp, (256, 256), borderMode=cv2.BORDER_REPLICATE)
    out = sorted(_forward(MESH, np.transpose(crop.astype(np.float32) / 255, (2, 0, 1))[None]), key=lambda o: -o.size)
    points = out[0].reshape(-1, 3) / k
    points[:, 0] += x + w / 2 - 128 / k
    points[:, 1] += y + h / 2 - 128 / k
    return points, float(_sigmoid(out[1].ravel()[0]))


def turn(picture: Image.Image, face: Face) -> tuple[float, float] | None:
    """Degrees to the side to which the face looks, negative to the left of the picture, and how sure the mesh is. None: the mesh is missing."""
    found = mesh(picture, face)
    if found is None:
        return None
    a, b = found[0][234], found[0][454]  # the cheek on the left of the picture, the one on the right
    return math.degrees(math.atan2(b[2] - a[2], b[0] - a[0])), found[1]


# --- body ---
def _anchors(layers: tuple[tuple[int, int], ...]) -> np.ndarray:
    """The centres of the boxes of MediaPipe's detectors: for each grid, each cell, so many times."""
    return np.array([((x + 0.5) / grid, (y + 0.5) / grid) for grid, times in layers for y in range(grid) for x in range(grid) for _ in range(times)], np.float32)


PERSON_ANCHORS, PALM_ANCHORS = _anchors(((28, 2), (14, 2), (7, 6))), _anchors(((24, 2), (12, 6)))


def _detect(name: str, rgb: np.ndarray, size: int, anchors: np.ndarray, sure: float, minus_one: bool) -> list[tuple[float, np.ndarray]]:
    """MediaPipe's detectors: (score, points in pixels of the picture). The picture is made square with black borders."""
    h, w = rgb.shape[:2]
    k = size / max(h, w)
    small = cv2.resize(rgb, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA)
    left, top = (size - small.shape[1]) // 2, (size - small.shape[0]) // 2
    square = np.zeros((size, size, 3), np.float32)  # the border is 0 after the scaling, as in opencv_zoo
    square[top: top + small.shape[0], left: left + small.shape[1]] = small / 127.5 - 1 if minus_one else small / 255
    blob = np.transpose(square, (2, 0, 1))[None] if minus_one else square[None]
    boxes, scores = sorted(_forward(name, blob), key=lambda o: o.shape[-1] == 1)
    scores, boxes = _sigmoid(scores[0, :, 0]), boxes[0]
    centre = boxes[:, :2] / size + anchors
    half = boxes[:, 2:4] / size / 2
    rects = np.concatenate([centre - half, 2 * half], axis=1) * size
    keep = cv2.dnn.NMSBoxes(rects.tolist(), scores.tolist(), sure, 0.3)
    found = []
    for i in np.ravel(keep):
        points = (boxes[i, 4:].reshape(-1, 2) / size + anchors[i]) * size
        box = np.array([centre[i] - half[i], centre[i] + half[i]]) * size
        found.append((float(scores[i]), (np.vstack([box, points]) - [left, top]) / k))  # the two corners first, then the points
    return sorted(found, key=lambda f: -f[0])


def _up(base: np.ndarray, toward: np.ndarray) -> float:
    """Degrees that turn the line from `base` to `toward` upright."""
    return math.degrees(math.pi / 2 - math.atan2(-(toward[1] - base[1]), toward[0] - base[0]))


def _into(rgb: np.ndarray, centre, angle: float, side: float, size: int) -> tuple[np.ndarray, np.ndarray]:
    """The turned square around `centre` with `side` pixels, as `size` x `size`. Also the warp back."""
    warp = cv2.getRotationMatrix2D((float(centre[0]), float(centre[1])), angle, size / side)
    warp[:, 2] += size / 2 - np.asarray(centre, np.float64)
    return cv2.warpAffine(rgb, warp, (size, size), flags=cv2.INTER_AREA), cv2.invertAffineTransform(warp)


def _back(points: np.ndarray, warp: np.ndarray) -> np.ndarray:
    return points @ warp[:, :2].T + warp[:, 2]


def body(picture: Image.Image) -> Body | None:
    """The body of the surest person, or None: nobody, or the networks are missing."""
    if not ready(PERSON, POSE):
        return None
    rgb = np.asarray(picture)
    people = _detect(PERSON, rgb, 224, PERSON_ANCHORS, 0.5, True)
    if not people:
        return None
    hips, top = people[0][1][2], people[0][1][3]  # the middle of the hips, and a point that shows the size of the whole body
    crop, warp = _into(rgb, hips, _up(hips, top), 2 * float(np.linalg.norm(top - hips)), 256)
    out = {o.size: o for o in _forward(POSE, (crop.astype(np.float32) / 255)[None])}
    if float(out[1].ravel()[0]) < 0.5:
        return None
    points = out[195].reshape(39, 5)
    return Body(np.column_stack([_back(points[:, :2], warp), _sigmoid(points[:, 3])]))


# --- hands ---
def hands(picture: Image.Image) -> list[np.ndarray] | None:
    """The 21 points of each hand, x and y in pixels of the picture. A palm alone does not count: the hand network has to be sure of it. None: the networks are missing."""
    if not ready(PALM, HAND):
        return None
    rgb, sure_ones = np.asarray(picture), []
    for _, found in _detect(PALM, rgb, 192, PALM_ANCHORS, 0.6, False):
        box, points = found[:2], found[2:]
        angle = _up(points[0], points[2])  # from the wrist to the middle finger
        turned = _back(points, cv2.getRotationMatrix2D((0, 0), angle, 1.0))
        low, high = turned.min(axis=0), turned.max(axis=0)
        size = high - low
        centre = (low + high) / 2 + [0, -0.4 * size[1]]  # the fingers are above the palm
        warp_back = cv2.invertAffineTransform(cv2.getRotationMatrix2D((0, 0), angle, 1.0))
        crop, back = _into(rgb, _back(centre[None], warp_back)[0], angle, 3 * float(size.max()), 224)
        points, sure, *_ = _forward(HAND, (crop.astype(np.float32) / 255)[None])  # 21 points, how sure, which hand, the points in metres
        if float(sure.ravel()[0]) >= 0.8:
            sure_ones.append(_back(points.reshape(21, 3)[:, :2], back))
    return sure_ones
