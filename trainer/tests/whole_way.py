"""python -m trainer gpu all --practise: every stage of `all --next`, one after the other, with the Modal of tests/fake_modal and stand-ins, in a folder of its own that goes away again.

It answers the questions of a person by itself and says so. Nothing is asked at Modal, no key can be read, no card of this PC is used. What it proves: the order, the limits, the gates,
what is brought home and what is not paid twice. It proves nothing about a picture, a voice or a speed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable
from unittest import mock

from .. import small_models, store, voice_models
from ..contract import Avatar
from ..files import gone
from ..gpu import all_runs, beside, call_try, class_try, cloud, keys, ready
from .helper import Asked, drawn, private_folder
from .modal_here import ModalHere

OPEN = ("aside", "up_2", "smile", "voice_addon", "voice_test", "lips", "lesson")  # of the training one of each kind is made; the others count as made, or the practice would take an hour


class Here(ModalHere):
    """The made-up Modal without a test class around it."""

    def addCleanup(self, *_) -> None:
        pass


class Way:
    """The folder, the service, the made-up Modal, and an avatar whose proofs are made first."""

    def __init__(self, say: Callable[[str], None]) -> None:
        self.say, self.modal, self.undo, self.asked, self.ask = say, Here(), [], [], None
        self.data = Path(tempfile.mkdtemp(prefix="trainer-whole-way-"))

    def __enter__(self) -> "Way":
        try:
            env = self.modal.modal_env(self.data, rupees=0, month=0) | {
                "UAVATAR_TRAINER_DATA": str(self.data), "UAVATAR_TRAINER_BIG": str(self.data), "TRAINER_FACE_STAND_IN": "1", "TRAINER_ALL_LOOK": "0.2", "TRAINER_CONSENT": str(self.data / "no-paper"), "UAVATAR_EARS": str(self.data / "ears"),
                "FAKE_CALL": json.dumps({"first": 0.1, "batch": 0.4})}
            (self.modal.private / "walls.json").unlink()  # as on a PC on which nobody has given a limit yet
            drawn_order = class_try.order
            for change in (mock.patch.dict(os.environ, env), mock.patch.object(class_try, "order", lambda run, cards: drawn_order(run, cards, drawn=True)), mock.patch.object(class_try, "MINUTES", 0.15),
                           mock.patch.object(class_try, "SENTENCE", 3.0), mock.patch.object(call_try, "TRIES", 1),
                           mock.patch.object(beside, "MINUTES", 0.3)):
                change.start()
                self.undo.append(change.stop)
            assert keys.made_up()
            private_folder(self.data)
            self.open()
            self._volumes()
            self.first = self.ask.checked("Practice teacher")
            self._as_made(self.first, OPEN)
            os.environ["TRAINER_WHO"] = self.first
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_) -> None:
        self.shut()
        self.modal.end_everything()
        while self.undo:
            self.undo.pop()()
        gone(self.data)

    def open(self) -> None:
        """The trainer, as python -m trainer opens it. It reads the limits when it begins."""
        from ..service.web import Running

        self.shut()
        running = Running(0).__enter__()
        self.ask = Asked(running.port, running)
        os.environ["TRAINER_PORT"] = str(running.port)

    def shut(self) -> None:
        if self.ask:
            self.ask.http.close()
            self.ask.running.__exit__()
            self.ask = None

    def _volumes(self) -> None:
        """Names and sizes as after the loading. Made up: no model is there."""
        sizes, root = {name: 1000 for name in (*small_models.FILES, *voice_models.FILES)}, self.modal.home / "volumes/uavatar-models"
        sizes["ollama/manifests/registry.ollama.ai/library/qwen3.5/4b"] = 400
        for m in store.MODELS.values():
            files = {"model.safetensors": {"size": 5 * 10**9, "sum": "x"}, "config.json": {"size": 700, "sum": "x"}}
            (root / m.folder).mkdir(parents=True, exist_ok=True)
            (root / m.folder / store.LIST).write_text(json.dumps({"model": m.repo, "version": m.version, "licence": m.licence, "files": files}), "utf-8")
            sizes |= {f"{m.folder}/{name}": f["size"] for name, f in files.items()} | ({f"{m.folder}/code/README.md": 10} if m.code else {})
        (self.modal.home / "sizes.json").write_text(json.dumps({"uavatar-models": sizes}), "utf-8")
        calls = self.modal.home / f"volumes/{call_try.VOLUME}"
        for name in ("face/Model_Pro/x", "face/VAE_Wan/x", "ear/model.safetensors", "speech/whisper/large-v3-turbo/x", "speech/whisper/small/model.bin", "speech/whisper/small.en/model.bin", "speech/kokoro/kokoro-v1.0.onnx", "portraits/eitan/portrait.png", "portraits/nancy/portrait.png"):
            (calls / name).parent.mkdir(parents=True, exist_ok=True)
            (calls / name).write_bytes(b"made up")
        for name in ("small", "small.en"):  # never the real copies of this PC: each made-up container would copy a gigabyte
            (self.data / "ears" / name).mkdir(parents=True)
            (self.data / "ears" / name / "model.bin").write_bytes(b"made up")
        photo = self.data / "avatars/eitan/photos/head_front.png"
        photo.parent.mkdir(parents=True)
        photo.write_bytes(drawn((300, 300), kind="PNG"))

    def _as_made(self, id: str, open_: tuple[str, ...]) -> None:
        from ..files import write
        from ..jobs.plan import LISTS
        pose = drawn((960, 960), (120, 160, 140), "PNG")
        with self.ask.store.edit(id) as (a, _):
            for name in LISTS["training"]:
                for r in getattr(a, name):
                    if r.id not in open_:
                        r.state, r.practice, r.tries, r.file = "done", True, 1, f"{name}/{r.id}/try-01/file.png"
                        write(self.data / "avatars" / id / r.file, pose)
        self._lesson(id)
        shutil.copyfile(next((self.data / "avatars" / id / "photos").glob("*.*")), self.data / "avatars" / id / "photos/board_closeup.png") if not (self.data / "avatars" / id / "photos/board_closeup.png").is_file() else None

    def _lesson(self, id: str) -> None:
        """The stand-in of the lesson makes no sounds, and the trials speak them."""
        from .test_class_try import sound

        for n in range(3):
            sound(self.data / "avatars" / id / f"lesson/try-01/spoken/{n}.wav", 4)

    # --- what a person would do ---
    def answers(self, question: str) -> str:
        said = "yes" if "Type yes" in question or "type yes" in question else "300" if "rupees" in question else "4"
        self.asked.append(question)
        self.say(f"    asked: {question.strip()}")
        self.say(f"    practice answers: {said}")
        return said

    def person(self, stage: str) -> None:
        """One thing that waits for a person."""
        if stage == "limits":
            self.say("    practice types limits: 30 dollars for the month, 500 rupees for one run")
            ready.limits(["--month", "30", "--practice", "1", "--rupees", "500"])
            self.open()
            self.say("    practice closes the trainer and opens it again: it reads the limits when it begins")
        elif stage in ("clip", "lesson"):
            self.say("    " + all_runs.word("good", stage))
        elif stage == "pictures":
            self.say("    practice chooses the voice “calm” on the page")
            self.ask("approve", cloud.who(), json={"which": "first", "voice": "calm"})
        elif stage == "train":
            self.say("    practice says six times good on the page, and then yes")
            self.ask.judge(cloud.who())
            self._lesson(cloud.who())
        elif stage == "tongues":
            self.say("    " + all_runs.word("skip", stage))
        else:
            raise AssertionError(f"nobody knows what to do at {stage}")

    def new_teacher(self) -> None:
        """The proofs count for every avatar. Now one that has only its photo."""
        id = self.ask.new("New teacher")
        self.ask.send(id, "head_front", picture=drawn(light=(120, 160, 140)))
        os.environ["TRAINER_WHO"] = id
        self.say(f"    now for a new teacher with one photo: --avatar {id}")

    def go(self) -> dict:
        """Every stage until nothing is due. {"stages": [...], "runs": how often a container worked, "twice": what was made twice}"""
        done: list[dict] = []
        for _ in range(60):
            row = all_runs.due()
            if row is None:
                break
            if row["id"] in ("pictures", "train") and cloud.who() == self.first:
                self.new_teacher()
                row = all_runs.due()
            if row["id"] == "train" and not self._small():
                self._as_made(cloud.who(), OPEN)
            self.say(f"{time.strftime('%H:%M:%S')}  {row['id']}: {row['name']}")
            if row["state"] == "bad":
                raise AssertionError(f"{row['id']}: {row['say']} {self.modal.logs()}")
            if row["state"] == "you":
                self.person(row["id"])
                done.append({"stage": row["id"], "end": "person"})
                continue
            try:
                done.append(all_runs.forward(lambda line: self.say(f"    {line}"), self.answers))
            except cloud.Refused as e:
                if row["id"] != "tongues":
                    raise
                self.say(f"    {e}")  # the two ears have no yes yet: it says so before anything is paid
                self.person("tongues")
                done.append({"stage": "tongues", "end": "refused"})
        made = self.modal.made()
        return {"stages": done, "runs": len(self.modal.calls()), "twice": sorted({m for m in made if made.count(m) > 1}), "left": [r["id"] for r in all_runs.table() if r["state"] not in ("done", "off")]}

    def _small(self) -> bool:
        a = Avatar(**self.ask("avatar", cloud.who()))
        return a.state != "first_yes" or sum(r.state != "done" for r in (*a.poses, *a.movements)) < 10


def go(say: Callable[[str], None] = print) -> dict:
    say("PRACTICE. A made-up Modal on this PC, stand-ins for every model, and answers by themselves. Nothing is rented, and nothing here says how good or how fast he is.")
    with Way(say) as way:
        said = way.go()
    say(f"PRACTICE is over: {len(said['stages'])} steps, {said['runs']} containers of the made-up Modal, nothing made twice." if not said["twice"] and not said["left"] else f"PRACTICE found a fault: {said}")
    return said


if __name__ == "__main__":
    sys.exit(bool(go(lambda line: print(line, flush=True))["left"]))
