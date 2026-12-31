"""Learned from our own questions: which prepared answer is meant.

talks.py compares words; people use other words. Here a small linear classifier learns from all the ways of asking that were written for the prepared answers, and from the
answers themselves, which words, pairs of words and pieces of words speak for which answer. It is trained on the laptop in one or two minutes, needs nothing but numpy, no download, no
graphics card and no request to anybody, and a question takes less than a millisecond. It writes nothing: it only helps to CHOOSE among answers that were approved before. When it is not sure it
says so, and the other ways decide as before.

    python -m uav_backend.learned <folder of the packs> spm uboss     learns, writes <folder>/learned.npz

Beside talks.json a pack may have `spoken.json` (id -> {"first": [...], "later": [...]}: more ways of asking, at the start and in the middle of a talk), `intro.json` (product -> the answer that opens it), and the folder `nothing.json`: questions that no answer fits. Without learned.npz all works as before.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
import zlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .hinglish import english
from .knowledge import Pack, plain
from .talks import _SMALL, _UNKNOWN, _stem

log = logging.getLogger("uavatar.learned")
SIZE = 1 << 15  # places for features; a feature finds its place by a checksum, so no list of words has to be kept
NOTHING, WHOSE = "nothing", "whose"
SHARP, NO_COUNT = 10.0, 0.15
STAY = 2.0  # how much more an answer about the thing that is talked about counts, when nothing is named
OPENINGS = ("tell me about {}", "what is {}", "what is {} exactly", "can you explain {} to me", "i want to know about {}", "{}", "please tell me something about {}", "give me an overview of {}", "do you know {}",
            "{} kya hai", "{} ke baare mein batao", "tell me about {} please")  # the answer that opens a product: `intro.json` (product -> id), or its first one
_KIND = {"w": 1.0, "p": 1.0, "f": 0.7, "a": 0.7, "s": 0.25, "b": 0.5, "c": 0.25}  # words, names, the kind of fact, what the talk is about, small words, pairs, pieces of words


def _names(packs: list[Pack]) -> tuple[re.Pattern, dict[str, str]]:
    called: dict[str, str] = {}
    for p in packs:
        for n, products in p.talks._called.items():
            called.setdefault(n, f"{p.name}:{min(products)}")
    return re.compile(rf"\b(?:{'|'.join(map(re.escape, sorted(called, key=len, reverse=True)))})(?:s)?\b" if called else r"(?!)"), called


class Reader:
    """A line -> its features, each with its weight."""

    def __init__(self, packs: list[Pack]):
        self.name, self.called = _names(packs)

    def __call__(self, text: str, around: str = "") -> Counter:
        t = _UNKNOWN.sub("unknown", self.name.sub(lambda m: f" {{{self.called.get(m[0]) or self.called.get(m[0].removesuffix('s'), '')}}} ", plain(english(text))))
        words = [x if x[0] == "{" else _stem(x) for x in t.split()]
        f = Counter(("p:" if x[0] == "{" else "s:" if x in _SMALL else "w:") + x for x in words)
        f.update(f"b:{a}_{b}" for a, b in zip(["<", *words], [*words, ">"]))
        for x in words:
            if x[0] != "{" and x not in _SMALL:
                f.update("c:" + f"<{x}>"[i:i + n] for n in (3, 4, 5) for i in range(len(x) + 3 - n))
        if around and not any(x[0] == "{" for x in words):
            f["a:" + around] = 1
        if kind := Pack.field(re.sub(r" *\{[^}]*\} *", " it ", t).strip()):  # "how long does it stay good" and "the expiry" are the same kind
            f["f:" + kind] = 1
        return f

    def named(self, text: str) -> set[str]:
        """The products (and companies) that a line names, as "pack:product"."""
        return {self.called.get(m[0]) or self.called.get(m[0].removesuffix("s"), "") for m in self.name.finditer(plain(english(text)))} - {""}


def _places(f: Counter) -> tuple[np.ndarray, np.ndarray]:
    return np.fromiter((zlib.crc32(k.encode()) % SIZE for k in f), np.int64, len(f)), np.fromiter((_KIND[k[0]] * c ** 0.5 for k, c in f.items()), np.float32, len(f))


@dataclass(frozen=True)
class Part:
    """One choice: a table of weights, features down, what can be chosen across (kept as bytes, a scale for each column)."""

    ids: list[str]
    weights: np.ndarray
    scale: np.ndarray
    rare: np.ndarray

    def score(self, at: np.ndarray, v: np.ndarray) -> np.ndarray:
        v = v * self.rare[at]
        norm = float(np.sqrt((v * v).sum()))
        return (self.weights[at].astype(np.float32) * (v / norm)[:, None]).sum(0) * self.scale * SHARP if norm else np.zeros(len(self.ids), np.float32)


def _shares(s: np.ndarray) -> np.ndarray:
    p = np.exp(s - s.max())
    return p / p.sum()


class Learned:
    """First whose question it is (one of the companies, or nobody's), then which of its answers."""

    def __init__(self, packs: list[Pack], parts: dict[str, Part]):
        self.read, self.parts = Reader(packs), parts
        self.gone, self.of = {}, {}  # answers that are not there any more; "pack:product" -> which answers are about it, or about what it belongs to
        for p in packs:
            ids, on = parts[p.name].ids, {}
            here = {t.id for t in p.talks.all} | {NOTHING}
            self.gone[p.name] = np.array([i not in here for i in ids])
            for t in p.talks.all:
                for x in {*t.about, *filter(None, [t.part_of]), *([w] if (w := p.talks.whole_of.get(t.about[0])) else [])}:
                    on.setdefault(x, {NOTHING}).add(t.id)
            self.of.update({f"{p.name}:{x}": np.array([i in some for i in ids]) for x, some in on.items() if x != "company"})
        self._found: dict[tuple[str, str], tuple[list[tuple[str, float]], dict[str, float]]] = {}

    @classmethod
    def load(cls, folder: str | Path, packs: list[Pack]) -> Learned | None:
        file = Path(folder) / "learned.npz"
        if not file.is_file():
            return None
        with np.load(file, allow_pickle=False) as d:
            if "made_for" not in d or str(d["made_for"]) != of(packs):
                log.warning("learned.npz was made for other answers; it is left out until it is made again")
                return None
            return cls(packs, {n: Part([str(x) for x in d[f"{n}.ids"]], d[f"{n}.weights"], d[f"{n}.scale"], d[f"{n}.rare"]) for n in (WHOSE, *(p.name for p in packs))})

    def ask(self, text: str, around: str = "", most: int = 5) -> list[tuple[str, float]]:
        """("pack/id", how sure) of the answers that fit, the best first; "nothing" when no answer fits."""
        return self._look(text, around)[0][:most]

    def house(self, text: str, around: str = "") -> dict[str, float]:
        """How much of what fits belongs to each company."""
        return self._look(text, around)[1]

    def _look(self, text: str, around: str) -> tuple[list[tuple[str, float]], dict[str, float]]:
        if (had := self._found.get((text, around))) is not None:
            return had
        at, v = _places(self.read(text, around))
        named = self.read.named(text)
        whose = self.parts[WHOSE].score(at, v)
        if houses := {x.split(":")[0] for x in named}:
            whose = whose - 8 * np.array([n not in houses and n != NOTHING for n in self.parts[WHOSE].ids])
        share = dict(zip(self.parts[WHOSE].ids, _shares(whose)))
        out, none = [], float(share.get(NOTHING, 0.0))
        for n, mine in share.items():
            if n == NOTHING or mine < 0.01:
                continue
            s = self.parts[n].score(at, v)
            s[self.gone[n]] = -np.inf
            if on := [self.of[x] for x in named if x.startswith(n + ":") and x in self.of]:
                s[~np.logical_or.reduce(on)] -= 8  # an answer about another thing than the one that is named needs far more to speak for it
            elif not named and around in self.of and around.startswith(n + ":") and not around.endswith(":company"):
                s[self.of[around]] += STAY  # "what will it cost" is asked of what is talked about
            p = _shares(s) * mine
            for i in np.argsort(-p)[:9]:
                if self.parts[n].ids[i] == NOTHING:
                    none += float(p[i])
                else:
                    out.append((f"{n}/{self.parts[n].ids[i]}", round(float(p[i]), 4)))
        if len(self._found) > 500:
            self._found.clear()
        self._found[text, around] = out = sorted([*out, (NOTHING, round(none, 4))], key=lambda x: -x[1])[:8], {n: round(float(x), 4) for n, x in share.items()}
        return out  # another call may just have emptied the memory


def of(packs: list[Pack]) -> str:
    """The answers and the ways of asking this was made for."""
    return hashlib.sha256(json.dumps([[p.name, [(t.id, t.about, t.asks) for t in p.talks.all]] for p in sorted(packs, key=lambda p: p.name)]).encode()).hexdigest()[:16]


def examples(packs: list[Pack], folder: Path) -> list[tuple[str, str, str, float]]:
    """(line, what is talked about, the answer that is right, how much it counts)."""
    out = []
    for p in packs:
        spoken = json.loads(f.read_text("utf-8")) if (f := folder / p.name / "spoken.json").is_file() else {}
        for t in p.talks.all:
            id, about = f"{p.name}/{t.id}", [f"{p.name}:{x}" for x in t.about]
            out += [(q, "", id, 1.0) for q in t.asks]
            out += [(q, about[0], id, 1.0) for q in t.follows]
            ways = spoken.get(t.id, {})
            out += [(q, "", id, 1.0) for q in ways.get("first", ())] + [(q, about[0], id, 1.0) for q in ways.get("later", ())]
            out += [(q, about[0], id, 0.4) for q in (*t.say, *(w for m in t.more for w in m))]
        intro = json.loads(f.read_text("utf-8")) if (f := folder / p.name / "intro.json").is_file() else {}
        for x in p.talks.of:
            if (id := intro.get(x)) or (first := p.talks.first(x)) and (id := first.id):
                name = p.name if x == "company" else next((n for n, on in p.talks._called.items() if on == {x}), p.title(x))
                out += [(q.format(name), "", f"{p.name}/{id}", 1.0) for q in OPENINGS] + [(q, f"{p.name}:{x}", f"{p.name}/{id}", 1.0) for q in ("what is it", "what is that exactly", "explain it to me", "tell me about it")]
    if (f := folder / "nothing.json").is_file():
        out += [(q, "", NOTHING, 1.0) for q in json.loads(f.read_text("utf-8"))]
    return out


def _fit(rows: list[tuple[np.ndarray, np.ndarray]], names: list[str], counts: list[float], rounds: int, batch: int, turns: int, pace: float = 0.1) -> Part:
    """Softmax regression, by AdaGrad in small steps. The order of the lines moves the first steps a lot, so the mean of several turns with other orders is kept."""
    ids = sorted({*names})
    nth = {i: n for n, i in enumerate(ids)}
    seen = np.zeros(SIZE, np.float32)
    for at, _ in rows:
        seen[np.unique(at)] += 1
    rare = np.log1p(len(rows) / np.maximum(seen, 1)).astype(np.float32)
    sizes = np.array([len(at) for at, _ in rows])
    ends = np.concatenate([[0], np.cumsum(sizes)])
    where, value = np.concatenate([at for at, _ in rows]), np.concatenate([v for _, v in rows])
    value = value * rare[where]
    value = value / np.repeat(np.sqrt(np.maximum(np.add.reduceat(value * value, ends[:-1]), 1e-9)), sizes)
    right, count = np.array([nth[x] for x in names]), np.array(counts, np.float32)
    mean, rng = np.zeros((SIZE, len(ids)), np.float32), np.random.default_rng(0)
    for r in range(rounds * turns):
        if r % rounds == 0:
            w, grown = np.zeros_like(mean), np.full_like(mean, 1e-6)
        order = rng.permutation(len(rows))
        for s in range(0, len(order), batch):
            some = order[s:s + batch]
            take = np.concatenate([np.arange(ends[j], ends[j + 1]) for j in some])
            places, at = np.unique(where[take], return_inverse=True)  # only the features of these lines, as a small full table
            x = np.zeros((len(some), len(places)), np.float32)
            np.add.at(x, (np.repeat(np.arange(len(some)), sizes[some]), at), value[take])
            p = x @ w[places] * SHARP
            p = np.exp(p - p.max(1, keepdims=True))
            p /= p.sum(1, keepdims=True)
            p[np.arange(len(some)), right[some]] -= 1
            step = x.T @ (p * count[some][:, None])
            grown[places] += step * step
            w[places] -= pace * step / np.sqrt(grown[places])
        if (r + 1) % rounds == 0:
            mean += w / turns
    scale = np.abs(mean).max(0) / 127 + 1e-9
    return Part(ids, np.round(mean / scale).astype(np.int8), scale.astype(np.float32), rare)


def learn(packs: list[Pack], lines: list[tuple[str, str, str, float]], rounds: int = 5, batch: int = 256, turns: int = 4, at_once: int = 1) -> Learned:
    read = Reader(packs)
    rows = [_places(read(q, around)) for q, around, _, _ in lines]
    whose = [i.split("/")[0] for _, _, i, _ in lines]
    work = {WHOSE: (rows, whose, [x[3] for x in lines], rounds, batch, turns)}
    for p in packs:  # of each company its own answers; what no answer fits counts less, for it is one choice with hundreds of lines
        mine = [n for n, x in enumerate(whose) if x in (p.name, NOTHING)]
        work[p.name] = ([rows[n] for n in mine], [lines[n][2].split("/", 1)[-1] for n in mine], [lines[n][3] * (NO_COUNT if whose[n] == NOTHING else 1) for n in mine], rounds, batch, turns)
    if at_once > 1:
        with ProcessPoolExecutor(at_once) as pool:
            parts = {n: x.result() for n, x in {n: pool.submit(_fit, *x) for n, x in work.items()}.items()}
    else:
        parts = {n: _fit(*x) for n, x in work.items()}
    return Learned(packs, parts)


def save(model: Learned, packs: list[Pack], folder: Path) -> Path:
    table = {f"{n}.{k}": np.array(getattr(x, k)) for n, x in model.parts.items() for k in ("ids", "weights", "scale", "rare")}
    np.savez_compressed(folder / "learned.npz", made_for=np.array(of(packs)), **table)
    return folder / "learned.npz"


def main(folder: str, *names: str) -> None:
    here = Path(folder)
    packs = [Pack.load(n, here) for n in names]
    lines = examples(packs, here)
    file = save(learn(packs, lines, at_once=2), packs, here)
    print(f"learned from {len(lines)} lines: {file} ({file.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(*sys.argv[1:])
