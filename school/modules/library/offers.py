"""What the knowledge base does for other modules (docs/school/CONTRACTS.md). Each gets a connection of one school, as db.school or db.school_by_id give it."""
from __future__ import annotations

import psycopg

from school.settings import data



def waiting(c: psycopg.Connection, me) -> int:
    """How many documents wait for the yes of this person: of the school's office with the connection of its school, of UAvatar with db.platform(). 0 for everybody else."""
    from . import api

    return api._how_many_wait(c, me)


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """What this part holds about one person (PDF 9.3): the folders and files that this person put here, and what this person asked for an avatar."""
    made = c.execute("""select name, kind, file_name, owner_id is not null as own, made_at, binned_at from library.item where made_by = %(p)s or owner_id = %(p)s order by made_at""", {"p": person_id}).fetchall()
    asked = c.execute("""select i.name as document, g.avatar_name as avatar, g.asked_at, g.state, g.answer from library.given g join library.item i on i.id = g.item_id
                         where g.asked_by = %s order by g.asked_at""", (person_id,)).fetchall()
    return {"knowledge_base": made, "asked_for_an_avatar": asked} if made or asked else {}


def forget_person(c: psycopg.Connection, person_id: str) -> int:
    """Deletes the own materials of this person with their files, before the person is deleted. What this person made for the school stays the school's, without the name."""
    gone = c.execute("delete from library.item where owner_id = %s returning school_id, file_hash", (person_id,)).fetchall()
    c.execute("update library.item set by_name = '', made_by = null where made_by = %s", (person_id,))
    for r in gone:
        if r["file_hash"] and not c.execute("select 1 from library.item where file_hash = %s limit 1", (r["file_hash"],)).fetchone():
            (data() / "library" / str(r["school_id"]) / r["file_hash"]).unlink(missing_ok=True)
    return len(gone)
