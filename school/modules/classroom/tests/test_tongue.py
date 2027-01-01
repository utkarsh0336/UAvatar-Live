"""The language of a class: chosen when it is planned, the board and his words follow, and a question in another language is understood and never brings a second language into the lesson."""
from __future__ import annotations

import pytest

from school import db
from school.modules.classroom import says, tongue
from school.modules.classroom.tests.test_classroom import ask, choices, do, joined, practice, running, screen, until  # noqa: F401 - practice is used by every test
from school.modules.lessons.sample import class8_words as ten


@pytest.fixture
def in_(client, as_):
    """in_("he"): a class of 8A with the first of the ten lessons, in this language."""
    client.get("/lessons", headers=as_("teacher@haifa"))
    _, group = choices(client, as_)
    with db.pool().connection() as c:
        row = c.execute("""select l.id, l.state, p.id as teacher from core.lesson l join core.person p on p.school_id = l.school_id and p.email = 'teacher@haifa.example'
                           where l.body->>'id' = %s""", (ten.ids()[0],)).fetchone()
        id = str(row["id"])
        c.execute("update core.lesson set state = 'approved', approved_by = %s, approved_at = now() where id = %s", (row["teacher"], id))
    made = []

    def plan(language=None):
        answer = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": group["id"], "lesson_id": id} | ({"language": language} if language else {}))
        assert answer.status_code == 201, answer.text
        made.append(answer.json()["id"])
        return answer.json()
    plan.lesson = id
    yield plan
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = any(%s::uuid[])", (made,))
        c.execute("update core.lesson set state = %s, approved_by = null, approved_at = null where id = %s", (row["state"], id))


def reads(client, as_, who: str, language: str) -> None:
    assert client.put("/languages/mine", headers=as_(who), json={"language": language}).status_code == 200


@pytest.fixture(autouse=True)
def as_before():
    yield
    with db.pool().connection() as c:
        c.execute("delete from languages.choice")


@pytest.mark.parametrize("language", ["he", "ar"])
def test_the_class_has_its_language_and_the_board_stays(client, as_, in_, language):
    ours, theirs = in_("en"), in_(language)
    assert theirs["language"] == language and ours["language"] == "en" and ours["lesson_title"] != theirs["lesson_title"]
    a, b = (client.get(f"/classroom/sessions/{x['id']}/script", headers=as_("teacher@haifa")).json() for x in (ours, theirs))
    assert b["language"] == language and b["direction"] == "rtl" and a["direction"] == "ltr"
    assert [[p["write"] for p in s["parts"]] for s in a["steps"]] == [[p["write"] for p in s["parts"]] for s in b["steps"]]
    assert not any(tongue.of(s["say"], language) != language for s in b["steps"] if s["say"])


def test_the_language_is_chosen_before_the_lesson_and_only_one_that_it_has(client, as_, in_):
    it, t = in_(), as_("teacher@haifa")
    at = f"/classroom/sessions/{it['id']}/language"
    assert client.put(at, headers=t, json={"language": "ar"}).json()["language"] == "ar"
    assert client.put(at, headers=t, json={"language": "en"}).json()["language"] == "en"
    assert client.put(at, headers=t, json={"language": "xx"}).status_code == 422
    assert client.put(at, headers=as_("teacher2@haifa"), json={"language": "he"}).status_code == 404
    seen = client.get(f"/classroom/lessons/{in_.lesson}", headers=t, params={"language": "he"}).json()
    assert seen["language"] == "he" and [x["language"] for x in seen["languages"]] == ["en", "he", "ar"] and seen["questions"] == 3 and not seen["languages"][1]["read_by"]
    running(client, as_, it)
    assert client.put(at, headers=t, json={"language": "he"}).json()["code"] == "not_now"


def test_a_lesson_without_words_in_a_language_is_not_planned_in_it(client, as_):
    data, group = choices(client, as_)
    other = next(x for x in data["lessons"] if x["name"] not in {ten.body(i, "en")[0]["title"] for i in ten.ids()})
    answer = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": group["id"], "lesson_id": other["id"], "language": "he"})
    assert answer.status_code == 409 and answer.json()["code"] == "no_words"


def test_a_student_reads_along_in_the_own_language(client, as_, in_):
    it = in_("he")
    running(client, as_, it)
    joined(client, as_, it)
    reads(client, as_, "student1@haifa", "ar")
    script = client.get(f"/classroom/sessions/{it['id']}/script", headers=as_("student1@haifa")).json()
    assert script["language"] == "he" and script["own"]["language"] == "ar" and script["own"]["direction"] == "rtl"
    assert set(script["own"]["said"]) == {s["id"] for s in script["steps"] if s["say"]}
    assert client.get(f"/classroom/sessions/{it['id']}/script", headers=as_("teacher@haifa")).json()["own"] is None, "the big screen stays in the language of the lesson"


@pytest.mark.parametrize("lesson, question", [("en", "he"), ("en", "ar"), ("he", "en"), ("he", "ar"), ("ar", "he"), ("ar", "en")])
def test_a_question_in_another_language_is_answered_in_that_of_the_lesson(client, as_, in_, lesson, question):
    it = in_(lesson)
    running(client, as_, it)
    joined(client, as_, it)
    theirs, ours = (next(q for q in ten.questions(ten.ids()[0], x) if q["id"] == "q3") for x in (question, lesson))
    with screen(client, as_, it) as board:
        until(board, "hello")
        q = ask(client, as_, it, way="text", text=theirs["question"])
        said = [p["text"] for p in until(board, "answer")["data"]["parts"]]
    assert q["state"] == "answered" and said == [says.STAYS[lesson], *ours["answer"]]
    assert q["own"] == theirs["answer"] and q["own_language"] == question


@pytest.mark.parametrize("language", ["he", "ar"])
def test_his_own_questions_and_then_simpler_words(client, as_, in_, language):
    it = in_(language)
    running(client, as_, it)
    joined(client, as_, it)
    reads(client, as_, "student1@haifa", language)
    mine = next(q for q in ten.questions(ten.ids()[0], language) if q["id"] == "q1")
    with screen(client, as_, it) as board:
        until(board, "hello")
        q = ask(client, as_, it, way="text", text=mine["question"])
        first = [p["text"] for p in until(board, "answer")["data"]["parts"]]
        with db.pool().connection() as c:  # his answer is over, and a minute has gone by
            c.execute("update classroom.run set since = clock_timestamp() where session_id = %s", (it["id"],))
            c.execute("update classroom.question set at = at - interval '1 minute' where session_id = %s", (it["id"],))
        ask(client, as_, it, way="picture", picture="not_understood")
        then = [p["text"] for p in until(board, "answer")["data"]["parts"]]
    assert first[1:] == mine["answer"] and first[0] == says.one(says.GREETING, language, "Noam") and q["own"] == []
    assert then == [says.one(says.SIMPLER, language), mine["note"]]


def test_what_nobody_has_an_answer_for_goes_to_the_teacher_and_the_page_says_so_in_the_own_language(client, as_, in_):
    it = in_("en")
    running(client, as_, it)
    joined(client, as_, it)
    q = ask(client, as_, it, way="text", text="מי צייר את המונה ליזה?")
    assert q["state"] == "not_sure" and q["proposal"] == [says.NOT_SURE["en"]] and q["own"] == [says.NOT_SURE["he"]]


def test_a_sentence_of_a_book_in_another_language_is_never_read_aloud(monkeypatch):
    class Book:
        def ask(self, c, asked, lesson):
            return teacher.Reply(["Integers are whole numbers."], True, sources=["Book page 3"])
    from school.modules.classroom import teacher
    lesson = {"language": "he", "questions": [], "steps": []}
    asked = teacher.Asked(id="1", session="1", text="What are integers?", way="text", language="he")
    monkeypatch.setattr(tongue, "ask", lambda what, *a, stand_in=None, **k: stand_in)
    reply, own = tongue.answer(None, asked, lesson, Book(), "en")
    assert reply.sentences == [says.ON_YOUR_PAGE["he"]] and own.sentences == ["Integers are whole numbers."] and own.language == "en" and reply.sources
    reply, own = tongue.answer(None, asked, lesson, Book(), "")  # from the room: nobody has a page, so the human teacher answers
    assert not reply.sure and not own.sentences


def test_the_letters_tell_the_language():
    assert tongue.of("מה זה x + 5?", "en") == "he" and tongue.of("What is x?", "he") == "en" and tongue.of("3 + 5", "ar") == "ar" and tongue.of("لماذا نقسم على 3؟", "en") == "ar"


def test_every_ready_question_finds_itself_and_no_other():
    for id in ten.ids():
        for language in ("he", "ar"):
            mine = ten.questions(id, language)
            assert [tongue.matched(mine, q["question"], language)["id"] for q in mine] == [q["id"] for q in mine]
            assert tongue.matched(mine, {"he": "מתי ההפסקה?", "ar": "متى الاستراحة؟"}[language], language) is None
