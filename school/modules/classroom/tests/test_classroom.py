"""The live classroom: a lesson is started, students join, ask without speaking, and the human teacher stops or takes over within a second, always."""
from __future__ import annotations

import json
import threading
import time
import wave

import pytest
from pydantic import TypeAdapter

from school import db, rights
from school.modules.classroom import api, live, offers, teacher
from school.people import by_email


@pytest.fixture(autouse=True)
def practice(monkeypatch, tmp_path):
    """The stand-in teacher, and no private folder of module 1: the tests run on every PC and on GitHub."""
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    api._scripts.clear()


def choices(client, as_):
    today = client.get("/classroom/today", headers=as_("teacher@haifa"))
    assert today.status_code == 200, today.text
    data = today.json()
    group = next(k for k in data["classes"] if k["name"] == "8A")
    return data, group


@pytest.fixture
def lesson(client, as_):
    """A planned lesson of 8A with the sample lesson. Thrown away afterwards, with everything that belongs to it."""
    data, group = choices(client, as_)
    made = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": group["id"], "lesson_id": data["lessons"][0]["id"]})
    assert made.status_code == 201, made.text
    yield made.json()
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = %s", (made.json()["id"],))


def do(client, as_, session, what, who="teacher@haifa", **more):
    return client.post(f"/classroom/sessions/{session['id']}/do", headers=as_(who), json={"what": what, **more})


def running(client, as_, lesson, approval=False):
    """Started. approval=False: the teacher has switched her yes off, so that an answer goes to the class at once (it is on by default)."""
    assert do(client, as_, lesson, "start").json()["state"] == "running"
    if not approval:
        assert do(client, as_, lesson, "approval_off").json()["approval"] is False
    return lesson


def joined(client, as_, lesson, who="student1@haifa"):
    answer = client.post("/classroom/join", headers=as_(who), json={"code": lesson["code"].lower(), "way": "code"})
    assert answer.status_code == 200, answer.text
    return answer.json()


def screen(client, as_, lesson, kind="board", who="teacher@haifa", after=0):
    got = client.post("/classroom/ticket", headers=as_(who), json={"session_id": lesson["id"], "screen": kind})
    assert got.status_code == 200, got.text
    return client.websocket_connect(f"/classroom/live/{lesson['id']}?ticket={got.json()['ticket']}&after={after}")


def until(socket, kind, seconds=3.0):
    """The next message of this kind, read in a thread: a test never hangs."""
    found: list = []

    def read():
        while True:
            m = socket.receive_json()
            if m["kind"] == kind:
                found.append(m)
                return

    t = threading.Thread(target=read, daemon=True)
    t.start()
    t.join(seconds)
    assert found, f"no message {kind} within {seconds} seconds"
    return found[0]


# --- 2.1 plan, start, pause, mute, take over --------------------------------------------------------------------------------------------------------------------

def test_a_teacher_plans_and_starts_a_lesson(client, as_, lesson):
    assert len(lesson["code"]) == 6 and lesson["state"] == "planned" and lesson["mine"] and lesson["teacher"] == "practice"
    started = do(client, as_, lesson, "start").json()
    assert started["state"] == "running" and started["clock"]["playing"]
    with db.pool().connection() as c:
        kinds = [r["kind"] for r in c.execute("select kind from core.event where session_id = %s order by at", (lesson["id"],)).fetchall()]
    assert kinds[:2] == ["session.started", "session.state"]
    assert lesson["id"] in [s["id"] for s in client.get("/classroom/today", headers=as_("teacher@haifa")).json()["sessions"]]


def test_nobody_else_leads_or_sees_it(client, as_, lesson):
    path = f"/classroom/sessions/{lesson['id']}"
    assert client.get(path, headers=as_("teacher2@haifa")).status_code == 404, "a teacher of another class"
    assert client.get(path, headers=as_("teacher@bergen")).status_code == 404, "another school"
    assert client.get(path, headers=as_("student12@haifa")).status_code == 404, "a student of another class"
    assert client.get(path, headers=as_("parent@haifa")).status_code == 403
    assert client.get(path, headers=as_("student1@haifa")).status_code == 200, "a student of the class sees it"
    assert do(client, as_, lesson, "start", "student1@haifa").status_code == 403
    assert do(client, as_, lesson, "start", "teacher2@haifa").status_code == 404
    assert do(client, as_, lesson, "start", "admin@haifa").status_code == 403, "the office does not lead a lesson"
    group = choices(client, as_)[1]
    other = client.get("/classroom/today", headers=as_("teacher@bergen")).json()
    wrong = client.post("/classroom/sessions", headers=as_("teacher@bergen"), json={"class_id": group["id"], "lesson_id": other["lessons"][0]["id"]})
    assert wrong.status_code == 404, "a class of another school"
    for screen_kind, who in (("board", "student1@haifa"), ("console", "teacher2@haifa"), ("student", "teacher@haifa")):
        assert client.post("/classroom/ticket", headers=as_(who), json={"session_id": lesson["id"], "screen": screen_kind}).status_code in (403, 404)


def test_only_possible_changes(client, as_, lesson):
    assert do(client, as_, lesson, "go_on").json()["state"] == "running", "go on from planned starts it"
    assert do(client, as_, lesson, "take_over").json()["state"] == "taken_over"
    refused = do(client, as_, lesson, "go_on")
    assert refused.status_code == 409 and refused.json()["code"] == "not_now", "after taking over the teacher gives it back first"
    assert do(client, as_, lesson, "give_back").json()["state"] == "paused"
    assert do(client, as_, lesson, "end").json()["state"] == "ended"
    assert do(client, as_, lesson, "start").status_code == 409


def test_the_human_teacher_always_wins(client, as_, lesson, haifa):
    running(client, as_, lesson)
    with db.school(haifa) as c:
        row = api.find(c, haifa, lesson["id"], lead=True)
        assert api.change(c, haifa, row, "paused", by="line")["state"] == "paused", "the line may stop him"
    do(client, as_, lesson, "take_over")
    for by in ("avatar", "line"):
        for to in ("running", "ended", "paused"):
            with db.school(haifa) as c, pytest.raises(api.Refused):
                api.change(c, haifa, api.find(c, haifa, lesson["id"]), to, by=by)
    assert client.get(f"/classroom/sessions/{lesson['id']}", headers=as_("teacher@haifa")).json()["state"] == "taken_over"


def test_stop_and_take_over_reach_the_screen_within_a_second_also_when_the_avatar_hangs(client, as_, lesson, monkeypatch):
    """Stop silences the screens first, then tells the avatar's service. Here that service hangs for five seconds."""
    hung = threading.Event()

    def hangs(self, *args):
        hung.set()
        time.sleep(5)

    monkeypatch.setattr(teacher.Practice, "pause", hangs)
    running(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        assert until(board, "state")["data"]["state"] == "running", "first the start, from before the screen was there"
        for what, state in (("stop", "paused"), ("go_on", "running"), ("take_over", "taken_over")):
            began = time.monotonic()
            assert do(client, as_, lesson, what).status_code == 200
            message = until(board, "state", 1.0)
            assert message["data"]["state"] == state and time.monotonic() - began < 1.0
    assert hung.wait(2), "the avatar's service heard of it too, afterwards"


def test_mute_and_one_step_back(client, as_, lesson):
    running(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        assert do(client, as_, lesson, "mute").json()["muted"]
        assert until(board, "muted")["data"]["on"] is True
        assert not do(client, as_, lesson, "unmute").json()["muted"]
    with db.pool().connection() as c:
        c.execute("update classroom.run set position = 12, since = now() where session_id = %s", (lesson["id"],))
    api._scripts.clear()
    began = time.monotonic()
    back = do(client, as_, lesson, "back").json()["clock"]["t"]
    took = time.monotonic() - began  # his clock runs on while the answer is made: a full PC needs longer
    steps = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()["steps"]
    assert any(-0.2 < back - s["start"] < took + 0.2 for s in steps) and back <= 12, (back, took, [s["start"] for s in steps])


def test_the_screens_get_every_message_after_a_broken_line(client, as_, lesson):
    running(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        first = until(board, "state")
    do(client, as_, lesson, "stop")
    do(client, as_, lesson, "go_on")
    with screen(client, as_, lesson, after=first["n"]) as board:
        until(board, "hello")
        again = [until(board, "state")["data"]["state"], until(board, "state")["data"]["state"]]
    assert again == ["paused", "running"], "the rest came, in order, and nothing twice"


def test_a_ticket_is_valid_once(client, as_, lesson):
    got = client.post("/classroom/ticket", headers=as_("teacher@haifa"), json={"session_id": lesson["id"], "screen": "board"}).json()["ticket"]
    with client.websocket_connect(f"/classroom/live/{lesson['id']}?ticket={got}") as board:
        assert board.receive_json()["kind"] == "hello"
    with pytest.raises(Exception), client.websocket_connect(f"/classroom/live/{lesson['id']}?ticket={got}") as board:
        board.receive_json()
    assert live.use("not a ticket", lesson["id"]) is None


def test_skip_the_next_part(client, as_, lesson):
    running(client, as_, lesson)
    before = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()
    assert do(client, as_, lesson, "skip", step="s03").status_code == 200
    after = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()
    assert "s03" not in [s["id"] for s in after["steps"]] and after["length"] < before["length"]
    assert do(client, as_, lesson, "skip", step="nothing").status_code == 409


def test_the_offer_send(client, as_, lesson, haifa):
    from school.modules.classroom.offers import send
    with screen(client, as_, lesson, kind="console") as console:
        until(console, "hello")
        with db.school(haifa) as c:
            assert send(c, lesson["id"], "quiz_open", {"quiz": "q"}, to="teacher") > 0
        assert until(console, "quiz_open")["data"] == {"quiz": "q"}
    with db.school(haifa) as c:
        assert send(c, "00000000-0000-0000-0000-000000000000", "quiz_open", {}) is None


# --- 2.2 joining without face recognition ---------------------------------------------------------------------------------------------------------------------

def test_join_by_code_or_qr_only_in_the_own_class(client, as_, lesson):
    me = joined(client, as_, lesson)
    assert me["joined"] and me["present"] == 1
    assert client.post("/classroom/join", headers=as_("student12@haifa"), json={"code": lesson["code"]}).json()["code"] == "no_code", "another class"
    assert client.post("/classroom/join", headers=as_("student1@bergen"), json={"code": lesson["code"]}).status_code == 404, "another school"
    assert client.post("/classroom/join", headers=as_("student1@haifa"), json={"code": "ZZZZZZ"}).status_code == 404
    assert client.post("/classroom/join", headers=as_("teacher@haifa"), json={"code": lesson["code"]}).status_code == 403
    assert client.post("/classroom/join", headers=as_("student2@haifa"), json={"code": lesson["code"], "way": "qr"}).status_code == 200
    people = {p["name"]: p for p in client.get(f"/classroom/sessions/{lesson['id']}/people", headers=as_("teacher@haifa")).json()}
    assert people["Noam"]["way"] == "code" and people["Tamar"]["way"] == "qr" and not people["Yusuf"]["here"]
    assert len(people) == 8 and people["Noam"]["seat"]
    with db.pool().connection() as c:
        ways = {r["way"] for r in c.execute("select data->>'way' as way from core.event where session_id = %s and kind = 'student.joined'", (lesson["id"],)).fetchall()}
    assert ways == {"code", "qr"}


def test_the_teacher_says_yes_by_list_or_seat(client, as_, lesson):
    people = client.get(f"/classroom/sessions/{lesson['id']}/people", headers=as_("teacher@haifa")).json()
    yusuf = next(p for p in people if p["name"] == "Yusuf")
    after = client.post(f"/classroom/sessions/{lesson['id']}/here", headers=as_("teacher@haifa"), json={"person_id": yusuf["person_id"], "way": "seat"}).json()
    assert next(p for p in after if p["name"] == "Yusuf") | {"answers": 0} == yusuf | {"here": True, "way": "seat", "named": True, "answers": 0}
    stranger = by_email("student12@haifa.example")
    assert client.post(f"/classroom/sessions/{lesson['id']}/here", headers=as_("teacher@haifa"), json={"person_id": stranger.id}).status_code == 404
    assert client.post(f"/classroom/sessions/{lesson['id']}/here", headers=as_("teacher2@haifa"), json={"person_id": yusuf["person_id"]}).status_code == 404


def test_young_classes_do_not_join_by_themselves(client, as_, lesson, monkeypatch):
    monkeypatch.setitem(rights.STUDENTS_FROM_GRADE, "IL", 9)
    refused = client.post("/classroom/join", headers=as_("student1@haifa"), json={"code": lesson["code"]})
    assert refused.status_code == 403 and refused.json()["code"] == "not_for_class"
    assert client.get("/classroom/mine", headers=as_("student1@haifa")).json() == []


def test_join_by_login_from_the_own_page(client, as_, lesson):
    mine = client.get("/classroom/mine", headers=as_("student1@haifa")).json()
    assert lesson["id"] in [s["id"] for s in mine]
    assert lesson["id"] not in [s["id"] for s in client.get("/classroom/mine", headers=as_("student12@haifa")).json()]
    assert client.post(f"/classroom/sessions/{lesson['id']}/enter", headers=as_("student1@haifa")).json()["joined"]


def test_the_qr_leads_to_the_join_page(client, as_, lesson):
    answer = client.get(f"/classroom/sessions/{lesson['id']}/qr", headers=as_("teacher@haifa"), params={"address": "http://127.0.0.1:5302/school.html"})
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("image/svg") and b"<svg" in answer.content and b"xmlns" in answer.content
    assert client.get(f"/classroom/sessions/{lesson['id']}/qr", headers=as_("teacher@haifa"), params={"address": "javascript:alert(1)"}).status_code == 422
    assert client.get(f"/classroom/sessions/{lesson['id']}/qr", headers=as_("student1@haifa"), params={"address": "http://x"}).status_code == 403


# --- 2.3 and 2.4: questions without speaking, answers with a name only when allowed --------------------------------------------------------------------------

def ask(client, as_, lesson, who="student1@haifa", **question):
    answer = client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_(who), json=question)
    assert answer.status_code == 201, answer.text
    return answer.json()


def test_a_question_by_text_is_answered_with_the_name(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        q = ask(client, as_, lesson, way="text", text="What does three x mean?")
        said = until(board, "answer")["data"]
    assert q["state"] == "answered" and said["sure"] and said["practice"] == "prepared"
    assert said["parts"][0]["text"] == "Good question, Noam." and said["parts"][1]["text"] == "Three x means three times x."
    lesson_now = client.get(f"/classroom/sessions/{lesson['id']}", headers=as_("teacher@haifa")).json()
    assert lesson_now["clock"]["wait"] > 0, "the lesson stands still while he answers, and goes on by itself"
    with db.pool().connection() as c:
        kept = c.execute("select data from core.event where session_id = %s and kind = 'question.asked'", (lesson["id"],)).fetchone()["data"]
    assert kept == {"way": "text", "text": "What does three x mean?", "answered": "yes"}


def test_from_the_room_he_says_no_name(client, as_, lesson):
    running(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        ask(client, as_, lesson, "teacher@haifa", way="text", text="What does three x mean?")
        assert until(board, "answer")["data"]["parts"][0]["text"] == "Good question, thank you for asking."


def test_what_he_does_not_know_goes_to_the_teacher(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    q = ask(client, as_, lesson, way="text", text="Who painted the Mona Lisa?")
    assert q["state"] == "not_sure" and "teacher" in q["proposal"][0]
    listed = client.get(f"/classroom/sessions/{lesson['id']}/questions", headers=as_("teacher@haifa")).json()
    assert listed[0]["who"] == "Noam" and listed[0]["state"] == "not_sure"
    assert client.post(f"/classroom/sessions/{lesson['id']}/questions/{q['id']}", headers=as_("teacher@haifa"), json={"what": "done"}).json()[0]["state"] == "done"


def test_ask_by_picture(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        again = ask(client, as_, lesson, way="picture", picture="again")
        said = until(board, "answer")["data"]["parts"]
    assert again["state"] == "answered" and said[0]["text"] == "Of course, once more." and said[1]["text"] == "Hello, class. I'm Eitan."
    helped = ask(client, as_, lesson, way="picture", picture="help")
    assert helped["state"] == "waiting" and helped["note"] == "help", "help goes to the human teacher, never to the AI"
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "picture"}).status_code == 422
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "  "}).status_code == 422


def test_only_who_joined_asks(client, as_, lesson):
    running(client, as_, lesson)
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "Hi"}).json()["code"] == "join_first"
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student12@haifa"), json={"way": "text", "text": "Hi"}).status_code == 404
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("teacher2@haifa"), json={"way": "text", "text": "Hi"}).status_code == 404


def test_answers_wait_for_the_teachers_yes(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    assert do(client, as_, lesson, "approval_on").json()["approval"]
    q = ask(client, as_, lesson, way="text", text="Why do we have to do it on both sides?")
    assert q["state"] == "waiting" and q["note"] == "approval" and "Think of the scale again." in q["proposal"]
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        decided = client.post(f"/classroom/sessions/{lesson['id']}/questions/{q['id']}", headers=as_("teacher@haifa"), json={"what": "yes"}).json()
        assert until(board, "answer")["data"]["question"] == q["id"]
    assert decided[0]["state"] == "answered"
    other = ask(client, as_, lesson, way="text", text="What does three x mean?")
    assert client.post(f"/classroom/sessions/{lesson['id']}/questions/{other['id']}", headers=as_("teacher@haifa"), json={"what": "skip"}).json()[0]["state"] == "skipped"
    assert client.post(f"/classroom/sessions/{lesson['id']}/questions/{other['id']}", headers=as_("teacher@haifa"), json={"what": "yes"}).status_code == 409


def test_while_taken_over_questions_go_to_the_teacher(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    do(client, as_, lesson, "take_over")
    q = ask(client, as_, lesson, way="text", text="What does three x mean?")
    assert q["state"] == "waiting" and q["note"] == "taken_over" and q["proposal"] == []


def test_a_spoken_question_is_never_kept_as_sound(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    with screen(client, as_, lesson, kind="console") as desk:
        until(desk, "hello")
        assert client.post(f"/classroom/sessions/{lesson['id']}/listening", headers=as_("student1@haifa"), json={"on": True}).status_code == 200
        assert until(desk, "speaking")["data"]["on"] is True, "the teacher sees that a student speaks to the AI"
    answer = client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_("student1@haifa") | {"Content-Type": "application/octet-stream"}, content=b"\x00\x01" * 16000)
    assert answer.status_code == 201 and answer.json()["state"] == "waiting" and answer.json()["note"] == "not_heard", "the practice teacher has no ear"
    with db.pool().connection() as c:
        columns = [r["column_name"] for r in c.execute("select column_name from information_schema.columns where table_schema = 'classroom'").fetchall()]
    assert not any(w in " ".join(columns) for w in ("sound", "audio", "voice", "picture_file")), "no column could hold a sound"
    assert client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_("student1@haifa"), content=b"").status_code == 422


def test_a_raised_hand(client, as_, lesson):
    joined(client, as_, lesson)
    assert client.post(f"/classroom/sessions/{lesson['id']}/hand", headers=as_("student1@haifa"), json={"up": True}).status_code == 200
    people = client.get(f"/classroom/sessions/{lesson['id']}/people", headers=as_("teacher@haifa")).json()
    raised = next(p for p in people if p["name"] == "Noam")
    assert raised["hand_up"] and raised["hand_at"]
    other = next(p for p in people if not p["hand_up"])
    kept = client.post(f"/classroom/sessions/{lesson['id']}/hands-down", headers=as_("teacher@haifa"), json={"person_id": other["person_id"]}).json()
    assert [p["name"] for p in kept if p["hand_up"]] == ["Noam"], "only the hand of the student whom the teacher named goes down"
    after = client.post(f"/classroom/sessions/{lesson['id']}/hands-down", headers=as_("teacher@haifa")).json()
    assert not any(p["hand_up"] for p in after)
    assert client.post(f"/classroom/sessions/{lesson['id']}/hand", headers=as_("student2@haifa"), json={"up": True}).json()["code"] == "join_first"


# --- the avatar of module 1 ------------------------------------------------------------------------------------------------------------------------------------

def test_his_files_only_what_a_screen_shows(client, as_, lesson, tmp_path):
    folder = tmp_path / "avatars" / "eitan"
    (folder / "poses/ready/try-01").mkdir(parents=True)
    (folder / "photos").mkdir()
    (folder / "poses/ready/try-01/pose.png").write_bytes(b"\x89PNG practice")
    (folder / "photos/me.jpg").write_bytes(b"private")
    (folder / "avatar.json").write_text('{"id": "eitan"}', "utf-8")
    base = f"/classroom/sessions/{lesson['id']}/teacher/"
    assert client.get(base + "poses/ready/try-01/pose.png", headers=as_("student1@haifa")).content == b"\x89PNG practice"
    for wrong in ("photos/me.jpg", "avatar.json", "poses/../photos/me.jpg", "poses/ready/try-01/x.exe"):
        assert client.get(base + wrong, headers=as_("teacher@haifa")).status_code == 404, wrong
    assert client.get(base + "poses/ready/try-01/pose.png", headers=as_("student12@haifa")).status_code == 404
    assert client.get(base + "poses/ready/try-01/pose.png", headers=as_("teacher@bergen")).status_code == 404


def test_the_script_has_every_step_with_its_time(client, as_, lesson):
    made = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("student1@haifa")).json()
    assert made["title"] == "Find the value of x" and made["steps"][0]["start"] == 0 and made["length"] > 60
    assert all(b["start"] > a["start"] for a, b in zip(made["steps"], made["steps"][1:]))
    assert made["teacher"]["ai"] and "pictures" in made["teacher"]["practice"], "without his folder the page says so"


def his_lesson(folder, films: list[dict]) -> dict:
    """A small finished lesson as module 1 leaves it, with a sound of its own length for every sentence. Gives back the lesson of the school."""
    for name in ("lesson-audio", "spoken", "speaking"):
        (folder / name).mkdir(parents=True)

    def sound(path: str, seconds: float) -> str:
        with wave.open(str(folder / path), "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", ""))
            w.writeframes(b"\0\0" * round(8000 * seconds))
        return path

    def step(id: str, event: str, say: str, seconds: float, **more) -> dict:
        return {"id": id, "event": event, "say": say, "audio": sound(f"lesson-audio/{id}.wav", seconds), "seconds": seconds, "wait": 0.0} | more
    lesson = {"id": "x", "title": "Small", "steps": [step("s01", "lesson.start", "Hello, class.", 1.5), step("s02", "speak", "Here is our riddle.", 2.0),
                                                     step("s03", "ask.class", "Which number is it?", 2.0, wait=2.5), step("s04", "board.write", "Three x.", 4.0, line=1)],
              "questions": [{"id": "q1", "question": "What does three x mean?", "student": "Maya", "ready_sentence": "Good question, Maya.", "ready_sentence_audio": sound("lesson-audio/ready.wav", 1.1),
                             "answer": ["Three x means three times x.", "It is x, plus x, plus x."], "answer_audio": [sound("lesson-audio/a1.wav", 1.2), sound("lesson-audio/a2.wav", 1.3)],
                             "then": "Is it clear now?", "then_audio": sound("lesson-audio/then.wav", 1.4), "about": "the lesson", "seconds": 7, "side_note": "3x = x + x + x"},
                            {"id": "q2", "question": "Who will win the football game tonight?", "student": "Maya", "ready_sentence": None, "answer": ["That is not part of our lesson."],
                             "answer_audio": [sound("lesson-audio/b1.wav", 1.0)], "about": "something else", "seconds": 2}]}
    sound("spoken/one.wav", 1.6)
    (folder / "spoken/one.json").write_text(json.dumps({"text": "Let us look at that together."}), "utf-8")
    (folder / "lesson.json").write_text(json.dumps(lesson), "utf-8")
    if films:
        (folder / "speaking.json").write_text(json.dumps({"cameras": 2, "films": films}), "utf-8")
    (folder.parents[1] / "avatar.json").write_text(json.dumps({"id": "eitan", "name": "Eitan", "others": [{"id": "lesson", "state": "done", "file": "lesson/try-01/lesson.json"}]}), "utf-8")
    return lesson


def film(id: str, *sentences, cameras=(1, 2), word="", practice=False) -> dict:
    return {"id": id, "cameras": list(cameras), "what": "speak", "sentences": [dict(zip(("id", "at", "seconds", "text"), s)) for s in sentences], "file": f"speaking/{id}/clip.mp4", "seconds": 9.0,
            "practice": practice, "word": word, "place": [0, 0, 9, 9], "camera": [0, 0, 9], "near": False}


@pytest.fixture
def module_1(tmp_path, monkeypatch):
    """His folder, and no service of module 1 beside it."""
    monkeypatch.setattr(teacher, "alive", lambda: False)
    return tmp_path / "avatars/eitan/lesson/try-01"


def test_every_sentence_of_an_answer_has_its_own_sound(module_1):
    """Until 27 December 2026 the sounds were one sentence behind the words: he was read as "Three x means three times x." and heard as "Good question, Maya."."""
    lesson, media = his_lesson(module_1, []), teacher.Media("eitan")
    look = media.look()
    made = teacher.script(lesson, look, media, [])

    def said(question: str, name: str = "") -> list[tuple[str, str]]:
        parts = api.spoken(teacher.from_the_lesson(made, question), "en", name, made["not_sure"], look["sayings"])
        return [(p["text"], p["audio"].rsplit("/", 1)[-1]) for p in parts]
    answer = [("Three x means three times x.", "a1.wav"), ("It is x, plus x, plus x.", "a2.wav"), ("Is it clear now?", "then.wav")]
    assert said("What does 3x mean?") == [("Let us look at that together.", "one.wav"), *answer], "from the room: never the name of the sample's student"
    assert said("What does 3x mean?", "Noam") == [("Good question, Noam.", ""), *answer]
    assert said("Who will win the football game tonight?", "Noam") == [("That is not part of our lesson.", "b1.wav")]
    assert media.seconds("lesson/try-01/lesson-audio/a2.wav") == 1.3 and media.seconds("lesson/try-01/lesson-audio/none.wav") == 0
    parts = api.spoken(teacher.from_the_lesson(made, "What does 3x mean?"), "en", "", made["not_sure"], look["sayings"])
    assert api.lasts(parts, media) == 7.3, "1.6 + 1.2 + 1.3 + 1.4 of sound, a moment before each, a pause at the end: he is not cut off in his last word"
    assert api.lasts([{"text": "No sound for this one.", "audio": ""}], None) == round(5 / 2.4 + 0.25 + 0.8, 2)


def test_he_pauses_between_two_sentences_and_waits_after_a_question(module_1):
    lesson, media = his_lesson(module_1, []), teacher.Media("eitan")
    made = teacher.script(lesson, media.look(), media, [])
    assert [s["start"] for s in made["steps"]] == [0, 1.85, 4.2, 9.05] and made["length"] == 14.05
    assert made["films"] == [] and not any(s["film"] for s in made["steps"])


def test_the_class_gets_only_films_that_fit(module_1):
    good = film("good", ("s02", 1.5, 2.0, "Here is our riddle."), ("s03", 4.0, 2.0, "Which number is it?"))
    lesson = his_lesson(module_1, [good, film("again", ("s01", 0.8, 1.5, "Hello, class."), word="again"), film("practice", ("s01", 0.8, 1.5, "Hello, class."), practice=True),
                                   film("one-camera", ("s01", 0.8, 1.5, "Hello, class."), cameras=[1]), film("other-sound", ("s04", 0.8, 3.0, "Three x."))])
    media = teacher.Media("eitan")
    made = teacher.script(lesson, media.look(), media, [])
    assert [f["id"] for f in made["films"]] == ["good", "other-sound"] and made["films"][0]["file"] == "lesson/try-01/speaking/good/clip.mp4"
    assert [(s["film"], s["film_at"], s["start"]) for s in made["steps"]] == [("", 0, 0), ("good", 1.5, 1.85), ("good", 4.0, 4.35), ("", 0, 9.2)], "in one film: the pause with which he was filmed"
    (module_1 / "speaking.json").write_text('{"films": [{"id": "broken"}]}', "utf-8")
    assert media.films("lesson/try-01/lesson.json") == []


def test_after_a_break_he_begins_the_sentence_again(client, as_, lesson):
    """And half a line does not stay on the board meanwhile: "x = 1" of "x = 15 / 3" would be a wrong result."""
    running(client, as_, lesson)
    steps = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()["steps"]
    writes = next(s for s in steps if s["event"] == "board.write")

    def stopped(t: float) -> float:
        with db.pool().connection() as c:
            c.execute("update classroom.run set position = %s, since = now() where session_id = %s", (t, lesson["id"]))
        t = do(client, as_, lesson, "stop").json()["clock"]["t"]
        do(client, as_, lesson, "go_on")
        return t
    assert stopped(writes["start"] + 1) == writes["start"]
    assert stopped(writes["start"] + writes["seconds"] + 0.05) >= writes["start"] + writes["seconds"] + 0.05, "the sentence was over: he goes on"


def test_the_messages_to_module_1_keep_its_contract():
    """What the line to WS /avatars/{id}/live sends, checked against trainer/contract."""
    from trainer.contract.models import FromBrowser
    sent: list = []

    class Fake:
        open = True

        def send(self, message):
            sent.append(message)

        def wait_answer(self, question, seconds):
            return {"type": "answer", "question": question, "heard": "what is x", "sentences": ["x is five."], "sure": True, "about_lesson": True, "passed_on": False}

        answers: dict = {}

        def close(self):
            sent.append("closed")

    one = teacher.Module1("eitan")
    one.lines["s"] = Fake()
    one.pause("s", 3.0)
    one.go_on("s")
    one.back("s", 1.0)
    reply = one.ask(None, teacher.Asked(id="q1", session="s", text="", way="voice", sound=b"\x00" * 64000), {})
    typed = one.ask(None, teacher.Asked(id="q2", session="s", text="What does 3x mean?", way="text"), PREPARED)
    one.stop("s")
    check = TypeAdapter(FromBrowser)
    for m in sent:
        if isinstance(m, dict):
            check.validate_python(m)
    assert reply.sure and reply.heard == "what is x" and sum(isinstance(m, bytes) for m in sent) == 2 and sent[-2:] == [{"type": "bye"}, "closed"]
    assert reply.practice == "written", "its sound does not reach the screens yet, and the page says so"
    assert typed.audio == ["three.wav"] and "q2" not in str(sent), "a written question is answered at once, with the sound that the lesson has for it"


PREPARED = {"questions": [{"id": id, "question": question, "answer": ["Three x means three times x."], "ready": "", "audio": ["three.wav"], "seconds": 3, "side_note": ""}
                          for id, question in (("q1", "What does three x mean?"), ("q2", "Why do we have to do it on both sides?"))],
            "steps": [{"say": "This plus five is in our way. We take away five, on both sides.", "line": "3x + 5 - 5 = 20 - 5"}]}


def test_the_lesson_answers_what_it_has_prepared_and_nothing_else():
    asked = ("What does 3x mean?", "what does THREE X mean", "Why do we do it on both sides?", "What does 5x mean?", "What does x mean?", "What is an equation?", "",
             "Why do we take five away from both sides?", "Why must we subtract 5 on both sides?", "Why do both sides of a rectangle have the same length?", "Why?")
    assert [(teacher.prepared(PREPARED, text) or {}).get("id") for text in asked] == ["q1", "q1", "q2", None, None, None, None, "q2", "q2", None, None]


def test_a_hanging_module_1_does_not_hold_the_class(monkeypatch):
    monkeypatch.delenv("CLASSROOM_TEACHER")
    began = time.monotonic()
    assert teacher.chosen("eitan").kind == "practice"
    assert time.monotonic() - began < 1.5


def test_stop_and_take_over_within_a_second_while_module_1_thinks_about_a_question(client, as_, lesson, monkeypatch):
    """Review 1: a question waited on a hanging module 1 inside the transaction that had locked the lesson, and Stop took 7.7 s. Now nothing is locked."""
    thinking = threading.Event()

    class Hangs(teacher.Practice):
        def ask(self, c, asked, made):
            thinking.set()
            time.sleep(4)
            return None

    monkeypatch.setattr(teacher, "by_kind", lambda kind, trainer_id: Hangs())
    running(client, as_, lesson)
    joined(client, as_, lesson)
    asking = threading.Thread(target=lambda: client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "Why?"}))
    asking.start()
    assert thinking.wait(3)
    took = {}
    for what in ("stop", "take_over"):
        began = time.monotonic()
        assert do(client, as_, lesson, what).status_code == 200
        took[what] = time.monotonic() - began
    asking.join(10)
    assert max(took.values()) < 1.0, took
    q = client.get(f"/classroom/sessions/{lesson['id']}/questions", headers=as_("teacher@haifa")).json()[0]
    assert q["state"] == "waiting" and q["note"] == "taken_over", "the lesson changed while he thought: the teacher has the question"


def test_one_student_cannot_hold_the_lesson_up(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    ask = lambda text: client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": text})
    first = ask("What is x?")
    assert first.status_code == 201 and first.json()["state"] in ("answered", "not_sure")
    with db.pool().connection() as c:
        held = c.execute("select since from classroom.run where session_id = %s", (lesson["id"],)).fetchone()["since"]
    states = [ask(f"Question {n}?").json() for n in range(2, 7)]
    assert all(s["state"] == "waiting" and s["note"] == "later" for s in states), states
    with db.pool().connection() as c:
        assert c.execute("select since from classroom.run where session_id = %s", (lesson["id"],)).fetchone()["since"] == held, "only the first answer held the lesson"
    too_many = ask("And one more?")
    assert too_many.status_code == 429 and too_many.json()["code"] == "too_many"


def test_an_answer_does_not_hold_up_another_one_that_plays(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    joined(client, as_, lesson, "student2@haifa")
    client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "What is x?"})
    second = client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student2@haifa"), json={"way": "text", "text": "What is y?"}).json()
    assert second["state"] == "waiting" and second["note"] == "busy", "one turn at a time: the teacher decides about the next"


def test_a_screen_that_opens_does_not_play_old_messages_again(client, as_, lesson):
    running(client, as_, lesson)
    joined(client, as_, lesson)
    client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "What is x?"})
    with screen(client, as_, lesson, after=-1) as board:
        hello = until(board, "hello")
        assert hello["data"]["from"] > 0
        assert do(client, as_, lesson, "stop").status_code == 200
        first = until(board, "state")
        assert first["n"] > hello["data"]["from"] and first["data"]["state"] == "paused", "the first message after hello is new"
    with screen(client, as_, lesson, after=0) as board:  # a broken line comes back with what it missed, each with its age
        until(board, "hello")
        assert until(board, "answer")["age"] >= 0


def test_answers_wait_for_the_teachers_yes_by_default(client, as_, lesson):
    assert lesson["approval"] is True
    running(client, as_, lesson, approval=True)
    joined(client, as_, lesson)
    q = client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "Is x five?"}).json()
    assert q["state"] == "waiting" and q["note"] == "approval"
    with db.pool().connection() as c:
        sent = c.execute("select count(*) as n from classroom.message where session_id = %s and kind = 'answer'", (lesson["id"],)).fetchone()["n"]
    assert sent == 0, "nothing of a student's question reaches the class before the teacher's yes"


def test_students_of_a_young_class_do_not_watch_either(client, as_, lesson, monkeypatch):
    monkeypatch.setitem(rights.STUDENTS_FROM_GRADE, "IL", 9)
    for answer in (client.post("/classroom/ticket", headers=as_("student1@haifa"), json={"session_id": lesson["id"], "screen": "student"}),
                   client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("student1@haifa")),
                   client.get(f"/classroom/sessions/{lesson['id']}", headers=as_("student1@haifa")),
                   client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "Hi?"})):
        assert answer.status_code == 403 and answer.json()["code"] == "not_for_class", answer.text
    assert client.post("/classroom/ticket", headers=as_("teacher@haifa"), json={"session_id": lesson["id"], "screen": "board"}).status_code == 200


def test_again_counts_like_a_question(client, as_, lesson):
    """Review 2: "say that again" skipped the one-a-minute rule and the teacher's yes."""
    running(client, as_, lesson)
    joined(client, as_, lesson, "student2@haifa")
    again = lambda: client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student2@haifa"), json={"way": "picture", "picture": "again"}).json()
    assert again()["state"] == "answered"
    assert [again()["note"] for _ in range(3)] == ["later"] * 3, "one a minute: the lesson goes on"
    assert do(client, as_, lesson, "approval_on").json()["approval"]
    joined(client, as_, lesson, "student3@haifa")
    q = client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student3@haifa"), json={"way": "picture", "picture": "again"}).json()
    assert q["state"] == "waiting" and q["note"] == "approval"


def test_a_student_who_holds_ask_never_stops_the_lesson(client, as_, lesson):
    """Review 2: a student's "listening" silenced the board. Now it is a sign for the teacher only, counted like a question."""
    running(client, as_, lesson)
    joined(client, as_, lesson, "student3@haifa")
    hold = lambda: client.post(f"/classroom/sessions/{lesson['id']}/listening", headers=as_("student3@haifa"), json={"on": True})
    with screen(client, as_, lesson, after=-1) as board:
        until(board, "hello")
        assert hold().status_code == 200
        with db.pool().connection() as c:
            sent = c.execute("select kind, to_whom from classroom.message where session_id = %s and kind in ('listening', 'speaking')", (lesson["id"],)).fetchall()
        assert [(m["kind"], m["to_whom"]) for m in sent] == [("speaking", "teacher")], "nothing reaches the board"
    assert all(hold().status_code == 200 for _ in range(5))
    refused = hold()
    assert refused.status_code == 429 and refused.json()["code"] == "too_many"
    with screen(client, as_, lesson, kind="console", after=-1) as desk:  # the teacher at the big screen: the room listens, every screen shows it
        until(desk, "hello")
        assert client.post(f"/classroom/sessions/{lesson['id']}/listening", headers=as_("teacher@haifa"), json={"on": True}).status_code == 200
        assert until(desk, "listening")["data"]["on"] is True
    api._speaking.clear()


# --- a lesson for later (the page Lesson Setup of the teacher) ----------------------------------------------------------------------------------------------------

def test_a_lesson_is_planned_for_a_day_and_an_hour_of_the_school(client, as_):
    """It stands in the days ahead at the hour of the timetable, a second one does not fit there, the students do not join it yet, and it can be taken back."""
    data, group = choices(client, as_)
    who, ahead = as_("teacher@haifa"), lambda: client.get("/classroom/ahead", headers=as_("teacher@haifa")).json()["slots"]
    slot = ahead()[-1]
    assert slot["class_name"] == "8A" and slot["session_id"] is None and slot["until"] > slot["at"]
    new = {"class_id": group["id"], "lesson_id": data["lessons"][0]["id"], "day": slot["day"], "at": slot["at"]}
    made = client.post("/classroom/sessions", headers=who, json=new)
    assert made.status_code == 201, made.text
    try:
        with db.pool().connection() as c:
            local = c.execute("""select to_char(s.planned_at at time zone h.time_zone, 'YYYY-MM-DD HH24:MI') as at from core.session s join core.school h on h.id = s.school_id
                                 where s.id = %s""", (made.json()["id"],)).fetchone()["at"]
        assert local == f"{slot['day']} {slot['at']}", "the hour on the clock of the school"
        mine = [s for s in ahead() if s["day"] == slot["day"] and s["at"] == slot["at"]]
        assert [(s["session_id"], s["lesson_title"]) for s in mine] == [(made.json()["id"], data["lessons"][0]["name"])], "one line for the hour, with its lesson"
        again = client.post("/classroom/sessions", headers=who, json=new)
        assert again.status_code == 409 and again.json()["code"] == "time_taken"
        assert made.json()["id"] not in [s["id"] for s in client.get("/classroom/mine", headers=as_("student1@haifa")).json()], "not days before it begins"
        assert do(client, as_, made.json(), "end").json()["state"] == "ended"
        assert all(s["session_id"] is None for s in ahead())
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (made.json()["id"],))


def test_the_teacher_sees_what_he_will_write_before_the_lesson(client, as_):
    data, group = choices(client, as_)
    got = client.get(f"/classroom/lessons/{data['lessons'][0]['id']}", headers=as_("teacher@haifa")).json()
    assert got["lines"][0] == "3x + 5 = 20" and got["minutes"] > 1 and got["steps"] > len(got["lines"])
    faces = client.get("/classroom/ahead", headers=as_("teacher@haifa")).json()["faces"]
    assert len(next(f for f in faces if f["class_id"] == group["id"])["names"]) == 5
    assert client.get(f"/classroom/lessons/{group['id']}", headers=as_("teacher@haifa")).status_code == 404


@pytest.mark.parametrize("day, at, code", [("2020-01-06", "09:00", "wrong_time"), ("2099-01-06", "09:00", "wrong_time"), ("2099-01-06", "25:00", "wrong_input")])
def test_a_lesson_is_not_planned_for_a_time_that_makes_no_sense(client, as_, day, at, code):
    data, group = choices(client, as_)
    no = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": group["id"], "lesson_id": data["lessons"][0]["id"], "day": day, "at": at})
    assert no.status_code == 422 and no.json()["code"] == code


def test_the_bell_counts_hands_and_questions_of_my_running_lesson(client, as_, lesson):
    me = by_email("teacher@haifa.example")

    def waits():
        with db.school(me) as c:
            return offers.waits(c, me.id)
    assert waits() == 0
    running(client, as_, lesson)
    joined(client, as_, lesson)
    client.post(f"/classroom/sessions/{lesson['id']}/hand", headers=as_("student1@haifa"), json={"up": True})
    assert waits() == 1
    do(client, as_, lesson, "end")
    assert waits() == 0, "a lesson that is over waits for nobody"
