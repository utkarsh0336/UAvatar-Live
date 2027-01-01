"""How well the ear of this computer hears: 100 questions for each language, spoken by real people, and which of their words came back.

    python -m trainer.checks.hear sheet he spoken_questions.json D:/recordings     what is to be read aloud, and recordings.csv with a line for each recording
    python -m trainer.checks.hear measure D:/recordings [--first 20] [--noise 10]    hears every file of recordings.csv, writes heard.json and says the word faults
    python -m trainer.checks.hear try spoken_questions.json D:/try [--first 10]      English only, with the voice that Windows has: it tries the program, it says nothing about people

The questions: school/modules/languages/spoken_questions.json. recordings.csv: file, language, n (the number of the question), accent, noise; the last two in words of your own.
A recording is a WAV of any rate. `--noise 10` lays a steady noise over it, 10 dB below the voice, so that the same recording is heard in a quiet and in a loud room.
Word faults: words left out, put in or heard as another one, for each hundred words that were said. Figures and number words are the same (trainer/checks/tongues.py).
Whether the class then knew what was asked: python -m school.modules.languages meaning D:/recordings/heard.json

The recordings are voices of people: only with their yes, never in this folder of the repository, and gone after the measuring (docs/school/papers/LANGUAGES.md).
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..languages import CODES, missing_ear
from ..live.sound import open_wav, slower_rate, wav
from .voice import words

RATE = 16000
COLUMNS = ("file", "language", "n", "accent", "noise")
type Hears = Callable[[bytes, str], str | None]


def faults(said: str, heard: str, language: str) -> tuple[int, int]:
    """(words left out, put in or changed, words said)."""
    a, b = words(said, of=language), words(heard, of=language)
    row = list(range(len(b) + 1))
    for i, w in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, v in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (w != v))
    return row[-1], len(a)


def loud(sound: np.ndarray, rate: int) -> np.ndarray:
    """The pieces of 20 ms in which somebody speaks."""
    size = max(1, rate // 50)
    parts = sound[:len(sound) // size * size].reshape(-1, size)
    power = (parts ** 2).mean(axis=1) if len(parts) else np.zeros(0)
    return parts[power > power.max() * 0.01] if len(power) and power.max() else parts


def with_noise(sound: np.ndarray, rate: int, below: float) -> np.ndarray:
    """A steady noise as of a fan, `below` dB quieter than the voice. Always the same one, so that two ears are measured with the same."""
    heights = np.fft.rfft(np.random.default_rng(7).standard_normal(len(sound)))
    heights[1:] /= np.sqrt(np.arange(1, len(heights)))
    noise = np.fft.irfft(heights, len(sound))
    voice = np.sqrt((loud(sound, rate) ** 2).mean())
    made = sound + noise / np.sqrt((noise ** 2).mean()) * voice / 10 ** (below / 20)
    return (made / max(1.0, np.abs(made).max())).astype(np.float32)


@dataclass
class Row:
    questions: int = 0
    faults: int = 0
    words: int = 0
    exact: int = 0
    silent: int = 0
    """Nothing came back at all."""

    def line(self) -> str:
        return f"{self.questions:4} questions, {100 * self.faults / max(1, self.words):5.1f} word faults in 100 words, {self.exact} without a fault" + (f", {self.silent} not heard at all" if self.silent else "")


def measure(folder: Path, questions: dict[str, list[dict]], hears: Hears, first: int = 0, noise: float | None = None) -> tuple[list[dict], dict[tuple[str, str, str], Row]]:
    with (folder / "recordings.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["file"] and (folder / r["file"]).is_file()]
    out, table = [], {}
    for r in rows[:first or None]:
        language, n = r["language"], int(r["n"])
        said = questions[language][n - 1]["say"]
        sound, rate = open_wav((folder / r["file"]).read_bytes())
        if noise is not None:
            sound = with_noise(sound, rate, noise)
        small = slower_rate(sound, rate, RATE) if rate != RATE else sound
        heard = hears((np.clip(small, -1, 1) * 32767).astype("<i2").tobytes(), language)
        if heard is None:
            missing = missing_ear(language)
            raise LookupError(f"This computer has no ear for {language}." + (f" It needs {missing.source} ({missing.gb} GB, {missing.licence})." if missing else ""))
        wrong, many = faults(said, heard, language)
        room = "; ".join(x for x in (r.get("noise", ""), f"noise {noise:g} dB below" if noise is not None else "") if x)
        out.append({"language": language, "n": n, "said": said, "heard": heard, "faults": wrong, "words": many, "accent": r.get("accent", ""), "noise": room})
        for key in ((language, "", ""), (language, r.get("accent", ""), room)):
            row = table.setdefault(key, Row())
            row.questions, row.faults, row.words, row.exact, row.silent = row.questions + 1, row.faults + wrong, row.words + many, row.exact + (not wrong), row.silent + (not heard.strip())
    return out, table


def sheet(language: str, questions: list[dict], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"read-aloud-{language}.txt").write_text("\n".join(f"{q['n']:3}  {q['say']}" for q in questions) + "\n", "utf-8")
    there = (folder / "recordings.csv").read_text("utf-8-sig") if (folder / "recordings.csv").is_file() else ",".join(COLUMNS) + "\n"
    (folder / "recordings.csv").write_text("\ufeff" + there + "".join(f"{language}-{q['n']:03}.wav,{language},{q['n']},,\n" for q in questions if f"{language}-{q['n']:03}.wav" not in there), "utf-8")
    return folder / f"read-aloud-{language}.txt"


def of_this_computer() -> Hears:
    from ..live.speech import Speech
    ear = Speech()
    return lambda sound, language: ear.hear(sound, language=language)


def made_here(questions: list[dict], folder: Path, first: int) -> None:
    """Recordings by the voice of Windows, for a try of the program."""
    from ..live import windows
    folder.mkdir(parents=True, exist_ok=True)
    step, lines = max(1, len(questions) // first), []
    for q in questions[::step][:first]:
        (folder / f"try-{q['n']:03}.wav").write_bytes(windows.shared().speak(q["say"])[0])
        lines.append(f"try-{q['n']:03}.wav,en,{q['n']},voice of Windows (no person),\n")
    (folder / "recordings.csv").write_text("\ufeff" + ",".join(COLUMNS) + "\n" + "".join(lines), "utf-8")


def tell(table: dict[tuple[str, str, str], Row]) -> Iterable[str]:
    for (language, accent, room), row in sorted(table.items()):
        yield f"{language} {'all' if not accent and not room else ', '.join(x for x in (accent, room) if x):45} {row.line()}"


def main(args: list[str]) -> int:
    options = {m[1]: float(args[i + 1]) for i, a in enumerate(args[:-1]) if (m := re.fullmatch(r"--(first|noise)", a))}
    plain = [a for i, a in enumerate(args) if not a.startswith("--") and not (i and args[i - 1].startswith("--"))]
    first = int(options.get("first", 0))
    match plain:
        case ["sheet", language, questions, folder] if language in CODES:
            print(sheet(language, json.loads(Path(questions).read_text("utf-8"))[language], Path(folder)))
            return 0
        case ["try", questions, folder]:
            os.environ.setdefault("TRAINER_PRACTICE_SPEECH", "windows")
            made_here(json.loads(Path(questions).read_text("utf-8"))["en"], Path(folder), first or 10)
            (Path(folder) / "questions.json").write_bytes(Path(questions).read_bytes())
            first = 0
        case ["measure", folder]:
            pass
        case _:
            print(__doc__)
            return 2
    folder = Path(folder)
    asked = next((p for p in (folder / "questions.json", Path(__file__).parents[2] / "school/modules/languages/spoken_questions.json") if p.is_file()), None)
    if not asked:
        print("The questions are missing: lay spoken_questions.json as questions.json beside recordings.csv.")
        return 2
    try:
        heard, table = measure(folder, json.loads(asked.read_text("utf-8")), of_this_computer(), first, options.get("noise"))
    except LookupError as e:
        print(e)
        return 1
    (folder / "heard.json").write_text(json.dumps(heard, ensure_ascii=False, indent=1), "utf-8")
    print("\n".join(tell(table)) or "recordings.csv names no file that is there.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
