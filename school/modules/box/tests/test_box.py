"""Offline mode and sync: what a device kept arrives once, never twice, never lost; the person is checked when it arrives; the line becomes the mode of a lesson."""
from __future__ import annotations

import base64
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


def test_the_key_of_a_browser_is_the_persons_own_and_always_the_same(client, as_, monkeypatch):
    """Frontend seal.ts: what waits in a browser is sealed with it, so the same person must get the same key after every sign-in, and nobody else."""
    got = lambda who: client.get("/box/seal", headers=as_(who))
    first, again, other, teacher = (got(w) for w in ("student1@haifa", "student1@haifa", "student2@haifa", "teacher@haifa"))
    assert first.status_code == 200 and first.json() == again.json() and first.json()["uid"] == uid("student1@haifa")
    assert len({a.json()["keys"][0] for a in (first, other, teacher)}) == 3, "each has a key of his own"
    assert len(base64.b64decode(first.json()["keys"][0])) == 32 and first.headers["cache-control"] == "no-store"
    assert client.get("/box/seal").status_code == 401
    old, new = (bytes([n]) * 32 for n in (1, 2))
    monkeypatch.setenv("SCHOOL_FILE_KEY", base64.b64encode(old).decode())
    before = got("student1@haifa").json()["keys"]
    monkeypatch.setenv("SCHOOL_FILE_KEY", ",".join(base64.b64encode(k).decode() for k in (new, old)))
    after = got("student1@haifa").json()["keys"]
    assert len(after) == 2 and after[1] == before[0] and old not in base64.b64decode(before[0]), "after a new key of the service the older one still opens"
    monkeypatch.setattr(api.keys, "ring", lambda name: (_ for _ in ()).throw(api.keys.NoKey("none")))
    assert got("student1@haifa").json()["keys"] == [], "without a key of the service the page keeps it as before"


@pytest.fixture(autouse=True)
def clean():
    """Every test puts back what it made: its answers, rounds and changes of the line (devices whose name begins with test-) and its lessons.
    Lessons that the tests of another module left running are over and long past: the newest lesson of his class is then the one of these tests, in whatever order the modules run."""
    with db.pool().connection() as c:
        c.execute("""update core.session set state = 'ended', started_at = least(started_at, clock_timestamp() - interval '9 days'), ended_at = clock_timestamp() - interval '8 days'
                     where state in ('running', 'paused', 'taken_over') or ended_at > clock_timestamp() - interval '1 day'""")
    yield
    with db.pool().connection() as c:
        c.execute("delete from core.session where planned_at = '2001-01-01'")
        for table in ("box.answer", "box.round", "box.line", "box.word"):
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


def test_the_first_answer_to_a_question_counts_in_a_lesson_and_outside_it_may_be_tried_again(client, as_):
    tries = [item("student3@haifa", "box-3", 1), item("student3@haifa", "box-3", 2)]
    said = send(client, as_, "student3@haifa", tries).json()
    assert said["saved"] == [t["id"] for t in tries], "outside a lesson each try is kept"
    running = lesson()
    first, second = item("student3@haifa", "box-3", 1, session=running), item("student3@haifa", "box-3", 2, session=running)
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
    assert row["clock_ok"] is False and abs((row["came_at"] - row["made_at"]).total_seconds()) < 5, "a time that cannot be: our time of arrival stands in its place"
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


# ---- after the first review: who is away, the lesson by its time, wrong clocks, practice

def word(client, as_, who: str, page: str, device: str = "test-word", **more):
    return client.post("/box/here", headers=as_(who), json={"device": device, "page": page} | more)


def seen_before(seconds: float, device: str = "test-word", page: str = "%") -> None:
    """As if the last word of these pages had come so many seconds ago."""
    with db.pool().connection() as c:
        c.execute("update box.word set seen_at = clock_timestamp() - make_interval(secs => %s) where device = %s and page::text like %s", (seconds, device, page))


def overview(client, as_, who: str = "teacher@haifa") -> dict:
    said = client.get("/box/overview", headers=as_(who))
    assert said.status_code == 200, said.text
    return said.json()


def end(session: str, minutes: float = 0) -> None:
    with db.pool().connection() as c:
        c.execute("update core.session set state = 'ended', ended_at = %s where id = %s", (now(minutes), session))


def test_a_device_that_went_silent_is_named_and_nobody_says_all_saved(client, as_):
    """The blocker of both reviewers: two answers wait on a device without line, and the teacher read "All saved"."""
    page = str(uuid.uuid4())
    assert word(client, as_, "student1@haifa", page).status_code == 200
    seen = overview(client, as_)
    assert seen["known"] and seen["away"] == 0 and seen["here"] >= 1 and seen["waiting"] == 0
    seen_before(40)  # its line is gone: no word for 40 seconds
    seen = overview(client, as_)
    assert seen["known"] is False and seen["away"] == 1
    lost = [d for d in seen["devices"] if d["state"] == "away"]
    assert [d["who"] for d in lost] == ["Noam"] and lost[0]["practice"] is False
    assert 35 < (datetime.now(UTC) - datetime.fromisoformat(lost[0]["since"])).total_seconds() < 60, "since its last word"
    assert overview(client, as_, "teacher2@haifa")["known"], "not his student"
    word(client, as_, "student1@haifa", page, waiting=2)  # the line is back, and the device says what it holds
    seen = overview(client, as_)
    assert seen["known"] and seen["waiting"] == 2 and [(d["who"], d["state"], d["waiting"]) for d in seen["devices"]] == [("Noam", "here", 2)]
    word(client, as_, "student1@haifa", page, open=False)  # it is closed, with nothing left
    seen_before(3600)
    seen = overview(client, as_)
    assert seen["known"] and seen["closed"] >= 1 and seen["closed_at"] and not seen["devices"], "a page that said goodbye is not away"


def test_only_the_devices_of_the_students_of_this_lesson_count(client, as_):
    """The second review: after the lesson the teacher read "Not known yet: 2 devices are away", and both were old browsers."""
    old, own, his = (str(uuid.uuid4()) for _ in range(3))
    word(client, as_, "student1@haifa", old, waiting=1, device="test-word-old")
    word(client, as_, "teacher@haifa", own, device="test-word-own")
    seen_before(15 * 60, "test-word-old")
    seen_before(15 * 60, "test-word-own")
    running = lesson(started=-10)  # both went silent before it began
    seen = overview(client, as_)
    assert seen["known"] and seen["away"] == 0 and not seen["devices"] and seen["lesson"] == "8A"
    assert [(d["who"], d["waiting"]) for d in seen["earlier"]] == [("Noam", 1)], "named and not counted; the teacher's own browser is nobody's answer"
    word(client, as_, "student2@haifa", his)
    seen_before(40, page=his)
    seen = overview(client, as_)
    assert seen["known"] is False and [d["who"] for d in seen["devices"]] == ["Tamar"], "a device that went silent in the lesson counts"
    word(client, as_, "student2@haifa", his, practice="cut", mode="offline", waiting=2, open=False)
    seen = overview(client, as_)
    assert seen["known"] and seen["waiting"] == 2 and seen["devices"][0]["state"] == "closed", "the tab was closed in a practised cut: that is no silence"
    end(running, -1)
    assert overview(client, as_)["since"] == seen["since"], "after the end the page still speaks of this lesson"


def test_a_practised_cut_is_called_practice(client, as_):
    page = str(uuid.uuid4())
    word(client, as_, "student1@haifa", page, practice="cut", mode="offline")
    seen = overview(client, as_)
    assert seen["known"] is False and seen["away"] == seen["away_practice"] == 1 and seen["devices"][0]["practice"] is True, "at once, and as practice"
    running = lesson()
    cut = item("teacher@haifa", to="line", question="", answer={"was": "online", "mode": "offline", "practice": True}, waited=True)
    assert send(client, as_, "teacher@haifa", [cut], device="test-board").json()["saved"] == [cut["id"]]
    seen = overview(client, as_)
    mine = next(c for c in seen["changes"] if c["practice"])
    assert mine["mode"] == "offline" and mine["class_name"] is None and mine["late"] is True
    assert [x["mode"] for x in seen["lessons"] if x["id"] == running] == ["online"], "a practised cut is no outage of the lesson"
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.mode(c, running) == "online"
        assert not c.execute("select 1 from core.event where session_id = %s and kind = 'session.mode'", (running,)).fetchone()


def test_pages_of_one_device_share_their_rows_and_the_newest_word_counts(client, as_):
    a, b, c_ = (str(uuid.uuid4()) for _ in range(3))
    word(client, as_, "student2@haifa", a, waiting=1)
    word(client, as_, "student2@haifa", b, waiting=1)
    seen_before(40, page=a)  # one of two pages is gone without a word; the other still speaks for the same store
    assert overview(client, as_)["known"], "the device is here"
    word(client, as_, "student2@haifa", b, open=False)
    seen_before(5, page=b)
    seen_before(12, page=a)
    assert overview(client, as_)["known"] is True, "still in its time"
    seen_before(30, page=a)
    seen_before(28, page=b)
    assert overview(client, as_)["known"] is False, "one page closed, the other went silent at the same time: it may hold something"
    seen_before(120)
    word(client, as_, "student2@haifa", c_)
    assert count("box.word where device = 'test-word'") == 2, "a new page takes over an old row"
    word(client, as_, "student2@haifa", str(uuid.uuid4()), waiting=999_999)
    assert max(d["waiting"] for d in overview(client, as_)["devices"]) <= 500, "no device holds 999,999 answers"


def test_an_answer_belongs_to_the_lesson_in_which_it_was_given(client, as_):
    before = item("student5@haifa", "box-1")  # the page was opened before the lesson, and the line was cut: it does not know the lesson
    running = lesson(started=-5)
    in_it = item("student5@haifa", "box-2", made_at=now(-3))
    early = item("student5@haifa", "box-3", made_at=now(-8))
    last = item("student5@haifa", "box-4", session=running, made_at=now(-2))
    after = item("student5@haifa", "box-5", session=running, made_at=now(-0.5))
    end(running, -1)
    said = send(client, as_, "student5@haifa", [in_it, early, last, after, before]).json()
    assert not said["refused"] and len(said["saved"]) == 5
    with db.pool().connection() as c:
        rows = {str(r["id"]): (str(r["session_id"] or ""), str(r["named"] or "")) for r in c.execute("select id, session_id, named from box.answer where person_id = %s and device = %s",
                                                                                                      (by_email("student5@haifa.example").id, DEVICE)).fetchall()}
    assert rows[in_it["id"]] == (running, ""), "given while the lesson ran, by a page that did not know it: it counts in the lesson"
    assert rows[early["id"]] == ("", ""), "given before the lesson"
    assert rows[last["id"]] == (running, ""), "given in the lesson, arrived after its end"
    assert rows[after["id"]] == ("", running), "given after the end: kept, but not in the lesson"
    assert rows[before["id"]] == ("", ""), "given now, after the end"
    seen = client.get(f"/box/questions?shown={running}", headers=as_("student5@haifa")).json()
    assert seen["lesson"] is None and seen["ended"]["id"] == running and seen["ended"]["ended_at"], "the open page learns that its lesson has ended"
    assert {m["question"] for m in seen["mine"] if m["session_id"] == running} == {"box-2", "box-4"}
    assert [m["question"] for m in seen["mine"] if m["after"] == running] == ["box-5"]
    mine = next(x for x in overview(client, as_)["lessons"] if x["id"] == running)
    assert mine["state"] == "ended" and mine["answers"] == 2, "the teacher still sees the lesson that ended during the cut"
    assert client.get(f"/box/questions?shown={running}", headers=as_("student9@haifa")).json()["ended"] is None, "8B never had it"


def test_an_answer_after_the_end_goes_into_the_next_lesson_that_runs(client, as_):
    first, second = lesson(started=-20), lesson(started=-5)
    end(first, -10)
    late = item("student6@haifa", "box-1", session=first, made_at=now(-1))
    assert send(client, as_, "student6@haifa", [late]).json()["saved"]
    with db.pool().connection() as c:
        row = c.execute("select session_id, named from box.answer where id = %s", (late["id"],)).fetchone()
    assert (str(row["session_id"]), str(row["named"])) == (second, first)


def test_a_clock_that_is_a_day_wrong_is_seen_and_put_right(client, as_):
    for days in (-1, 1):
        who = "student7@haifa" if days < 0 else "student8@haifa"
        off = days * 24 * 60
        given = item(who, "box-1", made_at=now(off - 3))  # three minutes ago, by a clock that is a day wrong
        said = client.post("/box/answers", headers=as_(who), json={"device": DEVICE, "now": now(off), "items": [given]})
        assert said.json()["saved"] == [given["id"]], said.text
        with db.pool().connection() as c:
            row = c.execute("select made_at, came_at, clock_ok from box.answer where id = %s", (given["id"],)).fetchone()
        assert row["clock_ok"] is False and 170 < (row["came_at"] - row["made_at"]).total_seconds() < 190, "wrong, and put right by the difference"


def test_a_time_without_a_zone_is_refused_not_a_mistake(client, as_):
    assert send(client, as_, "student4@haifa", [item("student4@haifa", made_at="2026-12-27T10:00:00")]).status_code == 422


def test_came_later_is_what_the_device_says_not_a_hidden_minute(client, as_):
    running = lesson()
    waited, at_once = item("student3@haifa", "box-1", 0, running, waited=True), item("student3@haifa", "box-2", 0, running, waited=False)
    send(client, as_, "student3@haifa", [waited, at_once])
    mine = next(x for x in overview(client, as_)["lessons"] if x["id"] == running)
    assert (mine["answers"], mine["late"]) == (2, 1), "a cut of twenty seconds counts too"


def test_a_piece_that_must_wait_fills_no_log(client, as_):
    later = item("student2@haifa", to="nosuch")
    for _ in range(12):
        assert send(client, as_, "student2@haifa", [later], device="test-later").json()["later"] == [later["id"]]
    assert count("box.round where device = 'test-later'") == 1, "once in ten minutes, however often it comes"


def test_one_cut_seen_by_three_pages_is_one_change(client, as_):
    change = lambda was, to, minutes: item("teacher@haifa", to="line", question="", answer={"was": was, "mode": to}, made_at=now(minutes), waited=True)
    pages = [[change("online", "offline", -3 + n / 100), change("offline", "online", -1 + n / 100)] for n in range(3)]
    said = []
    tabs = [threading.Thread(target=lambda p=p: said.append(send(client, as_, "teacher@haifa", p, device="test-three").json())) for p in pages]
    [t.start() for t in tabs]
    [t.join() for t in tabs]
    assert all(len(s["saved"]) + len(s["had"]) == 2 for s in said), "every page may let its pieces go"
    assert [count("box.line where device = 'test-three' and mode = %s", m) for m in ("offline", "online")] == [1, 1]
