"""VoxCPM2 told how to speak: makes the clips, hears them and counts. Needs the graphics card for `clips`, `pilot`, `make`, `same`, `small` (5.5 GB, `small` 3.2), nothing else does.

    set VOICES_FOLDER (private, outside of the repository), TRAINER_DATA, VOICES_MODELS, VOICES_LIKE (the folder with reference-eitan.wav and reference-nancy.wav)

    python -m benchmark.voices.manners_run start          the three reference voices are put into the folder, and other made-up voices to compare with
    python -m benchmark.voices.manners_run clips          reference clips of each voice in four manners; `take` chooses them by the numbers
    python -m benchmark.voices.manners_run pilot          which way of telling works: two voices, four manners, all ways, three tries
    python -m benchmark.voices.manners_run make [way]     every line by every voice, plain and told, five tries of each; the teacher also as the lesson speaks today
    python -m benchmark.voices.manners_run same [way]     one sentence without a feeling, in every manner
    python -m benchmark.voices.manners_run sorry          "I am sorry" told in four ways, six tries of each (manners_table.py sorry)
    python -m benchmark.voices.manners_run small          the smaller form of the model: only the clock and the words
    python -m benchmark.voices.manners_run kokoro         the same lines as the call speaks them today (processor)
    python -m benchmark.voices.manners_run hear           every word, and the numbers of the manner (processor); goes on where it stopped
    python -m benchmark.voices.manners_run check [way]    the same seed through voice_program.py as it is: is the sound in pieces the same sound?

spoken.jsonl: one line for each clip with the clock. heard.jsonl: one for each clip with words and numbers. manners_table.py makes tables of both, manners_page.py the page.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from .lines import room
from .manners import AGAIN, CLIPS, LINES, MAIN, MANNERS, PILOT, SORRY, WAYS, WHO, about, add, folder, manner_of, name_of, parts, rows, text_of
from .sound import read, save, to_rate

REPO = Path(__file__).resolve().parents[2]
TRAINER = Path(os.environ.get("TRAINER_DATA") or "trainer-data-is-not-set")
TEACHER = "avatars/eitan/voices/calm/try-02/voice.wav"  # the voice that the AI teacher has (avatar.json, "voice": "calm"), made from a description
TONES = {"calm": "calm and clear", "numbers": "clear, a short pause between the numbers", "question": "open and curious", "praise": "happy and warm", "serious": "quiet and serious",
         "lead": "friendly and decided"}  # as trainer/data/voice.json says it today: test_manners.py compares both
STAND_IN = ("am_michael", {"calm": .95, "numbers": .9, "question": 1.0, "praise": 1.03, "serious": .92, "lead": 1.0})  # Kokoro where the teacher's own voice has no place (trainer/live/speech.py)


def card(need: float, patience: float = 3600) -> None:
    """Looks first. When somebody else needs the card, this one waits: 20 seconds in between, an hour at most."""
    began, told = time.time(), False
    while True:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.free,utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip()
        enough = bool(out) and float(out.split(",")[2]) / 1024 >= need
        if enough or not told:
            print(time.strftime("%H:%M:%S"), "card (used, free in MB, work in %):", out or "none", "" if enough else f"{need} GB are wanted: waiting", flush=True)
            told = True
        if enough or not need:
            return
        if not out or time.time() - began > patience:
            raise SystemExit("The card did not become free: not started")
        time.sleep(20)


def like(who: str, clip: str = "") -> Path:
    return folder() / "raw" / "like" / f"{who}{'-' + clip if clip else ''}.wav"


def job(who: str, line: str, way: str, seed: int, **more) -> dict:
    manner = manner_of(line)
    return {"name": name_of(who, line, way, seed), "say": text_of(line), "about": about(manner, way) if way in WAYS else "", "like": str(like(who, manner if way.startswith("clip") else "")), "seed": seed} | more


def jobs(what: str, way: str = "words") -> list[dict]:
    if what == "clips":
        return [job(w, f"clip-{m}", "full", s) for w in WHO for m in CLIPS for s in range(1, 5)]
    if what == "pilot":
        lines = {"glad": "good", "sorry": "bad", "surprised": "surprise", "explain": "slow"}
        out = [job(w, lines[m], x, s) for w in ("jarvis", "nancy") for m in CLIPS for x in WAYS for s in PILOT]
        return out + [job(w, lines[m], x, s, name=name_of(w, lines[m], f"{x}-guide3", s), guide=3.0) for x in ("words", "strong") for w in ("jarvis", "nancy") for m in CLIPS for s in PILOT]
    if what == "make":
        today = [job("teacher", x.id, "today", s, about=TONES[x.tone]) for x in LINES for s in MAIN]
        return [job(w, x.id, y, s) for w in WHO for x in LINES for y in ("plain", way) for s in MAIN] + today
    if what == "same":
        return [job(w, f"same-{m}", way, s) for w in WHO for m in MANNERS for s in MAIN] + [job(w, "same-neutral", "plain", s) for w in WHO for s in MAIN]
    if what == "sorry":
        lines = [(w, x.id) for x in LINES if x.manner == "sorry" for w in WHO if w in x.who]
        return [job(w, x, way, s, about=words) for w, x in lines for way, words in ({"plain": ""} | SORRY).items() for s in AGAIN]
    if what == "small":
        return [job(w, x.id, way, s, name=name_of(w, x.id, "small", s)) for w in WHO for x in LINES for s in MAIN[:1]]
    raise SystemExit(__doc__)


def speak(todo: list[dict], small: bool = False) -> None:
    file = folder() / "spoken.jsonl"
    done = rows(file)
    todo = [j | {"to": str(folder() / "raw" / (j["name"] + ".wav"))} for j in todo if "problem" in done.get(j["name"], {"problem": ""})]
    if not todo:
        print("everything is there")
        return
    room(7)
    card(3.8 if small else 5.8)
    began = time.time()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}  # nothing is written into the folder of the trainer
    p = subprocess.Popen([str(TRAINER / "envs/voxcpm/Scripts/python.exe"), str(Path(__file__).with_name("manners_speak.py")), str(TRAINER / "models/VoxCPM2"), *["small"] * small],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", env=env)
    try:
        p.stdin.write(json.dumps(todo[0]) + "\n")
        p.stdin.flush()
        hello = p.stdout.readline()
        if not hello:
            raise SystemExit("VoxCPM2 ended by itself: see above")
        print(hello.strip(), "process", p.pid, flush=True)
        for n, j in enumerate(todo):
            if n:
                p.stdin.write(json.dumps(j) + "\n")
                p.stdin.flush()
            row = json.loads(p.stdout.readline())
            add(file, row | {k: j[k] for k in ("say", "about", "seed")} | {"like": Path(j["like"]).name, "guide": j.get("guide", 2.0), "small": small})
            if "problem" in row or n % 20 == 0:
                print(time.strftime("%H:%M:%S"), n + 1, "of", len(todo), row, flush=True)
            if (folder() / "STOP").exists():
                print("STOP is there: ended")
                break
    finally:
        p.stdin.close()
        p.wait(60)
    print(f"{time.time() - began:.0f} s", flush=True)
    card(0)


def start() -> None:
    """The voices themselves, and other voices that are not them: two or three men and women that VoxCPM2 made from a description for the choice of 30 December."""
    given = Path(os.environ["VOICES_LIKE"])
    for who, file in {"jarvis": given / "reference-eitan.wav", "nancy": given / "reference-nancy.wav", "teacher": TRAINER / TEACHER}.items():
        like(who).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, like(who))
        print(WHO[who], "speaks like", file.name, round(len(read(file)[0]) / read(file)[1], 2), "s")
    others = [*(given / "voxcpm-choose").glob("*/[0-9]-[0-9].wav"), *(TRAINER / "avatars/eitan/voices").glob("*/try-02/voice.wav")]
    for file in others:
        if any(file.read_bytes() == like(w).read_bytes() for w in WHO):
            continue  # that one is the voice itself
        name = f"{file.parent.name}-{file.stem}" if file.stem != "voice" else f"teacher-{file.parents[1].name}"
        (folder() / "raw/others").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, folder() / "raw/others" / f"{name}.wav")


def take() -> None:
    """Of each four clips in a manner the one with every word that is nearest to the voice itself. Needs `hear` and manners_who."""
    heard, near = rows(folder() / "heard.jsonl"), dict(np.load(folder() / "who.npz"))
    for who in WHO:
        own = near[like(who).relative_to(folder()).as_posix()]
        for m in CLIPS:
            tries = [n for n in heard if n.startswith(f"{who}/clip-{m}/")]
            alike = lambda n: float((near[f"raw/{n}.wav"] * own).sum(1).mean())  # noqa: E731
            best = max(tries, key=lambda n: (heard[n]["right"], alike(n)))
            shutil.copyfile(folder() / "raw" / f"{best}.wav", like(who, m))
            print(best, heard[best]["right"], "likeness", round(alike(best), 3), {k: heard[best][k] for k in ("quick", "hertz", "wide", "pauses", "loud")})


def kokoro() -> None:
    """Jarvis and Nancy: the class of the call itself (voice_choice.Mixed, kokoro-best), sentence by sentence with its pauses. The teacher: the stand-in of the lesson."""
    from uav_backend.speech import KokoroTTS
    from uav_backend.voice_choice import BEST, Mixed

    from .kokoro_voices import MODEL
    tts = KokoroTTS(str(MODEL / "kokoro-v1.0.onnx"), str(MODEL / "voices-v1.0.bin"))
    tts.warm()
    for who in WHO:
        mixed = Mixed(tts, BEST[{"jarvis": "eitan"}.get(who, who)]) if who != "teacher" else None
        for line in LINES:
            firsts, tooks = [], []
            for _ in range(5):  # the same sound each time: only the clock is read five times
                began, first, pieces = time.perf_counter(), 0.0, []
                for s in re.split(r"(?<=[.?!])\s+", line.say) if mixed else [line.say]:
                    if pieces:
                        pieces.append(np.zeros(int(mixed.rest(before) * 24000), np.float32))  # noqa: F821 - set at the end of the loop
                    pieces.append(mixed.make(mixed.as_said(s))[0] if mixed else tts.k.create(s, voice=STAND_IN[0], speed=STAND_IN[1][line.tone], lang="en-us")[0])
                    first, before = first or time.perf_counter() - began, s  # noqa: F841
                firsts.append(first), tooks.append(time.perf_counter() - began)
            sound, name = np.concatenate(pieces), name_of(who, line.id, "kokoro", 1)
            save(folder() / "raw" / f"{name}.wav", sound, 24000)
            add(folder() / "spoken.jsonl", {"name": name, "say": line.say, "about": "", "seed": 1, "first": round(float(np.median(firsts)), 3), "first_worst": round(max(firsts), 3), "share": round(float(np.median(tooks)) / (len(sound) / 24000), 3), "seconds": round(len(sound) / 24000, 3), "memory_gb": 0})
        print(WHO[who], "made", flush=True)


def hear() -> None:
    from .hear import Ear, compare
    from .manners_measure import measure
    spoken, file, ear = rows(folder() / "spoken.jsonl"), folder() / "heard.jsonl", None
    heard, must = rows(file), {x.id: [list(m) for m in x.must] for x in LINES}
    todo = [r for n, r in spoken.items() if "problem" not in r and heard.get(n, {}).get("of") != (folder() / "raw" / f"{n}.wav").stat().st_mtime_ns]
    began = time.time()
    for n, r in heard.items():  # the rules of today for what was heard before
        if n in spoken and r | (new := compare(spoken[n]["say"], r["heard"], must.get(parts(n)[1], []))) != r:
            add(file, r | new)
    for n, r in enumerate(todo):
        if ear is None:
            if os.environ.get("VOICES_EAR_ON") == "cuda":
                card(2)
            ear = Ear()
        clip = folder() / "raw" / f"{r['name']}.wav"
        mark, (sound, rate) = clip.stat().st_mtime_ns, read(clip)
        add(file, {"name": r["name"], "of": mark} | compare(r["say"], ear.hear(sound, rate), must.get(parts(r["name"])[1], [])) | measure(sound, rate, len(r["say"].split())))
        if n % 50 == 0:
            print(time.strftime("%H:%M:%S"), n + 1, "of", len(todo), flush=True)
    print(f"{len(todo)} heard in {time.time() - began:.0f} s", flush=True)


def check(told: str = "words") -> None:
    """voice_program.py makes the whole sentence and gives it out then: the same seed must be the same sentence."""
    from .manners_measure import one_sound
    from .voxcpm_voices import Program
    card(5.8)
    p, out = Program(), {}
    try:
        for who, line, way in (("jarvis", "bad", told), ("nancy", "good", told), ("teacher", "slow", "plain")):
            sound, rate, m = p.say(text_of(line), about(manner_of(line), way), MAIN[0], like(who))
            name = name_of(who, line, way, MAIN[0])
            save(folder() / "raw/whole" / f"{name.replace('/', '-')}.wav", sound, rate)
            pieces, rate2 = read(folder() / "raw" / f"{name}.wav")
            out[name] = {"one_sound": round(one_sound(to_rate(pieces, rate2), to_rate(sound, rate)), 4), "whole_s": m["seconds"], "made_s": m["made"], "heard": m["heard"], "missing": m["missing"]}
            print(name, out[name], flush=True)
    finally:
        p.close()
    (folder() / "check.json").write_text(json.dumps(out, indent=1), "utf-8")
    card(0)


def main(args: list[str]) -> int:
    what, way = args[0], (args[1:] or ["words"])[0]
    if what in ("start", "take", "kokoro", "hear", "check"):
        globals()[what](*args[1:])
    else:
        speak(jobs(what, way), small=what == "small")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
