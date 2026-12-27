"""The free book for the practice lessons: OpenStax "Prealgebra" (first edition, 2017), CC BY 4.0. It lies in the private folder, never in git.

    python -m school.modules.lessons.book       loads the PDF from openstax.org, keeps its text page by page, and the list of its sections

Why the first edition and not "Prealgebra 2e": on 27 December 2026 openstax.org and the copyright page of the 2e PDF both say
CC BY-NC-SA 4.0 (no business use, adaptations under the same licence). The first edition says CC BY 4.0 on its copyright page.
Same authors, same chapters. docs/school/status/M21.md, "For the owner".

Pages are the pages of the PDF, counted from 1, as a PDF reader shows them. `printed` is the number printed on the page of the book.
pypdf is needed only here (it is in the package list of module 4); the service reads the text that this program keeps.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

from school.settings import home

BOOK = {
    "id": "openstax-prealgebra",
    "title": "Prealgebra",
    "edition": "first edition, 2017",
    "authors": "Lynn Marecek, MaryAnne Anthony-Smith",
    "publisher": "OpenStax, Rice University",
    "licence": "CC BY 4.0",
    "licence_url": "https://creativecommons.org/licenses/by/4.0/",
    "url": "https://openstax.org/details/books/prealgebra",
    "pdf": "https://assets.openstax.org/oscms-prodcms/media/documents/Prealgebra-OP_oYhyXVE.pdf",
    "sha256": "4a97c167fabcf040daa0c22c321a5a46770b4aea8bd7cd20ec93a764a0c018b0",
    "attribution": "Prealgebra by Lynn Marecek and MaryAnne Anthony-Smith, OpenStax, Rice University, 2017. CC BY 4.0. "
                   "Download for free at https://openstax.org/details/books/prealgebra",
}


# The title of one section of the book in module 4, as this module's practice data gives it there: "Prealgebra (OpenStax, first edition), section 3.2 Add Integers".
SECTION_TITLE = f"{BOOK['title']} (OpenStax, first edition), section"


def folder() -> Path:
    """%LOCALAPPDATA%/UAvatar-school/M21/books/openstax-prealgebra, the same for every session of this PC."""
    return home() / "M21" / "books" / BOOK["id"]


def there() -> bool:
    return (folder() / "pages.json").is_file()


def pages() -> list[str]:
    """The text of every page; index 0 is page 1. Empty when the book is not on this PC."""
    return json.loads((folder() / "pages.json").read_text("utf-8")) if there() else []


def sections() -> list[dict]:
    """[{"number": "3.2", "title": "Add Integers", "first": 209, "last": 223}]"""
    file = folder() / "sections.json"
    return json.loads(file.read_text("utf-8")) if file.is_file() else []


def _load(pdf: Path) -> None:
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(BOOK["pdf"], timeout=600) as answer, open(pdf, "wb") as out:  # noqa: S310 - a fixed https address
        while piece := answer.read(1 << 20):
            out.write(piece)


def main() -> None:
    from pypdf import PdfReader  # only here

    pdf = folder() / "prealgebra.pdf"
    if not pdf.is_file():
        print("The book is loaded from openstax.org, 56 MB ...", flush=True)
        _load(pdf)
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != BOOK["sha256"]:
        sys.exit(f"{pdf} is not the book that was checked (CC BY 4.0 on its copyright page). Delete it and run this again.")
    reader = PdfReader(pdf)
    texts = [re.sub(r"[ \t]+", " ", (p.extract_text() or "").replace("\u00a0", " ")) for p in reader.pages]
    if not any("Creative Commons Attribution 4.0 International License (CC BY 4.0)" in " ".join(t.split()) for t in texts[:6]):
        sys.exit("The copyright page does not say CC BY 4.0. Nothing is kept.")
    found: list[dict] = []

    def walk(items, depth: int = 0) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, depth + 1)
                continue
            title = item.title.replace("\u00a0", " ").replace("*", "").strip()
            number = reader.get_destination_page_number(item)
            m = re.match(r"(\d+)\.(\d+)\.\s*(.+)", title)
            if m and number is not None and depth == 1:
                found.append({"number": f"{m[1]}.{m[2]}", "title": m[3], "first": number + 1})

    walk(reader.outline)
    found.sort(key=lambda s: s["first"])
    for a, b in zip(found, [*found[1:], None]):
        a["last"] = (b["first"] - 1) if b else a["first"]
    (folder() / "pages.json").write_text(json.dumps(texts, ensure_ascii=False), "utf-8")
    (folder() / "sections.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), "utf-8")
    (folder() / "book.json").write_text(json.dumps(BOOK | {"pages": len(texts)}, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(texts)} pages and {len(found)} sections kept in {folder()}")


if __name__ == "__main__":
    main()


def printed(pdf_page: int) -> int:
    """The number printed on a page of the book: its PDF has eight pages before the page printed as 1 (pages 245 of the PDF and 237 of the book)."""
    return pdf_page - 8 if pdf_page > 8 else pdf_page
