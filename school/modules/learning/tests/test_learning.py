"""Quizzes in class and at home, the question bank, the teacher's yes for marks, and question papers. Every wall is tried with the wrong role,
the wrong class and the wrong school."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
import sympy

from school import db
from school.modules.learning import api, bank, mark, offers
from school.people import by_email

T, S = "teacher@haifa", "student1@haifa"


@pytest.fixture(scope="module")
def topics(database):
    """The practice bank in both schools, as practice.py puts it in."""
    found = {}
    for key in ("haifa", "bergen"):
        teacher = by_email(f"teacher@{key}.example")
        with db.school(teacher) as c:
            maths = c.execute("select id from core.subject where code = 'maths'").fetchone()["id"]
            found[key] = bank.seed(c, teacher.school_id, str(maths), teacher.id)
    return found


@pytest.fixture
def made(client, as_, topics):
    """Quizzes made in a test are thrown away afterwards, with their answers, marks and events."""
    ids: list[str] = []

    def make(who=T, **wanted):
        group = wanted.pop("class_id", None) or klass(client, as_, who, "8A")
        body = {"class_id": group, "title": "Ten questions", "place": "home", "topics": list(topics["haifa" if "haifa" in who else "bergen"].values()), "count": 10} | wanted
        answer = client.post("/learning/quizzes", headers=as_(who), json=body)
        assert answer.status_code == 201, answer.text
        ids.append(answer.json()["id"])
        return answer.json()

    yield make
    with db.pool().connection() as c:
        for id in ids:
            c.execute("delete from core.event where data->>'quiz' = %s", (id,))
            c.execute("delete from learning.quiz where id = %s", (id,))


def klass(client, as_, who: str, name: str) -> str:
    return next(k["id"] for k in client.get("/learning/choices", headers=as_(who)).json()["classes"] if k["name"] == name)


def do(client, as_, quiz, what, who=T, **more):
    return client.post(f"/learning/quizzes/{quiz['id']}/do", headers=as_(who), json={"what": what, **more})


def right_answer(item: dict) -> dict:
    kind, key = item["kind"], item["key"]
    return {"one": {"choice": key.get("right")}, "picture": {"choice": key.get("right")}, "many": {"choices": key.get("right")}, "match": {"pairs": key.get("pairs")},
            "number": {"value": key.get("value")}, "text": {"text": " and ".join(i["words"][0] for i in key.get("ideas", []))}}[kind]


def give(client, as_, quiz, item, who=S, given=None, id=None):
    return client.post(f"/learning/quizzes/{quiz['id']}/answers", headers=as_(who),
                       json={"id": id or str(uuid.uuid4()), "question_id": item["id"], "way": "text", "given": given if given is not None else right_answer(item)})


# --- the bank -------------------------------------------------------------------------------------------------------------------------------------------------

def test_every_practice_key_is_right():
    """Each number answer of the practice bank is worked out again with SymPy, and every question can be answered and marked."""
    x = sympy.Symbol("x")
    for topic, kind, level, marks, key, languages in bank.QUESTIONS:
        assert topic in bank.TOPICS and set(languages) == {"en", "he", "ar"}
        for language, (text, body, own) in languages.items():
            assert not mark.check_question(kind, body, key | own), (language, text)
        text = languages["en"][0]
        if text.startswith("Solve: "):
            left, right = text.removeprefix("Solve: ").split("=")
            solved = sympy.solve(mark.formula(left) - mark.formula(right), x)
            assert solved == [sympy.sympify(key["value"])], text


def test_topics_for_the_other_modules(topics, haifa):
    with db.school(haifa) as c:
        found = offers.topics(c, "maths", 8)
        assert {"code": "equations.one_step", "name": "One-step equations", "grade": 8} in found
        assert {t["code"] for t in offers.topics(c, "maths", 8, "he")} == set(bank.TOPICS)
        assert next(t for t in offers.topics(c, "maths", language="ar") if t["code"] == "equations.words")["name"] == "مسائل كلامية"
        assert offers.topics(c, "science") == []


def test_a_question_is_approved_by_a_person_and_never_changed(client, as_, topics):
    new = {"topic_id": topics["haifa"]["equations.one_step"], "kind": "number", "level": 1, "language": "en", "text": "Solve: x + 1 = 3", "key": {"value": "2"}, "source": "page 1"}
    assert client.post("/learning/questions", headers=as_(S), json=new).status_code == 403
    assert client.post("/learning/questions", headers=as_(T), json=new | {"key": {"value": "two"}}).json()["code"] == "bad_question"
    assert client.post("/learning/questions", headers=as_(T), json=new | {"kind": "one", "body": {"options": ["a"]}, "key": {"right": 0}}).status_code == 422
    q = client.post("/learning/questions", headers=as_(T), json=new).json()
    assert q["state"] == "draft" and q["made_by"] == "Dana Levi"
    assert client.post(f"/learning/questions/{q['id']}/approve", headers=as_("teacher@bergen")).status_code == 409, "another school does not see it"
    assert client.post(f"/learning/questions/{q['id']}/approve", headers=as_(T)).json()["state"] == "approved"
    with pytest.raises(psycopg.errors.CheckViolation), db.school(by_email("teacher@haifa.example")) as c:
        c.execute("update learning.question set text = 'Solve: x + 1 = 4' where id = %s", (q["id"],))
    assert client.delete(f"/learning/questions/{q['id']}", headers=as_(T)).json()["code"] == "not_draft"
    assert client.post(f"/learning/questions/{q['id']}/withdraw", headers=as_(T)).json()["state"] == "withdrawn"
    with pytest.raises(psycopg.errors.CheckViolation), db.school(by_email("teacher@haifa.example")) as c:
        c.execute("update learning.question set state = 'approved' where id = %s", (q["id"],))
    shown = client.get("/learning/questions", headers=as_(T), params={"state": "withdrawn"}).json()
    assert q["id"] in [r["id"] for r in shown] and q["id"] not in [r["id"] for r in client.get("/learning/questions", headers=as_("teacher@bergen")).json()]
    assert client.get("/learning/questions", headers=as_(S)).status_code == 403


def test_a_rubric_gives_one_point_for_each_idea(client, as_, topics):
    new = {"topic_id": topics["haifa"]["equations.two_step"], "kind": "text", "level": 3, "language": "en", "text": "How?", "marks": 9,
           "key": {"ideas": [{"says": "subtract", "words": ["subtract 5"]}, {"says": "divide", "words": ["divide by 3"]}]}}
    q = client.post("/learning/questions", headers=as_(T), json=new).json()
    assert q["marks"] == 2, "a rubric has as many marks as ideas"
    client.delete(f"/learning/questions/{q['id']}", headers=as_(T))


# --- marking by the machine -------------------------------------------------------------------------------------------------------------------------------------

def test_numbers_are_checked_by_calculation():
    j = mark.judge("number", {}, {"value": "5"}, {"value": "x = 10/2"}, 1)
    assert (j.correct, j.how, j.final, j.points) == (True, "sum", True, 1)
    assert mark.judge("number", {}, {"value": "2x + 6"}, {"value": "2(x+3)"}, 1).correct is True
    assert mark.judge("number", {}, {"value": "0.5"}, {"value": "1/2"}, 1).correct is True
    assert mark.judge("number", {}, {"value": "5"}, {"value": "٥"}, 1).correct is True, "Arabic digits"
    assert mark.judge("number", {}, {"value": "2.5"}, {"value": "2,5"}, 1).correct is True, "a decimal comma"
    assert mark.judge("number", {}, {"value": "3.14", "within": 0.01}, {"value": "3.141"}, 1).correct is True
    assert mark.judge("number", {}, {"value": "5"}, {"value": "6"}, 1).correct is False
    for strange in ["__import__('os')", "2^99999999", "x**2", "abc", "", "9" * 20]:
        j = mark.judge("number", {}, {"value": "5"}, {"value": strange}, 1)
        assert (j.how, j.final, j.points) == ("nobody", False, 0), f"{strange}: the teacher looks at it"


def test_short_answers_by_a_rubric_with_the_place_in_the_text():
    key = {"ideas": [{"says": "Subtract 5", "words": ["subtract 5", "minus 5"]}, {"says": "Divide by 3", "words": ["divide by 3"]}]}
    j = mark.judge("text", {}, key, {"text": "First I Subtract 5 on both sides."}, 2)
    assert (j.points, j.how, j.final, j.correct) == (1, "rubric", False, None), "only a suggestion"
    found = j.why["found"][0]
    assert found["words"] == "Subtract 5" and "First I Subtract 5 on both sides."[slice(*found["at"])] == "Subtract 5" and j.why["missing"] == [1]
    he = bank.QUESTIONS[9][5]["he"][2]
    j = mark.judge("text", {}, he, {"text": "קודם מחסירים 5, ואז מחלקים ב־3."}, 2)
    assert j.points == 2 and [f["idea"] for f in j.why["found"]] == [0, 1]
    assert mark.judge("text", {}, key, {"text": "minus5"}, 2).points == 0, "a word inside another word does not count"


def test_choices_by_the_key():
    assert mark.judge("many", {}, {"right": [0, 2]}, {"choices": [2, 0]}, 1).correct is True
    assert mark.judge("many", {}, {"right": [0, 2]}, {"choices": [0]}, 1).points == 0
    j = mark.judge("match", {}, {"pairs": [1, 2, 0]}, {"pairs": [1, 0, 2]}, 3)
    assert (j.points, j.correct, j.final) == (1, False, True)


# --- a quiz at home -------------------------------------------------------------------------------------------------------------------------------------------

def test_a_quiz_of_ten_questions_at_home(client, as_, made, haifa):
    quiz = made(minutes=20, due_at=(datetime.now(UTC) + timedelta(days=2)).isoformat())
    assert quiz["questions"] == 10 and all(i["key"] for i in quiz["items"]) and quiz["state"] == "ready"
    assert {i["topic"]["en"] for i in quiz["items"]} == {n["en"] for n in bank.TOPICS.values()}, "every topic gets its share"
    mine = lambda who=S: [q["id"] for q in client.get("/learning/quizzes", headers=as_(who)).json()]
    assert quiz["id"] not in mine(), "a quiz that is not open is not seen by students"
    assert do(client, as_, quiz, "open").json()["state"] == "open"
    assert quiz["id"] in mine() and quiz["id"] not in mine("student12@haifa") and quiz["id"] not in mine("student1@bergen")
    assert client.get(f"/learning/quizzes/{quiz['id']}/play", headers=as_("student12@haifa")).status_code == 404, "another class"
    play = client.get(f"/learning/quizzes/{quiz['id']}/play", headers=as_(S)).json()
    assert len(play["items"]) == 10 and all(i["key"] is None for i in play["items"]), "no key for a student"
    assert give(client, as_, quiz, quiz["items"][0]).json()["code"] == "not_started"
    started = client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).json()
    assert 19 < (datetime.fromisoformat(started["until"]) - datetime.fromisoformat(started["now"])).total_seconds() / 60 <= 20
    with db.school(haifa) as c:
        full = {str(i["id"]): i | {"id": str(i["id"])} for i in api.items(c, quiz["id"], keys=True)}
    first = str(uuid.uuid4())
    for n, item in enumerate(play["items"]):
        answer = give(client, as_, quiz, full[item["id"]], id=first if n == 0 else None)
        assert answer.status_code == 201 and answer.json()["already"] is False, answer.text
    again = give(client, as_, quiz, full[play["items"][0]["id"]], id=first)
    assert again.status_code == 201 and again.json()["already"] is True, "the same answer after a broken line counts once"
    assert give(client, as_, quiz, full[play["items"][0]["id"]]).json()["code"] == "answered"
    assert give(client, as_, quiz, full[play["items"][1]["id"]], who="student2@haifa").json()["code"] == "not_started"
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from learning.answer where quiz_id = %s", (quiz["id"],)).fetchone()["n"] == 10
        given = c.execute("select data from core.event where kind = 'answer.given' and data->>'quiz' = %s", (quiz["id"],)).fetchall()
        assert len(given) == 10 and {g["data"]["topic"] for g in given} <= set(bank.TOPICS)
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S)).json()["code"] == "not_released", "no mark before the teacher's yes"
    assert client.post(f"/learning/quizzes/{quiz['id']}/send", headers=as_(S)).json()["quiz"]["sent"] is True
    assert give(client, as_, quiz, full[play["items"][1]["id"]]).json()["code"] in ("answered", "handed_in")


def test_marks_only_with_the_teachers_yes(client, as_, made, haifa, topics):
    text = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "text")
    number = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number")
    quiz = made(question_ids=[text["id"], number["id"]])
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    assert give(client, as_, quiz, text, given={"text": "I subtract 5 from both sides."}).status_code == 201
    assert give(client, as_, quiz, number, given={"value": number["key"]["value"]}).status_code == 201
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()["code"] == "quiz_state", "close it first"
    assert do(client, as_, quiz, "close").json()["state"] == "closed"
    assert give(client, as_, quiz, number).json()["code"] in ("quiz_closed", "answered")
    marks = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()
    assert client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_("teacher2@haifa")).status_code == 404
    assert client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_("teacher@bergen")).status_code == 404
    assert client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(S)).status_code == 403
    suggestion = next(a for a in marks["answers"] if a["question_id"] == text["id"])
    assert (suggestion["mark"]["how"], suggestion["mark"]["final"], suggestion["mark"]["points"]) == ("rubric", False, 1)
    assert suggestion["mark"]["why"]["found"][0]["words"] == "subtract 5"
    student = next(s for s in marks["students"] if s["name"] == "Noam")
    assert (student["answered"], student["waiting"]) == (2, 1)
    no = client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()
    assert no["code"] == "marks_waiting", "a suggestion without a yes stops it"
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_("teacher2@haifa"), json={"points": 2}).status_code == 404
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(S), json={"points": 2}).status_code == 403
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 3}).json()["code"] == "too_many_points"
    yes = client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 1, "note": "Say also: divide by 3."}).json()
    assert (yes["mark"]["how"], yes["mark"]["final"], yes["mark"]["by"]) == ("teacher", True, "Dana Levi") and yes["before"][0]["how"] == "rubric"
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()["released_at"]
    result = client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S)).json()
    assert result["points"] == 1 + number["marks"] and result["marks"][text["id"]]["note"] == "Say also: divide by 3."
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_("student2@haifa")).json()["points"] == 0
    # a correction after the marks were given: a new row, the old ones stay readable, and the audit log knows it
    fixed = client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 2, "note": "Both ideas are there."}).json()
    assert fixed["mark"]["points"] == 2 and [m["points"] for m in fixed["before"]] == [1, 1]
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S)).json()["points"] == 2 + number["marks"]
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'mark.corrected' and target = %s", (suggestion["id"],)).fetchone()["n"] == 1
        assert c.execute("select count(*) as n from core.event where kind = 'answer.marked' and data->>'answer' = %s", (suggestion["id"],)).fetchone()["n"] == 2
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update learning.mark set points = 0 where answer_id = %s", (suggestion["id"],))


def test_more_time_of_module_8(client, as_, made, monkeypatch):
    monkeypatch.setattr(api, "ask", lambda what, *a, stand_in, **k: {"more_time": 1.5} if what == "access.settings" else stand_in)
    quiz = made(minutes=20)
    do(client, as_, quiz, "open")
    started = client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).json()
    minutes = (datetime.fromisoformat(started["until"]) - datetime.fromisoformat(started["now"])).total_seconds() / 60
    assert 29 < minutes <= 30 and started["more_time"] == 1.5


def test_time_over_and_the_due_date(client, as_, made, haifa):
    quiz = made(minutes=5)
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    with db.pool().connection() as c:
        c.execute("update learning.attempt set until = now() - interval '1 minute' where quiz_id = %s", (quiz["id"],))
    assert give(client, as_, quiz, quiz["items"][0]).json()["code"] == "time_over"
    late = made(due_at=(datetime.now(UTC) - timedelta(hours=1)).isoformat())
    do(client, as_, late, "open")
    client.post(f"/learning/quizzes/{late['id']}/start", headers=as_(S))
    assert give(client, as_, late, late["items"][0]).json()["code"] == "quiz_closed"


# --- a quiz in class --------------------------------------------------------------------------------------------------------------------------------------------

def test_a_quiz_in_class_through_the_channel_of_module_2(client, as_, made, monkeypatch, tmp_path):
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    today = client.get("/classroom/today", headers=as_(T)).json()
    group = next(k for k in today["classes"] if k["name"] == "8A")
    lesson = client.post("/classroom/sessions", headers=as_(T), json={"class_id": group["id"], "lesson_id": today["lessons"][0]["id"]}).json()
    try:
        assert client.post(f"/classroom/sessions/{lesson['id']}/do", headers=as_(T), json={"what": "start"}).json()["state"] == "running"
        assert lesson["id"] in [s["id"] for s in client.get("/learning/choices", headers=as_(T)).json()["lessons"]]
        assert client.post("/learning/quizzes", headers=as_("teacher2@haifa"), json={"class_id": group["id"], "title": "x", "place": "class"}).status_code == 404
        quiz = made(place="class", session_id=lesson["id"])
        assert quiz["session_id"] == lesson["id"]
        opened = do(client, as_, quiz, "open").json()
        assert opened["shown"] == 1
        play = client.get(f"/learning/quizzes/{quiz['id']}/play", headers=as_(S)).json()
        assert [i["n"] for i in play["items"]] == [1], "in class only what the teacher has shown"
        assert give(client, as_, quiz, quiz["items"][1]).json()["code"] == "no_question"
        assert give(client, as_, quiz, quiz["items"][0]).status_code == 201, "in class no start is needed"
        for n in range(2, 11):
            assert do(client, as_, quiz, "next").json()["shown"] == n
            assert give(client, as_, quiz, quiz["items"][n - 1], who="student2@haifa").status_code == 201
        assert do(client, as_, quiz, "next").json()["code"] == "no_question"
        assert do(client, as_, quiz, "show", n=3).json()["shown"] == 3
        with db.pool().connection() as c:
            sent = c.execute("select data, to_whom from classroom.message where session_id = %s and kind = 'quiz' order by n", (lesson["id"],)).fetchall()
            assert len(sent) == 11 and sent[0]["to_whom"] == "students"
            question = sent[0]["data"]["question"]
            assert question["quiz"] == quiz["id"] and question["n"] == 1 and question["of"] == 10 and "key" not in question
            assert c.execute("select count(*) as n from core.event where kind = 'answer.given' and session_id = %s", (lesson["id"],)).fetchone()["n"] == 10
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (lesson["id"],))


def test_nobody_else_makes_or_runs_a_quiz(client, as_, made, topics):
    quiz = made()
    group = klass(client, as_, T, "8A")
    body = {"class_id": group, "title": "x", "place": "home", "topics": list(topics["haifa"].values())}
    assert client.post("/learning/quizzes", headers=as_(S), json=body).status_code == 403
    assert client.post("/learning/quizzes", headers=as_("parent@haifa"), json=body).status_code == 403
    assert client.post("/learning/quizzes", headers=as_("teacher@bergen"), json=body).status_code == 404
    assert client.post("/learning/quizzes", headers=as_(T), json=body | {"topics": list(topics["bergen"].values())}).json()["code"] == "no_questions", "the bank of another school"
    assert client.post("/learning/quizzes", headers=as_(T), json=body | {"title": ""}).json()["code"] == "wrong_input"
    for who, code in (("teacher2@haifa", 404), ("teacher@bergen", 404), (S, 403), ("parent@haifa", 403)):
        assert do(client, as_, quiz, "open", who=who).status_code == code, who
        assert client.get(f"/learning/quizzes/{quiz['id']}", headers=as_(who)).status_code == code, who
    assert client.get(f"/learning/quizzes/{quiz['id']}", headers=as_("admin@haifa")).status_code == 200, "the office sees every class"
    assert quiz["id"] not in [q["id"] for q in client.get("/learning/quizzes", headers=as_("teacher2@haifa")).json()]
    assert client.delete(f"/learning/quizzes/{quiz['id']}", headers=as_("teacher2@haifa")).status_code == 404


# --- question papers --------------------------------------------------------------------------------------------------------------------------------------------

def test_a_paper_by_topic_level_and_marks(client, as_, topics):
    wanted = {"title": "Equations, paper 1", "language": "he", "topics": [topics["haifa"]["equations.one_step"], topics["haifa"]["equations.two_step"]], "levels": [1, 2], "marks": 6}
    assert client.post("/learning/papers", headers=as_(S), json=wanted).status_code == 403
    paper = client.post("/learning/papers", headers=as_(T), json=wanted)
    assert paper.status_code == 201, paper.text
    paper = paper.json()
    assert 0 < paper["marks"] <= 6 and paper["language"] == "he" and paper["school"] == "Haifa Practice School"
    assert all(i["level"] in (1, 2) and i["key"] and i["topic"]["en"] in ("One-step equations", "Two-step equations") for i in paper["items"])
    assert sorted(paper["versions"]["A"]) == sorted(paper["versions"]["B"]) and (len(paper["items"]) < 2 or paper["versions"]["A"] != paper["versions"]["B"])
    assert client.get(f"/learning/papers/{paper['id']}", headers=as_(T)).json()["versions"] == paper["versions"], "always the same version B"
    assert client.get(f"/learning/papers/{paper['id']}", headers=as_("teacher@bergen")).status_code == 404
    assert client.get(f"/learning/papers/{paper['id']}", headers=as_(S)).status_code == 403
    assert paper["id"] in [p["id"] for p in client.get("/learning/papers", headers=as_("admin@haifa")).json()]
    with db.pool().connection() as c:
        c.execute("delete from learning.paper where id = %s", (paper["id"],))


def test_what_a_person_can_take_with_him(client, as_, made, haifa):
    quiz = made()
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    give(client, as_, quiz, quiz["items"][0])
    student = by_email("student1@haifa.example")
    with db.school(haifa) as c:
        own = offers.export_person(c, student.id)
    assert any(a["quiz"] == "Ten questions" and a["marks"] for a in own["answers"]) and own["quizzes"]
