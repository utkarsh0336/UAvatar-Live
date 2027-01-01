"""Face and lips: the starting picture of each mood, and the film that shows once what the live face can do.

    python -m trainer.steps.face film ["Hello, class."] [--avatar eitan] [--picture face.png] [--out film.mp4]    the live face speaks this text in his own voice, not live, on the card of this PC
    python -m trainer.steps.face pictures [--avatar eitan]                                 the best picture of each expression, which is where the live face begins

The film needs the model once: python -m trainer.store get live-face
"""
from __future__ import annotations

import argparse
import io
import json
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from .. import store
from ..contract import Avatar, Check, Job
from ..files import write
from ..lists import load
from ..live.head import points_of
from ..names import STARTS
from ..settings import REPO, data, no_window
from ..tools import HAND, Ended, card_is_taken
from ..video import read_clip

EYES = ((159, 145, 33, 133), (386, 374, 362, 263))  # each: upper lid, lower lid, both corners
SURE = 0.3  # of checks/lips.py: below it the distance between lips and voice says nothing
BLINK = 4  # pictures before and after, at 25 a second
LIPS_SHUT = 0.02  # of the face: as the check "mouth" of a pose
SHOWS_TEETH = ("big_smile", "laugh")  # here an open mouth belongs to it
TEXT = ("Hello, class. Today we solve a small riddle. Three times a number, plus five, is twenty. Which number is it? First we take away five on both sides. "
        "Then three times the number is fifteen. And now we divide by three. The number is five. Is it clear now?")


# --- the starting picture of a mood ---
def _shape(points: np.ndarray) -> np.ndarray:
    """The points of a face without its place, its size and its angle: what is left is the expression, and how far he turns."""
    p = points[:, :2] - points[[33, 263, 1], :2].mean(axis=0)
    eyes = points[263, :2] - points[33, :2]
    turn = math.atan2(eyes[1], eyes[0])
    return p @ np.float32([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]]) / max(float(np.linalg.norm(points[10, :2] - points[152, :2])), 1)


def _eyes(points: np.ndarray) -> float:
    return float(np.mean([np.linalg.norm(points[a, :2] - points[b, :2]) / max(float(np.linalg.norm(points[c, :2] - points[d, :2])), 1e-6) for a, b, c, d in EYES]))


def best(pictures: list[Image.Image], expression: str) -> int | None:
    """The picture that shows the expression most, with open eyes and, where it belongs so, closed lips. For "neutral" the calmest one. None: no face is seen."""
    seen: dict[int, np.ndarray] = {}
    near = None
    for i, picture in enumerate(pictures):
        found = (near and points_of(picture, near)) or points_of(picture)
        near = found[1] if found else None
        if found:
            seen[i] = found[0]
    if not seen:
        return None
    first, eyes = _shape(seen[min(seen)]), {i: _eyes(p) for i, p in seen.items()}
    wide = float(np.percentile(list(eyes.values()), 80))
    much = {i: float(np.linalg.norm(_shape(p) - first, axis=1).mean()) for i, p in seen.items()}
    most = max(max(much.values()), 1e-6)

    def points(i: int) -> float:
        p = seen[i]
        apart = float(np.linalg.norm(p[13, :2] - p[14, :2])) / float(np.linalg.norm(p[10, :2] - p[152, :2]))
        open_ = min(eyes.get(k, wide) for k in range(i - BLINK, i + BLINK + 1))  # in a blink a single picture can look open, with half transparent lids
        shows = 1 - much[i] / most if expression == "neutral" else much[i] / most
        return shows - 3 * max(0.0, 0.85 - open_ / wide) - (0 if expression in SHOWS_TEETH else 20 * max(0.0, apart - LIPS_SHUT))
    return max(seen, key=points)


def cut_out(both: np.ndarray) -> Image.Image:
    """One picture of a clip: the colour stands above, its mask below."""
    side = both.shape[1]
    return Image.fromarray(np.dstack([both[:side], both[side: 2 * side, :, 0]]))


def start_of(clip: Path, expression: str) -> Path | None:
    """The best picture of the clip of an expression, as a file beside it. It is looked for once."""
    file = clip.with_name(STARTS)
    if not file.is_file():
        films = list(read_clip(clip))
        if not films or (i := best([Image.fromarray(np.ascontiguousarray(f[: f.shape[1]])) for f in films], expression)) is None:
            return None
        out = io.BytesIO()
        cut_out(films[i]).save(out, "PNG")
        write(file, out.getvalue())
    return file


def starts(a: Avatar, folder: Path) -> dict[str, Image.Image]:
    """Where the live face begins in each mood. Without a real clip of a mood, and in practice mode, it is the close-up as it is."""
    pose = next((p.file for p in a.poses if p.id == "face" and p.file), "") or a.face
    calm = Image.open(folder / pose)
    out = {e["id"]: calm for e in load("expressions")["expressions"]}
    for r in a.expressions:
        if r.state == "done" and r.file and not r.practice and (file := start_of(folder / r.file, r.id)):
            out[r.id] = Image.open(file)
    return out


# --- the film ---
def joined(sounds: list[bytes], rate: int) -> bytes:
    """Sentences as one WAV, with a breath after each."""
    from ..live.faces import of_wav
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(b"".join(of_wav(s, rate) + bytes(2 * int(0.3 * rate)) for s in sounds))
    return out.getvalue()


def _own_voice(sentences: list[str], a: Avatar, folder: Path) -> list[bytes]:
    """His own voice, made and heard again as for a lesson; what it has said once is kept. Empty: he has none, or its model is not on this PC."""
    from ..live.sentences import make, style, tone_of
    from ..live.speech import own_voice
    from .voice import ask
    voice, addon = next((v for v in a.voices if v.id == a.voice and v.file and not v.practice), None), next((r for r in a.others if r.id == "voice_addon" and r.file), None)
    own = own_voice(folder / voice.file if voice else None, folder / addon.file if addon else None, None, [a.name])
    if own is None or not store.there("voice"):
        return []
    sounds = []
    for sentence in sentences:
        tone = tone_of(sentence)
        if (made := own.kept.get(sentence, tone)) is None:
            made = make(ask, sentence, about=style(tone), like=own.like, addon=own.addon, names=own.names)
            own.kept.put(sentence, tone, made)
        if made.missing:
            raise SystemExit(f"His voice left out “{', '.join(made.missing)}” in this sentence: {sentence}")
        sounds.append(made.sound)
    return sounds


def _stand_in(sentences: list[str]) -> list[bytes]:
    from ..live.speech import Speech
    speech = Speech()
    try:
        if not speech.there():
            raise SystemExit("This device has no voice yet. This loads it: python -m trainer voice")
        sounds = [speech.speak(sentence).sound for sentence in sentences]
    finally:
        speech.close()
    if not all(sounds):
        raise SystemExit(f"The voice did not speak this sentence: {sentences[sounds.index(b'')]}")
    return sounds


def spoken(text: str, a: Avatar, folder: Path) -> tuple[list[bytes], str]:
    """One WAV for each sentence, and whose voice it is."""
    sentences = [s for line in text.replace("? ", "?\n").replace(". ", ".\n").replace("! ", "!\n").splitlines() if (s := line.strip())]
    try:
        own = _own_voice(sentences, a, folder)
    finally:
        HAND.put_down()  # the face needs nearly the whole card
    return (own, "his own") if own else (_stand_in(sentences), "a stand-in")


def film(sounds: list[bytes], picture: Path, out: Path) -> dict:
    """What the program of the face says at its end: seconds, memory, pictures a second."""
    from ..live.face import on_wall
    if not store.there("live-face"):
        raise SystemExit("The live face is not on this PC yet. This loads it, about 10 GB in all: python -m trainer.store get live-face")
    with tempfile.TemporaryDirectory(prefix="trainer-film-") as room:
        heard, sound, start = Path(room) / "heard.wav", Path(room) / "voice.wav", Path(room) / "start.png"
        heard.write_bytes(joined(sounds, 16000))  # so the face hears it; the film gets the full sound
        sound.write_bytes(joined(sounds, 48000))
        on_wall(Image.open(picture), 512).save(start)
        out.parent.mkdir(parents=True, exist_ok=True)
        done = subprocess.run([store.python("face"), "-X", "utf8", REPO / "trainer/gpu/face_server/film.py", store.folder("live-face"), store.folder("live-face-ear"), start, heard, sound, out.resolve()],
                              stdout=subprocess.PIPE, encoding="utf-8", creationflags=no_window())
    last = (done.stdout.strip().splitlines() or [""])[-1]
    said = json.loads(last) if last.startswith("{") else {}
    if done.returncode or "problem" in said:
        raise SystemExit(said.get("problem") or "The program of the live face ended before the film was ready. The window shows why.")
    return said


FACES_EVERY = 8  # of the film are compared with his photos


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """The job face.film: a few sentences in his own voice, spoken by the live face from his close-up, and whether the lips fit. It is what a class will see of his face, as a
    film that can be looked at before. First the voice, then the face: on a small card there is no room for both."""
    from ..checks import clips, lips, photos, result
    from ..live.sentences import make as sentence
    from ..live.sentences import style, tone_of
    from .voice import ask, _understood

    say, file = list(job.settings["say"]), out / "lips.mp4"
    addon = job.inputs.get("addon", "")
    made = [sentence(ask, text, about=style(tone_of(text)), like=str(given / job.inputs["voice"]), addon=str(given / addon) if addon.endswith(".safetensors") else "",
                     names=[w.strip(".,!?") for w in job.settings.get("names", [])], seed=1000 * job.attempt + n + 1) for n, text in enumerate(say)]
    HAND.put_down()
    try:
        film([m.sound for m in made], given / job.inputs["first"], file)
    except SystemExit as e:  # its words are for the command line; a job says them in its result
        raise Ended(str(e)) from None
    front = [f for name in ("front", "front_body") if job.inputs.get(name) and (f := photos.face_print(photos.open_photo(given / job.inputs[name]))) is not None]
    alike, last, like = [], None, clips.between(front)
    for picture in read_clip(file, FACES_EVERY):
        last = Image.fromarray(np.ascontiguousarray(picture))
        alike.append(clips._face(last, like))
    if last is None:
        raise Ended("The film of the face is empty")
    if front and not any(alike):
        raise Ended("No face is seen in the film of the face")
    last.resize((240, 240), Image.LANCZOS).save(out / "lips.webp", quality=85)
    seen = lips.check(file)
    most, late = clips.limit("lips", "with the voice").max, seen["seconds"]
    if seen["match"] < SURE:  # a real mouth does not simply open with the loudness: then this number says nothing, and a person looks
        fits = result("lips", "with the voice", None, None, "Not measured: the mouth does not follow the loudness closely enough to say it. Look at the film")
    else:
        fits = result("lips", "with the voice", abs(late) <= most, late, "" if abs(late) <= most else f"the lips are {abs(late):.2f} s {'after' if late > 0 else 'before'} the voice")
    return {"clip": file.name, "preview": "lips.webp"}, [_understood(made, say), *clips._same(alike, like), fits]


def main(words: list[str]) -> int:
    ask = argparse.ArgumentParser(prog="python -m trainer.steps.face", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("what", choices=("film", "pictures"))
    ask.add_argument("text", nargs="?", default=TEXT)
    ask.add_argument("--avatar", default="eitan")
    ask.add_argument("--picture", type=Path)
    ask.add_argument("--out", type=Path, default=Path("film.mp4"))
    said = ask.parse_args(words)
    folder = data() / "avatars" / said.avatar
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    if said.what == "pictures":
        for r in a.expressions:
            real = r.state == "done" and r.file and not r.practice
            print(f"{r.id:12} {start_of(folder / r.file, r.id) or 'no face is seen in its clip' if real else 'no real clip yet: the close-up stands in'}")
        return 0
    if card_is_taken():
        raise SystemExit("A job works on the graphics card now. Make the film when it is done.")
    picture = said.picture or folder / (next((p.file for p in a.poses if p.id == "face" and p.file), "") or "photos/board_closeup.png")
    try:
        sounds, voice = spoken(said.text, a, folder)
    except Ended as e:
        raise SystemExit(f"{e}.")
    print(json.dumps({"voice": voice} | film(sounds, picture, said.out), ensure_ascii=False))
    print(f"The film: {said.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
