"""Where a lesson comes from: the sets that UAvatar's knowledge admin attached to an avatar, and the text of a chapter (module 4).

    sets(c, avatar_id)                       knowledge.sets of module 4, else the practice set below
    chapter(c, book_id, first, last, avatar)  knowledge.chapter of module 4, else the pages of the practice book

STAND-IN, labelled as practice: until module 4 has its offers on main, the avatar Eitan of each practice school has one practice set attached,
"Class 8 Maths", with the free book of book.py. It has the same form as the offer of module 4 (docs/school/CONTRACTS.md). This part never
attaches or removes a set: only UAvatar's knowledge admin does that (rights.may_manage_knowledge).
"""
from __future__ import annotations

import psycopg

from school.offers import ask

from . import book

PRACTICE_SET = "practice-class8-maths"


def practice_sets(c: psycopg.Connection, avatar_id: str) -> list[dict]:
    """The stand-in: the practice set, only for the avatar Eitan."""
    row = c.execute("select trainer_id from core.avatar where id = %s", (str(avatar_id),)).fetchone()
    if not row or row["trainer_id"] != "eitan":
        return []
    return [{"id": PRACTICE_SET, "name": "Class 8 Maths (practice set)", "subject": "maths", "grade": 8, "language": "en", "version": "1", "practice": True,
             "books": [{"id": book.BOOK["id"], "title": f"{book.BOOK['title']} (OpenStax, {book.BOOK['edition']}, {book.BOOK['licence']})", "pages": len(book.pages()) or 1146}]}]


def sets(c: psycopg.Connection, avatar_id: str) -> list[dict]:
    return ask("knowledge.sets", c, str(avatar_id), stand_in=practice_sets(c, avatar_id))


def practice_chapter(book_id: str, first: int | None, last: int | None) -> list[dict]:
    if book_id != book.BOOK["id"]:
        return []
    pages = book.pages()
    first, last = first or 1, min(last or first or 1, len(pages))
    return [{"text": pages[n - 1], "book": book.BOOK["title"], "page": book.printed(n), "pdf_page": n, "paragraph": 1} for n in range(first, last + 1)]


def chapter(c: psycopg.Connection, book_id: str, first: int | None, last: int | None, avatar_id: str) -> list[dict]:
    return ask("knowledge.chapter", c, book_id, first, last, str(avatar_id), stand_in=practice_chapter(book_id, first, last))


def sections(book_id: str) -> list[dict]:
    """The chapters of a book to choose from. Module 4 offers none yet: for its books the page asks for the first and the last page."""
    if book_id != book.BOOK["id"]:
        return []
    return [{"number": s["number"], "title": s["title"], "first": s["first"], "last": s["last"], "first_printed": book.printed(s["first"]),
             "last_printed": book.printed(s["last"])} for s in book.sections()]
