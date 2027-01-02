"""A lesson as a package: every file that a class asks for lies on the box, the same byte for byte; nothing private comes along, and nothing of another school."""
from __future__ import annotations

import json
import shutil
import wave

import pytest
from psycopg.types.json import Jsonb

from school import db
from school.boxed import plug, seal, sync
from school.modules.box import package
from school.modules.classroom import teacher, voice
from school.modules.languages.lessons import print_of

from .test_boxes import TEACHER, box, class_of, rows  # noqa: F401 - the box of this room


@pytest.fixture
def his_folder(tmp_path, monkeypatch):
    """An invented avatar: noise for pictures and clips, silence for a voice."""
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path / "trainer"))
    monkeypatch.setattr(teacher, "alive", lambda: False)
    plug.invented(tmp_path / "trainer")
    return tmp_path / "trainer/avatars/eitan"


def lesson() -> dict:
    return rows("select id::text as id, body from core.lesson where state = 'approved' and school_id = (select id from core.school where name ilike '%%haifa%%' limit 1) order by title limit 1")[0]


def speak(folder, of: dict) -> str:
    """As the service of module 1 leaves a lesson that it has spoken: lesson.json, the sounds, and state.json with the key of these words."""
    told = json.loads((folder / "avatar.json").read_text("utf-8"))
    (folder / "avatar.json").write_text(json.dumps(told | {"others": [x for x in told["others"] if x["id"] != "lesson"]}), "utf-8")  # the sample lesson of his own would come first
    at = f"school/{voice.called(of['id'], of['body'])}/try-01/"
    (folder / at / "lesson-audio").mkdir(parents=True)
    body = json.loads(json.dumps(voice.form(of["body"])))
    for s in body["steps"]:
        if s.get("say"):
            with wave.open(str(folder / at / f"lesson-audio/{s['id']}.wav"), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(bytes(8000))
            s |= {"audio": f"lesson-audio/{s['id']}.wav", "seconds": 0.5}
    (folder / at / "lesson.json").write_text(json.dumps(body), "utf-8")
    (folder / at / "state.json").write_text(json.dumps({"state": "done", "done": 1, "of": 1, "voice": "invented", "practice": True, "folder": at, "key": voice.key(of["body"], 1.0)}), "utf-8")
    return at


def test_every_file_of_a_lesson_lies_on_the_box_and_nothing_private(box, his_folder):  # noqa: F811
    of = lesson()
    at = speak(his_folder, of)
    (his_folder / "school/not-a-lesson/try-01").mkdir(parents=True)
    (his_folder / "school/not-a-lesson/try-01/x.wav").write_bytes(b"of another school")
    assert box.round(lessons=True)
    state = box.rows("select lessons, lessons_missing from boxed.state")[0]
    assert state["lessons"] >= 1 and state["lessons_missing"] == 0
    here = box.sync.open_folder() / "avatars/eitan"
    have = {f.relative_to(here).as_posix() for f in here.rglob("*") if f.is_file()}
    assert {"poses/ready/try-01/pose.png", "clips/talk_open/try-01/clip.mp4", "avatar.json", f"{at}lesson.json", f"{at}state.json"} <= have
    assert not [n for n in have if "photo" in n or "not-a-lesson" in n] and b"photo" not in (here / "avatar.json").read_bytes()
    for n in have - {"avatar.json", f"{at}state.json"}:
        assert (here / n).read_bytes() == (his_folder / n).read_bytes(), n
    for sealed in (box.folder / "store").iterdir():
        assert sealed.read_bytes()[:4] not in (b"RIFF", b"\x89PNG") and not sealed.name.endswith(".part")
    # the class finds on the box what it finds in the centre: the same script, with the same sounds
    with pytest.MonkeyPatch.context() as m:
        in_the_centre = teacher.script(of["body"], teacher.Media("eitan").look(), teacher.Media("eitan"), [], at)
        m.setenv("UAVATAR_TRAINER_DATA", str(box.sync.open_folder()))
        assert voice.ready("eitan", of["id"], of["body"], 1.0)["folder"] == at
        on_the_box = teacher.script(of["body"], teacher.Media("eitan").look(), teacher.Media("eitan"), [], at)
    assert on_the_box == in_the_centre and any(s["audio"] for s in on_the_box["steps"])


def test_two_classes_of_one_box_in_two_languages_both_hear_him_without_internet(client, box, his_folder, monkeypatch):  # noqa: F811
    """One lesson, taught in English to the one and in Hebrew to the other: each finds its own words with its own sounds on the box."""
    of = lesson()
    hebrew = of["body"] | {"language": "he", "direction": "rtl", "title": "משוואה", "steps": [s | ({"say": f"משפט {n}"} if s.get("say") else {}) for n, s in enumerate(of["body"]["steps"])]}
    with db.pool().connection() as c:
        c.execute("""insert into languages.lesson (school_id, lesson_id, language, title, body, of_words, written_by) select school_id, id, 'he', %s, %s, %s, 'test' from core.lesson where id = %s
                     on conflict (school_id, lesson_id, language) do update set body = excluded.body, of_words = excluded.of_words""", (hebrew["title"], Jsonb(hebrew), print_of(of["body"]), of["id"]))
    places = {"en": speak(his_folder, of), "he": speak(his_folder, {"id": of["id"], "body": hebrew})}
    assert places == {"en": f"school/{of['id']}/try-01/", "he": f"school/{of['id']}-he/try-01/"}
    mine = next(p for p in client.get("/box/centre/lessons", headers=box.line.head).json() if p["lesson_id"] == of["id"])
    assert mine["languages"] == ["en", "he"] and len({f["path"] for f in mine["files"]}) == len(mine["files"]), "one package for the lesson; what both need is in it once"
    assert box.round(lessons=True)
    box.line.cut = lambda n, path: "before"  # no internet from here on
    sessions = []
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(box.sync.open_folder()))
    try:
        for language, at in places.items():
            with box.here():
                planned = box.client.post("/classroom/sessions", headers=TEACHER, json={"class_id": class_of("8A"), "lesson_id": of["id"], "language": language})
                assert planned.status_code == 201, planned.text
                sessions.append(sid := planned.json()["id"])
                assert box.client.post(f"/classroom/sessions/{sid}/do", headers=TEACHER, json={"what": "start"}).status_code == 200
                script = box.client.get(f"/classroom/sessions/{sid}/script", headers=TEACHER).json()
                sounds = [s["audio"] for s in script["steps"] if s["audio"]]
                assert script["language"] == language and sounds and all(s.startswith(at) for s in sounds), (language, sounds[:2])
                assert box.client.get(f"/classroom/sessions/{sid}/teacher/{sounds[0]}", headers=TEACHER).content == (his_folder / sounds[0]).read_bytes()
    finally:
        box.line.cut = lambda n, path: ""
        with box.pool.connection() as c:
            c.execute("delete from core.event where session_id = any(%s::uuid[])", (sessions,))
            c.execute("delete from core.session where id = any(%s::uuid[])", (sessions,))
        with db.pool().connection() as c:
            c.execute("delete from languages.lesson where lesson_id = %s and written_by = 'test'", (of["id"],))


def test_what_goes_in_the_centre_goes_from_the_box_and_a_broken_file_comes_again(box, his_folder):  # noqa: F811
    assert box.round(lessons=True)
    here = box.sync.open_folder() / "avatars/eitan"
    clip = here / "clips/wait_1/try-01/clip.mp4"
    assert clip.is_file()
    (his_folder / "clips/wait_1/try-01/clip.mp4").unlink()
    told = json.loads((his_folder / "avatar.json").read_text("utf-8"))
    told["movements"] = [m for m in told["movements"] if m["id"] != "wait_1"]
    (his_folder / "avatar.json").write_text(json.dumps(told), "utf-8")
    assert box.round(lessons=True) and not clip.exists()
    pose = box.rows("select sha256 from boxed.file where path = 'poses/ready/try-01/pose.png'")[0]["sha256"]
    sealed = box.folder / "store" / pose
    sealed.write_bytes(sealed.read_bytes()[:-20] + b"changed by somebody!")
    with box.here():
        box.sync.unpack_all()
    assert not (here / "poses/ready/try-01/pose.png").exists(), "what was changed on the disk is not shown"
    assert box.round(lessons=True) and (here / "poses/ready/try-01/pose.png").read_bytes() == (his_folder / "poses/ready/try-01/pose.png").read_bytes()


def test_a_file_goes_on_where_the_line_broke(box, his_folder):  # noqa: F811
    clip = his_folder / "clips/talk_open/try-01/clip.mp4"
    clip.write_bytes(clip.read_bytes() + b"a new film")
    asked: list[int] = []
    line = box.line.stream

    class Short:
        """The line breaks in the middle of the film, once."""
        def __init__(self, answer):  # noqa: ANN001
            self.answer = answer

        def __getattr__(self, name):  # noqa: ANN001
            return getattr(self.answer, name)

        def iter_bytes(self, *a):  # noqa: ANN002, ANN201
            whole = b"".join(self.answer.iter_bytes())
            yield whole[:1_500_000]
            raise sync.httpx.ReadError("the line broke")

    from contextlib import contextmanager

    @contextmanager
    def breaks(method, path, params, headers):  # noqa: ANN001, ANN202
        with line(method, path, params=params, headers=headers) as answer:
            if params["path"] == "clips/talk_open/try-01/clip.mp4":
                asked.append(int((headers.get("Range") or "bytes=0-")[6:-1]))
                yield Short(answer) if len(asked) == 1 else answer
            else:
                yield answer
    box.line.stream = breaks
    try:
        assert not box.round(lessons=True), "the line broke"
        assert box.round(lessons=True)
    finally:
        box.line.stream = line
    assert asked[0] == 0 and asked[1] > 1_000_000, "the second time only the rest is loaded"
    assert (box.sync.open_folder() / "avatars/eitan/clips/talk_open/try-01/clip.mp4").read_bytes() == clip.read_bytes()


def test_only_files_of_this_school_and_only_what_a_class_shows(client, box, his_folder):  # noqa: F811
    of, head = lesson(), box.line.head
    at = speak(his_folder, of)
    ask = lambda path, avatar="eitan", headers=head: client.get("/box/centre/file", params={"avatar": avatar, "path": path}, headers=headers).status_code
    assert ask("avatar.json") == 200 and ask(f"{at}lesson.json") == 200 and ask(f"{at}state.json") == 200
    for wrong in ("photos/private.jpg", "poses/../photos/private.jpg", "../../secret.json", "C:/Windows/win.ini", "school/x/try-01/lesson.json"):
        assert ask(wrong) == 404, wrong
    assert ask("avatar.json", avatar="nobody") == 404 and ask("avatar.json", headers={}) == 401
    strange = rows("select l.id::text as id from core.lesson l join core.school s on s.id = l.school_id where s.name not ilike '%%haifa%%' and l.state = 'approved' limit 1")
    if strange:
        shutil.copytree(his_folder / at, his_folder / f"school/{strange[0]['id']}/try-01")
        shutil.copytree(his_folder / at, his_folder / f"school/{strange[0]['id']}-he/try-01")
        for name in (strange[0]["id"], f"{strange[0]['id']}-he", f"{of['id']}-xx", f"{of['id']}-he-he"):
            assert ask(f"school/{name}/try-01/lesson.json") == 404, f"{name}: a lesson of another school, or no name of a lesson"


def test_a_package_says_what_is_in_it(client, box, his_folder):  # noqa: F811
    found = client.get("/box/centre/lessons", headers=box.line.head).json()
    assert found and all(p["avatar"] == "eitan" and p["files"][0]["path"] == package.ABOUT and all(len(f["sha256"]) == 64 and f["bytes"] >= 0 for f in p["files"]) for p in found)


def test_a_key_that_is_gone_opens_nothing(box, his_folder):  # noqa: F811
    assert box.round(lessons=True)
    sealed = next(f for f in (box.folder / "store").iterdir())
    with pytest.raises(seal.Broken):
        b"".join(seal.pieces(sealed, seal.Key(bytes(32)), sealed.name))
