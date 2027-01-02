"""The program around the box: what it lets through, what it serves, how its folder is sealed, and the folder for the USB stick."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest.mock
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
    assert any(p.startswith("/classroom/sessions") for p in allowed) and "/box/answers" in allowed and {"/camera/sessions/{id}/count", "/camera/classes/{id}/count"} <= allowed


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


NAME = b"Maya Practice"


@pytest.fixture
def cut(tmp_path):
    """A box after a power cut: its database lies open, and `running` still names the program that ran then."""
    if os.name != "nt" and not importlib.util.find_spec("cryptography"):
        pytest.skip("a box runs on Windows; elsewhere its seal needs the package `cryptography`")
    place = Place(tmp_path / "box")
    place.folder.mkdir()
    seal.Key.new(place.folder / "key")
    place.write({"name": "Room 8A", "school": "Practice", "port": 1, "certificate": "", "certificate_key": "", "practice": True})
    (place.database / "base/1").mkdir(parents=True)
    (place.database / "PG_VERSION").write_text("16", "ascii")
    (place.database / "base/1/1259").write_bytes(NAME * 500)
    place.begins("box", os.getpid())
    place.running.write_text(place.running.read_text("ascii").rsplit(" ", 1)[0] + " 12345.5\n", "ascii")  # the number is somebody else's now: Windows gives it again after a start
    return place


def readable(place) -> bool:
    return any(NAME in f.read_bytes() for f in place.folder.rglob("*") if f.is_file())


def test_a_number_that_another_program_has_got_does_not_keep_the_box_from_starting(cut):
    assert cut.pid() == 0 and not cut.works(), "else: `It runs already`, with every start, until somebody deletes a file"
    cut.begins("box", os.getpid())
    assert cut.pid() == os.getpid() == cut.works()
    cut.running.write_text(str(os.getpid()), "ascii")
    assert cut.pid() == 0, "a number alone says nothing"


def test_what_a_power_cut_left_open_is_sealed_without_a_start(cut, capsys):
    assert readable(cut) and main.look(cut) == 1 and "seal" in capsys.readouterr().out
    assert main.seal_up(cut) == 0
    assert not readable(cut) and not cut.database.exists() and (cut.folder / "database.sealed").exists() and not cut.running.exists()
    assert main.seal_up(cut) == 0, "nothing lies open: nothing to do"
    cut.open(cut.key())
    assert (cut.database / "base/1/1259").read_bytes() == NAME * 500, "with everything that was in it"


def test_it_is_never_sealed_while_it_runs(cut):
    for who in ("box", "seal"):
        cut.begins(who, os.getpid())
        assert main.seal_up(cut) == 0 and cut.database.exists() and cut.running.exists(), who
        cut.running.unlink()


def test_stop_after_a_power_cut_seals_at_once(cut, monkeypatch):
    monkeypatch.setattr(main.time, "sleep", lambda s: pytest.fail("it waits for a program that is not there"))
    assert main.stop(cut) == 0 and not readable(cut) and not (cut.folder / "stop").exists()


def test_a_start_waits_until_the_last_end_has_sealed_everything(cut):
    cut.begins("seal", os.getpid())
    threading.Timer(0.8, cut.ends).start()
    began = time.monotonic()
    assert main.sealed_by_now(cut, 20) and 0.5 < time.monotonic() - began < 15
    cut.begins("seal", os.getpid())
    assert not main.sealed_by_now(cut, 0.6)


def test_the_note_of_what_runs_goes_away_also_while_somebody_reads_it(cut):
    """Windows does not delete a file that is open, and a start that waits for the last end reads it five times a second."""
    cut.begins("seal", os.getpid())
    reader = open(cut.running, encoding="ascii")
    threading.Timer(0.3, reader.close).start()
    cut.ends()
    assert not cut.running.exists()


def test_what_waits_in_the_browsers_of_a_real_room_is_sealed_too(cut, monkeypatch):
    """GET /box/seal makes the key of a person from the key of the files (module box, api.py). A box is no practice PC, so that one has to come from the key of the box: else every answer lies open."""
    from school import keys
    cut.write(cut.read() | {"practice": False})
    monkeypatch.setattr(Place, "start_database", lambda self, key: "postgresql://postgres:x@127.0.0.1:1/postgres")
    found = []
    monkeypatch.setattr(main, "serve", lambda place, about, key: found.append((keys.practice(), keys.ring("files"))) or 0)
    for _ in range(2):
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("SCHOOL_FILE_KEY", None)
            assert main.start(cut) == 0
    (real, one), (_, two) = found
    assert not real and one == two and len(one[0]) >= 32, "the same one after every start, or a browser opens nothing any more"
    assert one[0] not in (cut.key().part("school"), cut.key().part("service"), cut.key().part("database"))


def test_remove_after_a_power_cut_says_that_something_may_still_wait(cut, capsys):
    assert main.remove(cut, lose=False) == 1 and cut.database.exists() and "--lose" in capsys.readouterr().out
    assert main.remove(cut, lose=True) == 0 and not cut.folder.exists()


def test_a_folder_that_was_half_deleted_never_wins_over_the_sealed_file(cut):
    """The power goes while the open folder is being deleted: the sealed file is whole by then, and the folder is not any more."""
    key, kept = cut.key(), cut.folder / "kept"
    shutil.copytree(cut.database, kept)
    cut.close(key)
    (cut.database / "base").mkdir(parents=True)
    (cut.database / "PG_VERSION").write_text("16", "ascii")
    cut.open(key)
    assert (cut.database / "base/1/1259").read_bytes() == NAME * 500
    cut.close(key)
    (cut.folder / "database.sealed").write_bytes((cut.folder / "database.sealed").read_bytes()[:-5])
    kept.replace(cut.database)
    cut.open(key)
    assert (cut.database / "base/1/1259").read_bytes() == NAME * 500, "and a sealed file that does not open takes nothing away"


def test_what_is_left_of_a_folder_is_never_sealed_over_the_whole_file(cut):
    """The same moment, and then nobody starts the box but Windows calls `seal`: half a folder in the sealed file would be the end of everything in it."""
    whole = cut.folder / "database.sealed"
    cut.close(cut.key())
    was = whole.read_bytes()
    cut.database.mkdir()
    (cut.database / "PG_VERSION").write_text("16", "ascii")
    assert main.seal_up(cut) == 0 and not cut.database.exists() and whole.read_bytes() == was
    cut.open(cut.key())
    assert (cut.database / "base/1/1259").read_bytes() == NAME * 500
    whole.write_bytes(was[:-5])  # a sealed file that does not open: then the folder is all there is
    assert main.seal_up(cut) == 0 and not cut.database.exists()
    cut.open(cut.key())
    assert (cut.database / "base/1/1259").read_bytes() == NAME * 500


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
    # The ear (boxed/speech.py) is a program of its own with packages of its own (numpy), which only a folder with --ear has: of what it takes only the files are looked for.
    later = sorted({(a, b.strip()) for f in (pack.REPO / "school").rglob("*.py") if "tests" not in f.parts and f.name not in ("show.py", "checks.py") and f != pack.REPO / "school/boxed/speech.py"
                    for a, names in re.findall(r"^ +from (trainer[\w.]*) import ([\w, ]+)", f.read_text("utf-8"), re.M) for b in names.split(",")})
    assert ("trainer.checks.voice", "words") in later
    ears = re.findall(r"^ +from (trainer[\w.]*) import", (pack.REPO / "school/boxed/speech.py").read_text("utf-8"), re.M)
    assert "trainer.live.room" in ears and all((tmp_path / "program" / (a.replace(".", "/") + ".py")).is_file() or (tmp_path / "program" / a.replace(".", "/") / "__init__.py").is_file() for a in ears)
    code += "".join(f"\nfrom {a} import {b}" for a, b in later)
    said = subprocess.run([sys.executable, "-X", "utf8", "-c", code, str(tmp_path / "program")], cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert said.returncode == 0, said.stderr[-1500:]
    where, paths = said.stdout.split()
    assert Path(where) == tmp_path / "program/school" and int(paths) > 100
    # Files of the repository that the service names (the built pages come by pack()). A new one goes into BESIDE or TRAINER of pack.py, or here if a box never reads it: making and showing the program, and pages only for UAvatar.
    never = ("docs/avatar-trainer/STATUS.md", "docs/school/status", "docs/school/security/faults.md", "docs/school/security/waiting", "frontend", "frontend/dist-school", "frontend/school.html", "frontend/node_modules/vite", "school/requirements.txt", "trainer/gpu", "trainer/gpu/__main__.py", "trainer/gpu/class_card.py", "trainer/service")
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
