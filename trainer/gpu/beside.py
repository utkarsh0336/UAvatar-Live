"""Do the live face and the expressive voice fit on one rented card? Nobody has measured it. What is known: with an answer every 20 seconds (a language model and this voice) 4 of
208 steps came late (29 December 2026); nobody has let the voice speak the whole time.

    python -m trainer gpu beside            on the card, inside the limit t_beside: the face for so many minutes at the pace of a lesson. In the first half it is alone, in the second
                                            half the voice speaks one expressive sentence after the other on the same card
    python -m trainer gpu beside --practise  the same way without a card, with the drawn face and a tone: a few cents, and it says nothing about the speed
    python -m trainer gpu beside --cost      what it is likely to take

measured.json of the run: "face" (pictures a second and late steps, both halves), "voice" (seconds until a whole sentence is there, work for a second of sound, memory),
"memory_gb" (the most that the whole card held), "verdict" {"fits", "why"}. The voice gives whole sentences: "first sound" here is the whole first sentence, not its beginning.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from .. import store
from ..contract import Avatar
from ..files import write
from ..settings import REPO, data, no_window
from . import cloud

RUN, PRACTICE = "beside-1", "practice-beside"
MINUTES = 6.0
WANTED, LATE_MOST = 25.0, 0.01  # pictures a second; the share of steps that may come late
FIRST_MOST = 2.5  # seconds until the first sentence of an answer is there: 2 to 4 s are the aim of the school for a short answer (docs/school/papers/TARGETS.md)
SAY = (("Oh, well done, that is exactly right!", "praise"), ("Hmm, let me think about that for a moment.", "calm"), ("I am sorry, that was my mistake.", "serious"),
       ("And what do you get, when you take five away from both sides?", "question"), ("Look at this line here, slowly, one step after the other.", "numbers"), ("Wonderful. Shall we try a harder one?", "praise"))


# --- on this PC ---
def expected(minutes: float | None = None) -> dict:
    from .fast import AROUND

    minutes = minutes or MINUTES
    seconds = 60 + 40 + 560 + minutes * 60  # the voice, the network, compiling (measured: 557 s without a pack, far less with one), the film in real time
    return {"seconds_on_the_card": round(seconds), "dollars": round((seconds + AROUND) / 3600 * cloud.per_hour(cloud.rates(), gpu=True), 2),
            "from": "compiling and the face are measured; the voice beside it is not"}


def step(shown: Callable[[str], None] = print, only_cost: bool = False) -> list[dict]:
    from . import prompt14
    from .speaking import left_of

    if only_cost:
        return [expected() | cloud.told(expected(), "beside")]
    _, folder = prompt14.avatar()
    if not any((folder / "lesson").glob("try-*/spoken/*.wav")):  # the face speaks it; without it the card would only say so, and that is paid too
        raise cloud.Refused("This avatar has no sample lesson in its own voice yet, and the face speaks that one in the test.")
    most = left_of("beside", cloud.ledger(), "t")
    run = prompt14.named(RUN, "t", "beside")
    shown(json.dumps({"run": run} | cloud.told(expected(), "beside", most)))
    if not any(e.get("open") and e.get("word") == "beside" for e in cloud.ledger()["steps"]):
        prompt14.upload_avatar(folder, shown)
    entry = cloud.gpu_step("t", "beside", {"run": run, "minutes": MINUTES}, shown, dollars=most)
    said = (entry.get("answer") or {}).get("result") or {}
    if verdict_ := said.get("verdict"):  # only with a good one may a class have this voice (class_card.with_voice)
        write(cloud.folder() / "voice-beside.json", json.dumps(verdict_ | {"run": run, "at": time.strftime("%Y-%m-%d %H:%M")}).encode())
    return [entry]


def practise(shown: Callable[[str], None] = print) -> dict:
    from . import prompt14

    _, folder = prompt14.avatar()
    prompt14.upload_avatar(folder, shown)
    return cloud.cpu_step("practice: the way of the voice beside the live face without a card", "beside", {"run": PRACTICE, "deadline": 480, "minutes": 0.3}, shown)


def verdict(face: dict, voice: dict) -> dict:
    """What the numbers say. None: they say nothing, because no card worked."""
    if problem := face.get("problem") or voice.get("problem"):
        return {"fits": False, "why": problem}
    if face.get("stand_in"):
        return {"fits": None, "why": "practice: the drawn face and a tone say nothing about a card"}
    alone, both = face["halves"][0], face["halves"][-1]
    steps = max(1, face["steps"] // 2)
    wrong = [f"{both['per_second']} pictures a second beside the voice, not {WANTED:.0f} ({alone['per_second']} alone)"] if both["per_second"] < WANTED else []
    wrong += [f"{both['late_steps']} of {steps} steps late beside the voice ({alone['late_steps']} alone)"] if both["late_steps"] > LATE_MOST * steps else []
    wrong += [f"a sentence was there only after {voice['first_sentence']} s, not {FIRST_MOST}"] if voice["first_sentence"] > FIRST_MOST else []
    wrong += [f"the voice needs {voice['work_for_a_second']} s for a second of sound"] if voice["work_for_a_second"] > 1 else []
    return {"fits": not wrong, "why": "; ".join(wrong) or f"{both['per_second']} pictures a second beside the voice, {alone['per_second']} alone; a sentence after {voice['first_sentence']} s"}


# --- in the container ---
def own_voice(folder: Path) -> Path | None:
    """The sound of the voice that the owner chose: the sentences follow it."""
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    file = next((v.file for v in a.voices if v.id == a.voice and v.file), "")
    return folder / file if file and (folder / file).is_file() else None


class Speaks:
    """One expressive sentence after the other, from `quiet` seconds after the face is ready. The form of fast.Questions: begin(), end(), said()."""

    def __init__(self, voice, quiet: float, like: str = "", addon: str = "") -> None:
        from ..live.sentences import style

        self.voice, self.quiet = voice, quiet
        self.asks = [{"say": text, "about": style(tone)} | ({"like": like} if like else {}) | ({"addon": addon} if addon else {}) for text, tone in SAY]
        self.rows: list[dict] = []
        self.over, self.work = threading.Event(), None

    def begin(self) -> None:
        self.work = threading.Thread(target=self._speak, daemon=True)
        self.work.start()

    def _speak(self) -> None:
        if self.over.wait(self.quiet):
            return
        n = 0
        while not self.over.is_set():
            one = time.monotonic()
            try:
                said = self.voice.ask(self.asks[n % len(self.asks)] | {"seed": n + 1})
            except (RuntimeError, OSError, ValueError) as e:
                self.rows.append({"problem": f"{type(e).__name__}: {e}"})
                return
            self.rows.append({k: said[k] for k in ("seconds", "made", "understood", "memory_gb", "problem") if k in said} | {"waited": round(time.monotonic() - one, 2)})
            n += 1
            if said.get("stand_in"):
                self.over.wait(0.2)

    def end(self) -> None:
        self.over.set()
        if self.work:
            self.work.join(60)

    def said(self) -> dict:
        good = [r for r in self.rows if "problem" not in r and r.get("seconds")]
        if not good:
            return {"problem": next((r["problem"] for r in self.rows if "problem" in r), "the voice said nothing beside the face"), "rows": self.rows}
        waited = sorted(r["waited"] for r in good)
        return {"sentences": len(good), "broke": len(self.rows) - len(good), "first_sentence": waited[len(waited) // 2], "slowest_sentence": waited[-1],
                "work_for_a_second": round(sum(r.get("made", 0) for r in good) / sum(r["seconds"] for r in good), 2), "understood": round(sum(r.get("understood") or 0 for r in good) / len(good), 3),
                "memory_gb": max(r.get("memory_gb", 0) for r in good), "rows": self.rows}


def on_the_card() -> float:
    """Gigabytes that the card of this container holds now. 0: there is none."""
    try:
        said = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.split()
        return round(int(said[0]) / 1024, 1) if said and said[0].isdigit() else 0.0
    except (OSError, subprocess.TimeoutExpired):
        return 0.0


def test(root: Path, minutes: float, left: float) -> dict:
    from . import live_measure as live
    from . import voice_door

    began, said = time.monotonic(), {"stand_in": live.STAND_IN, "minutes": minutes}
    folder, most, over = live._avatar(), [0.0], threading.Event()

    def watches() -> None:
        while not over.wait(5):
            most[0] = max(most[0], on_the_card())

    if not live.STAND_IN:  # never on the card of a PC: only in the container
        threading.Thread(target=watches, daemon=True).start()
    voice = speaks = None
    try:
        voice = voice_door.Drawn() if live.STAND_IN else voice_door.program()
        said["voice_alone_gb"] = voice.ready.get("memory_gb")
        like = own_voice(folder)
        speaks = Speaks(voice, quiet=minutes * 30, like=str(like) if like else "")
        heard, sound, start = live.sound_for(folder, root, minutes)
        said["face"] = drawn(heard, start, minutes, speaks) if live.STAND_IN else film(heard, sound, start, root / "face-beside.mp4", left - (time.monotonic() - began) - 30, speaks, root.parent.parent / "kept/face")
    except Exception as e:  # noqa: BLE001 - one that does not fit ends here, and that is the answer
        said["face"] = said.get("face") or {"problem": f"{type(e).__name__}: {str(e).splitlines()[0][:300] if str(e) else ''}"}
    finally:
        over.set()
        if voice and hasattr(voice, "end"):
            voice.end()
    said["voice"] = speaks.said() if speaks else {"problem": "the voice did not begin"}
    said["memory_gb"] = most[0]
    said["verdict"] = verdict(said["face"], said["voice"])
    said["seconds"] = round(time.monotonic() - began, 1)
    (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")
    return said


def drawn(heard: Path, start: Path, minutes: float, speaks: Speaks) -> dict:
    """The same way without a card: the face server with drawn pictures at the pace of a lesson. Its speed says nothing."""
    from .class_try import drawn_server, measure

    with drawn_server() as address:
        speaks.begin()
        try:
            said = [measure(address, heard, start, minutes / 2) for _ in range(2)]
        finally:
            speaks.end()
    return {"stand_in": True, "steps": sum(s.get("sentences", 0) for s in said), "halves": [{"per_second": s.get("per_second"), "late_steps": s.get("late")} for s in said]}


def film(heard: Path, voice: Path, start: Path, out: Path, left: float, speaks: Speaks, kept: Path) -> dict:
    """measure.py with the fastest way, at the pace of a lesson, with what was compiled before."""
    env = os.environ | {"TRAINER_FACE_FAST": "all", "TRAINER_MEASURE_PACED": "1", "TRAINER_FACE_KEPT": str(kept)}
    program = subprocess.Popen([store.python("face-fast"), "-X", "utf8", REPO / "trainer/gpu/face_server/measure.py", store.folder("live-face"), store.folder("live-face-ear"), start, heard, voice, out,
                                str(left)], stdout=subprocess.PIPE, encoding="utf-8", env=env, creationflags=no_window())
    last = ""
    try:
        for line in program.stdout:
            print(f"face: {line}", end="", flush=True)
            if line.startswith("ready"):
                speaks.begin()
            last = line.strip() or last
    finally:
        speaks.end()
        program.wait()
        program.stdout.close()
    return json.loads(last) if last.startswith("{") else {"problem": "The program of the face ended without an answer."}


if __name__ == "__main__":
    at = Path(sys.argv[1])
    at.mkdir(parents=True, exist_ok=True)
    data()
    print(json.dumps(test(at, float(sys.argv[2]), float(sys.argv[3])), ensure_ascii=False))
