"""Module 7: one lesson in several languages, who has read it, and the texts of the pages for a translator."""
from __future__ import annotations

import io
import re

import pytest
from openpyxl import load_workbook
from psycopg.types.json import Jsonb

from school import db
from school.languages import CODES
from school.modules.languages import lessons, texts
from school.modules.lessons.sample import class8_words as ten

BASE = "/languages"


@pytest.fixture
def equations(client, as_):
    """One of the ten lessons of the free book, as the school has it. Afterwards it is as before: a class of another test is given in it."""
    client.get("/lessons", headers=as_("teacher@haifa"))
    found = client.get(f"{BASE}/lessons", headers=as_("teacher@haifa")).json()
    one = next(x for x in found if x["languages"][0]["language"] == "en")
    with db.pool().connection() as c:
        body = c.execute("select body from core.lesson where id = %s", (one["id"],)).fetchone()["body"]
        words = c.execute("select id, title, body from languages.lesson where lesson_id = %s", (one["id"],)).fetchall()
    yield one
    with db.pool().connection() as c:
        c.execute("update core.lesson set body = %s where id = %s", (Jsonb(body), one["id"]))
        for w in words:
            c.execute("update languages.lesson set title = %s, body = %s, read_by = null, read_name = '', read_at = null, remark = '' where id = %s", (w["title"], Jsonb(w["body"]), w["id"]))


def test_the_ten_lessons_have_their_words_in_every_language_and_nobody_has_read_them(client, as_, equations):
    found = client.get(f"{BASE}/lessons", headers=as_("teacher@haifa")).json()
    assert len(found) == 10
    for x in found:
        assert [i["language"] for i in x["languages"]] == list(CODES) and [i["own"] for i in x["languages"]] == [True, False, False]
        assert not any(i["read_by"] or i["changed"] for i in x["languages"]) and len({i["title"] for i in x["languages"]}) == 3
    assert client.get(f"{BASE}/lessons", headers=as_("student1@haifa")).status_code == 403


@pytest.mark.parametrize("language", ["he", "ar"])
def test_the_board_and_the_steps_are_the_same_in_every_language(language):
    for id in ten.ids():
        (ours, _), (theirs, _) = ten.body(id, "en"), ten.body(id, language)
        assert [(s["id"], s["event"], s.get("line"), s.get("color"), s.get("target")) for s in ours["steps"]] == [(s["id"], s["event"], s.get("line"), s.get("color"), s.get("target")) for s in theirs["steps"]]
        for a, b in zip(ours["steps"], theirs["steps"], strict=True):
            board, other = ("".join(p["write"] for p in s.get("parts") or []) for s in (a, b))
            assert board == other or re.search("LCD| in ", board) and not re.search("LCD| in ", other), (id, board, other)  # an English word on the board became a sign
        assert theirs["language"] == language and theirs["direction"] == "rtl" and len(theirs["questions"]) == 3 and all(q["note"] for q in theirs["questions"])


def test_who_speaks_the_language_reads_it_and_the_mark_goes(client, as_, equations):
    at, t = f"{BASE}/lessons/{equations['id']}/he", as_("teacher@haifa")
    read = client.get(at, headers=t).json()
    assert len(read["lines"]) > 20 and all(x["words"] and x["original"] for x in read["lines"]), [x for x in read["lines"] if not x["original"]][:3]
    assert client.post(f"{at}/read", headers=t, json={"right": True, "mother_tongue": False}).status_code == 422
    assert client.post(f"{at}/read", headers=t, json={"right": False, "mother_tongue": True}).json()["code"] == "no_remark"
    done = client.post(f"{at}/read", headers=t, json={"right": True, "mother_tongue": True}).json()
    he = next(x for x in done["lesson"]["languages"] if x["language"] == "he")
    assert he["read_by"] and he["read_at"]
    assert next(x for x in client.get(f"{BASE}/state", headers=t).json() if x["code"] == "he")["lessons"]["read"] == 1
    # a better word brings the mark back, and a number cannot get lost
    line = next(x for x in done["lines"] if x["place"] == "title")
    changed = client.put(at, headers=t, json={"place": "title", "words": line["words"] + " היום"}).json()
    assert not next(x for x in changed["lesson"]["languages"] if x["language"] == "he")["read_by"] and changed["lesson"]["languages"][1]["title"].endswith("היום")
    sum_ = next(x for x in done["lines"] if x["board"] and any(w.isdigit() for w in lessons_words(x["words"])))
    assert client.put(at, headers=t, json={"place": sum_["place"], "words": "שלום"}).json()["code"] == "other_numbers"
    assert client.get(at, headers=as_("teacher@bergen")).status_code == 404  # another school has its own


def lessons_words(text: str) -> list[str]:
    from trainer.checks.voice import words
    return words(text, of="he")


def test_a_lesson_that_was_changed_is_not_offered_in_old_words(client, as_, equations, haifa):
    with db.school(haifa) as c:
        body = c.execute("select body from core.lesson where id = %s", (equations["id"],)).fetchone()["body"]
        body["steps"][0]["say"] += " Good morning."
        c.execute("update core.lesson set body = %s where id = %s", (Jsonb(body), equations["id"]))
        assert [x.changed for x in lessons.of_lesson(c, equations["id"])] == [False, True, True]
        assert lessons.subtitles(c, equations["id"], "he") == {} and lessons.subtitles(c, equations["id"], "en")


def test_the_state_of_each_language_is_what_is_there(client, as_):
    for who in ("platform@uavatar", "admin@haifa"):
        found = {x["code"]: x for x in client.get(f"{BASE}/state", headers=as_(who)).json()}
        assert list(found) == list(CODES)
        for code in ("he", "ar"):
            assert found[code]["pages"]["state"] == "unread" and found[code]["lessons"]["state"] in ("unread", "ready") and found[code]["lessons"]["there"] == 10
            assert found[code]["ear"]["state"] == "ready" or found[code]["ear"]["needs"]["licence"] and not found[code]["ear"]["needs"]["yes"]
            assert found[code]["voice"]["state"] != "ready"  # nobody has listened to it
    assert client.get(f"{BASE}/state", headers=as_("student1@haifa")).status_code == 403


# --- the texts of the pages for a translator ---------------------------------------------------------------------------------------------------------------------

def sheet(client, as_, language="he"):
    answer = client.get(f"{BASE}/texts/{language}.xlsx", headers=as_("platform@uavatar"))
    assert answer.status_code == 200
    return load_workbook(io.BytesIO(answer.content))


def sent(client, as_, book, language="he"):
    out = io.BytesIO()
    book.save(out)
    return client.post(f"{BASE}/texts/{language}/check", headers=as_("platform@uavatar"), files={"file": ("x.xlsx", out.getvalue())}).json()


def test_the_texts_go_to_a_translator_and_come_back(client, as_):
    book = sheet(client, as_)
    rows = book.active
    assert rows.max_row > 7000 and sent(client, as_, book) == {"texts": rows.max_row - 1, "changed": 0, "wrong": []}
    place = next(r for r in range(2, rows.max_row) if "{name}" in str(rows.cell(r, 2).value))
    plain = next(r for r in range(2, rows.max_row) if "{" not in str(rows.cell(r, 2).value))
    rows.cell(plain, 4).value = "מילה אחרת"
    assert sent(client, as_, book)["changed"] == 1
    rows.cell(place, 4).value = "בלי המקום"
    rows.cell(plain, 4).value = "<b>שלום</b>"
    assert [w["what"] for w in sent(client, as_, book)["wrong"]] in (["places", "code"], ["code", "places"])
    assert sent(client, as_, book, "ar")["wrong"][0]["what"] == "file"  # the file of another language
    assert client.get(f"{BASE}/texts/he.xlsx", headers=as_("admin@haifa")).status_code == 403


def test_better_words_are_written_only_when_nothing_is_wrong(tmp_path, monkeypatch):
    import json
    for code, said in (("en", {"a.hello": "Hello {name}", "a.n.one": "{n} book", "a.n.other": "{n} books"}), ("he", {"a.hello": "שלום {name}", "a.n.one": "ספר אחד", "a.n.two": "שני ספרים", "a.n.other": "{n} ספרים"})):
        (tmp_path / "modules/a/texts").mkdir(parents=True, exist_ok=True)
        (tmp_path / f"modules/a/texts/{code}.json").write_text(json.dumps(said, ensure_ascii=False), "utf-8")
    monkeypatch.setattr(texts, "PAGES", tmp_path)
    book = load_workbook(io.BytesIO(texts.export("he")))
    rows = {r[0].value: r for r in book.active.iter_rows(min_row=2)}

    def back() -> bytes:
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()
    rows["modules/a:a.hello"][3].value = "שלום לך"
    assert texts.bring("he", back()).wrong and "שלום {name}" in (tmp_path / "modules/a/texts/he.json").read_text("utf-8")
    rows["modules/a:a.hello"][3].value = "ברוכים הבאים, {name}"
    assert not texts.bring("he", back()).wrong and "ברוכים הבאים, {name}" in (tmp_path / "modules/a/texts/he.json").read_text("utf-8")
    assert texts.check("he", b"no file at all").wrong[0]["what"] == "file"
    assert {w["what"] for w in texts.check("ar", texts.export("ar")).wrong} == {"missing", "form"}


def test_how_many_lessons_he_can_give_in_each_language(client, as_, equations, haifa):
    from school.modules.languages.offers import given
    with db.school(haifa) as c:
        before = given(c)
        was = c.execute("select state, approved_by, approved_at from core.lesson where id = %s", (equations["id"],)).fetchone()
        c.execute("update core.lesson set state = 'approved', approved_at = now(), approved_by = (select id from core.person where email = 'teacher@haifa.example') where id = %s", (equations["id"],))
        now = given(c)
        assert was["state"] != "approved" and {k: now[k] - before.get(k, 0) for k in CODES} == {"en": 1, "he": 1, "ar": 1}
        c.execute("update core.lesson set state = %s, approved_by = %s, approved_at = %s where id = %s", (was["state"], was["approved_by"], was["approved_at"], equations["id"]))
