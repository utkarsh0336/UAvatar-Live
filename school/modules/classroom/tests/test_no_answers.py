"""UAvatar has switched the answers of the AI teacher off for a school (the switch "assistant"): every question goes to the human teacher, and the lesson goes on."""
from __future__ import annotations

import pytest

from school import db
from school.modules.classroom import teacher, tongue
from school.people import by_email

from .test_classroom import ask, do, joined, lesson, practice, running, screen, until  # noqa: F401 - fixtures
from .test_offline import piece, send

T, X = "teacher@haifa", "What does three x mean?"


@pytest.fixture(autouse=True)
def nothing_left(haifa):
    yield
    with db.pool().connection() as c:
        c.execute("delete from licences.switch where key = 'assistant'")
        c.execute("delete from safety.may where school_id = %s", (haifa.school_id,))


@pytest.fixture
def switch(client, as_, haifa):
    def put(on: bool, school: str = haifa.school_id):
        answer = client.put(f"/licences/schools/{school}/switches/assistant", headers=as_("platform@uavatar"), json={"on": on})
        assert answer.status_code == 200, answer.text
    return put


def state(client, as_, lesson, who=T) -> dict:  # noqa: F811
    return client.get(f"/classroom/sessions/{lesson['id']}", headers=as_(who)).json()


def listed(client, as_, lesson) -> dict:  # noqa: F811
    return client.get(f"/classroom/sessions/{lesson['id']}/questions", headers=as_(T)).json()[0]


def decide(client, as_, lesson, q, what="yes"):  # noqa: F811
    return client.post(f"/classroom/sessions/{lesson['id']}/questions/{q['id']}", headers=as_(T), json={"what": what})


def answered_on_the_screen(lesson) -> int:  # noqa: F811
    with db.pool().connection() as c:
        return c.execute("select count(*) as n from classroom.message where session_id = %s and kind = 'answer'", (lesson["id"],)).fetchone()["n"]


def test_switched_off_in_the_middle_of_a_lesson_every_question_goes_to_the_human_teacher(client, as_, lesson, switch, monkeypatch):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    assert ask(client, as_, lesson, T, way="text", text=X)["state"] == "answered" and state(client, as_, lesson)["answers"] is True
    thought, asks = [], teacher.ask
    monkeypatch.setattr(teacher, "ask", lambda what, *a, **k: thought.append(what) or asks(what, *a, **k))
    switch(False)
    before = answered_on_the_screen(lesson)
    for who, question in ((T, {"way": "text", "text": X}), ("student1@haifa", {"way": "text", "text": X}), ("student1@haifa", {"way": "text", "text": "Who painted the Mona Lisa?"}),
                          ("student1@haifa", {"way": "picture", "picture": "example"}), ("student1@haifa", {"way": "picture", "picture": "again"}), (T, {"way": "text", "text": "Please say that again."})):
        q = ask(client, as_, lesson, who, **question)
        assert (q["state"], q["note"], q["proposal"]) == ("waiting", "no_answers", []), (who, question)
    assert answered_on_the_screen(lesson) == before and thought == [], "nothing is said, and nothing is thought out either"
    help = ask(client, as_, lesson, way="picture", picture="help")
    assert help["note"] == "help", "what always went to the teacher is told as before"
    now = state(client, as_, lesson)
    assert now["state"] == "running" and now["clock"]["playing"] and now["answers"] is False, "the lesson goes on"
    assert state(client, as_, lesson, "student1@haifa")["answers"] is False, "the page of a student can say it before somebody asks"
    assert decide(client, as_, lesson, listed(client, as_, lesson), "done").json()[0]["state"] == "done", "the teacher has answered it"
    switch(True)
    assert ask(client, as_, lesson, T, way="text", text=X)["state"] in ("answered", "waiting") and state(client, as_, lesson)["answers"] is True
    assert listed(client, as_, lesson)["note"] != "no_answers"


def test_switched_off_while_he_thinks_he_does_not_begin_to_speak(client, as_, lesson, switch, monkeypatch):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    thinks = tongue.answer

    def slowly(*a, **k):
        switch(False)
        return thinks(*a, **k)
    monkeypatch.setattr(tongue, "answer", slowly)
    q = ask(client, as_, lesson, way="text", text=X)
    assert (q["state"], q["note"], q["proposal"]) == ("waiting", "no_answers", []) and answered_on_the_screen(lesson) == 0


def test_an_answer_that_waited_for_the_yes_is_not_given_any_more(client, as_, lesson, switch):  # noqa: F811
    running(client, as_, lesson, approval=True)
    joined(client, as_, lesson)
    q = ask(client, as_, lesson, way="text", text=X)
    assert q["note"] == "approval" and q["proposal"]
    switch(False)
    assert listed(client, as_, lesson)["proposal"] == [], "no button that leads to a no"
    no = decide(client, as_, lesson, q)
    assert no.status_code == 409 and no.json()["code"] == "no_answers" and no.json()["say"] and "UAvatar" in no.json()["do"], no.text
    assert answered_on_the_screen(lesson) == 0
    switch(True)
    assert listed(client, as_, lesson)["proposal"], "switched on again, it waits as before"
    assert decide(client, as_, lesson, q).json()[0]["state"] == "answered"


def test_a_question_that_comes_late_brings_no_answer_with_it(client, as_, lesson, switch):  # noqa: F811
    running(client, as_, lesson)
    switch(False)
    assert len(send(client, as_, [piece(lesson["id"], "question", when=-0.03, way="text", text=X)])["saved"]) == 1
    late = listed(client, as_, lesson)
    assert (late["state"], late["note"], late["proposal"]) == ("waiting", "line", [])


def test_a_spoken_question_still_becomes_words_for_the_teacher(client, as_, lesson, switch, monkeypatch):  # noqa: F811
    """The ear only writes down what was said, so that the teacher can read it."""
    running(client, as_, lesson)
    joined(client, as_, lesson)
    switch(False)
    monkeypatch.setattr(teacher.Practice, "hear", lambda self, sound, language, room=False: (X, 0.9, ""))
    voice = client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_("student1@haifa") | {"Content-Type": "application/octet-stream"}, content=b"\x00\x01" * 16000).json()
    assert (voice["state"], voice["note"], voice["text"], voice["proposal"]) == ("waiting", "no_answers", X, [])


def test_another_school_keeps_its_answers(client, as_, lesson, switch):  # noqa: F811
    switch(False, by_email("admin@bergen.example").school_id)
    running(client, as_, lesson)
    assert ask(client, as_, lesson, T, way="text", text=X)["state"] == "answered"
    assert do(client, as_, lesson, "end").status_code == 200
