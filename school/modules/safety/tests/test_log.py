"""The audit log on the page /safety (PDF 9.5): the office of a school reads its own school, UAvatar's admin the log of UAvatar itself, nobody else anything.
Filters, pages of 50 lines, what is unusual, no words of a student, and an export for Excel that cannot run a formula and that goes into the log itself."""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import replace

import pytest
from psycopg.types.json import Jsonb

from school import db, events
from school.modules.safety import logbook
from school.modules.safety.api import cell
from school.people import by_email


@pytest.fixture(scope="module")
def lines(database):
    """60 lines in the log of Haifa: more than one page. One of them carries a formula, as somebody could type it as a name."""
    admin = by_email("admin@haifa.example")
    with db.school(admin) as c:
        for i in range(59):
            events.audit(c, admin, "practice.done", f"line {i}", step=i)
        events.audit(c, admin, "practice.named", '=HYPERLINK("http://evil.example","x")', name="+SUM(A1)")
    return admin


def test_the_office_sees_its_school_page_by_page(client, as_, lines):
    first = client.get("/safety/log", headers=as_("admin@haifa")).json()
    assert first["total"] >= 60 and first["pages"] >= 2 and len(first["lines"]) == 50
    assert first["whose"] == "Haifa Practice School" and first["zone"] == "Asia/Jerusalem"
    assert any(l["what"] == "practice.named" and l["who"] == "Ruth Halevi" for l in first["lines"])
    second = client.get("/safety/log", headers=as_("admin@haifa"), params={"page": 2}).json()
    assert {l["n"] for l in first["lines"]}.isdisjoint({l["n"] for l in second["lines"]})
    assert "practice.done" in first["modules"]["practice"], "a word that no module has yet stands for itself"


def test_filters(client, as_, lines):
    ask = lambda **p: client.get("/safety/log", headers=as_("admin@haifa"), params=p).json()
    assert {l["what"] for l in ask(what="practice.named")["lines"]} == {"practice.named"}
    assert {l["what"].split(".")[0] for l in ask(module="practice")["lines"]} == {"practice"}
    assert ask(text="line 17")["total"] == 1 and ask(text="SUM(A1)")["total"] == 1
    assert ask(text="100%_")["total"] == 0, "% and _ are letters, not wildcards"
    assert ask(who="Ruth")["total"] >= 60 and ask(who=lines.uid.lower())["total"] >= 60 and ask(who="nobody at all")["total"] == 0
    assert ask(since="2999-01-01")["total"] == 0 and ask(until="2000-01-01")["total"] == 0 and ask(until="9999-12-31")["total"] >= 60


def test_the_groups_of_the_simple_pages(client, as_, lines):
    """What was looked at, sign-ins, and changes share the log between them; rights are a part of the changes."""
    with db.school(lines) as c:
        for what in ("report.read", "people.signed_in", "masters.rights_given"):
            events.audit(c, lines, what, "groups")
    ask = lambda **p: client.get("/safety/log", headers=as_("admin@haifa"), params={"text": "groups"} | p).json()
    seen = {g: [l["what"] for l in ask(group=g)["lines"]] for g in ("seen", "signins", "changes", "rights")}
    assert seen == {"seen": ["report.read"], "signins": ["people.signed_in"], "changes": ["masters.rights_given"], "rights": ["masters.rights_given"]} and ask()["total"] == 3
    assert client.get("/safety/log?group=other", headers=as_("admin@haifa")).status_code == 422


def test_a_day_is_the_day_of_the_school(client, as_, lines):
    """23:30 UTC on 1 March is already 2 March in Haifa."""
    with db.school(lines) as c:
        n = c.execute("select count(*) as n from core.audit a where (a.at at time zone 'Asia/Jerusalem')::date = (now() at time zone 'Asia/Jerusalem')::date").fetchone()["n"]
        today = c.execute("select (now() at time zone 'Asia/Jerusalem')::date::text as d").fetchone()["d"]
        assert "at time zone %(zone)s" in logbook._from(False)
    assert client.get("/safety/log", headers=as_("admin@haifa"), params={"since": today, "until": today}).json()["total"] == n


def test_nobody_finds_the_words_of_a_student(client, as_, lines):
    """Details that are not on the list are counted, never shown, never found by the search and never in the file; the same for a mark."""
    with db.school(lines) as c:
        events.audit(c, lines, "practice.words", "x", text="my mother is ill", remark={"deep": ["my mother is ill"]}, title="Quiz 4", n=3)
        events.audit(c, lines, "mark.corrected", "y", before=31, after=47)
    ask = lambda **p: client.get("/safety/log", headers=as_("admin@haifa"), params=p)
    line = ask(what="practice.words").json()["lines"][0]
    assert line["detail"] == {"title": "Quiz 4", "n": 3} and line["hidden"] == 2
    mark = ask(what="mark.corrected").json()["lines"][0]
    assert mark["detail"] == {} and mark["hidden"] == 2 and mark["module"] == "learning"
    for words in ("mother", "31", "47"):
        assert not {line["n"], mark["n"]} & {l["n"] for l in ask(text=words).json()["lines"]}, words  # only these two: the ID of a mark that another module corrected may hold a 47
    file = client.get("/safety/log/export", headers=as_("admin@haifa")).content.decode("utf-8-sig")
    assert "mother" not in file and "Quiz 4" in file


def test_an_id_becomes_a_name(client, as_, lines):
    with db.school(lines) as c:
        student = c.execute("select id::text as id, uid, trim(given_name || ' ' || family_name) as name from core.person where kind = 'student' limit 1").fetchone()
        group = c.execute("select id::text as id, name from core.class limit 1").fetchone()
        events.audit(c, lines, "masters.student_placed", student["id"], class_id=group["id"], seat=group["id"][:8] + "-0000-0000-0000-000000000000")
        events.audit(c, lines, "report.read", student["uid"], kind="student")
    ask = lambda what: client.get("/safety/log", headers=as_("admin@haifa"), params={"what": what}).json()["lines"][0]
    assert ask("masters.student_placed")["target_name"] == student["name"] and ask("masters.student_placed")["detail"] == {"class_id": group["name"]}
    assert ask("report.read")["target_name"] == student["name"]


def test_the_export_is_safe_for_excel_and_is_logged(client, as_, lines):
    answer = client.get("/safety/log/export", headers=as_("admin@haifa"), params={"what": "practice.named"})
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/csv")
    assert "attachment" in answer.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert rows[0][1] == "When (Asia/Jerusalem)" and len(rows) == 2 and len(rows[1]) == len(rows[0])
    assert rows[1][6].startswith("'="), "a formula stays text"
    with db.school(lines) as c:
        last = c.execute("select what, detail from core.audit order by n desc limit 1").fetchone()
    assert last["what"] == "safety.log_exported" and last["detail"]["lines"] == 1 and last["detail"]["action"] == "practice.named"


def test_the_file_speaks_the_language_of_the_page(client, as_, lines):
    """Headings, actions, parts and details in words of the language; no code of the program (reviewer 2, point 3)."""
    with db.school(lines) as c:
        events.audit(c, lines, "people.sign_in_failed", lines.uid, step="password", on="2026-12-27")
        events.audit(c, lines, "report.read", "day school 2026-12-27", kind="day")
    for language, heads, action, about in (("en", ["Line", "When (Asia/Jerusalem)", "Who"], "Wrong sign-in", "day the school 27 Dec 2026"), ("he", ["שורה", "מתי (Asia/Jerusalem)", "מי"], "כניסה שגויה", "יום בית הספר 27.12.2026"),
                                           ("ar", ["السطر", "متى (Asia/Jerusalem)", "من"], "محاولة دخول خاطئة", "يوم المدرسة 27/12/2026")):
        ask = lambda what: list(csv.reader(io.StringIO(client.get("/safety/log/export", headers=as_("admin@haifa"), params={"what": what, "language": language}).content.decode("utf-8-sig"))))
        rows, read = ask("people.sign_in_failed"), ask("report.read")
        assert rows[0][:3] == heads and rows[1][5] == action, language
        assert read[1][6] == about, language
        assert not [w for row in rows + read for w in row if "sign_in" in w or "safety." in w or "report.read" in w], language
        page = client.get("/safety/log", headers=as_("admin@haifa"), params={"what": "report.read", "language": language}).json()["lines"][0]
        assert page["about"] == about and page["said"], "the page says the same as the file"
    assert client.get("/safety/log", headers=as_("admin@haifa"), params={"language": "xx"}).status_code == 422


def test_a_cell_never_becomes_a_formula():
    """Also behind a semicolon, where Excel in Hebrew or German cuts, and with the wide signs of an Asian keyboard (reviewer 1, point 9)."""
    for bad in ("=1+1", "+1", "-1", "@x", "\t=1", "x;=1+1", "x; =1+1", "a,@b", "a\n=1", "\uff1d1+1", "x;\uff0b1", "\uff20x"):
        safe = cell(bad)
        assert safe != bad and safe.replace("'", "") == bad, bad
        for piece in re.split(r"[;,|\t\r\n]", safe):
            assert not re.match(r"\s*[=+\-@\uff1d\uff0b\uff0d\uff20]", piece), (bad, safe)
    for good in ("Maths 8 - Hebrew", "a+b", "x = 1", "2026-12-27", "dana@haifa.example", "Dana; Noa", "", "a, b"):
        assert cell(good) == good, good


CALLS = ("/safety/log", "/safety/log/unusual", "/safety/log/check", "/safety/log/export")


def test_nobody_else_reads_it(client, as_, bergen):
    for call in CALLS:
        for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
            assert client.get(call, headers=as_(who)).status_code == 403, (call, who)
        assert client.get(call).status_code == 401, call


def test_a_school_and_uavatar_see_only_their_own(client, as_, lines):
    """The two logs never mix: not on the page, not in what is unusual, not in the file."""
    platform = by_email("platform@uavatar.example")
    with db.platform() as c:
        events.audit(c, platform, "practice.uavatar_only", "ours", name="uavatar-mark")
    with db.school(by_email("admin@bergen.example")) as c:
        events.audit(c, by_email("admin@bergen.example"), "practice.bergen_only", "theirs", name="bergen-mark")
    all_of = lambda who: "".join(client.get(call, headers=as_(who)).text for call in CALLS)
    haifa, bergen, own = all_of("admin@haifa"), all_of("admin@bergen"), all_of("platform@uavatar")
    assert "Haifa" in haifa and not any(w in haifa for w in ("bergen", "Bergen", "uavatar-mark", platform.uid))
    assert "bergen-mark" in bergen and not any(w in bergen for w in ("haifa", "uavatar-mark", "practice.done"))
    assert "uavatar-mark" in own and not any(w in own for w in ("practice.named", "bergen-mark", "Ruth Halevi"))  # practice.done: UAvatar has such lines of its own, from school/tests


def test_what_is_unusual_stands_on_top(client, as_, lines, haifa):
    ask = lambda who: client.get("/safety/log/unusual", headers=as_(who)).json()
    student = by_email("student5@haifa.example")
    for _ in range(9):
        assert client.get("/safety/log", headers=as_("student5@haifa")).status_code == 403
    assert not [u for u in ask("admin@haifa") if u["who_uid"] == student.uid], "nine are not many"
    assert client.get("/safety/keep", headers=as_("student5@haifa")).status_code == 403
    found = [u for u in ask("admin@haifa") if u["who_uid"] == student.uid]
    assert len(found) == 1 and found[0]["kind"] == "refused" and found[0]["n"] == 10
    assert found[0]["calls"] == [], "an office reads what it means and what to do; the addresses are for UAvatar"
    with db.school(haifa) as c:
        assert [u.calls for u in logbook.unusual(c, False) if u.who_uid == student.uid] == [["GET /safety/log", "GET /safety/keep"]]
    with db.school(haifa) as c:
        for _ in range(logbook.WRONG_SIGN_INS):
            events.audit(c, haifa, "people.sign_in_failed", haifa.uid, step="password")
        events.audit(c, lines, "masters.rights_changed", haifa.id, before={"roles": ["teacher"]}, after={"roles": ["school_admin"]})
    kinds = {(u["kind"], u["who_uid"]): u for u in ask("admin@haifa")}
    assert kinds["wrong_sign_ins", haifa.uid]["n"] == logbook.WRONG_SIGN_INS and kinds["rights", lines.uid]["what"] == "masters.rights_changed"
    assert not {u["who_uid"] for u in ask("admin@bergen")} & {student.uid, haifa.uid, lines.uid}, "the other school sees nothing of it"
    assert client.get("/safety/log", headers=as_("admin@haifa"), params={k: kinds["wrong_sign_ins", haifa.uid][v] for k, v in (("what", "what"), ("who", "who_uid"), ("since", "day"), ("until", "day"))}).json()["total"] == logbook.WRONG_SIGN_INS


def test_uavatar_sees_a_changed_set_and_one_address_that_tries_many_names(client, as_):
    platform = by_email("platform@uavatar.example")
    with db.platform() as c:
        events.audit(c, platform, "knowledge.set_book_removed", "", set="Maths 8", version=2)
    with db.door() as c:
        for i in range(logbook.WRONG_FROM_ADDRESS):
            c.execute("insert into people.attempt (address, login, step, ok) values ('198.51.100.9', %s, 'password', false)", (f"n{i}",))
    try:
        found = [u for u in client.get("/safety/log/unusual", headers=as_("platform@uavatar")).json() if u["who_uid"] == platform.uid or u["address"] == "198.51.100.9"]
        assert {u["kind"] for u in found} >= {"knowledge", "wrong_from_address"}
        with db.platform() as c:
            n = c.execute("select count(*) as n from core.platform_audit where what = any(%s) and at::date = now()::date and person_id = %s", (list(logbook.CHANGED_KNOWLEDGE), platform.id)).fetchone()["n"]
        assert next(u["n"] for u in found if u["kind"] == "knowledge") == n, "every change of that day by this person"
        assert "wrong_from_address" not in json.dumps(client.get("/safety/log/unusual", headers=as_("admin@haifa")).json())
    finally:
        with db.door() as c:
            c.execute("delete from people.attempt where address = '198.51.100.9'")


def test_a_changed_line_shows(client, as_, lines):
    ask = lambda: client.get("/safety/log/check", headers=as_("admin@haifa")).json()["whole"]
    assert ask()
    change = lambda sql: db.pool().connection().__enter__().execute(sql)  # noqa: F841 - only the owner of the database could
    for damage, repair in (("update core.audit set target = 'nobody' where id = %s", "update core.audit set target = %s where id = %s"),):
        with db.pool().connection() as c:
            row = c.execute("select id, target from core.audit where school_id = %s order by n limit 1 offset 5", (lines.school_id,)).fetchone()
            c.execute(damage, (row["id"],))
        assert not ask()
        with db.pool().connection() as c:
            c.execute(repair, (row["target"], row["id"]))
        assert ask()
    with db.pool().connection() as c:  # a line taken away from the middle
        c.execute("create temp table kept as select * from core.audit where school_id = %s order by n limit 1 offset 7", (lines.school_id,))
        n = c.execute("select n from kept").fetchone()["n"]
        c.execute("delete from core.audit where school_id = %s and n = %s", (lines.school_id, n))
        c.execute("select set_config('app.school', %s, false)", (lines.school_id,))
        assert not logbook.whole(c, False)
        c.rollback()
    assert ask()


def test_on_a_server_uavatar_needs_the_second_factor(monkeypatch):
    from school.modules.safety.api import reader
    from school.problems import Refused
    me = by_email("platform@uavatar.example")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with pytest.raises(Refused):
        reader(me)
    assert reader(me.__class__(**{**me.__dict__, "factors": 2})) is not None


def test_every_line_names_the_right_doer(client, as_, lines):
    """A line whose person is not in the list of the school says who it was, each only when it is true: never "the program itself" for a person (reviewer 1, point 1)."""
    platform = by_email("platform@uavatar.example")
    with db.school(lines) as c:
        gone = str(c.execute("insert into core.person (school_id, kind, given_name, shown_name) values (%s, 'student', 'Gone', 'Gone') returning id", (lines.school_id,)).fetchone()["id"])
        key = str(c.execute("""insert into links.key (school_id, name, prefix, hash, scopes, expires_at) values (%s, 'Library', 'uak_abc123', repeat('a', 64), '{classes.read}', now() + interval '1 day')
                               returning id""", (lines.school_id,)).fetchone()["id"])
        doers = {"itself": logbook.NOBODY, "deleted": gone, "uavatar": platform.id, "key": key, "unknown": "01a00000-0000-7000-8000-000000000001", "": lines.id}
        for by, id in doers.items():
            events.audit(c, replace(lines, id=id), "practice.doer", by)
        c.execute("delete from core.person where id = %s", (gone,))
    try:
        answer = client.get("/safety/log", headers=as_("admin@haifa"), params={"what": "practice.doer"})
        found = {l["target"]: (l["by"], l["who"]) for l in answer.json()["lines"]}
        assert found == {"itself": ("itself", ""), "deleted": ("deleted", ""), "uavatar": ("uavatar", ""), "key": ("key", "Library"), "unknown": ("unknown", ""), "": ("", lines.name)}
        assert platform.name not in answer.text and platform.uid not in answer.text, "a school does not learn who of UAvatar it was"
    finally:
        with db.school(lines) as c:
            c.execute("delete from links.key where id = %s", (key,))


def test_lines_taken_away_at_the_end_show_too(client, as_, lines):
    """Only the owner of the database can take the newest lines away; the end that is noted beside the log shows it (reviewer 1, point 4). All is put back."""
    for log, admin in (("core.audit", "admin@haifa"), ("core.platform_audit", "platform@uavatar")):
        events_of = by_email(f"{admin}.example")
        with (db.school(events_of) if events_of.school_id else db.platform()) as c:
            events.audit(c, events_of, "practice.last", "the newest")
        whole = lambda: client.get("/safety/log/check", headers=as_(admin)).json()["whole"]
        mine = "school_id = %(s)s" if events_of.school_id else "%(s)s = ''"
        assert whole()
        with db.pool().connection() as c:
            last = c.execute(f"delete from {log} where {mine} and n = (select max(n) from {log} where {mine}) returning *", {"s": events_of.school_id or ""}).fetchone()
        try:
            assert last["what"] == "practice.last" and not whole(), log
        finally:
            with db.pool().connection() as c:
                c.execute(f"alter table {log} disable trigger user")
                names = [k for k in last if k != "detail"]
                c.execute(f"insert into {log} ({', '.join(names)}, detail) values ({', '.join(['%s'] * len(names))}, %s)", [*(last[k] for k in names), Jsonb(last["detail"])])
                c.execute(f"alter table {log} enable trigger user")
                if events_of.school_id:
                    c.execute("delete from core.tombstone where of_table = 'core.audit' and row_id = %s", (last["id"],))
        assert whole(), "and with the line back it is whole again"


def test_nobody_of_the_service_can_write_the_end(lines):
    import psycopg
    with db.school(lines) as c, c.transaction(force_rollback=True):
        assert c.execute("select count(*) as n from safety.log_end").fetchone()["n"] == 1, "only the own school's"
        for change in ("update safety.log_end set n = 1", "delete from safety.log_end", "insert into safety.platform_log_end (n, hash) values (1, 'x')"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
                c.execute(change)
