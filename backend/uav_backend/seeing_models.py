"""The five small networks with which the browser of a visitor looks at the visitor's own camera picture (frontend/src/seeing). They run there, never here.

- faces: YuNet (OpenCV Zoo, MIT): where a face is, and five points of it (eyes, tip of the nose, corners of the mouth).
- mesh: the face mesh of MediaPipe (Google, Apache-2.0): 478 points of one face. From them come nod, shake and surprise. It knows nobody.
- moves: the network of the movements ("blendshapes") of MediaPipe (Google, Apache-2.0): from 146 of these points, how far 52 small movements of a face have gone. Read for a smile.
- things: NanoDet-Plus-m 1.5x (OpenCV Zoo, Apache-2.0): 80 everyday things, of which only a person, a phone and a cup are read.
- arms: the pose network of MediaPipe (OpenCV Zoo, Apache-2.0): whether a hand is up.

None of them makes a print of a face, and there is none here that could: who somebody is stays unknown.

The files are never in git. This server gives them to the page only while SEES=1, and only if every byte is the expected one. `python -m uav_backend.seeing_models FOLDER`
puts them into the folder from the files in FOLDER (those of the Avatar Trainer and of the school camera). Nothing is loaded from the internet.
The two of MediaPipe come as files of TensorFlow Lite, which the browser cannot run with the engine we have: `mesh_as_onnx` and `moves_as_onnx` write the same networks, with the
same numbers, as ONNX. That is the only change, and the licence wants it to be said. Both lie in Google's `face_landmarker.task` too, which is a zip: that is read as well.
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Model:
    file: str
    sha256: str
    size: int
    licence: str


MODELS = {
    "faces": Model("face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", 232589, "MIT"),
    "mesh": Model("face_landmarks_mediapipe.onnx", "c2e2f4994adcfd10869a6ed401edd0ceeed9d063116430e55c519fec3bac48be", 2435839, "Apache-2.0"),
    "moves": Model("face_movements_mediapipe.onnx", "9f3c8cb850eb9761422a60aab7edf938c54b0951e3a0643f2c243d13cc6c469e", 910820, "Apache-2.0"),
    "things": Model("object_detection_nanodet_2022nov.onnx", "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186", 3800954, "Apache-2.0"),
    "arms": Model("pose_estimation_mediapipe_2023mar.onnx", "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f", 5557238, "Apache-2.0"),
}
MESH_SOURCE = Model("face_landmarks_detector.tflite", "c7d54204ce0448474c7f3fa9af494787c0965cbdd6f20fc72867e43046bd43d5", 2553590, "Apache-2.0")
MOVES_SOURCE = Model("face_blendshapes.tflite", "4f36dded049db18d76048567439b2a7f58f1daabc00d78bfe8f3ad396a2d2082", 955312, "Apache-2.0")
TASK = "face_landmarker.task"  # of Google: a zip with both of these in it
_checked: dict[Path, tuple[float, bool]] = {}


def folder() -> Path:
    """The folder of the school camera on this PC, or the one that SEES_MODELS names."""
    return Path(os.environ.get("SEES_MODELS") or Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "UAvatar-school" / "camera-models")


def good(model: Model, file: Path) -> bool:
    """The file is there, and every byte is the expected one. Looked at once for each change of the file."""
    try:
        stamp = file.stat().st_mtime
    except OSError:
        return False
    if _checked.get(file, (None, False))[0] != stamp:
        _checked[file] = (stamp, hashlib.sha256(file.read_bytes()).hexdigest() == model.sha256)
    return _checked[file][1]


def read(name: str) -> bytes | None:
    """One of the files for the page. None: no such name, or not (exactly) there."""
    model = MODELS.get(name)
    file = folder() / model.file if model else None
    return file.read_bytes() if model and file and good(model, file) else None


def ready() -> bool:
    return all(good(m, folder() / m.file) for m in MODELS.values())


def _from(source: Path, asked: Model) -> bytes:
    """The bytes of a file in this folder, or of the same file within Google's task file there; only the expected ones."""
    if good(asked, source / asked.file):
        return (source / asked.file).read_bytes()
    if (source / TASK).is_file():
        with zipfile.ZipFile(source / TASK) as z:
            if asked.file in z.namelist() and z.getinfo(asked.file).file_size == asked.size and hashlib.sha256(data := z.read(asked.file)).hexdigest() == asked.sha256:
                return data
    raise SystemExit(f"{asked.file} is not in {source}, or it is not the expected file.")


def prepare(source: Path) -> list[str]:
    """Puts what is missing into the folder, from files that are on this PC. Each is checked before and after."""
    done, to = [], folder()
    to.mkdir(parents=True, exist_ok=True)
    for name, model in MODELS.items():
        if good(model, to / model.file):
            continue
        asked, turned = {"mesh": (MESH_SOURCE, mesh_as_onnx), "moves": (MOVES_SOURCE, moves_as_onnx)}.get(name, (model, bytes))
        data = turned(_from(source, asked))
        if hashlib.sha256(data).hexdigest() != model.sha256:
            raise SystemExit(f"{model.file} did not become the expected file. It was not kept.")
        part = to / (model.file + ".part")
        part.write_bytes(data)
        part.replace(to / model.file)
        done.append(model.file)
    return done


# --- the same network in another file format ---
class _Table:
    """A table of a FlatBuffers file, read with nothing but struct."""

    def __init__(self, data: bytes, at: int):
        self.data, self.at = data, at
        self.v = at - struct.unpack_from("<i", data, at)[0]

    def _field(self, i: int) -> int:
        size = struct.unpack_from("<H", self.data, self.v)[0]
        off = struct.unpack_from("<H", self.data, self.v + 4 + 2 * i)[0] if 4 + 2 * i < size else 0
        return self.at + off if off else 0

    def number(self, i: int, kind: str) -> int:
        p = self._field(i)
        return struct.unpack_from("<" + kind, self.data, p)[0] if p else 0

    def _jump(self, i: int) -> int:
        p = self._field(i)
        return p + struct.unpack_from("<I", self.data, p)[0] if p else 0

    def table(self, i: int) -> "_Table":
        return _Table(self.data, self._jump(i))

    def ints(self, i: int) -> list[int]:
        p = self._jump(i)
        return list(struct.unpack_from(f"<{struct.unpack_from('<I', self.data, p)[0]}i", self.data, p + 4)) if p else []

    def raw(self, i: int) -> bytes:
        p = self._jump(i)
        return self.data[p + 4: p + 4 + struct.unpack_from("<I", self.data, p)[0]] if p else b""

    def tables(self, i: int) -> list["_Table"]:
        p = self._jump(i)
        n = struct.unpack_from("<I", self.data, p)[0] if p else 0
        return [_Table(self.data, p + 4 + 4 * k + struct.unpack_from("<I", self.data, p + 4 + 4 * k)[0]) for k in range(n)]


def _number(n: int) -> bytes:
    n &= (1 << 64) - 1  # a number below 0 is written as its complement
    out = bytearray()
    while True:
        n, low = n >> 7, n & 127
        out.append(low | (128 if n else 0))
        if not n:
            return bytes(out)


def _put(field: int, value: int | str | bytes) -> bytes:
    """One field of a protobuf message."""
    if isinstance(value, int):
        return _number(field << 3) + _number(value)
    value = value.encode() if isinstance(value, str) else value
    return _number(field << 3 | 2) + _number(len(value)) + value


CONV, DEPTHWISE, ADD, PRELU, PAD, POOL, SIGMOID, RESHAPE, WIDEN = 3, 4, 0, 54, 34, 17, 14, 22, 6
TWO = {0: "Add", 18: "Mul", 41: "Sub", 42: "Div"}
ONE = {14: "Sigmoid", 59: "Neg", 75: "Sqrt"}
JOIN, TURN, MEAN, PIECE, TOTAL, ROOT_BELOW, DIFFERENCE = 2, 39, 40, 45, 74, 76, 99
FLOAT, INT64, HALF = 1, 7, 10


def _opened(tflite: bytes):
    """What both conversions need: the operators of the file, a reader of its numbers, and a writer of ONNX nodes."""
    import numpy as np

    model = _Table(tflite, struct.unpack_from("<I", tflite, 0)[0])
    kinds = [max(k.number(0, "b"), k.number(3, "i")) for k in model.tables(1)]
    graph, buffers = model.tables(2)[0], model.tables(4)
    tensors, nodes, constants = graph.tables(0), [], []
    shape = lambda i: tensors[i].ints(0)  # noqa: E731

    def numbers(i: int, kind=np.float16):
        """The numbers of a constant. The weights are kept in half precision, before an operator that widens them."""
        return np.frombuffer(buffers[tensors[i].number(2, "I")].raw(0), kind).reshape(shape(i))

    def constant(name: str, data) -> str:
        kind = {np.dtype(np.float16): HALF, np.dtype(np.int64): INT64}[data.dtype]
        constants.append(_put(5, b"".join(_put(1, int(d)) for d in data.shape) + _put(2, kind) + _put(8, name) + _put(9, data.tobytes())))
        return name

    def node(kind: str, takes: list[str], gives: str, **how: int | list[int]) -> str:
        said = b""
        for name, value in how.items():
            many = isinstance(value, list)
            said += _put(5, _put(1, name) + (b"".join(_put(8, v) for v in value) if many else _put(3, value)) + _put(20, 7 if many else 2))
        nodes.append(_put(1, b"".join(_put(1, t) for t in takes) + _put(2, gives) + _put(3, gives) + _put(4, kind) + said))
        return gives

    def wide(name: str, data) -> str:
        return node("Cast", [constant(name + "h", np.ascontiguousarray(data))], name, to=FLOAT)

    def whole(name: str, note: str, takes: dict[str, list[int]], gives: dict[str, list[int]]) -> bytes:
        value = lambda n, dims: _put(1, n) + _put(2, _put(1, _put(1, FLOAT) + _put(2, b"".join(_put(1, _put(1, d)) for d in dims))))  # noqa: E731
        inner = b"".join(nodes) + _put(2, name) + b"".join(constants) + b"".join(_put(11, value(*v)) for v in takes.items()) + b"".join(_put(12, value(*v)) for v in gives.items())
        return _put(1, 8) + _put(2, "uav_backend.seeing_models") + _put(6, note + " Changed by UAvatar: written as ONNX, nothing else.") + _put(7, inner) + _put(8, _put(1, "") + _put(2, 17))

    return graph, kinds, shape, numbers, constant, node, wide, whole


def mesh_as_onnx(tflite: bytes) -> bytes:
    """The face mesh as ONNX (opset 17): one input "picture" [1, 256, 256, 3], RGB from 0 to 1; outputs "points" (478 times x, y, depth, in pixels of these 256) and
    "face" (above 0: there is a face at all). Only the nine kinds of operators of this network are known here; the numbers stay as they are, in half precision."""
    import numpy as np

    graph, kinds, shape, half, constant, node, wide, whole = _opened(tflite)
    made: dict[int, str | int] = {}

    def pads(size: list[int], window: tuple[int, int], step: tuple[int, int], kind: int) -> list[int]:
        """"Same" of TensorFlow: the picture keeps its size, and an odd border goes to the right and below."""
        if kind:
            return [0, 0, 0, 0]
        both = [max((-(-size[k + 1] // step[k]) - 1) * step[k] + window[k] - size[k + 1], 0) for k in (0, 1)]
        return [both[0] // 2, both[1] // 2, both[0] - both[0] // 2, both[1] - both[1] // 2]

    first, lasts = graph.ints(1)[0], graph.ints(2)
    made[first] = node("Transpose", ["picture"], "t", perm=[0, 3, 1, 2])
    for op in graph.tables(3):
        kind, takes, gives, how = kinds[op.number(0, "I")], op.ints(1), op.ints(2)[0], op.table(4) if op._field(4) else None
        out, a = f"n{gives}", made.get(takes[0], "")
        if kind == WIDEN:
            made[gives] = takes[0]  # its numbers; written where they are used, turned as that operator wants them
            continue
        if kind in (CONV, DEPTHWISE):
            deep, step = kind == DEPTHWISE, (how.number(2, "i"), how.number(1, "i"))
            w = half(made[takes[1]])
            w = w.transpose(3, 0, 1, 2) if deep else w.transpose(0, 3, 1, 2)  # out, in, height, width
            made[gives] = node("Conv", [a, wide(out + "w", w), wide(out + "b", half(made[takes[2]]))], out, kernel_shape=[int(x) for x in w.shape[2:]], strides=list(step),
                               pads=pads(shape(takes[0]), w.shape[2:], step, how.number(0, "b")), group=int(w.shape[0]) if deep else 1)
        elif kind == PRELU:
            made[gives] = node("PRelu", [a, wide(out + "s", half(made[takes[1]]).transpose(2, 0, 1))], out)
        elif kind == ADD:
            made[gives] = node("Add", [a, made[takes[1]]], out)
        elif kind == POOL:
            window, step = (how.number(4, "i"), how.number(3, "i")), (how.number(2, "i"), how.number(1, "i"))
            made[gives] = node("MaxPool", [a], out, kernel_shape=list(window), strides=list(step), pads=pads(shape(takes[0]), window, step, how.number(0, "b")))
        elif kind == PAD:
            rows = half(takes[1], np.int32)[[0, 3, 1, 2]]  # batch, channels, height, width
            made[gives] = node("Pad", [a, constant(out + "p", rows.T.reshape(-1).astype(np.int64))], out)
        elif kind == SIGMOID:
            made[gives] = node("Sigmoid", [a], out)
        elif kind == RESHAPE:
            made[gives] = a
        else:
            raise ValueError(f"An unknown operator: {kind}. This is not the file that was expected.")
    flat = constant("flat", np.array([1, -1], np.int64))
    sizes = {i: int(np.prod(shape(i))) for i in lasts}
    points = max(lasts, key=lambda i: sizes[i])
    face = next(i for i in lasts if i != points and len(shape(i)) == 4)  # the third output is not needed
    node("Reshape", [made[points], flat], "points")
    node("Reshape", [made[face], flat], "face")
    return whole("face mesh of MediaPipe", "The face mesh of MediaPipe (Google, Apache-2.0), face_landmarks_detector.tflite.", {"picture": [1, 256, 256, 3]}, {"points": [1, sizes[points]], "face": [1, 1]})


def moves_as_onnx(tflite: bytes) -> bytes:
    """The network of the movements as ONNX (opset 17): one input "points" [1, 146, 2] (x and y of 146 of the 478 points, in pixels of a square or of the picture: it
    centres and scales them itself); output "moves" [1, 52], each from 0 to 1. Every convolution of it has a window of one, so each is a product of two tables."""
    import numpy as np

    graph, kinds, shape, numbers, constant, node, wide, whole = _opened(tflite)
    made: dict[int, str] = {graph.ints(1)[0]: "points"}
    halves: dict[int, int] = {}  # a widened constant, and where its numbers lie

    def at(i: int) -> str:
        """The name of what comes in: made by an operator before, or a constant."""
        if i not in made:
            made[i] = wide(f"n{i}", numbers(halves[i]))
        return made[i]

    for op in graph.tables(3):
        kind, takes, gives, how = kinds[op.number(0, "I")], op.ints(1), op.ints(2)[0], op.table(4) if op._field(4) else None
        out = f"n{gives}"
        if kind == WIDEN:
            halves[gives] = takes[0]
        elif kind == CONV:
            w = numbers(halves[takes[1]])
            if w.shape[1:3] != (1, 1) or how.number(3, "b") not in (0, 1):
                raise ValueError("A convolution with a window. This is not the file that was expected.")
            act = how.number(3, "b")
            made[gives] = node("Add", [node("MatMul", [at(takes[0]), wide(out + "w", w[:, 0, 0, :].T)], out + "m"), at(takes[2])], out + ("a" if act else ""))
            made[gives] = node("Relu", [made[gives]], out) if act else made[gives]
        elif kind in TWO:
            made[gives] = node(TWO[kind], [at(takes[0]), at(takes[1])], out)
        elif kind in ONE:
            made[gives] = node(ONE[kind], [at(takes[0])], out)
        elif kind == ROOT_BELOW:
            made[gives] = node("Reciprocal", [node("Sqrt", [at(takes[0])], out + "r")], out)
        elif kind == DIFFERENCE:
            d = node("Sub", [at(takes[0]), at(takes[1])], out + "d")
            made[gives] = node("Mul", [d, d], out)
        elif kind == MEAN:
            made[gives] = node("ReduceMean", [at(takes[0])], out, axes=[int(x) for x in numbers(takes[1], np.int32).reshape(-1)])
        elif kind == TOTAL:
            made[gives] = node("ReduceSum", [at(takes[0]), constant(out + "x", numbers(takes[1], np.int32).reshape(-1).astype(np.int64))], out)
        elif kind == TURN:
            made[gives] = node("Transpose", [at(takes[0])], out, perm=[int(x) for x in numbers(takes[1], np.int32)])
        elif kind == JOIN:
            made[gives] = node("Concat", [at(i) for i in takes], out, axis=how.number(0, "i"))
        elif kind == RESHAPE:
            made[gives] = node("Reshape", [at(takes[0]), constant(out + "x", np.array(shape(gives), np.int64))], out)
        elif kind == PIECE:
            size = shape(takes[0])
            start, end, step = (numbers(i, np.int32).reshape(-1) for i in takes[1:4])
            start = [0 if how.number(0, "i") >> k & 1 else int(x) for k, x in enumerate(start)]
            end = [size[k] if how.number(1, "i") >> k & 1 else int(x) for k, x in enumerate(end)]
            if how.number(4, "i"):  # the last one only takes the outer bracket away
                made[gives] = made[takes[0]]
                continue
            made[gives] = node("Slice", [at(takes[0]), *(constant(out + n, np.array(v, np.int64)) for n, v in zip("seax", (start, end, range(len(size)), step)))], out)
        else:
            raise ValueError(f"An unknown operator: {kind}. This is not the file that was expected.")
    node("Reshape", [made[graph.ints(2)[0]], constant("flat", np.array([1, 52], np.int64))], "moves")
    return whole("movements of a face, MediaPipe", "The network of the blendshapes of MediaPipe (Google, Apache-2.0), face_blendshapes.tflite.", {"points": [1, 146, 2]}, {"moves": [1, 52]})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Use: python -m uav_backend.seeing_models FOLDER (where the files lie: those of the Avatar Trainer and of the school camera)")
    made_now = prepare(Path(sys.argv[1]))
    print(f"Made: {', '.join(made_now)}." if made_now else "All are there already.", f"Folder: {folder()}")
