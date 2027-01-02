"""2.6: the second avatar as the teacher's assistant: notes for the human teacher, and it speaks only when he hands over. One of the two speaks at a time."""
from __future__ import annotations

import threading
import time

import pytest

from school import db
from school.modules.classroom import api, assistant

from .test_classroom import ask, do, joined, lesson, practice, running, screen, until  # noqa: F401 - fixtures
from .test_no_answers import answered_on_the_screen
from .test_talking import asks, at, post, service, speaking  # noqa: F401

T = "teacher@haifa"


@pytest.fixture
def three(client, as_, lesson, haifa):  # noqa: F811
    """Three students wrote the same wrong answer, a fourth one another."""
    running(client, as_, lesson)
    steps = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_(T)).json()["steps"]
    i = next(i for i, s in enumerate(steps) if s["event"] == "ask.class")
    with db.pool().connection() as c:
        people = c.execute("select person_id from core.class_student where class_id = (select class_id from core.session where id = %s) limit 4", (lesson["id"],)).fetchall()
        for p, text in zip(people, ("x = 12", "X=12", "x = 12 ", "7"), strict=True):
            c.execute("insert into classroom.answer (school_id, session_id, person_id, step, way, text, right_) values (%s, %s, %s, %s, 'text', %s, false)", (haifa.school_id, lesson["id"], p["person_id"], steps[i]["id"], text))
    return steps, i


def read(client, as_, lesson, who=T):  # noqa: F811
    return client.get(f"/classroom/sessions/{lesson['id']}/assistant", headers=as_(who))


def hand(client, as_, lesson, key, who=T):  # noqa: F811
    return client.post(f"/classroom/sessions/{lesson['id']}/assistant/say", headers=as_(who), json={"key": key})


def over(lesson) -> None:  # noqa: F811
    with db.pool().connection() as c:
        c.execute("update classroom.message set at = at - interval '5 minutes' where session_id = %s", (lesson["id"],))


def test_the_teacher_sees_the_same_mistake_of_three_and_no_name(client, as_, lesson, three):  # noqa: F811
    steps, i = three
    found = read(client, as_, lesson).json()
    assert [(n["kind"], n["n"], n["about"]) for n in found["notes"]] == [("mistake", 3, steps[i]["say"])], "one alone with another answer is no note"
    again = next(s["say"] for s in steps[i + 1:] if s["say"])
    assert again in found["notes"][0]["says"] and "x = 12" in found["notes"][0]["says"] and "wrong" not in found["notes"][0]["says"]
    assert set(found["notes"][0]) == {"key", "kind", "n", "text", "about", "says"} and not found["voice"]
    assert answered_on_the_screen(lesson) == 0, "it never speaks by itself"


def test_it_speaks_when_the_teacher_hands_over_and_never_both(client, as_, lesson, three):  # noqa: F811
    note = read(client, as_, lesson).json()["notes"][0]
    assert hand(client, as_, lesson, note["key"]).json()["speaking"] is True
    with db.pool().connection() as c:
        said = c.execute("select data from classroom.message where session_id = %s and kind = 'answer'", (lesson["id"],)).fetchall()
    assert [(m["data"]["by"], m["data"]["parts"][0]["text"]) for m in said] == [("assistant", note["says"])]
    assert client.get(f"/classroom/sessions/{lesson['id']}", headers=as_(T)).json()["clock"]["wait"] > 0, "the AI teacher is silent and the lesson waits"
    second = hand(client, as_, lesson, note["key"])
    assert second.status_code == 409 and second.json()["code"] == "speaks_now"
    joined(client, as_, lesson)
    q = ask(client, as_, lesson, "student1@haifa", way="text", text="What does three x mean?")
    assert q["state"] == "waiting" and answered_on_the_screen(lesson) == 1, "a question waits for the teacher meanwhile"
    over(lesson)
    assert hand(client, as_, lesson, note["key"]).status_code == 200
    do(client, as_, lesson, "take_over")
    over(lesson)
    assert hand(client, as_, lesson, note["key"]).json()["code"] == "not_now", "the human teacher has the word"


def test_it_says_the_note_that_was_pressed_also_when_another_one_begins_the_same(client, as_, lesson, haifa):  # noqa: F811
    running(client, as_, lesson)
    step = next(s["id"] for s in client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_(T)).json()["steps"] if s["event"] == "ask.class")
    same = "I took three away from both sides and then I divided both sides by three and so I got for x the number "
    with db.pool().connection() as c:
        people = c.execute("select person_id from core.class_student where class_id = (select class_id from core.session where id = %s) limit 6", (lesson["id"],)).fetchall()
        for p, end in zip(people, ("twelve", "twelve", "twelve", "nine", "nine", "nine"), strict=True):
            c.execute("insert into classroom.answer (school_id, session_id, person_id, step, way, text, right_) values (%s, %s, %s, %s, 'text', %s, false)", (haifa.school_id, lesson["id"], p["person_id"], step, same + end))
    notes = read(client, as_, lesson).json()["notes"]
    assert len({n["key"] for n in notes}) == 2
    for note in notes:
        hand(client, as_, lesson, note["key"])
        with db.pool().connection() as c:
            said = c.execute("select data from classroom.message where session_id = %s and kind = 'answer' order by n desc limit 1", (lesson["id"],)).fetchone()
        assert said["data"]["parts"][0]["text"] == note["says"]
        over(lesson)


def test_an_open_question_but_never_one_that_is_not_for_the_class(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    do(client, as_, lesson, "approval_on")
    ask(client, as_, lesson, "student1@haifa", way="text", text="I want to die.")
    ask(client, as_, lesson, "student1@haifa", way="text", text="Why do we divide both sides?")
    found = read(client, as_, lesson).json()["notes"]
    assert [(n["kind"], n["text"]) for n in found] == [("question", "Why do we divide both sides?")]


def test_only_the_teacher_of_this_class(client, as_, lesson, three):  # noqa: F811
    key = read(client, as_, lesson).json()["notes"][0]["key"]
    for who, code in (("student1@haifa", 403), ("admin@haifa", 403), ("teacher2@haifa", 404), ("teacher@bergen", 404)):
        assert read(client, as_, lesson, who).status_code in (403, code), who
        assert hand(client, as_, lesson, key, who).status_code in (403, code), who
    assert hand(client, as_, lesson, "m:none:1").json()["code"] == "no_note"
    with db.pool().connection() as c:
        assert not assistant.speaking(c, lesson["id"])


def test_one_token_for_both_also_in_the_same_moment(client, as_, lesson, monkeypatch):  # noqa: F811
    """The teacher hands over just when the AI teacher has thought and is about to answer: the answer finds that somebody speaks, and waits for the teacher."""
    running(client, as_, lesson)
    joined(client, as_, lesson)
    do(client, as_, lesson, "approval_off")
    has_it, hands = threading.Event(), []

    def hand_over() -> None:
        with db.pool().connection() as c, c.transaction():
            row = c.execute(f"{api.READ} where s.id = %s", (lesson["id"],)).fetchone()
            api.speak(c, row, [{"text": "Some of you wrote the same. Listen to this once more, please.", "audio": ""}], "assistant")
            has_it.set()
            time.sleep(1.5)  # it has the word, and the other one does not see it yet

    def thought(row, parts, *a, **more):
        hands.append(threading.Thread(target=hand_over))
        hands[0].start()
        assert has_it.wait(10)
        return parts

    monkeypatch.setattr(api, "spoken_live", thought)
    got = ask(client, as_, lesson, "student1@haifa", picture="again", way="picture")
    hands[0].join(20)
    assert got["state"] == "waiting", got
    assert answered_on_the_screen(lesson) == 1, "only one of the two speaks"


@pytest.mark.parametrize(("by", "aloud"), [("teacher", True), ("assistant", False)])
def test_a_right_answer_is_not_praised_into_a_sentence_of_the_assistant(speaking, client, as_, by, aloud):  # noqa: F811
    """The student reads on his own device that it is right; the room hears one of the two avatars. A sentence that the teacher has the same avatar say holds no praise up."""
    step = asks(client, as_, speaking)
    with db.pool().connection() as c, c.transaction():
        row = c.execute(f"{api.READ} where s.id = %s", (speaking["id"],)).fetchone()
        api.speak(c, row, [{"text": "Listen to this once more, please.", "audio": ""}], by)
    at(speaking, step["start"] + step["seconds"] + 0.3)
    got = post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], way="choice", text="5").json()
    assert got["right"] is True and got["aloud"] is aloud
