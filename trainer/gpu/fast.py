"""Test 1 of 29 December 2026: does the live face keep up with a lesson, 25 pictures a second for ten minutes, beside his answers on one card? Today it makes about 21.

    python -m trainer gpu step fast --cost     what it is likely to cost. It starts nothing
    python -m trainer gpu practise fast        the way without a card: the drawn face, no answers
    python -m trainer gpu step fast            only with the wall that the owner gives for it (steps.t_fast in the private walls file)
    python -m trainer gpu fetch fast-1         the films and measured.json onto this PC
    ... practise fast --again, step fast --again, fetch fast-2     the second run: another face, a start with the compiled model kept, and the ten minutes (again())

Measured in fast-1: "no-fp8" 26.3 pictures a second for one minute, 427 s of compiling; "all" ended while loading, see _setting_of_vllm in face_server/engine.py.

The network stays SoulX-FlashHead Model_Pro. What is new is the faster way of its makers (FLASHHEAD_LOSSY_ACCEL=1): its large multiplications in 8 bit (FP8), the unpacking of the pictures
summed in 16 bit, one kernel for two small steps. Their README says 30.6 pictures a second with it and 20.2 without on an RTX 5090. "Lossy" means that the pictures may differ a
little, so the same sentence is filmed three ways, for the judges:

    all       everything of it, compiled: ten minutes at the pace of a lesson, while a question is asked every 20 seconds and answered in his voice on the same card
    today     as the live lesson runs now, not compiled: half a minute, only to compare the pictures
    no-fp8    everything but the 8 bit, compiled: one minute, if time is left; it stands in if the judges see a difference in "all"

It passes with 25 pictures a second over the ten minutes, no step late, lips within 0.1 s of the sound (python -m trainer lips <film>), and judges who see no difference to "today".

The first half runs on this PC and costs nothing, `test` in the container (modal_app.fast)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from .. import store
from ..settings import REPO, data, no_window
from . import cloud

RUN, PRACTICE = "fast-1", "practice-fast"
AGAIN, PRACTICE_AGAIN = "fast-2", "practice-fast-2"  # the second run: see again()
OTHER = ("other.png", "other-heard.wav", "other-voice.wav")  # another face with its sound, 16 and 48 kHz: laid by hand into <private>/rented/modal/runs/<run>/jobs
MINUTES = 10.0
WAYS = (("all", None, True), ("today", 0.5, False), ("no-fp8", 1.0, False))  # its name, the minutes of the film (None: those of the test), and whether it goes at the pace of a lesson
WANTED = 25.0  # pictures a second
EVERY = 20.0  # seconds from one question to the next
LOAD, COMPILE = 40.0, 200.0  # seconds, an estimate from step c: the network onto the card; compiling it, which the first pictures wait for
SPEED = 20.0  # pictures a second that the short films are counted with
AROUND = 90.0  # seconds that Modal counts before and after the work


# --- on this PC ---
def expected(minutes: float = MINUTES) -> dict:
    """What it is likely to take and to cost. Nothing of the faster way was measured yet, so it is an estimate."""
    seconds = 60.0  # the answer model and his voice, before the face
    for name, own, paced in WAYS:
        film = (own or minutes) * 60
        seconds += LOAD + (0 if name == "today" else COMPILE) + (film if paced else film * WANTED / SPEED)
    hourly = cloud.per_hour(cloud.rates(), gpu=True)
    return {"seconds_on_the_card": round(seconds), "dollars": round((seconds + AROUND) / 3600 * hourly, 2), "from": "an estimate, nothing of it is measured on this card yet"}


def expected_again(minutes: float = MINUTES) -> dict:
    """The second run: one start that compiles (427 s measured in fast-1), one that finds it compiled (a guess), the short film and the ten minutes."""
    seconds = 60.0 + LOAD + 430 + 30 + LOAD + 150 + minutes * 60
    return {"seconds_on_the_card": round(seconds), "dollars": round((seconds + AROUND) / 3600 * cloud.per_hour(cloud.rates(), gpu=True), 2), "from": "an estimate: the second start is not measured yet"}


def _other(run: str) -> None:
    jobs = cloud.folder() / "runs" / run / "jobs"
    if missing := [name for name in OTHER if not (jobs / name).is_file()]:
        raise cloud.Refused(f"The other face is not ready: {', '.join(missing)} must lie in {jobs}")


def step(shown: Callable[[str], None] = print, only_cost: bool = False, second: bool = False) -> list[dict]:
    from . import prompt14
    from .speaking import left_of

    run, costs = (AGAIN, expected_again) if second else (RUN, expected)
    if only_cost:
        return [costs()]
    most = left_of("fast", cloud.ledger(), "t")
    if second:
        _other(run)
    shown(json.dumps({"run": run, "expected": costs(), "wall": round(most, 2)}))
    _, folder = prompt14.avatar()
    if not any(e.get("open") and e.get("word") == "fast" for e in cloud.ledger()["steps"]):  # its driver was lost: it is only followed
        prompt14.upload_avatar(folder, shown)
        if second:
            prompt14.upload_jobs(run, shown)
    return [cloud.gpu_step("t", "fast", {"run": run, "minutes": MINUTES}, shown, dollars=most)]


def practise(shown: Callable[[str], None] = print, second: bool = False) -> dict:
    from . import prompt14

    run = PRACTICE_AGAIN if second else PRACTICE
    if second:
        _other(run)
    _, folder = prompt14.avatar()
    prompt14.upload_avatar(folder, shown)
    if second:
        prompt14.upload_jobs(run, shown)
    return cloud.cpu_step("practice: the way of the faster live face without a card (the drawn face)", "fast", {"run": run, "deadline": 480, "minutes": 0.3}, shown)


def verdict(all_: dict, part: dict | None = None) -> dict:
    """What the numbers alone say of the ten minutes. The lips and the judges come after it, on this PC."""
    if all_.get("problem"):
        return {"keeps_up": False, "why": all_["problem"]}
    if (part or {}).get("problem"):
        return {"keeps_up": False, "why": f"practice: the 8 bit was not made: {part['problem']}"}
    if all_.get("stand_in"):
        return {"keeps_up": None, "why": "practice: the drawn face says nothing about the speed"}
    wrong = [f"{all_['per_second']} pictures a second, not {WANTED:.0f}"] if all_["per_second"] < WANTED else []
    wrong += [f"{all_['late_steps']} of {all_['steps']} steps were late"] if all_["late_steps"] else []
    wrong += ["it ended before the sound did"] if all_["pictures"] < (all_["sound_seconds"] - 2) * WANTED else []
    wrong += ["the 8 bit was not in use"] if not (all_.get("fast") or {}).get("fp8") else []
    return {"keeps_up": not wrong, "why": "; ".join(wrong) or f"{all_['per_second']} pictures a second, the slowest step {all_['slowest']} s of 1.12"}


# --- in the container ---
def test(root: Path, minutes: float, left: float) -> dict:
    """One way after the other, each in a program of its own. What is made stays: every film and every number is in the folder of the run as soon as it is there."""
    from . import live_measure as live

    began, said = time.monotonic(), {"stand_in": live.STAND_IN, "minutes": minutes}
    folder = live._avatar()

    def time_left() -> float:
        return left - (time.monotonic() - began)

    def keep() -> None:
        (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")

    if live.STAND_IN:
        said["eight_bit"] = eight_bit()
        keep()
    server = None if live.STAND_IN else live._answers_ready()
    try:
        ask = None if live.STAND_IN else Questions(folder)
        for name, own, paced in WAYS:
            needs = (own or minutes) * 60 + LOAD + (0 if name == "today" else COMPILE)
            if name != "all" and time_left() < needs:
                said[name] = {"problem": "not begun: the wall of this test"}
                continue
            try:
                heard, voice, start = live.sound_for(folder, root, own or minutes)
                said[name] = film(name, paced, heard, voice, start, root / f"face-{name}.mp4", time_left() - 30, ask if paced else None)
            except Exception as e:  # noqa: BLE001 - one way that breaks does not end the others
                said[name] = {"problem": f"{type(e).__name__}: {str(e).splitlines()[0][:300] if str(e) else ''}"}
            keep()
        said["answers"] = ask.said() if ask else "left out in practice: no card"
    finally:
        if server:
            server.kill()
    said["verdict"] = verdict(said["all"], said.get("eight_bit"))
    said["seconds"] = round(time.monotonic() - began, 1)
    keep()
    return said


def again(root: Path, minutes: float, left: float) -> dict:
    """The second run. First a short film of another face: this start compiles, and what it compiled is packed into the Volume. Then a new program with only that pack: how long
    does its start take, and does it keep up for `minutes` in real time? The questions beside it come in the second half only. The film is first, so that it is there
    whatever happens later. If the 8 bit does not work, both go on without it."""
    from . import live_measure as live

    began, said = time.monotonic(), {"stand_in": live.STAND_IN, "minutes": minutes}
    folder, jobs, pack, way = live._avatar(), root / "jobs", root.parent.parent / "kept/face-compiled.tar", "all"

    def time_left() -> float:
        return left - (time.monotonic() - began)

    def keep() -> None:
        (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")

    def tried(name: str, *what, **more) -> dict:
        try:
            said[name] = film(*what, **more) | {"way": what[0]}
        except Exception as e:  # noqa: BLE001 - what is measured stays
            said[name] = {"problem": f"{type(e).__name__}: {str(e).splitlines()[0][:300] if str(e) else ''}", "way": what[0]}
        keep()
        return said[name]

    if live.STAND_IN:
        said["eight_bit"] = eight_bit()
        keep()
    server = None if live.STAND_IN else live._answers_ready()
    try:
        ask = None if live.STAND_IN else Questions(folder, quiet=minutes * 30)
        with tempfile.TemporaryDirectory(prefix="compiled-") as room:
            first, second = Path(room) / "first", Path(room) / "second"
            other = [jobs / OTHER[1], jobs / OTHER[2], jobs / OTHER[0], root / "face-other.mp4"]
            if tried("other", way, False, *other, time_left() - 30, None, compiled=first).get("problem"):
                said["without_8_bit_because"], way = said["other"]["problem"], "no-fp8"
                shutil.rmtree(first, ignore_errors=True)
                tried("other", way, False, *other, time_left() - 30, None, compiled=first)
            one = time.monotonic()
            first.mkdir(exist_ok=True)
            pack.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(pack, "w") as tar:
                tar.add(first, arcname=".")
            with tarfile.open(pack) as tar:
                tar.extractall(second, filter="data")
            said["pack"] = {"mb": round(pack.stat().st_size / 1e6, 1), "files": sum(f.is_file() for f in second.rglob("*")), "seconds": round(time.monotonic() - one, 1)}
            keep()
            heard, voice, start = live.sound_for(folder, root, minutes)
            tried("all", way, True, heard, voice, start, root / "face-all.mp4", time_left() - 30, ask, compiled=second)
        said["answers"] = ask.said() if ask else "left out in practice: no card"
    finally:
        if server:
            server.kill()
    said["verdict"] = verdict(said["all"], said.get("eight_bit"))
    said["seconds"] = round(time.monotonic() - began, 1)
    keep()
    return said


def eight_bit() -> dict:
    """Practice: the part of the 8 bit is really made, by the makers' code and its own Python, only without a card. Its first run on a card ended just there."""
    model = store.folder("live-face")
    if not (model / "code/flash_head/fp8_gemm.py").is_file():
        return {"left_out": "the code of the makers is not here"}
    if not store.python("face-fast").is_file():
        return {"left_out": "its Python is not here"}
    done = subprocess.run([store.python("face-fast"), "-X", "utf8", REPO / "trainer/gpu/face_server/engine.py", model], capture_output=True, encoding="utf-8", timeout=300, creationflags=no_window())
    last = (done.stdout.strip().splitlines() or [""])[-1]
    return json.loads(last) if done.returncode == 0 and last.startswith("{") else {"problem": (done.stderr.strip().splitlines() or ["it ended without an answer"])[-1][:400]}


def film(name: str, paced: bool, heard: Path, voice: Path, start: Path, out: Path, left: float, ask: "Questions | None", compiled: Path | None = None) -> dict:
    """measure.py in the Python with the parts of the faster way. From its line "ready" on, when everything is compiled, the questions come.
    `compiled`: the folder where PyTorch keeps what it compiled, and finds it again (TORCHINDUCTOR_CACHE_DIR in its tutorial about caching)."""
    env = os.environ | {"TRAINER_FACE_FAST": "" if name == "today" else name, "TRAINER_MEASURE_PACED": "1" if paced else "", "TRAINER_MEASURE_QUICK": "1" if name == "today" else ""}
    if compiled:
        env |= {"TORCHINDUCTOR_CACHE_DIR": str(compiled), "TORCHINDUCTOR_FX_GRAPH_CACHE": "1"}
    program = subprocess.Popen([store.python("face-fast"), "-X", "utf8", REPO / "trainer/gpu/face_server/measure.py", store.folder("live-face"), store.folder("live-face-ear"),
                                start, heard, voice, out, str(left)], stdout=subprocess.PIPE, encoding="utf-8", env=env, creationflags=no_window())
    last = ""
    try:
        for line in program.stdout:
            print(f"{name}: {line}", end="", flush=True)
            if line.startswith("ready") and ask:
                ask.begin()
            last = line.strip() or last
    finally:
        if ask:
            ask.end()
        program.wait()
    return json.loads(last) if last.startswith("{") else {"problem": "The program of the face ended without an answer."}


class Questions:
    """A question every 20 seconds, as a lively class asks: the answer model and his voice work on the same card while the face goes on."""

    def __init__(self, folder: Path, quiet: float = 0.0) -> None:
        """`quiet`: so many seconds of the film before the first question."""
        from ..contract import Avatar
        from ..live.knowledge import Local
        from .live_measure import warm

        self.folder, self.a, self.local = folder, Avatar.model_validate_json((folder / "avatar.json").read_bytes()), Local()
        self.quiet = quiet
        self.loaded, self.rows, self.over, self.asks = warm(self.local.model, self.local.address), [], threading.Event(), None

    def begin(self) -> None:
        self.asks = threading.Thread(target=self._ask, daemon=True)
        self.asks.start()

    def _ask(self) -> None:
        from .live_measure import QUESTIONS, asked

        n = 0
        if self.over.wait(self.quiet):
            return
        while not self.over.wait(EVERY):
            self.rows.append(asked(QUESTIONS[n % len(QUESTIONS)], self.local, self.a, self.folder))
            n += 1

    def end(self) -> None:
        self.over.set()
        if self.asks:
            self.asks.join(60)

    def said(self) -> dict:
        words = sorted(r["first_word"] for r in self.rows if "first_word" in r)
        return {"model": self.loaded, "rows": self.rows} | ({"middle": words[len(words) // 2], "most": words[-1], "answered": len(words)} if words else {"problem": "no question was answered"})


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    data()
    print(json.dumps((again if folder.name in (AGAIN, PRACTICE_AGAIN) else test)(folder, float(sys.argv[2]), float(sys.argv[3])), ensure_ascii=False))
