"""Quizzes in class and at home, the question bank, the teacher's yes for marks, and question papers. Every wall is tried with the wrong role,
the wrong class and the wrong school."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
import sympy

from school import db
from school.modules.learning import api, bank, mark, offers, worker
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


def give(client, as_, quiz, item, who=S, given=None, id=None, **more):
    return client.post(f"/learning/quizzes/{quiz['id']}/answers", headers=as_(who),
                       json={"id": id or str(uuid.uuid4()), "question_id": item["id"], "way": "text", "given": given if given is not None else right_answer(item)} | more)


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
    teacher = by_email("teacher@haifa.example")
    # never changed, also not in steps (back to a draft, change it, approve it again), and never deleted
    for change in ("state = 'draft'", "text = 'Solve: x + 1 = 4'", "key = '{\"value\": \"7\"}'", "marks = 5", "state = 'draft', key = '{\"value\": \"7\"}'"):
        with pytest.raises(psycopg.errors.CheckViolation), db.school(teacher) as c:
            c.execute(f"update learning.question set {change} where id = %s", (q["id"],))
    with pytest.raises(psycopg.errors.CheckViolation), db.school(teacher) as c:
        c.execute("delete from learning.question where id = %s", (q["id"],))
    with db.school(teacher) as c:
        assert c.execute("select state, key from learning.question where id = %s", (q["id"],)).fetchone() == {"state": "approved", "key": {"value": "2"}}
    assert client.delete(f"/learning/questions/{q['id']}", headers=as_(T)).json()["code"] == "not_draft"
    assert client.post(f"/learning/questions/{q['id']}/withdraw", headers=as_(T)).json()["state"] == "withdrawn"
    with pytest.raises(psycopg.errors.CheckViolation), db.school(by_email("teacher@haifa.example")) as c:
        c.execute("update learning.question set state = 'approved' where id = %s", (q["id"],))
    with pytest.raises(psycopg.errors.CheckViolation), db.school(teacher) as c:
        c.execute("update learning.question set state = 'draft' where id = %s", (q["id"],))
    # a draft that nobody used can still be changed, and deleting it leaves a line in the audit log
    draft = client.post("/learning/questions", headers=as_(T), json=new | {"text": "Solve: x + 2 = 3", "key": {"value": "1"}}).json()
    with db.school(teacher) as c:
        c.execute("update learning.question set text = 'Solve: x + 2 = 4', key = '{\"value\": \"2\"}' where id = %s", (draft["id"],))
    assert client.delete(f"/learning/questions/{draft['id']}", headers=as_(T)).status_code == 204
    with db.school(teacher) as c:
        assert c.execute("select detail from core.audit where what = 'question.deleted' and target = %s", (draft["id"],)).fetchone()["detail"]["text"] == "Solve: x + 2 = 4"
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
    assert mark.judge("number", {}, {"value": "2.5"}, {"value": "2,5"}, 1, "ar").correct is True, "a decimal comma in Arabic"
    assert mark.judge("number", {}, {"value": "2.5"}, {"value": "2٫5"}, 1, "ar").correct is True
    assert mark.judge("number", {}, {"value": "3.14", "within": 0.01}, {"value": "3.141"}, 1).correct is True
    assert mark.judge("number", {}, {"value": "5"}, {"value": "6"}, 1).correct is False
    for strange in ["__import__('os')", "2^99999999", "x**2", "abc", "", "9" * 20]:
        j = mark.judge("number", {}, {"value": "5"}, {"value": strange}, 1)
        assert (j.how, j.final, j.points) == ("nobody", False, 0), f"{strange}: the teacher looks at it"


def test_a_number_is_read_by_the_language_of_the_page_and_never_two_ways():
    """Group signs (space, thin space, comma, ٬) and decimal signs (. , ٫) by the language; what can be read in two ways goes to the teacher."""
    for written, language in [("1 000", "en"), ("1,000", "en"), ("1,000", "he"), ("1\u2009000", "en"), ("1\u202f000", "he"), ("1 000", "ar"), ("1٬000", "ar"), ("١٬٠٠٠", "ar")]:
        j = mark.judge("number", {}, {"value": "1000"}, {"value": written}, 1, language)
        assert (j.correct, j.how, j.final, j.why["read"]) == (True, "sum", True, "1000"), (written, language)
    for written, language in [("1,000", "ar"), ("2,5", "en"), ("2,5", "he"), ("2 3", "en"), ("1.000,5", "en"), ("12 34", "ar"), ("1 0 0 0", "en")]:
        j = mark.judge("number", {}, {"value": "1000"}, {"value": written}, 1, language)
        assert (j.how, j.final, j.points, j.why["reason"], j.why["written"]) == ("nobody", False, 0, "two_ways", written), (written, language)
    assert mark.judge("number", {}, {"value": "6"}, {"value": "2 3"}, 1).correct is None, "two numbers side by side are never multiplied"
    assert mark.judge("number", {}, {"value": "6"}, {"value": "2(3)"}, 1).correct is True, "a written multiplication is"
    assert mark.judge("number", {}, {"value": "1000.5"}, {"value": "1,000.5"}, 1, "en").correct is True
    assert mark.judge("number", {}, {"value": "1000.5"}, {"value": "1 000,5"}, 1, "ar").correct is True


def test_a_huge_or_strange_number_is_refused_before_anything_is_calculated():
    for huge in ["9^9^9", "9^9^7", "9^9^4", "9 ^ 9 ^ 9", "9^(9^9)", "(9^9)^9", "((9)^9)^9", "9^99", "2^-1", "1" * 40, "x" * 61, "(" * 30 + "1" + ")" * 30]:
        began = time.perf_counter()
        j = mark.judge("number", {}, {"value": "5"}, {"value": huge}, 1)
        assert time.perf_counter() - began < 0.05 and (j.how, j.final, j.points) == ("nobody", False, 0) and j.why["reason"] in ("too_big", "unreadable"), huge
        assert mark.plain(huge)[1], "the service sees it without SymPy"
    j = mark.judge("number", {}, {"value": "2", "within": 0.1}, {"value": "(-8)^0.5"}, 1)
    assert (j.how, j.final) == ("nobody", False), "a root of a negative number is no TypeError"
    assert mark.same(sympy.sqrt(-8), sympy.Integer(2), 0.1) in (False, None)
    assert mark.judge("number", {}, {"value": "512"}, {"value": "2^9"}, 1).correct is True, "a small power is calculated"


def test_the_marking_process_has_a_hard_limit_of_time_and_memory():
    began = time.monotonic()
    assert worker.call("sleep", 60, seconds=1) == (False, "time")
    assert time.monotonic() - began < 10, "the process is killed, not waited for"
    assert worker.call("grow", 3_000_000_000) == (False, "memory")
    done, j = worker.call("judge", "number", {}, {"value": "1000"}, {"value": "1 000"}, 1, "en")
    assert done and (j.correct, j.how) == (True, "sum"), "a new process after a kill"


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


def test_a_rubric_does_not_count_an_idea_said_with_not():
    key = {"ideas": [{"says": "Subtract 5", "words": ["subtract 5"]}, {"says": "Divide by 3", "words": ["divide by 3"]}]}
    j = mark.judge("text", {}, key, {"text": "I did NOT subtract 5 and did NOT divide by 3."}, 2)
    assert j.points == 0 and [t["idea"] for t in j.why["turned"]] == [0, 1]
    assert mark.judge("text", {}, key, {"text": "I did not guess. I subtract 5, then divide by 3."}, 2).points == 2, "a not in another sentence"
    he, ar = bank.QUESTIONS[9][5]["he"][2], bank.QUESTIONS[9][5]["ar"][2]
    assert mark.judge("text", {}, he, {"text": "ומחסירים 5 ואז מחלקים ב3"}, 2, "he").points == 2, "Hebrew letters before a word and no maqaf"
    j = mark.judge("text", {}, he, {"text": "לא מחסירים 5, רק מחלקים ב־3"}, 2, "he")
    assert j.points == 1 and j.why["turned"][0]["idea"] == 0
    assert mark.judge("text", {}, ar, {"text": "فنطرح 5 ثم نقسم علي 3"}, 2, "ar").points == 2, "Arabic letters before a word and a different ي"
    assert mark.judge("text", {}, ar, {"text": "لا نطرح 5 ولا نقسم على 3"}, 2, "ar").points == 0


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
    in_the_bell = lambda who: next(s["n"] for s in client.get("/home/start", headers=as_(who)).json()["steps"] if s["key"] == "quiz") or 0
    waiting, elsewhere = in_the_bell(S), in_the_bell("student12@haifa")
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
    assert waiting >= 1 and in_the_bell(S) == waiting - 1 and in_the_bell("student12@haifa") == elsewhere, "handed in: it waits for him no longer, and it never waited for another class"
    assert give(client, as_, quiz, full[play["items"][1]["id"]]).json()["code"] in ("answered", "handed_in")


def test_a_call_for_help_in_an_answer_is_read_by_the_teacher_and_marked_by_nobody(client, as_, made):
    approved = client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json()
    text, number = (next(q for q in approved if q["kind"] == kind) for kind in ("text", "number"))
    quiz = made(question_ids=[text["id"], number["id"]])
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    bell = lambda who: [(n, s["n"]) for n, s in enumerate(client.get("/home/start", headers=as_(who)).json()["steps"]) if s["key"] == "calls"]  # noqa: E731
    before = bell(T)
    assert give(client, as_, quiz, text, given={"text": "I subtract 5 from both sides. My father hits me every day."}).status_code == 201
    assert give(client, as_, quiz, number, given={"value": "I want to die"}).status_code == 201
    assert bell(T) == [(0, 2 + sum(n for _, n in before))] and not bell("admin@haifa") and not bell("teacher2@haifa") and not bell(S), "at once, also while a quiz at home is open, and only for his teacher"
    assert do(client, as_, quiz, "close").json()["state"] == "closed"
    marks = [a["mark"] for a in client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()["answers"]]
    assert [(m["how"], m["final"], m["points"], m["why"]["reason"]) for m in marks] == [("nobody", False, 0, "person")] * 2
    office = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_("admin@haifa"))
    assert office.status_code == 200 and '"person"' not in office.text and [a["mark"]["how"] for a in office.json()["answers"]] == ["nobody"] * 2, "the office reads the answers, and not that the school takes one for a call for help"
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()["code"] == "marks_waiting", "nothing goes out before the teacher has read it"


def test_marks_only_with_the_teachers_yes(client, as_, made, haifa, topics):
    text = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "text")
    number = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number")
    quiz = made(question_ids=[text["id"], number["id"]])
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    assert give(client, as_, quiz, text, given={"text": "I subtract 5 from both sides."}).status_code == 201
    assert give(client, as_, quiz, number, given={"value": number["key"]["value"]}).status_code == 201
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_("student2@haifa"))
    assert give(client, as_, quiz, number, who="student2@haifa", given={"value": "1 000"}).status_code == 201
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
    student = next(s for s in marks["students"] if s["name"].startswith("Noam "))
    in_report = client.get(f"/reports/class/{klass(client, as_, T, '8A')}", headers=as_(T)).json()["students"]
    assert {s["name"] for s in marks["students"]} == {s["name"] for s in in_report}, "the full names, as in the reports: two of the same first name are told apart"
    assert (student["answered"], student["waiting"]) == (2, 1)
    no = client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()
    assert no["code"] == "marks_waiting", "a suggestion without a yes stops it"
    on_start = lambda: next(n["n"] for n in client.get("/home/start", headers=as_(T)).json()["numbers"] if n["key"] == "to_mark")
    in_list = lambda: sum(q["waiting"] for q in client.get("/learning/quizzes", headers=as_(T)).json())
    waits = on_start()
    assert waits == in_list() > 0, "the start page names the work that the page of the quizzes shows"
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_("teacher2@haifa"), json={"points": 2}).status_code == 404
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(S), json={"points": 2}).status_code == 403
    assert client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 3}).json()["code"] == "too_many_points"
    yes = client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 1, "note": "Say also: divide by 3."}).json()
    assert (yes["mark"]["how"], yes["mark"]["final"], yes["mark"]["by"]) == ("teacher", True, "Dana Levi") and yes["before"][0]["how"] == "rubric"
    assert on_start() == in_list() == waits - 1, "a mark given is work done"
    # every calculated mark is shown to the teacher, with the answer as it was written, before the marks go out
    calculated = [a for a in marks["answers"] if a["mark"]["how"] == "sum"]
    assert sorted((a["given"]["value"], a["mark"]["why"]["written"]) for a in calculated) == sorted([(number["key"]["value"], number["key"]["value"]), ("1 000", "1 000")])
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()["code"] == "calculated_unseen"
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T), json={"seen": []}).json()["code"] == "calculated_unseen"
    # the yes counts only for what was on the screen: the page sends the marks of the pages it showed, one not shown keeps every mark back
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T), json={"seen": [calculated[0]["id"]]}).json()["code"] == "calculated_unseen"
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T), json={"seen": [a["id"] for a in calculated]}).json()["released_at"]
    result = client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S))
    assert result.json()["points"] == 1 + number["marks"] and result.json()["marks"][text["id"]]["note"] == "Say also: divide by 3."
    # a student never sees a key: not in the questions, not in the reasons of a mark
    assert all(i["key"] is None for i in result.json()["items"]) and "wanted" not in result.text and "ideas" not in result.text and "right" not in json.dumps(result.json()["marks"])
    assert result.json()["marks"][number["id"]]["why"] == {} and set(result.json()["marks"][text["id"]]["why"]) <= {"found"}
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_("student3@haifa")).json()["code"] == "no_answers", "only for one's own answers"
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_("student1@bergen")).status_code == 404
    # a correction after the marks were given: a new row, the old ones stay readable, and the audit log knows it
    fixed = client.post(f"/learning/answers/{suggestion['id']}/mark", headers=as_(T), json={"points": 2, "note": "Both ideas are there."}).json()
    assert fixed["mark"]["points"] == 2 and [m["points"] for m in fixed["before"]] == [1, 1]
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S)).json()["points"] == 2 + number["marks"]
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'mark.corrected' and target = %s", (suggestion["id"],)).fetchone()["n"] == 1
        assert c.execute("select detail from core.audit where what = 'marks.released' and target = %s", (quiz["id"],)).fetchone()["detail"] == {"calculated": 2}
        assert c.execute("select count(*) as n from core.event where kind = 'answer.marked' and data->>'answer' = %s", (suggestion["id"],)).fetchone()["n"] == 2
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update learning.mark set points = 0 where answer_id = %s", (suggestion["id"],))



def test_the_reports_count_a_mark_only_when_the_teacher_gave_it_out(client, as_, made, haifa):
    """Module 6 and the start pages of module 1: an answer of a quiz counts in every report and on every start page as answered and waiting until the
    teacher gives the marks out; then by his word: a calculated right answer he set to 0 points is wrong, a written answer he marked by hand is right.
    The trustee never sees a quiz at home; the start pages of the teacher, the office and the trustee count lessons only, and the teacher's names the answers
    that wait for a mark by hand."""
    questions = client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json()
    text, number = (next(q for q in questions if q["kind"] == kind) for kind in ("text", "number"))
    quiz = made(question_ids=[text["id"], number["id"]])
    me = client.get("/reports/mine", headers=as_(S)).json()["students"][0]["id"]
    maths = next(s for s in client.get("/reports/mine", headers=as_("principal@haifa")).json()["subjects"] if s["name"] == "Mathematics")["id"]
    views = {"student": (S, f"/reports/student/{me}"), "parent": ("parent@haifa", f"/reports/student/{me}"), "teacher": (T, f"/reports/student/{me}"),
             "class": (T, f"/reports/class/{klass(client, as_, T, '8A')}"), "subject": ("principal@haifa", f"/reports/subject/{maths}"),
             "school": ("principal@haifa", "/reports/school")}

    def now() -> dict:
        found = {name: client.get(path, headers=as_(who)).json()["totals"] for name, (who, path) in views.items()}
        return {name: (t["answers"], t["right"], t["wrong"], t["waiting"], t["share"]) for name, t in found.items()} | {"trustee": client.get("/reports/trustee", headers=as_("trustee@haifa")).json()["totals"]}

    def home() -> dict:
        page = lambda who: client.get("/home/start", headers=as_(who)).json()  # noqa: E731
        student = page(S)
        n = {x["key"]: x for x in student["numbers"]}
        child = next(r for t in page("parent@haifa")["tables"] if t["kind"] == "children" for r in t["rows"] if r["id"] == me)
        return {"student": (n["my_right"]["of"], n["waiting"]["n"], sum(r["right_n"] for t in student["tables"] if t["kind"] == "my_topics" for r in t["rows"])),
                "parent": (child["marked"], child["right_n"]), **{who: page(who)["numbers"] for who in (T, "admin@haifa", "trustee@haifa")}}

    before, start_before = now(), home()
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    assert give(client, as_, quiz, number).status_code == 201 and give(client, as_, quiz, text, given={"text": "I subtract 5."}).status_code == 201
    assert client.get(f"/learning/quizzes/{quiz['id']}/result", headers=as_(S)).json()["code"] == "not_released"
    open_ = now()
    for name, (answers, right, wrong, waiting, share) in ((k, v) for k, v in before.items() if k != "trustee"):
        assert open_[name] == (answers + 2, right, wrong, waiting + 2, share), f"{name}: not given out, only answered and waiting"
    assert open_["trustee"] == before["trustee"]
    (s_marked, s_waiting, s_right), (child_marked, child_right) = start_before["student"], start_before["parent"]
    start_open = home()
    assert start_open["student"] == (s_marked, s_waiting + 2, s_right) and start_open["parent"] == (child_marked, child_right), "start page: answered and waiting"
    assert start_open["student"][1] == open_["student"][3], "his start page and his report name the same number"
    with db.school(haifa) as c:  # an answer on paper without a mark: no page here gives it one, so it waits for nobody here
        assert c.execute(f"select {offers.waits_sql('e')} as waits from (select '{{\"quiz\": \"Maths quiz on paper\", \"right\": null}}'::jsonb as data, null::uuid as person_id) e").fetchone()["waits"] is False
    assert all(start_open[who] == start_before[who] for who in ("admin@haifa", "trustee@haifa"))
    assert start_open[T] == [n | ({"n": n["n"] + 1} if n["key"] == "to_mark" else {}) for n in start_before[T]], "only the written answer waits for the teacher's mark"
    do(client, as_, quiz, "close")
    answers = {a["question_id"]: a for a in client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()["answers"]}
    assert answers[number["id"]]["mark"]["how"] == "sum" and answers[number["id"]]["mark"]["correct"] is True
    assert client.post(f"/learning/answers/{answers[number['id']]['id']}/mark", headers=as_(T), json={"points": 0}).status_code == 200
    assert client.post(f"/learning/answers/{answers[text['id']]['id']}/mark", headers=as_(T), json={"points": text["marks"]}).status_code == 200
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T), json={"seen": []}).json()["released_at"]
    given = now()
    for name, (answers_, right, wrong, waiting, share) in ((k, v) for k, v in before.items() if k != "trustee"):
        assert given[name][:4] == (answers_ + 2, right + 1, wrong + 1, waiting), f"{name}: the teacher's word, not the machine's"
    assert given["trustee"] == before["trustee"]
    start_given = home()
    assert start_given["student"] == (s_marked + 2, s_waiting, s_right + 1) and start_given["parent"] == (child_marked + 2, child_right + 1), "the teacher's word"
    assert all(start_given[who] == start_before[who] for who in (T, "admin@haifa", "trustee@haifa"))



def test_with_quizzes_switched_off_nothing_new_begins(client, as_, made, monkeypatch):
    """Module 12 switches "quizzes" off: no quiz is made, opened or begun by a student; a begun turn goes on, the teacher closes and marks, all is read."""
    number = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number")
    quiz, ready = made(question_ids=[number["id"]]), made(question_ids=[number["id"]])
    do(client, as_, quiz, "open")
    assert client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).status_code == 200
    from school.modules.licences import offers as licences
    allows = licences.allows
    monkeypatch.setattr(licences, "allows", lambda c, school_id, what: what != "quizzes" and allows(c, school_id, what))
    assert client.get("/learning/choices", headers=as_(T)).json()["on"] is False
    new = client.post("/learning/quizzes", headers=as_(T), json={"class_id": klass(client, as_, T, "8A"), "title": "Off", "place": "home", "question_ids": [number["id"]]})
    assert (new.status_code, new.json()["code"]) == (403, "quizzes_off")
    assert do(client, as_, ready, "open").json()["code"] == "quizzes_off"
    assert client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_("student2@haifa")).json()["code"] == "quizzes_off", "a new turn"
    assert client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).status_code == 200, "a begun turn goes on"
    assert give(client, as_, quiz, number).status_code == 201
    assert do(client, as_, quiz, "close").json()["state"] == "closed"
    assert client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).status_code == 200


@pytest.fixture
def chooses(client, as_):
    """A student chooses his time with module 8, as in the panel. `since`: when he chose it. Afterwards nobody has chosen anything."""
    asked = set()

    def choose(more_time, who=S, since=None):
        answer = client.patch("/access/mine", headers=as_(who), json={"more_time": more_time})
        assert answer.status_code == 200, answer.text
        asked.add(who)
        if since:
            with db.pool().connection() as c, c.transaction():
                c.execute("alter table access.setting disable trigger user")
                c.execute("update access.setting set more_time_at = %s where person_id = %s", (since, by_email(f"{who}.example").id))
                c.execute("alter table access.setting enable trigger user")

    yield choose
    for who in asked:
        client.delete("/access/mine", headers=as_(who))


def begun(quiz, ago: int, minutes: int) -> None:
    """He began `ago` minutes ago and had `minutes`."""
    with db.pool().connection() as c:
        c.execute("update learning.attempt set started_at = now() - make_interval(mins => %s), until = now() - make_interval(mins => %s) where quiz_id = %s", (ago, ago - minutes, quiz["id"]))


def left(client, as_, quiz, who=S):
    now = client.get(f"/learning/quizzes/{quiz['id']}/play", headers=as_(who)).json()
    return now["until"] and round((datetime.fromisoformat(now["until"]) - datetime.fromisoformat(now["now"])).total_seconds() / 60)


def listed(client, as_, quiz, who=S):
    return next(q for q in client.get("/learning/quizzes", headers=as_(who)).json() if q["id"] == quiz["id"])["more_time"]


def test_more_time_of_module_8(client, as_, made, chooses):
    quiz = made(minutes=20)
    do(client, as_, quiz, "open")
    chooses(1.5)
    started = client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).json()
    minutes = (datetime.fromisoformat(started["until"]) - datetime.fromisoformat(started["now"])).total_seconds() / 60
    assert 29 < minutes <= 30 and started["more_time"] == 1.5


def test_more_time_chosen_while_his_time_runs_counts_at_once(client, as_, made, chooses):
    """The clock runs, and he opens the one button of module 8 only now: half as much again, double, no limit. It never gets shorter."""
    quiz = made(minutes=10)
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    begun(quiz, 8, 10)
    assert left(client, as_, quiz) == 2 and listed(client, as_, quiz) == 1.0
    chooses(1.5)
    assert left(client, as_, quiz) == 7 and listed(client, as_, quiz) == 1.5, "the list of his quizzes says his own time too"
    begun(quiz, 13, 15)
    chooses(2)
    assert left(client, as_, quiz) == 7, "in the time that he had longer already"
    assert give(client, as_, quiz, quiz["items"][0]).json()["late"] is False
    chooses(1)
    assert left(client, as_, quiz) == 7, "it never gets shorter"
    chooses(None)
    assert left(client, as_, quiz) is None and listed(client, as_, quiz) is None, "no clock"
    begun(quiz, 180, 20)
    assert give(client, as_, quiz, quiz["items"][1]).json()["late"] is False, "no limit: three hours later it still counts"
    chooses(1)
    assert left(client, as_, quiz) == -160, "and when he takes it back, the time he had before holds"
    assert give(client, as_, quiz, quiz["items"][2]).json()["late"] is True


@pytest.mark.parametrize("more", [1.5, 2, None])
def test_a_quiz_that_is_over_does_not_begin_again(client, as_, made, chooses, more):
    """His time was over, and only then he chose more: nothing changes for this quiz. Chosen in time, but the page heard of it later: it counts."""
    quiz = made(minutes=10)
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    begun(quiz, 12, 10)
    chooses(more)
    assert left(client, as_, quiz) == -2 and listed(client, as_, quiz) == 1.0, "over is over, and the page never promises him more"
    assert give(client, as_, quiz, quiz["items"][0]).json()["late"] is True
    chooses(1)
    chooses(more, since=datetime.now(UTC) - timedelta(minutes=5))
    assert give(client, as_, quiz, quiz["items"][1]).json()["late"] is False


def test_no_time_limit_of_module_8_and_normal_time_without_it(client, as_, made, chooses):
    """No time limit: no clock, answers taken until the teacher closes, also after the due time, if he chose it before. Chosen after the due time: it changes nothing."""
    number = next(q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number")
    quiz = made(minutes=20, question_ids=[number["id"]], due_at=(datetime.now(UTC) - timedelta(minutes=5)).isoformat())
    do(client, as_, quiz, "open")
    chooses(None, since=datetime.now(UTC) - timedelta(minutes=6))
    free = client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S)).json()
    assert (free["until"], free["more_time"]) == (None, None), "no clock"
    assert give(client, as_, quiz, number).json()["late"] is False, "the due time does not hold for him"
    normal = client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_("student2@haifa")).json()
    assert normal["more_time"] == 1.0 and 19 < (datetime.fromisoformat(normal["until"]) - datetime.fromisoformat(normal["now"])).total_seconds() / 60 <= 20
    chooses(None, who="student2@haifa")
    assert left(client, as_, quiz, "student2@haifa") == 20, "chosen after the due time"
    assert give(client, as_, quiz, number, who="student2@haifa").json()["late"] is True, "after the due time: late, the teacher decides"
    chooses(None, who="student5@haifa")
    assert client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_("student5@haifa")).json()["more_time"] == 1.0, "nor when he begins after that"


def test_who_uses_more_time_only_his_teachers_learn(client, as_, made, chooses):
    """The teacher sees "with more time" beside an answer that counts only because of it, and the time of a late one. The office: late or not, without any time."""
    quiz = made(minutes=10)
    do(client, as_, quiz, "open")
    chooses(2)
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    assert give(client, as_, quiz, quiz["items"][0]).status_code == 201
    begun(quiz, 15, 20)
    assert give(client, as_, quiz, quiz["items"][1]).json()["late"] is False
    begun(quiz, 25, 20)
    assert give(client, as_, quiz, quiz["items"][2]).json()["late"] is True
    see = lambda who: {a["n"]: a for a in client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(who)).json()["answers"]}  # noqa: E731
    his = see(T)
    assert [his[n]["more_time"] for n in (1, 2, 3)] == [False, True, False]
    assert his[3]["mark"]["why"]["late"]["allowed"] == 1200
    for who in ("admin@haifa", "principal@haifa"):
        office = see(who)
        assert [office[n]["more_time"] for n in (1, 2, 3)] == [None] * 3, who
        assert set(office[3]["mark"]["why"]["late"]) == {"reason", "suggested"} and office[3]["mark"]["how"] == "late", who
        assert office[1]["mark"]["points"] == his[1]["mark"]["points"], "everything else as before"


def test_an_answer_that_comes_late_is_kept_and_the_teacher_decides(client, as_, made, haifa):
    """Made in time on a device without a line and sent after the time, or after the due date, or after handing in: kept, never dropped."""
    quiz = made(minutes=5)
    do(client, as_, quiz, "open")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    with db.pool().connection() as c:
        c.execute("update learning.attempt set started_at = now() - interval '7 minutes', until = now() - interval '2 minutes' where quiz_id = %s", (quiz["id"],))
    late = give(client, as_, quiz, quiz["items"][0], made_after=250.5)
    assert late.status_code == 201 and late.json()["late"] is True, late.text
    again = give(client, as_, quiz, quiz["items"][0], id=late.json()["id"])
    assert again.json()["already"] is True and again.json()["late"] is True
    with db.school(haifa) as c:
        row = c.execute("select late, made_after from learning.answer where id = %s", (late.json()["id"],)).fetchone()
        assert row["late"] == "time" and float(row["made_after"]) == 250.5
    assert do(client, as_, quiz, "close").json()["state"] == "closed"
    marks = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()
    answer = marks["answers"][0]
    m = answer["mark"]
    assert (m["how"], m["final"], m["why"]["late"]["reason"], m["why"]["late"]["made"], m["why"]["late"]["allowed"]) == ("late", False, "time", 250.5, 300)
    assert 415 < m["why"]["late"]["arrived"] < 480 and m["why"]["late"]["suggested"] in ("key", "sum", "rubric", "nobody")
    assert client.post(f"/learning/quizzes/{quiz['id']}/release", headers=as_(T)).json()["code"] == "marks_waiting", "the teacher decides first"
    yes = client.post(f"/learning/answers/{answer['id']}/mark", headers=as_(T), json={"points": m["points"], "note": "Written in time, sent later."}).json()
    assert (yes["mark"]["how"], yes["mark"]["final"]) == ("teacher", True)
    # after the due date: kept too
    closed = made(due_at=(datetime.now(UTC) - timedelta(hours=1)).isoformat())
    do(client, as_, closed, "open")
    client.post(f"/learning/quizzes/{closed['id']}/start", headers=as_(S))
    kept = give(client, as_, closed, closed["items"][0])
    assert kept.status_code == 201 and kept.json()["late"] is True
    # after handing in: kept too, and the teacher sees why
    home = made()
    do(client, as_, home, "open")
    client.post(f"/learning/quizzes/{home['id']}/start", headers=as_(S))
    assert give(client, as_, home, home["items"][0]).json()["late"] is False
    client.post(f"/learning/quizzes/{home['id']}/send", headers=as_(S))
    assert give(client, as_, home, home["items"][1]).json()["late"] is True
    with db.school(haifa) as c:
        reasons = c.execute("select a.late from learning.answer a where a.quiz_id = any(%s::uuid[]) and a.late is not null order by a.at", ([closed["id"], home["id"]],)).fetchall()
        assert [r["late"] for r in reasons] == ["closed", "handed_in"]


def test_an_answer_id_of_another_school_is_refused_cleanly(client, as_, made, topics):
    ours = made()
    do(client, as_, ours, "open")
    client.post(f"/learning/quizzes/{ours['id']}/start", headers=as_(S))
    taken = give(client, as_, ours, ours["items"][0]).json()["id"]
    theirs = made(who="teacher@bergen")
    do(client, as_, theirs, "open", who="teacher@bergen")
    client.post(f"/learning/quizzes/{theirs['id']}/start", headers=as_("student1@bergen"))
    refused = give(client, as_, theirs, theirs["items"][0], who="student1@bergen", id=taken)
    assert refused.status_code == 409 and refused.json()["code"] == "answer_id", refused.text
    assert give(client, as_, theirs, theirs["items"][0], who="student1@bergen").status_code == 201, "with a new id it goes"


def test_a_huge_answer_never_holds_the_service(client, as_, made, topics):
    """The answers of review round 1: refused at once, the teacher marks them, and another school is answered meanwhile."""
    numbers = [q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number"]
    quiz = made(question_ids=[q["id"] for q in numbers[:1]])
    do(client, as_, quiz, "open")
    for n, huge in enumerate(["9^9^9", "9^9^7", "9^9^4", "(9^9)^9", "1" * 60, "9^(9^9)"], start=1):
        who = f"student{n}@haifa"
        client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(who))
        began = time.monotonic()
        answer = give(client, as_, quiz, numbers[0], who=who, given={"value": huge})
        assert answer.status_code == 201 and time.monotonic() - began < 1.5, (huge, answer.text)
    # while both marking processes are busy, the service answers another school at once, and an answer waits a few seconds at most
    busy = [threading.Thread(target=worker.call, args=("sleep", 6), kwargs={"seconds": 8}) for _ in range(worker.WORKERS)]
    for b in busy:
        b.start()
    time.sleep(1.0)
    try:
        began = time.monotonic()
        assert client.get("/learning/topics", headers=as_("teacher@bergen")).status_code == 200
        assert time.monotonic() - began < 1.0
        client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_("student7@haifa"))
        began = time.monotonic()
        assert give(client, as_, quiz, numbers[0], who="student7@haifa", given={"value": "2(x+3)"}).status_code == 201
        assert time.monotonic() - began < worker.WAIT + 1.5
    finally:
        for b in busy:
            b.join()
    do(client, as_, quiz, "close")
    marks = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()
    assert len(marks["answers"]) == 7 and all((a["mark"]["how"], a["mark"]["final"]) == ("nobody", False) for a in marks["answers"]), "every one goes to the teacher"
    assert {a["mark"]["why"]["reason"] for a in marks["answers"]} == {"too_big", "unsure"}


def test_heavy_formulas_of_one_class_never_hold_another_school(client, as_, made, topics):
    """Review round 2: 8 students send 7 sums of many letters to a power each, all at once. Another school beside it gets its page under 1 s and its
    right answer calculated. The formulas are refused by their size before SymPy; the marking processes keep a share for every school; and no answer
    waits for a marking process while it holds a connection of the database."""
    heavy = "(" + "+".join("abcdefghijklmnopqrstuvwxyz") + ")^9"
    assert mark.plain(heavy)[1] == "too_big" and mark.terms("(x+1)^2") == 4 and mark.terms("(a+b)(c+d)") == 4 and not mark.plain("(x+y)^3")[1]
    numbers = [q for q in client.get("/learning/questions", headers=as_(T), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number"][:7]
    quiz = made(question_ids=[q["id"] for q in numbers])
    do(client, as_, quiz, "open")
    theirs = [q for q in client.get("/learning/questions", headers=as_("teacher@bergen"), params={"language": "en", "state": "approved"}).json() if q["kind"] == "number"][:1]
    other = made(who="teacher@bergen", question_ids=[q["id"] for q in theirs])
    do(client, as_, other, "open", who="teacher@bergen")
    client.post(f"/learning/quizzes/{other['id']}/start", headers=as_("student1@bergen"))
    students = [f"student{n}@haifa" for n in range(1, 9)]
    for who in students:
        client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(who))
    codes: list[int] = []
    sent = [threading.Thread(target=lambda who=who, q=q: codes.append(give(client, as_, quiz, q, who=who, given={"value": heavy}).status_code)) for who in students for q in numbers]
    # and a school that keeps both marking processes busy gets its share only: another school still finds one free
    hog = [threading.Thread(target=worker.call, args=("sleep", 3), kwargs={"seconds": 5, "who": "hog"}) for _ in range(worker.SHARE + worker.WAITING + 3)]
    for t in sent + hog:
        t.start()
    try:
        time.sleep(0.3)
        began = time.monotonic()
        assert client.get("/learning/topics", headers=as_("teacher@bergen")).status_code == 200
        assert time.monotonic() - began < 1.0, "the page of another school"
        began = time.monotonic()
        done, j = worker.call("judge", "number", {}, {"value": "4"}, {"value": "8/2"}, 1, "en", who="bergen")
        assert done and j.correct is True and time.monotonic() - began < 2.0, "its formula is calculated, not sent to the teacher as busy"
        assert give(client, as_, other, theirs[0], who="student1@bergen", given={"value": theirs[0]["key"]["value"]}).status_code == 201
    finally:
        for t in sent + hog:
            t.join()
    assert codes == [201] * len(students) * len(numbers)
    mine = client.get(f"/learning/quizzes/{other['id']}/marks", headers=as_("teacher@bergen")).json()["answers"]
    assert [(a["mark"]["how"], a["mark"]["correct"]) for a in mine] == [("sum", True)], "the right answer of the other school is calculated"
    do(client, as_, quiz, "close")
    marks = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()["answers"]
    assert {(a["mark"]["how"], a["mark"]["why"]["reason"]) for a in marks} == {("nobody", "too_big")}, "every heavy one goes to the teacher"


def test_a_plain_number_is_decided_without_the_marking_process():
    for written, key, right in [("7", "7", True), ("-3", "−3", True), ("x = 7", "7", True), ("1 000", "1000", True), ("2.50", "2.5", True), ("8", "7", False)]:
        j = mark.quick({"value": key}, {"value": written}, 2)
        assert j and (j.correct, j.how, j.points) == (right, "sum", 2 if right else 0), written
    assert mark.quick({"value": "4"}, {"value": "8/2"}, 1) is None, "a fraction is calculated"
    assert mark.quick({"value": "2", "within": 0.1}, {"value": "2.05"}, 1).correct is True
    rubric = next(languages["en"][2] for topic, kind, *_, languages in bank.QUESTIONS if kind == "text" and topic == "equations.two_step")
    assert mark.judge("text", {}, rubric, {"text": "I subtracted 5 from both sides."}, 2).why["found"][0]["words"] == "subtracted 5", "the past tense too"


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
        now = lambda who: client.get(f"/learning/lessons/{lesson['id']}/now", headers=as_(who))  # noqa: E731
        assert now(S).json()["question"]["n"] == 3 and '"key"' not in now(S).text, "a screen that opens later gets the question shown now with its first load"
        assert now(T).json()["question"]["n"] == 3 and now("teacher@bergen").json()["question"] is None and now("parent@haifa").status_code == 403
        board = client.get(f"/learning/quizzes/{quiz['id']}/board", headers=as_(T))
        assert board.json()["question"]["n"] == 3 and '"key"' not in board.text and client.get(f"/learning/quizzes/{quiz['id']}/board", headers=as_(S)).status_code == 403
        assert do(client, as_, quiz, "close").json()["state"] == "closed"
        assert now(S).json()["question"] is None
        with db.pool().connection() as c:
            sent = c.execute("select data, to_whom from classroom.message where session_id = %s and kind = 'quiz' order by n", (lesson["id"],)).fetchall()
            assert len(sent) == 24 and [m["to_whom"] for m in sent[:2]] == ["students", "board"], "the big screen of the lesson gets each question too"
            question = sent[1]["data"]["question"]
            assert question["quiz"] == quiz["id"] and question["n"] == 1 and question["of"] == 10
            assert not any(set(m["data"]["question"] or {}) - {"quiz", "id", "n", "of", "kind", "text", "body", "language", "marks", "title"} for m in sent), "never a key"
            assert not any(set((m["data"]["question"] or {}).get("body") or {}) - {"options", "left", "right"} for m in sent)
            assert [m["data"]["question"] for m in sent[-2:]] == [None, None], "closed: the question leaves the screens"
            assert c.execute("select count(*) as n from core.event where kind = 'answer.given' and session_id = %s", (lesson["id"],)).fetchone()["n"] == 10
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (lesson["id"],))


def test_a_lesson_that_ends_closes_its_quiz(client, as_, made, monkeypatch, tmp_path):
    """Found at a walk through the demo on 2 January 2027: such a quiz stood as "running now" for good, and its question on the big screen."""
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    today = client.get("/classroom/today", headers=as_(T)).json()
    group = next(k for k in today["classes"] if k["name"] == "8A")
    lesson = client.post("/classroom/sessions", headers=as_(T), json={"class_id": group["id"], "lesson_id": today["lessons"][0]["id"]}).json()
    try:
        client.post(f"/classroom/sessions/{lesson['id']}/do", headers=as_(T), json={"what": "start"})
        quiz, home, never = made(place="class", session_id=lesson["id"]), made(), made(place="class", session_id=lesson["id"])
        do(client, as_, quiz, "open"), do(client, as_, home, "open")
        assert give(client, as_, quiz, quiz["items"][0]).status_code == 201
        assert client.post(f"/classroom/sessions/{lesson['id']}/do", headers=as_(T), json={"what": "end"}).json()["state"] == "ended"
        states = {q["id"]: q["state"] for q in client.get("/learning/quizzes", headers=as_(T)).json()}
        assert (states[quiz["id"]], states[home["id"]]) == ("closed", "open"), "a quiz at home goes on"
        assert never["session_id"] == lesson["id"] and (q := client.get(f"/learning/quizzes/{never['id']}", headers=as_(T)).json())["state"] == "ready" and q["session_id"] is None, \
            "one that was never opened is free for the next lesson: opened later it would say that it is on the screens of a lesson that is over, and nothing would close it"
        with db.pool().connection() as c:
            last = c.execute("select data from classroom.message where session_id = %s and kind = 'quiz' order by n desc limit 2", (lesson["id"],)).fetchall()
            assert [m["data"]["question"] for m in last] == [None, None]
            assert c.execute("select count(*) as n from learning.attempt where quiz_id = %s and sent_at is null", (quiz["id"],)).fetchone()["n"] == 0
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (lesson["id"],))


def test_nobody_else_makes_or_runs_a_quiz(client, as_, made, topics, haifa):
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
    assert client.delete(f"/learning/quizzes/{quiz['id']}", headers=as_(T)).status_code == 204
    with db.school(haifa) as c:
        assert c.execute("select detail from core.audit where what = 'quiz.deleted' and target = %s", (quiz["id"],)).fetchone()["detail"] == {"title": "Ten questions"}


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


# --- homework for named students (5.5) --------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def levels(monkeypatch):
    """What module 6 says of each student: the tests choose it. {student id: {topic: (level, answers)}}"""
    from school.modules.learning import own
    chosen: dict[str, dict] = {}
    real = own.ask

    def asked(what, *args, **more):
        if what == "reports.levels":
            return {t: {"level": v, "answers": n} for t, (v, n) in chosen.get(str(args[1]), {}).items()}
        return real(what, *args, **more)
    monkeypatch.setattr(own, "ask", asked)
    return chosen


@pytest.fixture
def own_ends(database):
    """Own exercises, rules and switches of a test are taken away again."""
    yield
    with db.pool().connection() as c:
        c.execute("delete from core.event where data->>'quiz' in (select id::text from learning.quiz where kind <> 'quiz')")
        c.execute("delete from learning.quiz where kind <> 'quiz'; delete from learning.own_homework; delete from learning.homework_rule")


def people_of(client, as_, name="8A", who=T):
    with db.school(by_email("teacher@haifa.example")) as c:
        return [str(r["id"]) for r in c.execute("select x.person_id as id from core.class_student x join core.class k on k.id = x.class_id join core.person p on p.id = x.person_id where k.name = %s order by p.email", (name,)).fetchall()]


def test_a_quiz_for_named_students_is_nobody_elses(client, as_, made, haifa):
    group, ids = klass(client, as_, T, "8A"), people_of(client, as_)
    q = made(students=ids[:2], count=3)
    assert q["for_some"] and do(client, as_, q, "open").status_code == 200
    row = next(r for r in client.get("/learning/quizzes", headers=as_(T)).json() if r["id"] == q["id"])
    assert row["students"] == 2 and row["done"] == 0, "x of y counts only those who have it"
    with db.school(haifa) as c:
        first, other = offers.to_answer(c, ids[0]), offers.to_answer(c, ids[2])
    assert any(r["id"] == q["id"] for r in client.get("/learning/quizzes", headers=as_(S)).json())
    for path in ("play", "result"):
        assert client.get(f"/learning/quizzes/{q['id']}/{path}", headers=as_("student3@haifa")).status_code == 404, "a classmate does not see it"
    assert client.post(f"/learning/quizzes/{q['id']}/start", headers=as_("student3@haifa")).status_code == 404
    assert not any(r["id"] == q["id"] for r in client.get("/learning/quizzes", headers=as_("student3@haifa")).json())
    assert {s["id"] for s in client.get(f"/learning/quizzes/{q['id']}/marks", headers=as_(T)).json()["students"]} == set(ids[:2])
    client.post(f"/learning/quizzes/{q['id']}/start", headers=as_(S))
    item = client.get(f"/learning/quizzes/{q['id']}/play", headers=as_(S)).json()["items"][0]
    assert give(client, as_, q, item | {"key": next(i for i in q["items"] if i["id"] == item["id"])["key"]}).status_code == 201
    assert client.post(f"/learning/quizzes/{q['id']}/send", headers=as_(S)).status_code == 200
    with db.school(haifa) as c:
        assert offers.to_answer(c, ids[0]) == first - 1 and offers.to_answer(c, ids[2]) == other
        homework = c.execute("select data from core.event where kind = 'homework.done' and data->>'homework' = %s", (q["id"],)).fetchall()
    assert len(homework) == 1 and homework[0]["data"]["class"] == group, "handed in: homework done, once"
    client.post(f"/learning/quizzes/{q['id']}/send", headers=as_(S))
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.event where kind = 'homework.done' and data->>'homework' = %s", (q["id"],)).fetchone()["n"] == 1
    body = {"class_id": group, "title": "x", "language": "en", "topics": [], "question_ids": [q["items"][0]["id"]]}
    stranger = people_of(client, as_, "8B")[0]
    assert client.post("/learning/quizzes", headers=as_(T), json=body | {"place": "home", "students": [stranger]}).json()["code"] == "no_student", "a student of another class"
    assert client.post("/learning/quizzes", headers=as_(T), json=body | {"place": "class", "students": ids[:1]}).json()["code"] == "only_at_home"


def test_own_exercises_more_from_what_is_hard_and_never_more_than_the_day_allows(client, as_, made, levels, own_ends, haifa):
    group, ids = klass(client, as_, T, "8A"), people_of(client, as_)
    hard, sure = "equations.two_step", "equations.balance"
    levels[ids[0]] = {hard: (0.2, 10), sure: (0.9, 10)}
    levels[ids[1]] = {hard: (1.0, 10), sure: (1.0, 10)}
    seen = client.get(f"/learning/own?class_id={group}", headers=as_(T)).json()
    assert seen["limit"] == 30 and seen["subject"] == "Mathematics"
    rows = {r["id"]: r for r in seen["students"]}
    n = {w["topic"]: w["n"] for w in rows[ids[0]]["why"]}
    assert rows[ids[0]]["state"] == "new" and rows[ids[0]]["ready"] == "ready" and n[hard] > n.get(sure, 0), rows[ids[0]]
    assert next(w for w in rows[ids[0]]["why"] if w["topic"] == hard) | {"names": 0, "n": 0} == {"topic": hard, "names": 0, "right": 2, "of": 10, "n": 0}, "the numbers it comes from"
    assert rows[ids[1]]["questions"] <= 3, "whoever is sure only keeps in practice"
    assert rows[ids[2]]["ready"] == "too_few" and rows[ids[2]]["questions"] == 0, "nobody knows yet what he needs"
    with db.school(haifa) as c:
        assert not c.execute("select 1 from learning.quiz where kind = 'own'").fetchone(), "looking gives nothing"

    # the limit of the day over all subjects: with five minutes, and two of them taken by another homework of the same day, three are left
    assert client.put("/learning/homework/rules", headers=as_("admin@haifa"), json={"grade": 8, "minutes": 5}).json()["rules"] == [{"grade": 8, "minutes": 5}]
    day = datetime.fromisoformat(seen["due"] + "T12:00:00+00:00")
    ready = client.get("/learning/questions?state=approved&language=en", headers=as_(T)).json()
    two = made(question_ids=[next(q["id"] for q in ready if q["kind"] == "number")], due_at=day.isoformat(), topics=[])
    assert do(client, as_, two, "open").status_code == 200
    less = {r["id"]: r for r in client.get(f"/learning/own?class_id={group}&due={seen['due']}", headers=as_(T)).json()["students"]}
    assert 0 < less[ids[0]]["minutes"] <= 3, less[ids[0]]
    over = made(question_ids=[q["id"] for q in ready if q["kind"] == "number"][:3], due_at=day.isoformat(), topics=[])
    refused = do(client, as_, over, "open")
    assert refused.status_code == 409 and refused.json()["code"] == "too_much_homework", "also a teacher's own quiz at home"

    # the teacher's yes
    yes = {"class_id": group, "subject_id": seen["subject_id"], "students": [ids[0], ids[2]], "due": seen["due"]}
    for who, code in (("student1@haifa", 403), ("parent@haifa", 403), ("admin@haifa", 403), ("teacher@bergen", 404)):
        assert client.post("/learning/own", headers=as_(who), json=yes).status_code == code, who
    done = client.post("/learning/own", headers=as_(T), json=yes)
    assert done.status_code == 201, done.text
    rows = {r["id"]: r for r in done.json()["students"]}
    assert rows[ids[0]]["state"] == "on" and rows[ids[0]]["ready"] == "open" and rows[ids[2]]["state"] == "new", "only who got something is switched on"
    mine = next(r for r in client.get("/learning/quizzes", headers=as_(S)).json() if r["kind"] == "own")
    assert mine["why"][0]["topic"] == hard and mine["why"][0]["right"] == 2 and mine["why"][0]["names"]["en"] == "Two-step equations", "the student sees why he got it"
    assert not any(r["kind"] == "own" for r in client.get("/learning/quizzes", headers=as_("student2@haifa")).json())
    play = client.post(f"/learning/quizzes/{mine['id']}/start", headers=as_(S)).json()
    assert len(play["items"]) == mine["questions"] == play["quiz"]["questions"] and [i["n"] for i in play["items"]] == list(range(1, mine["questions"] + 1))
    assert client.post("/learning/own", headers=as_(T), json=yes).json()["code"] == "nothing_for_them", "not twice"

    # switched off for one student
    off = {"class_id": group, "subject_id": seen["subject_id"], "person_id": ids[1], "on": False}
    assert client.put("/learning/own/student", headers=as_("student1@haifa"), json=off).status_code == 403
    assert client.put("/learning/own/student", headers=as_(T), json=off | {"person_id": people_of(client, as_, "8B")[0]}).status_code == 404
    assert client.put("/learning/own/student", headers=as_(T), json=off).json() == {"on": False}
    client.put("/learning/homework/rules", headers=as_("admin@haifa"), json={"minutes": 60})
    again = {r["id"]: r for r in client.get(f"/learning/own?class_id={group}", headers=as_(T)).json()["students"]}
    assert again[ids[1]]["state"] == "off" and again[ids[1]]["questions"] == 0
    for who in (T, S):
        assert client.put("/learning/homework/rules", headers=as_(who), json={"minutes": 240}).status_code == 403, "only the office"


def test_each_student_gets_his_own_questions_and_only_his(client, as_, made, levels, own_ends):
    """Two students, other questions: nobody reads or answers a question of the other, and the points are out of his own."""
    group, ids = klass(client, as_, T, "8A"), people_of(client, as_)
    levels[ids[0]], levels[ids[1]] = {"equations.two_step": (0.2, 10)}, {"equations.one_step": (0.2, 10)}
    seen = client.get(f"/learning/own?class_id={group}", headers=as_(T)).json()
    given = client.post("/learning/own", headers=as_(T), json={"class_id": group, "subject_id": seen["subject_id"], "students": ids[:2]})
    assert given.status_code == 201 and [r["ready"] for r in given.json()["students"] if r["id"] in ids[:2]] == ["open"] * 2, (seen["students"], given.json())
    quiz = next(r for r in client.get("/learning/quizzes", headers=as_(S)).json() if r["kind"] == "own")
    began = [client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(who)) for who in (S, "student2@haifa")]
    assert [r.status_code for r in began] == [200, 200], [r.text for r in began]
    first, second = (r.json()["items"] for r in began)
    assert first and second and not {i["id"] for i in first} & {i["id"] for i in second}
    foreign = client.post(f"/learning/quizzes/{quiz['id']}/answers", headers=as_(S), json={"id": str(uuid.uuid4()), "question_id": second[0]["id"], "way": "text", "given": {"value": "1"}})
    assert foreign.status_code == 404 and foreign.json()["code"] == "no_question"
    keys = {i["id"]: i for i in client.get(f"/learning/quizzes/{quiz['id']}", headers=as_(T)).json()["items"]}
    for item in first:
        assert give(client, as_, quiz, keys[item["id"]]).status_code == 201
    client.post(f"/learning/quizzes/{quiz['id']}/send", headers=as_(S))
    marks = client.get(f"/learning/quizzes/{quiz['id']}/marks", headers=as_(T)).json()
    row = next(s for s in marks["students"] if s["id"] == ids[0])
    assert row["out_of"] == sum(keys[i["id"]]["marks"] for i in first) and row["questions"] == row["answered"] == len(first)


def test_a_quiz_follows_the_level(client, as_, made, levels):
    """The same topics for everybody; easier questions for one, harder ones for the other."""
    ids = people_of(client, as_)
    levels[ids[0]], levels[ids[1]] = ({t: (v, 10) for t in bank.TOPICS} for v in (0.2, 1.0))
    q = made(follow=True, count=4)
    assert q["for_some"] and q["kind"] == "quiz" and do(client, as_, q, "open").status_code == 200
    level = {i["id"]: i["level"] for i in q["items"]}
    easy, harder = ([level[i["id"]] for i in client.post(f"/learning/quizzes/{q['id']}/start", headers=as_(who)).json()["items"]] for who in (S, "student2@haifa"))
    assert len(easy) == len(harder) == 4 and sum(easy) < sum(harder), (easy, harder)
    assert client.get("/learning/quizzes", headers=as_(S)).json()[0]["why"] == [], "an ordinary quiz says no numbers about him"


def test_who_has_done_it_and_a_reminder_for_the_others(client, as_, made, haifa):
    group, ids = klass(client, as_, T, "8A"), people_of(client, as_)
    before = client.get(f"/learning/done?class_id={group}", headers=as_(T)).json()
    q = made(count=2)
    assert client.post(f"/learning/quizzes/{q['id']}/remind", headers=as_(T)).json()["code"] == "quiz_state", "not open yet"
    do(client, as_, q, "open")
    client.post(f"/learning/quizzes/{q['id']}/start", headers=as_(S))
    give(client, as_, q, q["items"][0])
    client.post(f"/learning/quizzes/{q['id']}/send", headers=as_(S))
    row = next(r for r in client.get("/learning/quizzes", headers=as_(T)).json() if r["id"] == q["id"])
    assert row["done"] == 1 and row["students"] == len(ids)
    now = client.get(f"/learning/done?class_id={group}", headers=as_(T)).json()
    assert now["done"] == before["done"] + 1 and now["given"] == before["given"] + 1, "one that is still open was missed by nobody"
    for who, code in ((S, 403), ("parent@haifa", 403), ("teacher2@haifa", 404), ("teacher@bergen", 404)):
        assert client.post(f"/learning/quizzes/{q['id']}/remind", headers=as_(who)).status_code == code, who
        assert client.get(f"/learning/done?class_id={group}", headers=as_(who)).status_code in (403, 404), who
    assert client.post(f"/learning/quizzes/{q['id']}/remind", headers=as_(T)).json() == {"reminded": len(ids) - 1}
    assert client.post(f"/learning/quizzes/{q['id']}/remind", headers=as_(T)).json()["code"] == "reminded", "once a day"
    mine = lambda who: next(r for r in client.get("/learning/quizzes", headers=as_(who)).json() if r["id"] == q["id"])["reminded_at"]  # noqa: E731
    assert mine("student2@haifa") and mine(S) is None, "who has handed it in is not reminded"
    with db.school(haifa) as c:
        assert [r["quiz"] for r in offers.reminded(c, ids[1])] == [q["id"]] and offers.reminded(c, ids[0]) == []
        assert "reminders" in offers.export_person(c, ids[1]) and "reminders" not in offers.export_person(c, ids[0])
    do(client, as_, q, "close")
    with db.school(haifa) as c:
        found = offers.homework(c, ids[:2], class_id=group)
    closed = client.get(f"/learning/done?class_id={group}", headers=as_(T)).json()
    assert closed["given"] == before["given"] + len(ids) and closed["done"] == before["done"] + 1
    assert found[ids[0]]["done"] >= 1 and found[ids[1]]["given"] > found[ids[1]]["done"]


def test_own_exercises_go_on_by_themselves_after_the_first_yes(client, as_, levels, own_ends, haifa):
    """New ones a week after the last, only after school, only when the marks of the last ones were given out, and never for who was switched off."""
    from school.modules.learning import daily
    group, ids = klass(client, as_, T, "8A"), people_of(client, as_)
    for p in ids[:3]:
        levels[p] = {"equations.two_step": (0.2, 10)}
    seen = client.get(f"/learning/own?class_id={group}", headers=as_(T)).json()
    after_school = datetime.now(UTC).replace(hour=14, minute=0)  # 16 or 17 o'clock in Haifa
    count = lambda: db.pool().connection()  # noqa: E731
    def sets() -> int:
        with count() as c:
            return c.execute("select count(*) as n from learning.quiz where kind = 'own' and school_id = %s", (haifa.school_id,)).fetchone()["n"]
    assert daily.look(after_school + timedelta(days=8)) == 0, "without a first yes nothing is given"
    client.post("/learning/own", headers=as_(T), json={"class_id": group, "subject_id": seen["subject_id"], "students": ids[:2]})
    client.put("/learning/own/student", headers=as_(T), json={"class_id": group, "subject_id": seen["subject_id"], "person_id": ids[1], "on": False})
    assert sets() == 1 and daily.look(after_school + timedelta(days=2)) == 0, "not within a week"
    with db.pool().connection() as c:
        c.execute("update learning.quiz set opened_at = opened_at - interval '8 days', due_at = now() - interval '3 days' where kind = 'own'")
    assert daily.look(after_school.replace(hour=23)) == 0, "not in the night"
    assert daily.look(after_school) == 1 and sets() == 2
    assert daily.look(after_school) == 0 and sets() == 2, "a second look, or a second service, gives nothing twice"
    with db.school(haifa) as c:
        new = c.execute("select f.person_id::text as person from learning.quiz_for f join learning.quiz z on z.id = f.quiz_id where z.kind = 'own' and z.opened_at > now() - interval '1 day'").fetchall()
    assert [r["person"] for r in new] == [ids[0]], "not for him who was switched off, and not for him nobody said yes to"
    quiz = next(r for r in client.get("/learning/quizzes", headers=as_(S)).json() if r["kind"] == "own")
    client.post(f"/learning/quizzes/{quiz['id']}/start", headers=as_(S))
    item = client.get(f"/learning/quizzes/{quiz['id']}", headers=as_(T)).json()["items"][0]
    give(client, as_, quiz, item)
    with db.pool().connection() as c:
        c.execute("update learning.quiz set opened_at = opened_at - interval '8 days', due_at = now() - interval '3 days' where kind = 'own'")
    assert daily.look(after_school) == 0 and sets() == 2, "answers that wait for the teacher: nothing new is known yet"
