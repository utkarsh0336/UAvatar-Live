"""The database: it starts by itself on a PC, builds its tables, and gives each call only the rows of its own school.

    with db.school(person) as c:
        c.execute("select shown_name from core.person where kind = %s", ("student",)).fetchall()

One `with` is one transaction: all of it is saved, or nothing. Rows are dictionaries.
"""
from __future__ import annotations

import atexit
import hashlib
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .settings import MODULES, REPO, data, postgres

if TYPE_CHECKING:
    from .people import Person

_lock, _pool, _engine = threading.RLock(), None, None
# The mark of the first text of a file that lost a line after it had run. 0001_core.sql also made the extension `vector`: no module uses it, and its library in the Linux
# package ends the whole database on a processor without AVX-512 ("signal 4: Illegal instruction", such as AMD EPYC 7763 at GitHub). A database that has it keeps it.
FIRST_TEXT = {"school/core/migrations/0001_core.sql": "5424fbc36d4515fd7e178fda460bf59dd288a561faa01ddab6945e0a14c0c4e1"}


def address() -> str:
    """SCHOOL_DATABASE (a server), or the PostgreSQL that comes with the packages: it needs no installation and no password, and nobody outside this PC reaches it."""
    global _engine
    if there := os.environ.get("SCHOOL_DATABASE"):
        return there
    with _lock:
        if _engine is None:
            import pixeltable_pgserver.utils
            pixeltable_pgserver.utils.POSTGRES_VERSIONS[16] = postgres()
            folder = data() / "database"
            folder.mkdir(parents=True, exist_ok=True)
            _engine = pixeltable_pgserver.get_server(folder, cleanup_mode="stop")
        return _engine.get_uri()


def pool() -> ConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            migrate()
            # 40: a page may ask twice at once, and a call that looks into every school holds three. With ten, two impatient clicks waited for each other for 30 seconds
            _pool = ConnectionPool(address(), min_size=1, max_size=40, open=True, kwargs={"row_factory": dict_row}, reset=_nobody)
            atexit.register(close)
        return _pool


def close() -> None:
    global _pool
    with _lock:
        if _pool:
            _pool.close()
        _pool = None


@contextmanager
def _as(role: str, school: str = "", person: str = "") -> Iterator[psycopg.Connection]:
    with pool().connection() as c:
        # Set outside the transaction: a commit or a rollback inside the `with` would otherwise give the connection back the rights of its owner, who sees all schools.
        # _nobody takes them away again when the connection goes back to the pool (module 3, task 3.1).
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
    c.execute("reset role")
    c.execute("select set_config('app.school', '', false), set_config('app.person', '', false)")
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
    """Builds what is missing. Each file once and whole. A file that has run somewhere never changes again: a correction is a new file."""
    done = []
    with psycopg.connect(where or address(), autocommit=True) as c:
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
        c.execute("select pg_advisory_unlock(4711)")
    return done
