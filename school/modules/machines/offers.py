"""What module 15 does for the others (docs/school/CONTRACTS.md).

    machines.face(c, session_id) -> {"state": "starting" | "ready" | "waiting" | "none", "address": str, "wait": seconds}
    machines.health(c, school_id) -> "good" | "warning" | "bad" | "unknown"     (for the page of all schools, module 12)

The classroom (module 2) asks it for the face of a session. First version (task 15.1): the face of module 1 runs on a rented GPU only when the
owner has said yes for that run, and nothing here starts one. So:
- no face server named for this PC (TRAINER_FACE empty, as on every PC today): "none", and the class goes on with the practice teacher;
- a face server named, and it answers: "ready", with its address;
- a face server named, and it does not answer (yet): "waiting"; `wait` stays 0 while nobody knows how long, the page then says "soon".
"starting" and a real queue come with task 15.2 (a class asks, a machine starts, a limit for each day), which needs the owner's yes and limit.
"""
from __future__ import annotations

import os
import socket
import uuid

import psycopg

NONE = {"state": "none", "address": "", "wait": 0}


def face(c: psycopg.Connection, session_id: object) -> dict:
    """`c`: the connection of the asking school, so a session of another school is not found and gets "none"."""
    try:
        session = uuid.UUID(str(session_id))
    except ValueError:  # checked here: a wrong id in the database would break the transaction of the caller
        return dict(NONE)
    if not c.execute("select 1 as there from core.session where id = %s and state <> 'ended'", (session,)).fetchone():
        return dict(NONE)
    address = os.environ.get("TRAINER_FACE", "").strip()
    if not address:
        return dict(NONE)
    host, _, port = address.rpartition(":")
    try:
        socket.create_connection((host or "127.0.0.1", int(port)), timeout=0.5).close()
    except (OSError, ValueError):
        return {"state": "waiting", "address": "", "wait": 0}
    return {"state": "ready", "address": address, "wait": 0}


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
