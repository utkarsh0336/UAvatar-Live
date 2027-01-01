"""Leading films: a real adult shows a large movement, and the avatar follows it (steps/lead.py). One film for each movement, for all avatars of this PC.

The person in the film signs a form of their own (docs/school: the consent form of the studio). The film itself is not kept: only the points of their joints, and the form. Nothing of
them but these points ever goes to a rented machine. Whoever takes the consent back is deleted with one call. A film leads only after somebody has switched it on: it was never tried
with the real model."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile

from ..contract import Lead, Leads, UseLead
from ..files import gone, write
from ..lists import load
from ..settings import data
from ..steps import lead, stands_in
from .problems import Refused

MODEL = "clips-led"
MOVES = {"to_board": "Turning to the board", "up": "Raising the arm to the board", "down": "Lowering the arm", "point": "Pointing to the side", "back": "Looking back over the shoulder",
         "step_aside": "Stepping aside", "step_back": "Stepping back", "go_to_board": "Going to the board", "leave_board": "Leaving the board"}
FILM_MB = 200
READ: dict[Path, tuple[int, dict]] = {}  # the points of a film, until the file changes


def move_of(item: str) -> str:
    """to_board_2 → to_board; "": no film leads this clip."""
    name = re.sub(r"_?\d+$", "", item)
    return name if name in MOVES else ""


def _folder(move: str) -> Path:
    if move not in MOVES:
        raise Refused(404, "There is no large movement with this name.")
    return data() / "leads" / move


def _about(move: str) -> dict:
    try:
        return json.loads((_folder(move) / "about.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def in_use() -> list[str]:
    return [move for move in MOVES if _about(move).get("on")]


def for_clip(item: str) -> dict | None:
    """The points that lead this clip, or None: no film, or nobody has switched it on."""
    move = move_of(item)
    if not move or not _about(move).get("on"):
        return None
    file = _folder(move) / "points.json"
    try:
        when = file.stat().st_mtime_ns
        if READ.get(file, (0,))[0] != when:
            READ[file] = when, json.loads(file.read_text("utf-8"))
        return READ[file][1]
    except (OSError, ValueError):
        return None


def missing() -> str:
    """Why no film can lead yet, or ""."""
    from ..gpu import cloud

    if stands_in() or cloud.filled(MODEL):
        return ""
    return f"The video model that follows a film is not at the rented place yet: python -m trainer gpu fill {MODEL}."


def _lead(move: str) -> Lead:
    about = _about(move)
    many = sum(move_of(m["id"]) == move for m in load("movements")["movements"])
    return Lead(movement=move, name=MOVES[move], clips=many, there=bool(about), on=bool(about.get("on")), at=about.get("at"), seconds=about.get("seconds", 0.0))


class LeadingFilms:
    """These calls of the contract. The service has them beside those of the avatars."""

    def leads(self) -> Leads:
        return Leads(leads=[_lead(move) for move in MOVES], missing=missing())

    def add_lead(self, movement: str, film: UploadFile, consent: UploadFile, adult: bool) -> Lead:
        to = _folder(movement)
        if not adult:
            raise Refused(422, "Only a film of an adult may be used, never one of a child.")
        if film.size > FILM_MB * 1_000_000:
            raise Refused(413, f"The film is too large: {FILM_MB} MB at most.")
        ending, form = self._form(consent)
        with tempfile.TemporaryDirectory(prefix="trainer-lead-") as room:  # the film lies there only while it is looked at
            file = Path(room) / "film"
            with open(file, "wb") as out:
                shutil.copyfileobj(film.file, out)
            try:
                points = lead.read(file)
            except lead.Unfit as no:
                raise Refused(422, str(no)) from None
        with self.store.lock:
            gone(to)
            write(to / f"form{ending}", form)
            write(to / "points.json", json.dumps(points).encode())
            write(to / "about.json", json.dumps({"at": datetime.now(timezone.utc).isoformat(), "seconds": round(len(points["points"]) / lead.RATE, 1), "on": False}).encode())  # last: now it is there
        return _lead(movement)

    def use_lead(self, movement: str, how: UseLead) -> Lead:
        to = _folder(movement)
        with self.store.lock:
            about = _about(movement)
            if not about:
                raise Refused(404, "There is no film for this movement.")
            if how.on and (why := missing()):
                raise Refused(409, why)
            write(to / "about.json", json.dumps(about | {"on": how.on}).encode())
        return _lead(movement)

    def delete_lead(self, movement: str) -> None:
        with self.store.lock:
            gone(_folder(movement))
