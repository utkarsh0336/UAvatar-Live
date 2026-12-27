"""Task 13.6: a visitor tries a class without signing in; the demo class keeps no words, no person and no school, and hands out only the files of its lesson."""
from __future__ import annotations

import psycopg
import pytest

from school import db
from school.modules.professions import api, demo


def test_a_visitor_tries_the_class_without_signing_in(client):
    lesson = client.get("/professions/demo")
    assert lesson.status_code == 200, lesson.text
    body = lesson.json()
    assert body["teacher"] == "Eitan" and len(body["steps"]) == len(demo.lesson()["steps"]) and body["tries"]
    assert any(p["write"] == "3x" for s in body["steps"] for p in s["parts"]), "the board of the sample lesson"
    before = client.get("/professions/numbers").json()

    visit = client.post("/professions/demo/visits", json={"language": "he"})
    assert visit.status_code == 201, visit.text
    id = visit.json()["id"]
    meaning = client.post(f"/professions/demo/visits/{id}/ask", json={"text": "What does 3x mean?"}).json()
    assert meaning["kind"] == "lesson" and meaning["sentences"][0] == "Three x means three times x." and meaning["side_note"] == "3x = x + x + x"
    worked = client.post(f"/professions/demo/visits/{id}/ask", json={"text": "Solve 2x + 3 = 11"}).json()
    assert worked["kind"] == "sum" and "x = 4" in worked["side_note"] and worked["left"] == api.MOST_QUESTIONS - 2
    real = client.post(f"/professions/demo/visits/{id}/ask", json={"text": "Are you a real person?"}).json()
    assert real["kind"] == "ai" and "AI" in real["sentences"][0], "an AI-made teacher always says that he is an AI"
    assert client.post(f"/professions/demo/visits/{id}/end", json={"steps": 999}).status_code == 204

    after = client.get("/professions/numbers").json()
    assert after["week"] == before["week"] + 1 and after["finished"] == before["finished"] + 1 and after["questions"] == before["questions"] + 3
    assert after["steps"] == len(body["steps"])


def test_the_demo_class_keeps_no_words_no_person_and_no_school(client, haifa):
    with db.pool().connection() as c:
        columns = {r["column_name"] for r in c.execute("select column_name from information_schema.columns where table_schema = 'professions'").fetchall()}
    assert columns == {"id", "started_at", "ended_at", "language", "steps", "questions"}
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("select count(*) from professions.visit").fetchone()


def test_wrong_input_and_the_limits(client, monkeypatch):
    id = client.post("/professions/demo/visits", json={}).json()["id"]
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": ""}).json()["code"] == "wrong_input"
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "x" * 301}).status_code == 422
    assert client.post("/professions/demo/visits", json={"language": "de"}).status_code == 422
    assert client.post("/professions/demo/visits/00000000-0000-7000-8000-000000000000/ask", json={"text": "hi"}).json()["code"] == "no_visit"
    assert client.post(f"/professions/demo/visits/{id}/end", json={"steps": -1}).status_code == 422
    monkeypatch.setattr(api, "MOST_QUESTIONS", 1)
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "hello"}).status_code == 200
    last = client.post(f"/professions/demo/visits/{id}/ask", json={"text": "hello"})
    assert last.status_code == 429 and last.json()["code"] == "too_many_questions"
    strange = client.post("/professions/demo/visits", json={}, headers={"Origin": "https://strange.example"})
    assert strange.status_code == 403, "only our own pages may begin a demo class"


def test_only_the_files_of_the_lesson_go_out(client, monkeypatch, tmp_path):
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    (tmp_path / "practice/lesson-audio").mkdir(parents=True)
    (tmp_path / "practice/lesson-audio/s01.mp3").write_bytes(b"ID3 sound")
    (tmp_path / "practice/secret.mp3").write_bytes(b"not for visitors")
    (tmp_path / "avatars/eitan/photos").mkdir(parents=True)
    (tmp_path / "avatars/eitan/photos/head_front.png").write_bytes(b"\x89PNG face")
    (tmp_path / "avatars/eitan/photos/consent.png").write_bytes(b"\x89PNG form")
    assert client.get("/professions/demo/sound/s01").content == b"ID3 sound"
    assert client.get("/professions/demo/picture/head_front").content == b"\x89PNG face"
    for path in ("/professions/demo/sound/secret", "/professions/demo/sound/..%2Fsecret", "/professions/demo/sound/s02", "/professions/demo/picture/consent", "/professions/demo/picture/head_speaking"):
        assert client.get(path).status_code == 404, path
    body = client.get("/professions/demo").json()
    assert body["voice"] == "practice" and body["pictures"] == ["head_front"]
    assert [s["sound"] for s in body["steps"] if s["sound"]] == ["s01"]


@pytest.mark.parametrize(("asked", "kind", "note"), [("3x + 5 = 20", "sum", "3x + 5 = 20 → 3x = 15 → x = 5"), ("x − 4 = 10", "sum", "x - 4 = 10 → x = 14"),
                                                      ("5x = 21", "sum", "5x = 21 → x = 21/5"), ("Why do we take it away on both sides?", "lesson", ""),
                                                      ("hello", "hello", ""), ("Who will win the football game?", "other", ""), ("Is the scale heavy?", "unsure", ""), ("max = 5", "other", "")])
def test_what_the_ai_teacher_answers(asked, kind, note):
    said = demo.answer(asked)
    assert said["kind"] == kind and said["side_note"] == note and said["sentences"]


def test_many_visits_are_stopped_for_the_whole_app(client, monkeypatch):
    with db.platform() as c:
        this_hour = c.execute("select count(*) as n from professions.visit where started_at > now() - interval '1 hour'").fetchone()["n"]
    monkeypatch.setattr(api, "MOST_VISITS_AN_HOUR", this_hour + 1)
    assert client.post("/professions/demo/visits", json={}).status_code == 201
    stopped = client.post("/professions/demo/visits", json={})
    assert stopped.status_code == 429 and stopped.json()["code"] == "too_many_visits"
