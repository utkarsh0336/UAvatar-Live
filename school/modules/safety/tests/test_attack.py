"""The attack test (14.3, first round): every call of every module, found by itself, as nobody, as the people of one school with the other school's ids and
hostile input, and as UAvatar's admin. It fails only on what is new; what is known stands in KNOWN with the place where its module has it under Faults."""
from __future__ import annotations

import pytest

from school.modules.safety import attack

# What the attack found and its module knows (docs/school/status/<module>.md, Faults), or what is so on purpose. (kind, call) -> why it stands here.
KNOWN: dict[tuple[str, str], str] = {
    ("leak", "GET /people/ways"): "on purpose, practice only: the sign-in page of a PC lists the practice people of both schools; on a server the list is empty (module 3)",
}


@pytest.fixture(scope="module")
def report(client):
    return attack.run(client)


def test_every_module_was_attacked(report):
    from school.app import names
    if attack.only():
        print("\n" + attack.text(report))
        assert report.modules == attack.only()
        return
    assert report.routes > 100 and set(names()) <= report.modules and "/classroom/live/{session}" in report.sockets
    print("\n" + attack.text(report))


def test_nothing_new_was_found(report):
    new = [f for f in report.findings if f.key not in KNOWN and f.kind != "untested"]
    assert not new, "The attack found something new. Write it under Faults of the module and into KNOWN, or repair it:\n" + attack.text(attack.Report(findings=new))


def test_what_was_repaired_leaves_the_list(report):
    found = {f.key for f in report.findings}
    gone = [k for k in KNOWN if k not in found]
    assert not gone or attack.full() or attack.only(), f"Repaired, take it out of KNOWN: {gone}"


def test_nobody_outside_is_asked(monkeypatch):
    """Module 1 may run on this PC with real avatars: no hostile call may ever reach it."""
    import os

    from school.modules.classroom import teacher
    from school.modules.studio import trainer
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:8788")
    with attack.alone():
        assert trainer.door().practice and ":8788" not in teacher.trainer_url()
    assert os.environ["TRAINER_URL"] == "http://127.0.0.1:8788" and "STUDIO_TRAINER" not in os.environ


def test_it_would_find_a_hole(client, monkeypatch):
    """The attack is only worth something if it sees a real hole: a module with four of them, for this test only."""
    import types

    from fastapi import APIRouter
    from fastapi.testclient import TestClient

    from school import db
    from school.app import application
    from school.people import Person, need
    router = APIRouter()

    @router.get("/open")
    def without_sign_in() -> int:
        return 1

    @router.get("/students")
    def all_students(me: Person = need("student", "platform_admin")) -> list[str]:
        with db.pool().connection() as c:  # as if somebody had forgotten the wall
            return [r["uid"] for r in c.execute("select uid from core.person where kind = 'student'").fetchall()]

    @router.get("/broken/{text}")
    def broken(text: str, me: Person = need("teacher")) -> int:
        return 1 if text.isprintable() else 1 // 0

    @router.get("/secret", include_in_schema=False)
    def not_in_the_description(me: Person = need("teacher")) -> int:
        return 1

    real, module = attack.importlib.import_module, types.SimpleNamespace(router=router)
    app = application()
    app.include_router(router, prefix="/hole")
    monkeypatch.setattr(attack, "names", lambda: ["hole"])
    monkeypatch.setattr(attack.importlib, "import_module", lambda name: module if name == "school.modules.hole.api" else real(name))
    everything = attack.calls
    monkeypatch.setattr(attack, "calls", lambda c: (lambda found, hidden, sockets: ([x for x in found if x.module == "hole"], hidden, sockets))(*everything(c)))
    holes = {f.key for f in attack.run(TestClient(app, raise_server_exceptions=False), heavy=False).findings}
    assert holes == {("open", "GET /hole/open"), ("leak", "GET /hole/students"), ("mistake", "GET /hole/broken/{text}"), ("hidden", "GET /hole/secret")}
