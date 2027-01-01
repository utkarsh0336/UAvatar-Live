"""Module 10, task 10.3: whether somebody looks at the lesson. More yeses than counting, never in the EU, one word from a device, at most two friendly reminders, and nothing is kept."""
from __future__ import annotations

from uuid import uuid4

import pytest

from school import db
from school.modules.camera import api, attention, offers
from school.modules.camera.tests.test_camera import ADMIN, OFFICE, T, count, group, lesson, licensed, nothing_left, said, seen, start, state, switch  # noqa: F401 - fixtures
from school.people import by_email

S = "student1@haifa"


@pytest.fixture
def class_teacher(monkeypatch):
    """The AI teacher of module 2 as far as this module sees him: what he was asked to say, whether he explains, and whose name he may say."""
    class He:
        said: list = []
        explains, name, answers = True, True, True
    he, asked = He(), attention.ask
    he.said = []

    def ask(what, c, *a, stand_in=None, **k):
        if what == "classroom.remind":
            he.said.append((a[1], a[2]))
            return he.answers
        return {"classroom.explains": he.explains, "classroom.may_name": he.name}[what] if what in ("classroom.explains", "classroom.may_name") else asked(what, c, *a, stand_in=stand_in, **k)
    monkeypatch.setattr(attention, "ask", ask)
    monkeypatch.setattr(attention, "there", lambda what: True)
    return he


@pytest.fixture
def allowed(client, as_, licensed, group, lesson) -> str:  # noqa: F811
    assert allow(client, as_, group).status_code == 204
    return lesson


def allow(client, as_, group, on=True, why="Short maths lessons with the AI teacher", who=OFFICE):  # noqa: F811
    return client.put(f"/camera/classes/{group}/attention", headers=as_(who), json={"on": on, "why": why})


def how(client, as_, lesson, who=S) -> dict:  # noqa: F811
    answer = client.get(f"/camera/attention/{lesson}", headers=as_(who))
    assert answer.status_code == 200, answer.text
    return answer.json()


def say(client, as_, lesson, word="lesson", who=S, **more):  # noqa: F811
    return client.post(f"/camera/attention/{lesson}", headers=as_(who), json={"word": word, **more})


def hears(lesson, at, word, who="student1"):  # noqa: F811
    """What the service does when this word comes at this second."""
    me = by_email(f"{who}@haifa.example")
    with db.school(me) as c:
        attention.hear(c, me, lesson, word, now=at)


def away(lesson, a, b, who="student1", word="away"):  # noqa: F811
    for at in range(a, b + 1, 5):
        hears(lesson, at, word, who)


# --- who must say yes -----------------------------------------------------------------------------------------------------------------------------------------------

def test_every_yes_is_needed_and_one_that_is_taken_back_ends_it(client, as_, group, lesson, request, monkeypatch):  # noqa: F811
    assert how(client, as_, lesson) == {"live": True, "camera": False, "room": False, "own": False, "student": True, "may": False, "why": "camera_uavatar_off", "front": None, "notes": []}
    assert said(say(client, as_, lesson)) == (409, "camera_uavatar_off") and said(allow(client, as_, group)) == (409, "camera_uavatar_off")
    request.getfixturevalue("licensed")
    assert said(say(client, as_, lesson)) == (409, "camera_attention_off")
    assert switch(client, as_, group).status_code == 200
    assert said(say(client, as_, lesson)) == (409, "camera_attention_off"), "the yes to counting is no yes to this"
    for no in ("", "ab"):
        assert said(allow(client, as_, group, why=no)) == (422, "camera_why")
    assert allow(client, as_, group).status_code == 204
    me, asked = by_email("student1@haifa.example").id, attention.ask
    monkeypatch.setattr(attention, "ask", lambda what, *a, **k: not (str(a[1]) == str(me) and a[2] == "attention") if what == "people.agreed" else asked(what, *a, **k))
    assert said(say(client, as_, lesson)) == (409, "camera_attention_no_yes") and how(client, as_, lesson)["why"] == "camera_attention_no_yes"
    assert say(client, as_, lesson, who="student2@haifa").status_code == 204, "the no of one student is not the no of another"
    monkeypatch.setattr(attention, "ask", asked)
    assert how(client, as_, lesson)["may"] and say(client, as_, lesson).status_code == 204 and how(client, as_, lesson)["own"]
    assert allow(client, as_, group, on=False, why="").status_code == 204
    assert said(say(client, as_, lesson)) == (409, "camera_attention_off") and not how(client, as_, lesson)["own"]
    assert me not in attention.NOW[lesson].people, "and what it said is forgotten"
    log = [(e["what"], e["who"], e["why"]) for e in client.get("/camera/log", headers=as_(OFFICE)).json()]
    assert log[0] == ("attention_off", "Ruth Halevi", "") and ("attention_on", "Ruth Halevi", "Short maths lessons with the AI teacher") in log


def test_on_a_server_nobody_is_assumed_to_have_said_yes(client, as_, allowed, monkeypatch):
    monkeypatch.setattr(attention, "there", lambda what: False)
    monkeypatch.setattr(attention, "practice", lambda: False)
    assert said(say(client, as_, allowed)) == (409, "camera_attention_no_yes")


def test_a_school_in_the_eu_or_the_eea_cannot_have_it(client, as_, allowed, monkeypatch):
    assert state(client, as_)["attention_possible"] and not state(client, as_, "admin@bergen")["attention_possible"]
    there = state(client, as_, "admin@bergen")["classes"][0]["id"]
    assert said(allow(client, as_, there, who="admin@bergen")) == (409, "camera_eu")
    assert say(client, as_, allowed).status_code == 204
    monkeypatch.setattr(attention, "country", lambda c: "DE")
    assert said(say(client, as_, allowed)) == (409, "camera_eu"), "asked at every word, not only at the switch"
    assert how(client, as_, allowed)["why"] == "camera_eu"
    assert {"DE", "FR", "NO", "IS", "LI"} <= attention.NOT_IN and not {"IL", "IN", "CH", "GB", "US"} & attention.NOT_IN and len(attention.NOT_IN) == 30


def test_only_the_office_allows_and_only_a_student_of_the_class_speaks(client, as_, allowed, group):  # noqa: F811
    for who in (T, S, "parent@haifa", "trustee@haifa", ADMIN):
        assert said(allow(client, as_, group, who=who)) == (403, "no_right"), who
    assert said(allow(client, as_, group, who="admin@bergen")) == (404, "no_class") and said(allow(client, as_, str(uuid4()))) == (404, "no_class")
    for who in (T, OFFICE, "parent@haifa", ADMIN):
        assert said(say(client, as_, allowed, who=who)) == (403, "no_right"), who
    for who in ("student9@haifa", "student1@bergen"):
        assert said(say(client, as_, allowed, who=who)) == (404, "no_session"), who
        assert said(client.get(f"/camera/attention/{allowed}", headers=as_(who))) == (404, "no_session"), who
    for who in ("teacher2@haifa", "teacher@bergen", "admin@bergen"):
        assert said(client.get(f"/camera/attention/{allowed}", headers=as_(who))) == (404, "no_session"), who
    assert client.get("/camera/models/heads", headers=as_(S)).status_code in (200, 404), "a student's device needs the network"
    assert said(client.get("/camera/models/heads", headers=as_("parent@haifa"))) == (403, "no_right")


@pytest.mark.parametrize("more", [{"picture": "data:image/png;base64,iVBORw0KGgo="}, {"mood": "sad"}, {"name": "Noam"}, {"person_id": str(uuid4())}, {"seconds": 40}, {"sure": 0.9}])
def test_nothing_but_one_word_comes_in(client, as_, allowed, more):
    assert said(say(client, as_, allowed, **more)) == (422, "wrong_input") and not attention.NOW


@pytest.mark.parametrize("word", ["sad", "bored", "puzzled", "smiles", "tired", "", 3])
def test_a_feeling_is_no_word(client, as_, allowed, word):
    assert said(say(client, as_, allowed, word)) == (422, "wrong_input") and not attention.NOW


# --- what the AI teacher does -----------------------------------------------------------------------------------------------------------------------------------------

def test_twice_and_then_quiet_and_the_teacher_sees_for_himself(client, as_, allowed, class_teacher):
    away(allowed, 1000, 1025)
    assert not class_teacher.said, "not before half a minute"
    hears(allowed, 1030, "away")
    assert class_teacher.said == [("Let us all look at the lesson together again.", "")], "the first time to everybody"
    away(allowed, 1035, 1205)
    assert len(class_teacher.said) == 1, "not again within three minutes"
    away(allowed, 1210, 1215)
    name = by_email("student1@haifa.example").name
    assert class_teacher.said[1:] == [("Please look at the lesson with us again.", name)], "and the second time with the name, which the AI teacher puts before it"
    assert not attention.NOW[allowed].people[by_email("student1@haifa.example").id].note
    away(allowed, 1220, 2200)
    assert len(class_teacher.said) == 2, "never a third time"
    seen = attention.NOW[allowed].people[by_email("student1@haifa.example").id]
    assert seen.note
    for at in (2205, 2207):
        hears(allowed, at, "lesson")
    assert seen.note, "one picture does not end it"
    hears(allowed, 2209, "lesson")
    assert not seen.note, "and as soon as it is no longer so, the note is gone"


def test_the_note_is_only_for_a_teacher_of_the_class(client, as_, allowed, class_teacher, monkeypatch):
    now = attention.time.monotonic()
    lesson = attention._lesson(allowed, now)
    lesson.people[by_email("student1@haifa.example").id] = attention.Seen(word="away", since=now - 60, at=now, reminded=2, note=True)
    assert [n["name"] for n in how(client, as_, allowed, T)["notes"]] == [by_email("student1@haifa.example").name]
    for who in (S, "student2@haifa", OFFICE):
        assert how(client, as_, allowed, who)["notes"] == [], who
    monkeypatch.setattr(attention, "SILENT_S", 0)
    assert how(client, as_, allowed, T)["notes"] == [], "a device that is silent says nothing"


def test_without_the_right_to_say_the_name_it_stays_a_sentence_to_everybody(allowed, class_teacher, client, as_):
    class_teacher.name = False
    away(allowed, 1000, 1400)
    assert class_teacher.said == [("Let us all look at the lesson together again.", "")] * 2


@pytest.mark.parametrize("word", ["down", "unknown", "lesson"])
def test_who_writes_is_never_away(allowed, class_teacher, word, client, as_):
    away(allowed, 1000, 1400, word=word)
    assert not class_teacher.said


@pytest.mark.parametrize("word", ["gone", "phone"])
def test_gone_or_with_a_phone_counts(allowed, class_teacher, word, client, as_):
    away(allowed, 1000, 1030, word=word)
    assert len(class_teacher.said) == 1


def test_only_while_he_explains(allowed, class_teacher, client, as_):
    class_teacher.explains = False
    away(allowed, 1000, 1100)
    class_teacher.explains = True
    away(allowed, 1105, 1125)
    assert not class_teacher.said, "the half minute begins when he explains again"
    away(allowed, 1130, 1135)
    assert len(class_teacher.said) == 1


def test_one_sentence_is_the_first_for_all_who_are_away_and_a_class_hears_at_most_four(allowed, class_teacher, client, as_):
    for at in range(1000, 1031, 5):
        for who in ("student1", "student2"):
            hears(allowed, at, "away", who)
    assert len(class_teacher.said) == 1 and {s.reminded for s in attention.NOW[allowed].people.values()} == {1}
    for who in ("student1", "student2", "student3", "student4"):
        attention.NOW[allowed].people.pop(by_email(f"{who}@haifa.example").id, None)
    for i, who in enumerate(("student1", "student2", "student3", "student4")):
        away(allowed, 2000 + 500 * i, 2035 + 500 * i, who)
    assert len(class_teacher.said) == attention.CLASS
    assert attention.NOW[allowed].people[by_email("student4@haifa.example").id].note, "then the human teacher sees for himself"


def test_a_sentence_that_he_could_not_say_does_not_count(allowed, class_teacher, client, as_):
    class_teacher.answers = False
    away(allowed, 1000, 1030)
    seen = attention.NOW[allowed]
    assert len(class_teacher.said) == 1 and seen.said == 0 and seen.people[by_email("student1@haifa.example").id].reminded == 0
    away(allowed, 1035, 1100)
    assert len(class_teacher.said) == 1, "and it is not tried again every few seconds"


def test_switching_off_and_on_does_not_begin_anew(client, as_, allowed, class_teacher):
    assert say(client, as_, allowed, "away").status_code == 204
    me = attention.NOW[allowed].people[by_email("student1@haifa.example").id]
    me.reminded = 2
    assert say(client, as_, allowed, "stop").status_code == 204 and not how(client, as_, allowed)["own"]
    assert say(client, as_, allowed).status_code == 204 and how(client, as_, allowed)["own"] and attention.NOW[allowed].people[by_email("student1@haifa.example").id].reminded == 2


@pytest.mark.parametrize("language", ["en", "he", "ar"])
def test_what_he_says_is_short_and_names_no_feeling(language):
    for text in (attention.TO_ALL[language], attention.TO_ONE[language]):
        assert 10 < len(text) < 70 and "!" not in text
    assert not any(w in attention.TO_ALL["en"] + attention.TO_ONE["en"] for w in ("attention", "bored", "tired", "sad", "must", "watch"))


# --- the camera of the room ---------------------------------------------------------------------------------------------------------------------------------------------

def test_the_room_gives_one_number_more_and_only_where_it_is_allowed(client, as_, allowed, group, class_teacher, monkeypatch):  # noqa: F811
    switch(client, as_, group)
    begun = start(client, as_, group).json()
    assert begun["front"]
    assert count(client, as_, group, begun["run"], people=10, hands=1, front=7, aside=2).json()["front"]
    now = how(client, as_, allowed, T)
    assert (now["camera"], now["room"], now["front"]) == (True, True, 7)
    for who in (S, OFFICE):
        assert how(client, as_, allowed, who)["front"] is None and how(client, as_, allowed, who)["room"], f"{who} knows that it is counted, not what"
        assert seen(client, as_, allowed, who)["heads"], "the sign on every screen says so too"
    assert allow(client, as_, group, on=False, why="").status_code == 204
    assert not count(client, as_, group, begun["run"], people=10, hands=1, front=7, aside=2).json()["front"]
    assert api.NOW[begun["run"]].front is None, "a page that goes on sending it is not listened to"
    now = how(client, as_, allowed, T)
    assert (now["camera"], now["room"], now["front"]) == (True, False, None)
    assert seen(client, as_, allowed)["on"] and not seen(client, as_, allowed)["heads"]


def test_one_student_without_a_yes_keeps_the_heads_of_the_room_uncounted(client, as_, allowed, group, monkeypatch):  # noqa: F811
    switch(client, as_, group)
    no, asked = by_email("student3@haifa.example").id, attention.ask
    monkeypatch.setattr(attention, "ask", lambda what, *a, **k: not (str(a[1]) == str(no) and a[2] == "attention") if what == "people.agreed" else asked(what, *a, **k))
    begun = start(client, as_, group).json()
    assert not begun["front"] and begun["run"], "counting people and hands goes on as before"


@pytest.mark.parametrize("numbers", [{"front": 3}, {"aside": 3}, {"front": 8, "aside": 3}, {"front": -1, "aside": 0}, {"front": 2.5, "aside": 1}])
def test_only_numbers_that_can_be_true(client, as_, allowed, group, numbers):  # noqa: F811
    switch(client, as_, group)
    run = start(client, as_, group).json()["run"]
    assert said(count(client, as_, group, run, people=10, hands=1, **numbers)) == (422, "wrong_input")


def test_the_room_is_reminded_twice_at_most_and_only_when_it_is_many(allowed, class_teacher, client, as_):
    def room(a, b, people, aside):
        with db.school(by_email("teacher@haifa.example")) as c:
            for at in range(a, b + 1, 5):
                attention.hear_room(c, allowed, people, aside, now=at)
    room(1000, 1200, 20, 9)
    room(1205, 1400, 4, 2)
    assert not class_teacher.said, "fewer than half, or fewer than three"
    room(1405, 1440, 20, 11)
    assert class_teacher.said == [("Let us all look at the lesson together again.", "")]
    room(1445, 3000, 20, 11)
    assert len(class_teacher.said) == 2 and attention.NOW[allowed].room_note
    room(3005, 3005, 20, 2)
    assert not attention.NOW[allowed].room_note


# --- nothing is kept ---------------------------------------------------------------------------------------------------------------------------------------------------------

def test_nothing_of_it_is_written_down(client, as_, allowed, group, class_teacher):  # noqa: F811
    tables = "select format('%I.%I', schemaname, tablename) as t from pg_tables where schemaname not in ('pg_catalog', 'information_schema') order by 1"

    def rows() -> dict[str, int]:
        with db.pool().connection() as c:
            c.execute("set role none")
            return {t["t"]: c.execute(f"select count(*) as n from {t['t']}").fetchone()["n"] for t in c.execute(tables).fetchall()}
    before = rows()
    for word in ("away", "gone", "phone", "down", "lesson", "stop", "away"):
        assert say(client, as_, allowed, word).status_code == 204
    begin = int(attention.time.monotonic()) + 100
    away(allowed, begin, begin + 400)
    assert len(class_teacher.said) == 2
    after = rows()
    assert {t: (before[t], n) for t, n in after.items() if n != before[t]} == {}, "no row in any table, also not in the log"
    with db.school(by_email("admin@haifa.example")) as c:
        assert offers.export_person(c, by_email("student1@haifa.example").id) == {}
        assert offers.export_person(c, by_email("admin@haifa.example").id)["camera_attention_switched"][0]["class"] == "8A"


def test_it_is_forgotten(allowed, class_teacher, client, as_):
    hears(allowed, 1000, "away")
    hears(allowed, 1021, "away", "student2")
    first = attention.NOW[allowed].people[by_email("student1@haifa.example").id]
    assert first.word == "unknown" and not first.since, "a device that is silent for twenty seconds"
    attention._forget(1021 + attention.LONGEST_S + 1)
    assert not attention.NOW, "and a lesson that nobody ended"


def test_when_the_lesson_is_over_the_device_hears_it(client, as_, allowed):
    assert say(client, as_, allowed).status_code == 204
    client.post(f"/classroom/sessions/{allowed}/do", headers=as_(T), json={"what": "end"})
    assert said(say(client, as_, allowed)) == (409, "camera_lesson_over") and not how(client, as_, allowed)["live"]
    assert not attention.NOW, "with the lesson everything is forgotten, also how often somebody was reminded"
