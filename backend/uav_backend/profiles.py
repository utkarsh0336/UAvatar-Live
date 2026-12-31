"""Avatar profiles: one JSON file for each avatar in frontend/src/profiles. The website and the server read the same files; a new avatar is a copy of one."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "frontend" / "src" / "profiles"  # in the image of the server: AVATAR_PROFILES
# "avatar": can be called, a voice of Kokoro. "guide": Sofia on the home page, never in the call list, a speaker of Supertonic.
VOICES = {"avatar": re.compile(r"[a-z]{2}_[a-z]+"), "guide": re.compile(r"supertonic-\d+")}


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
    leads: tuple[str, ...] = ()  # short words while an answer is late; none of them promises one
    rules: tuple[str, ...] = field(default=())

    def welcome(self, caller: str = "") -> str:
        return self.greeting.replace("{name}", f" {caller}" if caller else "")


def load(folder: Path | None = None, kind: str = "avatar") -> dict[str, Profile]:
    """Every *.json of the folder that is of this kind. A broken one stops the server at its start, not in a call."""
    folder = Path(folder or os.environ.get("AVATAR_PROFILES") or FOLDER)
    found = {}
    for file in sorted(folder.glob("*.json")):
        raw = json.loads(file.read_text("utf-8"))
        if raw.get("kind", "avatar") not in VOICES:
            raise ValueError(f"{file.name}: the kind must be one of {', '.join(VOICES)}")
        if raw.get("kind", "avatar") != kind:
            continue
        p = Profile(**{k: tuple(raw[k]) if isinstance(raw[k], list) else raw[k] for k in Profile.__dataclass_fields__ if k in raw})
        if p.id != file.stem or not VOICES[kind].fullmatch(p.voice):
            raise ValueError(f"{file.name}: the id must be the name of the file, and the voice must fit the kind")
        found[p.id] = p
    if not found:
        raise ValueError(f"No avatar profile in {folder}")
    return found
