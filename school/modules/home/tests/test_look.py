"""The private page "His look": only UAvatar's admin, only in practice mode, only the files that look.json names. The practice files are drawn (look_files.py): no real person."""
from __future__ import annotations

import json
from urllib.parse import quote

import pytest

from school import show
from school.modules.home import look
from school.modules.home.tests.look_files import make

OTHERS = ("teacher@haifa", "student1@haifa", "parent@haifa", "admin@haifa", "principal@haifa", "trustee@haifa", "teacher@bergen")
CALLS = ("/home/look", "/home/look/file?name=film.mp4", "/home/look/room")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path / "trainer"))
    monkeypatch.setattr(look, "data", lambda: tmp_path)  # the database stays where it is
    make(tmp_path / "look")
    return tmp_path / "look"


@pytest.fixture
def get(client, as_):
    return lambda path, who="platform@uavatar", **more: client.get(path, headers=as_(who) | more)


def change(folder, do) -> None:
    said = json.loads((folder / "look.json").read_text("utf-8"))
    do(said)
    (folder / "look.json").write_text(json.dumps(said), "utf-8")


def test_the_page_gets_everything_but_no_path_of_the_pc(get, folder):
    answer = get("/home/look")
    assert answer.status_code == 200, answer.text
    said = answer.json()
    assert said["film"]["file"] == "film.mp4" and said["film"]["kind"] == "video" and said["film"]["verdict"] == "sent_back" and said["film"]["about"]["ar"]
    assert said["recording"]["kind"] == "audio" and [line["at"] for line in said["recording"]["lines"]] == [0, 3, 6, 9]
    assert said["recording"]["lines"][0] == {"at": 0, "who": "teacher", "say": {"en": "Hello! What is your name?"}}, "a plain text is English"
    assert [(p["movement"], p["old"]["cut"], p["new"]["cut"]) for p in said["clips"]] == [("wait", True, True), ("talk", True, False)]
    assert str(folder) not in answer.text and str(folder).replace("\\", "\\\\") not in answer.text and "look.json" not in answer.text
    assert get("/home/look/there").json() == {"there": True}


def test_only_uavatars_admin_gets_in(client, get, folder):
    for path in CALLS:
        for who in OTHERS:
            assert get(path, who).status_code == 403, (path, who)
        assert client.get(path).status_code == 401, path
    for who in OTHERS:
        assert get("/home/look/there", who).json() == {"there": True}, "the others learn that the page is there, and nothing more"
    assert client.get("/home/look/there").status_code == 401


def test_only_in_practice_mode(get, folder, monkeypatch):
    monkeypatch.setattr(look, "practice", lambda: False)
    for path in CALLS:
        assert get(path).status_code == 404, path
        assert get(path, "teacher@haifa").status_code == 403, path
    assert get("/home/look/there").json() == {"there": False}


def test_a_file_whole_and_in_parts(get, folder):
    whole = (folder / "film.mp4").read_bytes()
    answer = get("/home/look/file?name=film.mp4")
    assert answer.status_code == 200 and answer.content == whole and answer.headers["content-type"] == "video/mp4" and answer.headers["accept-ranges"] == "bytes"
    part = get("/home/look/file?name=film.mp4", Range="bytes=4-9")
    assert part.status_code == 206 and part.content == whole[4:10] and part.headers["content-range"] == f"bytes 4-9/{len(whole)}"
    assert get("/home/look/file?name=film.mp4", Range="bytes=-5").content == whole[-5:]
    assert get("/home/look/file?name=film.mp4", Range=f"bytes={len(whole)}-").status_code == 416
    assert get("/home/look/file?name=film.png").headers["content-type"] == "image/png" and get("/home/look/file?name=talk.wav").headers["content-type"] == "audio/wav"


def test_no_file_that_look_json_does_not_name(get, folder):
    (folder / "other.mp4").write_bytes(b"x")
    (folder.parent / "outside.mp4").write_bytes(b"x")
    for name in ("other.mp4", "look.json", "../outside.mp4", "..\\outside.mp4", "./film.mp4", str(folder / "film.mp4"), "", "film.mp4\0", "..", "/etc/passwd"):
        assert get(f"/home/look/file?name={quote(name)}").status_code == 404, name


def test_a_path_out_of_the_folder_is_refused_even_when_look_json_names_it(get, folder):
    (folder.parent / "outside.mp4").write_bytes(b"x")
    for name in ("../outside.mp4", str(folder.parent / "outside.mp4"), "look.json", 7, None):
        change(folder, lambda said: said["film"].update(file=name))
        assert get("/home/look").json()["film"] is None, name
        assert get("/home/look/file?name=../outside.mp4").status_code == 404


def test_what_is_missing_is_left_out(get, folder):
    (folder / "wait-old.mp4").unlink()
    (folder / "film.png").unlink()
    said = get("/home/look").json()
    assert said["film"]["poster"] == "" and said["clips"][0]["old"] is None and said["clips"][0]["new"]["file"] == "wait-new.mp4"
    (folder / "film.mp4").unlink()
    (folder / "wait-new.mp4").unlink()
    said = get("/home/look").json()
    assert said["film"] is None and [p["movement"] for p in said["clips"]] == ["talk"], "no film: the page shows the practice lesson; a pair without both clips is gone"
    for file in folder.glob("*.[mw]*"):
        file.unlink()
    assert get("/home/look").status_code == 404 and get("/home/look").json()["code"] == "no_look" and get("/home/look/there").json() == {"there": False}


def test_without_look_json_or_with_a_broken_one_there_is_no_page(get, folder):
    (folder / "look.json").write_text("{", "utf-8")
    assert get("/home/look").json()["code"] == "no_look"
    (folder / "look.json").write_text("[]", "utf-8")
    assert get("/home/look").status_code == 404
    (folder / "look.json").unlink()
    assert get("/home/look").status_code == 404 and get("/home/look/there").json() == {"there": False}


def test_an_unknown_word_is_never_passed_and_powershell_may_write_it(get, folder):
    change(folder, lambda said: said["film"].update(verdict="great"))
    (folder / "look.json").write_bytes(b"\xef\xbb\xbf" + (folder / "look.json").read_bytes())
    assert get("/home/look").json()["film"]["verdict"] == "not_judged"


def test_the_empty_classroom_comes_from_module_1(get, folder):
    assert get("/home/look").json()["room"] is False and get("/home/look/room").status_code == 404
    room = folder.parent / "trainer/classroom/classroom.png"
    room.parent.mkdir(parents=True)
    room.write_bytes(b"\x89PNG")
    assert get("/home/look").json()["room"] is True and get("/home/look/room").content == b"\x89PNG"


# ---------------------------------------------------------------- into the show
@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(show, "home", lambda: tmp_path)
    monkeypatch.setattr(show, "DATA", tmp_path / "show/data")
    monkeypatch.setattr(show, "APP", tmp_path / "show/app")
    return tmp_path


def test_the_show_takes_only_what_look_json_names(place):
    assert show.take_look() == "" and not (place / "show/data/look").exists(), "nothing was written yet"
    make(place / "look")
    (place / "look/other.png").write_bytes(b"x")
    (place / "look/foundation").mkdir()
    (place / "secret.mp4").write_bytes(b"x")
    change(place / "look", lambda said: said["clips"][0]["old"].update(file="../secret.mp4"))
    (place / "look/talk.wav").unlink()
    said = show.take_look()
    there = place / "show/data/look"
    assert {f.name for f in there.iterdir()} == {"look.json", "film.mp4", "film.png", "wait-new.mp4", "talk-old.mp4", "talk-new.mp4"}
    assert "../secret.mp4" in said and "talk.wav" in said, "it says what is missing"


def test_a_newer_one_takes_its_place_and_fresh_keeps_it(place):
    make(place / "look")
    show.take_look()
    (place / "look/film.mp4").write_bytes(b"newer")
    change(place / "look", lambda said: said.update(clips=[], recording=None))
    show.take_look()
    there = place / "show/data/look"
    assert (there / "film.mp4").read_bytes() == b"newer" and {f.name for f in there.iterdir()} == {"look.json", "film.mp4", "film.png"}, "what is not named any more is gone"
    (place / "show/data/files").mkdir()
    show.forget(keep_look=True)
    assert [f.name for f in (place / "show/data").iterdir()] == ["look"]
    show.forget()
    assert not (place / "show/data").exists()


def test_a_broken_look_json_never_reaches_the_show(place):
    make(place / "look")
    show.take_look()
    (place / "look/look.json").write_text("{", "utf-8")
    with pytest.raises(ValueError):
        show.take_look()
    assert json.loads((place / "show/data/look/look.json").read_text("utf-8"))["film"]


def test_look_needs_a_show(place):
    with pytest.raises(SystemExit):
        show.look()
