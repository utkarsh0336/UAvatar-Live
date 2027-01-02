"""Task 13.6: a visitor tries a class without signing in; the demo class keeps no words, no person and no school, and hands out only the files of its lesson."""
from __future__ import annotations

import time

import psycopg
import pytest

from school import db
from school.modules.professions import demo, visits


@pytest.fixture(autouse=True)
def a_new_visitor(monkeypatch):
    """Each test is a visitor from an address of its own that has not been here yet."""
    monkeypatch.setattr(visits, "_begun", {})


def old(id: str, interval: str) -> None:
    """This demo class began so much earlier."""
    with db.pool().connection() as c:
        c.execute("update professions.visit set started_at = started_at - %s::interval where id = %s", (interval, id))


def steps(id: str) -> int:
    with db.pool().connection() as c:
        return c.execute("select steps from professions.visit where id = %s", (id,)).fetchone()["steps"]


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
    assert worked["kind"] == "sum" and "x = 4" in worked["side_note"] and worked["left"] == visits.MOST_QUESTIONS - 2
    real = client.post(f"/professions/demo/visits/{id}/ask", json={"text": "Are you a real person?"}).json()
    assert real["kind"] == "ai" and "AI" in real["sentences"][0], "an AI-made teacher always says that he is an AI"
    assert "made by a computer" in real["sentences"][1]
    old(id, "4 minutes")
    assert client.post(f"/professions/demo/visits/{id}/end", json={"steps": 999}).status_code == 204

    after = client.get("/professions/numbers").json()
    assert after["week"] == before["week"] + 1 and after["finished"] == before["finished"] + 1 and after["questions"] == before["questions"] + 3
    assert after["steps"] == len(body["steps"])


def test_the_demo_class_keeps_no_words_no_person_and_no_school(client, haifa):
    with db.pool().connection() as c:
        columns = {r["column_name"] for r in c.execute("select column_name from information_schema.columns where table_schema = 'professions' and table_name = 'visit'").fetchall()}
    assert columns == {"id", "started_at", "ended_at", "language", "steps", "questions"}
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("select count(*) from professions.visit").fetchone()


def test_wrong_input_and_the_limits(client, monkeypatch):
    id = client.post("/professions/demo/visits", json={}).json()["id"]
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": ""}).json()["code"] == "wrong_input"
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "x" * (demo.MOST_LETTERS + 1)}).status_code == 422
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "hi", "language": "de"}).status_code == 422
    assert client.post("/professions/demo/visits", json={"language": "de"}).status_code == 422
    assert client.post("/professions/demo/visits/00000000-0000-7000-8000-000000000000/ask", json={"text": "hi"}).json()["code"] == "no_visit"
    assert client.post(f"/professions/demo/visits/{id}/end", json={"steps": -1}).status_code == 422
    monkeypatch.setattr(visits, "MOST_QUESTIONS", 1)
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


def test_nobody_finishes_a_lesson_that_he_has_just_begun(client):
    before = client.get("/professions/numbers").json()["finished"]
    id = client.post("/professions/demo/visits", json={}).json()["id"]
    assert client.post(f"/professions/demo/visits/{id}/end", json={"steps": 999}).status_code == 204
    assert steps(id) <= 2 and client.get("/professions/numbers").json()["finished"] == before
    old(id, "1 minute")
    client.post(f"/professions/demo/visits/{id}/end", json={"steps": 999})
    assert 5 < steps(id) < len(demo.lesson()["steps"]), "as far as a minute goes"
    old(id, "3 minutes")
    client.post(f"/professions/demo/visits/{id}/end", json={"steps": len(demo.lesson()["steps"])})
    assert client.get("/professions/numbers").json()["finished"] == before + 1


def test_one_visitor_has_his_own_limit_and_the_true_time(client, monkeypatch):
    monkeypatch.setattr(visits, "MOST_FROM_ONE", 3)
    now = [1000.0]
    monkeypatch.setattr(visits.time, "monotonic", lambda: now[0])
    for minute in (0, 10, 20):
        now[0] = 1000.0 + 60 * minute
        assert client.post("/professions/demo/visits", json={}).status_code == 201
    stopped = client.post("/professions/demo/visits", json={})
    assert stopped.status_code == 429 and stopped.json()["code"] == "too_many_from_you"
    assert stopped.json()["wait"] == 40 * 60 and stopped.headers["retry-after"] == "2400" and stopped.json()["do"] == "Try again in 40 minutes."
    now[0] += 40 * 60 - 1
    assert client.post("/professions/demo/visits", json={}).json()["wait"] == 1, "refused tries do not make it longer"
    now[0] += 2
    assert client.post("/professions/demo/visits", json={}).status_code == 201, "after the time that he was told"
    visits.begin("203.0.113.7", "en")  # another visitor never waited


def test_an_address_is_counted_and_never_kept():
    visits.begin("198.51.100.23", "en")
    visits.begin("2001:db8:1:2::1", "en")
    visits.begin("2001:db8:1:2:ffff::9", "en")
    assert len(visits._begun) == 2, "one house of IPv6 is one visitor"
    assert all(isinstance(k, bytes) and len(k) == 16 and b"198.51" not in k for k in visits._begun)


def test_many_visits_are_stopped_for_the_whole_app(client, monkeypatch):
    with db.visitor() as c:
        this_hour = c.execute("select count(*) as n from professions.visit where started_at > now() - interval '1 hour'").fetchone()["n"]
    monkeypatch.setattr(visits, "MOST_VISITS_AN_HOUR", this_hour + 1)
    id = client.post("/professions/demo/visits", json={}).json()["id"]
    with db.visitor() as c:
        first = c.execute("select extract(epoch from min(started_at) + interval '1 hour' - now())::float as s from professions.visit where started_at > now() - interval '1 hour'").fetchone()["s"]
    stopped = client.post("/professions/demo/visits", json={})
    assert stopped.status_code == 429 and stopped.json()["code"] == "too_many_visits"
    assert abs(stopped.json()["wait"] - first) <= 3, "until the oldest visit of this hour is an hour old"
    old(id, "2 hours")
    assert client.post("/professions/demo/visits", json={}).status_code == 201


def test_old_visits_are_deleted(client):
    kept, gone = (client.post("/professions/demo/visits", json={}).json()["id"] for _ in range(2))
    old(kept, f"{visits.KEEP_DAYS - 1} days")
    old(gone, f"{visits.KEEP_DAYS} days 1 minute")
    assert visits.clear() == 1  # nobody has to begin a new one for it
    with db.pool().connection() as c:
        there = {str(r["id"]) for r in c.execute("select id from professions.visit where id = any(%s::uuid[])", ([kept, gone],)).fetchall()}
    assert there == {kept} and client.get("/professions/demo").json()["keep_days"] == visits.KEEP_DAYS


def test_old_visits_go_at_the_start_and_every_hour(monkeypatch):
    """While the service runs, without any visitor; a mistake in one hour does not end it."""
    import asyncio
    seen = []
    monkeypatch.setattr(visits, "HOUR", 0.02)
    monkeypatch.setattr(visits, "clear", lambda: (seen.append(1), 1 / 0 if len(seen) == 2 else 0))

    async def run() -> None:
        async with visits.keeping(None):
            for _ in range(200):
                await asyncio.sleep(0.02)
                if len(seen) >= 4:
                    return

    asyncio.run(run())
    assert len(seen) >= 4
    from school.modules.professions import api
    assert api.router.lifespan_context is not None


def test_the_role_of_the_visitors_reaches_two_tables_and_nothing_of_a_school(client):
    """Whatever an open call does, the database gives it nothing of a school: its own visits, and, only to read, the professions that UMaster has opened (13.7)."""
    with db.pool().connection() as c:
        tables = [r["t"] for r in c.execute("""select format('%I.%I', n.nspname, r.relname) as t from pg_class r join pg_namespace n on n.oid = r.relnamespace
                  where r.relkind in ('r', 'p', 'v', 'm') and n.nspname not in ('pg_catalog', 'information_schema', 'pg_toast')
                  and (has_table_privilege('school_visitor', r.oid, 'select') or has_table_privilege('school_visitor', r.oid, 'insert') or has_table_privilege('school_visitor', r.oid, 'update')
                       or has_table_privilege('school_visitor', r.oid, 'delete') or has_any_column_privilege('school_visitor', r.oid, 'select, insert, update'))""").fetchall()]
        others = c.execute("select has_schema_privilege('school_app', 'professions', 'usage') as app, has_table_privilege('school_platform', 'professions.visit', 'select') as platform").fetchone()
        writes = c.execute("""select has_any_column_privilege('school_visitor', 'professions.profession', 'insert, update') or has_table_privilege('school_visitor', 'professions.profession', 'insert, update, delete, truncate') as any,
                                     (select relrowsecurity and relforcerowsecurity from pg_class where oid = 'professions.profession'::regclass) as walled""").fetchone()
    assert sorted(tables) == ["professions.profession", "professions.visit"] and others == {"app": False, "platform": False}
    assert writes == {"any": False, "walled": True}, "he only reads them, and the policy shows him only those that are ready"
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.visitor() as c:
        c.execute("select * from core.person").fetchall()


def test_a_text_that_would_hold_up_a_pattern_holds_up_nobody(client):
    """The text of the review: a digit, many spaces, a letter. It took 14.7 seconds, and /health waited as long."""
    demo.answer("2x = 4")
    id = client.post("/professions/demo/visits", json={}).json()["id"]
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "1" + " " * 298 + "y"}).status_code == 422
    begins = time.perf_counter()
    assert client.post(f"/professions/demo/visits/{id}/ask", json={"text": "1" + " " * (demo.MOST_LETTERS - 2) + "y"}).json()["kind"] == "unsure"
    assert client.get("/health").json()["ok"] and time.perf_counter() - begins < 1.0


def test_the_question_is_answered_in_the_language_of_the_page(client):
    id = client.post("/professions/demo/visits", json={"language": "he"}).json()["id"]
    ask = lambda **body: client.post(f"/professions/demo/visits/{id}/ask", json=body).json()
    assert ask(text="2x + 3 = 11", language="he")["language"] == "he" and ask(text="2x + 3 = 11")["language"] == "en"
    body = client.get("/professions/demo").json()
    assert set(body["tries"]) == {"en", "he", "ar"} and body["most_letters"] == demo.MOST_LETTERS and body["most_questions"] == visits.MOST_QUESTIONS
