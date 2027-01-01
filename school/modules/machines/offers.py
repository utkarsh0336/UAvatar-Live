"""What module 15 does for the others (docs/school/CONTRACTS.md).

    machines.face(c, session_id) -> {"state": "starting" | "ready" | "waiting" | "none" | "unknown", "address": str, "wait": seconds}
    machines.wanted(c, session_id) -> None      (the class, while it has a face: somebody is there; without this word the card ends)
    machines.health(c, school_id) -> "good" | "warning" | "bad" | "unknown"     (for the page of all schools, module 12)
    machines.alarms(c, me) -> how many alarms wait for UAvatar's admin          (for his start page, module 17)

The classroom (module 2) asks `face` for the face of a session. When the operator has switched on places for graphics cards (places.py, task 15.2), the class gets a place or waits
for one. Until then nothing here starts a card, and only this remains:

The face server of module 1 has ONE place, and it gives it to the newest line: whoever connects "only to look" ends the live face of the lesson that is running
(trainer/gpu/face_server/server.py). So nothing here ever connects to it. It has no call yet that says whether its place is free (asked of module 1, see "Waits
for" in docs/school/status/M15.md). Until then:
- no face server named for this PC (TRAINER_FACE empty, as on every PC today): "none", and the class goes on with the practice teacher;
- one is named on this PC, and the system's own list of open ports shows that nothing listens there: "waiting" (that list touches nobody's line);
- else "unknown": it may be free, taken or gone. The class goes on with the practice teacher and does not try the address on its own.
"""
from __future__ import annotations

import os
import uuid
from typing import TYPE_CHECKING

import psutil
import psycopg

from . import places

if TYPE_CHECKING:
    from school.people import Person

NONE = {"state": "none", "address": "", "wait": 0}


def face(c: psycopg.Connection, session_id: object) -> dict:
    """`c`: the connection of the asking school, so a session of another school is not found and gets "none"."""
    row = _running(c, session_id)
    if not row:
        return dict(NONE)
    if (place := places.face(row["school_id"], row["id"]))["state"] != "none":
        return place
    address = os.environ.get("TRAINER_FACE", "").strip()
    if not address:
        return dict(NONE)
    return NONE | {"state": "waiting" if _nobody_listens(address) else "unknown"}


def wanted(c: psycopg.Connection, session_id: object) -> None:
    """Somebody looks at this class now. Said at least every 30 seconds while its face is on; a card whose class is silent ends."""
    if row := _running(c, session_id):
        places.wanted(row["id"])


def _running(c: psycopg.Connection, session_id: object) -> dict | None:
    try:
        session = uuid.UUID(str(session_id))
    except ValueError:  # checked here: a wrong id in the database would break the transaction of the caller
        return None
    return c.execute("select id, school_id from core.session where id = %s and state <> 'ended'", (session,)).fetchone()


def _nobody_listens(address: str) -> bool:
    """True only when this is certain: an address on this PC, and no program listens there. Read from the system's list; nothing is sent to the address."""
    host, _, port = address.rpartition(":")
    if host not in ("", "127.0.0.1", "localhost") or not port.isdecimal():
        return False
    try:
        return not any(line.status == psutil.CONN_LISTEN and line.laddr and line.laddr.port == int(port) for line in psutil.net_connections("tcp"))
    except (psutil.Error, OSError):  # this system does not show it
        return False


HEALTH = ("good", "warning", "bad", "unknown")


def health(c: psycopg.Connection, school_id: object) -> str:
    """For the page of all schools (module 12): "good", "warning", "bad" or "unknown". `c`: a connection of db.platform().
    One word from the last look of the watch (machines.health() in the database); "unknown" for a school that does not exist, or when nobody looked for ten minutes."""
    try:
        school = uuid.UUID(str(school_id))
    except ValueError:
        return "unknown"
    if not c.execute("select 1 as there from core.school where id = %s", (school,)).fetchone():
        return "unknown"
    said = c.execute("select machines.health() as word").fetchone()["word"]
    return said if said in HEALTH else "unknown"


def alarms(c: psycopg.Connection, me: Person) -> int:
    """For the start page of UAvatar's admin (module 17): how many alarms he has not acknowledged yet; 0 for everybody else. `c`: a connection of db.platform().
    The alarms about rented GPUs and the owner's money count only for the admin with the second factor, as on the page "Servers and GPUs"."""
    if not me.is_a("platform_admin"):
        return 0
    return c.execute("select machines.open_alarms(%s) as n", (me.factors >= 2,)).fetchone()["n"]
