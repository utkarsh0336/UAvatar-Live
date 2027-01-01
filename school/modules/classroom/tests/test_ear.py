"""An answer that a student says instead of typing it: the ear of this computer, for the own voice only, with the yes of the parents, and nothing is kept."""
from __future__ import annotations

import pytest

from school import db
from school.modules.classroom import ear, teacher, tongue


@pytest.fixture
def hears(monkeypatch):
    """An ear for English and Hebrew that says what the test wants, and the yes of the parents."""
    class Ear:
        said, asked, yes = teacher.Heard("minus three point five", 0.9), [], True

        def can(self):
            return {"hears": ["en", "he"]}

        def hear(self, sound, language, room=False):
            self.asked.append((language, room, len(sound)))
            return self.said
    one = Ear()
    monkeypatch.setattr(teacher, "chosen", lambda trainer_id: one)
    monkeypatch.setattr(ear, "ask", lambda what, c, person, purpose, stand_in: one.yes if (what, purpose) == ("people.agreed", "voice") else stand_in)
    return one


def test_a_button_only_where_it_can_be_used(client, as_, hears):
    me = as_("student1@haifa")
    assert [client.get("/classroom/ear", headers=me, params={"language": x}).json()["hears"] for x in ("en", "he", "ar")] == [True, True, False]
    hears.yes = False
    assert client.get("/classroom/ear", headers=me).json() == {"hears": False}
    assert client.get("/classroom/ear", headers=as_("teacher@haifa")).status_code == 403


def test_said_is_as_typed_and_nothing_is_kept(client, as_, hears):
    def rows() -> dict:
        with db.pool().connection() as c:
            names = [r["t"] for r in c.execute("select format('%I.%I', schemaname, tablename) as t from pg_tables where schemaname in ('classroom', 'learning')").fetchall()]
            return {n: c.execute(f"select count(*) as n from {n}").fetchone()["n"] for n in names}
    before = rows()
    got = client.post("/classroom/ear?language=en", headers=as_("student1@haifa"), content=bytes(32000))
    assert (got.status_code, got.json()) == (200, {"text": "-3.5"}) and hears.asked == [("en", False, 32000)] and rows() == before


def test_no_yes_no_ear(client, as_, hears):
    hears.yes = False
    got = client.post("/classroom/ear", headers=as_("student1@haifa"), content=bytes(32000))
    assert (got.status_code, got.json()["code"], hears.asked) == (403, "no_voice_yes", [])


def test_what_is_only_guessed_is_not_written(client, as_, hears):
    hears.said = teacher.Heard("twelve", 0.05)
    me = as_("student1@haifa")
    assert client.post("/classroom/ear", headers=me, content=bytes(32000)).json() == {"text": ""}
    hears.said = None
    assert client.post("/classroom/ear", headers=me, content=bytes(32000)).json() == {"text": ""}
    for sound in (b"", bytes(31 * 32000)):
        assert client.post("/classroom/ear", headers=me, content=sound).json()["code"] == "empty_question"


@pytest.mark.parametrize("language, said, typed", [
    ("en", "x equals four", "4"), ("en", "The answer is twenty-five.", "25"), ("en", "three divided by four", "3/4"), ("en", "two x plus three", "2x + 3"), ("en", "a right triangle", "a right triangle"),
    ("he", "מינוס שלוש", "-3"), ("he", "התשובה היא עשרים וחמש", "25"), ("he", "שלוש נקודה חמש", "3.5"), ("he", "משולש ישר זווית", "משולש ישר זווית"),
    ("ar", "سالب ثلاثة", "-3"), ("ar", "الجواب هو خمسة وعشرون", "25"), ("ar", "مثلث قائم الزاوية", "مثلث قائم الزاوية")])
def test_figures(language, said, typed):
    assert tongue.answer_in_figures(said, language) == typed
