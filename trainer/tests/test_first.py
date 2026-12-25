"""The first version of the service, until prompt 4 replaces it. The whole way of an avatar, through the web server: upload, both approvals, a bad clip, a lost GPU, my limit, a power cut, the index."""
from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from ..names import UPLOAD
from ..first import checks, contract, runner
from ..first.client import CALLS, Client, Refused, drawn, form
from ..first.practice import Practice
from ..first.store import Store
from ..first.web import Server
from ..settings import REPO
from .helper import private_folder

PHOTOS = {p: drawn() for p in UPLOAD}


class Service(unittest.TestCase):
    """One service in this process, with an empty data folder of its own. Practice mode does not wait between its steps."""

    def setUp(self):
        self.data = Path(tempfile.mkdtemp(prefix="trainer-test-"))
        self.addCleanup(shutil.rmtree, self.data, True)
        for change in (mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=str(self.data)), mock.patch.object(runner, "PAUSE", 0), mock.patch("builtins.print"), mock.patch("os.fsync")):
            change.start()
            self.addCleanup(change.stop)
        self.server = Server(0)
        self.addCleanup(self.server.close)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.c = Client(self.server.server_port)

    def refused(self, status: int, words: str, *call, **more):
        with self.assertRaises(Refused) as e:
            self.c.ask(*call, **more)
        self.assertEqual(e.exception.status, status, e.exception)
        self.assertIn(words, e.exception.say)

    def test_from_the_upload_to_ready(self):
        c = self.c
        id = c.ask("POST /avatars", {"name": "Noor", "look": "woman", "voice_words": "calm, about 35"})["id"]
        self.refused(409, "front photo", "POST /avatars/{id}/check", {}, id)
        view = c.photos(id, {**PHOTOS, "head_back": drawn((800, 800)), "head_45_right": drawn(light=30)})
        self.assertEqual({p["id"]: p["problem"] for p in view["pictures"] if p["problem"]}, {"head_back": "Too small: 800 pixels", "head_45_right": "Too dark"})
        self.refused(409, "Too dark", "POST /avatars/{id}/check", {}, id)
        c.photos(id, {"head_45_right": PHOTOS["head_45_right"]})
        view = c.ask("POST /avatars/{id}/photos", {"leave_out": ["head_back"]}, id)
        self.assertEqual(sum(p["from"] == "you" for p in view["pictures"]), 7)
        self.assertEqual(len(list((self.data / f"avatars/{id}/photos").iterdir())), 7)  # what I replaced or left out is gone

        # Step 2 and the first yes
        self.refused(409, "nothing to approve", "POST /avatars/{id}/approve", {"which": "first", "voice": "calm"}, id)
        c.ask("POST /avatars/{id}/check", {"place": "practice"}, id)
        view = c.until(id, "first_yes")
        self.assertEqual([p["state"] for p in view["pictures"]], ["done"] * 27)
        self.assertEqual([v["state"] for v in view["voices"]], ["done"] * 4)
        self.assertTrue(view["practice"])
        self.refused(409, "first yes", "POST /avatars/{id}/train", {"place": "practice", "gpus": 6}, id)
        c.ask("POST /avatars/{id}/again", {"part": "pictures", "item": "head_back", "wrong": "the ears"}, id)
        self.refused(409, "Back of the head", "POST /avatars/{id}/approve", {"which": "first", "voice": "calm"}, id)
        c.ask("POST /avatars/{id}/check", {}, id)
        view = c.until(id, "first_yes")
        self.assertEqual({p["id"]: p["tries"] for p in view["pictures"] if p["tries"] != 1}, {"head_back": 2})
        c.ask("POST /avatars/{id}/approve", {"which": "first", "voice": "lively"}, id)

        # Training: one clip fails its check and is made again, one GPU drops out
        seen = Events(self.c, id)
        c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 3000}, id)
        self.refused(409, "running", "POST /avatars/{id}/train", {"place": "practice", "gpus": 6}, id)
        view = c.until(id, "second_yes")
        self.assertEqual((len(view["movements"]), len(view["expressions"]), view["open"], view["percent"]), (80, 16, 0, 100))
        again = {m["id"]: (m["tries"], m["again"]) for m in view["movements"] if m["tries"] != 1}
        self.assertEqual(again, {"to_board_1": (2, "the background was not clean")})
        self.assertEqual([n["kind"] for n in view["notes"] if n["kind"] != "info"].count("lost"), 1)
        self.assertEqual([s["state"] for s in view["steps"]], ["done"] * 7 + ["waiting"])
        self.assertTrue(1500 < view["run"]["inr"] < 3000, view["run"])
        self.assertTrue(view["run"]["example"])
        self.assertEqual(view["inr"], 0)  # nothing was charged
        self.assertTrue(c.ask("GET /avatars/{id}/files/{path}", id=id, path=view["movements"][0]["file"]).startswith(b"\xff\xd8"))

        # The second yes; one movement is made again before it
        c.ask("POST /avatars/{id}/again", {"part": "movements", "item": "write2_1", "wrong": "the hand"}, id)
        self.refused(409, "still has to be made", "POST /avatars/{id}/approve", {"which": "second"}, id)
        c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 2}, id)
        view = c.until(id, "second_yes")
        self.assertEqual({m["id"]: m["again"] for m in view["movements"] if m["again"]}, {"to_board_1": "the background was not clean", "write2_1": "the hand"})
        view = c.ask("POST /avatars/{id}/approve", {"which": "second"}, id)
        self.assertEqual((view["state"], view["yes"], view["steps"][-1]["state"]), ("ready", {"first": True, "second": True}, "done"))
        states, percent = seen.end()
        self.assertEqual((states[0], states[-1]), ("first_yes", "ready"))
        self.assertIn("training", states)  # it is sent five times a second at most, so a short state can be missed
        self.assertGreater(len(set(percent)), 5)

        # The remaining calls
        self.assertEqual(c.ask("PATCH /avatars/{id}", {"name": "Noor B."}, id)["name"], "Noor B.")
        self.refused(409, "Only the name", "PATCH /avatars/{id}", {"look": "man"}, id=id)
        self.refused(501, "prompt 7", "WS /avatars/{id}/live", id=id)
        self.assertEqual([p["ready"] for p in c.ask("GET /places", id=id)], [True, False, False, False, False])
        self.assertEqual(len(c.ask("GET /avatars")), 1)
        self.assertIsNone(c.ask("DELETE /avatars/{id}", id=id))
        self.assertEqual((c.ask("GET /avatars"), list((self.data / "avatars").iterdir())), ([], []))
        self.refused(404, "does not exist", "GET /avatars/{id}", id=id)
        Client.used.add("POST /avatars/{id}/stop")  # the next test makes this one
        self.assertEqual(Client.used & set(CALLS), set(CALLS))

    def test_my_limit_and_my_stop(self):
        id = self.c.approved(PHOTOS)
        self.c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 900}, id)
        view = self.c.until(id, "stopped")
        self.assertTrue(700 < view["run"]["inr"] < 900, view["run"])  # never above my limit
        self.assertIn("The limit of ₹900 is reached", view["reason"])
        self.assertEqual(view["go_on"], {"call": "train", "say": "Go on with a new limit"})
        first = finished(view)
        self.assertTrue(20 < len(first) < 90, len(first))
        self.assertTrue(all((self.data / "avatars" / id / f).is_file() for f in first.values()))

        self.c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 2500}, id)
        time.sleep(0.3)
        view = self.c.ask("POST /avatars/{id}/stop", id=id)
        self.assertEqual((view["state"], view["go_on"]["call"]), ("stopped", "train"))
        self.assertIn("You stopped the training.", view["reason"])
        self.assertNotIn("running", [m["state"] for m in view["movements"]])
        self.refused(409, "Nothing is running", "POST /avatars/{id}/stop", id=id)
        self.c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 8}, id)
        last = finished(self.c.until(id, "second_yes"))
        self.assertEqual(len(last), 96)
        self.assertEqual({k: last[k] for k in first}, first)  # finished work was not made again

    def test_a_clip_that_never_succeeds(self):
        id = self.c.approved(PHOTOS)
        real = runner.checks.check
        bad = [runner.checks.result("hands", False, 3, "three hands")]
        with mock.patch.object(runner.checks, "check", lambda job, files: bad if job["item"] == "point_2" else real(job, files)):
            self.c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6}, id)
            view = self.c.until(id, "failed")
        self.assertRegex(view["reason"], "No good result after 8 tries: “Pointing.* 2”. Everything else is kept.")
        clip = next(m for m in view["movements"] if m["id"] == "point_2")
        self.assertEqual((clip["state"], clip["tries"], clip["problem"]), ("failed", 8, "three hands"))
        self.assertEqual(len(finished(view)), 95)
        self.c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 1}, id)  # another eight tries
        view = self.c.until(id, "second_yes")
        self.assertEqual(next(m["tries"] for m in view["movements"] if m["id"] == "point_2"), 9)

    def test_the_index_can_be_built_again(self):
        id = self.c.approved(PHOTOS)
        store = self.server.trainer.store
        before = [(store.avatar(i), store.jobs(i)) for i in store.ids()]
        store.close()
        (self.data / "index.sqlite").unlink()
        (self.data / "avatars/broken").mkdir()
        (self.data / "avatars/broken/avatar.json").write_text('{"id": "bro')  # half a file never stops the others
        store.build()
        self.assertEqual([(store.avatar(i), store.jobs(i)) for i in store.ids()], before)
        self.assertEqual(self.c.ask("GET /avatars/{id}", id=id)["voice"], "calm")

    def test_a_real_person_needs_a_signed_form(self):
        id = self.c.ask("POST /avatars", {"person": "real"})["id"]
        with self.assertRaisesRegex(Refused, "consent form"):
            self.c.photos(id, PHOTOS)
        self.assertFalse((self.data / "avatars" / id / "photos").exists())
        view = self.c.ask("PATCH /avatars/{id}", form({"consent": b"%PDF"}), id)
        self.assertEqual(view["consent"], True)
        self.c.photos(id, PHOTOS)
        self.refused(404, "no such file", "GET /avatars/{id}/files/{path}", id=id, path="consent/form.jpg")
        # And the other way round: photos are there, then it turns out that the person is real
        id = self.c.ask("POST /avatars", {})["id"]
        self.c.photos(id, {"head_front": PHOTOS["head_front"]})
        self.refused(409, "consent form", "PATCH /avatars/{id}", {"person": "real"}, id)

    def test_who_may_ask_and_for_what(self):
        id = self.c.ask("POST /avatars", {"name": "Noor"})["id"]
        for headers in ({"Origin": "https://example.com"}, {"Sec-Fetch-Site": "cross-site"}, {"Host": "example.com:8788"}):
            self.refused(403, "may not", "GET /avatars", headers=headers)
        self.c.ask("GET /avatars", headers={"Origin": "http://localhost:5173"})
        for path in ("../../index.sqlite", "avatar.json", "..%2f..%2findex.sqlite", "C:/Windows/win.ini", "jobs/x.json", "nothing.jpg"):
            self.refused(404, "no such file", "GET /avatars/{id}/files/{path}", id=id, path=path)
        with self.assertRaisesRegex(Refused, "422.*Front, smiling"):
            self.c.photos(id, {"head_front": b"no picture"})
        with self.assertRaisesRegex(Refused, "400.*no place"):
            self.c.photos(id, {"../x": PHOTOS["head_front"]})
        c = http.client.HTTPConnection("127.0.0.1", self.c.port, timeout=10)
        for body, status in ((b'{"name": "", "person": 3}', 400), (b"[1]", 400), (b"{", 400), (b'{"name": "A name that is longer than twenty"}', 400)):
            c.request("POST", "/avatars", body)
            answer = c.getresponse()
            contract.check("error", json.loads(answer.read()))
            self.assertEqual(answer.status, status)
        c.close()

    def test_many_questions_at_the_same_moment(self):
        """The page of the second yes asks for 80 clips at once."""
        refused, gate = [], threading.Barrier(120)

        def one():
            gate.wait()
            try:
                self.c.ask("GET /avatars")
            except OSError as e:
                refused.append(e)

        askers = [threading.Thread(target=one) for _ in range(120)]
        for t in askers:
            t.start()
        for t in askers:
            t.join()
        self.assertEqual(refused, [])

    def test_pieces_of_a_file(self):
        id = self.c.ask("POST /avatars", {"name": "Noor"})["id"]
        file = next(p["file"] for p in self.c.photos(id, {"head_front": PHOTOS["head_front"]})["pictures"] if p["id"] == "head_front")
        whole = self.c.ask("GET /avatars/{id}/files/{path}", id=id, path=file)
        for asked, wanted in (("bytes=0-9", whole[:10]), ("bytes=100-", whole[100:]), ("bytes=-7", whole[-7:]), (f"bytes={len(whole)}-", None)):
            self.assertEqual(self.c.ask("GET /avatars/{id}/files/{path}", id=id, path=file, headers={"Range": asked}), wanted)


class PowerCut(unittest.TestCase):
    def test_the_run_goes_on_with_the_next_open_job(self):
        """The service is killed in the middle of a training, twice, as in a power cut."""
        data = private_folder(Path(tempfile.mkdtemp(prefix="trainer-test-")))
        self.addCleanup(shutil.rmtree, data, True)
        env = os.environ | {"UAVATAR_TRAINER_DATA": str(data), "TRAINER_PAUSE": "0", "TRAINER_PORT": "0", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}

        def start() -> tuple[subprocess.Popen, Client]:
            p = subprocess.Popen([sys.executable, "-m", "trainer.first"], cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.kill)
            port = int(p.stdout.readline().rsplit(":", 1)[1])
            threading.Thread(target=lambda: [None for _ in p.stdout], daemon=True).start()
            return p, Client(port)

        service, c = start()
        id = c.approved(PHOTOS)
        c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 3000}, id)
        kept, spent = {}, 0
        for part in (25, 60):
            while (view := c.ask("GET /avatars/{id}", id=id))["percent"] < part:
                time.sleep(0.02)
            self.assertEqual(view["state"], "training")
            self.assertGreaterEqual(view["run"]["inr"], spent)  # the costs go on too
            done = finished(view)
            self.assertEqual({k: done[k] for k in kept}, kept)
            kept, spent = done, view["run"]["inr"]
            service.kill()
            service.wait()
            service, c = start()
        view = c.until(id, "second_yes")
        done = finished(view)
        self.assertEqual((len(done), {k: done[k] for k in kept}), (96, kept))
        self.assertIn("The service was started again. The run goes on with the next open job.", [n["say"] for n in view["notes"]])
        self.assertLess(view["run"]["inr"], 3000)
        service.kill()
        service.wait()
        # Every finished clip was made once. Only the one that failed its check, and those that were interrupted, have a second try.
        jobs = [json.loads(f.read_text("utf-8")) for f in (data / "avatars" / id / "jobs").glob("*.json")]
        self.assertEqual([j["item"] for j in jobs if sum(not t["lost"] for t in j["tries"]) > 1], ["to_board_1"])
        self.assertLessEqual(sum(t["lost"] for j in jobs for t in j["tries"]), 1 + 2 * 6)


class Events:
    """Listens to the events of one avatar and keeps the states."""

    def __init__(self, client: Client, id: str) -> None:
        client.used.add("GET /avatars/{id}/events")
        self.c = http.client.HTTPConnection("127.0.0.1", client.port, timeout=20)
        self.c.request("GET", f"/avatars/{id}/events")
        self.stream = self.c.getresponse()
        self.states, self.percent = [], []
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        for line in self.stream:
            if line.startswith(b"data: "):
                view = json.loads(line[6:])
                contract.check("avatar", view)
                self.states.append(view["state"])
                self.percent.append(view["percent"])
                if view["state"] == "ready":
                    return

    def end(self) -> tuple[list[str], list[int]]:
        self.thread.join(10)
        self.c.close()
        return self.states, self.percent


def finished(view: dict) -> dict[str, str]:
    return {c["name"]: c["file"] for c in view["movements"] + view["expressions"] if c["state"] == "done"}


class Folders(unittest.TestCase):
    def test_nothing_leads_out_of_the_folder_of_an_avatar(self):
        with tempfile.TemporaryDirectory() as data, mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=data):
            store = Store()
            for name in ("../other/avatar.json", "", ".", "C:/x", "/etc/passwd", "photos/../../x"):
                with self.assertRaises(ValueError):
                    store.file("noor", name)
            store.close()


class FirstContract(unittest.TestCase):
    """The contract of this first service, until prompts 2 and 4 replace both."""

    def test_examples(self):
        for c in contract.CONTRACT["calls"]:
            with self.subTest(c["call"]):
                if "send" in c:
                    contract.check(c["send"], c["example"])
                if "answer_example" in c:
                    contract.check(c["answer"], c["answer_example"])
                for name, examples in c.get("messages", {}).items():
                    for example in examples:
                        contract.check(name, example)

    def test_wrong_values_are_named(self):
        for name, value, words in (("train", {"place": "practice", "gpus": 9}, "gpus"), ("train", {"place": "moon", "gpus": 1}, "place"),
                                   ("approve", {"which": "third"}, "this"), ("about", {"nme": "x"}, "nme")):
            with self.subTest(name), self.assertRaisesRegex(contract.Wrong, words):
                contract.check(name, value)


class Clips(unittest.TestCase):
    def test_the_green_has_to_stay_clean(self):
        both = Practice()._frame("nobody")  # without the kit: the drawn figure
        self.assertTrue(checks.passed(checks.clip_picture(np.asarray(both))))
        dirty = both.copy()
        dirty.paste((150, 140, 130), (400, 20, 460, 60))
        self.assertEqual(checks.problem(checks.clip_picture(np.asarray(dirty))), "the background was not clean")

    def test_a_photo_without_a_cut_out_is_not_blamed(self):
        photo = np.full((960, 480, 3), 255, np.uint8)  # the mask says: the teacher is everywhere
        self.assertEqual([c["ok"] for c in checks.clip_picture(photo)], [None])
