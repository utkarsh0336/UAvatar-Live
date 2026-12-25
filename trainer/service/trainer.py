"""What the calls of the contract do (trainer/contract). Every method answers with the avatar as the page sees it, or raises a Problem."""
from __future__ import annotations

import io
import re
import secrets
from pathlib import Path

from .. import steps
from ..gpu import estimate, places, rupees
from ..home import load, now, write
from ..steps import checks
from .runner import Run
from .store import NEW, Store

PICTURES = {p["id"]: p for p in load("pictures")["pictures"]}
RUNNING = ("checking", "training")
VOICES = {v["id"]: v for v in load("voice")["voices"]}


class Problem(Exception):
    """Something the user can understand and change. `status` is the HTTP status."""

    def __init__(self, status: int, say: str) -> None:
        super().__init__(say)
        self.status = status


class Trainer:
    def __init__(self) -> None:
        self.store = Store()
        self.runs: dict[str, Run] = {}

    def go_on(self) -> None:
        """After a start: the service ended in the middle of a run, for example in a power cut. Goes on with the next open job."""
        for id in self.store.ids():
            avatar = self.store.avatar(id)
            if avatar["state"] in RUNNING:
                place = places()[avatar["runs"][-1]["place"]]()
                if why := place.why_not():
                    self._stopped(id, "stopped", f"{place.name} cannot go on here: {why}")
                else:
                    self._note(id, "The service was started again. The run goes on with the next open job.")
                    self._run(id, place)

    def close(self) -> None:
        for run in list(self.runs.values()):
            run.end("closing")
        self.store.close()

    # --- calls ---
    def create(self, fields: dict, consent: tuple[str, bytes] | None = None) -> dict:
        name = fields.get("name", "").strip()
        id = f"{re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')[:20] or 'avatar'}-{secrets.token_hex(2)}"
        self.store.save({**NEW, "id": id, "created": now(), "pictures": [], "voices": [], "yes": {}, "runs": [], "notes": []})
        try:
            return self.change(id, fields, consent)
        except Problem:
            self.store.remove(id)
            raise

    def change(self, id: str, fields: dict, consent: tuple[str, bytes] | None = None) -> dict:
        with self.store.lock:
            avatar = self._avatar(id)
            fields = {k: v.strip() for k, v in fields.items()}
            if avatar["name"] and fields.get("name") == "":
                raise Problem(400, "Please enter a name for your avatar.")
            if set(fields) - {"name"} or consent:
                self._must(avatar, ("draft", "first_yes", "stopped", "failed"), "Only the name can be changed now.", phase="checking")
            form = avatar["consent"]
            if consent:
                ending = Path(consent[0]).suffix.lower()
                if ending not in (".pdf", ".jpg", ".jpeg", ".png"):
                    raise Problem(422, "The signed form has to be a PDF, a JPEG or a PNG.")
                form = f"consent/form{ending}"
            if fields.get("person", avatar["person"]) == "real" and not form and avatar["pictures"]:
                raise Problem(409, "First add the signed consent form. Without it no photo of a real person is stored.")
            if consent:
                write(self.store.file(id, form), consent[1])
            avatar.update(fields, consent=form)
            self.store.save(avatar)
            return self.view(id)

    def photos(self, id: str, files: dict[str, bytes], leave_out: list[str] = ()) -> dict:
        """Keeps photos in their places and checks each one. A good first yes does not cover new photos: it has to be given again."""
        with self.store.lock:
            avatar = self._avatar(id)
            self._must(avatar, ("draft", "first_yes", "stopped", "failed"), "New photos mean a new look: stop the run first, or create a new avatar.", phase="checking")
            if avatar["person"] == "real" and not avatar["consent"] and files:
                raise Problem(409, "First add the signed consent form. Without it no photo of a real person is stored.")
            if wrong := [p for p in [*files, *leave_out] if p not in PICTURES]:
                raise Problem(400, f"There is no place for a photo with the name “{wrong[0]}”.")
            own, unread = {p["id"]: p for p in avatar["pictures"]}, []
            for place, data in files.items():
                picture = checks.open_photo(data)
                if not picture:
                    unread.append(PICTURES[place]["text"])
                    continue
                picture.thumbnail((4096, 4096))
                out = io.BytesIO()
                picture.save(out, "JPEG", quality=95, subsampling=0)
                name = f"photos/{place}-{secrets.token_hex(2)}.jpg"  # a new name each time: a page never shows the old picture
                write(self.store.file(id, name), out.getvalue())
                self._forget(id, own.get(place))
                own[place] = {"id": place, "text": PICTURES[place]["text"], "file": name, "size": list(picture.size), "checks": checks.photo(picture, PICTURES[place]["faces"])}
            for place in leave_out:
                self._forget(id, own.pop(place, None))
            avatar["pictures"] = [own[p] for p in PICTURES if p in own]
            avatar["yes"].pop("first", None)
            for job in self.store.jobs(id):
                if job["kind"] != "picture":
                    continue
                state = "done" if job["item"] in own or job["chosen"] else "open"  # my own photo comes before what the module made
                if "head_front" in files and job["item"] not in own:  # another front photo: the module makes its pictures from that one
                    state = "open"
                if state != job["state"]:
                    self.store.save_job(id, job | {"state": state, "round": len(job["tries"])})
            self.store.save(avatar)
        if unread:
            raise Problem(422, f"This cannot be read as a picture: {', '.join(unread)}. Please use JPEG, PNG or WebP.")
        return self.view(id)

    def check(self, id: str, place: str = "practice", limit_inr: float | None = None) -> dict:
        """Step 2: makes the missing pictures and four voices."""
        with self.store.lock:
            avatar = self._avatar(id)
            self._must(avatar, ("draft", "first_yes", "stopped", "failed"), "The pictures and voices cannot be made now.", phase="checking")
            for p in avatar["pictures"]:  # a folder that was copied here: its photos have not been checked on this device
                if "checks" not in p and (picture := checks.open_photo(self.store.file(id, p["file"]).read_bytes())):
                    p["checks"] = checks.photo(picture, PICTURES[p["id"]]["faces"])
            self._may_train(avatar)
            self.store.save(avatar)
            jobs = {j["id"]: j for j in self.store.jobs(id) if j["step"] == "check"}
            for n, job in enumerate(steps.check_jobs(avatar)):
                if job["id"] not in jobs:
                    jobs[job["id"]] = job | {"n": n}
                    self.store.save_job(id, jobs[job["id"]])
            return self._start(id, "check", place, 1, limit_inr, list(jobs.values()))

    def approve(self, id: str, which: str, voice: str = "") -> dict:
        with self.store.lock:
            avatar = self._avatar(id)
            if which == "first":
                self._must(avatar, ("first_yes",), "There is nothing to approve yet: first the pictures and voices have to be made.")
                self._nothing_open([*(view := self.view(id))["pictures"], *view["voices"]])
                if voice not in VOICES:
                    raise Problem(400, "Please choose one of the four voices.")
                avatar["voice"] = voice
            else:
                self._must(avatar, ("second_yes",), "There is nothing to publish yet: first the training has to be finished.")
                self._nothing_open([j for j in self.store.jobs(id) if j["step"] != "check"])
                avatar.update(state="ready", reason="")
            avatar["yes"][which] = now()
            self.store.save(avatar)
            return self.view(id)

    def train(self, id: str, place: str, gpus: int, limit_inr: float | None = None) -> dict:
        """Steps 3 to 7, only after the first yes. Also goes on after a stop, and makes the parts again that I have marked."""
        with self.store.lock:
            avatar = self._avatar(id)
            self._must(avatar, ("first_yes", "second_yes", "ready", "stopped", "failed"), "The training is running already.", phase="training")
            if not avatar["yes"].get("first"):
                raise Problem(409, "First look at the pictures and choose a voice. Nothing is trained before your first yes.")
            jobs = [j for j in self.store.jobs(id) if j["step"] != "check"]
            if not jobs:
                jobs = [job | {"n": 100 + n} for n, job in enumerate(steps.training_jobs(avatar))]
                for job in jobs:
                    self.store.save_job(id, job)
            return self._start(id, "training", place, gpus, limit_inr, jobs)

    def again(self, id: str, part: str, item: str = "", wrong: str = "") -> dict:
        """Marks a part, or one item of it. It is made again with the next check (before the first yes) or the next training."""
        with self.store.lock:
            avatar = self._avatar(id)
            first = part in ("pictures", "voices")
            self._must(avatar, ("first_yes",) if first else ("second_yes", "ready"), "This part cannot be made again now.")
            jobs = steps.jobs_of_part(part, item, self.store.jobs(id))
            jobs = [j for j in jobs if j["chosen"]]  # not my own photos
            if not jobs:
                raise Problem(404, "There is nothing of that name that the module has made.")
            if full := [j for j in jobs if j["again"] >= steps.AGAIN]:
                raise Problem(409, f"“{full[0]['name']}” was made again {steps.AGAIN} times already.")
            for job in jobs:
                if job["state"] == "done":
                    job.update(state="open", round=len(job["tries"]), again=job["again"] + 1, wrong=wrong)
                    self.store.save_job(id, job)
            avatar["yes"].pop("first" if first else "second", None)
            avatar["state"] = "first_yes" if first else "second_yes"
            self.store.save(avatar)
            return self.view(id)

    def stop(self, id: str) -> dict:
        avatar = self._avatar(id)
        run = self.runs.get(id)
        if avatar["state"] not in RUNNING or not run:
            raise Problem(409, "Nothing is running.")
        run.end("you")
        return self.view(id)

    def delete(self, id: str) -> None:
        self._avatar(id)
        if run := self.runs.get(id):
            run.end("you")
        self.store.remove(id)

    def places(self, id: str = "") -> list[dict]:
        """Prices, and what is ready. With an avatar: time and cost of its open work on 1 to 8 GPUs."""
        out, first, jobs = [], [], []
        if id:
            avatar, all_ = self._avatar(id), self.store.jobs(id)
            first = [j for j in all_ if j["step"] == "check"] or steps.check_jobs(avatar)
            jobs = [j for j in all_ if j["step"] != "check"] or steps.training_jobs(avatar)
        for place in places().values():
            why = place().why_not()
            check, todo = ([j for j in some if j["state"] != "done" or self._only_practice(j, place)] for some in (first, jobs))
            out.append({"id": place.id, "name": place.name, "ready": not why, "why": why, "note": place.note, "example": place.example, "inr_per_hour": round(rupees(place, 3600), 2),
                        "most_gpus": place.most_gpus, "needs_limit": place.needs_limit,
                        "check": estimate(place, 1, check) if check else None,
                        "estimates": [estimate(place, n, todo) for n in range(1, place.most_gpus + 1)] if todo else []})
        return out

    def file(self, id: str, name: str) -> Path:
        """One result. The consent form and the notes of the module are not for the page."""
        self._avatar(id)
        try:
            path = self.store.file(id, name)
        except ValueError:
            raise Problem(404, "There is no such file.") from None
        if name.split("/")[0] in ("consent", "jobs", "avatar.json") or not path.is_file():
            raise Problem(404, "There is no such file.")
        return path

    # --- the avatar as the page sees it ---
    def short(self, id: str) -> dict:
        v = self.view(id)
        return {k: v[k] for k in ("id", "name", "state", "practice", "face", "changed", "percent")}

    def view(self, id: str) -> dict:
        with self.store.lock:
            a, jobs = self._avatar(id), self.store.jobs(id)
        by = {j["id"]: j for j in jobs}
        pictures = []
        own = {p["id"]: p for p in a["pictures"]}
        for p in PICTURES.values():
            made, mine = by.get(f"check.{p['id']}"), own.get(p["id"])
            if mine:
                found = mine.get("checks", [])
                pictures.append({"id": p["id"], "text": p["text"], "from": "you", "state": "done", "file": mine["file"], "practice": False, "tries": 1, "again": "",
                                 "problem": checks.problem(found), "checks": found})
            else:
                pictures.append({"id": p["id"], "text": p["text"], "from": "module", **self._item(made)})
        voices = [{"id": v["id"], "name": v["name"], "about": v["description"], **self._item(by.get(f"check.voice_{v['id']}"))} for v in VOICES.values()]
        for v, kit in zip(voices, a["voices"]):  # voices that came with the folder
            if v["state"] == "missing":
                v.update(state="done", file=kit["file"], practice="stand-in" in kit.get("made_with", ""))
        groups = {m["id"]: m["group"] for m in load("movements")["movements"]}
        moves = [{"id": j["item"], "name": j["name"], "group": groups[j["item"]], **self._item(j)} for j in jobs if j["step"] == "movements"]
        faces = [{"id": j["item"], "name": j["name"], "group": "face", **self._item(j)} for j in jobs if j["step"] == "face" and j["kind"] == "clip"]
        front = own.get("head_front")
        run = a["runs"][-1] if a["runs"] else None
        mine = [j for j in jobs if run and (j["step"] == "check") == (run["for"] == "check")]
        whole, done = sum(j["seconds"] for j in mine), sum(j["seconds"] for j in mine if j["state"] == "done")
        return {
            **{k: a[k] for k in ("id", "name", "person", "look", "about", "created", "changed", "state", "reason", "voice_words", "voice", "notes")},
            "consent": bool(a["consent"]),
            "go_on": self._go_on(a),
            "practice": any(x["practice"] for x in [*pictures, *voices, *moves, *faces]),
            "face": front["file"] if front else "",
            "yes": {"first": bool(a["yes"].get("first")), "second": bool(a["yes"].get("second"))},
            "open": sum(j["state"] in ("open", "failed") for j in mine),
            "percent": round(100 * done / whole) if whole else 0,
            "steps": [self._step(sid, name, a, own, jobs) for sid, name in steps.STEPS.items()],
            "run": run and {**{k: run[k] for k in ("for", "place", "gpus", "limit_inr", "seconds", "inr")}, "example": places()[run["place"]].example,
                            "seconds_left": round((whole - done) / run["gpus"]) if a["state"] in RUNNING else 0},
            "inr": round(sum(r["inr"] for r in a["runs"] if not places()[r["place"]].example), 2),
            "pictures": pictures, "voices": voices,
            "movements": moves, "expressions": faces,
        }

    @staticmethod
    def _item(job: dict | None) -> dict:
        """What the page shows of a job: its state, the chosen file, and why it was made again."""
        if not job:
            return {"state": "missing", "file": "", "practice": False, "tries": 0, "again": "", "problem": "", "checks": []}
        tries = [t for t in job["tries"] if not t["lost"] and t["ok"] is not None]
        chosen = next((t for t in tries if t["n"] == job["chosen"]), None)
        bad = [t for t in job["tries"][job["round"]:] if t["ok"] is False]
        why = checks.problem(bad[-1]["checks"]) if bad else (job["wrong"] or "you asked for it") if job["again"] else ""
        return {"state": job["state"], "file": chosen["files"][0] if chosen else "", "practice": bool(chosen) and chosen["place"] == "practice", "tries": len(tries),
                "again": why, "problem": why if job["state"] == "failed" else "", "checks": chosen["checks"] if chosen else []}

    @staticmethod
    def _step(sid: str, name: str, a: dict, own: dict, jobs: list[dict]) -> dict:
        mine = [j for j in jobs if j["step"] == sid]
        done, total = sum(j["state"] == "done" for j in mine), len(mine)
        state = "done" if mine and done == total else "running" if any(j["state"] == "running" for j in mine) else "waiting"
        if sid == "upload":
            done, total = sum(checks.passed(p.get("checks", [])) for p in own.values()), len(own)
            state = "done" if "head_front" in own and done == total else "waiting"
        elif sid == "publish":
            done, total, state = int(a["state"] == "ready"), 1, "done" if a["state"] == "ready" else "waiting"
        return {"id": sid, "name": name, "state": state, "done": done, "total": total}

    @staticmethod
    def _go_on(a: dict) -> dict | None:
        if a["state"] not in ("stopped", "failed"):
            return None
        call = "check" if a["before"] == "checking" else "train"
        return {"call": call, "say": "Go on with a new limit" if "limit" in a["reason"] else "Go on"}

    # --- helpers ---
    def _avatar(self, id: str) -> dict:
        avatar = self.store.avatar(id)
        if not avatar:
            raise Problem(404, "This avatar does not exist any more.")
        return avatar

    @staticmethod
    def _must(avatar: dict, states: tuple[str, ...], say: str, phase: str = "") -> None:
        """Is this call possible in the present state? After a stop only what belongs to the stopped phase is."""
        if avatar["state"] not in states or avatar["state"] in ("stopped", "failed") and avatar["before"] != phase:
            raise Problem(409, say)

    @staticmethod
    def _may_train(avatar: dict) -> None:
        own = {p["id"]: p for p in avatar["pictures"]}
        if "head_front" not in own:
            raise Problem(409, "A front photo is needed.")
        if bad := [p for p in own.values() if not checks.passed(p.get("checks", []))]:
            raise Problem(409, f"{bad[0]['text']}: {checks.problem(bad[0]['checks'])}. Replace this photo or leave it out.")
        if avatar["person"] == "real" and not avatar["consent"]:
            raise Problem(409, "First add the signed consent form.")

    @staticmethod
    def _nothing_open(items: list[dict]) -> None:
        if left := [i for i in items if i["state"] != "done"]:
            raise Problem(409, f"“{left[0].get('name') or left[0]['text']}” still has to be made.")

    @staticmethod
    def _only_practice(job: dict, place) -> bool:
        """A result of practice mode is no result for a real run."""
        chosen = next((t for t in job["tries"] if t["n"] == job["chosen"]), None)
        return bool(chosen) and chosen["place"] == "practice" and not place.example

    def _start(self, id: str, phase: str, place_id: str, gpus: int, limit_inr: float | None, jobs: list[dict]) -> dict:
        if place_id not in places():
            raise Problem(400, "There is no such place.")
        place = places()[place_id]()
        if why := place.why_not():
            raise Problem(409, f"{place.name} is not ready: {why}")
        if place.needs_limit and not limit_inr:
            raise Problem(400, "A rented place needs a limit in rupees.")
        if not 1 <= gpus <= place.most_gpus:
            raise Problem(400, f"{place.name} has 1 to {place.most_gpus} GPUs.")
        for job in jobs:
            if job["state"] == "failed" or job["state"] == "done" and self._only_practice(job, place):
                job.update(state="open", round=len(job["tries"]))
                self.store.save_job(id, job)
        with self.store.edit(id) as a:
            a["runs"].append({"for": phase, "place": place_id, "gpus": gpus, "limit_inr": limit_inr, "from": now(), "seconds": 0, "gpu_seconds": 0, "inr": 0, "end": ""})
            a.update(state="checking" if phase == "check" else "training", reason="", before="")
        self._run(id, place)
        return self.view(id)

    def _run(self, id: str, place) -> None:
        run = self.runs[id] = Run(self.store, id, place, self._ended)
        run.start()

    def _ended(self, run: Run, how: str, say: str) -> None:
        """The run tells how it ended. "closing": nothing changes, the next start of the service goes on."""
        if self.runs.get(run.id) is run:
            del self.runs[run.id]
        if how == "closing":
            return
        avatar = self.store.avatar(run.id)
        checking = avatar["state"] == "checking"
        if how == "done":
            with self.store.edit(run.id) as a:
                a["runs"][-1].update(end="done", to=now())
                a.update(state="first_yes" if checking else "second_yes", reason="")
            return self._note(run.id, "All pictures and voices are ready. They wait for your first yes." if checking else "The training is finished. It waits for your second yes.")
        done, total = sum(j["state"] == "done" for j in run.jobs), len(run.jobs)
        kept = f"{done} of {total} parts are finished and kept."
        if how == "limit":
            say = f"The limit of ₹{avatar['runs'][-1]['limit_inr']:,.0f} is reached. {kept}"
        elif how == "you":
            say = f"You stopped the {'check' if checking else 'training'}. {kept}"
        self._stopped(run.id, "failed" if how == "failed" else "stopped", say)

    def _stopped(self, id: str, state: str, say: str) -> None:
        with self.store.edit(id) as a:
            a["runs"][-1].update(end=state, to=now())
            a.update(before=a["state"], state=state, reason=say)
        self._note(id, say)

    def _note(self, id: str, say: str) -> None:
        with self.store.edit(id) as a:
            a["notes"].append({"at": now(), "kind": "info", "say": say})
        print(f"{a['name'] or a['id']}: {say}")

    def _forget(self, id: str, picture: dict | None) -> None:
        """A photo that I replaced or left out is really gone."""
        if picture:
            self.store.file(id, picture["file"]).unlink(missing_ok=True)
