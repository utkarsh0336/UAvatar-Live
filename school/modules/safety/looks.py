"""Who of a school looked at the data of its students (task 14.4, PDF 9.5: access to student records).

No module has to do anything for it: after an answer, the core says which call it was (people.LOOKED), and looks.json says whose data that call shows. One line in an hour for
the same person and the same thing: a console that asks every few seconds does not drown the log. Parents who look at their own child and students who look at themselves are
not noted. A note that could not be written never takes the page away from a class; it stands in the log of the service.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from functools import cache

from school import db, events
from school.people import Person
from school.settings import MODULES

log = logging.getLogger("school.safety")
STAFF = ("teacher", "school_admin")
AGAIN = 3600.0  # seconds
_noted: dict[tuple, float] = {}


@cache
def load() -> dict[str, dict]:
    whole: dict[str, dict] = {"seen": {}, "not_seen": {}}
    for file in sorted(MODULES.glob("*/looks.json")):
        part = json.loads(file.read_text("utf-8"))
        for section, calls in whole.items():
            for call, says in part.get(section, {}).items():
                if any(call in s for s in whole.values()):
                    raise ValueError(f"{call} stands twice in the looks.json of the modules")
                calls[call] = says
    return whole


def looked(me: Person, call: str, values: dict) -> Callable[[], None] | None:
    """For people.LOOKED: the line to write, or None. It runs after every answer to somebody, so it only looks into a list."""
    says = load()["seen"].get(call)
    if not says or not me.school_id or not me.is_a(*says.get("roles", STAFF)) or any(str(values.get(k)) not in v for k, v in says.get("only", {}).items()):
        return None
    whose = str(values.get(says.get("of", ""), ""))
    key, now = (me.id, says["kind"], whose or call), time.monotonic()
    if now - _noted.get(key, -AGAIN) < AGAIN:
        return None
    if len(_noted) > 20_000:
        _noted.clear()
    _noted[key] = now

    def note() -> None:
        try:
            with db.school(me) as c:
                if says["kind"] == "student":
                    whose_uid = c.execute("select uid from core.person where id::text = %s", (whose,)).fetchone()
                    events.audit(c, me, "safety.seen", whose_uid["uid"] if whose_uid else whose, kind="student")
                else:
                    events.audit(c, me, "safety.seen", whose, kind=says["kind"])
        except Exception:
            _noted.pop(key, None)
            log.exception("a look at a student's data could not be noted")
    return note
