"""Avatar profiles: one JSON file for each avatar in frontend/src/profiles. The website and the server read the same files; a new avatar is a copy of one."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "frontend" / "src" / "profiles"  # in the image of the server: AVATAR_PROFILES
VOICE = re.compile(r"[a-z]{2}_[a-z]+")


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    voice: str
    company: str
    greeting: str
    goodbye: str
    identity: str
    manner: str = ""
    role: str = ""
    knowledge: tuple[str, ...] = ()
    asks_back: tuple[str, ...] = ()
    rules: tuple[str, ...] = field(default=())

    def welcome(self, caller: str = "") -> str:
        return self.greeting.replace("{name}", f" {caller}" if caller else "")


def load(folder: Path | None = None) -> dict[str, Profile]:
    """Every *.json of the folder. A broken one stops the server at its start, not in a call."""
    folder = Path(folder or os.environ.get("AVATAR_PROFILES") or FOLDER)
    found = {}
    for file in sorted(folder.glob("*.json")):
        raw = json.loads(file.read_text("utf-8"))
        p = Profile(**{k: tuple(raw[k]) if isinstance(raw[k], list) else raw[k] for k in Profile.__dataclass_fields__ if k in raw})
        if p.id != file.stem or not VOICE.fullmatch(p.voice):
            raise ValueError(f"{file.name}: the id must be the name of the file, and the voice one of Kokoro's")
        found[p.id] = p
    if not found:
        raise ValueError(f"No avatar profile in {folder}")
    return found
