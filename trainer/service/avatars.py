"""What each call does. The names and the parameters are those of trainer/contract/calls.py; web.py connects the two."""
from __future__ import annotations

import asyncio
import functools
import json
import re
import secrets
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image
from fastapi import BackgroundTasks, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..checks import photos as look_at
from ..checks import problem, seeing
from ..contract import (Approve, Avatar, Consent, Cost, Delete, Event, Export, ForTeacher, GoOnWith, Lesson, Look, MovePhoto, Part, Phase, Photo, Picture, Place, Problem, Result,
                        Short, StartCheck, Stopped, Train, Upload, Verdict)
from ..files import gone, move, write
from ..gpu import PLACES
from ..jobs import ledger
from ..jobs.plan import dressed, home, is_there, plan, wanted
from ..live import faces, head, knowledge, reactions, session, talk, timeline
from ..live.sentences import folder_of, print_of
from ..live.speech import Own, Speech, own_voice
from ..names import LESSON, NOT_YET, PICTURES, SPEAKING, TIMELINE, TRACK
from ..settings import settings
from ..steps.finish import stylus
from . import states, transfer
from .kit import KEPT
from .leads import LeadingFilms
from .overview import best_photo, complete, of_part
from .problems import Refused
from .runs import NEW_LIMIT, Runs
from .store import GONE, NO_FILE, Store

TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4", ".json": "application/json"}
MOST_PHOTOS = len(PICTURES)
NO_PLACE = "There is no such place for a photo."
ASKED = "you asked for it"  # why something is made again when I gave no reason
FOR_TEACHER = "for-the-teacher.jsonl"
REST = 60  # seconds after the last lesson: then its voice leaves the graphics card
SENTENCES = 20  # so many of the last ones a new page gets
FOR_EVER = {"Cache-Control": "private, max-age=31536000, immutable"}  # a new version always has a new path


class Service(LeadingFilms):
    def __init__(self) -> None:
        self.limits = settings().limits
        self.store = Store()
        self.store.begin()
        self.found = self.store.build()
        self.runs = Runs(self.store)
        self.ending: Callable[[], bool] = lambda: False  # web.py knows when the service ends
        self.looks: dict[tuple[str, str], Look] = {}  # avatar, photo: what the networks saw. A photo never changes, so this is never old

        self.speech, self.contents = Speech(), knowledge.knowledge()
        self.warm, self.lessons, self.warming = False, 0, threading.Lock()

    def close(self) -> None:
        self.speech.close()
        self.runs.close()
        self.store.close()

    # --- avatars ---
    def avatars(self) -> list[Short]:
        return self.store.list()

    def avatar(self, id: str) -> Avatar:
        return self.store.avatar(id)

    def create(self, name: str, person: str, look: str, voice_words: str, clothes: str, rented: bool, consent: UploadFile | None) -> Avatar:
        name, form = name.strip(), self._form(consent)
        id = f"{re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')[:20] or 'avatar'}-{secrets.token_hex(2)}"
        now = datetime.now(timezone.utc)
        avatar = Avatar(id=id, name=name, person=person, look=look, voice_words=voice_words.strip(), clothes=_clothes(clothes), state="draft", created=now, changed=now)
        with self.store.unfinished("new") as work:
            if form:
                avatar.consent = self._keep(work / id, form, rented)
            write(work / id / "avatar.json", complete(avatar).model_dump_json(indent=1).encode())
            self.store.take_in(work / id, avatar)
        self.store.tell(avatar, "state")
        return avatar

    def change(self, id: str, name: str | None, person: str | None, look: str | None, voice_words: str | None, clothes: str | None, voice: str | None, short: bool | None, rented: bool | None,
               consent: UploadFile | None) -> Avatar:
        form = self._form(consent)
        with self.store.edit(id) as (a, _):
            if name is not None:
                if a.name and not name.strip():
                    raise Refused(422, "Please enter a name for your avatar.")
                a.name = name.strip()
            for field, new in (("look", look), ("voice_words", None if voice_words is None else voice_words.strip())):
                if new is not None and new != getattr(a, field):
                    states.change(a, "photos")
                    setattr(a, field, new)
            if clothes is not None and _clothes(clothes) != a.clothes:
                states.change(a, "photos")
                a.clothes = _clothes(clothes)
                for p in a.pictures:  # the old ones show the other clothes
                    if not p.by_me:
                        p.state = "waiting" if p.tries else "missing"
            if voice is not None and voice != a.voice:
                self._other_voice(a, voice)
            if short is not None and short != a.short:
                if a.state in ("checking", "training"):
                    raise Refused(409, "It is being made now. Wait until it is finished, or stop it.")
                a.short, a.without = short, []
            if (person or a.person) == "real" and a.photos and not (form or a.consent):
                raise Refused(409, "First add the signed consent form. Without it no photo of a real person is stored.", "consent", "Add the form")
            a.person = person or a.person
            if form:
                if a.consent:
                    self.store.remove(id, a.consent.file)
                a.consent = self._keep(self.store.avatars / id, form, bool(rented))
            elif rented is not None:
                if not a.consent:
                    raise Refused(409, "First add the signed consent form: it says whether rented machines may get the photos.", "consent", "Add the form")
                a.consent.rented = rented
        return a

    def _other_voice(self, a: Avatar, voice: str) -> None:
        """Another one of his four voices, also when he is ready: what was made with the one before is made again with the next run, and I listen to it again."""
        states.may(a, "voice")
        if voice not in {v.id for v in a.voices if v.state == "done"}:
            raise Refused(409, "First listen to the four voices and choose one.", "approve", "Choose a voice")
        a.voice = voice
        for part in (p for p in a.parts if p.id in ("voice", "questions")):
            part.word, part.new = "", True
            for r in of_part(a, part.id):
                r.state = "waiting" if r.tries else "missing"
        states.change(a, "voice")

    def delete(self, id: str, typed: Delete) -> None:
        with self.store.lock:
            if typed.name.strip() != self.store.avatar(id).name:
                raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.")
            if id in self.runs.runs:
                self.stop(id)  # nothing may work any more for an avatar that is gone
            spoken = {folder_of(print_of(f)) for f in (self.store.avatars / id / "voices").rglob("*.*") if f.is_file()}  # what its voices have said
            self.store.delete(id)
            for folder in spoken:
                gone(folder)
            for place in PLACES.values():
                place.forget(id)

    # --- photos ---
    def photos(self, id: str, files: list[UploadFile], place: str) -> list[Upload]:
        a = self.store.avatar(id)
        self._may_have_photos(a)
        if place and place not in PICTURES:
            raise Refused(422, NO_PLACE)
        if place and len(files) > 1:
            raise Refused(422, "One place takes one photo.")
        if len(files) > self.limits.photos:
            raise Refused(413, f"Please send at most {self.limits.photos} photos at once.")
        with self.store.unfinished("photos") as work:
            with ThreadPoolExecutor(4) as pool:
                answers = list(pool.map(lambda f: self._read(id, f, work, place), files))  # outside of the lock: nobody has to wait for it
                list(pool.map(lambda p: self._look(id, p), a.photos))  # what is there already, for the doubles and the front face
            if any(u.photo for u in answers):
                with self.store.edit(id) as (a, tell):
                    self._may_have_photos(a)
                    for old in [p for p in a.photos if place and p.place == place]:
                        a.photos.remove(old)
                        self.store.remove(id, old.file)
                    for u in answers:
                        if u.photo and len(a.photos) >= MOST_PHOTOS:
                            u.photo, u.problem = None, f"An avatar has {MOST_PHOTOS} photos at most. Delete one first."
                        if u.photo and (twin := next((p for p in a.photos if look_at.double(self._look(id, p).grey, self.looks[id, u.photo.id].grey)), None)):
                            u.photo, u.problem = None, f"This photo is there already{f': “{PICTURES[twin.place]}”' if twin.place else ''}."
                        if u.photo:
                            new = self.store.file(id, u.photo.file)
                            new.parent.mkdir(exist_ok=True)
                            move(work / new.name, new)
                            a.photos.append(u.photo)
                            tell("result", item=f"photos/{u.photo.id}")
                    self._compare(id, a)
                    states.change(a, "photos")
                for u in answers:
                    if u.photo:
                        u.problem = u.photo.problem  # with the face score against the front photo
            return answers

    def move_photo(self, id: str, photo: str, to: MovePhoto) -> Avatar:
        if to.place and to.place not in PICTURES:
            raise Refused(422, NO_PLACE)
        with self.store.edit(id) as (a, _):
            states.change(a, "photos")
            p = _photo(a, photo)
            p.place, p.by_me = to.place, True
            if picture := look_at.open_photo(self.store.file(id, p.file)):
                p.checks = look_at.check(picture, p.place, seen=self._look(id, p).seen) + [look_at.sharp(picture)]  # from behind there may be no face
            self._compare(id, a)
        return a

    def delete_photo(self, id: str, photo: str) -> Avatar:
        with self.store.edit(id) as (a, _):
            states.change(a, "photos")
            a.photos.remove(p := _photo(a, photo))
            self.store.remove(id, p.file)
            self.looks.pop((id, p.id), None)
            self._compare(id, a)
        return a

    def _may_have_photos(self, a: Avatar) -> None:
        states.may(a, "photos")
        if a.person == "real" and not a.consent:
            raise Refused(409, "First add the signed consent form. Without it no photo of a real person is stored.", "consent", "Add the form")

    def _read(self, avatar: str, file: UploadFile, work: Path, chosen: str) -> Upload:
        """One photo gets its form for the folder: upright, in sRGB, as a JPEG of the full size, without the notes of the phone."""
        name = Path(file.filename or "").name
        if file.size > self.limits.photo_mb * 1_000_000:
            return Upload(file=name, problem=f"Too large: {file.size / 1_000_000:.0f} MB. A photo may have {self.limits.photo_mb:g} MB.")
        if big := look_at.too_many_pixels(file.file):
            return Upload(file=name, problem=f"Too many pixels: {big}. A photo may have {look_at.MOST_PIXELS / 1_000_000:,.0f} million (for example 10,000 × 10,000).")
        picture = look_at.open_photo(file.file)
        if not picture:
            return Upload(file=name, problem="This is not a picture that can be read. Use JPEG, PNG, WebP or HEIC.")
        if (side := max(picture.size)) < (least := look_at.limit("photo", "size").min):
            return Upload(file=name, problem=f"Too small: {side:,} pixels. The longer side needs {least:,.0f} at least.")
        id = secrets.token_hex(4)
        picture.save(work / f"{id}.jpg", "JPEG", quality=95, subsampling=0)
        look = self.looks[avatar, id] = Look.of(picture)
        hint = next((p for p in sorted(PICTURES, key=len, reverse=True) if p in name.lower().replace("-", "_")), "")
        place = chosen or hint or look.seen.place  # the name of the file first: the program is less sure than that
        found = look_at.check(picture, place, seen=look.seen) + [look_at.sharp(picture)]
        return Upload(file=name, problem=problem(found), photo=Photo(id=id, place=place, by_me=bool(chosen), file=f"photos/{id}.jpg", size=picture.size, checks=found, problem=problem(found)))

    def _look(self, avatar: str, p: Photo) -> Look:
        """What the networks saw in a photo that is stored. After a new start of the service it is looked at once again."""
        if (avatar, p.id) not in self.looks:
            picture = look_at.open_photo(self.store.file(avatar, p.file))
            self.looks[avatar, p.id] = Look.of(picture) if picture else Look(look_at.Seen(faces=None), None, np.zeros((32, 32), np.float32))
        return self.looks[avatar, p.id]

    def _compare(self, avatar: str, a: Avatar) -> None:
        """The check "same face" of every photo, against the front photo of now."""
        front = next((self._look(avatar, p).face for p in a.photos if p.place == "head_front"), None)
        for p in a.photos:
            look = self._look(avatar, p)
            new = look_at.same_face(look.face, bool(look.seen.face), look.seen.view, p.place, front)
            p.checks = [c for c in p.checks if c.name not in look_at.SAME] + ([new] if new else [])
            p.problem = problem(p.checks)

    def _form(self, file: UploadFile | None) -> tuple[str, bytes] | None:
        """The signed form: its ending, and what is in it."""
        if not file:
            return None
        if file.size > self.limits.photo_mb * 1_000_000:
            raise Refused(413, f"The signed form is too large: {self.limits.photo_mb:g} MB at most.")
        data = file.file.read()
        ending = ".pdf" if data.startswith(b"%PDF-") else ".png" if data.startswith(b"\x89PNG") else ".jpg"
        if ending != ".pdf" and not look_at.open_photo(BytesIO(data)):
            raise Refused(422, "The signed form has to be a PDF or a picture of it.")
        return ending, data

    def _keep(self, folder: Path, form: tuple[str, bytes], rented: bool) -> Consent:
        ending, data = form
        file = f"consent/form-{secrets.token_hex(4)}{ending}"
        write(folder / file, data, self.store.now)
        return Consent(file=file, at=datetime.now(timezone.utc), rented=rented)

    # --- files, events, export and import ---
    def file(self, id: str, path: str, range: str) -> StreamingResponse:
        """Pictures, sounds, clips and the sample lesson. The signed form and the notes of the module are not for the pages."""
        file = self.store.file(id, path)
        if file.name == TIMELINE and (file.parent / LESSON).is_file() and not path.lower().startswith("consent/"):
            return self._timeline(id, file.parent / LESSON)
        if file.suffix not in TYPES or file.suffix == ".json" and file.name not in (LESSON, TRACK) or path.lower().startswith("consent/") or not file.is_file():
            raise Refused(404, NO_FILE)
        size = file.stat().st_size
        start, end = _part(range, size)
        headers = FOR_EVER | {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1)} | ({"Content-Range": f"bytes {start}-{end}/{size}"} if range else {})
        return StreamingResponse(_pieces(file, start, end), 206 if range else 200, headers, TYPES[file.suffix])

    def _timeline(self, id: str, lesson: Path) -> StreamingResponse:
        """The timeline of the sample lesson beside it, and what the player needs of the poses. It is worked out each time and never stored."""
        a, kit = self.store.avatar(id), self.store.file(id, KEPT)
        cutouts = json.loads(kit.read_text("utf-8")).get("cutouts", []) if kit.is_file() else []
        cues = timeline.plan(Lesson.model_validate_json(lesson.read_bytes()))
        made = timeline.teacher({r.id: r.file for r in a.poses if r.file}, cutouts, a.example, lambda f: _top(self.store.file(id, f)),
                                lambda f: _size(self.store.file(id, f)), lambda f: _tip(self.store.file(id, f)), {r.id for r in a.poses if r.file and not r.practice})
        head.on_poses(made["poses"], lambda f: self.store.file(id, f))
        films = lesson.with_name(SPEAKING)  # his speaking films, if this lesson has any (steps/speaking_lesson.py)
        made |= {"films": json.loads(films.read_text("utf-8"))} if films.is_file() else {}
        body = json.dumps({"cues": [c.model_dump(mode="json") for c in cues], "length": timeline.length(cues)} | made, ensure_ascii=False).encode()
        return StreamingResponse(iter([body]), 200, {"Cache-Control": "no-store", "Content-Length": str(len(body))}, "application/json")

    def events(self, id: str, last_event_id: int) -> StreamingResponse:
        self.store.avatar(id)
        return StreamingResponse(self._events(id, last_event_id), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    async def _events(self, id: str, last: int) -> AsyncIterator[str]:
        """First what this page has missed, or for a new page the last sentences; then how things stand now, then everything new."""
        yield "retry: 1000\n\n"
        first, seen, quiet, state = True, -1, 0, "draft"
        while not self.ending():
            quiet += 1
            if self.store.version[id] != seen:
                seen, quiet = self.store.version[id], 0
                try:
                    news = await run_in_threadpool(self._news, id, last, first)
                except Refused:
                    gone = Event(id=last + 1, at=datetime.now(timezone.utc), kind="gone", say=GONE, state=state)
                    yield f"id: {gone.id}\ndata: {gone.model_dump_json()}\n\n"
                    return
                first = False
                for e in news:
                    last, state = e.id, e.state
                    yield f"id: {e.id}\ndata: {e.model_dump_json()}\n\n"
            elif quiet % 150 == 0:
                yield ": still here\n\n"  # finds out whether the page is still there
            await asyncio.sleep(0.1)

    def _news(self, id: str, last: int, first: bool) -> list[Event]:
        with self.store.lock:
            a = self.store.avatar(id)
            news = self.store.events(id, last) if last or not first else self.store.said(id, SENTENCES)
            if first or not news:
                news.append(Event(id=self.store.last(id), at=datetime.now(timezone.utc), kind="state" if first else "progress", state=a.state, progress=a.progress))
            return news

    def export_avatar(self, id: str, how: Export) -> StreamingResponse:
        pieces, end = transfer.send(self.store, id, how.what), BackgroundTasks()
        end.add_task(pieces.close)  # also when the page breaks it off: until then nothing of the avatar can be deleted
        return StreamingResponse(pieces, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{id}.zip"'}, background=end)

    def import_avatar(self, file: UploadFile) -> Avatar:
        return transfer.take(self.store, file.file)

    # --- runs and my two approvals ---
    def check(self, id: str, how: StartCheck) -> Avatar:
        with self.store.edit(id) as (a, tell):
            states.may(a, "check")
            if a.state != "draft" and not plan(a, "checking", how.place):
                raise Refused(409, "All pictures and voices are there already.", "approve", "Look at the pictures")
            states.change(a, "check")
            _count_marks(a, "checking")
            self._run(a, tell, "checking", how.place, 1, how.limit_inr)
        return a

    def approve(self, id: str, yes: Approve) -> Avatar:
        with self.store.edit(id) as (a, tell):
            states.may(a, f"{yes.which} yes")
            now = datetime.now(timezone.utc)
            if yes.which == "first":
                if any(r.word == "again" for r in (*a.pictures, *a.voices)):
                    raise Refused(409, "You marked something to be made again. First let that happen, or take the mark back.", "check", "Make it again")
                if yes.voice not in {v.id for v in a.voices if v.state == "done"}:
                    raise Refused(409, "First listen to the four voices and choose one.", "approve", "Choose a voice")
                if a.voice not in ("", yes.voice):  # what was made with the other voice
                    for r in (*of_part(a, "voice"), *of_part(a, "questions")):
                        r.state = "waiting" if r.tries else "missing"
                a.voice = yes.voice
                for part in a.parts:
                    if part.at == "first":
                        part.word, part.new = "good", False
                states.change(a, "first yes")
                a.yes.first = now
                tell("state", "Your first yes is there. The training can begin.")
            else:
                if open_ := [part.name for part in a.parts if part.at == "second" and part.word != "good"]:
                    raise Refused(409, f"First judge all six parts. Still open: {', '.join(open_)}.", "approve", "Judge the parts")
                if any(r.state == "waiting" for part in a.parts if part.at == "second" for r in of_part(a, part.id)):
                    raise Refused(409, "Something waits to be made again. First let that happen, or take the mark back.", "train", "Make it again")
                states.change(a, "second yes")
                a.yes.second, a.version = now, a.version + 1
                tell("state", f"{a.name or 'The avatar'} is ready.")
        return a

    def train(self, id: str, how: Train) -> Avatar:
        with self.store.edit(id) as (a, tell):
            states.may(a, "train")
            if not plan(a, "training", how.place):
                raise Refused(409, "Everything is made already. Mark a part that has to be made again.", "approve", "Look at the parts")
            states.change(a, "train")
            _count_marks(a, "training")
            self._run(a, tell, "training", how.place, how.gpus, how.limit_inr)
        return a

    def verdict(self, id: str, my: Verdict) -> Avatar:
        """"good" counts for the part. "again" marks the part, or the items that I named, and makes them new at once or with the next run. Every other word takes the
        mark back. The old version stays on the disk."""
        with self.store.edit(id) as (a, tell):
            states.may(a, what := "good" if my.word != "again" else "again" if my.start else "mark")
            phase: Phase = "checking" if a.state == "first_yes" else "training"
            part = next(p for p in a.parts if p.id == my.part)
            if part.at != ("first" if phase == "checking" else "second"):
                raise Refused(409, f"“{part.name}” is judged at the {part.at} yes.")
            its = of_part(a, part.id)
            if strange := set(my.items) - {r.id for r in its}:
                raise Refused(422, f"“{part.name}” has nothing with the name “{strange.pop()}”.")
            if my.word != "again":
                part.word, part.wrong, part.items, part.new = my.word, "", [], part.new and not my.word
            else:
                if part.again >= part.most_again:
                    raise Refused(409, f"“{part.name}” was made again {part.again} times already. More is not possible.")
                part.word, part.wrong, part.items = "again", my.wrong.strip(), my.items
                if not _marked(a, part):
                    raise Refused(409, "These are your own photos. Put better ones in their place.", "photos", "Change the photos")
            _mark(a, part.at)
            states.change(a, what)
            if what != "again":
                return a
            _count_marks(a, phase)
            last = self._last(a, phase)
            try:
                self._run(a, tell, phase, last.place, last.gpus, self._rest(last))
            except Refused as no:  # I have to say with which limit, or where
                states.change(a, "limit")
                a.problem = Problem(say=no.problem.say, do="go_on", button="Go on")
                tell("state", no.problem.say)
        return a

    def look(self, id: str, my: Look) -> Avatar:
        """My word on one result. What I mark waits for the next run, beside what I marked before."""
        with self.store.edit(id) as (a, _):
            states.may(a, "look at")
            part = next((p for p in a.parts if my.item in p.made), None)
            if not part:
                raise Refused(404, f"There is nothing with the name “{my.item}”.")
            if part.at != ("first" if a.state == "first_yes" or a.before == "checking" else "second"):
                raise Refused(409, f"“{part.name}” is judged at the {part.at} yes.")
            r, again = next(r for r in of_part(a, part.id) if my.item.endswith(f"/{r.id}")), my.word == "again"
            if again and isinstance(r, Picture) and r.by_me:
                raise Refused(409, "This is your own photo. Put a better one in its place.", "photos", "Change the photos")
            if again and part.again >= part.most_again:
                raise Refused(409, f"“{part.name}” was made again {part.again} times already. More is not possible.")
            if r.state not in ("done", "waiting") or not r.file:
                raise Refused(409, f"“{r.name}” is not there yet.")
            others = [m.id for m in _marked(a, part) if m is not r]
            if again or part.word == "again":
                part.items = [*others, *[r.id] * again]
                part.word, part.wrong = "again" if part.items else "", part.wrong if others else ""
            r.wrong = (my.wrong.strip() or ASKED) if again else ""
            _mark(a, part.at)
            if not again:
                r.word = my.word
            elif a.state not in ("stopped", "failed"):
                states.change(a, "mark")
        return a

    def stop(self, id: str) -> Avatar:
        with self.store.edit(id) as (a, tell):
            states.may(a, "stop")
            self.runs.stop(a, tell)
        return a

    def go_on(self, id: str, how: GoOnWith) -> Avatar:
        with self.store.edit(id) as (a, tell):
            states.may(a, "go on")
            phase, last = a.before, self._last(a, a.before)
            place = how.place or last.place
            gpus = how.gpus or min(last.gpus, PLACES[place].most_gpus)
            limit = how.limit_inr if how.limit_inr is not None or last.place != place else self._rest(last)
            if how.leave_out:
                left = [r.id for r in (*a.movements, *a.expressions) if r.state == "failed" and not r.file]
                if phase != "training" or not left:
                    raise Refused(409, "Only movements and faces that did not succeed can be left out.")
                a.without += left
            states.change(a, "go on")
            if how.leave_out and not plan(a, phase, place, failed=True):
                states.change(a, "everything is made")
                a.problem = None
                return a
            _count_marks(a, phase, new=True)
            self._run(a, tell, phase, place, gpus, limit)
        return a

    def _last(self, a: Avatar, phase: Phase) -> Cost:
        """How it ran the last time: "again" and "go on" do it in the same way."""
        return next((c for c in reversed(a.costs) if c.phase == phase), Cost(phase=phase, place="practice", gpus=1, began=a.created))

    def _rest(self, last: Cost) -> float | None:
        """"As before" never means more than I allowed: what is left of my last limit."""
        if last.limit_inr is None:
            return None
        if last.end == "limit":
            raise Refused(409, f"Your limit of ₹{last.limit_inr:,.0f} is used up. Enter a new one.", "go_on", NEW_LIMIT)
        return last.limit_inr - last.inr

    def _run(self, a: Avatar, tell: Callable, phase: Phase, place: str, gpus: int, limit_inr: float | None) -> None:
        """Everything that has to be true before a run may begin."""
        to, most = PLACES[place], settings().limits  # read anew: a limit of money that was typed in or lowered just now counts at once
        if why := to.closed():
            raise Refused(409, f"{to.name}: {why}", "places", "Choose another place")
        if gpus > to.most_gpus:
            raise Refused(422, f"{to.name} has {to.most_gpus} GPU{'s' * (to.most_gpus > 1)} at most.")
        if phase == "checking":
            if gpus > 1:
                raise Refused(409, "Before your first yes only one GPU works.")
            if not a.face:
                raise Refused(409, "A photo from the front is needed.", "photos", "Add a photo")
            if bad := next((p for p in a.pictures if p.by_me and p.problem), None):
                raise Refused(409, f"{bad.name}: {bad.problem}. Take another photo or leave it out.", "photos", "Change the photos")
            if a.clothes and (why := best_photo(a, "head_front").problem):  # in other clothes my photos are no pictures of his, but all of them are made from this one
                raise Refused(409, f"{PICTURES['head_front']}: {why}. Take another photo or leave it out.", "photos", "Change the photos")
        elif not to.example and any(r.practice and not is_there(r, to.id) for r in (*a.pictures, *(v for v in a.voices if v.id == a.voice and to.can("voice.read")))):
            raise Refused(409, "The pictures and the voice are only stand-ins from practice mode. First start the check on a real place.", "check", "Start the check")
        for r in (*a.movements, *a.expressions) if phase == "training" and a.short else ():
            if r.practice and not wanted(a, r, to.id):  # a stand-in that nobody will replace now must not stay in an avatar that is really made
                r.state, r.file, r.preview, r.practice = "waiting" if r.tries else "missing", "", "", False
        open_ = plan(a, phase, to.id, failed=True)
        never = {f"{home(job)[0]}/{job.item}" for job in open_ if not to.can(job.kind)}
        if open_ and not any(to.can(job.kind) and never.isdisjoint(job.needs) for job in open_):
            raise Refused(409, f"{to.name} cannot make what is still open. {NOT_YET}", "places", "Choose another place")
        if to.needs_limit:
            if limit_inr is None:
                raise Refused(409, f"{to.name} is rented. It never starts without your limit in rupees.", "train", "Enter a limit")
            if limit_inr > most.rupees or gpus > most.gpus:
                raise Refused(409, f"On this PC a run may cost ₹{most.rupees:,.0f} and use {most.gpus} GPUs at most. That stands in trainer.toml.")
            if a.person == "real" and not (a.consent and a.consent.rented):
                raise Refused(409, "The signed form does not allow it that rented machines get the photos.", "consent", "Change the form")
        self.runs.start(a, tell, phase, to, gpus, limit_inr)

    def places(self, avatar: str | None) -> list[Place]:
        a = self.store.avatar(avatar) if avatar else None
        answer = []
        for p in PLACES.values():
            check, training = (plan(a, phase, p.id, failed=True) if a else [] for phase in ("checking", "training"))
            why = p.closed()
            answer.append(Place(
                id=p.id, name=p.name, about=p.about, ready=not why, why=why, example=p.example, inr_per_hour=round(ledger.rupees(p, 3600), 2), most_gpus=p.most_gpus,
                best_gpus=p.best_gpus, needs_limit=p.needs_limit, running=self.runs.at_work(p.id), checking=ledger.estimate(p, 1, check) if check else None,
                training=[ledger.estimate(p, n, training) for n in range(1, p.most_gpus + 1)] if training else [],
                training_short=ledger.estimate(p, 1, few) if a and (few := plan(a.model_copy(update={"short": True}), "training", p.id, failed=True)) else None))
        return answer

    def stop_all(self) -> list[Stopped]:
        """Every run at every place ends."""
        with self.store.lock:
            before = {p.id: self.runs.at_work(p.id) for p in PLACES.values() if not p.closed() or self.runs.at_work(p.id)}
            for id in list(self.runs.runs):
                self.stop(id)
            left = {place: self.runs.at_work(place) for place in before}
        return [Stopped(place=place, stopped=many - left[place], left=left[place], say=f"{PLACES[place].name}: no machine is at work any more.") for place, many in before.items()]

    def _warm(self, speech: Speech, lesson: Lesson) -> None:
        """While he begins to teach, the voice, the ear and the language model are loaded, and the sentences that always come are laid ready."""
        def work() -> None:
            talk.prepare(speech, lesson.when_not_sure.say, lesson.mood)  # most of them are in the store
            with self.warming:
                if not self.warm:
                    speech.hear(bytes(32000))
                if isinstance(self.contents, knowledge.Local) and (not self.warm or self.contents.stands_aside()):
                    self.contents.warm()
                self.warm = True
                if self.lessons:  # it is not over already
                    speech.warm()  # after the language model: when there is not room for both, the answer itself comes first
        threading.Thread(target=work, daemon=True).start()

    def _voice(self, a: Avatar, lesson: Lesson, folder: Path) -> Own | None:
        """The voice that I chose, with its add-on. A stand-in from practice mode is none."""
        voice, addon = next((v for v in a.voices if v.id == a.voice and v.file and not v.practice), None), next((r for r in a.others if r.id == "voice_addon" and r.file), None)
        return own_voice(self.store.file(a.id, voice.file) if voice else None, self.store.file(a.id, addon.file) if addon else None, folder / "spoken",
                         [a.name, lesson.teacher, *(q.student for q in lesson.questions)])

    def _pass_on(self, id: str, lesson: str, question: str, step: str, why: str) -> None:
        """One line for the human teacher: the words and the place, no name and no sound."""
        row = ForTeacher(asked=datetime.now(timezone.utc), lesson=lesson, step=step, question=question, why=why)
        with self.store.lock:
            self.store.avatar(id)  # deleted in the meantime: nothing of it comes back
            with open(self.store.file(id, FOR_TEACHER), "ab") as f:
                f.write(row.model_dump_json().encode() + b"\n")

    def questions(self, id: str) -> list[ForTeacher]:
        self.store.avatar(id)
        file = self.store.file(id, FOR_TEACHER)
        rows = file.read_text("utf-8").splitlines() if file.is_file() else []
        return [ForTeacher.model_validate_json(row) for row in reversed(rows)]

    async def live(self, socket: WebSocket, id: str) -> None:
        """The live lesson of the sample lesson of this avatar (trainer/live/session.py)."""
        await socket.accept()
        try:
            a = await run_in_threadpool(self.store.avatar, id)
            made = next((r for r in a.others if r.id == "lesson" and r.state == "done" and r.file), None)
            if made is None:
                await socket.close(1008, "This avatar has no finished sample lesson yet.")
                return
            file = self.store.file(id, made.file)
            lesson = Lesson.model_validate_json(await run_in_threadpool(file.read_bytes))
            lesson_session = await run_in_threadpool(session.Session, lesson, made.file.rsplit("/", 1)[0] + "/" if "/" in made.file else "")
            speech = self.speech.of(await run_in_threadpool(self._voice, a, lesson, file.parent))
            self.lessons += 1
            try:
                self._warm(speech, lesson)
                await session.run(functools.partial(_hears, socket), functools.partial(_says, socket), lesson_session, lambda send: talk.Talk(
                    lesson_session, self.contents, speech, send, functools.partial(self._pass_on, id, lesson.id), reactions.Has.of(a)),
                    faces.of_avatar(a, self.store.avatars / id, lesson_session))
            finally:
                self.lessons -= 1
                later = threading.Timer(REST, lambda: self.lessons or self.speech.rest())
                later.daemon = True
                later.start()
            await socket.close()
        except Refused as no:
            await socket.close(1008, no.problem.say)
        except WebSocketDisconnect:
            pass  # the browser has gone: after a lost connection it says hello again


async def _hears(socket: WebSocket) -> str | bytes:
    m = await socket.receive()
    if m["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(m.get("code", 1000))
    return m["bytes"] if m.get("bytes") is not None else m["text"]


async def _says(socket: WebSocket, part: str | bytes) -> None:
    await (socket.send_bytes(part) if isinstance(part, bytes) else socket.send_text(part))


def _marked(a: Avatar, part: Part) -> list[Result]:
    """What has to be made again because of this part. My own photos never."""
    return [r for r in of_part(a, part.id) if part.word == "again" and (not part.items or r.id in part.items) and not (isinstance(r, Picture) and r.by_me)]


def _clothes(said: str) -> str:
    """Only what the picture model has words for. "own": what he wears on my photos (a form cannot say "nothing")."""
    if said := said.strip().removeprefix("own"):
        if not dressed(said):
            raise Refused(422, f"There are no clothes with the name “{said}”.")
    return said


def _mark(a: Avatar, at: str) -> None:
    """Exactly what I marked at this yes waits for a new version. A mark that I took back: the version that is there counts again."""
    parts = [part for part in a.parts if part.at == at]
    marked = {id(r) for part in parts for r in _marked(a, part)}
    for r in (r for part in parts for r in of_part(a, part.id)):
        if id(r) in marked:
            r.state, r.word, r.refused = "waiting", "again", 0
        elif r.word == "again":
            r.state, r.word, r.wrong = "done", "", ""


def _count_marks(a: Avatar, phase: Phase, new: bool = False) -> None:
    """The marks go into the run that begins now: one more of the three times for each part. What shares something with it waits for my word again: writing is also a
    part of the movements. `new`: a run goes on, and only what I marked since it stopped is counted."""
    parts = [part for part in a.parts if part.at == ("first" if phase == "checking" else "second")]
    if new:
        parts = [part for part in parts if part.word == "again" and any(r.wrong for r in _marked(a, part))]
    marked = {id(r) for part in parts for r in _marked(a, part)}
    for part in parts:
        if part.word == "again":
            part.again += 1
            for r in _marked(a, part):
                r.again, r.wrong = r.wrong or part.wrong or ASKED, ""
        elif part.word == "good" and any(id(r) in marked for r in of_part(a, part.id)):
            part.word, part.new = "", True


def _photo(a: Avatar, id: str) -> Photo:
    for p in a.photos:
        if p.id == id:
            return p
    raise Refused(404, "This photo does not exist any more.")


@functools.cache
def _top(file: Path) -> int | None:
    """The first row in which the teacher of a picture begins, in rows of the picture."""
    try:
        box = Image.open(file).getchannel("A").getbbox()
    except (OSError, ValueError):
        return None
    return None if box is None else box[1]


@functools.cache
def _tip(file: Path) -> tuple[float, float] | None:
    """The tip of the stylus in the picture of a pose at the board, in shares of its side."""
    try:
        with Image.open(file) as p:
            ends = stylus(np.asarray(p.convert("RGBA")))
            return None if ends is None else (ends[0][0] / p.width, ends[0][1] / p.height)
    except (OSError, ValueError):
        return None


@functools.cache
def _size(file: Path) -> tuple[int, int] | None:
    try:
        return Image.open(file).size if file.is_file() else None
    except OSError:
        return None


def _part(range: str, size: int) -> tuple[int, int]:
    """The first and the last byte that the browser wants. It asks for one part at a time, so that a video can be jumped through."""
    if not range:
        return 0, size - 1
    wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", range)
    if not wanted or not any(wanted.groups()):
        raise Refused(416, "Only one part of a file can be asked for.")
    first, last = wanted.groups()
    start, end = (int(first), min(int(last or size), size - 1)) if first else (max(0, size - int(last)), size - 1)
    if start > end:
        raise Refused(416, "This part of the file does not exist.")
    return start, end


def _pieces(file: Path, start: int, end: int) -> Iterator[bytes]:
    """Opens the file for each piece anew. A page with a paused video would hold it open otherwise, and on Windows the avatar could not be deleted."""
    while start <= end:
        with open(file, "rb") as f:
            f.seek(start)
            piece = f.read(min(1 << 18, end - start + 1))
        if not piece:
            raise OSError("The file has become shorter while it was on its way.")
        start += len(piece)
        yield piece


@dataclass
class Look:
    """What the networks saw in one stored photo: enough for the doubles and for the face score against the front photo."""

    seen: look_at.Seen
    face: np.ndarray | None
    grey: np.ndarray

    @classmethod
    def of(cls, picture) -> Look:
        seen = look_at.see(picture)
        return cls(seen, seeing.face_print(picture, seen.face) if seen.face else None, look_at.fingerprint(picture))
