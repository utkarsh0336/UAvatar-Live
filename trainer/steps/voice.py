"""Step 5 and the sounds of step 7: the voice, made by VoxCPM2 (voice_program.py) from the lists in trainer/data/voice.json.

Every sentence is heard again by faster-whisper as soon as it is made. A missing word: once more, three times at most (trainer/live/sentences.py). All have the
same loudness.
"""
from __future__ import annotations

import functools
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np

from .. import video
from ..checks import result
from ..checks import voice as check
from ..contract import Check, Job, Lesson, LessonStep
from ..files import write
from ..lists import load
from ..live.sentences import ALWAYS, Kept, Made, make as sentence, style, tone_of
from ..live.sound import cut, even, open_wav, wav
from ..live.speech import Spoken
from ..live.spoken import spoken, tongue
from ..names import LESSON
from ..settings import data
from ..tools import HAND

LEAST_KEPT = 0.8  # of the training text: with less the add-on would learn from too little
READING, ADDON = "reading.zip", "addon.safetensors"
ROUNDS, BATCH = 3, 8  # of the training. The maker: one to three rounds are mostly enough for one voice
GAP = 0.12  # seconds between two parts of a line on the board
STUDENTS = ("Daniel", "Maya", "Noa")  # of the training text and the test text

ask = functools.partial(HAND.ask, "voxcpm")


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """One of the four voices to choose from. The first try gives the voice that belongs to the list, each further one another voice."""
    text, about = job.settings["say"], job.settings["about"]
    listed = next((v["seed"] for v in load("voice")["voices"] if v["description"] == about), 10)
    made = sentence(ask, text, about=about, names=[*names_in(), *job.settings.get("names", [])], seed=listed if job.attempt == 1 else 10 * job.attempt)
    write(out / "voice.wav", made.sound)
    return {"voice": "voice.wav"}, [_understood([made], [text], every=True)]


def read(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """The training text in the chosen voice, each sentence in its tone: one zip with the sounds and the list reading.jsonl."""
    text, rows, left_out = load("voice")["training_text"][:job.settings.get("most")], [], []
    with zipfile.ZipFile(out / READING, "w", zipfile.ZIP_STORED) as z:
        for n, row in enumerate(text, 1):
            made = sentence(ask, row["say"], about=style(row["tone"]), like=_file(job, given, "voice"), names=STUDENTS, seed=100 * job.attempt)
            if made.missing:
                left_out.append({"n": n, "text": row["say"], "missing": made.missing, "heard": made.heard})
                continue
            z.writestr(f"sounds/{n:03}.wav", made.sound)
            rows.append({"audio": f"sounds/{n:03}.wav", "text": spoken(row["say"]), "duration": made.seconds, "tone": row["tone"], "tries": made.tries})
        listed = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
        z.writestr("reading.jsonl", listed)
    write(out / "reading.jsonl", listed)
    write(out / "left_out.json", {"left_out": left_out})
    share = len(rows) / len(text)
    return {"sound": READING, "list": "reading.jsonl", "left_out": "left_out.json"}, [
        result("voice", "before playing", share >= LEAST_KEPT, share, "" if share >= LEAST_KEPT else f"Only {len(rows)} of {len(text)} sentences have every word. Choose another voice")]


def train(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """The voice add-on. After each round of the training its state speaks the sentences that were kept back; the one that is understood best stays."""
    reading, styles = out / "reading", load("voice")["style_for_tone"]
    with zipfile.ZipFile(given / job.inputs["sound"]) as z:
        z.extractall(reading)
    done = ask({"train": str(reading), "to": str(out / ADDON), "styles": styles, "rounds": job.settings.get("rounds", ROUNDS), "batch": job.settings.get("batch", BATCH),
                "most": job.settings.get("most", 0), "exact": job.settings.get("exact", 0)})
    states = []
    for state, about in zip(done["states"], done["history"][1:]):
        made = [sentence(ask, text, about=style("calm"), like=_file(job, given, "voice"), addon=state, names=STUDENTS, tries=1, seed=7 + n) for n, text in enumerate(done["kept_back"])]
        states.append((sum(len(m.missing) for m in made), about["kept_back"], Path(state), about, _understood(made, done["kept_back"])))
        about["understood"] = states[-1][-1].value
    _, _, best, about, checked = min(states, key=lambda s: s[:2])
    best.replace(out / ADDON)
    for _, _, state, _, _ in states:
        state.unlink(missing_ok=True)
    shutil.rmtree(reading)
    write(out / "training.json", {k: done[k] for k in ("history", "steps", "lessons", "seconds", "memory_gb")} | {"chosen": about["round"]})
    return {"addon": ADDON, "about": "training.json"}, [checked]


def prove(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """The 20 test sentences. “first_try” is the honest number of the voice: each made once. Then, as in a lesson, one with a missing word is made again. They follow
    one another in one sound, and the list says what was heard."""
    of = job.settings.get("language", "en")
    text = load("voice")["test_text"] if of == "en" else load("test_sentences")[of]
    say = lambda n, tries, more: sentence(ask, text[n], about=style(tone_of(text[n])), like=_file(job, given, "voice"), addon=_file(job, given, "addon"), names=STUDENTS, tries=tries,
                                          seed=1000 * job.attempt + n + 1 + more)
    made = [say(n, 1, 0) for n in range(len(text))]
    first = _understood(made, text, of=of).value
    for n, m in enumerate(made):
        if m.missing and (again := say(n, 2, 1)).understood > m.understood:
            made[n] = again
    sounds = [open_wav(m.sound) for m in made]
    pause = np.zeros(sounds[0][1] * 6 // 10, np.float32)
    write(out / "test.wav", wav(np.concatenate([part for sound, _ in sounds for part in (sound, pause)]), sounds[0][1]))
    write(out / "test.json", {"first_try": first, "sentences": [{"text": t, "heard": m.heard, "missing": m.missing, "seconds": m.seconds} for t, m in zip(text, made)]})
    return {"sound": "test.wav", "list": "test.json"}, [_understood(made, text, of=of)]


def lesson(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """The sample lesson in this voice, or the one of the input "told": every sentence is made and checked before the lesson starts, also those that always come with an
    answer. The strokes of a line begin when their words were heard. `also`: what the school says around a lesson in the language of that lesson."""
    like, addon, bad = _file(job, given, "voice"), _file(job, given, "addon"), []
    told = Lesson.model_validate_json((given / job.inputs["told"]).read_bytes()) if job.inputs.get("told") else Lesson(**load("sample_lesson"))
    kept, names, unheard = Kept(like, addon), names_in(told), []

    def say(text: str, tone: str) -> Made:
        if (made := kept.get(text, tone)) is None:
            made = sentence(ask, text, about=style(tone), like=like, addon=addon, names=names)
            kept.put(text, tone, made)
        if not made.checked:
            unheard.append(text)
        if made.missing:
            bad.append(f"“{text}”: {', '.join(made.missing)}")
        kept.put(text, tone, made, out / "spoken")  # goes with the lesson, wherever it is held
        return made

    def file(name: str, sound: bytes) -> str:
        write(out / f"lesson-audio/{name}.wav", sound)
        return f"lesson-audio/{name}.wav"

    for step in told.steps:
        if step.parts:
            step.audio = file(step.id, with_the_strokes(step, say(", ".join(p.say.rstrip(",") for p in step.parts), "numbers")))
        elif step.say:
            made = say(step.say, tone_of(step.say, step.event, told.mood))
            step.audio, step.seconds = file(step.id, made.sound), round(made.seconds, 2)
    for q in told.questions:
        student = data() / "practice" / q.question_audio  # the students speak with the voices of the kit
        q.question_audio = file(f"{q.id}-question", wav(even(video.read_sound(student, 24000), 24000), 24000)) if student.is_file() else ""
        ready, answer, then = ([say(t, tone_of(t, mood=told.mood)) for t in some if t] for some in ([q.ready_sentence], q.answer, [q.then]))
        q.ready_sentence_audio = file(f"{q.id}-ready", ready[0].sound) if ready else ""
        q.answer_audio = [file(f"{q.id}-answer{n}", m.sound) for n, m in enumerate(answer, 1)]
        q.then_audio = file(f"{q.id}-then", then[0].sound) if then else ""
        q.seconds = round(sum(m.seconds + 0.35 for m in (*ready, *answer, *then)), 1)
    told.when_not_sure.audio = file("not-sure", say(told.when_not_sure.say, tone_of(told.when_not_sure.say, mood=told.mood)).sound)
    for text in job.settings.get("also") or (ALWAYS if told.language == "en" else ()):
        say(text, tone_of(text, mood=told.mood))
    told.sound_minutes, told.practice_voice = round(sum(s.seconds for s in told.steps) / 60, 1), ""
    write(out / LESSON, told.model_dump_json(indent=1).encode())
    return {"lesson": LESSON}, [result("voice", "before playing", None if unheard and not bad else not bad, None, f"A word is missing in {bad[0]}" if bad else check.not_checked(tongue(unheard[0])) if unheard else "")]


# --- helpers ---
def names_in(told: Lesson | None = None) -> list[str]:
    """The ear cannot know how a name is written: these count as understood."""
    return [*load("spoken")["names"], *([told.teacher, *(q.student for q in told.questions)] if told else [])]


def _file(job: Job, given: Path, name: str) -> str:
    """Without the add-on the voice comes from its sound alone. A stand-in from practice mode is no add-on."""
    file = job.inputs.get(name, "")
    return str(given / file) if name == "voice" or file.endswith(".safetensors") else ""


def _understood(made: list[Made], text: list[str], every: bool = False, of: str = "") -> Check:
    """`of`: the language of the avatar. Without it the letters of each sentence tell it. Where no ear for it listened the answer is "not checked", never a share."""
    if unheard := next((t for m, t in zip(made, text) if not m.checked), ""):
        return result("voice", "understood words", None, None, check.not_checked(of or tongue(unheard)))
    missing, many = [w for m in made for w in m.missing], sum(len(check.words(t, of=of)) for t in text)
    if not many:
        return result("voice", "understood words", None, None, "Not checked: there are no words in the text")
    share = round(1 - len(missing) / many, 4)
    ok = not missing if every else share >= check.limit("voice", "understood words").min
    return result("voice", "understood words", ok, share, "" if ok else f"Only {share:.0%} of the words are understood, missing: {', '.join(missing[:8])}")


def with_the_strokes(step: LessonStep, made: Made | Spoken) -> bytes:
    """A line on the board: its words are cut where he breathes, and each part waits until the hand has written the one before."""
    whole, rate = open_wav(made.sound)
    pieces, sound, at = cut(whole, rate, [p.say for p in step.parts]), [], 0
    for p, piece in zip(step.parts, pieces):
        p.at, p.speech_seconds = round(at / rate, 2), round(len(piece) / rate, 2)
        until = len(piece) if p is step.parts[-1] else round(rate * (max(len(piece) / rate, p.write_seconds) + GAP))
        sound += [piece, np.zeros(until - len(piece), np.float32)]
        at += until
    step.seconds = round(max(at / rate, step.parts[-1].at + step.parts[-1].write_seconds), 2)
    return wav(np.concatenate(sound), rate)
