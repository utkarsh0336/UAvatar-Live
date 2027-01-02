"""A spoken question at a classroom PC with the cable pulled, by program (point 439):

    python -m school.boxed.spoken                       about four minutes; Windows, and the ear of module 1 on this PC. --result <file> writes the numbers down
    python -m school.boxed.spoken --pages <built pages> --pictures <folder>      also looks at the big screen in Chrome (frontend/scripts/school/box-spoken.mjs)

It packs the folder for the stick with `--ear`, sets a box up from it with install.ps1 as a school would, and ends the centre for good: that is the cable. Then the teacher signs in at the
box, begins the lesson, and questions that a voice of Windows has read (made up, nobody's voice, no microphone) go to the class like those of the page. Measured: what was understood, the
seconds until the answer can be heard, and the memory. Everything lies in a folder that is deleted at the end, and nobody in it is real.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from . import pack, plug
from .plug import BOX, CENTRE, WINDOW, say, until

ASKED = ("What does three x mean?", "Why do we have to do it on both sides?", "Can you explain that again, please?", "What is photosynthesis?")
STUDENT = "Microsoft Zira Desktop"


def read_aloud(texts: tuple[str, ...], voice: str = STUDENT) -> list[bytes]:
    """16 bit, 16,000 values a second, as the page sends a recording."""
    from school.settings import REPO
    lines = "".join(json.dumps({"speak": t, "voice": voice, "rate": 0}) + "\n" for t in texts)
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(REPO / "trainer/live/windows_program.ps1")], input=lines, capture_output=True, text=True,
                         encoding="utf-8", timeout=120, **WINDOW).stdout.splitlines()
    return [pcm(base64.b64decode(json.loads(line)["wav"])) for line in out if line.startswith("{")]


def pcm(wav: bytes) -> bytes:
    from array import array
    with wave.open(io.BytesIO(wav)) as w:
        rate, s = w.getframerate(), array("h", w.readframes(w.getnframes()))
    step = rate / 16000
    return array("h", (round(s[int(x)] + (s[min(int(x) + 1, len(s) - 1)] - s[int(x)]) * (x % 1)) for x in (i * step for i in range(int(len(s) / step))))).tobytes()


def recorded(lesson: Path) -> None:
    """The sounds of his prepared answers too: plug.invented makes only those of the steps. One second of silence each."""
    for name in set(re.findall(r'"(lesson-audio/[^"]+)"', (lesson / "lesson.json").read_text("utf-8"))):
        if not (lesson / name).exists():
            with wave.open(str(lesson / name), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(bytes(16000))


def tree(name: str):  # noqa: ANN201
    """The programs of this box, by the folder from which they run."""
    import psutil
    found = []
    for p in psutil.process_iter(["pid", "exe", "cmdline"]):
        try:
            if name.lower() in (p.info["exe"] or "").lower() or name.lower() in " ".join(p.info["cmdline"] or ()).lower():
                found += [p, *p.children(recursive=True)]
        except psutil.Error:
            continue
    return {p.pid: p for p in found}.values()


def memory(name: str) -> dict[str, int]:
    """Megabytes of each kind of program of the box."""
    import psutil
    out: dict[str, int] = {}
    for p in tree(name):
        try:
            line = " ".join(p.cmdline())
            kind = "ear and its program" if "school.boxed.speech" in line else "voice of Windows" if "windows_program" in line else "database" if "postgres" in p.name().lower() else "service" if "school.boxed" in line else ""
            if kind:
                out[kind] = out.get(kind, 0) + round(p.memory_info().rss / 1e6)
        except psutil.Error:
            continue
    return out


def abroad(name: str) -> list[str]:
    """Where a program of this box holds a line to another PC."""
    import psutil
    out = []
    for p in tree(name):
        try:
            out += [f"{p.name()} {c.raddr.ip}:{c.raddr.port}" for c in p.net_connections() if c.raddr and not c.raddr.ip.startswith("127.") and c.raddr.ip != "::1"]
        except psutil.Error:
            continue
    return out


def sign_in(teacher: plug.Somebody) -> None:
    from school.modules.people import guard
    step = teacher.sign_in("teacher@haifa.example")
    key = step["key"].replace(" ", "")
    if teacher.call("POST", "/people/enrol", {"code": guard.code_at(base64.b32decode(key + "=" * (-len(key) % 8)), int(time.time() // guard.STEP))}) is None:
        raise RuntimeError(f"enrol: {dict(teacher.ledger.no)}")


def words(text: str) -> list[str]:
    from school.modules.classroom.teacher import NUMBERS
    return [NUMBERS.get(w, w) for w in re.findall(r"\d+|[a-z]+", text.lower())]


def run(o: argparse.Namespace) -> dict:
    import httpx
    sounds = read_aloud(ASKED)
    with tempfile.TemporaryDirectory(prefix="uavatar-spoken-", ignore_cleanup_errors=True) as t_:
        t, said = Path(t_), {}
        pages = o.pages and o.pages.resolve() or t / "pages"
        if not o.pages:
            pages.mkdir()
            (pages / "school.html").write_text("<!doctype html><title>Practice</title>", "utf-8")
        (t / "temp").mkdir()
        (t / "startup").mkdir()
        plug.invented(t / "trainer")
        recorded(t / "trainer/avatars/eitan/lesson/try-01")
        began = time.monotonic()
        made = pack.pack(t / "stick", pages, pack.ears_of_module_1())
        ear = sum(f.stat().st_size for f in (t / "stick/speech").rglob("*") if f.is_file())
        said["stick"] = {"files": made["files"], "megabytes": made["megabytes"], "of_it_ear": round(ear / 1e6), "seconds": round(time.monotonic() - began)}
        say(f"packed: {said['stick']}")
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("SCHOOL_", "UAVATAR_", "TRAINER_", "PYTHON"))} | {"TEMP": str(t / "temp"), "TMP": str(t / "temp")}
        box_cmd, folder = t / "pc/box.cmd", t / "pc/box"
        with plug.centre(t / "centre") as http:
            s = plug.school(6)
            ask = lambda who, path, body: http.request("POST", path, headers={"X-Stand-In": who}, json=body).raise_for_status().json()
            planned = ask("teacher@haifa", "/classroom/sessions", {"class_id": s["class"], "lesson_id": s["lesson"]})
            code = ask("admin@haifa", "/box/boxes", {"name": "Box of the spoken test", "class_ids": [s["class"]], "room_id": s["room"]})["code"]
            began = time.monotonic()
            put = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(t / "stick/install.ps1"), "-Centre", f"http://127.0.0.1:{CENTRE}", "-Code", code, "-To", str(t / "pc"), "-Port", str(BOX),
                                  "-Practice", "-NoStart", "-StartupFolder", str(t / "startup")], env=clean, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL, **WINDOW)
            if put.returncode:
                raise RuntimeError(f"install.ps1: {put.stdout[-1500:]} {put.stderr[-1500:]}")
            said["installed_seconds"] = round(time.monotonic() - began)
            began = time.monotonic()
            box = subprocess.Popen([str(box_cmd), "start"], env=clean, stdout=open(t / "box.txt", "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **WINDOW)
            look = lambda: httpx.get(f"http://127.0.0.1:{BOX}/box-here", timeout=10).json()

            def there(good) -> bool:  # noqa: ANN001
                try:
                    return good(look())
                except httpx.HTTPError:
                    return False
            try:
                until(lambda: there(lambda x: x["ok"]), 300, "the box")
                said["box_answers_after"] = round(time.monotonic() - began, 1)
                until(lambda: there(lambda x: x["ear"] != "loading"), 120, "the ear")
                said["ear_ready_after"] = round(time.monotonic() - began, 1)
                said["ear"] = look()["ear"], look()["voice"]
                until(lambda: there(lambda x: x["last"] and x["room"] and x["lessons"] and not x["lessons_missing"]), 120, "the first sync")
            except BaseException:
                stop(box_cmd, clean, box)
                say((t / "box.txt").read_text("utf-8")[-2000:])
                raise
        say("the box runs and has its class; the centre has ended: the cable is pulled")
        try:
            said |= class_(t, planned["id"], sounds, s, o)
            said["memory_mb"], said["lines_to_other_pcs"] = memory(str(t / "pc")), abroad(str(t / "pc"))
            said["look"] = subprocess.run([str(box_cmd), "look"], env=clean, capture_output=True, text=True, timeout=60, **WINDOW).stdout.strip().splitlines()[-1:]
            said["sounds_on_the_disk"] = [f.name for where in (folder, t / "temp") for f in where.rglob("*") if f.suffix in (".wav", ".webm", ".pcm") and "lesson-audio" not in f.as_posix()]
        finally:
            stop(box_cmd, clean, box)
        time.sleep(1)
        said["still_running"] = [p.name() for p in tree(str(t / "pc"))]
        said["sealed"] = (folder / "database.sealed").exists() and not (folder / "database").exists()
        text = (t / "box.txt").read_text("utf-8")
        said["words_in_the_log"] = [w for w in ("photosynthesis", "both sides", "3x mean", "three x") if w in text.lower()]
        return said


def stop(box_cmd: Path, env: dict, box: subprocess.Popen) -> None:
    subprocess.run([str(box_cmd), "stop"], env=env, capture_output=True, timeout=240, **WINDOW)
    try:
        box.wait(120)
    except subprocess.TimeoutExpired:
        box.kill()


def class_(t: Path, session: str, sounds: list[bytes], s: dict, o: argparse.Namespace) -> dict:
    import httpx
    ledger = plug.Ledger()
    teacher = plug.Somebody(ledger, "the teacher")
    sign_in(teacher)
    at = f"/classroom/sessions/{session}"
    for what in ("start", "approval_off"):
        teacher.call("POST", f"{at}/do", {"what": what})
    script = teacher.call("GET", f"{at}/script")["teacher"]
    out: dict = {"page": {"hears": script["hears"], "this_pc": script.get("this_pc")}, "asked": []}
    port = next(int(p.cmdline()[p.cmdline().index("school.boxed.speech") + 1]) for p in tree(str(t / "pc")) if "school.boxed.speech" in " ".join(p.cmdline()))

    def one(who: plug.Somebody, text: str, sound: bytes) -> dict:
        began = time.perf_counter()
        said = who.http.post(f"{at}/ask-voice", content=sound, timeout=60)
        answered = round(time.perf_counter() - began, 2)
        if said.status_code != 201:
            return {"said": text, "status": said.status_code, "code": said.json().get("code")}
        q = said.json()
        parts = answer_of(t, q["id"])
        first = {}
        if parts and parts[0]["audio"]:
            wav, live = teacher.http.get(f"{at}/teacher/{parts[0]['audio']}"), parts[0]["audio"].startswith("live/")
            first = {"first_sound_after": round(time.perf_counter() - began, 2), "answer": parts[0]["text"], "voice": "this PC" if live else "recorded", "sound_status": wav.status_code}
            if live and wav.status_code == 200:  # that it is speech, and the right one: the ear of this PC listens to it
                first["the_ear_hears_the_answer_as"] = httpx.post(f"http://127.0.0.1:{port}/avatars/eitan/hear", params={"language": "en"}, content=pcm(wav.content), timeout=60).json().get("text", "")
        end = time.monotonic() + 90
        while (teacher.call("GET", at) or {"clock": {}})["clock"].get("wait", 0) > 0 and time.monotonic() < end:
            time.sleep(0.5)
        return {"said": text, "seconds_of_sound": round(len(sound) / 32000, 1), "understood": q["text"], "right": words(q["text"]) == words(text), "state": q["state"], "note": q["note"], "answered_after": answered} | first
    for text, sound in zip(ASKED, sounds, strict=True):
        out["asked"].append(one(teacher, text, sound))
        say(json.dumps(out["asked"][-1], ensure_ascii=False))
    out["silence"] = {k: v for k, v in one(teacher, "", bytes(64000)).items() if k in ("understood", "state", "note", "answered_after")}
    from school.languages import CODES
    for language in CODES[1:]:  # the ear of the box knows only the first
        out[f"ear_{language}"] = httpx.post(f"http://127.0.0.1:{port}/avatars/eitan/hear", params={"language": language}, content=sounds[0]).status_code
    student = plug.Somebody(ledger, "a student")
    student.sign_in(s["people"][1]["uid"])
    student.call("POST", f"{at}/enter", {})
    out["a_student_at_the_own_device"] = one(student, ASKED[0], sounds[0])
    out["a_page_of_the_internet"] = httpx.post(f"http://127.0.0.1:{port}/avatars/eitan/hear", content=sounds[0], headers={"Origin": "https://example.com"}).status_code
    if o.pages:
        out["page_walk"] = walk(t, session, sounds[0], dict(teacher.http.cookies), o.pictures)
    out["refused_or_failed"] = dict(ledger.no)
    return out


def walk(t: Path, session: str, sound: bytes, cookies: dict, pictures: Path | None) -> list[str]:
    from school.settings import REPO
    quiet = bytes(32000)
    with wave.open(str(t / "asked.wav"), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(quiet + sound + 4 * quiet)
    said = subprocess.run(["node", "scripts/school/box-spoken.mjs"], cwd=REPO / "frontend", capture_output=True, text=True, encoding="utf-8", timeout=300, **WINDOW,
                          env=os.environ | {"BASE_URL": f"http://127.0.0.1:{BOX}/school.html", "COOKIES": json.dumps(cookies), "SESSION": session, "SOUND": str(t / "asked.wav"), "SECONDS": f"{len(sound) / 32000:.1f}",
                                            "OUT": str(pictures.resolve()) if pictures else ""})
    return [x for x in (said.stdout + said.stderr[-800:]).splitlines() if x.strip()]


def answer_of(t: Path, question: str) -> list[dict]:
    """The sentences of the answer, as the screens get them."""
    import psycopg
    with psycopg.connect(plug.address_of(t / "pc/box")) as c:
        return ((c.execute("select answer from classroom.question where id = %s", (question,)).fetchone() or [{}])[0] or {}).get("parts", [])


def main() -> int:
    from school import prepare
    from school.settings import REPO
    if Path(sys.prefix).resolve() != prepare.folder().resolve() and prepare.ready():
        return subprocess.call([prepare.python(), "-m", "school.boxed.spoken", *sys.argv[1:]], cwd=REPO, env=os.environ | {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
    p = argparse.ArgumentParser(prog="python -m school.boxed.spoken", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--result", type=Path)
    p.add_argument("--pages", type=Path)
    p.add_argument("--pictures", type=Path)
    o = p.parse_args()
    if os.name != "nt":
        raise SystemExit("A box runs on Windows, and so does this.")
    said = run(o)
    text = json.dumps(said, indent=1, ensure_ascii=False, default=str)
    if o.result:
        o.result.write_text(text, "utf-8")
    print(text)
    good = said["ear"] == ("works", True) and all(x.get("right") and x.get("sound_status") == 200 for x in said["asked"]) and any(x.get("voice") == "this PC" for x in said["asked"]) and not (
        said["lines_to_other_pcs"] or said["sounds_on_the_disk"] or said["still_running"] or said["words_in_the_log"] or said["refused_or_failed"] or any(x.startswith("FAIL") for x in said.get("page_walk", []))) and said["sealed"]
    print("ASKED ALOUD AND ANSWERED ALOUD WITHOUT INTERNET" if good else "SOMETHING IS WRONG, see above")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
