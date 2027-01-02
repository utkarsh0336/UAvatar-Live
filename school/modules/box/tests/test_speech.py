"""The ear and the voice of a classroom PC without internet (school/boxed/speech.py), with stand-ins for both: the real ones need Windows and the folder of the ear, and are tried by
`python -m school.boxed.spoken`."""
from __future__ import annotations

import io
import json
import threading
import time
import wave
from types import SimpleNamespace

import httpx
import pytest

from school import db
from school.boxed import app, pack, speech
from school.boxed.place import free
from school.modules.classroom import api, bridge, teacher
from school.modules.classroom.tests.test_classroom import joined, lesson, practice, running  # noqa: F401

LOUD, QUIET = b"\x00\x20" * 16000, bytes(32000)
SECRET = "my dog is called Biscuit"


def sound(seconds: float = 0.5) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(b"\x00\x10" * int(16000 * seconds))
    return out.getvalue()


class Ear:
    said, asked = "What does 3x mean?", 0

    def hear(self, data: bytes) -> tuple[str, float]:
        self.asked += 1
        return self.said, 0.9


class Voice:
    def __init__(self) -> None:
        self.read = []
        self.windows = SimpleNamespace(close=lambda: None)

    def speaks(self) -> list[str]:
        return ["en"]

    def say(self, text: str, pace: float = 1.0, manner: str = "") -> bytes | None:
        if text == "broken":
            raise ValueError(SECRET)
        self.read.append((text, pace, manner))
        return sound() if text.isascii() else None


def quiet(data: bytes) -> str:
    return "quiet" if not any(data) else "two" if data[:2] == b"\x00\x02" else ""


@pytest.fixture
def here(monkeypatch, practice, tmp_path):  # noqa: F811
    """The second program of a box with an ear, with stand-ins, and the class asks it as on a box."""
    monkeypatch.delenv("CLASSROOM_TEACHER")
    port = free()
    monkeypatch.setenv("TRAINER_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("SCHOOL_BOX_EAR", "1")
    monkeypatch.setattr(teacher, "_module1", {})
    teacher._alive.clear()
    made = speech.Speech(Ear, Voice, tmp_path / speech.NOTE, quiet)
    for t in made.loading:
        t.join(5)
    made.ear.asked = 0
    server = speech.serve(made, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(speech=made, url=f"http://127.0.0.1:{port}", port=port)
    for line in list(bridge._lines.values()):
        line.close()
    bridge._lines.clear()
    server.shutdown()
    server.server_close()
    teacher._alive.clear()
    bridge._sounds.clear()


def test_the_class_asks_it_as_it_asks_the_big_service(here):
    him = teacher.chosen("eitan")
    assert him.kind == "module1" and him.can() == {"voice": "this_pc", "speaks": ["en"], "hears": ["en"]}
    assert him.hear(LOUD, "en") == ("What does 3x mean?", 0.9, "")
    wav, seconds, stand_in = him.voice("It is x, plus x.", pace=1.2, manner="clear")
    assert wav[:4] == b"RIFF" and seconds == 0.5 and stand_in, "it is never called his own voice"
    assert here.speech.voice.read == [("It is x, plus x.", 1.2, "clear")]
    assert him.voice("שלום") is None, "no voice here reads Hebrew: the class reads it"


def test_hebrew_and_arabic_are_never_given_to_the_english_ear(here):
    him = teacher.chosen("eitan")
    assert [him.hear(LOUD, x) for x in ("he", "ar")] == [None, None] and here.speech.ear.asked == 0
    assert teacher.of_this_pc(him.can(), "he") == {"voice": False, "ear": "language"} and teacher.of_this_pc(him.can(), "en") == {"voice": True, "ear": "yes"}
    assert teacher.of_this_pc({"voice": "windows", "speaks": ["en"], "hears": ["en"]}, "en") is None, "only a classroom PC says it"
    assert teacher.of_this_pc({}, "en") is None


def test_silence_and_two_at_once_are_not_written_down_as_words(here):
    him = teacher.chosen("eitan")
    assert him.hear(QUIET, "en") == ("", 0.0, "") and him.hear(QUIET, "en", room=True) == ("", 0.0, "quiet")
    two = b"\x00\x02" * 16000
    assert him.hear(two, "en", room=True) == ("", 0.0, "two") and here.speech.ear.asked == 0
    assert him.hear(two, "en").text, "on the own device only one holds the button"


def test_a_guess_is_no_question():
    part = lambda text, sure, silent=0.0, again=0.9: SimpleNamespace(text=f" {text}", avg_logprob=sure, no_speech_prob=silent, compression_ratio=again, tokens=[1] * 8)
    assert speech.sentence([part("What does 3x mean?", -0.52)]) == ("What does 3x mean?", 0.59)
    assert speech.sentence([part("What is better than to guess?", -0.68)]) == ("", 0.0), "was: What is photosynthesis? in a loud room"
    assert speech.sentence([part("Thank you.", -0.2, silent=0.9)]) == speech.sentence([part("the the the", -0.1, again=6)]) == speech.sentence([]) == ("", 0.0)
    assert speech.sentence([part("It is x,", -0.1), part("plus x.", -0.1)])[0] == "It is x, plus x."


def test_only_the_box_of_this_pc_asks(here):
    at = f"{here.url}/avatars/eitan/hear"
    assert httpx.post(at, content=LOUD).status_code == 200
    for _ in range(20):  # the sound is taken before the no: else Windows breaks the line, by chance, before the answer is read
        assert httpx.post(at, content=LOUD, headers={"Origin": "https://evil.example"}).status_code == 403, "a page of the internet in the browser of this PC"
    assert httpx.get(f"{here.url}/avatars/eitan/class", headers={"Host": "evil.example"}).status_code == 403
    assert httpx.post(at, content=bytes(speech.LONGEST + 2)).status_code == 422 and httpx.post(at, content=b"").status_code == 422
    assert httpx.get(f"{here.url}/avatars/..%2f..%2fkey").status_code == 404 and httpx.post(f"{here.url}/avatars/eitan/lessons/x", json={}).status_code == 404


def test_no_word_is_written_down_anywhere(here, tmp_path, capfd):
    Ear.said = SECRET
    try:
        assert teacher.chosen("eitan").hear(LOUD, "en").text == SECRET
        answer = httpx.post(f"{here.url}/avatars/eitan/say", json={"text": "broken"})
        assert answer.status_code == 500 and SECRET not in answer.text
    finally:
        Ear.said = "What does 3x mean?"
    said = capfd.readouterr()
    assert SECRET not in said.out + said.err and "hear" not in said.err
    assert not [f for f in tmp_path.rglob("*") if f.is_file()], "no sound and no text on the disk"


def test_when_windows_refuses_the_library_the_class_types_and_look_says_why(monkeypatch, tmp_path):
    """Smart App Control: on the laptop of module 1 it did not let this library load."""
    def refused():
        e = OSError(13, "An Application Control policy has blocked this file")
        e.winerror = 4551
        raise e
    made = speech.Speech(refused, Voice, tmp_path / speech.NOTE, quiet)
    for t in made.loading:
        t.join(5)
    assert made.state == "not_allowed" and made.can() == {"voice": "this_pc", "speaks": ["en"], "hears": []} and made.hear(LOUD, "en", False)[0] == 409
    assert "Smart App Control" in (tmp_path / speech.NOTE).read_text("utf-8")
    assert teacher.of_this_pc(made.can(), "en") == {"voice": True, "ear": "away"}
    assert speech.why(ImportError("DLL load failed while importing _ext: An Application Control policy has blocked this file.")) == "not_allowed"
    assert speech.why(ImportError("DLL load failed while importing _ext: The specified module could not be found.")) == "library_missing"
    assert speech.why(RuntimeError("model.bin is broken")) == "broken"


def ask_aloud(client, as_, lesson, who="student1@haifa"):  # noqa: F811
    return client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_(who), content=LOUD)


def test_a_spoken_question_gets_a_spoken_answer(client, as_, here, lesson):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    answer = ask_aloud(client, as_, lesson)
    assert answer.status_code == 201 and answer.json()["text"] == "What does 3x mean?", answer.text
    assert answer.json()["state"] in ("answered", "not_sure"), answer.text
    with db.pool().connection() as c:
        parts = c.execute("select answer from classroom.question where id = %s", (answer.json()["id"],)).fetchone()["answer"]["parts"]
    heard = client.get(f"/classroom/sessions/{lesson['id']}/teacher/{parts[0]['audio']}", headers=as_("teacher@haifa"))
    assert parts[0]["audio"].startswith("live/") and heard.status_code == 200 and heard.content[:4] == b"RIFF"
    script = client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()
    assert script["teacher"]["hears"] and script["teacher"]["this_pc"] == {"voice": True, "ear": "yes"}


def test_a_lesson_that_was_planned_without_an_ear_has_one_here(client, as_, here, monkeypatch, lesson):  # noqa: F811
    with db.pool().connection() as c:
        c.execute("update classroom.run set teacher = 'practice' where session_id = %s", (lesson["id"],))  # as it comes down from a centre without the service of module 1
    script = lambda: client.get(f"/classroom/sessions/{lesson['id']}/script", headers=as_("teacher@haifa")).json()["teacher"]
    assert script()["hears"]
    monkeypatch.delenv("SCHOOL_BOX_EAR")
    assert not script()["hears"] and "this_pc" not in script(), "without the choice everything is as before"


def test_the_yes_of_the_parents_and_the_switch_of_the_school_count_here_too(client, as_, here, lesson, monkeypatch):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    real = api.ask
    monkeypatch.setattr(api, "ask", lambda what, *a, **k: False if what == "people.agreed" and a[-1] == "voice" else real(what, *a, **k))
    no = ask_aloud(client, as_, lesson)
    assert no.status_code == 403 and no.json()["code"] == "no_voice_yes" and here.speech.ear.asked == 0, "no yes: the sound does not even reach the ear"
    monkeypatch.setattr(api, "ask", real)
    monkeypatch.setattr(api, "he_answers", lambda c, school: False)
    off = ask_aloud(client, as_, lesson)
    assert off.status_code == 201 and off.json()["state"] == "waiting" and off.json()["note"] == "no_answers"
    assert not [text for text, *_ in here.speech.voice.read if not text.startswith("Is it clear now?")], "nothing is answered aloud; that one is a fixed sentence of the class, made ready in the background"


def test_an_answer_of_a_quiz_may_be_spoken_only_where_an_ear_is(monkeypatch):
    from starlette.responses import PlainTextResponse
    from starlette.testclient import TestClient
    say = lambda ear: TestClient(app.Box(PlainTextResponse("in"), ".", dict, ear=ear)).post(f"/school-api{app.EAR}", content=b"x")
    assert say(False).json()["code"] == "only_centre" and say(True).text == "in"


def test_a_box_without_an_ear_starts_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("UAVATAR_BOX_EAR", raising=False)
    monkeypatch.delenv("SCHOOL_BOX_EAR", raising=False)
    assert speech.folder() is None and speech.stands() == {}
    monkeypatch.setenv("UAVATAR_BOX_EAR", str(tmp_path))
    assert speech.folder() is None, "a folder without the model is none"


def test_it_ends_with_the_box_and_says_what_is_missing(tmp_path, monkeypatch):
    """The real program, with a folder in which nothing is: no ear, and it does not stay when the box ends."""
    (tmp_path / "ear/model").mkdir(parents=True)
    (tmp_path / "ear/model/model.bin").write_bytes(b"x")
    monkeypatch.setenv("UAVATAR_BOX_EAR", str(tmp_path / "ear"))
    port = free()
    program = speech.begin(speech.folder(), port, tmp_path / speech.NOTE, tmp_path)
    try:
        end, state = time.monotonic() + 60, {}
        while time.monotonic() < end and state.get("ear") in (None, "loading"):
            assert program.poll() is None, "it ended by itself"
            try:
                state = httpx.get(f"http://127.0.0.1:{port}/state", timeout=5).json()
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        assert state["ear"] == "library_missing" and (tmp_path / speech.NOTE).is_file()
    finally:
        speech.end(program)
    assert program.poll() is not None


def test_it_comes_back_when_it_ends_in_the_middle_of_a_class_and_not_after_the_box(tmp_path):
    (tmp_path / "model").mkdir()
    port = free()
    kept = speech.Kept(lambda: speech.begin(tmp_path, port, tmp_path / speech.NOTE, tmp_path))
    try:
        first = kept.program
        first.kill()
        end = time.monotonic() + 30
        while kept.program is first and time.monotonic() < end:
            time.sleep(0.1)
        assert kept.program is not first and kept.program.poll() is None
    finally:
        kept.end()
    last = kept.program
    time.sleep(speech.SOON + 0.5)
    assert kept.program is last and last.poll() is not None


def test_who_waits_longer_than_the_class_does_is_let_go(monkeypatch):
    """A class of thirty asks at once, and one is heard after the other: the class waits 12 seconds. What nobody waits for any more is not worked on, or the next question waits for it too."""
    monkeypatch.setattr(speech, "WAITS", 0.1)
    ear = speech.Ear(None)
    with ear.lock, pytest.raises(TimeoutError):
        ear.hear(LOUD)


# ---- the folder for the stick

def made_up(folder, files: dict[str, str]):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, "utf-8")
    return folder


@pytest.fixture
def small(tmp_path, monkeypatch):
    """Small folders in the place of the big ones, so that the packing itself is tried in a moment."""
    tag = f"cp{pack.sys.version_info[0]}{pack.sys.version_info[1]}"
    packages = made_up(tmp_path / "site-packages", {**{f"{n}/__init__.py": n for n in pack.EARS if n != "numpy.libs"}, f"ctranslate2/_ext.{tag}-win_amd64.pyd": "x", "ctranslate2/cudnn64_9.dll": "of NVIDIA", "ctranslate2/ctranslate2.dll": "x",
                                                   "numpy.libs/msvcp140-a4c2.dll": "of Microsoft", "av/__init__.py": "GPL", "av.libs/libx264.dll": "GPL", "espeakng_loader/__init__.py": "GPL", "huggingface_hub/__init__.py": "loads",
                                                   "faster_whisper-1.2.1.dist-info/METADATA": "Name: faster-whisper\nVersion: 1.2.1\nLicense: MIT\n", "faster_whisper-1.2.1.dist-info/LICENSE": "MIT License",
                                                   "numpy-2.5.4.dist-info/METADATA": "Name: numpy\nVersion: 2.5.4\nLicense-Expression: BSD-3-Clause\n", "numpy-2.5.4.dist-info/licenses/LICENSE.txt": "BSD"})
    model = made_up(tmp_path / "whisper-base.en", {"model.bin": "numbers", "README.md": "---\nlicense: mit\n---\n"})
    monkeypatch.setattr(pack, "program", lambda to: made_up(to, {"school/a.py": "1"}))
    monkeypatch.setattr(pack.prepare, "ready", lambda: True)
    monkeypatch.setattr(pack.prepare, "folder", lambda: made_up(tmp_path / "env", {"Lib/site-packages/b.py": "2"}))
    monkeypatch.setattr(pack, "postgres", lambda: made_up(tmp_path / "pg", {"bin/postgres.exe": "3"}) / "bin")
    monkeypatch.setattr(pack.sys, "base_prefix", str(made_up(tmp_path / "python", {"python.exe": "4"})))
    return tmp_path, made_up(tmp_path / "pages", {"school.html": "5"}), (packages, model)


def test_the_folder_with_an_ear_is_the_same_folder_and_one_more(small):
    tmp, pages, heard = small
    pack.pack(tmp / "without", pages)
    pack.pack(tmp / "with", pages, heard)
    files = lambda name: {f.relative_to(tmp / name).as_posix(): f.read_bytes() for f in (tmp / name).rglob("*") if f.is_file() and f.name != pack.LIST}
    without, with_ear = files("without"), files("with")
    assert not [n for n in without if n.startswith(pack.EAR)] and {n: b for n, b in with_ear.items() if not n.startswith("speech/")} == without, "without --ear nothing is different"
    marks = json.loads((tmp / "with" / pack.LIST).read_text("utf-8"))
    assert set(marks) == set(with_ear) and pack.check(tmp / "with") == []
    (tmp / "with/speech/model/model.bin").write_text("other numbers", "utf-8")
    assert pack.check(tmp / "with") == ["speech/model/model.bin"], "a model that somebody exchanged is found"


def test_what_may_not_be_passed_on_is_not_on_the_stick_and_every_licence_has_a_name(small):
    tmp, pages, heard = small
    pack.pack(tmp / "with", pages, heard)
    there = {f.relative_to(tmp / "with/speech").as_posix() for f in (tmp / "with/speech").rglob("*") if f.is_file()}
    assert not [n for n in there if any(x in n for x in ("av/", "av.libs", "x264", "espeak", "phonemizer", "cudnn", "huggingface", "onnxruntime"))], there
    assert (tmp / "with/speech/packages/ctranslate2/msvcp140.dll").read_text("utf-8") == "of Microsoft", "a fresh Windows has not got this library"
    names = (tmp / "with/speech/LICENCES.txt").read_text("utf-8")
    assert "whisper-base.en: mit" in names and "faster_whisper 1.2.1: MIT" in names and "numpy 2.5.4: BSD-3-Clause" in names and "No file of it is here" in names
    assert "has to be laid beside" not in names, "the text that the maker of the model left out is one of ours"
    assert {"licences/faster_whisper/LICENSE", "licences/numpy/licenses-LICENSE.txt", "licences/model/LICENSE"} <= there and "OpenAI" in (tmp / "with/speech/licences/model/LICENSE").read_text("utf-8")
    assert {f.stem for f in pack.TEXTS.glob("*.txt")} == {"model", "ctranslate2", "tokenizers"}


def test_a_licence_without_its_text_is_said(small, monkeypatch):
    tmp, pages, heard = small
    monkeypatch.setattr(pack, "TEXTS", tmp / "nothing")
    pack.pack(tmp / "with", pages, heard)
    assert "has to be laid beside" in next(x for x in (tmp / "with/speech/LICENCES.txt").read_text("utf-8").splitlines() if x.startswith("whisper-base.en"))


def test_the_licence_of_whisper_is_not_laid_beside_a_model_under_another_one(small):
    tmp, pages, (packages, model) = small
    (model / "README.md").write_text("---\nlicense: apache-2.0\n---\nA model that somebody else trained", "utf-8")
    pack.pack(tmp / "with", pages, (packages, model))
    line = next(x for x in (tmp / "with/speech/LICENCES.txt").read_text("utf-8").splitlines() if x.startswith("whisper-base.en"))
    assert "apache-2.0" in line and "has to be laid beside" in line and not (tmp / "with/speech/licences/model").exists()


def test_an_ear_that_is_not_there_or_of_another_python_is_said_before_anything_is_copied(small, tmp_path):
    tmp, pages, (packages, model) = small
    with pytest.raises(SystemExit, match="tokenizers"):
        (packages / "tokenizers").rename(tmp / "away")
        pack.ear(tmp / "x", packages, model)
    (tmp / "away").rename(packages / "tokenizers")
    next((packages / "ctranslate2").glob("_ext*")).rename(packages / "ctranslate2/_ext.cp39-win_amd64.pyd")
    with pytest.raises(SystemExit, match="another Python"):
        pack.ear(tmp / "x", packages, model)
    assert not (tmp / "x").exists()


def test_the_installer_takes_the_ear_along_only_when_the_stick_has_one():
    text = pack.Path(pack.__file__).with_name("install.ps1").read_text("ascii")
    assert '$ear = Test-Path (Join-Path $PSScriptRoot "speech")' in text and "if ($ear) { $lines =" in text and "UAVATAR_BOX_EAR=%~dp0speech" in text
