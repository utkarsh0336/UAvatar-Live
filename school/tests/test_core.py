"""The parts that everybody uses. The first tests look at the tables of ALL modules: a new table without the wall between schools makes them red."""
from __future__ import annotations

import hashlib
import uuid

import psycopg
import pytest

from school import db, events, ids, rights
from school.app import application, names
from school.people import by_email
from school.problems import Refused
from school.settings import REPO

NO_SCHOOL = {"core.school", "core.platform_person"}  # these two are looked at below. A module names its own here only with a reason beside it
# Module 3: the secrets of UAvatar's own people, the sessions and the tries to sign in belong to no school, or to people of all schools before it is known who it is.
# Only the role school_door reads them; the service of a school has no right on them at all (school/modules/people/tests/test_sign_in.py tries it).
NO_SCHOOL |= {"people.platform_secret", "people.session", "people.attempt"}
NO_SCHOOL |= {"links.client"}  # module 11: UAvatar's own entry at Google and at Microsoft, once for all schools. Only school_platform writes it and the door reads it; a school has no right on it at all
NO_SCHOOL |= {"core.platform_audit"}  # what the people of UAvatar itself did: they belong to no school (events.audit)
NO_SCHOOL |= {"licences.plan", "licences.counter"}  # module 12: UAvatar's plans and the counter of its invoice numbers belong to no school. Only school_platform writes them; a school reads only the plans of its own licences
NO_SCHOOL |= {f"knowledge.{t}" for t in ("book", "passage", "kset", "set_book", "attached")}  # module 4: UAvatar's own knowledge base. Only the role school_knowledge writes; a school reads approved rows, never another school's (owner_school), through row level security
NO_SCHOOL |= {"professions.profession"}  # module 13: a profession by settings belongs to UAvatar and holds nobody's data (13.7); a visitor only reads those that are ready (policy)
NO_SCHOOL |= {"professions.visit"}  # module 13: the demo class of a visitor has no school and no person (13.6); only the role school_visitor of the open calls writes it, totals only
NO_SCHOOL |= {f"machines.{t}" for t in ("state", "day", "alarm", "taken_in")}  # module 15: the servers, GPUs and alarms of UAvatar itself. Only the role school_machines reads them; a school has no right on them at all (school/modules/machines/tests)
NO_SCHOOL |= {"safety.platform_keep", "safety.platform_refused", "safety.platform_log_end"}  # module 14: UAvatar's own numbers of days, refused calls and the end of its log; only school_platform reads them
NO_SCHOOL |= {"library.ours"}  # the knowledge base: UAvatar's own folders and files. Only school_platform writes them; a school reads what is shared, through row level security
NO_SCHOOL |= {"studio.ours", "studio.ours_request"}  # the studio: avatars that UAvatar's own people make, and their requests; only school_platform has them, no school sees them
NO_SCHOOL |= {"um.staff", "um.access", "um.language"}  # module um: UAvatar's own people, the menus for all schools together and the languages to come. Only school_platform writes them; a school reads only the menus of its own people
NO_SCHOOL |= {"safety.incident"}  # module 14: UAvatar's own list of incidents; one can touch a single school, all of them or none (school_id may be empty). Only school_platform has it, a school has no right on it at all (school/modules/safety/tests/test_care.py)
NO_SCHOOL |= {"safety.platform_log_start", "safety.started"}  # module 14: where UAvatar's own log begins, and with what the service started; only school_platform reads them
NO_SCHOOL |= {"classroom.ticket"}  # module 2: a ticket for the live line, for 30 seconds. Who comes with it is nobody yet, so only the door touches it, as people.session (school/modules/classroom/tests/test_rooms.py)
NO_SCHOOL |= {"machines.place_rule"}  # module 15: the switch and the limits for graphics cards, of the operator alone; only the role school_machines (school/modules/machines/tests/test_places.py)
NO_SCHOOL |= {"core.task", "core.keeper"}  # what the keeper (school/keeper.py) is asked for and did: of the whole service, no school; only school_platform reads them
MADE_BY_POSTGRES = ("pg_catalog", "information_schema", "public", "pg_toast")


def tables(c) -> list[dict]:
    return c.execute("""select n.nspname || '.' || c.relname as name, c.relrowsecurity as wall, c.oid,
                               exists (select from pg_attribute a where a.attrelid = c.oid and a.attname = 'school_id' and a.attnotnull) as has_school
                        from pg_class c join pg_namespace n on n.oid = c.relnamespace where c.relkind in ('r', 'p') and n.nspname <> all(%s) order by 1""", (list(MADE_BY_POSTGRES),)).fetchall()


def test_every_table_has_the_wall():
    with db.pool().connection() as c:
        for t in tables(c):
            if t["name"] not in NO_SCHOOL:
                assert t["has_school"], f"{t['name']} has no column school_id uuid not null"
                assert t["wall"], f"{t['name']}: write select core.protect('{t['name']}'); under the table"


def test_nothing_points_into_another_school(haifa, bergen):
    with db.pool().connection() as c:
        plain = c.execute("""select k.conrelid::regclass::text as t, k.confrelid::regclass::text as other from pg_constraint k join pg_namespace n on n.oid = k.connamespace
                             where k.contype = 'f' and n.nspname <> all(%s) and cardinality(k.conkey) = 1 and k.confrelid <> 'core.school'::regclass
                             and exists (select from pg_attribute a where a.attrelid = k.confrelid and a.attname = 'school_id')""", (list(MADE_BY_POSTGRES),)).fetchall()
    assert not plain, f"{plain}: use core.link instead of references"
    with db.school(bergen) as c:
        strange = c.execute("select id from core.class limit 1").fetchone()["id"]
    with pytest.raises(psycopg.errors.ForeignKeyViolation), db.school(haifa) as c:
        c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (strange, haifa.id, haifa.school_id))


def test_a_deleted_person_is_gone_everywhere(haifa):
    with pytest.raises(ZeroDivisionError), db.school(haifa) as c:
        who = c.execute("select person_id from core.event where kind = 'answer.given' limit 1").fetchone()["person_id"]
        c.execute("delete from core.person where id = %s", (who,))
        assert c.execute("select count(*) as n from core.event where person_id = %s", (who,)).fetchone()["n"] == 0
        assert c.execute("select count(*) as n from core.tombstone where row_id = %s", (who,)).fetchone()["n"] == 1
        raise ZeroDivisionError  # puts everything back


def test_a_school_never_sees_a_row_of_another(haifa, bergen):
    with db.pool().connection() as c:
        every = [t["name"] for t in tables(c) if t["has_school"]]
    for me, other in ((haifa, bergen), (bergen, haifa)):
        with db.school(me) as c:
            for name in every:
                try:
                    with c.transaction():
                        rows = c.execute(f"select count(*) as n from {name} where school_id = %s", (other.school_id,)).fetchone()["n"]
                except psycopg.errors.InsufficientPrivilege:
                    continue  # a table that the service may not read at all
                assert rows == 0, name
            assert c.execute("select count(*) as n from core.school").fetchone()["n"] == 1
            assert c.execute("select count(*) as n from core.person").fetchone()["n"] == 18


def test_a_school_cannot_write_into_another(haifa, bergen):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("insert into core.subject (school_id, code, name) values (%s, 'x', 'x')", (bergen.school_id,))
    with db.school(haifa) as c:
        assert c.execute("update core.person set shown_name = 'x' where school_id = %s", (bergen.school_id,)).rowcount == 0
        assert c.execute("delete from core.class where school_id = %s", (bergen.school_id,)).rowcount == 0


def test_without_a_school_nothing_is_seen():
    with db._as("school_app") as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == 0


def test_the_platform_sees_schools_but_no_student():
    with db.platform() as c:
        assert c.execute("select count(*) as n from core.school").fetchone()["n"] >= 2  # a third one, when the tests of a module have run before
    for table in ("core.person", "core.event", "core.lesson", "core.audit"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
            c.execute(f"select * from {table}")


def test_ids(haifa):
    with db.school(haifa) as c:
        found = [r["uid"] for r in c.execute("select uid from core.person union all select uid from core.class union all select uid from core.avatar").fetchall()]
    assert len(set(found)) == len(found) == 21 and all(ids.tidy(u) == u for u in found)
    one = found[0]
    assert ids.tidy(one.lower().replace("-", " ")) == one
    wrong = sum(ids.tidy(one[:i] + s + one[i + 1:]) != "" for i in (2, 3, 4, 5, 7, 8, 9) for s in ids.SIGNS if s != one[i])
    assert wrong <= 7, "a single wrong sign has to be noticed nearly always"


def test_an_id_never_changes(haifa):
    with pytest.raises(psycopg.errors.RaiseException), db.school(haifa) as c:
        c.execute("update core.person set uid = 'S-0000-0000' where id = %s", (haifa.id,))


def test_events_only_grow(haifa):
    with db.school(haifa) as c:
        student = c.execute("select id from core.person where kind = 'student' limit 1").fetchone()["id"]
        given = str(uuid.uuid4())
        for _ in range(2):  # a classroom box may send the same one twice
            assert events.record(c, haifa, "hand.raised", person=student, data={"seen_by": "student", "sure": 1}, id=given) == given
        assert c.execute("select count(*) as n from core.event where id = %s", (given,)).fetchone()["n"] == 1
        with pytest.raises(ValueError, match="needs"):
            events.record(c, haifa, "hand.raised", person=student)
        with pytest.raises(ValueError, match="no kind"):
            events.record(c, haifa, "hand.waved")
    for change in ("update core.event set kind = 'a.b'", "delete from core.event", "update core.audit set what = 'a.b'", "delete from core.audit"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
            c.execute(change)


def test_the_audit_log_shows_a_change(haifa):
    with db.school(haifa) as c:
        for i in range(3):
            events.audit(c, haifa, "practice.done", str(i), step=i)
    check = """select count(*) as n from (select a.*, lag(hash, 1, '') over (order by n) as real_before from core.audit a where school_id = %s) a
               where a.before_hash <> a.real_before or a.hash <> core.audit_hash(row(a.id, a.school_id, a.n, a.at, a.person_id, a.what, a.target, a.detail, a.before_hash, a.hash, a.changed_at)::core.audit)"""
    with db.pool().connection() as c:
        assert c.execute(check, (haifa.school_id,)).fetchone()["n"] == 0
        with pytest.raises(ZeroDivisionError), c.transaction():
            c.execute("update core.audit set target = 'somebody else' where school_id = %s and n = 2", (haifa.school_id,))
            assert c.execute(check, (haifa.school_id,)).fetchone()["n"] == 1
            raise ZeroDivisionError  # puts it back


def test_the_people_of_uavatar_have_a_log_of_their_own():
    me = by_email("platform@uavatar.example")
    with db.platform() as c:
        for i in range(2):
            events.audit(c, me, "practice.done", str(i), step=i)
        rows = c.execute("select n, what, before_hash, hash, core.platform_audit_hash(a) as real from core.platform_audit a order by n desc limit 2").fetchall()
    assert rows[0]["before_hash"] == rows[1]["hash"] and all(r["hash"] == r["real"] for r in rows)
    for change in ("update core.platform_audit set what = 'a.b'", "delete from core.platform_audit"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
            c.execute(change)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(by_email("admin@haifa.example")) as c:
        c.execute("select * from core.platform_audit")


def test_a_deletion_is_noted_for_the_classroom_boxes(haifa):
    with db.school(haifa) as c:
        gone = c.execute("insert into core.subject (school_id, code, name) values (%s, 'gone', 'Gone') returning id", (haifa.school_id,)).fetchone()["id"]
        c.execute("delete from core.subject where id = %s", (gone,))
        assert c.execute("select of_table from core.tombstone where row_id = %s", (gone,)).fetchone()["of_table"] == "core.subject"


def test_who_may_ask(client, as_):
    assert client.get("/health").json()["ok"]
    no = client.get("/me")
    assert no.status_code == 401 and no.json()["code"] == "sign_in"
    me = client.get("/me", headers=as_("teacher@haifa")).json()
    assert me["roles"] == ["teacher"] and me["positions"] == ["class_in_charge"] and me["uid"].startswith("T-")
    assert me["school"] == "Haifa Practice School" and me["practice"] is True, "every page says whose school it is, and that it is practice"
    of_uavatar = client.get("/me", headers=as_("platform@uavatar")).json()
    assert of_uavatar["roles"] == ["platform_admin"] and of_uavatar["school"] == ""
    assert client.get("/me", headers=as_("nobody@haifa")).status_code == 401


def test_a_server_has_no_stand_ins(client, as_, monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert client.get("/me", headers=as_("admin@haifa")).status_code == 401


def test_another_website_cannot_change_anything(client, as_):
    headers = as_("admin@haifa")
    assert client.post("/health", headers=headers | {"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/health", headers=headers | {"Origin": "http://testserver"}).status_code == 405
    answer = client.get("/health")
    assert answer.headers["cache-control"] == "no-store" and client.get("/nothing").json()["say"] == "There is no such call."


def test_every_call_of_a_module_asks_who_it_is():
    """Without a sign-in a module may answer only what stands here."""
    open_calls = {("GET", "/health")}
    from fastapi.testclient import TestClient
    client = TestClient(application(), raise_server_exceptions=False)
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        for method in methods:
            if (method.upper(), path) not in open_calls and not methods[method].get("x-open"):
                call = path
                for part in methods[method].get("parameters", []):
                    call = call.replace("{%s}" % part["name"], str(uuid.UUID(int=0)))
                assert client.request(method, call, json={}).status_code == 401, f"{method.upper()} {path} answers without a sign-in. Use need(...), or openapi_extra={{'x-open': True}} with a reason"


def test_the_practice_schools(haifa):
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.event where kind = 'answer.given'").fetchone()["n"] == 42
        assert c.execute("select state from core.lesson order by id limit 1").fetchone()["state"] == "approved"  # the one of demo.py; other tests may have added some
    assert by_email("student1@bergen.example").roles == {"student"} and isinstance(names(), list)


def test_who_sees_whom_inside_a_school():
    def seen(who):
        me = by_email(f"{who}@haifa.example")
        with db.school(me) as c:
            return rights.classes(c, me), rights.students(c, me)
    (teacher, hers), (teacher2, his), (admin, every), (student, only), (parent, child), (trustee, none) = (seen(w) for w in ("teacher", "teacher2", "admin", "student1", "parent", "trustee"))
    assert len(admin) == 2 and len(every) == 12
    assert len(teacher) == 2 and len(hers) == 12, "in charge of both"
    assert len(teacher2) == 1 and len(his) == 4
    assert len(student) == 1 and only == {by_email("student1@haifa.example").id} == child
    assert parent == trustee == none == set()
    me = by_email("teacher2@haifa.example")
    with db.school(me) as c, pytest.raises(Refused):
        rights.sees_student(c, me, only.pop())


def test_a_stand_in_only_in_practice(monkeypatch):
    from school.offers import ask
    assert ask("nobody.nothing", 1, stand_in="until then") == "until then" == ask("pattern.nothing", stand_in="until then")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with pytest.raises(RuntimeError):
        ask("nobody.nothing", stand_in=True)


def test_a_database_that_ran_the_first_text_goes_on():
    """0001_core.sql once made the extension `vector`, whose library ends the database on a processor without AVX-512. Nobody used it, so the line is gone; who has it keeps it."""
    name = "school/core/migrations/0001_core.sql"
    now = (REPO / name).read_text("utf-8").replace("\r\n", "\n")
    first = now.replace("create schema core;\n", "create extension if not exists vector;\ncreate schema core;\n", 1)
    assert hashlib.sha256(first.encode()).hexdigest() == db.FIRST_TEXT[name], "that line is all that may differ. A correction is a new file"
    mark = lambda c, value: c.execute("update public.migration set hash = %s where file = %s", (value, name))
    with psycopg.connect(db.owner(), autocommit=True) as c:
        try:
            mark(c, db.FIRST_TEXT[name])
            assert db.migrate() == []
            mark(c, "another text")
            with pytest.raises(RuntimeError, match="was changed after it had run"):
                db.migrate()
        finally:
            mark(c, hashlib.sha256(now.encode()).hexdigest())
    assert not [f.name for f in db.files() if "create extension" in f.read_text("utf-8").lower()], "an extension has to run on every processor: docs/school/PACKAGES.md"


def test_what_the_database_cannot_keep_is_wrong_input(client, as_):
    """PostgreSQL keeps no NUL byte in a text (found by the attack test of module 14, F1): the answer says that the input is wrong, never that the service made a mistake."""
    group = client.get("/pattern/classes", headers=as_("teacher@haifa")).json()[0]["id"]
    answer = client.post("/pattern/notices", headers=as_("teacher@haifa"), json={"text": "a\x00b", "class_id": group})
    assert answer.status_code == 422 and answer.json()["code"] == "wrong_input", answer.text
    assert client.post("/people/sign-in", json={"login": "a\x00b", "password": "x"}).status_code < 500


def test_a_refused_call_is_told_and_stays_refused(client, as_):
    """people.NO_RIGHT: who asked, how and for what, with the address as the service writes it. A mistake of a listener never opens a door."""
    from school import people
    told = []

    def broken(*_):
        raise RuntimeError("the counting is broken")

    people.NO_RIGHT[:0] = [broken, lambda *what: told.append(what)]
    try:
        assert client.post("/pattern/notices", json={}, headers=as_("student1@haifa")).status_code == 403
        assert client.post("/pattern/notices", json={}).status_code == 401
        assert client.get("/me", headers=as_("student1@haifa")).status_code == 200
    finally:
        del people.NO_RIGHT[:2]
    assert [(me.uid, method, path) for me, method, path in told] == [(by_email("student1@haifa.example").uid, "POST", "/pattern/notices")]
