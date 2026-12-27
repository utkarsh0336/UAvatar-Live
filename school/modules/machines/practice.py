"""Practice data of module 15: once in a new practice database, never on a server.

Three alarms of the last days, invented and marked as practice, already acknowledged by the practice admin: the list of alarms shows how an answered
alarm looks. Real alarms come from the watch by themselves.
"""
from __future__ import annotations

from school.people import by_email
from school.settings import practice

from . import watch

ALARMS = (  # kind, about, level, why, raised days ago, minutes until over, note
    ("down", "trainer", "urgent", "trainer_fell", 3, 12, "Practice: the service of the avatar was started again."),
    ("memory", "memory", "warn", "memory_low", 2, 25, "Practice: two programs were closed."),
    ("disk", "disk", "warn", "disk_low", 1, 90, "Practice: old practice clips were deleted."),
)


def build() -> bool:
    if not practice():
        return False
    me = by_email("platform@uavatar.example")
    if me is None:
        return False
    with watch.connection(me) as c:
        if c.execute("select 1 as there from machines.alarm where practice").fetchone():
            return False
        for kind, about, level, why, days, minutes, note in ALARMS:
            c.execute("""insert into machines.alarm (kind, about, level, why, practice, raised_at, cleared_at, read_at, read_by, acknowledged_at, acknowledged_by, note)
                         values (%(kind)s, %(about)s, %(level)s, %(why)s, true, now() - %(days)s * interval '1 day', now() - %(days)s * interval '1 day' + %(minutes)s * interval '1 minute',
                                 now() - %(days)s * interval '1 day' + interval '5 minutes', %(me)s, now() - %(days)s * interval '1 day' + %(minutes)s * interval '1 minute', %(me)s, %(note)s)""",
                      {"kind": kind, "about": about, "level": level, "why": why, "days": days, "minutes": minutes, "me": me.id, "note": note})
    return True
