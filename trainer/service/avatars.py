"""What each call does. The names and the parameters are those of trainer/contract/calls.py; web.py connects the two."""
from __future__ import annotations

import asyncio
import re
import secrets
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import BackgroundTasks, UploadFile, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..checks import photos as look_at
from ..checks import problem
from ..contract import (Approve, Avatar, Consent, Delete, Event, Export, GoOnWith, MovePhoto, Photo, Place, Short, StartCheck, Stopped, Train, Upload, Verdict)
from ..files import move, write
from ..names import PICTURES
from ..settings import settings
from . import states, transfer
from .overview import complete
from .problems import Refused
from .store import GONE, NO_FILE, Store

TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4"}
MOST_PHOTOS = len(PICTURES)
FOR_EVER = {"Cache-Control": "private, max-age=31536000, immutable"}  # a new version always has a new path


class Service:
    def __init__(self) -> None:
        self.limits = settings().limits
        self.store = Store()
        self.store.begin()
        self.found = self.store.build()
        self.ending: Callable[[], bool] = lambda: False  # web.py knows when the service ends

    def close(self) -> None:
        self.store.close()

    # --- avatars ---
    def avatars(self) -> list[Short]:
        return self.store.list()

    def avatar(self, id: str) -> Avatar:
        return self.store.avatar(id)

    def create(self, name: str, person: str, look: str, voice_words: str, rented: bool, consent: UploadFile | None) -> Avatar:
        name, form = name.strip(), self._form(consent)
        id = f"{re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')[:20] or 'avatar'}-{secrets.token_hex(2)}"
        now = datetime.now(timezone.utc)
        avatar = Avatar(id=id, name=name, person=person, look=look, voice_words=voice_words.strip(), state="draft", created=now, changed=now)
        with self.store.unfinished("new") as work:
            if form:
                avatar.consent = self._keep(work / id, form, rented)
            write(work / id / "avatar.json", complete(avatar).model_dump_json(indent=1).encode())
            self.store.take_in(work / id, avatar)
        self.store.tell(avatar, "state")
        return avatar

    def change(self, id: str, name: str | None, person: str | None, look: str | None, voice_words: str | None, rented: bool | None, consent: UploadFile | None) -> Avatar:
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

    def delete(self, id: str, typed: Delete) -> None:
        with self.store.lock:
            if typed.name.strip() != self.store.avatar(id).name:
                raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.")
            self.store.delete(id)

    # --- photos ---
    def photos(self, id: str, files: list[UploadFile]) -> list[Upload]:
        a = self.store.avatar(id)
        self._may_have_photos(a)
        if len(files) > self.limits.photos:
            raise Refused(413, f"Please send at most {self.limits.photos} photos at once.")
        with self.store.unfinished("photos") as work:
            with ThreadPoolExecutor(4) as pool:
                answers = list(pool.map(lambda f: self._read(f, work), files))  # outside of the lock: nobody has to wait for it
            if any(u.photo for u in answers):
                with self.store.edit(id) as (a, tell):
                    self._may_have_photos(a)
                    for u in answers:
                        if u.photo and len(a.photos) >= MOST_PHOTOS:
                            u.photo, u.problem = None, f"An avatar has {MOST_PHOTOS} photos at most. Delete one first."
                        if u.photo:
                            new = self.store.file(id, u.photo.file)
                            new.parent.mkdir(exist_ok=True)
                            move(work / new.name, new)
                            a.photos.append(u.photo)
                            tell("result", item=f"photos/{u.photo.id}")
                    states.change(a, "photos")
            return answers

    def move_photo(self, id: str, photo: str, to: MovePhoto) -> Avatar:
        if to.place and to.place not in PICTURES:
            raise Refused(422, "There is no such place for a photo.")
        with self.store.edit(id) as (a, _):
            states.change(a, "photos")
            p = _photo(a, photo)
            p.place, p.by_me = to.place, True
            if picture := look_at.open_photo(self.store.file(id, p.file)):
                p.checks = look_at.check(picture, p.place)  # from behind there may be no face
                p.problem = problem(p.checks)
        return a

    def delete_photo(self, id: str, photo: str) -> Avatar:
        with self.store.edit(id) as (a, _):
            states.change(a, "photos")
            a.photos.remove(p := _photo(a, photo))
            self.store.remove(id, p.file)
        return a

    def _may_have_photos(self, a: Avatar) -> None:
        states.may(a, "photos")
        if a.person == "real" and not a.consent:
            raise Refused(409, "First add the signed consent form. Without it no photo of a real person is stored.", "consent", "Add the form")

    def _read(self, file: UploadFile, work: Path) -> Upload:
        """One photo gets its form for the folder: upright, as a JPEG, without the notes of the phone."""
        name = Path(file.filename or "").name
        if file.size > self.limits.photo_mb * 1_000_000:
            return Upload(file=name, problem=f"Too large: {file.size / 1_000_000:.0f} MB. A photo may have {self.limits.photo_mb:g} MB.")
        picture = look_at.open_photo(file.file)
        if not picture:
            return Upload(file=name, problem="This is not a picture that can be read. Use JPEG, PNG, WebP or HEIC.")
        id = secrets.token_hex(4)
        picture.save(work / f"{id}.jpg", "JPEG", quality=95, subsampling=0)
        place = next((p for p in sorted(PICTURES, key=len, reverse=True) if p in name.lower().replace("-", "_")), "")
        found = look_at.check(picture, place)
        return Upload(file=name, problem=problem(found), photo=Photo(id=id, place=place, file=f"photos/{id}.jpg", size=picture.size, checks=found, problem=problem(found)))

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
        """Pictures, sounds and clips. The signed form is not for the pages."""
        file = self.store.file(id, path)
        if file.suffix not in TYPES or path.lower().startswith("consent/") or not file.is_file():
            raise Refused(404, NO_FILE)
        size = file.stat().st_size
        start, end = _part(range, size)
        headers = FOR_EVER | {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1)} | ({"Content-Range": f"bytes {start}-{end}/{size}"} if range else {})
        return StreamingResponse(_pieces(file, start, end), 206 if range else 200, headers, TYPES[file.suffix])

    def events(self, id: str, last_event_id: int) -> StreamingResponse:
        self.store.avatar(id)
        return StreamingResponse(self._events(id, last_event_id), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    async def _events(self, id: str, last: int) -> AsyncIterator[str]:
        """First what this page has missed, then how things stand now, then everything new."""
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
            news = self.store.events(id, last) if last or not first else []
            if first or not news:
                news.append(Event(id=self.store.last(id), at=datetime.now(timezone.utc), kind="state" if first else "progress", state=a.state, progress=a.progress))
            return news

    def export_avatar(self, id: str, how: Export) -> StreamingResponse:
        pieces, end = transfer.send(self.store, id, how.what), BackgroundTasks()
        end.add_task(pieces.close)  # also when the page breaks it off: until then nothing of the avatar can be deleted
        return StreamingResponse(pieces, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{id}.zip"'}, background=end)

    def import_avatar(self, file: UploadFile) -> Avatar:
        return transfer.take(self.store, file.file)

    # --- what later prompts bring: the states are looked at already ---
    def check(self, id: str, how: StartCheck) -> Avatar:
        return self._later(3, id, "check")

    def approve(self, id: str, yes: Approve) -> Avatar:
        return self._later(3, id, f"{yes.which} yes")

    def train(self, id: str, how: Train) -> Avatar:
        return self._later(3, id, "train")

    def verdict(self, id: str, my: Verdict) -> Avatar:
        return self._later(3, id, my.word)

    def stop(self, id: str) -> Avatar:
        return self._later(3, id, "stop")

    def go_on(self, id: str, how: GoOnWith) -> Avatar:
        return self._later(3, id, "go on")

    def places(self, avatar: str | None) -> list[Place]:
        return self._later(3)

    def stop_all(self) -> list[Stopped]:
        return self._later(3)

    async def live(self, socket: WebSocket, id: str) -> None:
        await socket.close(reason="The live lesson comes with prompt 7.")

    def _later(self, prompt: int, id: str = "", what: str = ""):
        if id:
            states.may(self.store.avatar(id), what)
        raise Refused(501, f"This part of the module comes with prompt {prompt}.")


def _photo(a: Avatar, id: str) -> Photo:
    for p in a.photos:
        if p.id == id:
            return p
    raise Refused(404, "This photo does not exist any more.")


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
        start += len(piece)
        yield piece
