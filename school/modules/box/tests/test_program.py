"""The program around the box: what it lets through, what it serves, how its folder is sealed, and the folder for the USB stick."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from school.app import application
from school.boxed import __main__ as main
from school.boxed import app, pack, seal
from school.boxed.place import Place

WRITES = {"POST", "PUT", "PATCH", "DELETE"}


def asked(path: str) -> str:
    """An address as a page would call it."""
    return re.sub(r"\{(\w+)(:path)?\}", lambda m: "01a2cf69-9dbf-7000-8000-000000000000" if m[1] != "what" else "x", path)


def test_a_box_writes_only_what_happens_in_a_class():
    allowed = {path for path, ways in application().openapi()["paths"].items() if {w.upper() for w in ways} & WRITES and app.HERE.match(asked(path))}
    parts = {p.split("/")[1] for p in allowed}
    assert parts <= {"classroom", "learning", "box", "people", "languages", "camera"}, parts
    assert {p for p in allowed if p.startswith("/people/")} <= {"/people/sign-in", "/people/factor", "/people/enrol", "/people/sign-out"}
    for never in ("/people/persons", "/people/password", "/learning/marks", "/learning/questions", "/knowledge/files", "/box/boxes", "/box/centre/up", "/box/centre/join", "/safety/erase", "/classes", "/lessons"):
        assert not app.HERE.match(never), never
    assert any(p.startswith("/classroom/sessions") for p in allowed) and "/box/answers" in allowed


@pytest.fixture
def box_page(tmp_path):
    pages = tmp_path / "pages"
    (pages / "assets").mkdir(parents=True)
    (pages / "school.html").write_text("<title>Box</title>", "utf-8")
    (pages / "assets/a-123.js").write_text("1", "utf-8")
    (tmp_path / "key").write_text("private", "utf-8")
    return TestClient(app.Box(application(), str(pages), lambda: {"box": True, "ok": True}), raise_server_exceptions=False)


def test_the_pages_of_a_box(box_page):
    assert box_page.get("/", follow_redirects=False).headers["location"] == "/school.html"
    assert "Box" in box_page.get("/school.html").text and box_page.get("/school.html").headers["cache-control"] == "no-cache"
    assert "immutable" in box_page.get("/assets/a-123.js").headers["cache-control"]
    for wrong in ("/nothing.html", "/../key", "/%2e%2e/key", "/assets/../../key", "/..%2fkey"):
        assert box_page.get(wrong).status_code == 404, wrong
    assert box_page.post("/school.html").status_code == 405 and box_page.get("/box-here").json() == {"box": True, "ok": True}


def test_what_belongs_to_the_centre_is_refused_in_one_sentence(box_page):
    for method, path in (("post", "/people/persons"), ("delete", "/box/boxes/1"), ("put", "/learning/marks/1"), ("post", "/box/centre/up")):
        said = getattr(box_page, method)(f"/school-api{path}")
        assert said.status_code == 409 and said.json()["code"] == "only_centre", path
    assert box_page.post("/school-api/people/sign-in", json={"login": "x", "password": "y"}).status_code != 409
    assert box_page.get("/school-api/people/me").status_code in (200, 401, 404)


@pytest.mark.skipif(os.name != "nt" and not importlib.util.find_spec("cryptography"), reason="a box runs on Windows; elsewhere its seal needs the package `cryptography`")
def test_the_folder_is_sealed_when_the_box_stops(tmp_path):
    """Without a real PostgreSQL: the folder with its files is enough. With a real one: python -m school.boxed.plug."""
    place, name = Place(tmp_path / "box"), b"Maya Practice"
    place.folder.mkdir()
    key = seal.Key.new(place.folder / "key")
    (place.database / "base/1").mkdir(parents=True)
    (place.database / "PG_VERSION").write_text("16", "ascii")
    (place.database / "base/1/1259").write_bytes(name * 5000)
    (place.folder / "open/avatars").mkdir(parents=True)
    (place.folder / "open/avatars/a.wav").write_bytes(b"RIFF")
    place.close(key)
    assert not place.database.exists() and not (place.folder / "open").exists()
    assert all(name not in f.read_bytes() for f in place.folder.rglob("*") if f.is_file()), "nothing readable lies there"
    place.open(place.key())
    assert (place.database / "base/1/1259").read_bytes() == name * 5000 and (place.database / "pg_notify").is_dir(), "empty folders are there again"
    place.close(key)
    sealed = place.folder / "database.sealed"
    sealed.write_bytes(sealed.read_bytes()[:-5])
    with pytest.raises(seal.Broken):
        place.open(key)
    assert not place.database.exists(), "a file that was cut off is not taken for the whole"
    place.wipe()
    assert not [f.name for f in place.folder.iterdir() if f.name in ("key", "secret", "database.sealed", "database", "store", "open")]


def test_a_folder_on_a_stick_is_looked_at(tmp_path):
    (tmp_path / "program").mkdir()
    (tmp_path / "program/a.py").write_text("1", "utf-8")
    (tmp_path / pack.LIST).write_text(json.dumps({"program/a.py": pack._sum(tmp_path / "program/a.py")}), "utf-8")
    assert pack.check(tmp_path) == []
    (tmp_path / "program/a.py").write_text("2", "utf-8")
    assert pack.check(tmp_path) == ["program/a.py"]
    (tmp_path / "program/a.py").unlink()
    assert pack.check(tmp_path) == ["program/a.py"]


def test_the_install_script_has_only_plain_letters_and_loads_nothing():
    text = (pack.Path(pack.__file__).with_name("install.ps1")).read_bytes()
    assert text.isascii() and not re.search(rb"Invoke-WebRequest|Invoke-RestMethod|DownloadFile|winget|Start-BitsTransfer|curl|RunAs", text, re.I)


def test_the_packed_program_runs_without_the_repository(tmp_path):
    """On 1 January 2027 the first installed box did not start: a file of trainer/ was not in the folder. Here the packed program is opened alone, with nothing of the repository beside it."""
    pack.program(tmp_path / "program")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SCHOOL_", "UAVATAR_", "PYTHON", "TRAINER_"))}
    code = "import sys; sys.path[:0] = [sys.argv[1]]\nfrom school.app import application\nfrom school.boxed import app, sync, place, __main__\nimport school\nprint(school.__path__[0], len(application().openapi()['paths']))"
    # Also what a module takes from the trainer only when it is needed: a question in the class must not be the first to find that a file is missing. Not in a box: the check and the show of our PC.
    later = sorted({(a, b.strip()) for f in (pack.REPO / "school").rglob("*.py") if "tests" not in f.parts and f.name not in ("show.py", "checks.py")
                    for a, names in re.findall(r"^ +from (trainer[\w.]*) import ([\w, ]+)", f.read_text("utf-8"), re.M) for b in names.split(",")})
    assert ("trainer.checks.voice", "words") in later
    code += "".join(f"\nfrom {a} import {b}" for a, b in later)
    said = subprocess.run([sys.executable, "-X", "utf8", "-c", code, str(tmp_path / "program")], cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert said.returncode == 0, said.stderr[-1500:]
    where, paths = said.stdout.split()
    assert Path(where) == tmp_path / "program/school" and int(paths) > 100
    # Files of the repository that the service names (the built pages come by pack()). A new one goes into BESIDE or TRAINER of pack.py, or here if a box never reads it: making and showing the program, and pages only for UAvatar.
    never = ("docs/avatar-trainer/STATUS.md", "docs/school/status", "docs/school/security/faults.md", "docs/school/security/waiting", "frontend", "frontend/dist-school", "frontend/school.html", "frontend/node_modules/vite", "school/requirements.txt", "trainer/gpu", "trainer/gpu/__main__.py", "trainer/service")
    here = pack.REPO / "school"
    named = {n for f in here.rglob("*.py") if "tests" not in f.parts for n in re.findall(r'REPO / "([^"]+)"', f.read_text("utf-8"))}
    assert "frontend/src/teacher/board/signs.ts" in named
    assert not [n for n in sorted(named) if n not in never and "*" not in n and not (tmp_path / "program" / n).exists()]


def test_why_a_start_failed_is_told_without_a_word_of_the_database():
    def of(e):
        try:
            raise e
        except BaseException as caught:  # noqa: BLE001
            return main.why(caught, 9321)
    assert of(SystemExit(1)) == "Port 9321 is used by another program on this PC."
    assert of(ModuleNotFoundError("No module named 'x'")).startswith("ModuleNotFoundError: No module named 'x' (test_program.py, line ")
    assert "Noa" not in of(RuntimeError("Key (name)=(Noa) exists")) and of(RuntimeError("Noa")).startswith("RuntimeError (test_program.py")
