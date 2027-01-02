"""The lesson in his voice, and his live voice: what the school asks of the avatar's service, and what the class hears. That service is a small stand-in here: the school's
tests know nothing of its voices. What it gets is checked against its own contract."""
from __future__ import annotations

import copy
import io
import json
import sys
import threading
import time
import traceback
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from school import db
from school.modules.classroom import api, says, teacher, voice

from .test_classroom import ask, choices, do, his_lesson, joined, lesson, practice, running, screen, until  # noqa: F401 - the fixtures


def wav(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(b"\0\0" * round(8000 * seconds))
    return out.getvalue()


class Service:
    """The avatar's service in a few lines: it speaks a lesson (every sentence 1.5 s long), a sentence, and it has an ear."""

    def __init__(self, folder) -> None:  # noqa: ANN001
        self.folder, self.orders, self.said, self.states, self.heard = folder, [], [], {}, {"text": "What does 3x mean?", "sure": 0.9}
        # states: by avatar and lesson, as in the real service: two avatars speak the same lesson into two folders
        self.gate = threading.Event()  # a lesson is ready only when this is set
        self.gate.set()
        self.practice, self.ear, self.broken = True, True, ""
        self.looks: list[str] = []
        self.busy, self.late = 0.0, 0.0  # seconds: every look waits so long for its answer, and so does an order that was taken
        self.one_by_one: threading.Semaphore | None = None  # a sentence is spoken only when it lets one through
        service = self

        class Answers(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None: ...

            def give(self, code: int, body: bytes, kind: str = "application/json", **more: str) -> None:
                self.send_response(code)
                for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), **{k.replace("_", "-"): v for k, v in more.items()}}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                service.looks.append(self.path)
                time.sleep(service.busy)
                part = self.path.strip("/").split("/")
                if part[:1] == ["avatars"] and len(part) == 2:
                    return self.give(200, json.dumps({"id": part[1], "name": "Eitan"}).encode())
                if part[-1] == "class":
                    return self.give(200, json.dumps({"voice": "windows", "speaks": ["en"], "hears": ["en"] if service.ear else []}).encode())
                state = service.states.get((part[1], part[-1])) if "lessons" in part else None
                return self.give(200, json.dumps(state).encode()) if state else self.give(404, b"{}")

            def do_POST(self) -> None:
                body, part = self.rfile.read(int(self.headers["Content-Length"])), self.path.split("?")[0].strip("/").split("/")
                if "lessons" in part:
                    taken = json.dumps(service.order(part[1], part[3], json.loads(body))).encode()
                    time.sleep(service.late)
                    return self.give(202, taken)
                if part[-1] == "say":
                    if service.one_by_one:
                        service.one_by_one.acquire(timeout=30)
                    service.said.append(json.loads(body))
                    return self.give(200, wav(1.2), "audio/wav", X_Practice="1" if service.practice else "0")
                if part[-1] == "hear":
                    service.said.append({"heard": len(body)})
                    return self.give(200, json.dumps(service.heard).encode()) if service.ear else self.give(409, b"{}")
                return self.give(404, b"{}")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def order(self, avatar: str, lesson: str, order: dict) -> dict:
        self.orders.append(copy.deepcopy(order) | {"of": lesson})
        old = self.states.get((avatar, lesson))
        if old and old["key"] == order["key"]:
            return old
        place = f"school/{lesson}/try-{len([o for o in self.orders]):02}/"
        state = self.states[avatar, lesson] = {"lesson": lesson, "key": order["key"], "state": "speaking", "folder": place, "practice": self.practice, "voice": "windows"}

        def speak() -> None:
            self.gate.wait(60)
            try:
                finish()
            except Exception as e:  # noqa: BLE001 - a mistake of this stand-in has to be seen
                self.broken = repr(e)

        def finish() -> None:
            folder = self.folder / "avatars" / avatar / place
            (folder / "spoken").mkdir(parents=True)
            body = order["lesson"]
            for step in body["steps"]:
                step |= {"seconds": 1.5, "audio": f"spoken/{step['id']}.wav" if step.get("say") or step.get("parts") else ""}
                if step["audio"]:
                    (folder / step["audio"]).write_bytes(wav(1.5))
            for i, text in enumerate(order["also"]):
                (folder / f"spoken/also{i}.wav").write_bytes(wav(1.1))
                (folder / f"spoken/also{i}.json").write_text(json.dumps({"text": text}), "utf-8")
            (folder / "lesson.json").write_text(json.dumps(body | {"practice_voice": "windows" if self.practice else ""}), "utf-8")
            state["state"] = "done"
            (folder / "state.json").write_text(json.dumps(state), "utf-8")
        threading.Thread(target=speak, daemon=True).start()
        return state


service_: Service


@pytest.fixture
def service(practice, monkeypatch, tmp_path):
    global service_
    made = service_ = Service(tmp_path)
    monkeypatch.setenv("TRAINER_URL", made.url)
    monkeypatch.setenv("CLASSROOM_TEACHER", "")
    teacher._alive.clear()
    teacher._module1.clear()
    voice._following.clear()
    teacher._alive[made.url] = (time.monotonic(), True)  # it runs: on a busy computer the first look takes longer than 0.3 s, and the "no" would hold for 20 s
    yield made
    made.gate.set()
    made.server.shutdown()
    teacher._alive.clear()
    teacher._module1.clear()


def script(client, as_, lesson, who="teacher@haifa") -> dict:
    return client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_(who)).json()


def spoken(client, as_, lesson, seconds=30.0) -> dict:
    """The script as soon as it has his voice."""
    end, took = time.monotonic() + seconds, []
    while time.monotonic() < end:
        began = time.monotonic()
        made = script(client, as_, lesson)
        took.append(round(time.monotonic() - began, 1))
        if any(s["audio"] for s in made["steps"]):
            return made
        time.sleep(0.05)
    with db.pool().connection() as c:
        kept = c.execute("select spoken from classroom.talk where session_id = %s", (lesson["id"],)).fetchone()
        locks = c.execute("select pid, state, wait_event_type, left(query, 90) as query from pg_stat_activity where datname = current_database() and pid <> pg_backend_pid() and state <> 'idle'").fetchall()
    raise AssertionError(f"the class never got his voice; asked {len(took)} times, the slowest {max(took)} s; {service_.broken or [(s['state'], s['folder'], s['key']) for s in service_.states.values()]}; the class has {kept}; orders {[(o['of'], o['key']) for o in service_.orders]}; "
                         f"looks {service_.looks[-4:]} of {len(service_.looks)}; there {teacher._alive}; waiting for it {[(at, len(w)) for at, w in voice._following.items()]}; the database {locks}; the threads {busy_with()}; "
                         f"the page reads {on_disk(kept['spoken'] if kept else '')}; kept {[(k[2:], round(time.time() - at, 1), made['voice']) for k, (at, made) in api._scripts.items() if k[0] == lesson['id']]}")


def on_disk(spoken: str) -> dict:
    """What the page finds in his folder, and where it looks."""
    media, file = teacher.Media("eitan"), service_.folder / "avatars/eitan" / spoken / "lesson.json"
    try:
        there = file.stat().st_size, [bool(s.get("audio")) for s in json.loads(file.read_text("utf-8"))["steps"]]
    except (OSError, ValueError) as e:
        there = repr(e)
    return {"looks in": str(teacher.trainer_data()), "service writes to": str(service_.folder), "path": str(media.path(spoken + "lesson.json")), "read": bool(media.read_json(spoken + "lesson.json")), "there": there}


def busy_with() -> list[str]:
    """Where each thread of the classroom stands: without it nobody can say afterwards why a class waited."""
    out = []
    for frame in sys._current_frames().values():
        own = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_stack(frame) if "classroom" in f.filename and "tests" not in f.filename]
        if own:
            out.append(" < ".join(reversed(own)))
    return out


def test_a_planned_lesson_is_spoken_beforehand(service, client, as_, lesson):
    made = spoken(client, as_, lesson)
    key = service.states["eitan", lesson["lesson_id"]]["key"]  # other planned lessons, left by the tests of other modules, are spoken beside it
    order = next(o for o in service.orders if o["key"] == key)
    from trainer.contract.models import Lesson
    assert Lesson.model_validate(order["lesson"]).steps[0].audio == "", "its contract takes it, and no sound of another lesson goes with it"
    assert order["also"] == says.always("en") and order["pace"] == 1.0
    assert all(s["audio"].startswith(f"school/{lesson['lesson_id']}/try-") for s in made["steps"] if s["say"])
    assert made["voice"] == "practice" and "voice" in made["teacher"]["practice"] and "silent" not in made["teacher"]["practice"], "a stand-in voice is called so"
    assert made["steps"][1]["start"] == 1.85, "the clock of the lesson follows his voice"
    sound, path = made["steps"][0]["audio"], f"/classroom/sessions/{lesson['id']}/teacher/"
    assert client.get(path + sound, headers=as_("student1@haifa")).content == wav(1.5)
    assert client.get(path + sound, headers=as_("student12@haifa")).status_code == 404, "a student of another class"
    assert client.get(path + sound, headers=as_("teacher@bergen")).status_code == 404, "another school"
    for other in (sound.rsplit("/", 2)[0] + "/lesson.json", f"school/other/try-01/{sound.rsplit('/', 1)[-1]}"):
        assert client.get(path + other, headers=as_("student1@haifa")).status_code == 404, "the answers in lesson.json, and other lessons, are for no student"
    assert do(client, as_, lesson, "start").json()["state"] == "running"
    # on a busy computer the same order is sent again, and the service answers with the same try
    assert service.states["eitan", lesson["lesson_id"]]["key"] == key and len(list(service.folder.glob(f"avatars/eitan/school/{lesson['lesson_id']}/try-*"))) == 1, "it was spoken once"


def test_the_same_lesson_by_two_avatars_lies_in_two_folders(service, client, as_, request):
    """A class of an earlier test still waited for the same lesson, by another avatar, and ordered it here. The stand-in told that one's "done" to Eitan's class too, which then had his voice
    in a folder that is not there: "the class never got his voice; state done" (GitHub, 1 and 2 January 2027)."""
    data, _ = choices(client, as_)
    with db.pool().connection() as c:
        body = c.execute("select body from core.lesson where id = %s", (data["lessons"][0]["id"],)).fetchone()["body"]
    assert voice.order("another", data["lessons"][0]["id"], body, 1.0)
    end = time.monotonic() + 20
    while not list(service.folder.glob("avatars/another/school/*/try-*/state.json")):
        assert time.monotonic() < end
        time.sleep(0.02)
    made = spoken(client, as_, request.getfixturevalue("lesson"), 15)
    assert (service.folder / "avatars/eitan" / made["steps"][0]["audio"]).is_file(), "his own, and not the other one's"


@pytest.fixture
def not_yet(service):
    """No lesson is ready before the test says so. It stands before `lesson`: that one is ordered as soon as it is planned, and on a busy computer it was spoken before the test began."""
    service.gate.clear()
    return service


def test_his_voice_comes_in_the_middle_of_a_class(not_yet, service, client, as_, lesson):
    """The class starts with the words. When he has spoken the lesson, he begins the sentence again, and every screen hears of it."""
    running(client, as_, lesson)
    silent = script(client, as_, lesson)
    assert silent["voice"] == "" and "silent" in silent["teacher"]["practice"] and not any(s["audio"] for s in silent["steps"])
    third = silent["steps"][2]
    with db.pool().connection() as c:
        c.execute("update classroom.run set position = %s, since = now() where session_id = %s", (third["start"] + 0.4, lesson["id"]))
    with screen(client, as_, lesson, "student", "student1@haifa", after=-1) as phone:
        until(phone, "hello")
        service.gate.set()
        assert until(phone, "script", 30.0)["data"] == {"voice": True}
        clock = until(phone, "clock")["data"]
    made = script(client, as_, lesson)
    again = next(s for s in reversed(made["steps"]) if s["start"] <= clock["t"])  # the sentence he was in: on a busy computer the class has gone on to a later one meanwhile
    assert made["steps"].index(again) >= 2 and made["steps"][2]["id"] == third["id"] and clock["playing"] and 0 <= clock["t"] - again["start"] < 0.5


def test_a_lesson_that_was_changed_is_spoken_again(service, client, as_, lesson, haifa):
    before = spoken(client, as_, lesson)
    with db.pool().connection() as c:
        was = c.execute("select body from core.lesson where id = %s", (lesson["lesson_id"],)).fetchone()["body"]
        new = json.loads(json.dumps(was))
        new["steps"][0]["say"] = "Good morning, class."
        c.execute("update core.lesson set body = %s where id = %s", (json.dumps(new), lesson["lesson_id"]))
    try:
        api._scripts.clear()
        do(client, as_, lesson, "start")
        after = spoken(client, as_, lesson)
        assert after["steps"][0]["say"] == "Good morning, class." and after["steps"][0]["audio"] != before["steps"][0]["audio"], "never the old sound with new words"
    finally:
        with db.pool().connection() as c:
            c.execute("update core.lesson set body = %s where id = %s", (json.dumps(was), lesson["lesson_id"]))


def test_without_the_service_the_class_has_the_words(client, as_, lesson):
    running(client, as_, lesson)
    made = script(client, as_, lesson)
    assert made["voice"] == "" and "silent" in made["teacher"]["practice"] and made["length"] > 10


def test_the_same_words_need_no_new_sounds(module_1):
    """The sample lesson that module 1 has finished keeps its sounds and films; with one other word it is another lesson."""
    body, media = his_lesson(module_1, []), teacher.Media("eitan")
    assert voice.by_himself("eitan", body)
    changed = json.loads(json.dumps(body))
    changed["steps"][1]["say"] = "Here is another riddle."
    assert not voice.by_himself("eitan", changed)
    assert not any(s["audio"] for s in teacher.script(changed, media.look(), media, [])["steps"])


def test_hebrew_and_arabic_go_the_same_way():
    body = {"id": "l", "language": "he", "steps": [{"id": "s1", "event": "lesson.start", "say": "שלום לכולם.", "audio": "old.wav", "seconds": 1}]}
    assert voice.key(body, 1.0) != voice.key(body | {"language": "ar"}, 1.0) != voice.key(body, 1.15)
    assert voice.form(body)["steps"][0]["audio"] == "" and body["steps"][0]["audio"] == "old.wav"
    for language in ("en", "he", "ar"):
        assert len(set(says.always(language))) == len(says.always(language)) >= 9 and not any("{" in s for s in says.always(language))


from .test_classroom import module_1  # noqa: E402, F401


def test_two_classes_that_wait_for_the_same_lesson_both_hear_it(service, lesson):
    with db.pool().connection() as c:
        body = c.execute("select body from core.lesson where id = %s", (lesson["lesson_id"],)).fetchone()["body"]
    service.gate.clear()
    told: list[str] = []
    for name in ("first", "second"):
        voice.follow("eitan", "two-classes", body, 1.0, lambda state, name=name: told.append(name))
    service.gate.set()
    end = time.monotonic() + 8
    while len(told) < 2 and time.monotonic() < end:
        time.sleep(0.05)
    assert told == ["first", "second"] and len([o for o in service.orders if o["key"] == voice.key(body, 1.0)]) >= 1
    assert not [at for at in voice._following if at[1] == "two-classes"]


def test_a_service_that_speaks_no_lessons_is_left_alone(service, lesson, monkeypatch):
    """An older service answers 404: it is asked a few times with growing pauses, not every second for half an hour. One that is there again in time gets the order."""
    monkeypatch.setattr(voice, "REFUSED", (0, 0, 0))
    asked = []
    monkeypatch.setattr(voice, "order", lambda *a: a[2]["steps"] or asked.append(a))  # the class of this test orders its own lesson meanwhile: that one does not count
    assert voice._wait("eitan", str(lesson["id"]), {"steps": [], "language": "en"}, 1.0) is None
    assert len(asked) == 4

    asked.clear()
    monkeypatch.setattr(voice, "ready", lambda *a: {"state": "done"} if len(asked) > 2 else None)
    assert voice._wait("eitan", str(lesson["id"]), {"steps": [], "language": "en"}, 1.0) == {"state": "done"}
