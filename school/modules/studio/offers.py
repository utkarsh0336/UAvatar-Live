"""What the studio does for other modules (docs/school/CONTRACTS.md). Each gets a connection of one school, as db.school or db.school_by_id give it."""
from __future__ import annotations

import psycopg

from . import trainer


def avatars(c: psycopg.Connection) -> list[dict]:
    """The avatars that the people of this school made in the studio, for UAvatar's knowledge admin (module 4): who made it, and how far it is.
    avatar_id is the row in core.avatar to which lessons are attached. It is not a list for a class: an avatar of the studio is seen only by its maker."""
    return c.execute("""select a.avatar_id, a.trainer_id, a.name, a.language, a.person, a.state, a.created_at, p.shown_name as maker
                        from studio.avatar a join core.person p on p.id = a.maker_id order by a.created_at""").fetchall()


def maker(c: psycopg.Connection, avatar_id: str) -> str | None:
    """The person who made this avatar of core.avatar in the studio; None: it was not made here."""
    row = c.execute("select maker_id from studio.avatar where avatar_id = %s", (avatar_id,)).fetchone()
    return str(row["maker_id"]) if row else None


def speed(c: psycopg.Connection, trainer_id: str) -> float:
    """How quickly this avatar speaks, as its maker chose it: 1 is his own speed, 0.85 slow. An avatar that was not made in the studio: 1."""
    row = c.execute("select speed from studio.avatar where trainer_id = %s", (trainer_id,)).fetchone()
    return float(row["speed"]) if row else 1.0


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything the studio holds about this person (PDF 9.3, a request for access). The pictures themselves lie in module 1 and are shown on the studio's pages."""
    rows = c.execute("""select name, language, speed, person, consent_at, rented, state, created_at from studio.avatar where maker_id = %s order by created_at""", (person_id,)).fetchall()
    asked = c.execute("""select a.name as avatar, r.place, r.state, r.asked_at, r.answer from studio.request r join studio.avatar a on a.id = r.studio_id
                         where r.asked_by = %s order by r.asked_at""", (person_id,)).fetchall()
    return {"avatars": [r | {"speed": float(r["speed"])} for r in rows], "requests": asked} if rows or asked else {}


def forget_person(c: psycopg.Connection, person_id: str) -> int:
    """Deletes every avatar of this person with all its files, in module 1 too, before the person himself is deleted (PDF 9.3). Gives how many."""
    door, rows = trainer.door(), c.execute("select id, trainer_id, avatar_id from studio.avatar where maker_id = %s", (person_id,)).fetchall()
    for row in rows:
        try:
            door.delete(row["trainer_id"], door.avatar(row["trainer_id"])["name"])
        except Exception as e:  # noqa: BLE001
            if getattr(e, "status", 0) != 404:
                raise
        c.execute("delete from studio.avatar where id = %s", (row["id"],))
        c.execute("delete from core.avatar where id = %s", (row["avatar_id"],))
    return len(rows)


def all_avatars(c: psycopg.Connection) -> list[dict]:
    """For the page "Knowledge admin" only, with db.platform(): every avatar made in the studio, of every school and of UAvatar itself, with its maker and school."""
    from school import db

    found: list[dict] = []
    for school in c.execute("select id, name from core.school order by name").fetchall():
        with db.school_by_id(school["id"]) as s:
            found += [r | {"school": school["name"]} for r in s.execute(
                """select a.trainer_id, a.name, p.shown_name as maker, a.state, a.created_at as made_at
                   from studio.avatar a join core.person p on p.id = a.maker_id order by a.created_at""").fetchall()]
    found += [r | {"school": "UAvatar"} for r in c.execute("""select a.trainer_id, a.name, coalesce(p.shown_name, '') as maker, a.state, a.created_at as made_at
                   from studio.ours a left join core.platform_person p on p.id = a.maker_id order by a.created_at""").fetchall()]
    return found
