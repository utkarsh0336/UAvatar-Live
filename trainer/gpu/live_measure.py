"""In the container of a rented card (trainer/gpu/modal_app.py): the live lesson of Eitan measured without a person, or served for a person.

    python -m trainer.gpu.live_measure <folder of the run> <minutes> <seconds left>          measures, see below; writes measured.json and the films into the folder
    python -m trainer.gpu.live_measure <folder of the run> 0 <seconds left> serve            the answer model, the face server and the service, until it is ended

Measured, each part on its own, so one that breaks does not take the others with it:
- answers: for ten questions the seconds until the text of the answer, until his voice has the first sentence, and both together: the first word of an answer;
- face: the lesson in his own voice, again and again for `minutes`, through FlashHead Pro as the face server makes it live: pictures a second, the slowest step, and a film
  of it all, with the first and the last picture, for "the same face after ten minutes" and for the lips (python -m trainer lips <film> on the PC);
- film: 20 seconds of the face speaking, as `python -m trainer.steps.face film` makes it.
With TRAINER_FACE_STAND_IN=1 (practice on a processor) the face is the drawn one of the tests, and answers and voice are left out with a note.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from .. import store
from ..settings import REPO, data

STAND_IN = os.environ.get("TRAINER_FACE_STAND_IN") == "1"
QUICK = os.environ.get("TRAINER_MEASURE_QUICK") == "1"  # step a: everything once and short
QUESTIONS = ["Why do we take away five first?", "What is x?", "Can you say it again, more slowly?", "Why do we divide by three?", "Is the answer always five?",
             "What does equals mean?", "How do I check my answer?", "Can x be a fraction?", "Why is it called x?", "What happens if we add five instead?"]
FILM = ("Hello, class. I am Eitan, your AI teacher for today. Look at the board with me. Three times a number, plus five, is twenty. "
        "Which number is it? Let us find out together, one step after the other.")


def _avatar() -> Path:
    """Eitan as the driver brought him into the Volume, copied to the data folder of this container."""
    folder = data() / "avatars/eitan"
    if not folder.is_dir():
        shutil.copytree("/work/avatars/eitan", folder)
    for sample in Path("/work/data").glob("*") if Path("/work/data").is_dir() else []:
        if not (data() / sample.name).exists():
            shutil.copytree(sample, data() / sample.name)
    return folder


def _answers_ready(seconds: float = 60) -> subprocess.Popen | None:
    server = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2):
                return server
        except OSError:
            time.sleep(0.5)
    server.kill()
    return None


def answers(folder: Path, said: dict) -> None:
    from ..contract import Avatar
    from ..live.knowledge import Asked, Local, Place
    from ..steps.face import _own_voice

    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    local, rows = Local(), []
    place = Place(lesson="sample", title="A small riddle", step="s04", said=["Three times a number, plus five, is twenty."], board=["3x + 5 = 20"])
    for question in QUESTIONS[:2] if QUICK else QUESTIONS:
        began = time.perf_counter()
        reply = local.ask(Asked(question=question, place=place))
        text = time.perf_counter() - began
        first = (reply.sentences or ["I am not sure."])[0]
        began = time.perf_counter()
        voice = _own_voice([first], a, folder)
        spoken = time.perf_counter() - began
        rows.append({"question": question, "text": round(text, 2), "voice": round(spoken, 2), "first_word": round(text + spoken, 2), "sure": reply.sure,
                     "first_sentence": first, "own_voice": bool(voice)})
    words = sorted(r["first_word"] for r in rows)
    said["answers"] = {"rows": rows, "middle": words[len(words) // 2], "most": words[-1]}


def face(folder: Path, root: Path, minutes: float, left: float, said: dict) -> None:
    from ..live.face import on_wall
    from ..steps.face import joined
    from PIL import Image

    sounds = [f.read_bytes() for f in sorted((folder / "lesson").glob("try-*/spoken/*.wav"))]
    if not sounds:
        raise RuntimeError("Eitan has no lesson in his own voice in the Volume")
    lesson = joined(sounds, 16000)
    once = (len(lesson) - 44) / 32000
    sounds = sounds * max(1, int(minutes * 60 / once) + 1)
    heard, voice, start = root / "heard.wav", root / "voice.wav", root / "start.png"
    heard.write_bytes(joined(sounds, 16000)[: 44 + int(minutes * 60 * 32000)])
    voice.write_bytes(joined(sounds, 48000)[: 44 + int(minutes * 60 * 96000)])
    a_face = next(folder.glob("poses/face/try-*/pose.png"), None) or folder / "photos/board_closeup.png"
    on_wall(Image.open(a_face), 512).save(start)
    out = root / "face-10-minutes.mp4"
    done = subprocess.run([store.python("face"), "-X", "utf8", REPO / "trainer/gpu/face_server/measure.py", store.folder("live-face"), store.folder("live-face-ear"),
                           start, heard, voice, out, str(left)], stdout=subprocess.PIPE, encoding="utf-8")
    last = (done.stdout.strip().splitlines() or [""])[-1]
    said["face"] = json.loads(last) if last.startswith("{") else {"problem": "The program of the face ended without an answer."}
    for f in (heard, voice):
        f.unlink(missing_ok=True)


def same_face(root: Path, said: dict) -> None:
    """The first and the last picture of the long film against his photo: the face score of the checks (0.5 is the limit for "the same face")."""
    from ..checks import seeing
    from PIL import Image

    def print_of(file: Path):
        picture = Image.open(file).convert("RGB")
        found = seeing.faces(picture)
        return seeing.face_print(picture, found[0]) if found else None

    photo = print_of(_avatar() / "photos/head_front.png")
    scores = {}
    for name in ("first", "last"):
        mine = print_of(root / f"face-10-minutes-{name}.png")
        scores[name] = round(float(seeing.same(photo, mine)), 3) if mine is not None and photo is not None else "no face found"
    said["same_face"] = scores


def film(folder: Path, root: Path, said: dict) -> None:
    from ..contract import Avatar
    from ..steps import face as faces

    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    sounds, voice = faces.spoken(FILM.split(". ")[0] + "." if QUICK else FILM, a, folder)
    picture = next(folder.glob("poses/face/try-*/pose.png"), None) or folder / "photos/board_closeup.png"
    said["film"] = {"voice": voice} | faces.film(sounds, picture, root / "film-20-seconds.mp4")


def measure(root: Path, minutes: float, left: float) -> dict:
    began, said = time.monotonic(), {"stand_in": STAND_IN, "minutes": minutes}
    folder = _avatar()

    def time_left() -> float:
        return left - (time.monotonic() - began)

    server = None if STAND_IN else _answers_ready()
    parts = [("face", lambda: face(folder, root, minutes, time_left() - 120, said))]
    if not STAND_IN:
        parts = [("answers", lambda: answers(folder, said)), *parts, ("same_face", lambda: same_face(root, said))]
        if QUICK:  # step a: the film loads the face a second time; step c makes it
            said["film"] = "left out in step a: step c makes it"
        else:
            parts.append(("film", lambda: film(folder, root, said)))
    else:
        said["answers"] = said["film"] = "left out in practice: no card"
    for name, part in parts:
        if time_left() < 90:
            said[name] = "not begun: the wall of this step"
            continue
        try:
            part()
        except (Exception, SystemExit) as e:  # noqa: BLE001 - one part that breaks does not end the others
            said[name] = {"problem": f"{type(e).__name__}: {str(e).splitlines()[0][:300] if str(e) else ''}"}
        (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")
    if server:
        server.kill()
    said["seconds"] = round(time.monotonic() - began, 1)
    (root / "measured.json").write_text(json.dumps(said, indent=1, ensure_ascii=False), "utf-8")
    return said


def serve(left: float) -> None:
    """For a person: the answer model, the face server and the service with Eitan. The live bridge of modal_app.py lets the tunnel of the PC in."""
    _avatar()
    programs = [p for p in [_answers_ready()] if p]
    face_server = [store.python("face"), "-X", "utf8", REPO / "trainer/gpu/face_server/server.py", store.folder("live-face"), store.folder("live-face-ear"), "--port", "8803"]
    if STAND_IN:
        face_server = [store.python("face"), "-X", "utf8", REPO / "trainer/gpu/face_server/server.py", "--drawn", "--port", "8803"]
    programs.append(subprocess.Popen(face_server, cwd=REPO))
    programs.append(subprocess.Popen([sys.executable, "-m", "trainer.service"], cwd=REPO, env=os.environ | {"TRAINER_FACE": "127.0.0.1:8803", "TRAINER_PORT": "8788"}))
    end = time.monotonic() + left
    try:
        while time.monotonic() < end and all(p.poll() is None for p in programs):
            time.sleep(1)
    finally:
        for p in programs:
            p.kill()


if __name__ == "__main__":
    folder, minutes, left = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    folder.mkdir(parents=True, exist_ok=True)
    if sys.argv[4:5] == ["serve"]:
        serve(left)
    else:
        print(json.dumps(measure(folder, minutes, left), ensure_ascii=False))
