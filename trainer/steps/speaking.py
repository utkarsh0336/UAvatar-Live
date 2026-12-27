"""What his speaking films are made from: ONE sound with the real pauses of a person who speaks in a room, a starting picture, and a sentence for the model. No graphics
card is needed here. trainer/gpu/speaking.py brings the pieces to the card, steps/speaking_program.py films them there.

A lesson is known before the class begins. So what he says to the class, and how he waits and listens, is filmed before with a model that is too slow for a live answer. The
live face stays for the answers that nobody knew."""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks.clips import GREEN
from ..video import read_sound
from . import clips
from .speaking_program import RATE

VOICE = 48000  # as his sounds in the lesson
BEFORE, BETWEEN, AFTER = 0.8, 0.35, 2.3  # seconds: he breathes in, he breathes between two sentences, his hands come to rest and he looks at the class. With 1.2 the films
#                                            were cut off in the middle of a gesture; what is too long is cut away afterwards, where he is quiet (steps/speaking_finish.py)
QUIET = 10 ** (-62 / 20)  # a quiet room in a good recording. A dead zero between two sentences sounds cut, and the judges heard it
SOFT = 0.02  # seconds in which a sound begins and ends in the room, without a click
SIZE = 640  # as his clips
LARGE = 832  # his speaking films from camera 1. At 640 his face is 130 pixels wide, and the teeth turned green or fell apart in 6 of 125 pictures; at 832 in one, at
#              960 in two (the same sound and seed, 27 December), and a step takes 13.0 s instead of 7.4 (18.8 at 960)

# In the manner of the model: its own sentence is "A person is talking. Only the foreground characters are moving, the background remains static."
# Fast hands melt into mittens and he blinked 11 to 13 times in 12 s (three judges, 27 December): so calm hands that stay near each other, and calm eyes.
SPEAKS = ("A teacher is talking to the class. The teacher stands still and speaks calmly, with a friendly face, and looks into the camera with calm open eyes that rarely blink. "
          "The empty hands stay near each other in front of the belly and move slowly and gently. Only the teacher is moving, the background remains static.")
LISTENS = ("The teacher stands still before the class, listens calmly and breathes, looks into the camera with calm open eyes that rarely blink, the empty hands rest together in "
           "front of the belly, the lips stay closed. Only the teacher is moving, the background remains static.")
NODS = ("The teacher stands still before the class, listens calmly and breathes, nods once slowly while listening, with calm open eyes that rarely blink, the empty hands rest "
        "together in front of the belly, the lips stay closed. Only the teacher is moving, the background remains static.")


# --- the sound ---
def room(many: int, rate: int, seed: int = 0) -> np.ndarray:
    """The room itself, very low: more deep than high, as air and walls sound."""
    waves = np.fft.rfft(np.random.default_rng(seed).normal(size=many))
    high = np.fft.rfftfreq(many, 1 / rate)
    waves *= (high > 40) / np.sqrt(np.maximum(high, 100.0)) / (1 + (high / 5000) ** 2)
    out = np.fft.irfft(waves, many)
    return (out * QUIET / max(1e-12, float(np.sqrt((out**2).mean())))).astype(np.float32)


def one_sound(files: list[tuple[str, Path]], before: float = BEFORE, between: float | list[float] = BETWEEN, after: float = AFTER, rate: int = VOICE,
              seed: int = 0) -> tuple[np.ndarray, list[dict]]:
    """His sentences as one sound with the room under all of it, and where each one stands in it: [{"id", "at", "seconds"}]. `between`: one pause for all, or one for each gap."""
    pauses = between if isinstance(between, list) else [between] * (len(files) - 1)
    if len(pauses) != max(0, len(files) - 1):
        raise ValueError("One pause for each gap between two sentences")
    at, places = round(before * rate), []
    for n, (id, file) in enumerate(files):
        s = read_sound(file, rate).copy()
        soft = min(round(SOFT * rate), len(s) // 2)
        s[:soft] *= np.linspace(0, 1, soft, dtype=np.float32)
        s[len(s) - soft:] *= np.linspace(1, 0, soft, dtype=np.float32)
        places.append((id, at, s))
        at += len(s) + round((pauses[n] if n < len(pauses) else after) * rate)
    out = room(at, rate, seed)
    for _, start, s in places:
        out[start:start + len(s)] += s
    return np.clip(out, -1, 1), [{"id": id, "at": round(start / rate, 3), "seconds": round(len(s) / rate, 3)} for id, start, s in places]


def write_sound(file: Path, sound: np.ndarray, rate: int) -> None:
    with wave.open(str(file), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(sound, -1, 1) * 32767).round().astype("<i2").tobytes())


# --- the starting pictures ---
def on_the_wall(pose: Path) -> tuple[Image.Image, dict]:
    """The pose in front of the green wall in the frame of the clips. Only the window in which he moves is filmed; the wall around it costs nothing."""
    with Image.open(pose) as p:
        cut = p.convert("RGBA").resize((LARGE, LARGE), Image.LANCZOS)
    wall = Image.new("RGBA", cut.size, (*GREEN, 255))
    wall.alpha_composite(cut)
    box = clips.window([pose], LARGE, "wait_1")
    return wall.convert("RGB").crop(tuple(box)), {"side": LARGE, "window": box}


HIGH, WIDE = 720, 1280  # the film of the lesson
NARROW = 416  # the model's own size: 416 wide, 720 high
NEAR = 0.87  # of the height of the picture: so his arms have room in a picture as narrow as the model's own


def in_the_classroom(pose: Path, classroom: Path) -> Image.Image:
    """The same person in the classroom, in the model's own size: the light wall at the left of the board is behind him, no edge of the board and no reflection on it (in the
    film of step c a light place on the board lay behind his head like a halo)."""
    with Image.open(classroom) as p:
        back = p.convert("RGB").resize((WIDE, HIGH), Image.LANCZOS).crop((0, 0, NARROW, HIGH)).convert("RGBA")
    with Image.open(pose) as p:
        cut = p.convert("RGBA").resize((round(HIGH * NEAR),) * 2, Image.LANCZOS)
    left, _, right, _ = cut.getchannel("A").point(lambda a: 255 * (a > 60)).getbbox()
    here = Image.new("RGBA", back.size)
    here.paste(cut, ((NARROW - left - right) // 2, HIGH - cut.height))
    back.alpha_composite(here)
    return back.convert("RGB")


def head_and_chest(photo: Path) -> Image.Image:
    with Image.open(photo) as p:
        picture = p.convert("RGB")
    side = min(picture.size)
    return picture.crop(((picture.width - side) // 2, 0, (picture.width + side) // 2, side)).resize((SIZE, SIZE), Image.LANCZOS)


# --- the pieces ---
class Pieces:
    """A folder <run>/jobs with pieces.json, as steps/speaking_program.py reads it."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.all = folder, []
        folder.mkdir(parents=True, exist_ok=True)

    def sound(self, name: str, sound: np.ndarray) -> dict:
        """The sound twice: as people hear it, and as the ear of the model does."""
        write_sound(self.folder / f"{name}-voice.wav", sound, VOICE)
        write_sound(self.folder / f"{name}.wav", read_sound(self.folder / f"{name}-voice.wav", RATE), RATE)
        return {"sound": f"{name}.wav", "voice": f"{name}-voice.wav", "samples": round(len(sound) / VOICE * RATE)}

    def picture(self, name: str, picture: Image.Image, whole: dict | None = None) -> dict:
        picture.save(self.folder / f"{name}.png")
        return {"picture": f"{name}.png", "size": list(picture.size)} | ({"whole": whole} if whole else {})

    def add(self, id: str, picture: dict, sound: dict, sentence: str, seed: int, **more) -> None:
        self.all.append({"id": id, "sentence": sentence, "seed": seed} | picture | sound | more)

    def write(self) -> list[dict]:
        (self.folder / "pieces.json").write_text(json.dumps(self.all, indent=1, ensure_ascii=False), "utf-8")
        return self.all
