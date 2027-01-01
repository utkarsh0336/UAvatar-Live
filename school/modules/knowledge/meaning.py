"""Search by meaning (task 4.2): the same passages, found also when the question uses other words than the book. Ready, not in use: it needs a small model, and that needs a yes.

    Meaning.vectors(texts) -> [[float, ...], ...]      one interface; whatever makes the numbers stands behind it

    SCHOOL_MEANING=                    (or not set) words only, as today
    SCHOOL_MEANING=<name of a model>   through Ollama at SCHOOL_MIND_ADDRESS (mind.py): this PC, or https

The word search stays the first way. `both` puts the two lists together (reciprocal rank fusion: a passage that stands high in either list comes first), so that a wrong guess of
the model never pushes away a passage that holds the very words. Without a model, or when it does not answer, `both` gives back the word search as it is.
The numbers of a book's passages are made once, in the background, and kept in memory: until they are there, its passages are found by their words. When the model is chosen they get
a table of their own, so that a restart need not make them again; the length of the numbers is part of that table, and it differs from model to model.
"""
from __future__ import annotations

import json
import logging
import math
import os
import threading
import urllib.request
from array import array
from operator import mul
from typing import Protocol

from . import mind
from .find import Found

MOST = 60  # how deep a passage may stand in a list and still count
NEAR = 0.35  # a passage further away than this is about something else; to be set again with the comparison (compare.py) for the model that is chosen
AT_ONCE = 32  # so many passages in one call
log = logging.getLogger("school")


class Meaning(Protocol):
    name: str

    def vectors(self, texts: list[str]) -> list[list[float]]: ...


class Ollama:
    def __init__(self, model: str, address: str = "http://127.0.0.1:11434", key: str = "") -> None:
        if not mind.allowed(address):
            raise mind.NoMind("SCHOOL_MIND_ADDRESS is neither this PC nor https.")
        self.name, self.address, self._key = model, address.rstrip("/"), key

    def vectors(self, texts: list[str]) -> list[list[float]]:
        headers = {"Content-Type": "application/json"} | ({"Authorization": f"Bearer {self._key}"} if self._key else {})
        body = json.dumps({"model": self.name, "input": texts, "keep_alive": "30m"}).encode()
        try:
            with mind._OPEN.open(urllib.request.Request(f"{self.address}/api/embed", body, headers), timeout=2 if len(texts) == 1 else 60) as answer:
                out = json.loads(answer.read(50_000_000))["embeddings"]
            if len(out) != len(texts) or not all(len(v) == len(out[0]) > 0 for v in out):
                raise ValueError
            return out
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise mind.NoMind(type(e).__name__) from None


_chosen: tuple[str, Meaning | None] = ("", None)
_kept: dict[tuple[str, str, int, int], array] = {}
_filling = threading.Lock()


def chosen() -> Meaning | None:
    """The model that the setting names, or None: words only."""
    global _chosen
    name, address = os.environ.get("SCHOOL_MEANING", "").strip(), os.environ.get("SCHOOL_MIND_ADDRESS", "").strip() or "http://127.0.0.1:11434"
    if _chosen[0] != f"{name} {address}":
        try:
            _chosen = (f"{name} {address}", Ollama(name, address, os.environ.get("SCHOOL_MIND_KEY", "").strip()) if name else None)
        except mind.NoMind as e:
            log.warning("knowledge: no search by meaning: %s", e)
            _chosen = (f"{name} {address}", None)
    return _chosen[1]


def _key(own: Meaning, p: Found) -> tuple[str, str, int, int]:
    return own.name, p.book_id, p.page, p.paragraph


def _unit(v: list[float]) -> array:
    size = math.sqrt(sum(x * x for x in v)) or 1.0
    return array("f", [x / size for x in v])


def fill(passages: list[Found], own: Meaning) -> None:
    """Makes the numbers of these passages, one caller at a time. Called in the background for a whole book."""
    with _filling:
        new = [p for p in passages if _key(own, p) not in _kept]
        for i in range(0, len(new), AT_ONCE):
            part = new[i:i + AT_ONCE]
            for p, v in zip(part, own.vectors([p.text for p in part]), strict=True):
                _kept[_key(own, p)] = _unit(v)


def _later(passages: list[Found], own: Meaning) -> None:
    def work() -> None:
        try:
            fill(passages, own)
        except mind.NoMind as e:
            log.warning("knowledge: the search by meaning waits (%s)", e)
    if not _filling.locked():
        threading.Thread(target=work, name="knowledge-meaning", daemon=True).start()


def by_meaning(question: str, passages: list[Found], own: Meaning, n: int = 12) -> list[Found]:
    """These passages in the order of how near their meaning is to the question, without those that are about something else. Only those whose numbers are there."""
    new = [p for p in passages if _key(own, p) not in _kept]
    if 0 < len(new) <= AT_ONCE and not _filling.locked():
        fill(new, own)
    elif new:
        _later(new, own)
    asked = _unit(own.vectors([question])[0])
    near = sorted(((sum(map(mul, asked, v)), -i, p) for i, p in enumerate(passages) if (v := _kept.get(_key(own, p))) is not None and len(v) == len(asked)), key=lambda x: x[:2], reverse=True)
    return [p for like, _, p in near if like >= NEAR][:n]


def both(question: str, by_words: list[Found], passages: list[Found], own: Meaning, n: int = 12) -> list[Found]:
    try:
        lists = (by_words, by_meaning(question, passages, own, MOST))
    except mind.NoMind as e:
        log.warning("knowledge: no search by meaning now (%s)", e)
        return by_words[:n]
    points: dict[tuple, float] = {}
    of: dict[tuple, Found] = {}
    for found in lists:
        for rank, p in enumerate(found[:MOST]):
            k = (p.book_id, p.page, p.paragraph)
            points[k] = points.get(k, 0) + 1 / (MOST + rank)
            of.setdefault(k, p)
    return [of[k] for k in sorted(points, key=lambda k: -points[k])][:n]
