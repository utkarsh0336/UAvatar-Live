"""Makes the sentences of ready.py with VoxCPM2 and hears each of them. Runs in the Python of VoxCPM2 (envs/voxcpm); needs VOICES_READY, VOICES_FOLDER, TRAINER_DATA.

    python -m benchmark.voices.ready_make 18:12 [n]        until that time of today, or until VOICES_READY/STOP is there, or until all (or the first n) are made

One file for each sentence, <avatar>/<...>.flac (24 kHz, one channel, -20 LUFS), and <avatar>/index.json: {key: {file, text, voice, seed, seconds, heard, state}}. Both are written
at once, so it goes on where it stopped. The card makes the next sentence while the ear hears the last ones, with 4 threads: base.en, which is
quick, and where that hears something wrong small.en, which is better. Neither is told what will be said. A bad one is made again, twice at most; then the
last try lies in <avatar>/left-out/ and its state is "left out".
"""
from __future__ import annotations

import datetime
import json
import os
import queue
import re
import sys
import threading
import time
from difflib import SequenceMatcher
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TQDM_DISABLE": "1"}
REPO = Path(__file__).resolve().parents[2]

import numpy as np  # noqa: E402

from .hear import MODEL, Ear, plain  # noqa: E402
from .lines import room  # noqa: E402
from .sound import even, level, manner, read  # noqa: E402

RATE, SEEDS = 24000, (1, 2, 3)
BEFORE, AFTER = .03, .2  # seconds of silence: in a call the answer begins at once


def squash(text: str) -> str:
    """Letters and figures only; the ear writes an O for a zero and parts words as it likes."""
    return re.sub(r"[^a-z0-9]", "", plain(text).replace("milliliters", "ml"))


def like(part: str, whole: str) -> float:
    """How well the best place of `whole` fits to `part`."""
    if part in whole:
        return 1.0
    n = len(part)
    return max((SequenceMatcher(None, part, whole[i:i + m], autojunk=False).ratio() for m in (n - 1, n, n + 1) for i in range(max(1, len(whole) - m + 1))), default=0.0)


def wrong(row: dict, heard: str, seconds: float, sound: np.ndarray) -> str:
    """"" or what is wrong. Numbers and codes must be right to the last figure; names must sound right; of the other words the ear may miss a few."""
    words = len(row["say"].split())
    if not words / 6 < seconds < 3 + words / 1.1:
        return f"{seconds:.1f} s for {words} words"
    loud = level(sound, RATE) > .01
    if len(loud) and (gap := max((len(x) for x in "".join("x" if a else " " for a in loud).strip().split("x")), default=0)) > 130:
        return f"{gap / 100:.1f} s of silence inside"
    a, b = plain(row["text"]), plain(heard)
    figures = lambda t: "".join(re.findall(r"\d", re.sub(r"(?<=\d)[ -]?o(?=\b|\d)", "0", t)))  # noqa: E731
    if figures(b) not in (figures(a), figures(plain(row["say"]))):  # "Phase-II" is a number only when it is said
        return f"numbers: {figures(a)} / {figures(b)}"
    a, b = squash(row["text"]), squash(heard)
    for name in row["names"]:
        if like(squash(name), b) < .8 or "vein" in name and re.search(r"v[iy]ne|wing\b", heard, re.I):
            return f"name: {name}"
    if (same := SequenceMatcher(None, a, b, autojunk=False).ratio()) < (.86 if len(a) > 20 else .75):
        return f"words: {same:.2f}"
    return ""


def moved(old: Path, new: Path) -> None:
    """Windows refuses it for a moment when another program (virus scanner, backup) looks at the file. Then the next sentence writes the index."""
    for _ in range(30):
        try:
            os.replace(old, new)
            return
        except PermissionError:
            time.sleep(.1)
    print(f"  not moved: {old.name}", flush=True)


def other(sound: np.ndarray, usual: float) -> tuple[float, str]:
    """(height in hertz, "" or what is wrong): a short sentence now and then comes in the voice of somebody else."""
    hertz = manner(sound, RATE, 1)["hertz"]
    return hertz, f"another voice: {hertz:.0f} Hz, usual are {usual:.0f}" if hertz and not .72 < hertz / usual < 1.4 else ""


class Index:
    def __init__(self, folder: Path) -> None:
        self.folder, self.lock = folder, threading.Lock()
        self.of = {}
        for avatar in ("eitan", "nancy"):
            file = folder / avatar / "index.json"
            self.of[avatar] = json.loads(file.read_text("utf-8")) if file.is_file() else {}

    def put(self, row: dict, entry: dict) -> None:
        with self.lock:
            self.of[row["avatar"]][row["key"]] = entry
            file = self.folder / row["avatar"] / "index.json"
            file.with_suffix(".new").write_text(json.dumps(self.of[row["avatar"]], indent=0, ensure_ascii=False), "utf-8")
            moved(file.with_suffix(".new"), file)


def main(until: str, most: int = 10**9) -> int:
    import soundfile
    ready, voices = Path(os.environ["VOICES_READY"]), Path(os.environ["VOICES_FOLDER"]) / "raw"
    end = datetime.datetime.combine(datetime.date.today(), datetime.time.fromisoformat(until)).timestamp()
    rows, index = json.loads((ready / "list.json").read_text("utf-8"))[:most], Index(ready)
    before = lambda r: index.of[r["avatar"]].get(r["key"], {})  # noqa: E731
    usual = {a: manner(*read(voices / f"reference-{a}.wav"), 1)["hertz"] for a in index.of}
    for row in rows:
        if before(row).get("state") == "good" and "hertz" not in before(row):
            hertz, bad = other(soundfile.read(ready / row["avatar"] / row["file"], dtype="float32")[0], usual[row["avatar"]])
            index.of[row["avatar"]][row["key"]] |= {"hertz": hertz} | ({"state": "again", "why": bad} if bad else {})
            if bad:
                print(f"  {row['avatar']}: {bad} | {row['text'][:80]}", flush=True)
    unheard = [r for r in rows if before(r).get("state") == "not heard yet" and (ready / r["avatar"] / r["file"]).is_file()]
    todo = [(r, min(SEEDS.index(before(r)["seed"]) + 1, len(SEEDS) - 1) if before(r).get("state") == "again" else 0) for r in rows if r not in unheard and before(r).get("state") not in ("good", "left out")]
    stop = lambda spare: time.time() > end - spare or (ready / "STOP").exists()  # noqa: E731
    for row in rows:  # judged by the rules of today, from what was heard
        old, there = before(row), ready / row["avatar"] / "left-out" / row["file"]
        if old.get("state") == "left out" and there.is_file() and not wrong(row, old["heard"], old["seconds"], soundfile.read(there, dtype="float32")[0]) and not old["why"].startswith("another voice"):
            moved(there, ready / row["avatar"] / row["file"])
            index.put(row, {k: v for k, v in old.items() if k != "why"} | {"state": "good"})
    print(f"{len(todo)} of {len(rows)} are to be made, until {until}", flush=True)
    if not todo or stop(25):
        return 0
    room(6)
    import torch
    sys.path.insert(0, str(REPO / "trainer/steps"))
    from voice_program import GUIDE, STEPS, load
    from voice_loop import Loop
    voice = load(Path(os.environ["TRAINER_DATA"]) / "models/VoxCPM2")
    voice._inference = Loop(voice)
    who = {a: voice.build_prompt_cache(reference_wav_path=str(voices / f"reference-{a}.wav")) for a in index.of}
    quick = Path(os.environ["TRAINER_DATA"]) / "models/whisper-base.en"
    ears = [Ear(m, threads=4) for m in ((quick, MODEL) if quick.is_dir() else (MODEL,))]
    again, waiting, count = queue.Queue(), queue.Queue(), {"good": 0, "again": 0, "left out": 0}

    def listen() -> None:
        while (job := waiting.get()) is not None:
            row, tried, sound, entry = job
            file = ready / row["avatar"] / row["file"]
            try:
                for ear in ears:
                    heard = ear.hear(sound, RATE)
                    if not (bad := wrong(row, heard, entry["seconds"], sound)):
                        break
                if not bad:
                    entry["hertz"], bad = other(sound, usual[row["avatar"]])
            except Exception as e:  # noqa: BLE001 - one sentence must not end the night
                heard, bad = "", f"{type(e).__name__}: {e}"
            if bad and tried + 1 < len(SEEDS):
                count["again"] += 1
                again.put((row, tried + 1))
                index.put(row, entry | {"heard": heard, "state": "again", "why": bad})
            elif bad:
                (file.parent / "left-out").mkdir(exist_ok=True)
                moved(file, file.parent / "left-out" / file.name)
                count["left out"] += 1
                index.put(row, entry | {"heard": heard, "state": "left out", "why": bad})
            else:
                count["good"] += 1
                index.put(row, entry | {"heard": heard, "state": "good"})
            if bad:
                print(f"  {row['avatar']} try {tried + 1}: {bad} | {row['text'][:110]} | {heard[:140]}", flush=True)
            waiting.task_done()

    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    for row in unheard:
        waiting.put((row, SEEDS.index(before(row)["seed"]), soundfile.read(ready / row["avatar"] / row["file"], dtype="float32")[0], {k: v for k, v in before(row).items() if k != "state"}))
    began, made, sounds = time.time(), 0, 0.0
    todo = iter(todo)
    while not stop(25):
        try:
            row, tried = again.get_nowait()
        except queue.Empty:
            row, tried = next(todo, (None, 0))
            if row is None:
                if waiting.unfinished_tasks:
                    time.sleep(.2)
                    continue
                if again.empty():
                    break
                continue
        torch.manual_seed(SEEDS[tried])
        voice._inference.until = time.monotonic() + 60
        steps = 14 + 4 * len(row["say"].split()) + 2 * sum(c.isdigit() for c in row["say"])
        try:
            sound = voice.generate_with_prompt_cache(f"({row['how']}){row['say']}", who[row["avatar"]], max_len=steps, inference_timesteps=STEPS, cfg_value=GUIDE)[0].squeeze(0).numpy()
        except Exception as e:  # noqa: BLE001
            print(f"  not made: {type(e).__name__}: {e} | {row['text'][:80]}", flush=True)
            torch.cuda.empty_cache()
            continue
        sound = even(sound, voice.sample_rate, BEFORE, AFTER)
        file = ready / row["avatar"] / row["file"]
        file.parent.mkdir(parents=True, exist_ok=True)
        soundfile.write(file, sound, RATE, format="FLAC", subtype="PCM_16")
        entry = {"file": row["file"], "text": row["text"], "part": row["part"], "voice": f"VoxCPM2, reference-{row['avatar']}.wav", "how": row["how"], "seed": SEEDS[tried], "seconds": round(len(sound) / RATE, 2)}
        index.put(row, entry | {"state": "not heard yet"})
        waiting.put((row, tried, sound, entry))
        made, sounds = made + 1, sounds + len(sound) / RATE
        if made % 10 == 0:
            print(f"{time.strftime('%H:%M:%S')} made {made}, {60 * made / (time.time() - began):.1f} a minute, {sounds / 60:.1f} minutes of sound, {waiting.unfinished_tasks} wait for the ear, {count}", flush=True)
    while waiting.unfinished_tasks and not stop(2):
        time.sleep(.2)
    print(f"{time.strftime('%H:%M:%S')} END made {made} in {(time.time() - began) / 60:.1f} minutes, {count}, {waiting.unfinished_tasks} not heard yet", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], *map(int, sys.argv[2:3])))
