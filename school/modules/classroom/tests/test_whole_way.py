"""The whole way on this PC, with a real small service of the avatar: he speaks a lesson that a teacher made, hears a recorded question, answers with voice and face, the line to his
face is cut and comes back, his service is killed, and the class goes on.

It needs module 1 on this PC and about two minutes, so it runs only when it is asked for (docs/school/modules/M02.md):

    CLASS_WHOLE_WAY=1 python -m school test school/modules/classroom/tests/test_whole_way.py

With CLASS_WHOLE_WAY=pages it keeps the class open for a browser as long as the file named in CLASS_PAGES exists, and writes its address there.
Here the voice is the practice voice of Windows and his face is the drawn one. What was measured is printed; nothing of it is a number of the finished avatar.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest

from school import db
from school.modules.classroom import api, bridge, says, teacher

from .test_classroom import choices, do, joined, screen
from .test_talking import at, post

WAY = os.environ.get("CLASS_WHOLE_WAY", "")
HOME = Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")
PYTHON = HOME / "envs/service" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REPO = Path(__file__).resolve().parents[4]
pytestmark = pytest.mark.skipif(not WAY or not PYTHON.is_file() or not (HOME / "avatars/eitan").is_dir(), reason="only when it is asked for, on a PC with module 1")
SERVICE = """
import sys
from trainer.service import lessons, web
old = web.application
def application(service, *rest):
    app = old(service, *rest)
    if not any(getattr(r, "path", "").endswith("/class") for r in app.routes):
        lessons.add(app, service)
    return app
web.application = application
web.Running(int(sys.argv[1])).run()
"""
STEPS = [("lesson.start", "Good morning, class. Today we look for a hidden number.", ""), ("speak", "Here is our riddle. Two times a number, plus one, gives seven.", ""),
         ("board.write", "two x plus one equals seven", "2x + 1 = 7"), ("ask.class", "Which number is x?", ""), ("speak", "We take away one on both sides. Then we share by two.", ""),
         ("board.write", "two x equals six", "2x = 6"), ("board.write", "x equals three", "x = 3"), ("speak", "We put three in the place of x. Six plus one is seven. It fits.", ""),
         ("lesson.end", "Well done today. See you in the next lesson.", "")]
QUESTIONS = [{"id": "q1", "question": "What does two x mean?", "shown": "What does 2x mean?", "ready_sentence": "", "answer": ["Two x means two times x."], "side_note": "2x = x + x", "then": ""}]


def steps() -> list[dict]:
    line, out = 0, []
    for i, (event, say, write) in enumerate(STEPS, 1):
        step = {"id": f"s{i:02}", "event": event, "say": "" if write else say, "audio": "", "seconds": 3.0, "wait": 3.0 if event == "ask.class" else 0.0}
        if write:
            line += 1
            step |= {"line": line, "height": 1, "color": "white", "parts": [{"say": say, "write": write, "at": 0, "speech_seconds": 2, "write_seconds": 2.5}]}
        out.append(step)
    return out


class Screen:
    """A screen of the class that wants his face: everything that comes, with its moment."""

    def __init__(self, client, as_, lesson, kind: str, who: str, face: str) -> None:
        self.got: list[tuple[float, dict]] = []
        self.pictures: list[tuple[float, dict, int]] = []
        self.gate = screen(client, as_, lesson, kind, who)
        self.socket = self.gate.__enter__()
        self.socket.send_json({"face": face})
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        words = None
        while True:
            m = self.socket.receive()
            if m.get("text"):
                words = json.loads(m["text"])
                if words["kind"] != "face":
                    self.got.append((time.monotonic(), words))
            elif m.get("bytes"):
                self.pictures.append((time.monotonic(), words["data"], len(m["bytes"])))
            elif m["type"] == "websocket.close":
                return

    def until(self, kind: str, seconds: float, since: int = 0) -> dict:
        return wait(lambda: next((m for _, m in self.got[since:] if m["kind"] == kind), None), seconds, kind)


def wait(what, seconds: float, name: str = ""):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := what():
            return got
        time.sleep(0.03)
    raise AssertionError(f"not within {seconds} s: {name}")


@pytest.fixture
def his_service(tmp_path, monkeypatch):
    """Module 1 with a copy of the sample avatar, on a free port of its own. It is stopped by its own number."""
    shutil.copytree(HOME / "avatars/eitan", tmp_path / "avatars/eitan", ignore=shutil.ignore_patterns("school"))
    for part in ("classroom", "practice"):
        if (HOME / part).is_dir():
            shutil.copytree(HOME / part, tmp_path / part)
    port = next(p for p in range(9101, 9180) if socket.socket().connect_ex(("127.0.0.1", p)))
    env = os.environ | {"UAVATAR_TRAINER_DATA": str(tmp_path), "UAVATAR_TRAINER_BIG": str(tmp_path), "TRAINER_PRACTICE_SPEECH": "windows", "PYTHONUTF8": "1"}
    log = open(tmp_path / "service.txt", "wb")  # noqa: SIM115
    process = subprocess.Popen([str(PYTHON), "-c", SERVICE, str(port)], cwd=REPO, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for name, value in {"CLASSROOM_TEACHER": "", "CLASSROOM_FACE": "practice", "UAVATAR_TRAINER_DATA": str(tmp_path), "TRAINER_URL": f"http://127.0.0.1:{port}"}.items():
        monkeypatch.setenv(name, value)
    for kept in (api._scripts, teacher._alive, teacher._module1, teacher._tips, teacher._heads):
        kept.clear()
    try:
        wait(lambda: answers(f"http://127.0.0.1:{port}/avatars/eitan/class"), 60, "his service")
        teacher._alive.clear()
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(10)
        log.close()
        print((tmp_path / "service.txt").read_text("utf-8", "replace")[-1500:])


def answers(address: str) -> bool:
    try:
        return httpx.get(address, timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.fixture
def made_by_a_teacher(client, as_, haifa):
    """A lesson of a teacher, approved, and a class that is planned with it."""
    data, group = choices(client, as_)
    with db.pool().connection() as c:
        body = c.execute("select body from core.lesson where id = %s", (data["lessons"][0]["id"],)).fetchone()["body"] | {"title": "A hidden number", "steps": steps(), "questions": QUESTIONS}
        columns = [r["column_name"] for r in c.execute("select column_name from information_schema.columns where table_schema = 'core' and table_name = 'lesson' and is_generated = 'NEVER'").fetchall()
                   if r["column_name"] not in ("id", "body", "title")]
        id = c.execute(f"insert into core.lesson ({', '.join(columns)}, body, title) select {', '.join(columns)}, %s, 'A hidden number' from core.lesson where id = %s returning id",
                       (json.dumps(body), data["lessons"][0]["id"])).fetchone()["id"]
    planned = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": group["id"], "lesson_id": str(id)})
    assert planned.status_code == 201, planned.text
    yield planned.json()
    bridge.over(planned.json()["id"])
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = %s", (planned.json()["id"],))
        c.execute("delete from core.lesson where id = %s", (id,))


def script(client, as_, lesson) -> dict:
    return client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()


def test_the_whole_way(his_service, made_by_a_teacher, client, as_, monkeypatch):
    lesson, began = made_by_a_teacher, time.monotonic()
    told = lambda *words: print(f"{time.monotonic() - began:6.1f} s ", *words, flush=True)  # noqa: E731
    made = wait(lambda: (s := script(client, as_, lesson)) and s["steps"][0]["audio"] and s, 90, "the lesson in his voice")
    told("the lesson of the teacher is spoken:", f"{made['length']:.0f} s long,", [s["seconds"] for s in made["steps"]], made["teacher"]["practice"], "hears:", made["teacher"]["hears"])
    assert all(s["audio"] for s in made["steps"] if s["say"] or s["parts"]) and made["own_lesson"] is False
    sound = client.get(f"/classroom/sessions/{lesson['id']}/teacher/{made['steps'][0]['audio']}", headers=as_("student1@haifa"))
    assert sound.content[:4] == b"RIFF"
    assert do(client, as_, lesson, "start").json()["state"] == "running"
    do(client, as_, lesson, "approval_off")
    joined(client, as_, lesson)
    board, phone = Screen(client, as_, lesson, "board", "teacher@haifa", "full"), Screen(client, as_, lesson, "student", "student1@haifa", "half")
    if WAY == "pages":
        return for_a_browser(lesson, told, his_service)
    wait(lambda: len(board.pictures) > 40 and len(phone.pictures) > 15, 20, "his face")
    ids, label = {d["sound"] for _, d, _ in board.pictures}, board.pictures[0][1]["label"]
    sizes = [sum(n for *_, n in s.pictures) / len(s.pictures) / 1000 for s in (board, phone)]
    told("his face:", len(board.pictures), "pictures of", ids, f"«{label}»", f"{sizes[0]:.0f} kB on the big screen, {sizes[1]:.0f} kB on a phone")
    assert ids <= {s["id"] for s in made["steps"]} and label and sizes[1] < sizes[0]

    # a question in writing
    before = clock(client, as_, lesson)
    n, asked = len(board.got), time.monotonic()
    assert post(client, as_, lesson, "ask", "student1@haifa", way="text", text="What does 2x mean?").status_code == 201
    said = board.until("answer", 20, n)["data"]
    told(f"the answer began {time.monotonic() - asked:.1f} s after the question:", [(p["text"], p.get("seconds")) for p in said["parts"]])
    assert said["sure"] and said["parts"][-1]["text"] == "Two x means two times x." and all(p["audio"] for p in said["parts"])
    heard = [client.get(f"/classroom/sessions/{lesson['id']}/teacher/{p['audio']}", headers=as_("teacher@haifa")) for p in said["parts"]]
    assert all(h.status_code == 200 and h.content[:4] == b"RIFF" for h in heard)
    answer = {p["id"] for p in said["parts"]}  # a picture that is too late for a short first sentence is not sent
    wait(lambda: any(d["sound"] in answer for _, d, _ in board.pictures), 12, "his face while he answers")
    after = clock(client, as_, lesson)
    told("his face answers too; the lesson stands at", after["t"], "and waits", round(after["wait"], 1), "s")
    assert after["wait"] > 0 and abs(after["t"] - before["t"]) < 4

    # a recorded question: spoken by the practice voice into a file, and heard by his ear
    wait(lambda: clock(client, as_, lesson)["wait"] == 0, 30, "the end of the answer")
    monkeypatch.setattr(api, "FAIR", 0)  # the same student may ask again at once
    question = httpx.post(f"{teacher.trainer_url()}/avatars/eitan/say", json={"text": "Can you explain that again please?", "own": False}, timeout=30).content
    asked = time.monotonic()
    got = client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_("student1@haifa"), content=as_16k(question)).json()
    told(f"a recorded question was heard {time.monotonic() - asked:.1f} s later as:", repr(got.get("text")), got.get("state"), got.get("note"))
    assert made["teacher"]["hears"] is False or got["text"] or got["note"] == "not_heard"
    assert not says.wants_again(got.get("text") or "", "en") or got["state"] == "answered", "a wish to hear it once more is granted"

    # the line to his face is cut
    wait(lambda: clock(client, as_, lesson)["wait"] == 0, 40, "the end of the second answer")
    at(lesson, made["steps"][1]["start"])
    bridge._lines[lesson["id"]].line.close()
    cut, count = time.monotonic(), len(board.pictures)
    first = clock(client, as_, lesson)["t"]
    time.sleep(1.0)
    assert clock(client, as_, lesson)["t"] > first + 0.8, "the class goes on without his face"
    wait(lambda: len(board.pictures) > count + 10, 20, "his face again")
    told(f"the line to his face was cut; it was back after {board.pictures[count][0] - cut:.1f} s, at", board.pictures[count][1])

    # his service dies
    his_service.kill()
    his_service.wait(10)
    teacher._alive.clear()
    first = clock(client, as_, lesson)["t"]
    again = client.get(f"/classroom/sessions/{lesson['id']}/teacher/{made['steps'][-1]['audio']}", headers=as_("student1@haifa"))
    asked = time.monotonic()
    got = post(client, as_, lesson, "ask", "student1@haifa", way="text", text="What does 2x mean?").json()
    told(f"his service was killed; a question is answered {time.monotonic() - asked:.1f} s later:", got["state"], "| the prepared sounds:", again.status_code, "| the clock goes on from", first)
    assert again.status_code == 200 and got["state"] in ("answered", "waiting", "not_sure")
    assert script(client, as_, lesson)["steps"][0]["audio"]
    wait(lambda: clock(client, as_, lesson)["wait"] == 0, 40, "the end of the answer without his service")
    first = clock(client, as_, lesson)
    time.sleep(1.5)
    after = clock(client, as_, lesson)
    told("without his service the lesson goes on from", first["t"], "to", after["t"])
    assert first["playing"] and after["t"] > first["t"] + 1.2, "the class goes on without his service"
    assert do(client, as_, lesson, "end").json()["state"] == "ended"


def clock(client, as_, lesson) -> dict:
    return client.get(f"/classroom/sessions/{lesson['id']}", headers=as_("teacher@haifa")).json()["clock"]


def as_16k(wav: bytes) -> bytes:
    """What the page sends: 16 bit, 16,000 values a second, one channel, without a head."""
    import io
    import wave
    from array import array
    with wave.open(io.BytesIO(wav)) as w:
        rate, values = w.getframerate(), array("h", w.readframes(w.getnframes()))
    if rate == 16000:
        return values.tobytes()
    at = [i * rate / 16000 for i in range(int((len(values) - 2) * 16000 / rate))]
    return array("h", [round(values[int(x)] * (1 - x % 1) + values[int(x) + 1] * (x % 1)) for x in at]).tobytes()


def for_a_browser(lesson, told, process) -> None:
    """The same class for real pages: this program serves it on a free port until the file is gone. "kill" written into the file: his service dies, by its own number."""
    import uvicorn

    from school.app import application
    place = Path(os.environ["CLASS_PAGES"])
    port = next(p for p in range(9181, 9199) if socket.socket().connect_ex(("127.0.0.1", p)))
    server = uvicorn.Server(uvicorn.Config(application(), host="127.0.0.1", port=port, log_level="warning", ws="wsproto"))
    threading.Thread(target=server.run, daemon=True).start()
    place.write_text(json.dumps({"port": port, "session": lesson["id"]}), "utf-8")
    end = time.monotonic() + 300
    while place.exists() and time.monotonic() < end:
        if place.read_text("utf-8").strip() == "kill" and process.poll() is None:
            process.kill()
            told("his service was killed")
        if place.exists() and place.read_text("utf-8").strip() == "cut":
            bridge._lines[lesson["id"]].line.close()
            place.write_text("was cut", "utf-8")
            told("the line to his face was cut")
        time.sleep(0.3)
    server.should_exit = True
    told("the pages are done")
