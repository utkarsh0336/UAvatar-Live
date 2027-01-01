"""The approved pictures that an avatar may show in a lesson (knowledge.pictures, for module 21)."""
from __future__ import annotations

from school import db
from school.modules.knowledge import offers

from . import files
from .test_knowledge import a_set, attach, empty, upload, _approve  # noqa: F401 - `empty` is a fixture that runs by itself


def test_only_approved_pictures_of_the_sets_of_the_avatar(client, as_, haifa):
    def seen() -> list[dict]:
        with db.school(haifa) as c:
            return [p for p in offers.pictures(c, c.execute("select id from core.avatar where trainer_id = 'eitan'").fetchone()["id"]) if p["title"] == "A leaf of the test"]

    leaf = upload(client, files.PNG, title="A leaf of the test", words="A green leaf with its veins.")
    assert seen() == []
    _approve(client, leaf)
    assert seen() == [], "approved, but no set of the avatar has it"
    attach(client, a_set(client, leaf, name="Pictures of the test"))
    assert seen() == [{"id": str(leaf["id"]), "title": "A leaf of the test", "words": "A green leaf with its veins."}]
    client.post(f"/knowledge/admin/books/{leaf['id']}/withdraw", headers={"X-Stand-In": "platform@uavatar"})
    assert seen() == []
