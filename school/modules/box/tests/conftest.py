"""A box beside the centre, in one test: two databases of one PostgreSQL. What the box does, it does with its own database; what it asks the centre goes through the calls of the service."""
from __future__ import annotations

import hashlib
from contextlib import contextmanager

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from school import db
from school.app import application
from school.boxed import seal, sync


class Cut(httpx.TransportError):
    pass


class Line:
    """The line between a box and the centre: it can be cut, before the centre hears anything or after it has saved and before the answer is back."""

    def __init__(self, test: Box, secret: str) -> None:
        self.test, self.head, self.cut, self.calls = test, {"X-Box-Key": secret}, lambda n, path: "", 0

    def _go(self, method: str, path: str, **more):  # noqa: ANN202
        self.calls += 1
        how = self.cut(self.calls, path)
        if how == "before":
            raise Cut("no line")
        with self.test.at_the_centre():
            answer = self.test.centre.request(method, path, headers=self.head | (more.pop("headers", None) or {}), **more)
        if how == "after":
            raise Cut("the answer did not come back")
        return answer

    def post(self, path: str, json: dict):  # noqa: ANN201
        return self._go("POST", path, json=json)

    def get(self, path: str):  # noqa: ANN201
        return self._go("GET", path)

    @contextmanager
    def stream(self, method: str, path: str, params: dict, headers: dict):  # noqa: ANN201
        yield self._go(method, path, params=params, headers=headers)


class Box:
    """One box with a database of its own. `with box.here():` whatever asks the database then asks that of the box."""

    def __init__(self, client: TestClient, folder, name: str) -> None:  # noqa: ANN001
        self.centre, self.home = TestClient(client.app, raise_server_exceptions=True), (db.pool(), db.front())  # a mistake in the code of the centre stops the test
        address = db.owner()
        with psycopg.connect(address, autocommit=True) as c:
            c.execute(f"drop database if exists {name}")
            c.execute(f"create database {name}")
        self.address, self.name, self.folder = make_conninfo(address, dbname=name), name, folder
        db.migrate(self.address)
        self.pool, self.front = (ConnectionPool(where, min_size=1, max_size=20, open=True, kwargs={"row_factory": dict_row}, reset=db._nobody)
                                 for where in (self.address, make_conninfo(self.address, user=db.SERVICE)))
        self.client = TestClient(application(), raise_server_exceptions=False)
        self.key = seal.Key.new(folder / "key")
        self.sync: sync.Sync | None = None
        self.line: Line | None = None

    def join(self, code: str) -> dict:
        secret = f"secret-of-{self.name}-{'x' * 20}"
        said = self.centre.post("/box/centre/join", json={"code": code, "key_hash": hashlib.sha256(secret.encode()).hexdigest()})
        assert said.status_code == 200, said.text
        self.line = Line(self, f"{said.json()['uid']}.{secret}")
        centre = sync.Centre("http://127.0.0.1")
        centre.http = self.line
        self.sync = sync.Sync(centre, self.folder, self.key)
        with self.here():
            sync.prepare(said.json()["name"], said.json()["school"])
        return said.json()

    @contextmanager
    def here(self):  # noqa: ANN201
        before, (db._pool, db._front) = (db._pool, db._front), (self.pool, self.front)
        try:
            yield self
        finally:
            db._pool, db._front = before

    @contextmanager
    def at_the_centre(self):  # noqa: ANN201
        before, (db._pool, db._front) = (db._pool, db._front), self.home
        try:
            yield
        finally:
            db._pool, db._front = before

    def rows(self, sql: str, *values) -> list[dict]:  # noqa: ANN002
        with self.pool.connection() as c:
            return c.execute(sql, values).fetchall()

    def student(self, who: str) -> dict[str, str]:
        """A student at the box, for the stand-in of the practice. No e-mail of a student goes to a box, and the stand-in knows people only by it: so it is put back here, without a new time."""
        email = f"{who}.example"
        with psycopg.connect(db.owner()) as c:
            id = c.execute("select id from core.person where email = %s", (email,)).fetchone()[0]
        with self.pool.connection() as c:
            c.execute("set local session_replication_role = replica")
            assert c.execute("update core.person set email = %s where id = %s", (email, id)).rowcount == 1, f"{who} is not on the box"
        return {"X-Stand-In": who}

    def round(self, **more) -> bool:  # noqa: ANN003
        with self.here():
            return self.sync.round(**more)

    def close(self) -> None:
        self.pool.close()
        self.front.close()
        with psycopg.connect(db.owner(), autocommit=True) as c:
            c.execute(f"drop database if exists {self.name} with (force)")


@pytest.fixture(scope="module")
def a_box(client, tmp_path_factory):
    """Box for class 8A of Haifa, already there once. The tests of one file share it."""
    try:
        seal.cipher(bytes(32))
    except RuntimeError:
        pytest.skip("no AES-GCM here")
    box = Box(client, tmp_path_factory.mktemp("box"), f"box_{tmp_path_factory.getbasetemp().name.replace('-', '_')}"[:60])
    yield box
    box.close()
