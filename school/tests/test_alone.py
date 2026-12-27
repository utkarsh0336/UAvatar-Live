"""Every page opens also when the service of module 1 (the Avatar Trainer) does not run, as on GitHub: a page that only opens never gets a 5xx.

A call that a page makes by itself is a GET (useCall, call("GET", ...)), read out of the source of the pages. Each one is asked here by every person of the practice
schools, with module 1 at an address where nothing listens; the ids come from the answers of the same module, so also the page of one avatar, one class or one lesson
is asked. What says no is fine (403, 404); 503 may come only after a click that really needs module 1, and that is never a GET.
"""
from __future__ import annotations

import re
import socket

import pytest

from .test_pages import HOLE, PAGES, asked, files, fits, modules

PEOPLE = ("student1@haifa", "teacher@haifa", "admin@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar", "teacher@cedar")
MAKER = "teacher@haifa"
IDS = 3  # of each module: enough to open the page of one thing, and quick


@pytest.fixture
def alone(monkeypatch, tmp_path):
    """Module 1 is at an address where nothing listens, and its folder is empty: a PC that has only the school, or GitHub."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        nobody = f"http://127.0.0.1:{s.getsockname()[1]}"
    for name, value in {"STUDIO_TRAINER": nobody, "TRAINER_ADDRESS": nobody, "TRAINER_PORT": nobody.rsplit(":", 1)[1], "UAVATAR_TRAINER_DATA": str(tmp_path)}.items():
        monkeypatch.setenv(name, value)
    from school.modules.home import api as home
    monkeypatch.setattr(home, "_kept", {})  # what home remembered of module 1 in another test
    return nobody


@pytest.fixture
def one_avatar(client, as_, monkeypatch):
    """The teacher has an avatar whose request waits for UAvatar: then the pages of one avatar and of the requests have something to show."""
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")
    me = as_(MAKER)
    a = client.post("/studio/avatars", headers=me, data={"name": "Ms Alone", "language": "en", "person": "ai", "adult": "true"}).json()
    client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me)
    assert client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"}).json()["waiting"]
    yield a["id"]
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")
    assert client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Alone"}).status_code == 204


def own_calls(there: set[str]) -> set[str]:
    """The addresses of the service that a page of any module asks with GET."""
    code = {f.relative_to(PAGES).as_posix(): f.read_text("utf-8") for f in files()}
    beside = lambda name: "".join(c for other, c in code.items() if other.rpartition("/")[0] == name.rpartition("/")[0])
    wanted = {address for name, c in code.items() for method, address, where in asked(c, modules(), beside(name)) if where != "page" and method in ("GET", "")}
    return {path for path in there if any(fits(address, path) for address in wanted)}


def ids(answer: object) -> list[str]:
    """Every id in an answer, in the order in which they come."""
    if isinstance(answer, dict):
        return [v for k, v in answer.items() if (k == "id" or k.endswith("_id")) and isinstance(v, str | int)] + [i for v in answer.values() for i in ids(v)]
    return [i for v in answer for i in ids(v)] if isinstance(answer, list) else []


def test_every_page_opens_without_module_1(client, as_, one_avatar, alone):
    paths = client.get("/openapi.json").json()["paths"]
    calls = own_calls({path for path, methods in paths.items() if "get" in methods and not path.endswith("{path}")})  # a file is asked only when an answer named it
    assert {"/studio/avatars", "/studio/avatars/{id}", "/studio/example", "/studio/queue", "/home/teacher"} <= calls, "it has not read the pages"
    wrong, opened = set(), set()
    for who in PEOPLE:
        known: dict[str, list[str]] = {}
        for path in sorted(calls, key=lambda p: (p.count("{"), p)):  # first what needs no id: its answers give the ids
            module, tries = path.split("/")[1], [path]
            if "{" in path:
                tries = [re.sub(r"\{[^}]+\}", str(i), path) for i in dict.fromkeys(known.get(module, []))][:IDS]
            for address in tries:
                answer = client.get(address, headers=as_(who))
                opened.add(address)
                if answer.status_code >= 500:
                    wrong.add(f"{path} for {who}: {answer.status_code} {answer.text[:120]}")
                elif answer.status_code == 200 and "json" in answer.headers.get("content-type", ""):
                    known.setdefault(module, []).extend(ids(answer.json()))
    assert f"/studio/avatars/{one_avatar}" in opened
    assert not wrong, "a page that only opens gets a mistake when module 1 does not run:\n" + "\n".join(sorted(wrong))


def test_it_reads_the_calls_of_the_pages():
    assert own_calls({"/studio/example", "/studio/nothing"}) == {"/studio/example"}
    assert ids({"id": "a", "list": [{"id": 1, "class_id": "b", "name": "x"}]}) == ["a", 1, "b"] and fits(f"/studio/avatars/{HOLE}", "/studio/avatars/{id}")
