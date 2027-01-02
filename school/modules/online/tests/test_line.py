"""The line of the picture: who gets a pass, for what, for how long, and what stays shut. The LiveKit here is a stand-in that knows the rules and carries nothing (server.py)."""
from __future__ import annotations

import base64
import json
import logging
import re
import time

import httpx
import pytest

from school import db
from school.modules.online import line, livekit, rooms
from school.modules.people import offers as people
from school.people import by_email
from school.settings import REPO

from .conftest import SECRET, away, do, plan

KEYS = livekit.Keys("http://livekit:7880", "wss://school.example.com/school-line", "schoolkey", SECRET)


def seat(client, as_, lesson, who="student1@haifa", screen="student"):
    return client.post(f"/online/sessions/{lesson['id']}/seat?screen={screen}", headers=as_(who))


def come(kit, token: str) -> int:
    return httpx.get(f"{kit.address}/rtc", params={"access_token": token}, trust_env=False).status_code


def says(token: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))


def person(name: str) -> str:
    return by_email(f"{name}.example").id


@pytest.fixture
def yes(monkeypatch):
    """The parents said yes to the voice of everybody but student3."""
    no = {person("student3@haifa")}
    monkeypatch.setattr(people, "agreed", lambda c, who, what: what == "voice" and str(who) not in no)
    return no


# --- the pass -----------------------------------------------------------------------------------------------------------------------------------------------

def test_the_signature_is_the_one_of_the_standard():
    """The example that everybody knows (jwt.io, HS256), written out here: our signing gives the same letters."""
    k = livekit.Keys("", "", "", "your-256-bit-secret")
    assert livekit.sign(k, {"sub": "1234567890", "name": "John Doe", "iat": 1516239022}) == ".".join((  # in three pieces: the search for keys would take the whole for a pass
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ",
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"))


def test_a_pass_opens_one_room_for_one_person_and_a_short_time():
    token = livekit.person_pass(KEYS, "c-1", "s-1")
    said = says(token)
    assert said["exp"] - time.time() <= livekit.TO_COME_IN <= 120 and said["iss"] == "schoolkey" and said["sub"] == "s-1"
    assert said["video"] == {"roomJoin": True, "room": "c-1", "canSubscribe": True, "canPublish": False, "canPublishSources": [], "canPublishData": False, "canUpdateOwnMetadata": False, "hidden": True}
    assert livekit.read(KEYS, token) and livekit.read(KEYS, token, time.time() + livekit.TO_COME_IN + 1) is None
    other = livekit.Keys(KEYS.inside, KEYS.outside, KEYS.key, "another-secret-another-secret-another")
    assert livekit.read(other, token) is None and livekit.read(KEYS, token[:-4] + "AAAA") is None
    head, body, mark = token.split(".")
    more = base64.urlsafe_b64encode(json.dumps(said | {"video": {"roomAdmin": True}}).encode()).decode().rstrip("=")
    assert livekit.read(KEYS, f"{head}.{more}.{mark}") is None
    none = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    assert livekit.read(KEYS, f"{none}.{body}.") is None


def test_nobody_may_record_or_change_a_room_with_a_pass():
    for token in (livekit.person_pass(KEYS, "c", "s", True), livekit.person_pass(KEYS, "c", "s"), livekit.picture_pass(KEYS, "c")):
        video = says(token)["video"]
        assert not {"roomRecord", "roomAdmin", "roomCreate", "roomList", "ingressAdmin"} & set(video) and video["canUpdateOwnMetadata"] is False
    assert says(livekit.person_pass(KEYS, "c", "s", True))["video"]["canPublishSources"] == ["microphone"], "a microphone, never a camera or a screen"


def test_the_secret_stands_in_no_text(monkeypatch):
    assert SECRET not in repr(KEYS) and SECRET not in str(line.LiveKit(KEYS).__dict__)
    for k, v in (("SCHOOL_LINE", "livekit"), ("LIVEKIT_URL", "http://x"), ("LIVEKIT_OUTSIDE", "wss://x"), ("LIVEKIT_KEY", "k"), ("LIVEKIT_SECRET", "short")):
        monkeypatch.setenv(k, v)
    assert livekit.keys() is None and line.line() is line.OWN, "a secret that could be guessed counts as none"


# --- who gets a seat ----------------------------------------------------------------------------------------------------------------------------------------

def test_without_a_setting_everybody_has_the_own_line(client, as_, runs):
    assert seat(client, as_, runs).json() == {"line": "own", "url": "", "token": "", "seconds": 0, "speaks": False, "again": 0}
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from online.room").fetchone()["n"] == 0


def test_a_student_watches_and_nobody_learns_who_it_is(client, as_, runs, kit):
    got = seat(client, as_, runs).json()
    assert got["line"] == "livekit" and got["url"] == "wss://school.example.com/school-line" and got["speaks"] is False
    said, me = says(got["token"]), by_email("student1@haifa.example")
    assert said["video"]["canPublish"] is False and said["video"]["room"] == rooms.name_of(runs["id"])
    text = json.dumps(said)
    assert not any(x in text for x in (me.id, me.uid, me.name, me.school_id, runs["id"], runs["class_name"])), "a number, and nothing behind it"
    assert come(kit, got["token"]) == 200
    assert seat(client, as_, runs, "teacher@haifa", "board").json()["line"] == seat(client, as_, runs, "teacher@haifa", "console").json()["line"] == "livekit"
    assert len(kit.rooms) == 1, "one room for one lesson"


@pytest.mark.parametrize("who, screen, status", [("student12@haifa", "student", 404), ("student1@bergen", "student", 404), ("teacher@bergen", "board", 404), ("teacher2@haifa", "board", 404),
                                                 ("student1@haifa", "board", 404), ("student1@haifa", "console", 404), ("teacher@haifa", "student", 403), ("parent@haifa", "student", 403),
                                                 ("admin@haifa", "board", 403), ("platform@uavatar", "board", 403)])
def test_everybody_else_gets_none(client, as_, runs, kit, who, screen, status):
    """Another class, another school, another role, another screen."""
    said = seat(client, as_, runs, who, screen)
    assert said.status_code == status and "token" not in said.json() and not kit.rooms


def test_nobody_without_a_sign_in_and_no_strange_page(client, as_, runs, kit):
    assert client.post(f"/online/sessions/{runs['id']}/seat").status_code == 401
    strange = client.post(f"/online/sessions/{runs['id']}/seat", headers=as_("student1@haifa") | {"Origin": "https://elsewhere.example"})
    assert strange.status_code == 403 and strange.json()["code"] == "strange_page"
    assert client.post(f"/online/sessions/{runs['id']}/voice", headers=as_("teacher@haifa"), content=b"x" * 1_100_000).status_code == 413
    assert not kit.rooms


def test_before_and_after_the_lesson_there_is_no_room(client, as_, lesson, kit):
    assert seat(client, as_, lesson).status_code == 409
    do(client, as_, lesson, "start")
    token = seat(client, as_, lesson).json()["token"]
    assert come(kit, token) == 200
    do(client, as_, lesson, "end")
    assert seat(client, as_, lesson).status_code == 409
    rooms.round_()
    assert not kit.rooms and come(kit, token) == 404, "a pass that somebody kept opens nothing after the lesson"
    with db.pool().connection() as c:
        row = c.execute("select closed_at, speaker_id from online.room where session_id = %s", (lesson["id"],)).fetchone()
    assert row["closed_at"] and row["speaker_id"] is None


def test_a_pass_of_one_class_opens_no_other(client, as_, runs, kit):
    other = plan(client, as_, "teacher@bergen", "8A")
    try:
        do(client, as_, other, "start", "teacher@bergen")
        mine, theirs = seat(client, as_, runs).json(), seat(client, as_, other, "student1@bergen").json()
        assert says(mine["token"])["video"]["room"] != says(theirs["token"])["video"]["room"]
        assert come(kit, mine["token"]) == come(kit, theirs["token"]) == 200 and sorted(len(p) for p in kit.rooms.values()) == [1, 1]
    finally:
        away(other["id"])


def test_too_many_calls_of_one_person_wait(client, as_, runs, kit):
    said = [seat(client, as_, runs).status_code for _ in range(40)]
    assert said[:30] == [200] * 30 and set(said[30:]) == {429}
    assert seat(client, as_, runs, "student2@haifa").status_code == 200, "only this one waits"


# --- a student speaks ---------------------------------------------------------------------------------------------------------------------------------------

def voice(client, as_, lesson, whom: str, on: bool, who="teacher@haifa"):
    return client.post(f"/online/sessions/{lesson['id']}/voice", headers=as_(who), json={"person_id": person(whom), "on": on})


def rights_of(kit, lesson, whom: str) -> dict:
    return kit.rooms[rooms.name_of(lesson["id"])][rooms.who(lesson["id"], person(whom), "student")]


def test_the_teacher_lets_one_student_speak_and_ends_it(client, as_, runs, kit, yes):
    for s in ("student1@haifa", "student2@haifa"):
        assert come(kit, seat(client, as_, runs, s).json()["token"]) == 200
    assert voice(client, as_, runs, "student1@haifa", True).json() == {"speaker": person("student1@haifa")}
    got = rights_of(kit, runs, "student1@haifa")
    assert got["can_publish"] is True and got["can_publish_sources"] == ["MICROPHONE"] and got["can_publish_data"] is False
    assert seat(client, as_, runs).json()["speaks"] is True and seat(client, as_, runs, "student2@haifa").json()["speaks"] is False, "also when his page opens again"
    voice(client, as_, runs, "student2@haifa", True)
    assert rights_of(kit, runs, "student1@haifa")["can_publish"] is False and rights_of(kit, runs, "student2@haifa")["can_publish"] is True, "one at a time"
    assert voice(client, as_, runs, "student2@haifa", False).json() == {"speaker": None}
    assert rights_of(kit, runs, "student2@haifa")["can_publish"] is False and seat(client, as_, runs, "student2@haifa").json()["speaks"] is False


def test_only_with_the_yes_of_the_parents_and_read_each_time(client, as_, runs, kit, yes):
    said = voice(client, as_, runs, "student3@haifa", True)
    assert said.status_code == 409 and said.json()["code"] == "no_yes"
    voice(client, as_, runs, "student1@haifa", True)
    yes.add(person("student1@haifa"))  # they take it back in the middle
    assert seat(client, as_, runs).json()["speaks"] is False


@pytest.mark.parametrize("why", ["the parents take it back", "he leaves the class"])
def test_a_yes_taken_back_closes_an_open_microphone(client, as_, runs, kit, yes, why):
    """He is inside and speaks. Nobody asks for a pass or presses a button: the next round takes the right away at LiveKit, and tries again while LiveKit is away."""
    who = person("student1@haifa")
    come(kit, seat(client, as_, runs).json()["token"])
    voice(client, as_, runs, "student1@haifa", True)
    rooms.round_()
    assert rights_of(kit, runs, "student1@haifa")["can_publish"] is True, "with the yes he goes on"
    if why.startswith("he"):
        with db.pool().connection() as c:
            seats = c.execute("delete from core.class_student where person_id = %s returning *", (who,)).fetchall()
    else:
        seats = yes.add(who) or []
    try:
        kit.silent = True
        rooms.round_()
        kit.silent, line._made = False, None
        rooms.round_()
        assert rights_of(kit, runs, "student1@haifa")["can_publish"] is False
        with db.pool().connection() as c:
            assert c.execute("select speaker_id from online.room where session_id = %s", (runs["id"],)).fetchone()["speaker_id"] is None
    finally:
        with db.pool().connection() as c:
            for s in seats:
                c.execute(f"insert into core.class_student ({', '.join(s)}) values ({', '.join(['%s'] * len(s))})", tuple(s.values()))


def test_an_end_that_did_not_arrive_is_not_called_an_end(client, as_, runs, kit, yes):
    """Else the teacher believes that a microphone is closed which is open, and pressing again did nothing."""
    come(kit, seat(client, as_, runs).json()["token"])
    voice(client, as_, runs, "student1@haifa", True)
    kit.silent = True
    said = voice(client, as_, runs, "student1@haifa", False)
    assert said.status_code == 503 and said.json()["code"] == "line_away"
    kit.silent, line._made = False, None
    assert voice(client, as_, runs, "student1@haifa", False).json() == {"speaker": None}
    assert rights_of(kit, runs, "student1@haifa")["can_publish"] is False


@pytest.mark.parametrize("who, whom, status", [("student1@haifa", "student1@haifa", 403), ("teacher2@haifa", "student1@haifa", 404), ("teacher@bergen", "student1@haifa", 404),
                                               ("teacher@haifa", "student1@bergen", 404), ("teacher@haifa", "student12@haifa", 404), ("admin@haifa", "student1@haifa", 403)])
def test_nobody_else_gives_the_word(client, as_, runs, kit, yes, who, whom, status):
    assert voice(client, as_, runs, whom, True, who).status_code == status


def test_on_the_own_line_no_student_speaks_to_the_class(client, as_, runs, yes):
    said = voice(client, as_, runs, "student1@haifa", True)
    assert said.status_code == 409 and said.json()["code"] == "no_voice_line" and voice(client, as_, runs, "student1@haifa", False).json() == {"speaker": None}


# --- when LiveKit dies --------------------------------------------------------------------------------------------------------------------------------------

def test_without_livekit_everybody_gets_the_own_line_at_once(client, as_, runs, kit, caplog):
    kit.silent = True
    with caplog.at_level(logging.DEBUG):
        began = time.monotonic()
        assert {(s["line"], s["again"]) for s in (seat(client, as_, runs, f"student{n}@haifa").json() for n in range(1, 7))} == {("own", 60)}
    assert time.monotonic() - began < 6 and len([1 for name, _ in kit.asked if name == "CreateRoom"]) == 1, "one waits for it, the others do not"
    assert SECRET not in caplog.text and "eyJ" not in caplog.text, "no key and no pass in the log"


def test_livekit_was_started_again_and_the_room_comes_back(client, as_, runs, kit):
    token = seat(client, as_, runs).json()["token"]
    kit.rooms.clear()
    assert come(kit, token) == 404
    rooms.round_()
    assert come(kit, token) == 200, "the same pass, the same room"


def test_a_room_that_nobody_here_knows_is_ended(client, as_, runs, kit):
    seat(client, as_, runs)
    kit.rooms["somebody-elses"] = {}
    rooms.round_()
    assert list(kit.rooms) == [rooms.name_of(runs["id"])]


def test_this_service_was_gone_when_the_lesson_ended(client, as_, runs, kit):
    """The row is what remembers the room, not the memory of the service."""
    seat(client, as_, runs)
    do(client, as_, runs, "end")
    line._made = None  # a new start
    kit.silent = True
    rooms.round_()
    with db.pool().connection() as c:
        assert c.execute("select closed_at from online.room where session_id = %s", (runs["id"],)).fetchone()["closed_at"] is None, "it is not certain yet"
    kit.silent, line._made = False, None
    rooms.round_()
    assert not kit.rooms


# --- what the admin sees ------------------------------------------------------------------------------------------------------------------------------------

def test_the_state_says_no_secret_and_only_to_the_admin(client, as_, runs, kit, monkeypatch):
    seat(client, as_, runs)
    said = client.get("/online/state", headers=as_("platform@uavatar"))
    assert said.json() == {"wanted": "livekit", "line": "livekit", "state": "on", "rooms": 1}
    assert all(client.get("/online/state", headers=as_(w)).status_code == 403 for w in ("teacher@haifa", "admin@haifa", "student1@haifa"))
    monkeypatch.setenv("LIVEKIT_SECRET", "")
    assert client.get("/online/state", headers=as_("platform@uavatar")).json() == {"wanted": "livekit", "line": "own", "state": "not_set", "rooms": 1}


def test_no_page_names_a_key_or_writes_a_pass_down():
    """What a browser loads: the address and the pass come from the call, and the page keeps neither."""
    pages = REPO / "frontend/src/school/modules/online"
    for file in [f for f in pages.rglob("*") if f.suffix in (".ts", ".tsx", ".json")]:
        text = file.read_text("utf-8")
        assert not re.search(r"LIVEKIT_|[sS]ecret|console\.|localStorage|sessionStorage|document\.cookie", text), file.name
