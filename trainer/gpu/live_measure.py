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
ONLY = os.environ.get("TRAINER_MEASURE_ONLY", "")  # step d: "film", the film again with the new clips; "talk", the talks of HIS TALK and nothing else
RECORD = os.environ.get("TRAINER_MEASURE_RECORD") == "1"  # step c: in the same run the recording of two minutes, two questions and one interruption
RECORDER = REPO / "trainer/live/students.py"  # HIS TALK of line 20 (M20): turns, interruption, first word, all measured in the call itself
QUESTIONS = ["Why do we take away five first?", "What is x?", "Can you say it again, more slowly?", "Why do we divide by three?", "Is the answer always five?",
             "What does equals mean?", "How do I check my answer?", "Can x be a fraction?", "Why is it called x?", "What happens if we add five instead?"]
FILM = ("Hello, class. I am {name}, your AI teacher for today. Look at the board with me. Three times a number, plus five, is twenty. "
        "Which number is it? Let us find out together, one step after the other.")


def _avatar() -> Path:
    """The avatar as the driver brought it into the Volume, copied to the data folder of this container: TRAINER_WHO names it, else it is the one of the first test."""
    who = os.environ.get("TRAINER_WHO") or "eitan"
    folder, work = data() / "avatars" / who, Path(os.environ.get("UAVATAR_WORK") or "/work")
    if not folder.is_dir():
        shutil.copytree(work / "avatars" / who, folder)
    for sample in (work / "data").glob("*") if (work / "data").is_dir() else []:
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


LOAD_SECONDS = 300  # the answer model's first load from the Volume: the door of the lesson waits only 30 s for an answer, and in step a the first one came too late


def warm(model: str, address: str = "http://127.0.0.1:11434") -> dict:
    """The answer model loaded before the first question, as a lesson does before it begins: how long it took, and whether it sits on the card or only on the processor."""
    from ..live.knowledge import Local

    began, out = time.perf_counter(), {}
    try:  # with the options of the questions: with others Ollama would load it a second time at the first question
        request = urllib.request.Request(f"{address}/api/generate", json.dumps({"model": model, "keep_alive": "30m", "stream": False, "options": Local.options()}).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=LOAD_SECONDS) as r:
            r.read(1 << 16)
        with urllib.request.urlopen(f"{address}/api/ps", timeout=10) as r:
            on = [m for m in json.loads(r.read(1 << 20)).get("models", []) if m.get("name") == model or m.get("model") == model]
        out["on_card"] = bool(on and on[0].get("size_vram"))
    except (OSError, ValueError) as e:
        out["problem"] = f"{type(e).__name__}: {e}"[:200]
    return {"load": round(time.perf_counter() - began, 1)} | out


def asked(question: str, local, a, folder: Path) -> dict:
    """One question in the middle of the sample lesson: the seconds until the text of the answer, and until his voice has the first sentence of it."""
    from ..live.knowledge import Asked, NoAnswer, Place
    from ..steps.face import _own_voice

    place = Place(lesson="sample", title="A small riddle", step="s04", said=["Three times a number, plus five, is twenty."], board=["3x + 5 = 20"])
    began = time.perf_counter()
    try:
        reply = local.ask(Asked(question=question, place=place))
    except NoAnswer as e:  # one question without an answer does not hide the others
        return {"question": question, "problem": f"NoAnswer: {e}"[:200], "seconds": round(time.perf_counter() - began, 2)}
    text = time.perf_counter() - began
    first = (reply.sentences or ["I am not sure."])[0]
    began = time.perf_counter()
    voice = _own_voice([first], a, folder)
    spoken = time.perf_counter() - began
    return {"question": question, "text": round(text, 2), "voice": round(spoken, 2), "first_word": round(text + spoken, 2), "sure": reply.sure, "first_sentence": first, "own_voice": bool(voice)}


def answers(folder: Path, said: dict) -> None:
    from ..contract import Avatar
    from ..live.knowledge import Local

    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    local = Local()
    loaded = warm(local.model, local.address)  # the cold load is measured apart; the first word is that of a lesson that has begun
    rows = [asked(question, local, a, folder) for question in (QUESTIONS[:2] if QUICK else QUESTIONS)]
    words = sorted(r["first_word"] for r in rows if "first_word" in r)
    said["answers"] = {"model": loaded, "rows": rows} | ({"middle": words[len(words) // 2], "most": words[-1], "answered": len(words)} if words else {"problem": "no question was answered"})


def sound_for(folder: Path, root: Path, minutes: float) -> tuple[Path, Path, Path]:
    """The lesson in his own voice, again and again for so many minutes: as the face hears it, as the film has it, and the picture that the face begins with."""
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
    return heard, voice, start


def face(folder: Path, root: Path, minutes: float, left: float, said: dict) -> None:
    heard, voice, start = sound_for(folder, root, minutes)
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
    sounds, voice = faces.spoken((FILM.split(". ")[0] + "." if QUICK else FILM).format(name=a.name), a, folder)
    picture = next(folder.glob("poses/face/try-*/pose.png"), None) or folder / "photos/board_closeup.png"
    speaking = root / "film-face.mp4"
    said["film"] = {"voice": voice} | faces.film(sounds, picture, speaking)
    why = {m.id: not_for_the_film(m, folder) for m in a.movements if m.id in (*FILM_CLIPS, INSTEAD)}
    clips = [(id, folder / m.file) for id in FILM_CLIPS for m in a.movements if m.id == id and not why[id]]
    if not clips and not why.get(INSTEAD, "none"):  # neither the turn nor the writing passed: he stands and waits instead, and the film says so
        clips = [(INSTEAD, folder / m.file) for m in a.movements if m.id == INSTEAD]
        said["film"]["instead"] = f"{INSTEAD}: the turn and the writing did not pass and are left out"
    why.pop(INSTEAD, None)
    joined(speaking, [file for _, file in clips], data() / "classroom/classroom.png", root / "film-20-seconds.mp4")
    said["film"]["clips"] = {id: str(file.relative_to(folder)) for id, file in clips}  # d makes the film again when one of these is made again
    said["film"]["left_out"] = {id: w for id, w in why.items() if w} | {id: "not in the avatar" for id in FILM_CLIPS if id not in why}


def not_for_the_film(m, folder: Path) -> str:
    """Why this clip may not be in the film, or "". Only what passed every check and was accepted: by the owner, or chosen after the judges of b (both write the word "good").
    A try that waits for the owner's look, or that he refused, never shows: to_board_1 try-04 had green strips and was in step a's film."""
    if not m.file or not (folder / m.file).is_file():
        return "no file"
    if m.practice:
        return "a stand-in of practice"
    if m.wrong or m.word != "good":
        return f"not accepted: {m.wrong or m.word or 'waits for the owner'}"
    if m.state != "done" or any(c.ok is False for c in m.checks):
        return "a check did not pass"
    return ""


FILM_CLIPS = ("to_board_1", "write2_1")
INSTEAD = "wait_1"  # the one clip that all three judges of b took as real  # prompt 14, 5: he speaks and looks into the camera, then turns to the board and writes
WIDE, HIGH, RATE = 1280, 720, 25


def label(file: Path) -> Path:
    """"AI teacher" as the page of the lesson has it on his picture: it is on every film of him too (the owner, 29 December 2026)."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(16)
    left, top, right, bottom = font.getbbox("AI teacher")
    picture = Image.new("RGBA", (right - left + 24, bottom - top + 14))
    on = ImageDraw.Draw(picture)
    on.rounded_rectangle((0, 0, picture.width - 1, picture.height - 1), picture.height // 2, fill=(0, 0, 0, 170))
    on.text((12 - left, 7 - top), "AI teacher", font=font, fill="white")
    picture.save(file)
    return file


def joined(speaking: Path, clips: list[Path], room: Path, out: Path) -> None:
    """The film: the speaking face, then each clip of his body before the classroom (a clip holds the picture above and its cut-out mask below), one after the other."""
    import tempfile

    import imageio_ffmpeg
    import numpy as np
    from PIL import Image

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    back = Image.open(room).convert("RGB").resize((WIDE, HIGH), Image.LANCZOS) if room.is_file() else Image.new("RGB", (WIDE, HIGH), (24, 24, 24))
    fit = f"scale={WIDE}:{HIGH}:force_original_aspect_ratio=decrease,pad={WIDE}:{HIGH}:(ow-iw)/2:(oh-ih)/2,fps={RATE},format=yuv420p"
    with tempfile.TemporaryDirectory(prefix="trainer-film-") as work:
        parts = [Path(work) / "0.mp4"]
        subprocess.run([ff, "-v", "error", "-y", "-i", str(speaking), "-vf", fit, "-c:v", "libx264", "-crf", "16", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(parts[0])], check=True)
        for n, clip in enumerate(clips, 1):
            frames = imageio_ffmpeg.read_frames(str(clip))
            w, h = next(frames)["size"]
            silent = Path(work) / f"{n}-picture.mp4"
            writer = imageio_ffmpeg.write_frames(str(silent), (WIDE, HIGH), fps=RATE, quality=9, macro_block_size=8)
            writer.send(None)
            for raw in frames:
                f = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
                top, mask = (f[:w], f[w:2 * w, :, 0]) if h >= 2 * w else (f, np.full(f.shape[:2], 255, np.uint8))
                person = Image.fromarray(np.ascontiguousarray(top))
                scale = HIGH / person.height
                size = (round(person.width * scale), HIGH)
                picture = back.copy()
                picture.paste(person.resize(size, Image.LANCZOS), ((WIDE - size[0]) // 2, 0), Image.fromarray(np.ascontiguousarray(mask)).resize(size, Image.LANCZOS))
                writer.send(np.asarray(picture).tobytes())
            writer.close()
            parts.append(Path(work) / f"{n}.mp4")
            subprocess.run([ff, "-v", "error", "-y", "-i", str(silent), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-vf", fit, "-c:v", "libx264", "-crf", "16",
                            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(parts[-1])], check=True)
        listing = Path(work) / "parts.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), "utf-8")
        subprocess.run([ff, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(label(Path(work) / "label.png")), "-filter_complex", "[0:v][1:v]overlay=14:14,format=yuv420p[v]",
                        "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-crf", "16", "-c:a", "copy", str(out)], check=True)


RECORD_SECONDS = 600  # the recorder's own limit in c: two minutes of talk, his voice and the ear loaded; if it hangs, it does not eat the rest of the wall


def recorder(folder: Path, out: Path) -> list[str]:
    """The command of HIS TALK for step c, or for d's talks: his chosen voice on the card; in practice text only."""
    from ..contract import Avatar

    command = [sys.executable, "-X", "utf8", "-m", "trainer.live.students", "--only", "talk" if ONLY == "talk" else "step c", "--out", str(out)]
    if STAND_IN:  # practice without a card: the same way, a hum for each word and an ear that knows the words
        return command + ["--text"]
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    voice = next((v for v in a.voices if v.id == a.voice and v.file and not v.practice), None)
    if voice is None:
        raise RuntimeError("Eitan has no chosen voice of his own")
    addon = next((r for r in a.others if r.id == "voice_addon" and r.file), None)
    command += ["--model"] if ONLY == "talk" else []  # what is not prepared is answered by the language model, loaded before the first talk
    return command + ["--voices", "gpu", "--voice-file", str(folder / voice.file)] + (["--addon", str(folder / addon.file)] if addon else [])


def _end_all_of(program: subprocess.Popen) -> None:
    """The recorder and every program it started (his voice, the ear, the knowledge door)."""
    if os.name != "nt":
        import signal

        try:
            os.killpg(program.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    program.kill()


def recording(folder: Path, root: Path, left: float, said: dict) -> None:
    """The talk of step c in this container: a student speaks (two minutes, two questions, one interruption), his own voice and the real ear answer; WAV, transcript and
    the measures of the turns go into the Volume. It has a limit of its own and is ended with everything it started."""
    if not RECORDER.is_file():
        raise RuntimeError("the recorder of HIS TALK (trainer/live/students.py of M20) is not in this copy")
    out = root / "recording"
    limit = max(5.0, min(left, RECORD_SECONDS))
    program = subprocess.Popen(recorder(folder, out), cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                               start_new_session=os.name != "nt")
    try:
        output, ended = program.communicate(timeout=limit)[0], ""
    except subprocess.TimeoutExpired:
        _end_all_of(program)
        output, ended = program.communicate()[0], f"ended by its own limit of {limit:.0f} s"
    totals = out / "totals.json"
    files = sorted(str(f.relative_to(root)) for f in out.rglob("*") if f.is_file())[:40] if out.is_dir() else []
    said["recording"] = {"exit": program.returncode, "files": files} | ({"ended": ended} if ended else {}) | \
        ({"measures": json.loads(totals.read_text("utf-8"))} if totals.is_file() else {"problem": ((output or "").strip().splitlines() or ["no totals"])[-1][:300]})


def talk(folder: Path, root: Path, left: float, said: dict) -> None:
    """Dana, Ben, Noa and Maya, one after the other. The recorder loads his voice, the ear and what he says around his answers before the first "Hello"; the answer model here."""
    from ..live.knowledge import Local

    if not STAND_IN:
        said["answer_model"] = warm(Local().model, Local().address)
    recording(folder, root, left - said.get("answer_model", {}).get("load", 0), said)


def measure(root: Path, minutes: float, left: float) -> dict:
    began, said = time.monotonic(), {"stand_in": STAND_IN, "minutes": minutes}
    folder = _avatar()

    def time_left() -> float:
        return left - (time.monotonic() - began)

    server = None if STAND_IN or ONLY not in ("", "talk") else _answers_ready()
    parts = [("face", lambda: face(folder, root, minutes, time_left() - 120, said))]
    if not STAND_IN:
        parts = [("answers", lambda: answers(folder, said)), *parts, ("same_face", lambda: same_face(root, said))]
        parts.append(("film", lambda: film(folder, root, said)))  # in step a one sentence long
        if RECORD:
            parts.append(("recording", lambda: recording(folder, root, time_left() - 60, said)))
    else:
        said["answers"] = said["film"] = "left out in practice: no card"
        if RECORD:
            parts.append(("recording", lambda: recording(folder, root, time_left() - 30, said)))
    if ONLY:
        parts = [(name, part) for name, part in [*parts, ("talk", lambda: talk(folder, root, time_left() - 60, said))] if name == ONLY]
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
    if programs and not STAND_IN:
        from ..live.knowledge import Local

        print(json.dumps({"answer_model": warm(Local().model, Local().address) | Local().warm()}), flush=True)  # loaded and tried before the first person asks
    # The Python with the parts of the faster way, when this image has it; the server says to every lesson which way it has (face_server/ways.py)
    fast = store.python("face-fast")
    face_server = [fast if fast.is_file() else store.python("face"), "-X", "utf8", REPO / "trainer/gpu/face_server/server.py", store.folder("live-face"), store.folder("live-face-ear"),
                   "--port", "8803", "--kept", Path(os.environ.get("UAVATAR_WORK") or "/work") / "kept/face"]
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
