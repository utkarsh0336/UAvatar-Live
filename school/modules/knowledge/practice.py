"""Practice data of module 4: once in a new practice database, never on a server.

A short practice chapter that UAvatar wrote itself (practice_chapter/solving-equations.txt, in git) is read, checked, approved, put into the set
"Maths class 8 (practice)" and attached to Eitan. If the OpenStax section lies in the private folder of this PC, it joins the same set."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

from school.people import by_email
from school.settings import practice

from . import api, store

HERE = Path(__file__).parent / "practice_chapter"
OPENSTAX = Path(os.environ.get("LOCALAPPDATA", "")) / "UAvatar-school" / "M04" / "practice" / "prealgebra-2e-2.3-solving-equations.pdf"
SET = "Maths class 8 (practice)"


def _book(me, content: bytes, kind: str, title: str, name: str, first_page: int, licence: str, allowed_by: str) -> UUID:
    with store.admin(me) as c:
        made = api._new_book(c, me, content, kind, title, "maths", 8, "en", name, "", first_page=first_page)
    store._read(made["id"], made["kind"], made["file_hash"], made["language"], "", first_page)
    id = UUID(made["id"])
    api.check(id, me=me)
    api.approve(id, api.Approval(licence=licence, allowed_by=allowed_by, sure=True), me=me)
    return id


def build() -> list[str]:
    """Once: a database that has a book already, or a server, gets nothing. Returns the titles that were put in."""
    me = by_email("platform@uavatar.example")
    if not practice() or me is None:
        return []
    with store.admin(me) as c:
        if c.execute("select 1 as there from knowledge.book limit 1").fetchone():
            return []
    books = [(_book(me, (HERE / "solving-equations.txt").read_bytes(), "text", "Solving equations (practice chapter by UAvatar)", "solving-equations.txt", 1,
                    "Written by UAvatar for practice", "UAvatar"), "Solving equations (practice chapter by UAvatar)")]
    if OPENSTAX.is_file():
        books.append((_book(me, OPENSTAX.read_bytes(), "pdf", "Prealgebra 2e, 2.3 Solving Equations", OPENSTAX.name, 126,
                            "CC BY-NC-SA 4.0 (OpenStax, Prealgebra 2e)", "OpenStax, Rice University, by its licence"), "Prealgebra 2e, 2.3 Solving Equations"))
    made = api.new_set(api.NewSet(name=SET, subject="maths", grade=8, language="en"), me=me)
    for id, _ in books:
        api.add_book(UUID(str(made["id"])), api.BookId(book_id=id), me=me)
    api.attach("eitan", api.SetId(set_id=UUID(str(made["id"]))), me=me)
    return [title for _, title in books]
