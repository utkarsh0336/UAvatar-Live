"""One database for the whole run, with the two practice schools. Each test puts back what it changed: it works inside a transaction or uses names of its own.

For the tests of a module, use these too: `client`, `as_`, `haifa`, `bergen`.
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from school import db, demo
from school.app import application
from school.people import Person, by_email


@pytest.fixture(scope="session", autouse=True)
def database():
    if Path(os.environ.get("UAVATAR_SCHOOL_DATA", "")).name.startswith("school-test-") and not os.environ.get("SCHOOL_DATABASE"):
        # The folder that `python -m school test` made and throws away: nobody waits for the disk there. Only a loss of power could hurt it; a killed program does not.
        with psycopg.connect(db.owner(), autocommit=True) as c:
            c.execute("alter system set fsync = off")
            c.execute("select pg_reload_conf()")
    demo.build()
    yield
    db.close()


@pytest.fixture(scope="session")
def client(database) -> TestClient:
    return TestClient(application(), raise_server_exceptions=False)


@pytest.fixture(scope="session")
def as_(database):
    """as_("teacher@haifa") for a call: client.get("/me", headers=as_("teacher@haifa"))"""
    return lambda name: {"X-Stand-In": name}


@pytest.fixture(scope="session")
def haifa(database) -> Person:
    return by_email("teacher@haifa.example")


@pytest.fixture(scope="session")
def bergen(database) -> Person:
    return by_email("teacher@bergen.example")
