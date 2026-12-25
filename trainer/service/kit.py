"""Eitan, the sample avatar of the kit. His avatar.json has a form of its own: a list of pictures, voices and cut-outs. Here it gets the form of the contract."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from ..checks import photos, problem
from ..contract import Avatar, Photo, Voice
from ..lists import load

KEPT = "kit.json"  # his old file stays under this name


def is_kit(old) -> bool:
    return isinstance(old, dict) and "pictures" in old and "voices" in old and "steps" not in old


def avatar(old: dict, folder: Path) -> Avatar:
    """A draft with 27 pictures and four stand-in voices."""
    made = datetime.fromtimestamp((folder / "avatar.json").stat().st_mtime, timezone.utc)
    texts = {v["id"]: v["description"] for v in load("voice")["voices"]}
    front = next((photos.open_photo(folder / p["file"]) for p in old["pictures"] if p["id"] == "head_front"), None)
    front = photos.face_print(front) if front else None
    with ThreadPoolExecutor(4) as pool:
        return Avatar(
            id=folder.name, name=old["name"], person=old["person"], look=old["look"], about=old["about"], state="draft", created=made, changed=made, example=True,
            photos=list(pool.map(lambda p: _photo(p, folder, front), old["pictures"])),
            voices=[Voice(id=v["id"], name=v["name"], state="done", file=v["file"], tries=1, practice="stand-in" in v.get("made_with", ""), about=texts[v["id"]],
                          says=load("voice")["sample_sentence"]) for v in old["voices"]])


def _photo(p: dict, folder: Path, front) -> Photo:
    picture = photos.open_photo(folder / p["file"])
    if not picture:
        return Photo(id=p["id"], place=p["id"], file=p["file"], size=p["size"], problem="This file cannot be read as a picture")
    found = photos.check(picture, p["id"], front)
    return Photo(id=p["id"], place=p["id"], file=p["file"], size=picture.size, checks=found, problem=problem(found))
