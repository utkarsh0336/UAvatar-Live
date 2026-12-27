"""Offline mode and sync: what a device kept arrives once, never twice, never lost; the person is checked when it arrives; the line becomes the mode of a lesson."""
from __future__ import annotations

import random
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from school import db
from school.modules.box import api, offers
from school.people import by_email

DEVICE = "test-device-1"


def now(minutes: float = 0) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def uid(who: str) -> str:
    return by_email(f"{who}.example").uid


def item(who: str, question: str = "box-1", choice: int = 0, session: str | None = None, to: str = "box", **more) -> dict:
    return {"id": str(uuid.uuid4()), "to": to, "by": uid(who), "session_id": session, "question": question, "answer": {"choice": choice}, "made_at": now()} | more


def send(client, as_, who: str, items: list[dict], device: str = DEVICE, waiting: int = 0, mode: str = "online"):
    return client.post("/box/answers", headers=as_(who), json={"device": device, "mode": mode, "waiting": waiting, "items": items})


def count(sql: str, *values) -> int:
    with db.pool().connection() as c:
        return c.execute(f"select count(*) as n from {sql}", values).fetchone()["n"]


@pytest.fixture(autouse=True)
def clean():
    """Every test puts back what it made: its answers, rounds and changes of the line (devices whose name begins with test-) and its lessons."""
    yield
    with db.pool().connection() as c:
        c.execute("delete from core.session where planned_at = '2001-01-01'")
        for table in ("box.answer", "box.round", "box.line"):
            c.execute(f"delete from {table} where device like %s", ("test-%",))


def lesson(teacher: str = "teacher@haifa", group: str = "8A", state: str = "running", started: float = -10) -> str:
    """A lesson of this class that began `started` minutes ago. planned_at 2001-01-01 marks it as made by these tests."""
    me = by_email(f"{teacher}.example")
    with db.school(me) as c:
        k = c.execute("select id, (select id from core.subject where code = 'maths') as subject from core.class where name = %s", (group,)).fetchone()
        return str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at)
                                values (%s, %s, %s, %s, %s, '2001-01-01', %s) returning id""", (me.school_id, k["id"], k["subject"], me.id, state, now(started))).fetchone()["id"])


def test_an_answer_sent_twice_is_stored_once(client, as_):
    one = item("student1@haifa")
    first = send(client, as_, "student1@haifa", [one])
    assert first.status_code == 200, first.text
    assert first.json()["saved"] == [one["id"]]
    again = send(client, as_, "student1@haifa", [one])  # the answer of the first call was lost on the way: the device sends it again
    assert again.json()["had"] == [one["id"]] and again.json()["saved"] == []
    assert count("box.answer where id = %s", one["id"]) == 1
    rounds = [r for r in client.get("/box/overview", headers=as_("teacher@haifa")).json()["rounds"] if r["device"] == DEVICE]
    assert [(r["sent"], r["saved"], r["had"]) for r in rounds] == [(1, 0, 1), (1, 1, 0)], "a log row for every round, newest first"


def test_two_tabs_at_the_same_moment_store_it_once(client, as_):
    one, said = item("student2@haifa", "box-2"), []
    tabs = [threading.Thread(target=lambda: said.append(send(client, as_, "student2@haifa", [one]).json())) for _ in range(4)]
    [t.start() for t in tabs]
    [t.join() for t in tabs]
    assert count("box.answer where id = %s", one["id"]) == 1
    assert all(one["id"] in s["saved"] + s["had"] for s in said), "every tab may delete it: it is here"
    assert sum(one["id"] in s["saved"] for s in said) == 1


def test_the_first_answer_to_a_question_counts(client, as_):
    first, second = item("student3@haifa", "box-3", 1), item("student3@haifa", "box-3", 2)
    said = send(client, as_, "student3@haifa", [first, second]).json()
    assert said["saved"] == [first["id"]] and said["refused"] == [{"id": second["id"], "code": "answered"}]


def test_a_thousand_answers_and_ten_cuts_none_lost_none_twice(client, as_, monkeypatch):
    """Eight devices, 1,008 answers, sent in rounds of 20. Ten cuts at random moments: before the round reaches the service, in the middle of a round
    (the service stops: nothing of it is kept), and after the save but before the answer reaches the device. None lost, none twice."""
    students = [f"student{i}@haifa" for i in range(1, 9)]
    lessons = [lesson() for _ in range(21)]
    devices = {s: {x["id"]: x for x in (item(s, q, i % 3, session) for session in lessons for i, q in enumerate(api.PRACTICE))} for s in students}
    made = {i for d in devices.values() for i in d}
    assert len(made) == 1008
    chance, cuts, rounds = random.Random(9), {"before": 0, "middle": 0, "after": 0}, 0
    plan = sorted(chance.sample(range(1, 50), 10))  # the rounds in which the line is cut: 8 devices need at least 56 rounds of 20
    kinds = chance.sample(["before", "middle", "after"] * 4, 10)
    real_take = api.take

    class Stop(Exception):
        """The service stops in the middle of a round: nothing of the round is kept."""

    while any(devices.values()):
        for who in students:
            kept = devices[who]
            if not kept:
                continue
            batch, rounds = list(kept.values())[:20], rounds + 1
            cut = kinds.pop() if plan and rounds == plan[0] else None
            if cut:
                plan.pop(0)
                cuts[cut] += 1
            if cut == "before":
                continue  # nothing reached the service; the device keeps everything
            if cut == "middle":
                stop_at = chance.randrange(1, len(batch))
                seen = iter(range(len(batch)))
                monkeypatch.setattr(api, "take", lambda *a: (_ for _ in ()).throw(Stop()) if next(seen) == stop_at else real_take(*a))
            said = send(client, as_, who, batch, device=f"test-{who.split('@')[0]}", waiting=len(kept) - len(batch))
            monkeypatch.setattr(api, "take", real_take)
            if cut == "middle":
                assert said.status_code == 500
                continue
            assert said.status_code == 200, said.text
            if cut == "after":
                continue  # saved, but the device never heard it
            for gone in said.json()["saved"] + said.json()["had"]:
                del kept[gone]
            assert not said.json()["refused"], said.json()["refused"]
    assert sum(cuts.values()) == 10 and all(cuts.values()), cuts
    assert count("box.answer where id = any(%s::uuid[])", list(made)) == 1008, "none lost"
    assert count("box.answer where session_id = any(%s::uuid[])", lessons) == 1008, "none twice"


def test_the_person_is_checked_when_it_arrives(client, as_):
    theirs = item("student1@haifa", "box-4")
    said = send(client, as_, "student2@haifa", [theirs]).json()  # made while student1 was signed in on this device, sent while student2 is
    assert said["later"] == [theirs["id"]] and count("box.answer where id = %s", theirs["id"]) == 0
    gone = client.post("/box/answers", json={"device": DEVICE, "items": [theirs]})  # the sign-in ran out meanwhile
    assert gone.status_code == 401 and count("box.answer where id = %s", theirs["id"]) == 0
    assert send(client, as_, "student1@haifa", [theirs]).json()["saved"] == [theirs["id"]], "it waited on the device for its own person"


def test_the_wrong_class_the_wrong_school_and_the_wrong_role(client, as_):
    of_8a = lesson()
    assert send(client, as_, "student9@haifa", [x := item("student9@haifa", session=of_8a)]).json()["refused"] == [{"id": x["id"], "code": "no_session"}], "8B is not in it"
    haifa = item("student1@haifa", "box-5")
    send(client, as_, "student1@haifa", [haifa], device="test-haifa")
    stolen = haifa | {"by": uid("student1@bergen")}
    assert send(client, as_, "student1@bergen", [stolen]).json()["refused"] == [{"id": haifa["id"], "code": "id_taken"}], "another school cannot touch it"
    assert send(client, as_, "teacher@haifa", [y := item("teacher@haifa")]).json()["refused"] == [{"id": y["id"], "code": "no_right"}]
    assert client.get("/box/overview", headers=as_("student1@haifa")).status_code == 403
    assert client.get("/box/questions", headers=as_("parent@haifa")).status_code == 403
    assert send(client, as_, "platform@uavatar", [item("platform@uavatar")]).status_code == 403
    seen = lambda who: {(r["who"], r["device"]) for r in client.get("/box/overview", headers=as_(who)).json()["rounds"]}
    noam = ("Noam", "test-haifa")  # student1 of Haifa
    assert noam in seen("teacher@haifa") and noam in seen("admin@haifa")
    assert noam not in seen("teacher2@haifa") and noam not in seen("teacher@bergen") and noam not in seen("admin@bergen")


def test_a_wrong_clock_and_broken_input(client, as_):
    wrong = item("student4@haifa", "box-6", made_at="2020-01-01T00:00:00+00:00")
    assert send(client, as_, "student4@haifa", [wrong]).json()["saved"] == [wrong["id"]]
    with db.pool().connection() as c:
        row = c.execute("select made_at, came_at, clock_ok from box.answer where id = %s", (wrong["id"],)).fetchone()
    assert row["clock_ok"] is False and abs((row["came_at"] - row["made_at"]).total_seconds()) < 5, "our time of arrival stands in its place"
    bad = [item("student4@haifa", "box-1", 3), item("student4@haifa", "nope"), item("student4@haifa", "box-1", True)]
    assert [r["code"] for r in send(client, as_, "student4@haifa", bad).json()["refused"]] == ["wrong_input", "no_question", "wrong_input"]
    assert send(client, as_, "student4@haifa", []).status_code == 422
    assert send(client, as_, "student4@haifa", [item("student4@haifa", answer={"text": "x" * 3000})]).status_code == 422
    assert send(client, as_, "student4@haifa", [item("student4@haifa")], device="no spaces").status_code == 422
    assert send(client, as_, "student4@haifa", [item("student4@haifa", to="nosuch")]).json()["later"], "a module that is not there yet: it waits on the device"


def test_the_line_of_the_teacher_is_the_mode_of_his_lesson(client, as_):
    running = lesson()
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.mode(c, running) == "online"
    change = lambda was, to, minutes: item("teacher@haifa", to="line", question="", answer={"was": was, "mode": to, "rtt_ms": 900, "loss": 0.4, "kbps": 120}, made_at=now(minutes))
    weak, gone, back = change("online", "weak", -3), change("weak", "offline", -2), change("offline", "online", -1)
    assert send(client, as_, "teacher@haifa", [weak, gone], device="test-board").json()["saved"] == [weak["id"], gone["id"]]
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.mode(c, running) == "offline"
    assert send(client, as_, "teacher@haifa", [gone, back], device="test-board").json() | {"at": 0} == {"saved": [back["id"]], "had": [gone["id"]], "later": [], "refused": [], "at": 0}
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.mode(c, running) == "online"
        moves = c.execute("select data from core.event where session_id = %s and kind = 'session.mode' order by at", (running,)).fetchall()
    assert [(m["data"]["from"], m["data"]["to"]) for m in moves] == [("online", "weak"), ("weak", "offline"), ("offline", "online")], "each change once"
    seen = client.get("/box/overview", headers=as_("teacher@haifa")).json()
    assert [x["mode"] for x in seen["lessons"] if x["id"] == running] == ["online"]
    assert [c["mode"] for c in seen["changes"][:3]] == ["online", "offline", "weak"]
    assert send(client, as_, "teacher@haifa", [change("online", "fast", 0)], device="test-board").json()["refused"][0]["code"] == "wrong_input"


def test_the_ping_is_open_and_small(client):
    assert client.get("/box/ping").status_code == 200
    assert len(client.get("/box/ping?size=1000").json()["fill"]) == 1000
    assert client.get("/box/ping?size=999999").status_code == 422


def test_the_student_sees_the_questions_the_lesson_and_what_arrived(client, as_):
    running = lesson()
    one = item("student5@haifa", "box-2", 2, running)
    send(client, as_, "student5@haifa", [one])
    seen = client.get("/box/questions", headers=as_("student5@haifa")).json()
    assert seen["lesson"]["id"] == running and seen["lesson"]["class_name"] == "8A"
    assert [q["code"] for q in seen["questions"]] == list(api.PRACTICE)
    assert [(m["question"], m["choice"], m["session_id"]) for m in seen["mine"]] == [("box-2", 2, running)]
    assert client.get("/box/questions", headers=as_("student9@haifa")).json()["lesson"] is None, "8B has no lesson now"
    with db.school(by_email("teacher@haifa.example")) as c:
        held = offers.export_person(c, by_email("student5@haifa.example").id)
    assert [a["id"] for a in held["answers"]] == [one["id"]] and held["rounds"]


def test_the_answers_of_another_module_go_to_its_take_answer(client, as_, monkeypatch):
    """A module with answers of its own (M05) offers take_answer(c, me, item): it stores once and says so. A mistake there keeps the answer on the device."""
    stored: dict[str, dict] = {}

    def take_answer(c, me, item):
        if item["question"] == "broken":
            raise ValueError("a mistake in the other module")
        if item["id"] in stored:
            return "had", ""
        stored[item["id"]] = item | {"who": me.uid}
        return "saved", ""

    monkeypatch.setattr(api, "ask", lambda what, *a, stand_in, **k: take_answer(*a) if what == "learning.take_answer" else stand_in)
    one, broken = item("student1@haifa", "q-17", to="learning"), item("student1@haifa", "broken", to="learning")
    said = send(client, as_, "student1@haifa", [one, broken]).json()
    assert said["saved"] == [one["id"]] and said["later"] == [broken["id"]]
    assert stored[one["id"]]["who"] == uid("student1@haifa") and stored[one["id"]]["device"] == DEVICE
    assert send(client, as_, "student1@haifa", [one]).json()["had"] == [one["id"]]
