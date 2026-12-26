"""Where a lesson comes from: the sets that UAvatar's knowledge admin attached to an avatar, and the text of a chapter (module 4).

    sets(c, avatar_id)                       knowledge.sets of module 4, else the practice set below
    chapter(c, book_id, first, last, avatar)  knowledge.chapter of module 4, else the pages of the practice book

Module 4 is on main: its offers decide. The STAND-IN below (the practice set with the free book of book.py, for Eitan only) is used only on a copy
without module 4, as school.offers.ask does it. This part never attaches or removes a set: only UAvatar's knowledge admin does that.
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


def text_of(passages: list[dict]) -> dict[int, str] | None:
    """The chapter page by page, for the check of the facts; None for the practice book (book.py reads its own pages)."""
    if passages and "pdf_page" in passages[0]:
        return None
    pages: dict[int, str] = {}
    for p in passages:
        pages[p["page"]] = f"{pages.get(p['page'], '')} {p['text']}"
    return pages


def sections(book_id: str) -> list[dict]:
    """The chapters of a book to choose from. Module 4 offers none yet: for its books the page asks for the first and the last page."""
    if book_id != book.BOOK["id"]:
        return []
    return [{"number": s["number"], "title": s["title"], "first": s["first"], "last": s["last"], "first_printed": book.printed(s["first"]),
             "last_printed": book.printed(s["last"])} for s in book.sections()]
