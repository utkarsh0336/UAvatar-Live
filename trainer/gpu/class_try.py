"""The cheapest proof of a live class: one card for ten minutes, measured from this PC the way a class uses it, and the same with several cards at once.

    python -m trainer gpu class            one card, inside the limit t_class: the face server starts, compiles (only the first time), and speaks the sample lesson of --avatar at
                                           the pace of a class through the same bridge. Only when this was good may the school give a class a card (class_card.py)
    python -m trainer gpu load 2           as many cards at once (2 to 4), inside the limit t_load: one lesson on each, at the same time
    python -m trainer gpu class --practise  the whole way without Modal and without a card: the face server with drawn pictures on this PC. It proves only the measuring
    python -m trainer gpu class --cost     what it is likely to take

Two things are measured for every sentence, and told apart. **The card**, by its own clock: how many pictures a second it draws, and how many of its steps (28 pictures, 1.12 seconds)
took longer than they last (only told: it draws ahead). **The line** to this PC: how long until the first picture is here, how many pictures a second arrive (never more than the card draws), how large they are, and
how many come after their moment. A picture is late when it arrives after the sound has passed it, counted from the first picture of its sentence. The verdict needs 25 pictures a second of
both, a first picture within 3 seconds, and at most 1 in 100 late; it names the one of the two that was too slow. It says nothing about his look: that needs eyes. The students, the board
and the service beside it are measured by `python -m school.load`, which needs no card.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from ..files import write
from ..settings import REPO, no_window
from . import cloud
from .class_card import free_port

MINUTES = 10.0
CARDS = (2, 4)  # the fewest and the most of the load test
WANTED, FIRST_MOST, LATE_MOST = 25.0, 3.0, 0.01
SENTENCE = 6.0  # seconds of sound in one sentence of the measurement
CARD = ("drawn", "drawing_s", "steps", "late_steps", "sent", "bytes")  # what the face server says about each sentence (face_server/server.py)
SAFE = 60  # seconds before the wall in which everything has ended
SILENT = 90  # seconds without this PC after which a card ends by itself


# --- on this PC: what it costs, and the card ---
def expected(minutes: float | None = None, cards: int = 1) -> dict:
    minutes = minutes or MINUTES
    seconds = 60 + 40 + 560 + minutes * 60
    return {"seconds_on_the_card": round(seconds), "cards": cards, "dollars": round(cards * (seconds + 90) / 3600 * cloud.per_hour(cloud.rates(), gpu=True), 2),
            "from": "loading and compiling took 36 and 557 s, and 9 and 126 s when it was compiled before (measured on 29 December 2026); the start of the machine was not timed"}


def order(run: str, cards: int, drawn: bool = False) -> dict:
    return {"run": run, "app": f"{cloud.NAME}-class", "port": free_port(), "ports": [free_port() for _ in range(cards)], "start": run + time.strftime("-%H%M%S"), "silent_s": SILENT, "drawn": drawn}


def step(shown: Callable[[str], None] = print, cards: int = 1, only_cost: bool = False, minutes: float | None = None) -> list[dict]:
    from . import prompt14
    from .call_try import image_there
    from .live_measure import sound_for
    from .speaking import left_of

    word, minutes = "class" if cards == 1 else "load", minutes or MINUTES
    if only_cost:
        return [expected(cards=cards) | cloud.told(expected(cards=cards), word)]
    if cards != 1 and not CARDS[0] <= cards <= CARDS[1]:
        raise cloud.Refused(f"The load test takes {CARDS[0]} to {CARDS[1]} cards.")
    most = left_of(word, cloud.ledger(), "t")
    _, folder = prompt14.avatar()
    run = prompt14.named(word, "t", word)
    root = cloud.folder() / "runs" / run
    root.mkdir(parents=True, exist_ok=True)
    try:
        heard, _, start = sound_for(folder, root, minutes)
    except RuntimeError as e:
        raise cloud.Refused(f"{e}: the trial speaks the sample lesson of this avatar.") from None
    shown(json.dumps({"run": run} | cloud.told(expected(minutes, cards), word, most)))
    if not any(e.get("open") and e.get("word") == word for e in cloud.ledger()["steps"]):  # a run that still goes is only followed
        image_there(shown, cloud.CLASS_APP, cloud.environment() | {"UAVATAR_LIVE_GPU": cloud.GPU})
    said = Measured(word, root, heard, start, minutes, cards, shown)
    asked = order(run, cards)
    said.ports = [asked["port"]] if cards == 1 else asked["ports"]
    entry = cloud.gpu_step("t", word, asked, said.hears, dollars=most, cards=cards)
    if not entry.get("followed"):  # a run whose program was lost has measured nothing
        entry = cloud.measured(entry, said.result())
        if cards == 1:
            write(cloud.folder() / "class-trial.json", json.dumps({k: entry["verdict"].get(k) for k in ("good", "card", "line", "why")} | {"run": run, "at": time.strftime("%Y-%m-%d %H:%M")}).encode())
    return [entry]


class Measured:
    """Listens to what the program of the cards says. When every card is ready it measures them all at once, and then closes the program's input: with it the cards end."""

    def __init__(self, word: str, root: Path, heard: Path, start: Path, minutes: float, cards: int, shown: Callable[[str], None]) -> None:
        self.word, self.root, self.heard, self.start, self.minutes, self.cards, self.shown = word, root, heard, start, minutes, cards, shown
        self.ports: list[int] = []
        self.ready: set[int] = set()
        self.cards_said: dict[int, dict] = {}
        self.parts: dict[int, dict] = {}
        self.problem, self.work, self.over = "", None, threading.Event()
        threading.Thread(target=self._here, daemon=True).start()

    def hears(self, line: str) -> None:
        self.shown(line)
        try:
            said = json.loads(line) if line.startswith("{") else {}
        except ValueError:
            return
        n = int(said.get("card", 1))
        if said.get("parts"):
            self.parts[n] = said["parts"]
        if said.get("live") == "failed":
            self.problem = self.problem or said.get("problem", "a card failed")
            self._end()
        elif said.get("live") == "ready" and n not in self.ready:
            self.ready.add(n)
            if len(self.ready) == self.cards and self.work is None:
                self.work = threading.Thread(target=self._measures, daemon=True)
                self.work.start()

    def _here(self) -> None:
        """As long as this PC is there it says that the cards are wanted, also while they compile for ten minutes."""
        while not self.over.wait(SILENT / 6):
            try:
                program = cloud.RUNNING[self.word]
                program.stdin.write("here\n")
                program.stdin.flush()
            except (KeyError, OSError, ValueError):
                pass

    def _measures(self) -> None:
        one = [threading.Thread(target=self._card, args=(n, port), daemon=True) for n, port in enumerate(self.ports, 1)]
        for t in one:
            t.start()
        for t in one:
            t.join()
        self._end()

    def _card(self, n: int, port: int) -> None:
        try:
            self.cards_said[n] = measure(f"127.0.0.1:{port}", self.heard, self.start, self.minutes)
        except Exception as e:  # noqa: BLE001 - one card that breaks is a result, not the end of the others
            self.cards_said[n] = {"problem": f"{type(e).__name__}: {e}".splitlines()[0][:300]}

    def _end(self) -> None:
        self.over.set()
        try:
            cloud.RUNNING[self.word].stdin.close()
        except (KeyError, OSError):
            pass

    def result(self) -> dict:
        self.over.set()
        if self.work:
            self.work.join(30)
        said = {"cards": [self.cards_said.get(n, {"problem": self.problem or "it was not measured"}) | {"parts": self.parts.get(n, {})} for n in range(1, self.cards + 1)]}
        said |= verdict(said["cards"])
        write(self.root / "measured.json", json.dumps(said, indent=1).encode())
        return said


# --- one class, measured ---
def measure(address: str, heard: Path, start: Path, minutes: float) -> dict:
    """The sentences of the lesson at the pace of a class: each one goes to the face when the one before it is over in the sound, as the school sends them."""
    from PIL import Image

    from ..live.face import RATE, ServerFace

    with wave.open(str(heard)) as w:
        sound = w.readframes(w.getnframes())
    face = ServerFace(address)
    try:
        face._head = lambda picture: None  # noqa: SLF001 - where his head is costs this PC time and is not asked here
        face.start({"neutral": Image.open(start)})
        size, rows, began = int(SENTENCE * RATE) * 2, [], time.monotonic()
        for n, at in enumerate(range(0, min(len(sound), int(minutes * 60 * RATE) * 2), size)):
            if (wait := began + n * SENTENCE - time.monotonic()) > 0:
                time.sleep(wait)
            one, first, late, many, last = time.monotonic(), None, 0, 0, 0.0
            for picture in face.speak(sound[at: at + size]):
                last = time.monotonic()
                first = last if first is None else first
                many += 1
                late += last - first > picture.at + 1 / WANTED
            rows.append({"first": round(first - one, 3) if first else None, "pictures": many, "late": late, "seconds": round(last - first, 3) if first else 0.0} | {k: face.did.get(k, 0) for k in CARD})
        return summed(rows) | {"way": face.state()["face"], "minutes": round((time.monotonic() - began) / 60, 2)}
    finally:
        face.close()


def summed(rows: list[dict]) -> dict:
    """The first 28 pictures of a sentence come together, so the speed is counted behind them."""
    good = [r for r in rows if r["pictures"] > 28 and r["seconds"] > 0]
    if not good or len(good) < len(rows) * 0.9:
        return {"problem": "sentences came back without their pictures", "sentences": len(rows)}
    firsts, all_ = sorted(r["first"] for r in good), {k: sum(r.get(k, 0) for r in rows) for k in CARD}
    size = all_["bytes"] / max(1, all_["sent"])
    return {"sentences": len(rows), "card_per_second": round(all_["drawn"] / all_["drawing_s"], 1) if all_["drawing_s"] else None, "card_late_steps": all_["late_steps"], "card_steps": all_["steps"],
            "per_second": round(sum(r["pictures"] - 28 for r in good) / sum(r["seconds"] for r in good), 1), "kb": round(size / 1000, 1), "needs_megabits": round(size * 8 * WANTED / 1e6, 1),
            "first_picture": firsts[len(firsts) // 2], "first_picture_slowest": firsts[-1], "late": sum(r["late"] for r in good), "pictures": sum(r["pictures"] for r in good)}


def verdict(cards: list[dict]) -> dict:
    """Good only when every card was, and the line to this PC too: a class needs both. "card" and "line" say it for each of them; None: it was not seen. A drawn face says nothing about a card."""
    of_card, of_line, seen = [], [], True  # seen: the line could be judged
    for n, c in enumerate(cards, 1):
        which = f"card {n}: " if len(cards) > 1 else ""
        if c.get("problem"):
            of_card.append(f"{which}{c['problem']}")
            seen = False
            continue
        if c["card_per_second"] is None or c["card_per_second"] < WANTED:  # then fewer arrive too, and late: the line is not to blame for it
            of_card.append(f"{which}the card draws {c['card_per_second']} pictures a second, not {WANTED:.0f}")
            seen = False
            continue
        of_line += [f"{which}the card draws {c['card_per_second']} pictures a second, but only {c['per_second']} arrive here, not {WANTED:.0f}: the line is too slow for {c['needs_megabits']} megabits a second"] \
            if c["per_second"] < WANTED else []
        of_line += [f"{which}the first picture came after {c['first_picture']} s, not {FIRST_MOST:.0f}"] if c["first_picture"] > FIRST_MOST else []
        of_line += [f"{which}{c['late']} of {c['pictures']} pictures arrived late"] if c["late"] > LATE_MOST * c["pictures"] else []
    wrong = of_card + of_line
    if not wrong and any("drawn" in c.get("way", "") for c in cards):
        return {"good": None, "card": None, "line": None, "why": "practice: drawn pictures say nothing about a card"}
    return {"good": not wrong, "card": not of_card, "line": not of_line if seen else None,
            "why": "; ".join(wrong) or "; ".join(f"the card draws {c['card_per_second']} pictures a second, {c['per_second']} arrive here, the first after {c['first_picture']} s, {c['late']} of {c['pictures']} late, "
                                                 f"{c['kb']} kB each, {c['way']}" for c in cards)}


@contextmanager
def drawn_server() -> Iterator[str]:
    """The face server with drawn pictures, on this computer: its address. For practice and for the tests."""
    server = subprocess.Popen([sys.executable, "-X", "utf8", REPO / "trainer/gpu/face_server/server.py", "--drawn", "--port", "0"], stdout=subprocess.PIPE, encoding="utf-8", creationflags=no_window())
    try:
        yield f"127.0.0.1:{server.stdout.readline().rsplit(':', 1)[1].strip()}"
    finally:
        server.kill()
        server.wait()
        server.stdout.close()


def practise(shown: Callable[[str], None] = print, minutes: float = 0.3) -> dict:
    """Only this PC: the face server with drawn pictures, and the measuring."""
    import tempfile

    from . import prompt14
    from .live_measure import sound_for

    _, folder = prompt14.avatar()
    with tempfile.TemporaryDirectory() as room, drawn_server() as address:
        heard, _, start = sound_for(folder, Path(room), minutes)
        said = measure(address, heard, start, minutes)
    said |= {"verdict": verdict([said])}
    shown(json.dumps(said))
    return said
