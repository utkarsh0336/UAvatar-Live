"""Practice data of module 21: once in a practice database, never on a server, never in the tests.

The ten Class 8 lessons (sample/class8.py) come from ten sections of the free book of book.py. Here those sections go into Eitan's practice set
"Maths class 8 (practice)" of module 4 the way UAvatar's knowledge admin would put them there: through module 4's own calls, as its admin
(the stand-in platform@uavatar exists only in practice), each section a book of its own with its printed page numbers and its licence. Module 4
offers no call for another module to do this (docs/school/status/M21.md, "Waits for"); nothing of module 4 is imported or changed.
Without the book on this PC (python -m school.modules.lessons.book) nothing happens, and the ten lessons cannot be approved or taught.
"""
from __future__ import annotations

import io
import time
from functools import cache

from school.settings import practice

from . import book

SET = "Maths class 8 (practice)"  # the practice set of module 4, attached to Eitan by its own practice data
ADMIN = {"X-Stand-In": "platform@uavatar"}
LICENCE = f"{book.BOOK['licence']} ({book.BOOK['publisher']}, {book.BOOK['title']}, {book.BOOK['edition']})"


@cache
def _reader():
    from pypdf import PdfReader  # noqa: PLC0415 - only for the practice data

    return PdfReader(book.folder() / "prealgebra.pdf")


def _part(first: int, last: int) -> bytes:
    """Pages first to last of the book (PDF pages) as a PDF of their own, made with pypdf on this PC."""
    from pypdf import PdfWriter  # noqa: PLC0415 - only for the practice data

    reader, writer = _reader(), PdfWriter()
    for n in range(first, last + 1):
        writer.add_page(reader.pages[n - 1])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build() -> list[str]:
    """Returns the titles of the sections that were put in; [] when there was nothing to do."""
    if not practice() or not book.there() or not (book.folder() / "prealgebra.pdf").is_file():
        return []
    from fastapi.testclient import TestClient  # noqa: PLC0415 - the calls of module 4, inside this process

    from school.app import application  # noqa: PLC0415

    from .sample import class8  # noqa: PLC0415

    admin = TestClient(application(), headers=ADMIN)
    found = admin.get("/knowledge/admin/sets")
    target = next((s for s in found.json() if s["name"] == SET), None) if found.status_code == 200 else None
    if not target:
        return []
    have = {b["title"] for b in admin.get("/knowledge/admin/books").json()}
    sections = {s["number"]: s for s in book.sections()}
    done = []
    for number in dict.fromkeys(p["section"] for p in class8.plans()):
        s = sections.get(number)
        title = f"{book.SECTION_TITLE} {number} {s['title']}" if s else ""
        if not s or title in have:
            continue
        made = admin.post("/knowledge/admin/books", content=_part(s["first"], s["last"]),
                          params={"title": title, "subject": "maths", "grade": 8, "language": "en", "name": f"prealgebra-{number}.pdf", "first_page": book.printed(s["first"])})
        if made.status_code != 201:
            print(f"Module 21: section {number} was not taken by module 4: {made.status_code} {made.text[:200]}", flush=True)
            continue
        id = made.json()["id"]
        for _ in range(600):
            if admin.get(f"/knowledge/admin/books/{id}").json()["state"] != "reading":
                break
            time.sleep(0.1)
        admin.post(f"/knowledge/admin/books/{id}/check")
        approved = admin.post(f"/knowledge/admin/books/{id}/approve", json={"licence": LICENCE, "allowed_by": "OpenStax, Rice University, by its licence", "sure": True})
        if approved.status_code == 200 and admin.post(f"/knowledge/admin/sets/{target['id']}/books", json={"book_id": id}).status_code == 200:
            done.append(title)
    return done
