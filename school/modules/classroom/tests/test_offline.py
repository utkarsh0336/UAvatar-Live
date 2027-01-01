"""What a student did in a running class while the line was gone arrives once: "I am here", a raised hand, a question. Never in another class, never for somebody else."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from school import db
from school.people import by_email

from .test_classroom import do, joined, lesson, practice, running  # noqa: F401 - fixtures


def at(minutes: float = 0) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def piece(session: str, kind: str, who: str = "student1@haifa", when: float = 0, **said) -> dict:
    return {"id": str(uuid.uuid4()), "to": "classroom", "by": by_email(f"{who}.example").uid, "session_id": session, "question": kind, "answer": said, "made_at": at(when)}


def send(client, as_, items: list[dict], who: str = "student1@haifa", **more) -> dict:
    got = client.post("/box/answers", headers=as_(who), json={"device": "test-device-9", "items": items} | more)
    assert got.status_code == 200, got.text
    return got.json()


def rows(sql: str, *values) -> list[dict]:
    with db.pool().connection() as c:
        return c.execute(sql, values).fetchall()


def events_of(session: str, kind: str) -> list[dict]:
    return rows("select * from core.event where session_id = %s and kind = %s order by at", session, kind)


def test_here_hand_and_question_arrive_once_with_the_time_of_the_device(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    sid = lesson["id"]
    pieces = [piece(sid, "here", when=-0.05), piece(sid, "hand", when=-0.04, up=True), piece(sid, "question", when=-0.03, way="text", text="What does three x mean?")]
    assert send(client, as_, pieces)["saved"] == [p["id"] for p in pieces]
    again = send(client, as_, pieces)
    assert again["had"] == [p["id"] for p in pieces] and not again["saved"], "the answer of the service was lost: it comes again and counts once"
    assert [str(e["id"]) for e in events_of(sid, "student.joined")] == [pieces[0]["id"]]
    raised = events_of(sid, "hand.raised")
    assert len(raised) == 1 and abs((raised[0]["at"] - datetime.fromisoformat(pieces[1]["made_at"])).total_seconds()) < 3
    member = next(m for m in client.get(f"/classroom/sessions/{sid}/people", headers=as_("teacher@haifa")).json() if m["here"])
    assert member["hand_up"] and member["asked"] == 1, "the teacher sees the hand and the question"
    asked = client.get(f"/classroom/sessions/{sid}/questions", headers=as_("teacher@haifa")).json()
    assert [(q["state"], q["note"]) for q in asked] == [("waiting", "line")] and asked[0]["proposal"], "the prepared answer waits for the teacher's yes: he never begins to speak by himself"
    said = client.post(f"/classroom/sessions/{sid}/questions/{asked[0]['id']}", headers=as_("teacher@haifa"), json={"what": "yes"})
    assert said.status_code == 200 and said.json()[0]["state"] == "answered" and len(events_of(sid, "question.asked")) == 1


def test_after_the_class_it_is_kept_for_the_teacher_but_nothing_done_after_its_end(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    sid = lesson["id"]
    with db.pool().connection() as c:
        c.execute("update core.session set started_at = now() - interval '30 minutes' where id = %s", (sid,))
    do(client, as_, lesson, "end")
    with db.pool().connection() as c:
        c.execute("update core.session set ended_at = now() - interval '5 minutes' where id = %s", (sid,))
    inside = [piece(sid, "here", when=-20), piece(sid, "hand", when=-10, up=True), piece(sid, "question", when=-9, way="picture", picture="example")]
    late = [piece(sid, "hand", when=-1, up=True), piece(sid, "question", when=-1, way="text", text="Is anybody there?")]
    got = send(client, as_, inside + late)
    assert got["saved"] == [p["id"] for p in inside] and {n["code"] for n in got["refused"]} == {"not_now"}
    assert rows("select hand_up from classroom.participant where session_id = %s", sid) == [{"hand_up": False}], "a class that is over shows no raised hand"
    question = rows("select state, answer, at from classroom.question where session_id = %s", sid)
    assert len(question) == 1 and question[0]["state"] == "not_sure" and events_of(sid, "question.asked")[0]["data"]["answered"] == "passed_on"
    send(client, as_, inside)
    assert len(events_of(sid, "question.asked")) == 1 == len(events_of(sid, "hand.raised"))


def test_what_the_call_of_the_class_took_already_is_not_stored_a_second_time(client, as_, lesson):  # noqa: F811
    """The line broke after the save and before the answer: the page kept the piece, and the class has it."""
    joined(client, as_, running(client, as_, lesson))
    sid = lesson["id"]
    assert client.post(f"/classroom/sessions/{sid}/hand", headers=as_("student1@haifa"), json={"up": True}).status_code == 200
    assert client.post(f"/classroom/sessions/{sid}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "Why minus five?"}).status_code == 201
    got = send(client, as_, [piece(sid, "here"), piece(sid, "hand", up=True), piece(sid, "question", way="text", text="Why minus five?")])
    assert len(got["had"]) == 3 and len(events_of(sid, "hand.raised")) == 1 == len(events_of(sid, "student.joined"))
    assert len(rows("select id from classroom.question where session_id = %s", sid)) == 1


def test_an_old_word_of_the_hand_does_not_lift_it_again(client, as_, lesson):  # noqa: F811
    joined(client, as_, running(client, as_, lesson))
    sid = lesson["id"]
    client.post(f"/classroom/sessions/{sid}/hand", headers=as_("student1@haifa"), json={"up": False})
    assert send(client, as_, [piece(sid, "hand", when=-3, up=True)])["saved"]
    assert rows("select hand_up from classroom.participant where session_id = %s", sid) == [{"hand_up": False}] and len(events_of(sid, "hand.raised")) == 1


def test_up_down_and_up_again_within_seconds_is_two_hands(client, as_, lesson):  # noqa: F811
    """Found by pulling the plug (school/boxed/plug.py): the third word was taken for the first one, and the hand stayed down."""
    joined(client, as_, running(client, as_, lesson))
    sid, me = lesson["id"], as_("student1@haifa")
    for up in (True, False):
        assert client.post(f"/classroom/sessions/{sid}/hand", headers=me, json={"up": up}).status_code == 200
    third = piece(sid, "hand", when=0.01, up=True)
    assert send(client, as_, [third])["saved"] == [third["id"]]
    assert rows("select hand_up from classroom.participant where session_id = %s", sid) == [{"hand_up": True}] and len(events_of(sid, "hand.raised")) == 2
    # the teacher has seen it. The call of the same hand had been taken, only its answer was lost: it is not lifted again
    client.post(f"/classroom/sessions/{sid}/hands-down", headers=as_("teacher@haifa"))
    lost = piece(sid, "hand", up=True) | {"made_at": third["made_at"]}
    assert send(client, as_, [lost])["had"] == [lost["id"]] and rows("select hand_up from classroom.participant where session_id = %s", sid) == [{"hand_up": False}]


def test_a_device_whose_clock_was_moved_still_belongs_to_the_class_it_named(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    do(client, as_, lesson, "end")
    with db.pool().connection() as c:
        c.execute("update core.session set ended_at = now() - interval '5 minutes', started_at = now() - interval '50 minutes' where id = %s", (lesson["id"],))
    one = piece(lesson["id"], "here", when=60 * 24 * 300)
    assert send(client, as_, [one], now=at())["saved"] == [one["id"]]
    ended = rows("select ended_at from core.session where id = %s", lesson["id"])[0]["ended_at"]
    assert rows("select joined_at from classroom.participant where session_id = %s", lesson["id"])[0]["joined_at"] == ended


def test_the_wrong_class_the_wrong_school_the_wrong_role_and_broken_words(client, as_, lesson, monkeypatch):  # noqa: F811
    running(client, as_, lesson)
    sid = lesson["id"]
    for who in ("student9@haifa", "student1@bergen"):
        got = send(client, as_, [piece(sid, k, who, **said) for k, said in (("here", {}), ("hand", {"up": True}), ("question", {"way": "text", "text": "Hello?"}))], who)
        assert [n["code"] for n in got["refused"]] == ["no_session"] * 3
    assert send(client, as_, [piece(sid, "here", "teacher@haifa")], "teacher@haifa")["refused"][0]["code"] == "no_right"
    broken = [piece(sid, "hand", up="yes"), piece(sid, "question", way="text", text="  "), piece(sid, "question", way="picture", picture="cat"), piece(sid, "here", way="face"), piece(sid, "mark")]
    assert [n["code"] for n in send(client, as_, broken)["refused"]] == ["wrong_input"] * 5
    strange = piece(sid, "here", "student2@haifa")
    assert send(client, as_, [strange], "student2@haifa")["saved"]
    assert send(client, as_, [piece(sid, "here") | {"id": strange["id"]}])["refused"][0]["code"] == "id_taken"
    from school import rights
    monkeypatch.setattr(rights, "STUDENTS_FROM_GRADE", {"IL": 9, "NO": 9})
    assert send(client, as_, [piece(sid, "here")])["refused"][0]["code"] == "no_session", "in a class below that level no student takes part by himself"
    assert not rows("select id from classroom.participant where session_id = %s and person_id <> %s", sid, by_email("student2@haifa.example").id)
