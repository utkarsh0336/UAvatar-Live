"""The one microphone at the big screen (trainer/live/room.py looks at the sound; here a stand-in of that service says what it found)."""
from __future__ import annotations

import pytest

from school import db
from school.modules.classroom import teacher
from school.modules.classroom.tests.test_classroom import joined, lesson, practice, running, screen, until  # noqa: F401 - fixtures


@pytest.fixture
def ear(monkeypatch):
    """What the ear says next, and how it was asked."""
    class Ear(teacher.Practice):
        said, asked = teacher.Heard("", 0.0), []

        def hear(self, sound, language, room=False):
            self.asked.append((language, room, len(sound)))
            return self.said
    one = Ear()
    monkeypatch.setattr(teacher, "by_kind", lambda kind, trainer_id: one)
    return one


def spoken(client, as_, lesson, who="teacher@haifa"):  # noqa: F811
    answer = client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_(who), content=bytes(32000))
    assert answer.status_code == 201, answer.text
    return answer.json()


@pytest.mark.parametrize("why", ["two", "loud", "quiet"])
def test_two_at_once_are_asked_kindly_and_nothing_waits_for_the_teacher(client, as_, lesson, ear, why):  # noqa: F811
    running(client, as_, lesson)
    ear.said = teacher.Heard("", 0.0, why)
    q = spoken(client, as_, lesson)
    assert (q["state"], q["note"], q["text"], q["proposal"], q["who"]) == ("done", f"room_{why}", "", [], "") and ear.asked == [("en", True, 32000)]
    assert not [x for x in client.get(f"/classroom/sessions/{lesson['id']}/questions", headers=as_("teacher@haifa")).json() if x["state"] == "waiting"]


def test_one_voice_from_the_room_is_answered_without_a_name(client, as_, lesson, ear):  # noqa: F811
    running(client, as_, lesson)
    ear.said = teacher.Heard("Why do we do the same on both sides?", 0.9)
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        q = spoken(client, as_, lesson)
        assert until(board, "answer")["data"]["asked"] == q["text"] == ear.said.text
    assert q["who"] == "" and q["way"] == "voice"


def test_from_the_own_phone_it_is_no_room(client, as_, lesson, ear):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    ear.said = teacher.Heard("Why do we do the same on both sides?", 0.9)
    spoken(client, as_, lesson, "student1@haifa")
    assert ear.asked == [("en", False, 32000)]


def test_the_teacher_sees_how_many_may_not_be_heard_and_no_name(client, as_, lesson):  # noqa: F811
    at, t = f"/classroom/sessions/{lesson['id']}/room", as_("teacher@haifa")
    with db.pool().connection() as c:
        many = c.execute("select count(*) as n from core.class_student x join core.person p on p.id = x.person_id where x.class_id = %s and p.left_on is null", (lesson["class_id"],)).fetchone()["n"]
    got = client.get(at, headers=t).json()
    assert list(got) == ["without"] and 0 <= got["without"] <= many
    assert client.get(at, headers=as_("student1@haifa")).status_code == 403 and client.get(at, headers=as_("teacher@bergen")).status_code == 404
