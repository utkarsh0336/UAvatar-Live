"""The service of prompt 2, asked over its real port: every call, and everything that can go wrong with it."""
from __future__ import annotations

import asyncio
import errno
import http.client
import io
import json
import os
import re
import shutil
import socket
import stat
import tempfile
import threading
import time
import unittest
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import httpx
from fastapi.routing import APIRoute
from PIL import Image

from ..contract import Avatar, Lesson, Yes, calls, schema
from ..contract.models import FacePicture
from ..files import safe, write
from ..lists import load
from ..live import timeline
from ..names import PICTURES
from ..service import avatars, states
from ..service.kit import KEPT
from .. import small_models
from ..settings import data
from .helper import KIT, WithService, drawn, said, small_eitan, unlike, with_small_models

NOA = data() / "site-media/studio/noa"

STATES = ("draft", "checking", "first_yes", "first_yes given", "training", "second_yes", "ready", "stopped checking", "stopped training", "failed checking", "failed training")


class TheCalls(WithService):
    def put(self, id: str, here: str) -> None:
        """Brings an avatar into one of the STATES, without a run. Voices and words are there, so that only the state decides."""
        state, _, more = here.partition(" ")
        with self.ask.store.edit(id) as (a, _):
            a.state, a.before = state, more if state in ("stopped", "failed") else None
            for v in a.voices:
                v.state = "done"
            for part in a.parts:
                part.word, part.again = "good", 0
            a.yes = Yes(first=datetime.now(timezone.utc) if here not in ("draft", "checking", "first_yes") else None)

    def test_the_service_keeps_the_contract(self):
        self.assertEqual(schema.openapi(self.ask.running.server.config.app), schema.openapi(calls.app))

    def test_every_call(self):
        ask = self.ask
        id = ask.new("Noor", look="woman", voice_words=" calm, about 35 ")
        self.assertRegex(id, "^noor-[0-9a-f]{4}$")
        self.assertEqual([(a["id"], a["name"], a["state"], a["percent"]) for a in ask("avatars")], [(id, "Noor", "draft", 0)])
        a = ask.avatar(id)
        self.assertEqual([len(x) for x in (a.steps, a.parts, a.pictures, a.voices, a.poses, a.movements, a.expressions)], [8, 8, 27, 4, 8, 80, 16])
        self.assertEqual((a.look, a.voices[0].about, a.voices[0].says.count("Noor")), ("woman", "calm, about 35", 1))
        self.assertEqual({r.state for r in (*a.pictures, *a.voices, *a.poses, *a.movements, *a.expressions)}, {"missing"})

        self.assertEqual(ask("change", id, data={"name": "Noor B", "look": "man"})["name"], "Noor B")
        front, dog = ask.send(id, "head_front", "my dog")
        self.assertEqual((front["photo"]["place"], dog["photo"]["place"], front["photo"]["size"]), ("head_front", "", [1100, 1300]))
        a = Avatar(**ask("move_photo", id, dog["photo"]["id"], json={"place": "head_back"}))
        self.assertEqual({p.id for p in a.pictures if p.by_me}, {"head_front", "head_back"})
        self.assertEqual((a.face, a.steps[0].state), (front["photo"]["file"], "done"))
        picture = ask("file", id, a.face)
        self.assertEqual((picture.headers["content-type"], Image.open(io.BytesIO(picture.content)).size), ("image/jpeg", (1100, 1300)))
        self.assertEqual(len(ask("delete_photo", id, dog["photo"]["id"])["photos"]), 1)
        self.assertEqual(len(list((self.data / "avatars" / id / "photos").iterdir())), 1)

        with ask.http.stream("GET", f"/avatars/{id}/events") as stream:
            self.assertEqual(next(said(stream))["state"], "draft")
        ask.used.add("events")
        zipped = ask("export_avatar", id, json={"what": "everything"}).content
        self.assertEqual(ask("delete", id, json={"name": "Noor B"}).status_code, 204)
        self.assertEqual(ask("avatars"), [])
        self.assertEqual(ask("import_avatar", files={"file": zipped})["id"], id)

        self.assertEqual(ask("check", id, json={})["state"], "checking")
        self.assertEqual(ask("stop", id)["state"], "stopped")
        self.assertEqual(ask("go_on", id, json={})["state"], "checking")
        self.assertEqual(ask.until(id).state, "first_yes")
        self.assertEqual(ask("look", id, json={"item": "pictures/head_neutral", "word": "good"})["state"], "first_yes")
        self.assertEqual(ask("approve", id, json={"which": "first", "voice": "calm"})["voice"], "calm")
        self.assertEqual([(p["id"], p["ready"], len(p["training"])) for p in ask("places", params={"avatar": id})],
                         [("practice", True, 8), ("desktop", False, 1), ("amd", False, 1), ("modal", False, 1), ("runpod", False, 8)])
        self.assertEqual(ask.train(id)["state"], "training")
        self.assertEqual([s["place"] for s in ask("stop_all")], ["practice"])
        self.assertEqual(ask.avatar(id).state, "stopped")
        self.put(id, "second_yes")
        self.assertEqual(ask("verdict", id, json={"part": "look", "word": "good"})["parts"][2]["word"], "good")
        self.assertEqual(ask("questions", id), [])
        for question, why in (("Who wins tonight?", "another subject"), ("Why is it called x?", "not sure")):
            ask.running.service._pass_on(id, "equation-1", question, "s09", why)
        self.assertEqual([(q["question"], q["why"]) for q in ask("questions", id)], [("Why is it called x?", "not sure"), ("Who wins tonight?", "another subject")])
        self.assertEqual(len(ask("leads")["leads"]), 9)  # test_leads.py goes their whole way
        with self.refused(422, "an adult"):
            ask("add_lead", data={"movement": "up", "adult": "false"}, files={"film": ("me.mp4", b"0"), "consent": ("form.pdf", b"%PDF-1.4")})
        with self.refused(404, "no film"):
            ask("use_lead", "up", json={"on": True})
        ask("delete_lead", "up")
        self.assertEqual(ask.used, {r.name for r in calls.app.routes if isinstance(r, APIRoute)})

    def test_what_is_allowed_in_which_state(self):
        before = "draft, first_yes, first_yes given, stopped checking, failed checking"
        allowed = {
            ("move_photo", "x"): before, ("delete_photo", "x"): before, ("change", "look"): before, ("change", "name"): ", ".join(STATES),
            ("check", ""): "draft, first_yes, first_yes given, second_yes, ready, stopped training, failed training", ("approve", "first"): "first_yes, first_yes given",
            ("train", ""): "first_yes given, second_yes, ready", ("approve", "second"): "second_yes",
            ("verdict", "good"): "first_yes, first_yes given, second_yes", ("verdict", "again"): "first_yes, first_yes given, second_yes, ready",
            ("stop", ""): "checking, training", ("go_on", ""): "stopped checking, stopped training, failed checking, failed training",
            ("export_avatar", ""): ", ".join(s for s in STATES if s not in ("checking", "training"))}
        bodies = {("move_photo", "x"): {"json": {"place": ""}}, ("check", ""): {"json": {}}, ("train", ""): {"json": {"place": "practice", "gpus": 1}}, ("go_on", ""): {"json": {}},
                  ("export_avatar", ""): {"json": {}}, ("change", "name"): {"data": {"name": "Noor"}}}
        id, said_first = self.ask.new(), {}
        no_runs = mock.patch.object(avatars.Service, "_run")
        no_runs.start()
        self.addCleanup(no_runs.stop)
        for (call, more), good in allowed.items():
            for here in STATES:
                self.put(id, here)
                body = bodies.get((call, more)) or ({"json": {"which": more, "voice": "calm"}} if call == "approve" else
                                                    {"json": {"part": "pictures" if here.startswith("first") else "look", "word": more}} if call == "verdict"
                                                    else {"data": {"look": {"man": "woman", "woman": "man"}[self.ask.store.avatar(id).look]}} if more == "look" else {})
                path = (id, more) if more == "x" else (id,)
                try:
                    self.ask(call, *path, **body)
                    status = 200
                except Exception as e:
                    status, say = e.status, e.problem.say
                with self.subTest(call=call, more=more, here=here):
                    self.assertEqual(status == 409, here not in good.split(", "), status)
                if status == 409:
                    self.assertRegex(say, r"^[A-Z].+\.$")
                    said_first[here] = said_first.get(here, set()) | {say}
        self.assertIn("First add photos and start the check.", said_first["draft"])
        self.assertIn("First look at the pictures, choose a voice and say yes.", said_first["first_yes"])
        self.assertEqual({here for row in states.TABLE.values() for here in row} - set(STATES), set())
        self.assertEqual(set(states.ALL), set(STATES))

    def test_a_change_of_the_photos_leads_back_to_the_draft(self):
        id = self.ask.new()
        for here in ("first_yes given", "stopped checking", "failed checking"):
            self.put(id, here)
            self.ask.send(id, "head_front")
            a = self.ask.avatar(id)
            self.assertEqual((a.state, a.before, a.yes.first), ("draft", None, None))  # I have to look at the pictures again
        self.put(id, "ready")
        with self.refused(409, "trained with the photos that it has"):
            self.ask.send(id, "head_front")
        self.assertEqual(len(self.ask.avatar(id).photos), 3)

    def test_the_school_finds_his_voice_in_the_running_service(self):
        """web.py adds these calls itself: without them every class is silent, and no test of the calls alone would see it."""
        id = self.ask.new()
        self.assertEqual(self.ask.http.get(f"/avatars/{id}/lessons").json(), [])
        self.assertEqual(self.ask.http.get(f"/avatars/{id}/class").status_code, 200)
        self.assertEqual(self.ask.http.get(f"/avatars/{id}/lessons", headers={"Origin": "https://example.com"}).status_code, 403)
        self.assertEqual(self.ask.http.get("/avatars/nobody/lessons").status_code, 404)

    def test_only_my_own_pages_may_ask(self):
        ask, port = self.ask, self.ask.running.port
        id = ask.new()
        for headers in ({"Origin": "https://example.com"}, {"Origin": "http://127.0.0.1:9999"}, {"Origin": "http://127.0.0.1.example.com:5173"}, {"Origin": "null"},
                        {"Origin": f"https://127.0.0.1:{port}"}, {"Host": "example.com"}, {"Host": f"example.com:{port}"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
            for call, path, more in (("avatars", (), {}), ("create", (), {"data": {"name": "Foreign"}}), ("delete", (id,), {"json": {"name": "Noor"}}), ("events", (id,), {})):
                with self.subTest(headers=headers, call=call), self.refused(403, "may not use the service"):
                    ask(call, *path, headers=headers, **more)
        for origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}", "http://127.0.0.1:5173", "http://localhost:5173"):
            for site in ("same-origin", "same-site", "cross-site"):  # localhost and 127.0.0.1 are two sites for a browser
                self.assertEqual([a["id"] for a in ask("avatars", headers={"Origin": origin, "Sec-Fetch-Site": site})], [id])
        for site in ("none", "same-origin"):  # the address bar, or a picture in my own page
            self.assertEqual(len(ask("avatars", headers={"Sec-Fetch-Site": site})), 1)
        self.assertNotIn("access-control-allow-origin", ask("change", id, data={}, headers={"Origin": "http://localhost:5173"}) and ask.http.get("/avatars").headers)

    def test_the_live_lesson_needs_a_finished_lesson_and_foreign_pages_do_not_reach_it(self):
        id = self.ask.new()
        for headers, words, said in (({}, "no finished sample lesson", ["websocket.accept", "websocket.close"]), ({b"origin": b"https://example.com"}, "may not use", ["websocket.close"])):
            answers = []

            async def receive() -> dict:
                return {"type": "websocket.connect"}

            async def send(message: dict) -> None:
                answers.append(message)
            asyncio.run(self.ask.running.server.config.app({"type": "websocket", "path": f"/avatars/{id}/live", "query_string": b"", "subprotocols": [], "headers": [(b"host", b"127.0.0.1"), *headers.items()]}, receive, send))
            self.assertEqual([m["type"] for m in answers], said)
            self.assertIn(words, answers[-1]["reason"])

    def test_the_live_face_comes_only_if_the_page_asks_for_it(self):
        """Each picture directly behind its message, with its sentence, its second in it and the mood of the rules. Without a graphics card it is the stand-in, and it says so."""
        id, lesson, tone = self.ask.checked(), load("sample_lesson"), io.BytesIO()
        with wave.open(tone, "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(b"\0\x20\0\xe0" * 24000)
        with self.ask.store.edit(id) as (a, _):
            made = next(r for r in a.others if r.id == "lesson")
            made.state, made.practice, made.file = "done", True, "lesson/try-01/lesson.json"
        folder = self.data / "avatars" / id / "lesson/try-01"
        write(folder / "lesson.json", json.dumps(lesson).encode())
        for step in lesson["steps"][:3]:
            write(folder / step["audio"], tone.getvalue())

        async def begin(asks: bool) -> list[dict]:
            up, got, enough = asyncio.Queue(), [], asyncio.Event()

            async def send(message: dict) -> None:
                got.append(message)
                if message.get("bytes"):
                    enough.set()
            up.put_nowait({"type": "websocket.connect"})
            up.put_nowait({"type": "websocket.receive", "text": json.dumps({"type": "hello", "lesson": lesson["id"], "face": asks})})
            line = asyncio.create_task(self.ask.running.server.config.app({"type": "websocket", "path": f"/avatars/{id}/live", "query_string": b"", "subprotocols": [], "headers": [(b"host", b"127.0.0.1")]}, up.get, send))
            try:
                await asyncio.wait_for(enough.wait(), 20 if asks else 1)
            except TimeoutError:
                self.assertFalse(asks, "no picture came")
            up.put_nowait({"type": "websocket.disconnect", "code": 1000})
            await asyncio.wait_for(line, 10)
            return got
        got = [m for m in asyncio.run(begin(True)) if m["type"] == "websocket.send"]
        first = next(i for i, m in enumerate(got) if m.get("bytes"))
        said = FacePicture.model_validate_json(got[first - 1]["text"])
        self.assertEqual((said.sound, said.at, said.expression, said.label, said.head), (lesson["steps"][0]["id"], 0, "smile", "Practice face", None))  # nobody is in the drawn photo: no head
        self.assertEqual(got[first]["bytes"][:3], b"\xff\xd8\xff")
        self.assertFalse([m for m in asyncio.run(begin(False)) if m.get("bytes") or '"type":"face"' in m.get("text", "")])

    def test_the_page_with_all_calls(self):
        answer = self.ask.http.get("/docs")
        self.assertEqual(answer.status_code, 200)
        for route in calls.app.routes:
            if isinstance(route, APIRoute):
                self.assertIn(f"</b> {route.path_format}</code>", answer.text)
        self.assertNotRegex(answer.text, r"https?://|<script|@import")  # nothing from the internet
        for name in re.findall('href="#(.+?)"', answer.text):
            self.assertIn(f'id="{name}"', answer.text)

    def test_wrong_values_get_one_sentence(self):
        id = self.ask.new()
        for status, words, call, path, more in (
                (422, "name: ", "create", (), {"data": {"name": "x" * 21}}), (422, "look: ", "create", (), {"data": {"look": "robot"}}), (422, "Please enter a name", "change", (id,), {"data": {"name": " "}}),
                (422, "gpus: ", "train", (id,), {"json": {"place": "practice", "gpus": 9}}), (422, "colour: ", "check", (id,), {"json": {"colour": "red"}}),
                (404, "does not exist any more", "avatar", ("nobody",), {}), (404, "does not exist any more", "avatar", ("NOBODY",), {}), (404, "does not exist any more", "events", ("nobody",), {}),
                (404, "photo does not exist", "delete_photo", (id, "nothing"), {}), (422, "no such place", "move_photo", (id, "x"), {"json": {"place": "head_top"}})):
            with self.subTest(call=call, words=words), self.assertRaises(Exception) as e:
                self.ask(call, *path, **more)
            self.assertEqual((e.exception.status, words in e.exception.problem.say), (status, True), e.exception)
        for verb, path, status in (("GET", "/nothing", 404), ("PUT", "/avatars", 405)):
            self.assertEqual((self.ask.http.request(verb, path).status_code, self.ask.http.request(verb, path).json()["say"]), (status, "There is no such call."))
        self.assertEqual(self.ask.http.post(f"/avatars/{id}/check", content=b"{", headers={"Content-Type": "application/json"}).status_code, 422)

    def test_a_mistake_in_the_code_and_a_full_disk_get_a_sentence_too(self):
        id, full = self.ask.new(), OSError(errno.ENOSPC, "No space left on device")
        with mock.patch("starlette.datastructures.UploadFile.write", side_effect=full), self.refused(507, "not enough room"):
            self.ask.send(id, "head_front", picture=bytes(5_000_000))  # the answer comes in the middle of the upload
        with mock.patch.object(avatars.Service, "_read", side_effect=full), self.assertLogs("uvicorn.error", "ERROR") as seen:
            with self.refused(507, "not enough room"):
                self.ask.send(id, "head_front")
            logged(seen)
        self.nothing_unfinished()
        self.ask.store.list = None
        with self.assertLogs("uvicorn.error", "ERROR") as seen:
            with self.refused(500, "The service made a mistake"):
                self.ask("avatars")
            logged(seen)  # on Linux the line may come a moment after the answer
        with self.assertLogs("uvicorn.error", "ERROR") as seen:
            self.assertEqual(self.ask.http.get("/avatars").headers["connection"], "close")
            logged(seen)
        self.assertRegex(self.log()[-1], r"GET /avatars \| - \| 500")


def logged(seen, seconds: float = 3) -> None:
    """Waits until the server has written its line into the log."""
    end = time.monotonic() + seconds
    while not seen.records and time.monotonic() < end:
        time.sleep(0.02)


class PhotosAndFiles(WithService):
    def test_27_photos_at_once(self):
        ask = self.ask
        id = ask.new()
        answers = ask.send(id, *PICTURES)
        self.assertEqual([a["photo"]["place"] for a in answers], list(PICTURES))
        a = ask.avatar(id)
        self.assertEqual((len(a.photos), {p.state for p in a.pictures}, a.steps[0].done, a.steps[1].done), (27, {"done"}, 27, 27))
        self.assertEqual(len({p.file for p in a.photos}), 27)
        with self.refused(413, "at most 27 photos"):
            ask.send(id, *PICTURES, "one more")
        one_more = ask.send(id, "IMG head-front 2")[0]
        self.assertEqual((one_more["photo"], one_more["problem"]), (None, "An avatar has 27 photos at most. Delete one first."))
        self.assertEqual(len(self.files(self.data / "avatars" / id / "photos")), 27)
        self.nothing_unfinished()

    def test_what_is_wrong_with_a_photo(self):
        id = self.ask.new()
        for name, data, taken, words in (
                ("a.txt", b"no picture", False, "not a picture that can be read"), ("half.jpg", drawn()[:900], False, "not a picture"), ("empty.png", b"", False, "not a picture"),
                ("big.jpg", drawn() + bytes(25_000_000), False, "Too large: 25 MB"), ("small.png", drawn((800, 600), kind="PNG"), False, "Too small: 800 pixels. The longer side needs 1,024 at least."), ("dark.webp", drawn(light=20, kind="WEBP"), True, "Too dark")):
            with self.subTest(name):
                answer = self.ask("photos", id, files=[("files", (name, data))])[0]
                self.assertEqual((answer["file"], bool(answer["photo"])), (name, taken))
                self.assertIn(words, answer["problem"])
        self.assertEqual([p.problem for p in self.ask.avatar(id).photos], ["Too dark"])  # a photo that is too small is not taken in

    def test_the_same_photo_twice(self):
        ask = self.ask
        id = ask.new()
        first = ask.send(id, "head_front", picture=unlike("head_front"))[0]
        again = io.BytesIO()
        Image.open(io.BytesIO(unlike("head_front"))).resize((1024, 1210)).save(again, "WEBP", quality=70)  # smaller, and saved again
        twice = ask.send(id, "head_45_left", "IMG_0001", picture=again.getvalue())
        self.assertEqual([(a["photo"], a["problem"]) for a in twice], [(None, "This photo is there already: “Front, smiling”.")] * 2)
        self.assertEqual([p.id for p in ask.avatar(id).photos], [first["photo"]["id"]])
        replaced = ask("photos", id, files=[("files", ("new.jpg", again.getvalue()))], data={"place": "head_front"})[0]  # the same photo for its own place: it replaces itself
        self.assertEqual(replaced["problem"], "")

    def test_after_a_delete_one_line_stays(self):
        ask = self.ask
        id = ask.new("Noor Real", person="real")
        ask("change", id, files={"consent": ("signed.pdf", b"%PDF-1.7 my signature")}, data={"rented": "false"})
        ask.send(id, "head_front")
        ask("delete", id, json={"name": "Noor Real"})
        self.assertEqual(self.files(self.data / "avatars"), {})
        line, = (self.data / "deleted.txt").read_text("utf-8").splitlines()
        self.assertRegex(line, r"^20\d\d-\d\d-\d\d \d\d:\d\d [+-]\d{4}  An avatar of a real person was deleted with its photos, results and signed form\.$")
        self.assertNotIn("Noor", line)

    @unittest.skipUnless(KIT.is_dir() and NOA.is_dir() and not small_models.missing(), "the kit or the small models are missing on this device")
    def test_another_person(self):
        """Noa's photos in an avatar with Eitan's front photo: each of them is another person. Without the front photo it is not checked yet."""
        self.ended(self.ask)
        with_small_models(self.data)
        ask = self.ask = self.started()
        id = ask.new()
        mine = ask.send(id, "head_front", picture=(KIT / "photos/head_front.png").read_bytes())[0]["photo"]
        self.assertEqual(mine["place"], "head_front")
        answers = ask("photos", id, files=[("files", (f.name, f.read_bytes())) for f in (NOA / "head-45-left.jpg", NOA / "body-90-right.jpg")])
        self.assertEqual([a["problem"][:31] for a in answers], ["Too small: 720 pixels. The long", "Too small: 922 pixels. The long"])  # her photos of the preview are small
        big = []
        for f in (NOA / "head-45-left.jpg", NOA / "body-90-right.jpg"):
            picture, out = Image.open(f).convert("RGB"), io.BytesIO()
            picture.resize((picture.width * 2, picture.height * 2), Image.LANCZOS).save(out, "JPEG", quality=92)
            big.append((f.name, out.getvalue()))
        answers = ask("photos", id, files=[("files", b) for b in big])
        self.assertEqual([(a["photo"]["place"], a["problem"][:31]) for a in answers], [("head_45_left", "This looks like another person:"), ("body_90_right", "This looks like another person:")])
        ask("delete_photo", id, mine["id"])
        self.assertEqual({c["say"] for p in ask("avatar", id)["photos"] for c in p["checks"] if c["name"] in ("same face", "same face from the side")}, {"Not checked yet: first a photo from the front"})

    def test_the_best_photo_of_a_place_counts(self):
        ask = self.ask
        id = ask.new()
        first, second, third = ask.send(id, "head_front", "IMG head-front 2", "other")
        front = lambda: next(p.file for p in ask.avatar(id).pictures if p.id == "head_front")
        self.assertEqual(front(), second["photo"]["file"])  # the newest
        ask("move_photo", id, third["photo"]["id"], json={"place": "head_front"})
        ask.send(id, "head_front")
        self.assertEqual(front(), third["photo"]["file"])  # the one that I chose myself
        ask("delete_photo", id, third["photo"]["id"])
        ask("photos", id, files=[("files", ("head_front.jpg", drawn(light=10)))])
        self.assertEqual(ask.avatar(id).pictures[0].problem, "")  # a dark one never comes before a good one

    def test_a_photo_for_one_place_takes_the_place_of_the_old_one(self):
        ask = self.ask
        id = ask.new()
        ask.send(id, *PICTURES)  # no room for one more, but for another one
        new = ask("photos", id, data={"place": "head_front"}, files=[("files", ("IMG head_back 7.jpg", drawn()))])[0]["photo"]
        a = ask.avatar(id)
        self.assertEqual((new["place"], new["by_me"], [p.id for p in a.photos if p.place == "head_front"], len(a.photos)), ("head_front", True, [new["id"]], 27))
        self.assertEqual(len(self.files(self.data / "avatars" / id / "photos")), 27)  # the old one is gone from the disk too
        self.assertIsNone(ask("photos", id, data={"place": "head_front"}, files=[("files", ("a.txt", b"no picture"))])[0]["photo"])
        self.assertEqual(ask.avatar(id).pictures[0].file, new["file"])  # only a real picture takes the place
        for place, names, words in (("nowhere", ["a"], "no such place"), ("head_front", ["a", "b"], "takes one photo")):
            with self.refused(422, words):
                ask("photos", id, data={"place": place}, files=[("files", (f"{n}.jpg", drawn())) for n in names])

    def test_hidden_data_goes_and_the_photo_stands_upright(self):
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "The maker of the phone"  # lying on its side
        exif.get_ifd(0x8825).update({1: "N", 2: (18.0, 30.0, 0.0), 3: "E", 4: (73.0, 50.0, 0.0)})  # the place
        out = io.BytesIO()
        Image.new("RGB", (1300, 1100), (170, 170, 170)).save(out, "JPEG", exif=exif, comment=b"a private note")
        self.assertIn(b"The maker", out.getvalue())
        id = self.ask.new()
        photo = self.ask.send(id, "head_front", picture=out.getvalue())[0]["photo"]
        self.assertEqual(photo["size"], [1100, 1300])
        kept = (self.data / "avatars" / id / photo["file"]).read_bytes()
        self.assertEqual((dict(Image.open(io.BytesIO(kept)).getexif()), b"maker" in kept, b"note" in kept), ({}, False, False))

    def test_a_real_person_needs_the_signed_form_first(self):
        ask, form = self.ask, {"consent": ("signed.pdf", b"%PDF-1.7 my signature")}
        id = ask.new("Mira", person="real")
        with self.refused(409, "First add the signed consent form"):
            ask.send(id, "head_front")
        with self.refused(422, "PDF or a picture"):
            ask("change", id, files={"consent": ("form.txt", b"yes")})
        with self.refused(409, "whether rented machines"):
            ask("change", id, data={"rented": "true"})
        a = ask("change", id, files=form)
        self.assertEqual((a["consent"]["rented"], len(ask.send(id, "head_front"))), (False, 1))
        self.assertTrue(ask("change", id, data={"rented": "true"})["consent"]["rented"])
        for path in (a["consent"]["file"], a["consent"]["file"].replace("consent", "CONSENT"), "photos/../" + a["consent"]["file"]):
            with self.subTest(path), self.refused(404, "no such file"):
                ask("file", id, path.replace("..", "%2e%2e"))
        new = ask("change", id, files={"consent": ("photo.png", drawn(kind="PNG"))}, data={"rented": "false"})["consent"]
        self.assertEqual(list(self.files(self.data / "avatars" / id / "consent")), [Path(new["file"]).name])  # the old form is gone
        other = ask.new("Noor")
        ask.send(other, "head_front")
        with self.refused(409, "First add the signed consent form"):
            ask("change", other, data={"person": "real"})  # its photos are here already
        self.assertEqual(ask("create", data={"name": "Mira", "person": "real", "rented": "true"}, files=form)["consent"]["rented"], True)

    def test_strange_file_names(self):
        ask = self.ask
        id, other = ask.new(), ask.new("Other")
        photo = ask.send(id, "head_front")[0]["photo"]["file"]
        (self.data / "secret.png").write_bytes(b"secret")
        for path in ("../../secret.png", "..%2f..%2fsecret.png", "%2e%2e/%2e%2e/secret.png", "..\\..\\secret.png", "%2e%2e%5c%2e%2e%5csecret.png", "photos/../../../secret.png", "photos/..%2f..%2f..%2fsecret.png",
                     str(self.data / "secret.png").replace("\\", "/"), "/" + str(self.data / "secret.png"), f"{photo}:stream", f"{photo}.", f"{photo}%20", f"{photo}%00.png", f"./{photo}", f"photos//{Path(photo).name}",
                     "nul.png", "photos/con.jpg", "photos", "photos/", "", "avatar.json", "events.jsonl", f"../{other}/avatar.json", "photos/nothing.jpg", "x" * 5000 + ".png", "x/" * 2000 + "x.png", "x" * 300 + ".png", "%ff.png"):
            with self.subTest(path):
                page = http.client.HTTPConnection("127.0.0.1", ask.running.port)  # sends the address as it stands here; others clean it first
                page.request("GET", f"/avatars/{id}/files/{path}")
                answer = page.getresponse()
                self.assertEqual((answer.status, b"secret" in answer.read()), (404, False))
                page.close()
        for name in ("../../x.png", "C:\\Windows\\x.png", "/etc/x.png", "con", "x\r\ny.png", "प्रणव.png", "a" * 300 + ".png"):
            answer = ask("photos", id, files=[("files", (name, unlike(name)))])[0]
            self.assertRegex(answer["photo"]["file"], r"^photos/[0-9a-f]{8}\.jpg$")
        self.assertEqual({p.split("/")[1] for p in self.files()}, {"avatar.json", "events.jsonl", "photos"})
        for bad in ("", ".", "..", "/x", "x/", "a//b", "a/../b", "a\\b", "C:x", "a:b", "nul", "a/con.txt", "x.", "x ", "a\nb", "a\0b", "x?", "x" * 256, "x/" * 600 + "x"):
            self.assertFalse(safe(bad), bad)
        self.assertTrue(safe("clips/point_2/try-01/a clip (1).mp4"))

    def test_the_sample_lesson_is_the_only_text_that_goes_out(self):
        id = self.ask.new()
        folder = self.data / "avatars" / id / "lesson/try-01"
        folder.mkdir(parents=True)
        for name in ("lesson.json", "clip.json", "job.json", "practice.json"):
            (folder / name).write_text('{"id": "x"}')
        for name in ("lesson.json", "clip.json"):  # the player reads them
            self.assertEqual(self.ask("file", id, f"lesson/try-01/{name}"), {"id": "x"})
        for name in ("job.json", "practice.json"):
            with self.refused(404, "There is no such file."):
                self.ask("file", id, f"lesson/try-01/{name}")

    def test_the_timeline_of_the_sample_lesson_is_worked_out(self):
        id = self.ask.new()
        folder = self.data / "avatars" / id / "lesson/try-01"
        folder.mkdir(parents=True)
        (folder / "lesson.json").write_text(json.dumps(load("sample_lesson")), "utf-8")
        got = self.ask("file", id, "lesson/try-01/timeline.json")
        self.assertEqual(len(got["cues"]), len(timeline.plan(Lesson(**load("sample_lesson")))))
        self.assertTrue(90 < got["length"] < 130)
        self.assertEqual(set(got["poses"]), {p["id"] for p in load("poses")["poses"]})
        self.assertEqual({p["tip"] for p in got["poses"].values()}, {None})  # only the cut-outs of the kit have their tips
        self.assertEqual(got["stage"]["size"], [1536, 864])
        self.assertFalse((folder / "timeline.json").exists())  # worked out, never stored
        self.assertNotIn("films", got)
        (folder / "speaking.json").write_text('{"cameras": 2, "films": [{"id": "s17-close"}]}', "utf-8")  # his speaking films come with it, always as they are now
        self.assertEqual(self.ask("file", id, "lesson/try-01/timeline.json")["films"], {"cameras": 2, "films": [{"id": "s17-close"}]})
        with self.refused(404, "There is no such file."):
            self.ask("file", id, "timeline.json")  # without a lesson beside it

    def test_a_video_can_be_jumped_through(self):
        id, clip = self.ask.new(), bytes(range(256)) * 3000
        file = self.data / "avatars" / id / "clips/point_2/try-01/clip.mp4"
        file.parent.mkdir(parents=True)
        file.write_bytes(clip)
        get = lambda part: self.ask.http.get(f"/avatars/{id}/files/clips/point_2/try-01/clip.mp4", headers={"Range": part} if part else {})
        size = len(clip)
        for part, start, end in (("bytes=0-", 0, size), ("bytes=0-0", 0, 1), ("bytes=700000-", 700_000, size), ("bytes=5-600000", 5, 600_001), ("bytes=-10", size - 10, size), ("bytes=-9999999", 0, size),
                                 (f"bytes={size - 1}-{size + 50}", size - 1, size)):
            answer = get(part)
            self.assertEqual((answer.status_code, answer.headers["content-range"], answer.content == clip[start:end]), (206, f"bytes {start}-{end - 1}/{size}", True), part)
        whole = get("")
        self.assertEqual((whole.status_code, whole.content == clip, whole.headers["content-type"], whole.headers["accept-ranges"]), (200, True, "video/mp4", "bytes"))
        self.assertIn("immutable", whole.headers["cache-control"])
        for part in (f"bytes={size}-", "bytes=9-3", "bytes=-", "bytes=-0", "bytes=0-1,5-6", "lines=0-1"):
            self.assertEqual((get(part).status_code, get(part).json()["say"][-1]), (416, "."), part)

    def test_a_file_that_gets_shorter_on_its_way_breaks_off(self):
        file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "clip.mp4"
        file.write_bytes(bytes(9))
        with self.assertRaises(OSError):  # and it does not go round for ever
            for _ in zip(range(5), avatars._pieces(file, 0, 19)):
                pass

    def test_a_file_that_is_deleted_on_its_way_breaks_off(self):
        id = self.ask.new()
        (self.data / "avatars" / id / "clip.mp4").write_bytes(bytes(30_000_000))
        with self.assertLogs("uvicorn.error") as told, self.assertRaises(httpx.RemoteProtocolError):
            with self.ask.http.stream("GET", f"/avatars/{id}/files/clip.mp4") as answer:
                next(pieces := answer.iter_raw())
                self.ask.store.remove(id, "clip.mp4")
                for _ in pieces:
                    pass
        self.assertEqual([r.getMessage() for r in told.records], ["ASGI callable returned without completing response."])  # one line, not a page
        self.assertIn("| broken off |", (self.data / "logs/service.log").read_text("utf-8").splitlines()[-1])

    def test_a_paused_video_does_not_stop_me_from_deleting(self):
        id = self.ask.new()
        (self.data / "avatars" / id / "clip.mp4").write_bytes(bytes(30_000_000))
        with self.ask.http.stream("GET", f"/avatars/{id}/files/clip.mp4") as paused:
            next(pieces := paused.iter_raw())  # without the name `pieces` the connection would end here
            began = time.monotonic()
            self.ask("delete", id, json={"name": "Noor"})
            self.assertLess(time.monotonic() - began, 2)  # if somebody held the file, it would take four seconds and then be refused
            del pieces
        self.assertEqual(self.files(), {})

    def test_an_upload_that_breaks_off_in_the_middle(self):
        ask = self.ask
        id = ask.new()
        zipped = ask("export_avatar", id, json={"what": "everything"}).content + bytes(3_000_000)
        before = self.files()
        for hard in (True, False):  # the connection is simply gone, or the browser closes it
            for path, more in ((f"/avatars/{id}/photos", {"files": [("files", (f"{p}.jpg", drawn() + bytes(1_500_000))) for p in PICTURES]}), ("/avatars/import", {"files": {"file": zipped}}),
                               ("/avatars", {"data": {"name": "Half", "person": "real"}, "files": {"consent": b"%PDF-" + bytes(2_000_000)}})):
                whole = httpx.Request("POST", f"http://127.0.0.1:{ask.running.port}{path}", **more)
                body = whole.read()
                head = f"POST {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in whole.headers.items()) + "\r\n"
                with socket.create_connection(("127.0.0.1", ask.running.port)) as s:
                    s.sendall(head.encode() + body[: len(body) * 2 // 3])
                    if hard:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0" if os.name == "nt" else b"\1\0\0\0\0\0\0\0")
        end = time.monotonic() + 10
        while (sum("| 400 |" in line for line in self.log()) < 3 or ask.running.server.server_state.tasks) and time.monotonic() < end:
            time.sleep(0.02)  # the service notices it a moment later
        self.assertEqual(self.files(), before)
        self.nothing_unfinished()
        self.assertEqual([a["problem"] for a in ask.send(id, *PICTURES)], [""] * 27)
        self.nothing_unfinished()

    def test_the_log_holds_nothing_private(self):
        ask = self.ask
        id = ask.new("Zebulon", voice_words="Quietwords")
        ask.send(id, "holiday_in_goa")
        ask("change", id, data={"name": "Zebulona"})
        ask.http.get(f"/avatars/{id}/files/Secretfile.png")
        ask.http.get("/Secretplace?key=Secretvalue")
        with self.assertRaises(Exception):
            ask("delete", id, json={"name": "Wrongname"})
        ask("delete", id, json={"name": "Zebulona"})
        lines = self.log()
        self.assertEqual(len(lines), 7)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \| (GET|POST|PATCH|DELETE) [^|]+ \| ([0-9a-f]{6}|-) \| \d{3} \| \d+ ms \| in [\d.]+ MB, out [\d.]+ MB$")
        self.assertNotRegex("\n".join(lines).lower(), "zebulon|quiet|holiday|goa|secret|wrong")


class AtTheSameMoment(WithService):
    def together(self, *work) -> list:
        """Everything begins at the same moment. The answers, or what was refused."""
        start, answers = threading.Barrier(len(work)), [None] * len(work)

        def do(i, call):
            start.wait()
            try:
                answers[i] = call()
            except Exception as e:
                answers[i] = e
        threads = [threading.Thread(target=do, args=(i, call)) for i, call in enumerate(work)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return answers

    def test_no_change_is_lost(self):
        ask = self.ask
        id = ask.new()
        for round_ in range(5):
            self.together(lambda: ask("change", id, data={"name": f"Noor {round_}"}), lambda: ask("change", id, data={"voice_words": f"calm {round_}"}),
                          lambda: ask("change", id, data={"look": ["man", "woman"][round_ % 2]}), *[lambda p=p: ask.send(id, p) for p in ("head_front", "head_back", "body_front")])
            a = ask.avatar(id)
            self.assertEqual((a.name, a.voice_words, a.look, len(a.photos)), (f"Noor {round_}", f"calm {round_}", ["man", "woman"][round_ % 2], 3 * round_ + 3))
        events = [json.loads(line) for line in (self.data / "avatars" / id / "events.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual([e["id"] for e in events], list(range(1, len(events) + 1)))
        self.assertEqual(sum(e["kind"] == "result" for e in events), 15)
        self.nothing_unfinished()

    def test_the_same_thing_twice(self):
        ask = self.ask
        id = ask.new()
        photo = ask.send(id, "head_front")[0]["photo"]["id"]
        zipped = ask("export_avatar", id, json={"what": "everything"}).content
        for work, second in ((lambda: ask("delete_photo", id, photo), 404), (lambda: ask("delete", id, json={"name": "Noor"}), 404), (lambda: ask("import_avatar", files={"file": zipped}), 409)):
            answers = self.together(work, work)
            self.assertEqual([getattr(a, "status", 0) for a in sorted(answers, key=lambda a: isinstance(a, Exception))], [0, second], answers)
        self.assertEqual(len(ask.avatar(id).photos), 1)
        self.nothing_unfinished()


class Events(WithService):
    def test_after_a_lost_connection_they_go_on(self):
        ask = self.ask
        id = ask.new()
        address = f"/avatars/{id}/events"
        with ask.http.stream("GET", address) as stream:
            self.assertEqual(stream.headers["content-type"].split(";")[0], "text/event-stream")
            events = said(stream)
            now = next(events)
            self.assertEqual((now["kind"], now["id"]), ("state", 1))  # how things stand, not everything that ever happened
            ask.send(id, "head_front")
            new = next(events)
            self.assertEqual((new["kind"], new["item"]), ("result", f"photos/{ask.avatar(id).photos[0].id}"))
        ask("change", id, data={"name": "Noor B"})
        ask.send(id, "head_back", "body_front")
        with ask.http.stream("GET", address, headers={"Last-Event-ID": "2"}) as stream:
            events = said(stream)
            missed = [next(events) for _ in range(4)]
            self.assertEqual([(e["id"], e["kind"]) for e in missed], [(3, "state"), (4, "result"), (5, "result"), (5, "state")])  # and at the end how things stand now
            ask("delete", id, json={"name": "Noor B"})
            self.assertEqual([(e["kind"], e["say"]) for e in events], [("gone", "This avatar does not exist any more.")])  # the last one: the connection ends
        with self.refused(404, "does not exist any more"):
            ask("events", id, headers={"Last-Event-ID": "5"})

    def test_a_new_page_gets_the_last_sentences(self):
        id = self.ask.new()
        a = self.ask.avatar(id)
        for n in range(1, 26):
            self.ask.store.tell(a, "info", f"Sentence {n}.")
            self.ask.store.tell(a, "result", item=f"movements/{n}")
        with self.ask.http.stream("GET", f"/avatars/{id}/events") as stream:
            events = said(stream)
            self.assertEqual([next(events)["say"] for _ in range(20)], [f"Sentence {n}." for n in range(6, 26)])
            self.assertEqual({k: v for k, v in next(events).items() if k in ("id", "kind", "say")}, {"id": 51, "kind": "state", "say": ""})

    def test_a_number_from_the_future_does_no_harm(self):
        id = self.ask.new()
        with self.ask.http.stream("GET", f"/avatars/{id}/events", headers={"Last-Event-ID": "900"}) as stream:
            events = said(stream)
            self.assertEqual(next(events)["id"], 1)
            self.ask("change", id, data={"name": "Noor B"})
            self.assertEqual(next(events)["id"], 2)

    def test_the_service_ends_although_somebody_listens(self):
        id = self.ask.new()
        other = httpx.Client(base_url=self.ask.http.base_url)
        with other.stream("GET", f"/avatars/{id}/events") as stream:
            next(events := said(stream))
            began = time.monotonic()
            self.ended(self.ask)
            self.assertEqual(list(events), [])  # it has ended for the page too
            self.assertLess(time.monotonic() - began, 3)
        other.close()


class TheIndex(WithService):
    def filled(self) -> tuple:
        ids = [self.ask.new(name) for name in ("Noor", "Mira")]
        self.ask.send(ids[0], "head_front", "head_back")
        self.ask("change", ids[1], data={"voice_words": "calm"})
        return self.view(self.ask, ids)

    def view(self, ask, ids) -> tuple:
        return ask("avatars"), [ask("avatar", id) for id in ids], [[e.model_dump() for e in ask.store.events(id, 0)] for id in ids], ids

    def test_deleted_or_damaged_it_comes_back_complete(self):
        before = self.filled()
        for harm in (lambda file: file.unlink(), lambda file: file.write_bytes(b"this is no index at all" * 400), lambda file: file.write_bytes(file.read_bytes()[:5000]), lambda file: file.write_bytes(b"")):
            self.ended(self.ask)
            for file in self.data.glob("index.sqlite?*"):
                file.unlink()
            harm(self.data / "index.sqlite")
            self.ask = self.started()
            self.assertEqual(self.view(self.ask, before[3]), before)

    def test_a_folder_from_the_other_device_is_simply_there(self):
        before = self.filled()
        self.ended(self.ask)
        folder = self.data / "avatars"
        (folder / before[3][0]).rename(folder / "copied-by-hand")
        with open(folder / "copied-by-hand/events.jsonl", "ab") as f:
            f.write(b'{"id": 5, "at": "2026-')  # a power cut
        for name, text in (("empty", None), ("broken", b"{"), ("other-form", b'{"id": "other-form"}'), ("Capital letters", b"{}")):
            (folder / name).mkdir()
            if text:
                (folder / name / "avatar.json").write_bytes(text)
        (folder / "a file.txt").write_bytes(b"")
        self.ask = self.started()
        self.assertEqual({a["id"] for a in self.ask("avatars")}, {"copied-by-hand", before[3][1]})
        self.assertEqual(self.ask.avatar("copied-by-hand").name, "Noor")
        last = self.ask.store.last("copied-by-hand")
        self.ask("change", "copied-by-hand", data={"name": "Noor B"})
        self.assertEqual([e.id for e in self.ask.store.events("copied-by-hand", 0)], list(range(1, last + 2)))
        self.assertEqual(json.loads((folder / "copied-by-hand/events.jsonl").read_text("utf-8").splitlines()[-1])["id"], last + 1)

    def test_one_that_an_older_version_wrote_gets_what_is_new(self):
        id = self.filled()[3][0]
        self.ended(self.ask)
        file = self.data / "avatars" / id / "avatar.json"
        new = json.loads(file.read_text("utf-8"))
        old = json.dumps({k: v for k, v in new.items() if k not in ("others", "parts")})
        file.write_text(old, "utf-8")
        self.ask = self.started()
        self.assertEqual(json.loads(file.read_text("utf-8")), new)
        shutil.copytree(file.parent, self.data / "work/now/other")  # and one from the other device
        (self.data / "work/now/other/avatar.json").write_text(old, "utf-8")
        self.ask("delete", id, json={"name": new["name"]})
        self.ask.store.take_in(self.data / "work/now/other", Avatar.model_validate_json(old))
        self.assertEqual(json.loads(file.read_text("utf-8")), new)

    def test_without_its_form_a_real_person_has_no_consent(self):
        id = self.ask("create", data={"name": "Mira", "person": "real"}, files={"consent": ("form.pdf", b"%PDF-1.7")})["id"]
        self.ended(self.ask)
        (self.data / "avatars" / id / self.view_form(id)).unlink()
        self.ask = self.started()
        self.assertIsNone(self.ask.avatar(id).consent)
        with self.refused(409, "First add the signed consent form"):
            self.ask.send(id, "head_front")

    def view_form(self, id: str) -> str:
        return json.loads((self.data / "avatars" / id / "avatar.json").read_text("utf-8"))["consent"]["file"]

    def test_what_was_not_finished_is_thrown_away_at_the_start(self):
        self.ended(self.ask)
        (self.data / "work/now/photos-x").mkdir()
        (self.data / "work/now/photos-x/half.jpg").write_bytes(b"half")
        (self.data / "work/jobs/noor-1.check.calm.1").mkdir()  # and no avatar is at work with it
        self.ask = self.started()
        self.nothing_unfinished()
        self.assertEqual(list((self.data / "work/jobs").iterdir()), [])

    def test_a_deleted_name_is_gone_while_the_service_still_runs(self):
        id = self.ask.new("Yolanda")
        self.ask("delete", id, json={"name": "Yolanda"})
        for file in self.data.rglob("*"):
            if file.is_file() and file.name.startswith("index.sqlite"):
                self.assertNotIn(b"yolanda", file.read_bytes().lower(), file)
                self.assertNotIn(id.encode(), file.read_bytes(), file)

    def test_a_deleted_name_is_not_in_it_any_more(self):
        id = self.ask.new("Zebulon")
        self.ask("delete", id, json={"name": "Zebulon"})
        self.ended(self.ask)
        for file in self.data.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"zebulon", file.read_bytes().lower(), file)


class ExportAndImport(WithService):
    def trained(self) -> str:
        """An avatar with results: one try that was taken and one that was not."""
        id = self.ask.new()
        self.ask.send(id, "head_front", "head_back")
        folder = self.data / "avatars" / id
        for name in ("clips/point_2/try-01/clip.mp4", "clips/point_2/try-02/clip.mp4", "clips/point_2/try-02/raw/clip.mp4", "pictures/head_neutral/try-01/picture.png",
                     "pictures/head_neutral/try-02/picture.png", "voices/calm/try-01/voice.mp3", "voice/addon/try-01/voice.bin", "consent/form.pdf", "Notizen für später (1).txt", "empty.bin"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(b"" if name == "empty.bin" else os.urandom(70_000))
        with self.ask.store.edit(id) as (a, _):
            a.state = "second_yes"
            for list_, one, file in ((a.movements, "point_2", "clips/point_2/try-02/clip.mp4"), (a.pictures, "head_neutral", "pictures/head_neutral/try-02/picture.png"),
                                    (a.voices, "calm", "voices/calm/try-01/voice.mp3"), (a.others, "voice_addon", "voice/addon/try-01/voice.bin")):
                r = next(r for r in list_ if r.id == one)
                r.state, r.file = "done", file
        return id

    def test_everything_arrives_identical_on_the_other_device(self):
        id = self.trained()
        here = self.files()
        zipped = self.ask("export_avatar", id, json={"what": "everything"})
        self.assertEqual((zipped.headers["content-type"], zipped.headers["content-disposition"]), ("application/zip", f'attachment; filename="{id}.zip"'))
        self.assertIsNone(zipfile.ZipFile(io.BytesIO(zipped.content)).testzip())
        mine = self.ask("avatar", id)
        other = self.folder()
        self.use(other)
        there = self.started()
        self.assertEqual(there("import_avatar", files={"file": zipped.content}), mine)
        self.assertEqual(self.files(other / "avatars"), here)
        self.assertEqual(there("avatars"), self.ask("avatars"))
        self.assertEqual(there.store.events(id, 0), self.ask.store.events(id, 0))
        with self.refused(409, "on this device already"):
            there("import_avatar", files={"file": zipped.content})
        self.assertEqual(self.files(other / "avatars"), here)
        self.nothing_unfinished(there)

    def test_only_what_was_chosen(self):
        id = self.trained()
        names = set(zipfile.ZipFile(io.BytesIO(self.ask("export_avatar", id, json={"what": "chosen"}).content)).namelist())
        everything = {f"{id}/{name}" for name in self.files(self.data / "avatars" / id)} | {"checksums.json"}
        self.assertEqual(everything - names, {f"{id}/clips/point_2/try-01/clip.mp4", f"{id}/pictures/head_neutral/try-01/picture.png"})
        self.assertLess(names, everything)

    def test_a_damaged_or_foreign_file_is_refused(self):
        id = self.trained()
        good = self.ask("export_avatar", id, json={"what": "everything"}).content
        self.ask("delete", id, json={"name": "Noor"})

        def packed(change) -> bytes:
            """The same zip after a change of its files."""
            files = {i.filename: zipfile.ZipFile(io.BytesIO(good)).read(i) for i in zipfile.ZipFile(io.BytesIO(good)).infolist()}
            told = json.loads(files["checksums.json"])
            change(files, told)
            files["checksums.json"] = json.dumps(told).encode()
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                for name, data in files.items():
                    z.writestr(name, data)
            return out.getvalue()

        def named(name):
            def change(files, told):
                files[f"{id}/{name}"] = b"x"
                told["files"][name] = {"size": 1, "sha256": "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881"}
            return change

        addon = good.index(b"voice/addon/try-01/voice.bin") + 5000
        for words, data in {
            "not an exported avatar": b"no zip", "not an exported avatar.": good[:-3000], "not an exported avatar. ": packed(lambda f, t: t.pop("files")), "damaged": good[:addon] + b"\0\1\2" + good[addon + 3:],
            "damaged. Export": packed(lambda f, t: f.update({f"{id}/voice/addon/try-01/voice.bin": b"other"})), "not complete": packed(lambda f, t: f.pop(f"{id}/voice/addon/try-01/voice.bin")), "not complete. Export": packed(lambda f, t: f.update(more=b"x")),
            **{f"not an exported avatar{' ' * i}": packed(named(name)) for i, name in enumerate(("../../x", "../x", "a/../../../x", "/x", "C:/x", "a\\..\\x", "nul", "voice/addon/try-01/voice.bin:x", "VOICE/addon/try-01/voice.bin"))},
            "not an exported avatar\t": packed(lambda f, t: t.update(avatar="..")), "not an exported avatar\n": packed(lambda f, t: (t.update(avatar="nul"), [f.update({n.replace(id, "nul"): f.pop(n)}) for n in list(f)])),
        }.items():
            with self.subTest(words), self.refused(422, words.strip()):
                self.ask("import_avatar", files={"file": data})
        self.assertEqual((self.files(), self.ask("avatars")), ({}, []))
        self.assertEqual({p.name for p in self.data.iterdir()}, {"avatars", "practice", "work", "logs", "index.sqlite", "index.sqlite-wal", "index.sqlite-shm", "deleted.txt"})  # one line for each deleted avatar stays
        self.nothing_unfinished()
        self.assertEqual(self.ask("import_avatar", files={"file": good})["id"], id)

    def test_while_an_export_goes_out_nothing_of_it_is_deleted(self):
        id = self.trained()
        photo = self.ask.avatar(id).photos[0].id
        (self.data / "avatars" / id / "large.bin").write_bytes(bytes(40_000_000))
        with self.ask.http.stream("POST", f"/avatars/{id}/export", json={"what": "everything"}) as going:
            next(pieces := going.iter_raw())
            with self.refused(409, "being exported right now"):
                self.ask("delete", id, json={"name": "Noor"})
            self.ask("change", id, data={"name": "Noor B"})  # this is allowed
            del pieces
        for _ in range(100):  # the page has broken it off
            if not self.ask.store.leaving[id]:
                break
            time.sleep(0.05)
        with self.ask.store.edit(id) as (a, _):
            a.state = "draft"
        self.ask("delete_photo", id, photo)
        self.ask("delete", id, json={"name": "Noor B"})
        self.assertEqual(self.files(), {})

    def test_the_name_has_to_be_typed(self):
        id = self.ask.new("Noor")
        for typed in ("", "noor", "Noor B"):
            with self.refused(409, "not the name"):
                self.ask("delete", id, json={"name": typed})
        self.assertEqual(len(self.ask("avatars")), 1)
        for folder in (self.data / "avatars" / id, *(self.data / "avatars" / id).rglob("*")):
            os.chmod(folder, stat.S_IREAD if os.name == "nt" else 0o700)  # Windows marks the folders in Documents as read-only
        self.ask("delete", id, json={"name": " Noor "})
        self.assertEqual((self.ask("avatars"), list((self.data / "avatars").iterdir())), ([], []))
        self.nothing_unfinished()


class Eitan(WithService):
    def setUp(self) -> None:
        super().setUp()
        self.ended(self.ask)

    def test_he_is_there_from_the_start(self):
        small_eitan(self.data / "avatars/eitan")
        before = self.files()
        self.ask = self.started()
        a = self.ask.avatar("eitan")
        self.assertEqual((a.name, a.state, a.example, a.practice, len(a.photos), len(a.voices)), ("Eitan", "draft", True, True, 27, 4))
        self.assertEqual([(p.id, p.place, p.problem) for p in a.photos], [(id, id, "") for id in PICTURES])
        self.assertEqual({(v.state, v.practice) for v in a.voices}, {("done", True)})
        after = self.files()
        self.assertEqual({k: v for k, v in after.items() if k != "eitan/avatar.json"}, {k: v for k, v in before.items() if k != "eitan/avatar.json"} | {f"eitan/{KEPT}": before["eitan/avatar.json"]})
        self.ended(self.ask)
        self.ask = self.started()
        self.assertEqual(self.files(), after)  # only once
        self.assertEqual(self.ask("file", "eitan", a.face).headers["content-type"], "image/png")
        self.ask("delete", "eitan", json={"name": "Eitan"})
        self.assertEqual(self.files(), {})

    @unittest.skipUnless(KIT.is_dir(), "the kit is not on this device")
    def test_the_real_one(self):
        shutil.copytree(KIT, self.data / "avatars/eitan")
        with_small_models(self.data)
        if (kept := self.data / "avatars/eitan" / KEPT).is_file():
            kept.replace(kept.with_name("avatar.json"))
        self.ask = self.started()
        a = self.ask.avatar("eitan")
        self.assertEqual(([p.problem for p in a.photos], a.steps[0].state, a.steps[1].done), ([""] * 27, "done", 31))
        self.assertEqual({len(p.checks) for p in a.photos}, {5, 6} if not small_models.missing() else {5})  # with the face score where there is one
