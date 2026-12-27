"""Practice data of module 10, only on a PC: the office of the Haifa practice school has said yes to the camera, Bergen has not.
The camera still counts only where UAvatar's switch (module 12) allows it as well. Nothing here is a picture."""
from __future__ import annotations

from school import db, events
from school.people import by_email
from school.settings import practice


def build() -> list[str]:
    office = by_email("admin@haifa.example")
    if not practice() or office is None:
        return []
    with db.school(office) as c:
        if c.execute("select 1 from camera.school_yes").fetchone():
            return []
        c.execute("insert into camera.school_yes (school_id, is_on, person_id) values (%s, true, %s)", (office.school_id, office.id))
        events.audit(c, office, "camera.school_switched", "", on=True, practice=True)
    return ["Haifa Practice School"]
