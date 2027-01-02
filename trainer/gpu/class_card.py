"""The rented cards of the live faces of a school: one card for one class, at Modal. The school's queue, switch and limits are in school/modules/machines/places.py; this is the
program that it asks. It never starts a card by itself.

    python -m trainer.gpu.class_card serve     the school starts it and speaks with it over its input and output, one JSON line for each question:

    {"start": place, "longest_s", "silent_s"}  → {"ok": true}            one card for this place. Said twice, or after it has ended: nothing happens
    {"stop": place}                            → {"ok": true}            it ends now; the same may be said until it is no longer in the list
    {"running": true}                          → {"cards": {place: {"state": "starting" | "ready", "address": "127.0.0.1:<port>"}}}       "voice": the same for the voice, when it is on
    {"why_not": true}                          → {"why_not": ""}         what is missing before a card may start, in one sentence
    anything that fails                        → {"problem": one sentence}

When its input closes (the school's service ended, or died), every card that it started ends. Before that a card also ends by itself: after its longest time, after `silent_s`
without a look of the school, and at Modal's own time limit (backend/modal_live/class_app.py).

Two copies of the service on one computer each have such a program; the files in <private>/rented/modal/classes tell them what the other one runs. Each card is an app of its own
at Modal, uavatar-class-<this folder>-<place>: a step of the trainer neither stops it nor waits for it, and a school on another computer never stops it. The address is a port on
this computer, so the trainer's service has to run on the same one.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..settings import REPO, no_window
from . import cloud, keys

APP = REPO / "backend/modal_live/class_app.py"
FIRST = "uavatar-class"
BEAT = 1.0  # seconds between two looks at a card
GONE = 20.0  # seconds without a sign of the program that holds it: that program is gone, and with it the card's line
LOOK = 600.0  # seconds between two looks at Modal's list while nothing seems wrong
OVER = 120  # seconds for an orderly end, beyond the longest time
PLACE = re.compile(r"[0-9a-z][0-9a-z-]{0,63}")


def folder() -> Path:
    return cloud.folder() / "classes"


def passed() -> dict:
    """What the last trial of ten minutes said (class_try.py). Without one that was good no class gets a card: the cheapest proof comes first."""
    try:
        return json.loads((cloud.folder() / "class-trial.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def why_not() -> str:
    """What is missing before a card may start. It asks nobody."""
    try:
        cloud.python()
        cloud.environment()
        if not (keys.get("modal-proxy-key") and keys.get("modal-proxy-secret")):
            return "The proxy token of Modal is not in the key store of this PC: python -m trainer gpu key proxy"
        cloud.of_this_month()
    except (cloud.Refused, keys.NoKeyStore) as e:
        return str(e)
    return "" if passed().get("good") is True else "No trial of a live class has passed yet: python -m trainer gpu class"


def with_voice() -> bool:
    """The expressive voice beside the face (voice_door.py). Off; on only with TRAINER_CLASS_VOICE=1, and only after a measurement said that both fit on one card (beside.py)."""
    if os.environ.get("TRAINER_CLASS_VOICE") != "1":
        return False
    try:
        return json.loads((cloud.folder() / "voice-beside.json").read_text("utf-8")).get("fits") is True
    except (OSError, ValueError):
        return False


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def here() -> str:
    """This folder's own word in the names of its apps."""
    file = folder() / "here.txt"
    folder().mkdir(parents=True, exist_ok=True)
    try:
        with open(file, "x", encoding="utf-8") as f:
            f.write(secrets.token_hex(3))
    except FileExistsError:
        pass
    return file.read_text("utf-8").strip()


def app_of(place: str) -> str:
    return f"{FIRST}-{here()}-{place}"


def _file(place: str, kind: str = "json") -> Path:
    if not PLACE.fullmatch(place):
        raise cloud.Refused("This is no name of a place.")
    return folder() / f"{place}.{kind}"


def read(place: str) -> dict:
    for _ in range(20):
        try:
            return json.loads(_file(place).read_text("utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):  # in this moment it is written anew
            time.sleep(0.02)
    return {}


def _write(place: str, said: dict) -> None:
    file = _file(place)
    part = file.with_suffix(f".{os.getpid()}-{threading.get_ident()}.part")
    part.write_text(json.dumps(said), "utf-8")
    for _ in range(50):
        try:
            return os.replace(part, file)
        except PermissionError:  # somebody reads it in this moment
            time.sleep(0.02)
    part.unlink(missing_ok=True)


def _mark(place: str, kind: str) -> None:
    _file(place, kind).write_text(str(time.time()), "utf-8")


def _when(place: str, kind: str) -> float:
    try:
        return float(_file(place, kind).read_text("utf-8") or 0)
    except (OSError, ValueError):
        return 0.0


def lives(said: dict) -> bool:
    """Its program gave a sign a moment ago and has not ended."""
    return said.get("state") in ("starting", "ready") and time.time() - said.get("at", 0) < GONE


class Card(threading.Thread):
    """Holds one card: starts class_app.py, writes down what it says, tells it that the school still looks, and closes its input at the end."""

    def __init__(self, place: str, longest_s: int, silent_s: int, drawn: bool = False) -> None:
        super().__init__(daemon=True, name=f"card {place}")
        now = time.time()
        self.place, self.end_at = place, now + longest_s
        self.order = {"app": app_of(place), "port": free_port(), "start": f"{place}-{now:.0f}", "end_at": self.end_at, "seconds": int(longest_s) + OVER, "silent_s": silent_s, "drawn": drawn} \
            | ({"voice_port": free_port()} if with_voice() else {})
        self.said = {"place": place, "app": self.order["app"], "port": self.order["port"], "voice_port": self.order.get("voice_port", 0), "began": now, "end_at": self.end_at, "state": "starting", "problem": "", "parts": {}, "at": now}
        self.program: subprocess.Popen | None = None
        self.lock = threading.Lock()

    def note(self, **more) -> None:
        with self.lock:
            self.said |= more | {"at": time.time()}
            _write(self.place, self.said)

    def begin(self) -> None:
        """One card for one name, whoever asks and how often: the file is made only once."""
        folder().mkdir(parents=True, exist_ok=True)
        with open(_file(self.place), "x", encoding="utf-8") as f:
            json.dump(self.said, f)
        try:
            self.program = subprocess.Popen([cloud.python(), "-X", "utf8", APP, "live", json.dumps(self.order)], cwd=REPO, env=cloud.environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", creationflags=no_window())
        except Exception:
            self.note(state="ended", problem="its program did not start", confirmed=True)
            raise
        _mark(self.place, "here")
        self.start()
        threading.Thread(target=self._holds, daemon=True).start()

    def run(self) -> None:
        """What the program says, until it ends. Then Modal's own list: whether the card is really gone."""
        last = ""
        for line in self.program.stdout:
            line = keys.hide(line.rstrip())
            last = line or last
            cloud.log(f"class {self.place}: {line}")
            try:
                said = json.loads(line) if line.startswith("{") else {}
            except ValueError:
                said = {}
            if said.get("live") == "failed":
                self.note(problem=said.get("problem", ""))
            elif said.get("live"):
                self.note(state="ready" if said["live"] == "ready" else "starting", parts=said.get("parts", self.said["parts"]))
        code = self.program.wait()
        self.note(state="ended", problem=self.said["problem"] or (f"its program ended with {code}: {last[:200]}" if code else ""), ended=time.time())
        self.note(confirmed=gone(self.order["app"]))

    def _holds(self) -> None:
        """Every second: is it still wanted? The word "here" goes on only when the school has looked since the last one."""
        seen = 0.0
        while self.program.poll() is None:
            if _when(self.place, "stop") or time.time() > self.end_at:
                self.end()
                try:
                    self.program.wait(60)
                except subprocess.TimeoutExpired:
                    self.program.kill()
                return
            if (at := _when(self.place, "here")) > seen and at > time.time() - GONE:
                seen = at
                try:
                    self.program.stdin.write("here\n")
                    self.program.stdin.flush()
                except (OSError, ValueError):
                    return
            if self.said["state"] in ("starting", "ready"):
                self.note()
            time.sleep(BEAT)

    def end(self) -> None:
        try:
            self.program.stdin.close()
        except OSError:
            pass


def gone(app: str) -> bool:
    """Modal's own list says that this app does not run. One that still does is stopped."""
    for n in range(4):
        try:
            mine = [a for a in cloud.apps() if str(a.get("description", "")) == app and cloud._running(a)]
            if not mine:
                return True
            if n:  # the first time it may just be ending
                for a in mine:
                    cloud.cli("app", "stop", "--yes", a["app_id"])
        except (cloud.Refused, OSError, ValueError, subprocess.TimeoutExpired) as e:
            cloud.log(f"class: {app}: {keys.hide(str(e))}")
        time.sleep(2 * n + 1)
    return False


class Cards:
    """What the school asks. `drawn`: for the tests, a face server without a card."""

    def __init__(self, drawn: bool = False) -> None:
        self.drawn, self.mine, self.looked = drawn, {}, 0.0

    def start(self, place: str, longest_s: int, silent_s: int) -> None:
        if _file(place).exists():
            return
        if not (60 <= longest_s <= 5 * 3600 and 20 <= silent_s <= 3600):
            raise cloud.Refused("A card runs 1 minute to 5 hours, and ends after 20 seconds to an hour without anybody.")
        if why := why_not():
            raise cloud.Refused(why)
        self._pays(longest_s)
        card = Card(place, longest_s, silent_s, self.drawn)
        try:
            card.begin()
        except FileExistsError:  # the other copy of the service was quicker
            return
        self.mine[place] = card

    def _pays(self, longest_s: int) -> None:
        """The owner's limit of the month is over the limits of the school: it pays for this card and for those that run, for their longest time."""
        hourly, now = cloud.per_hour(cloud.rates(), gpu=True), time.time()
        others = sum(max(0.0, said["end_at"] - now) for said in map(read, self._known()) if lives(said))
        need, left = (longest_s + OVER + others) / 3600 * hourly, cloud.room(cloud.ledger())
        if need > left:
            raise cloud.Refused("The limit of this month does not pay for this card for its longest time. Nothing starts.")

    def stop(self, place: str) -> None:
        said = read(place)
        _file(place)
        folder().mkdir(parents=True, exist_ok=True)
        _mark(place, "stop")
        if place in self.mine:
            self.mine[place].end()
        elif not lives(said):
            gone(said.get("app") or app_of(place))

    def _known(self) -> list[str]:
        return [f.stem for f in folder().glob("*.json")] if folder().is_dir() else []

    def running(self) -> dict[str, dict]:
        """Every card of this folder that is paid for now. Who asks says with it that the school still looks after them."""
        out, lost = {}, []
        for place in self._known():
            said = read(place)
            if lives(said):
                _mark(place, "here")
                out[place] = {"state": said["state"], "address": f"127.0.0.1:{said['port']}"} | ({"voice": f"127.0.0.1:{v}"} if (v := said.get("voice_port")) else {})
            elif said.get("state") == "ended" and not said.get("confirmed") and time.time() - said.get("ended", 0) < 60:
                out[place] = {"state": "starting", "address": ""}  # it ends just now: still paid
            elif not said.get("confirmed"):
                lost.append(place)
            elif time.time() - said.get("at", 0) > 7 * 86400:
                for kind in ("json", "here", "stop"):
                    _file(place, kind).unlink(missing_ok=True)
        if lost or time.time() - self.looked > LOOK:
            out |= self._look(lost)
        return out

    def _look(self, lost: list[str]) -> dict[str, dict]:
        """Modal's own list: a card of this folder whose program is gone is stopped here at once. What cannot be stopped is still in the list."""
        mine = f"{FIRST}-{here()}-"
        there = {str(a.get("description", "")).removeprefix(mine): a["app_id"] for a in cloud.apps() if str(a.get("description", "")).startswith(mine) and cloud._running(a)}
        out = {}
        for place, app in there.items():
            if place in self.mine and self.mine[place].is_alive() or lives(read(place)):
                continue
            try:
                cloud.cli("app", "stop", "--yes", app)
                cloud.log(f"class {place}: its program was gone; stopped at Modal")
            except cloud.Refused:
                out[place] = {"state": "starting", "address": ""}
        for place in lost:
            if place not in out:
                _write(place, read(place) | {"state": "ended", "confirmed": True, "problem": "its program was gone", "ended": time.time()})
        self.looked = time.time()
        return out

    def end(self) -> None:
        """Everything that this program started."""
        for card in self.mine.values():
            card.end()
        for card in self.mine.values():
            if card.ident:
                card.join(40)


def serve(drawn: bool = False) -> int:
    cards = Cards(drawn)
    try:
        for line in sys.stdin:
            try:
                m = json.loads(line)
                if "start" in m:
                    cards.start(str(m["start"]), int(m["longest_s"]), int(m["silent_s"]))
                    said = {"ok": True}
                elif "stop" in m:
                    cards.stop(str(m["stop"]))
                    said = {"ok": True}
                elif "running" in m:
                    said = {"cards": cards.running()}
                else:
                    said = {"why_not": why_not()}
            except Exception as e:  # noqa: BLE001 - one question that fails ends nothing
                said = {"problem": keys.hide(str(e).strip() or type(e).__name__)[:400]}
            print(json.dumps(said), flush=True)
    finally:
        cards.end()
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] != ["serve"]:
        sys.exit(__doc__)
    sys.exit(serve(drawn=os.environ.get("TRAINER_CLASS_DRAWN") == "1" and os.environ.get("TRAINER_KEYS") == "made-up"))
