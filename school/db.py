"""The database: it starts by itself on a PC, builds its tables, and gives each call only the rows of its own school.

    with db.school(person) as c:
        c.execute("select shown_name from core.person where kind = %s", ("student",)).fetchall()

One `with` is one transaction: all of it is saved, or nothing. Rows are dictionaries.

Two logins (fault F2, docs/school/security/faults.md). The service comes in as `school_service`, which owns nothing, has no right of its own and can only put on the roles
below: whatever SQL ever ran there, it could not become the owner. The owner's login builds the tables, makes the copies and gives the tests their look behind the walls:
`migrate()`, `owner()` and `pool()`. A server names both addresses (SCHOOL_DATABASE, SCHOOL_DATABASE_OWNER) and gives the second one to the keeper only, never to the service.
"""
from __future__ import annotations

import atexit
import hashlib
import os
import re
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .settings import MODULES, REPO, data, postgres

if TYPE_CHECKING:
    from .people import Person

_lock, _pool, _front, _engine = threading.RLock(), None, None, None
SERVICE = "school_service"  # the login of the service. Its roles are those of the migrations: every role school_... that cannot log in itself
# The mark of the first text of a file that lost a line after it had run. 0001_core.sql also made the extension `vector`: no module uses it, and its library in the Linux
# package ends the whole database on a processor without AVX-512 ("signal 4: Illegal instruction", such as AMD EPYC 7763 at GitHub). A database that has it keeps it.
FIRST_TEXT = {"school/core/migrations/0001_core.sql": "5424fbc36d4515fd7e178fda460bf59dd288a561faa01ddab6945e0a14c0c4e1"}


def opened(folder: Path) -> Path:
    """The folder for a new database, made so that PostgreSQL gets into it. On Windows it gives up the rights of an administrator before it begins; in a folder that only administrators
    may open (tempfile makes such ones, when an administrator runs this) it then fails with "exit status 1". So this account gets its own line, for this folder and nothing above it."""
    with suppress(PermissionError):  # it is there, and we may not even look at it yet
        folder.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        quiet = {"capture_output": True, "text": True, "creationflags": subprocess.CREATE_NO_WINDOW}
        me = re.search(r"S-1-[\d-]+", subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], **quiet).stdout)
        if me:
            subprocess.run(["icacls", str(folder), "/grant", f"*{me[0]}:(OI)(CI)F", "/Q"], **quiet)
    return folder


def owner() -> str:
    """The address with the login that owns the tables: SCHOOL_DATABASE_OWNER (a server), or the PostgreSQL that comes with the packages: it needs no installation and no
    password, and nobody outside this PC reaches it. Only for building, copying and the tests, never for a call."""
    global _engine
    if there := os.environ.get("SCHOOL_DATABASE_OWNER"):
        return there
    if os.environ.get("SCHOOL_DATABASE"):
        raise RuntimeError("This program has only the login of the service. What builds or copies the database needs SCHOOL_DATABASE_OWNER too (docs/school/security/SERVER.md).")
    with _lock:
        if _engine is None:
            import pixeltable_pgserver.utils
            pixeltable_pgserver.utils.POSTGRES_VERSIONS[16] = postgres()
            folder = data() / "database"
            if not (folder / "PG_VERSION").exists():
                opened(folder)
            _engine = pixeltable_pgserver.get_server(folder, cleanup_mode="stop")
        return _engine.get_uri()


def address() -> str:
    """The address with the login of the service: SCHOOL_DATABASE, or the database of this PC."""
    return os.environ.get("SCHOOL_DATABASE") or make_conninfo(owner(), user=SERVICE)


def _has_owner() -> bool:
    return bool(os.environ.get("SCHOOL_DATABASE_OWNER")) or not os.environ.get("SCHOOL_DATABASE")


def _open(where: str) -> ConnectionPool:
    # 40: a page may ask twice at once, and a call that looks into every school holds three. With ten, two impatient clicks waited for each other for 30 seconds
    atexit.register(close)
    return ConnectionPool(where, min_size=1, max_size=40, open=True, kwargs={"row_factory": dict_row}, reset=_nobody)


def pool() -> ConnectionPool:
    """The lines of the owner, who sees everything: for practice data, commands and tests. The service itself never takes one (front)."""
    global _pool
    with _lock:
        if _pool is None:
            migrate()
            _pool = _open(owner())
        return _pool


def front() -> ConnectionPool:
    """The lines of the service."""
    global _front
    with _lock:
        if _front is None:
            if _has_owner():
                migrate()
            _not_the_owner()
            _front = _open(address())
        return _front


def _not_the_owner() -> None:
    """The service does not start with a login that could get past the walls, and not in front of tables that are older than its code."""
    with psycopg.connect(address(), autocommit=True) as c:
        strong, owns = c.execute("""select rolsuper or rolbypassrls or rolcreaterole, exists (select from pg_class k join pg_namespace n on n.oid = k.relnamespace
                                           where n.nspname = 'core' and pg_has_role(current_user, k.relowner, 'member')) from pg_roles where rolname = current_user""").fetchone()
        if strong or owns:
            raise RuntimeError("SCHOOL_DATABASE logs in as the owner of the database. The service needs the login that owns nothing (docs/school/security/SERVER.md).")
        ran = {f for (f,) in c.execute("select file from public.migration").fetchall()} if c.execute("select has_table_privilege('public.migration', 'select')").fetchone()[0] else set()
    if missing := [f.name for f in files() if f.relative_to(REPO).as_posix() not in ran]:
        raise RuntimeError(f"The database is older than this program ({len(missing)} files have not run, the first is {missing[0]}). First run: python -m school migrate")


def close() -> None:
    global _pool, _front
    with _lock:
        for lines in (_front, _pool):
            if lines:
                lines.close()
        _pool = _front = None


@contextmanager
def _as(role: str, school: str = "", person: str = "") -> Iterator[psycopg.Connection]:
    with front().connection() as c:
        # Set outside the transaction: a commit or a rollback inside the `with` would otherwise take the role away from the connection (module 3, task 3.1).
        # _nobody takes them away again when the connection goes back to the pool.
        c.autocommit = True
        c.execute("select set_config('role', %s, false), set_config('app.school', %s, false), set_config('app.person', %s, false)", (role, school, person))
        c.autocommit = False
        # Begun at once, so that the whole `with` is one transaction: a module's `with c.transaction()` inside is a savepoint, everything or nothing.
        # Without it the first such block was the transaction itself and committed at its own end (a preview of module 18 kept its rows).
        c.execute("select 1")
        yield c


def _nobody(c: psycopg.Connection) -> None:
    """Every connection that comes back to the pool is nobody again: no role, no school, no person."""
    c.autocommit = True
    c.execute("reset role; select set_config('app.school', '', false), set_config('app.person', '', false)")  # one trip instead of two, after every `with`
    c.autocommit = False


@contextmanager
def school(person: Person) -> Iterator[psycopg.Connection]:
    """Only the rows of this person's school. What a role may see within the school is the task of the module: see people.need()."""
    with _as("school_app", str(person.school_id), str(person.id)) as c:
        yield c


@contextmanager
def school_by_id(school_id: str) -> Iterator[psycopg.Connection]:
    """For work without a person, such as a nightly report. Never with an id that came from outside."""
    with _as("school_app", str(school_id)) as c:
        yield c


@contextmanager
def platform() -> Iterator[psycopg.Connection]:
    """For the people of UAvatar: schools, licences, usage. No student, no result."""
    with _as("school_platform") as c:
        yield c


@contextmanager
def visitor() -> Iterator[psycopg.Connection]:
    """For the open calls, which nobody has to sign in for (module 13, the demo class): only the tables that a migration gave to school_visitor. No school, no person."""
    with _as("school_visitor") as c:
        yield c


@contextmanager
def door() -> Iterator[psycopg.Connection]:
    """Only to find out who signs in: it reads people and roles of all schools, and nothing else."""
    with _as("school_door") as c:
        yield c


def files() -> list[Path]:
    """core first, then the files of all modules in the order of their names: 2026-12-28_1430_quiz.sql."""
    own = sorted(MODULES.glob("*/migrations/*.sql"), key=lambda f: f.name)
    return [*sorted((REPO / "school/core/migrations").glob("*.sql")), *own]


def migrate(where: str = "") -> list[str]:
    """Builds what is missing, with the login of the owner. Each file once and whole. A file that has run somewhere never changes again: a correction is a new file."""
    done = []
    with psycopg.connect(where or owner(), autocommit=True) as c:
        c.execute("select pg_advisory_lock(4711)")
        c.execute("create table if not exists public.migration (file text primary key, hash text not null, at timestamptz not null default now())")
        ran = dict(c.execute("select file, hash from public.migration").fetchall())
        for file in files():
            name, sql = file.relative_to(REPO).as_posix(), file.read_text("utf-8")
            mark = hashlib.sha256(sql.replace("\r\n", "\n").encode()).hexdigest()
            if name in ran:
                if ran[name] not in (mark, FIRST_TEXT.get(name)):
                    raise RuntimeError(f"{name} was changed after it had run. Undo that and write a new file. Only your own test database: python -m school fresh")
                continue
            with c.transaction():
                c.execute(sql)
                c.execute("insert into public.migration (file, hash) values (%s, %s)", (name, mark))
            done.append(name)
        _let_the_service_in(c, "" if where else os.environ.get("SCHOOL_DATABASE", ""))
        c.execute("select pg_advisory_unlock(4711)")
    return done


def _let_the_service_in(c: psycopg.Connection, service: str) -> None:
    """The login of the service, after every building: a role that a new file made is its role too. It inherits nothing: a right comes only with the role it has put on.
    `service`: the address of a server, from which the name and the password are taken; the password goes to the database as its SCRAM hash, never in plain words."""
    said = conninfo_to_dict(service) if service else {}
    name, password = str(said.get("user") or SERVICE), str(said.get("password") or "")
    there = c.execute("select rolcanlogin, rolsuper or rolbypassrls or rolcreaterole or rolcreatedb or rolinherit from pg_roles where rolname = %s", (name,)).fetchone()
    who = sql.Identifier(name)
    if not there:
        c.execute(sql.SQL("create role {} login noinherit").format(who))
    elif not there[0] or there[1]:
        raise RuntimeError(f"The role {name} is not a plain login of the service (login, noinherit, nothing else). See docs/school/security/SERVER.md.")
    if password:
        hashed = c.pgconn.encrypt_password(password.encode(), name.encode(), b"scram-sha-256").decode()
        c.execute(sql.SQL("alter role {} password {}").format(who, sql.Literal(hashed)))
    for (role,) in c.execute("""select r.rolname from pg_roles r where r.rolname like 'school\\_%%' and not r.rolcanlogin and not r.rolsuper and not r.rolbypassrls
                                and not exists (select from pg_auth_members m join pg_roles a on a.oid = m.member where m.roleid = r.oid and a.rolname = %s and m.set_option)""", (name,)).fetchall():
        c.execute(sql.SQL("grant {} to {} with inherit false, set true").format(sql.Identifier(role), who))
    c.execute(sql.SQL("grant select on public.migration to {}").format(who))  # so that it can say that its tables are too old
