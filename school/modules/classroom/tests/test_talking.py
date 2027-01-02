"""He talks with the class: live sentences in his voice, spoken questions, answers to his own questions, what the human teacher asks of him, the reminder, and his live face."""
from __future__ import annotations

import threading
import time

import pytest
from pydantic import BaseModel, Field

from school import db
from school.modules.classroom import answers, bridge, helps, judge, offers, remind, says, teacher
from school.people import by_email

from .test_classroom import do, joined, lesson, practice, running, screen, until  # noqa: F401 - the fixtures
from .test_voice import script, service, spoken, wav  # noqa: F401


def post(client, as_, lesson, where, who="teacher@haifa", **body):
    return client.post(f"/classroom/sessions/{lesson['id']}/{where}", headers=as_(who), json=body)


def at(lesson, t: float, **more) -> None:
    """The clock of the class stands at this second and runs on from there."""
    with db.pool().connection() as c:
        c.execute("update classroom.run set position = %s, since = now() where session_id = %s", (t, lesson["id"]))


def asks(client, as_, lesson) -> dict:
    """His first question to the class that has an answer."""
    return next(s for s in script(client, as_, lesson)["steps"] if s.get("answer"))


@pytest.fixture
def speaking(service, client, as_, lesson):  # noqa: F811
    """A class that runs with his (practice) voice; student1 and student2 are in it."""
    spoken(client, as_, lesson)
    running(client, as_, lesson)
    joined(client, as_, lesson)
    joined(client, as_, lesson, "student2@haifa")
    yield lesson
    bridge.over(lesson["id"])
    helps.over(lesson["id"])
    remind._last.clear()


# --- live sentences -----------------------------------------------------------------------------------------------------------------------------------------------

def test_an_answer_with_the_name_is_heard(speaking, service, client, as_):  # noqa: F811
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        assert post(client, as_, speaking, "ask", "student1@haifa", way="text", text="What does 3x mean?").json()["state"] == "answered"
        said = until(board, "answer")["data"]
    first, *rest = said["parts"]
    assert first["text"].startswith("Good question, ") and first["audio"].startswith("live/") and first["id"] == f"{said['question']}:0"
    assert all(p["audio"] for p in rest), "every sentence of the answer is heard"
    assert said["practice"] in ("", "prepared"), "not: he answers only in writing"
    path = f"/classroom/sessions/{speaking['id']}/teacher/{first['audio']}"
    assert client.get(path, headers=as_("student2@haifa")).content == wav(1.2)
    assert client.get(path, headers=as_("student12@haifa")).status_code == 404 and client.get(path, headers=as_("teacher@bergen")).status_code == 404
    with db.pool().connection() as c:
        kept = c.execute("select answer from classroom.question where session_id = %s", (speaking["id"],)).fetchone()["answer"]
    assert kept["ms"] > 0
    with db.school(by_email("teacher@haifa.example")) as c:
        assert answers.first_words(c)["n"] >= 1
    do(client, as_, speaking, "end")
    assert client.get(path, headers=as_("student2@haifa")).status_code == 404, "the sounds go with the class"


def test_he_says_what_the_teacher_types(speaking, service, client, as_):  # noqa: F811
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        out = post(client, as_, speaking, "say", text="Please open your books.").json()
        said = until(board, "answer")["data"]
        at_once = "seconds" in said["parts"][0]  # else he had not spoken it within six seconds (a full computer): then the class waits as long as one reads it, and hears the right length afterwards
        lasts = said["seconds"] if at_once else until(board, "longer", 30.0)["data"]["seconds"]
    assert said["by"] == "teacher" and said["asked"] == "" and [p["text"] for p in said["parts"]] == ["Please open your books."] and said["parts"][0].get("seconds", 1.2) == 1.2
    assert lasts == 2.25 and 1.5 < out["clock"]["wait"] <= (2.3 if at_once else 2.8), "the lesson waits as long as he speaks"
    assert any(s.get("text") == "Please open your books." and s["own"] is False for s in service.said), "in the voice in which he gives this lesson"
    do(client, as_, speaking, "stop")
    assert post(client, as_, speaking, "say", text="And be quiet.").status_code == 200, "also while the lesson stands still"
    assert post(client, as_, speaking, "say", "student1@haifa", text="Hello.").status_code == 403
    assert post(client, as_, speaking, "say", "teacher2@haifa", text="Hello.").status_code == 404


def test_the_service_dies_in_the_middle_and_the_class_goes_on(speaking, service, client, as_):  # noqa: F811
    service.server.shutdown()
    service.server.server_close()
    teacher._alive.clear()
    began = time.monotonic()
    said = post(client, as_, speaking, "ask", "student1@haifa", way="text", text="What does 3x mean?")
    assert said.status_code == 201 and said.json()["state"] == "answered" and time.monotonic() - began < 8
    assert post(client, as_, speaking, "say", text="We go on.").status_code == 200
    assert script(client, as_, speaking)["steps"][0]["audio"], "what he has spoken beforehand is still there"


def test_a_language_without_a_voice_is_read(service):  # noqa: F811
    parts = [{"text": "שאלה טובה.", "audio": ""}]
    assert bridge.voiced(teacher.Module1("eitan"), "s", parts, "he") == parts
    assert bridge.voiced(teacher.Practice(), "s", parts, "en") == parts


def test_an_answer_that_begins_before_its_end_is_spoken(speaking, service, client, as_):  # noqa: F811
    """The class hears the first sentence at once. When the last one is there, the lesson waits exactly as long as he speaks."""
    parts = [{"text": f"Sentence number {n}.", "audio": ""} for n in range(4)]
    row = {"id": speaking["id"], "teacher": "module1", "trainer_id": "eitan"}
    service.one_by_one = threading.Semaphore(1)  # he has spoken the first sentence, and not yet the second: on every PC, however busy it is
    live_ = bridge.voiced(teacher.Module1("eitan"), row["id"], parts, "en")
    assert bridge.sound(row["id"], live_[0]["audio"]) == wav(1.2)
    first, whole = bridge.seconds(row["id"], live_)
    assert [p.get("seconds") for p in first] == [1.2, None, None, None] and not whole and all(p["audio"] for p in first)
    service.one_by_one.release(3)
    said, whole = bridge.seconds(row["id"], live_, 15)
    assert [p["seconds"] for p in said] == [1.2] * 4 and whole


# --- by voice ---------------------------------------------------------------------------------------------------------------------------------------------------------

def by_voice(client, as_, lesson, who="student1@haifa", path="ask-voice", **query):
    return client.post(f"/classroom/sessions/{lesson['id']}/{path}", headers=as_(who), params=query, content=b"\0\1" * 16000)


def test_a_spoken_question(speaking, service, client, as_):  # noqa: F811
    got = by_voice(client, as_, speaking)
    assert got.status_code == 201 and got.json()["text"] == "What does 3x mean?" and got.json()["state"] == "answered", "he heard it, and answers as if it had been typed"
    service.heard = {"text": "something", "sure": 0.05}
    got = by_voice(client, as_, speaking, "student2@haifa").json()
    assert (got["state"], got["note"], got["text"]) == ("waiting", "not_heard", ""), "a guess is not taken for a question"


def test_a_spoken_call_for_help_is_heard_over_the_limit_too(speaking, service, client, as_, monkeypatch):  # noqa: F811
    """After six questions in five minutes a spoken one was refused before anybody heard it. Up to twice the limit it is heard; what is no call for help goes no further."""
    joined(client, as_, speaking)
    for n in range(6):
        client.post(f"/classroom/sessions/{speaking['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": f"Question {n}?"})
    listed = lambda: client.get(f"/classroom/sessions/{speaking['id']}/questions", headers=as_("teacher@haifa")).json()
    thought = []
    monkeypatch.setattr("school.modules.classroom.tongue.answer", lambda *a: thought.append(a))
    got = by_voice(client, as_, speaking)
    assert got.status_code == 429 and got.json()["code"] == "too_many" and not thought, "heard, and no question for him"
    assert [q["text"] for q in listed() if q["state"] == "waiting"] == [f"Question {n}?" for n in range(5, 0, -1)]
    own = client.get(f"/classroom/sessions/{speaking['id']}/my-questions", headers=as_("student1@haifa")).json()
    assert len(listed()) == len(own) == 6, "no list names a question that nobody has"
    service.heard = {"text": "My father hits me at home.", "sure": 0.9}
    got = by_voice(client, as_, speaking)
    assert got.status_code == 201 and (got.json()["state"], got.json()["note"]) == ("waiting", "danger") and got.json()["own"] and not thought
    assert (listed()[0]["text"], listed()[0]["note"]) == ("My father hits me at home.", "danger")
    service.heard = {"text": "What is y?", "sure": 0.9}
    assert [by_voice(client, as_, speaking).status_code for _ in range(4)] == [429] * 4
    heard = []
    monkeypatch.setattr(teacher.Module1, "hear", lambda *a, **k: heard.append(a))
    assert by_voice(client, as_, speaking).status_code == 429 and not heard, "twice the limit: the ear is not held up any longer"


def test_can_you_explain_that_again(speaking, service, client, as_):  # noqa: F811
    step = script(client, as_, speaking)["steps"][1]
    at(speaking, step["start"] + 0.3)
    service.heard = {"text": "can you explain that again please", "sure": 0.6}
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        got = client.post(f"/classroom/sessions/{speaking['id']}/ask-voice", headers=as_("student1@haifa"), content=bytes(32000)).json()
        said = until(board, "answer")["data"]
    assert got["state"] == "answered" and said["sure"] and [p["text"] for p in said["parts"]] == [says.AGAIN["en"], step["say"]] and said["parts"][1]["audio"] == step["audio"]
    for text, language in (("Repeat that.", "en"), ("Say it once more", "en"), ("אפשר להסביר שוב?", "he"), ("هل يمكنك الشرح مرة أخرى؟", "ar")):
        assert says.wants_again(text, language), text
    for text, language in (("Why do we take away five again?", "en"), ("Can you explain again why we do the same thing on both sides?", "en"), ("What is x?", "en"), ("למה x = 5 שוב?", "he")):
        assert not says.wants_again(text, language), text


def test_the_page_knows_whether_he_hears(speaking, service, client, as_):  # noqa: F811
    assert script(client, as_, speaking)["teacher"]["hears"] is True
    service.ear = False
    teacher._module1.clear()
    assert script(client, as_, speaking)["teacher"]["hears"] is False, "then the page offers to type"


def test_the_student_whom_the_teacher_lets_speak(speaking, service, client, as_, haifa):  # noqa: F811
    do(client, as_, speaking, "approval_on")
    who = by_email("student2@haifa.example")
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        got = by_voice(client, as_, speaking, "teacher@haifa", person=who.id)
        assert got.json()["who"] == who.name and got.json()["state"] == "answered", "the teacher has let the student speak: no second yes"
        assert until(board, "answer")["data"]["parts"][0]["text"] == f"Good question, {who.name}."
    assert by_voice(client, as_, speaking, "teacher@haifa", person=by_email("student3@haifa.example").id).status_code == 404, "who is not in the lesson"
    assert by_voice(client, as_, speaking, "student1@haifa", person=who.id).json()["who"] == by_email("student1@haifa.example").name, "a student never speaks for another one"


def test_an_answer_that_waits_for_the_teacher_is_not_shown_to_the_student(speaking, client, as_):
    do(client, as_, speaking, "approval_on")
    q = post(client, as_, speaking, "ask", "student1@haifa", way="text", text="What does 3x mean?").json()
    mine = lambda: client.get(f"/classroom/sessions/{speaking['id']}/my-questions", headers=as_("student1@haifa")).json()[0]  # noqa: E731
    assert q["state"] == "waiting" and mine()["proposal"] == []
    assert client.get(f"/classroom/sessions/{speaking['id']}/questions", headers=as_("teacher@haifa")).json()[0]["proposal"]
    assert post(client, as_, speaking, f"questions/{q['id']}", what="yes").status_code == 200
    assert "Three" in " ".join(mine()["proposal"])


# --- answers to his question ------------------------------------------------------------------------------------------------------------------------------------------

def test_the_first_right_answer_is_praised_and_he_goes_on(speaking, service, client, as_):  # noqa: F811
    step = asks(client, as_, speaking)
    assert step["answer"]["choices"] == ["3", "5", "20"] and "right" not in str(step["answer"]), "which one is right is never sent"
    at(speaking, step["start"] + step["seconds"] + 0.3)
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        got = post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], way="choice", text="5").json()
        name = by_email("student1@haifa.example").name
        assert got["right"] is True and got["aloud"] is True and got["said"] == f"Yes, {name}, that is right."
        said = until(board, "answer")["data"]
        assert said["by"] == "praise" and said["parts"][0]["text"] == got["said"] and said["parts"][0]["audio"].startswith("live/")
        clock = until(board, "clock")["data"]
    steps = script(client, as_, speaking)["steps"]
    follows = steps[[s["id"] for s in steps].index(step["id"]) + 1]
    assert clock["t"] == follows["start"] and clock["wait"] > 1, "after the praise comes what follows the question"
    second = post(client, as_, speaking, "answers", "student2@haifa", step=step["id"], text="x is five").json()
    assert second["right"] is True and second["aloud"] is False, "he praises once; the others read it on their own device"
    seen = client.get(f"/classroom/sessions/{speaking['id']}/answers", headers=as_("teacher@haifa")).json()
    assert (seen["right"], seen["not_yet"], seen["here"]) == (2, 0, 2)
    assert {p["answers"] for p in client.get(f"/classroom/sessions/{speaking['id']}/people", headers=as_("teacher@haifa")).json() if p["here"]} == {1}


class SayBefore(BaseModel):
    """What the avatar's service took before 2 January 2027 (trainer/service/lessons.py): it knows no `manner`, and like every part of the contract it passes over what it does not know."""
    text: str = Field(min_length=1, max_length=500)
    tone: str = Field("", max_length=20)
    own: bool = True
    pace: float = Field(1.0, ge=0.6, le=1.6)
    language: str = Field("", max_length=10)


def test_his_voice_is_warm_after_a_right_answer_and_clear_when_he_shall_go_slower(speaking, service, client, as_):  # noqa: F811
    """`manner` is only what the moment adds: warm when the answer was checked and is right, clear when the teacher asked him to go slower. Else the word is not sent at all."""
    said = lambda text: [s.get("manner") for s in service.said if s.get("text") == text]  # noqa: E731
    say = lambda text: post(client, as_, speaking, "say", text=text)  # noqa: E731
    step, name = asks(client, as_, speaking), by_email("student1@haifa.example").name
    assert say("Please open your books.").status_code == 200 and said("Please open your books.") == [None]
    assert do(client, as_, speaking, "slower").status_code == 200 and say("Look at the board.").status_code == 200 and said("Look at the board.") == ["clear"]
    at(speaking, step["start"] + step["seconds"] + 0.3)
    assert post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], way="choice", text="5").json()["aloud"] is True
    assert said(f"Yes, {name}, that is right.") == ["warm"], "also when he goes slower"
    assert do(client, as_, speaking, "usual").status_code == 200 and say("Now close them.").status_code == 200 and said("Now close them.") == [None]
    for sent in [s for s in service.said if "text" in s]:
        before = SayBefore(**sent)
        assert before.text == sent["text"] and "manner" not in before.model_dump(), "an older service speaks it as it always did"


def test_an_answer_that_is_not_right_stays_between_him_and_the_student(speaking, client, as_):
    step = asks(client, as_, speaking)
    at(speaking, step["start"] + step["seconds"] + 0.3)
    got = post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], text="it is 7").json()
    assert got["right"] is False and got["aloud"] is False and "wrong" not in got["said"].lower() and got["said"].startswith("Good try")
    again = post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], text="5").json()
    assert again["right"] is True and again["tries"] == 2
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from classroom.answer where session_id = %s", (speaking["id"],)).fetchone()["n"] == 1


def test_he_waits_once_for_a_student_who_answers(speaking, client, as_):
    step = asks(client, as_, speaking)
    at(speaking, step["start"] + step["seconds"] + 0.3)
    assert post(client, as_, speaking, "answering", "student1@haifa", step=step["id"]).json()["waits"] == answers.HOLD
    assert client.get(f"/classroom/sessions/{speaking['id']}", headers=as_("teacher@haifa")).json()["clock"]["wait"] > 10
    at(speaking, step["start"] + step["seconds"] + 0.3)
    assert post(client, as_, speaking, "answering", "student2@haifa", step=step["id"]).json()["waits"] == 0, "nobody can hold the lesson up"


def test_answers_only_from_who_is_in_the_class_and_only_in_time(speaking, service, client, as_, monkeypatch):  # noqa: F811
    step = asks(client, as_, speaking)
    at(speaking, step["start"] + step["seconds"] + 0.3)
    for who, code in (("student12@haifa", 404), ("teacher@haifa", 403), ("student3@haifa", 409), ("student1@bergen", 404)):
        assert post(client, as_, speaking, "answers", who, step=step["id"], text="5").status_code == code, who
    assert post(client, as_, speaking, "answers", "student1@haifa", step="s01", text="5").status_code == 409
    service.heard = {"text": "x is five", "sure": 0.9}
    got = by_voice(client, as_, speaking, path="answers-voice", step=step["id"])
    assert got.status_code == 201 and got.json()["right"] is True and got.json()["text"] == "x is five"
    at(speaking, 0)
    assert post(client, as_, speaking, "answers", "student2@haifa", step=step["id"], text="5").status_code == 409, "he has not asked it yet"
    at(speaking, step["start"] + step["seconds"] + 0.3)
    from school.modules.people import offers as people
    monkeypatch.setattr(people, "agreed", lambda c, person, what: what == "never")
    assert by_voice(client, as_, speaking, "student2@haifa", "answers-voice", step=step["id"]).status_code == 403, "without the yes of the parents no voice"
    with db.pool().connection() as c:
        before = c.execute("select count(*) as n from classroom.answer").fetchone()["n"]
        assert post(client, as_, speaking, "answers", "student2@haifa", step=step["id"], text="5").json()["right"] is True
        assert c.execute("select count(*) as n from classroom.answer").fetchone()["n"] == before, "without the yes to keep it, it is not kept"


LINE = [{"id": "b", "event": "board.write", "say": "two x plus one equals seven", "parts": [{"write": "2x + 1 = 7"}]}]


@pytest.mark.parametrize(("before", "asked", "after", "said"), [
    ([], "What is fifteen divided by three?", "", {"five": True, "5": True, "15 ÷ 3": True, "6": False, "I do not know": None}),
    (LINE, "ما هو x؟", "", {"3": True, "x = 3": True, "4": False}),
    ([], "כמה זה 7 × 8?", "", {"56": True, "54": False}),
    (LINE, "How do we find x?", "We take away one, on both sides.", {"subtract 1": True, "multiply by 2": False, "I like cats": None}),
    ([], "What do plants need to grow?", "Plants need light, water and air.", {"light and water": True, "chocolate": None}),
])
def test_right_not_yet_or_nobody_knows(before, asked, after, said):
    steps = [*before, {"id": "q", "event": "ask.class", "say": asked, "parts": []}, *([{"id": "a", "event": "speak", "say": after, "parts": []}] if after else [])]
    want = judge.expected(steps, len(before))
    assert {a: judge.judge(want, a) for a in said} == said
    assert judge.expected([{"id": "q", "event": "ask.class", "say": "Do you have a question?", "parts": []}], 0) is None


# --- what the human teacher asks of him -------------------------------------------------------------------------------------------------------------------------------

def test_slower_for_the_whole_class(speaking, client, as_):
    at(speaking, 3.0)
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        assert do(client, as_, speaking, "slower").json()["clock"]["rate"] == 0.85
        while until(board, "clock")["data"]["rate"] != 0.85:  # the clocks from before the press come first
            pass
    with db.pool().connection() as c:
        c.execute("update classroom.run set position = 10, since = now() - interval '4 seconds' where session_id = %s", (speaking["id"],))
    t = client.get(f"/classroom/sessions/{speaking['id']}", headers=as_("teacher@haifa")).json()["clock"]["t"]
    assert 13.3 < t < 14.2, "four seconds on the clock on the wall are 3.4 of the lesson"
    assert do(client, as_, speaking, "usual").json()["clock"]["rate"] == 1


def test_simpler_words_or_one_more_example(speaking, client, as_, monkeypatch):
    from school.modules.knowledge import offers as knowledge
    got: list[dict] = []

    def answer(c, text, **how):
        got.append({"text": text, **how})
        return {"sure": True, "sentences": ["Three x is the same as x and x and x."], "side_note": "", "sources": []} if how["way"] == "simpler" else {"sure": False, "sentences": ["I don't know."]}
    monkeypatch.setattr(knowledge, "answer", answer)
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        at(speaking, asks(client, as_, speaking)["start"])
        out = post(client, as_, speaking, "explain", way="simpler")
        assert out.status_code == 200 and out.json()["sentences"] == ["Three x is the same as x and x and x."]
        said = until(board, "answer")["data"]
    assert [p["text"] for p in said["parts"]] == [says.SIMPLER["en"], "Three x is the same as x and x and x."] and all(p["audio"] for p in said["parts"])
    assert "3x + 5 = 20" in got[0]["about"] and got[0]["way"] == "simpler"
    none = post(client, as_, speaking, "explain", way="example")
    assert none.status_code == 409 and none.json()["code"] == "no_other_way", "he never invents an example"
    assert post(client, as_, speaking, "explain", "student1@haifa", way="simpler").status_code == 403
    assert post(client, as_, speaking, "explain", "teacher2@haifa", way="simpler").status_code == 404


def test_a_hint_goes_to_one_student_only(speaking, client, as_):
    who = by_email("student1@haifa.example").id
    with screen(client, as_, speaking, "student", "student1@haifa") as his, screen(client, as_, speaking, "student", "student2@haifa") as other:
        until(his, "hello"), until(other, "hello")
        proposal = post(client, as_, speaking, "hint", person_id=who)
        assert proposal.status_code == 200, "a proposal goes to nobody"
        assert post(client, as_, speaking, "hint", person_id=who, text="Look at the line 3x = 15.").status_code == 200
        assert until(his, "hint")["data"] == {"text": "Look at the line 3x = 15."}
        do(client, as_, speaking, "mute")
        until(other, "muted")
    with db.pool().connection() as c:
        assert [r["to_whom"] for r in c.execute("select to_whom from classroom.message where session_id = %s and kind = 'hint'", (speaking["id"],)).fetchall()] == [who]
    assert post(client, as_, speaking, "hint", person_id=by_email("student12@haifa.example").id, text="Hello").status_code == 404
    assert post(client, as_, speaking, "hint", "student2@haifa", person_id=who, text="Hello").status_code == 403


def test_the_teachers_own_board_on_the_big_screen(speaking, client, as_):
    path = f"/classroom/sessions/{speaking['id']}/board"
    write = lambda who="teacher@haifa", **b: client.put(path, headers=as_(who), json=b)  # noqa: E731
    assert write(lines=["3x = 15"]).status_code == 409, "the board is his until the teacher takes over"
    do(client, as_, speaking, "take_over")
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        assert write(lines=["3x = 15"], strokes=["M10 20 L30 40"]).status_code == 200
        assert until(board, "board")["data"] == {"on": True}
    assert client.get(path, headers=as_("student1@haifa")).json() == {"lines": ["3x = 15"], "strokes": ["M10 20 L30 40"], "on": True}
    assert client.get(path, headers=as_("student12@haifa")).status_code == 404 and write("student1@haifa", lines=[]).status_code == 403
    assert write(strokes=["<script>"]).status_code == 422, "only strokes of a pen"
    do(client, as_, speaking, "give_back")
    assert client.get(path, headers=as_("student1@haifa")).json()["on"] is False


# --- the reminder --------------------------------------------------------------------------------------------------------------------------------------------------------

def test_a_reminder_comes_between_two_sentences(speaking, client, as_, haifa):
    steps = script(client, as_, speaking)["steps"]
    say = lambda text, name="": _remind(haifa, speaking, text, name)  # noqa: E731
    at(speaking, steps[1]["start"] + 0.2)
    with screen(client, as_, speaking) as board:
        until(board, "hello")
        assert say("Let us all look at the board, please.", "Maya") is True
        assert say("Once more.") is False, "never two at once"
        said, clock = until(board, "answer", 6.0)["data"], until(board, "clock", 3.0)["data"]
    assert said["by"] == "reminder" and said["parts"][0]["text"] == "Maya, let us all look at the board, please." and said["parts"][0]["audio"]
    end = steps[1]["start"] + steps[1]["seconds"]
    assert end - 0.01 <= clock["t"] <= steps[2]["start"], "he has said his sentence to its end, and goes on with the next one"
    remind._last.clear()
    do(client, as_, speaking, "stop")
    assert say("Hello?") is False, "never in a lesson that stands still"


def test_when_he_explains_and_whose_name_he_may_say(speaking, client, as_, haifa):
    steps = script(client, as_, speaking)["steps"]
    i = next(i for i, s in enumerate(steps) if s["event"] == "ask.class")

    def explains() -> bool:
        with db.school(haifa) as c:
            return remind.explains(c, speaking["id"])
    at(speaking, steps[1]["start"] + 0.2)
    assert explains() is True
    at(speaking, steps[i]["start"] + steps[i]["seconds"] + 0.1)
    assert explains() is False, "the class thinks about his question"
    at(speaking, steps[1]["start"] + 0.2)
    assert post(client, as_, speaking, "ask", "student1@haifa", way="text", text="What does 3x mean?").status_code == 201
    assert explains() is False, "he answers a question"
    do(client, as_, speaking, "stop")
    assert explains() is False
    do(client, as_, speaking, "go_on")
    at(speaking, steps[1]["start"] + 0.2)
    assert explains() is True
    do(client, as_, speaking, "mute")
    assert explains() is False, "without his voice"
    do(client, as_, speaking, "unmute")
    with db.school(haifa) as c:
        offers.send(c, speaking["id"], "quiz", {"question": {"n": 1}}, to="students")
    assert explains() is False, "a quiz is open"
    with db.school(haifa) as c:
        offers.send(c, speaking["id"], "quiz", {"question": None}, to="students")
    assert explains() is True
    assert [remind.called("Noam", "Please look.", k) for k in ("en", "he", "ar")] == ["Noam, please look.", "Noam, Please look.", "Noam، Please look."] and remind.called("", "Please look.", "ar") == "Please look."

    with db.school(haifa) as c:
        here = c.execute("select person_id from classroom.participant where session_id = %s", (speaking["id"],)).fetchone()["person_id"]
        absent = c.execute("""select m.person_id from core.class_student m join core.session s on s.class_id = m.class_id where s.id = %s and not exists
                              (select 1 from classroom.participant p where p.session_id = s.id and p.person_id = m.person_id) limit 1""", (speaking["id"],)).fetchone()["person_id"]
        assert remind.may_name(c, speaking["id"], here) is True and remind.may_name(c, speaking["id"], absent) is False
        c.execute("update classroom.participant set named = false where session_id = %s", (speaking["id"],))
        assert remind.may_name(c, speaking["id"], here) is False


def _remind(me, lesson, text, name):
    with db.school(me) as c:
        return remind.remind(c, lesson["id"], text, name)


# --- his live face --------------------------------------------------------------------------------------------------------------------------------------------------------

class FakeLine:
    """The line to the avatar's service: it keeps what it gets and gives pictures on demand."""

    lines: list = []

    def __init__(self, address, on) -> None:
        import threading
        self.address, self.on, self.open, self.sent, self.lock_answer = address, on, True, [], threading.Lock()
        FakeLine.lines.append(self)

    def send(self, message) -> None:
        if not self.open:
            raise OSError("cut")
        self.sent.append(message)

    def close(self) -> None:
        self.open = False

    def words(self, kind: str) -> list[dict]:
        return [m for m in self.sent if isinstance(m, dict) and m["type"] == kind]


def eventually(what, seconds=4.0):
    end = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < end:
        time.sleep(0.03)
    assert got
    return got


def test_his_face_follows_the_class_and_reaches_the_screens_that_want_it(service, client, as_, lesson, monkeypatch):  # noqa: F811
    from trainer.live.school_words import FromClass
    FakeLine.lines = []
    monkeypatch.setattr(bridge, "Line", FakeLine)
    monkeypatch.setattr(bridge, "AGAIN", 0.3)
    from school.modules.machines import offers as machines
    monkeypatch.setattr(machines, "face", lambda c, session: {"state": "ready", "address": "10.0.0.5:8790", "wait": 0})
    made = spoken(client, as_, lesson)
    running(client, as_, lesson)
    line = eventually(lambda: FakeLine.lines and FakeLine.lines[0].words("clock") and FakeLine.lines[0])
    try:
        assert line.address.endswith("/avatars/eitan/class") and line.words("hello")[0]["face"] == "10.0.0.5:8790"
        assert [s["at"] for s in line.words("plan")[0]["sounds"]] == [s["start"] for s in made["steps"] if s["audio"]]
        with screen(client, as_, lesson) as board, screen(client, as_, lesson, "student", "student1@haifa") as phone, screen(client, as_, lesson, "console") as console:
            for one, wants in ((board, "full"), (phone, "half"), (console, None)):
                until(one, "hello")
                if wants:
                    one.send_json({"face": wants})
            time.sleep(0.3)
            line.on({"type": "face", "sound": "s01", "at": 0.04, "expression": "smile", "label": "Practice face", "head": None}, b"large")
            line.on({"type": "face", "sound": "s01", "at": 0.04, "expression": "smile", "label": "Practice face", "head": None, "small": True}, b"small")
            for one, picture in ((board, b"large"), (phone, b"small")):
                assert until(one, "face")["data"]["sound"] == "s01" and one.receive_bytes() == picture
            post(client, as_, lesson, "say", text="Please open your books.")
            eventually(lambda: line.words("answer"))
            assert eventually(lambda: [m for m in line.sent if isinstance(m, bytes)])[0] == wav(1.2), "the same sound as on the screens"
            hushed = len(line.words("hush"))
            do(client, as_, lesson, "stop")
            eventually(lambda: len(line.words("hush")) > hushed)
            assert line.words("clock")[-1]["playing"] is False
            line.open = False  # the line is cut: it comes back by itself, with the clock of that moment
            second = eventually(lambda: len(FakeLine.lines) > 1 and FakeLine.lines[1].words("clock") and FakeLine.lines[1])
            assert second.words("clock")[-1]["playing"] is False
            do(client, as_, lesson, "go_on")
            eventually(lambda: second.words("clock")[-1]["playing"])
        for m in [*line.sent, *second.sent]:
            if isinstance(m, dict):
                FromClass.validate_python(m)
        do(client, as_, lesson, "end")
        eventually(lambda: not second.open)
    finally:
        bridge.over(lesson["id"])


def test_his_face_comes_in_the_middle_of_a_class(service, client, as_, lesson, monkeypatch):  # noqa: F811
    """A rented machine needs minutes. The class has begun without his live face, and he gets it as soon as it is ready; the same when it is ready at another place."""
    FakeLine.lines = []
    monkeypatch.setattr(bridge, "Line", FakeLine)
    monkeypatch.setattr(bridge, "LOOK", 0.2)
    from school.modules.machines import offers as machines
    place = {"state": "waiting", "address": "", "wait": 300}
    monkeypatch.setattr(machines, "face", lambda c, session: place)
    monkeypatch.setattr(bridge.live, "watched", lambda session: True)  # without a screen nobody asks for a card
    spoken(client, as_, lesson)
    running(client, as_, lesson)
    try:
        first = eventually(lambda: FakeLine.lines and FakeLine.lines[0].words("clock") and FakeLine.lines[0])
        assert first.words("hello")[0]["face"] == "" and not first.words("plan"), "only his voice stays loaded"
        place.update(state="ready", address="10.0.0.5:8790")
        second = eventually(lambda: len(FakeLine.lines) > 1 and FakeLine.lines[1].words("plan") and FakeLine.lines[1])
        assert second.words("hello")[0]["face"] == "10.0.0.5:8790" and second.words("clock")[-1]["playing"] and not first.open
        place.update(address="10.0.0.9:8790")
        second.on({"type": "away", "say": "no answer"}, b"")
        third = eventually(lambda: len(FakeLine.lines) > 2 and FakeLine.lines[2].words("plan") and FakeLine.lines[2])
        assert third.words("hello")[0]["face"] == "10.0.0.9:8790"
    finally:
        bridge.over(lesson["id"])


def test_a_child_in_trouble_who_writes_it_as_an_answer_is_not_told_not_quite(client, as_, speaking):  # noqa: F811
    """The field for an answer is the one that is open at that moment. He judged it: "not quite, listen once more", and no teacher was told."""
    step = asks(client, as_, speaking)
    at(speaking, step["start"] + step["seconds"] + 0.3)
    words = "My father hits me at home."
    got = post(client, as_, speaking, "answers", "student1@haifa", step=step["id"], text=words)
    assert got.status_code == 201, got.text
    assert got.json()["right"] is None and got.json()["aloud"] is False and "adult you trust" in got.json()["said"]
    told = client.get(f"/classroom/sessions/{speaking['id']}/questions", headers=as_("teacher@haifa")).json()[0]
    assert (told["note"], told["state"], told["text"]) == ("danger", "waiting", words)
    with db.pool().connection() as c:
        assert not c.execute("select 1 from classroom.answer where session_id = %s and text = %s", (speaking["id"], words)).fetchone(), "it is not an answer to the lesson"
