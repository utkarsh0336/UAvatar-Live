"""Task 3.1: the wall between schools, attacked. Each test is one try to get behind it, as a stranger would: read, write, point to and guess rows of the other school,
as a teacher, as the platform, with a manipulated setting, through a function, through an error message. They look at the tables of ALL modules, so a new table is attacked too.
"""
from __future__ import annotations

import uuid

import psycopg
import pytest

from school import db

SYSTEM = ("pg_catalog", "information_schema", "public", "pg_toast")


def protected(c) -> list[str]:
    """Every table with data of a school, in every module."""
    return [r["name"] for r in c.execute("""select n.nspname || '.' || c.relname as name from pg_class c join pg_namespace n on n.oid = c.relnamespace
                                            where c.relkind in ('r', 'p') and n.nspname <> all(%s)
                                            and exists (select from pg_attribute a where a.attrelid = c.oid and a.attname = 'school_id' and a.attnotnull) order by 1""",
                                         (list(SYSTEM),)).fetchall()]


def test_a_school_cannot_change_or_delete_a_row_of_another(haifa, bergen):
    with db.pool().connection() as c:
        every = protected(c)
    for me, other in ((haifa, bergen), (bergen, haifa)):
        for name in every:
            with db.school(me) as c:
                for change in (f"update {name} set school_id = school_id where school_id = %s", f"delete from {name} where school_id = %s"):
                    try:
                        with c.transaction():
                            assert c.execute(change, (other.school_id,)).rowcount == 0, f"{name}: {change}"
                    except psycopg.errors.InsufficientPrivilege:
                        pass  # a table that may only grow, or that the service may not change at all


def test_a_school_cannot_move_its_rows_into_another(haifa, bergen):
    """For every table of every module that has a row: setting school_id to the other school is refused."""
    with db.pool().connection() as c:
        every = protected(c)
    tried = 0
    with db.school(haifa) as c:
        for name in every:
            try:
                with c.transaction():
                    row = c.execute(f"select id from {name} limit 1").fetchone()
            except (psycopg.errors.InsufficientPrivilege, psycopg.errors.UndefinedColumn):
                continue  # core.tombstone has no id, and the service may only read it
            if not row:
                continue
            with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
                c.execute(f"update {name} set school_id = %s where id = %s", (bergen.school_id, row["id"]))
            tried += 1
    assert tried >= 10


def test_a_school_cannot_point_to_a_row_of_another(haifa, bergen):
    """core.link: a class, a person or a subject of the other school cannot be named, and the answer is the same as for an id that does not exist."""
    with db.school(bergen) as c:
        strange = {r["k"]: r["id"] for r in c.execute("select 'class' as k, id from core.class union all select 'subject', id from core.subject union all select 'person', id from core.person").fetchall()}
    tries = [("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", lambda x: (x, haifa.id, haifa.school_id), "class"),
             ("insert into core.teaches (class_id, subject_id, person_id, school_id) select id, %s, %s, school_id from core.class limit 1", lambda x: (x, haifa.id), "subject"),
             ("insert into core.guardian_of (guardian_id, student_id, school_id) values (%s, %s, %s)", lambda x: (x, haifa.id, haifa.school_id), "person")]
    for sql, values, kind in tries:
        errors = []
        for target in (strange[kind], uuid.uuid4()):
            with pytest.raises(psycopg.errors.ForeignKeyViolation) as no, db.school(haifa) as c:
                c.execute(sql, values(target))
            errors.append(no.value.diag.constraint_name)
        assert errors[0] == errors[1], "another school's row is refused like one that does not exist"


def test_the_service_cannot_switch_the_wall_off(haifa):
    for attack in ("alter table core.person disable row level security", "alter table core.person no force row level security", "drop policy own_school on core.person",
                   "create policy everything on core.person for select to school_app using (true)", "grant school_platform to school_app",
                   "select core.protect('core.person')", "create table core.mine (id uuid)", "create function core.this_school() returns uuid language sql as 'select null::uuid'",
                   "alter function core.this_school() rename to old"):
        with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.DuplicateObject)), db.school(haifa) as c:
            c.execute(attack)


def test_a_wrong_school_setting_shows_nothing_or_fails():
    with db._as("school_app", str(uuid.uuid4())) as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == 0, "a school that does not exist"
    with pytest.raises(psycopg.errors.InvalidTextRepresentation), db._as("school_app", "' or true --") as c:
        c.execute("select count(*) from core.person")


def test_the_platform_and_the_door_see_no_school_data():
    """The platform sees schools, never a person or what a person did. The door sees who may sign in, and nothing else."""
    for table in ("core.person", "core.role", "core.guardian_of", "core.class_student", "core.event", "core.audit", "core.lesson", "core.session", "people.secret"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
            c.execute(f"select * from {table} limit 1")
    for table in ("core.event", "core.audit", "core.lesson", "core.session", "core.class", "core.class_student", "core.guardian_of"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.door() as c:
            c.execute(f"select * from {table} limit 1")
    for change in ("update core.person set shown_name = 'x'", "delete from core.role", "insert into core.school (name, country) values ('x', 'IL')"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.door() as c:
            c.execute(change)


def test_no_view_and_no_function_looks_behind_the_wall():
    """A view runs with the rights of its owner, who sees all schools, unless it says security_invoker. A function with the rights of its owner needs a fixed search_path,
    or a stranger's function with the same name is called inside it."""
    with db.pool().connection() as c:
        views = c.execute("""select n.nspname || '.' || c.relname as name from pg_class c join pg_namespace n on n.oid = c.relnamespace
                             where c.relkind in ('v', 'm') and n.nspname <> all(%s) and not coalesce(c.reloptions @> '{security_invoker=true}', false)
                             and (has_table_privilege('school_app', c.oid, 'select') or has_table_privilege('school_platform', c.oid, 'select'))""", (list(SYSTEM),)).fetchall()
        assert not views, f"{views}: create view ... with (security_invoker = true)"
        functions = c.execute("""select p.oid::regprocedure::text as name from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                                 where p.prosecdef and n.nspname <> all(%s) and not exists (select from unnest(p.proconfig) s where s like 'search_path=%%')""", (list(SYSTEM),)).fetchall()
        assert not functions, f"{functions}: security definer needs set search_path = ..., pg_temp"


def test_an_error_tells_nothing_about_another_school(client, as_, bergen):
    """An id of the other school is answered exactly like an id that does not exist, and a mistake of the service shows no SQL."""
    with db.school(bergen) as c:
        strange = str(c.execute("select id from core.class limit 1").fetchone()["id"])
    answers = [client.post("/pattern/notices", headers=as_("teacher@haifa"), json={"class_id": x, "text": "x"}) for x in (strange, str(uuid.uuid4()))]
    assert answers[0].status_code == answers[1].status_code == 404 and answers[0].json() == answers[1].json()
    assert strange not in answers[0].text

