"""The connection of the knowledge admin, and the reading of a book in the background.

Every call of the page "Knowledge admin" first passes `rights.knowledge_admin()`. Only then the service takes the database role school_knowledge, the
only one that may write the tables of this module: the wall stands in the service and in the database.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from school import db
from school.people import Person

from . import find, read


@contextmanager
def admin(me: Person | None = None) -> Iterator[psycopg.Connection]:
    """Only after rights.knowledge_admin(), or for the reading of a book that the admin uploaded."""
    with db.platform() as c:
        c.execute("select set_config('role', 'school_knowledge', true), set_config('app.person', %s, true)", (me.id if me else "",))
        yield c


def start_reading(book_id: str, kind: str, file_hash: str, language: str, words: str = "", first_page: int = 1) -> threading.Thread:
    """Reads the pages in the background; the page shows how far it is (pages_read of pages)."""
    job = threading.Thread(target=_read, args=(book_id, kind, file_hash, language, words, first_page), name=f"knowledge-read-{book_id}", daemon=True)
    job.start()
    return job


def _read(book_id: str, kind: str, file_hash: str, language: str, words: str, first_page: int = 1) -> None:
    """Each passage gets the number printed on its page: the page of the file plus first_page minus one."""
    empty: list[int] = []
    total = 0

    def progress(done: int, of: int) -> None:
        nonlocal total
        total = of

    try:
        content = read.kept(file_hash)
        n = 0
        for page in read.pages(kind, content, progress, words):
            n = page.number
            with admin() as c:
                for i, text in enumerate(page.paragraphs, 1):
                    c.execute("insert into knowledge.passage (book_id, page, paragraph, text, cfg) values (%s, %s, %s, %s, %s::regconfig) on conflict do nothing",
                              (book_id, page.number + first_page - 1, i, text, find.config(language)))
                c.execute("update knowledge.book set pages_read = %s, pages = greatest(%s, %s) where id = %s", (page.number, total, page.number, book_id))
            if not page.paragraphs:
                empty.append(page.number)
        problems = []
        if empty:
            shown = ", ".join(str(e + first_page - 1) for e in empty[:12]) + (" …" if len(empty) > 12 else "")
            problems.append(f"{len(empty)} of {n} pages have no text that can be read (perhaps scanned pages or only pictures): {shown}.")
        with admin() as c:
            has = c.execute("select count(*) as n from knowledge.passage where book_id = %s", (book_id,)).fetchone()["n"]
            state = "read" if has else "unreadable"
            if not has:
                problems.append("No text could be read from this file." + (" Write a few sentences about the picture." if kind == "picture" else ""))
            c.execute("update knowledge.book set state = %s, pages = %s, pages_read = %s, problems = %s where id = %s and state = 'reading'", (state, n, n, problems, book_id))
    except read.Unreadable as e:
        with admin() as c:
            c.execute("update knowledge.book set state = 'unreadable', problems = %s where id = %s", ([str(e)], book_id))
    except Exception:  # noqa: BLE001 - the admin has to see it on the page, not only in a log
        logging.getLogger("school").exception("reading a book failed")
        with admin() as c:
            c.execute("update knowledge.book set state = 'unreadable', problems = %s where id = %s", (["The file could not be read. Try it once more, or save it again in another program."], book_id))
