"""Reads what the admin uploads: PDF, Word, PowerPoint, pictures, plain text and digital books (books.py), page by page and paragraph by paragraph.

A file is never judged by its name: its first bytes say what it is. Limits for size, pages and unpacked size keep a strange file from filling the PC.
The files lie in the data folder of this session (settings.data()/knowledge), named by their hash and sealed (school/vault.py), never in git.
"""
from __future__ import annotations

import hashlib
import io
import re
import time
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from school import vault
from school.settings import data

from . import books

MOST_BYTES = 60 * 1024 * 1024  # one upload
MOST_PAGES = 2000
MOST_UNPACKED = 300 * 1024 * 1024  # Word and PowerPoint are zip files: what they hold, unpacked
MOST_PARTS = 5000
# A file of half a megabyte can hold hours of work (task 14.3, round 3): each of these ends it, and a real book never comes near.
MOST_SLIDE = 20 * 1024 * 1024  # one slide, unpacked
MOST_BLOCKS = 100_000  # paragraphs of a Word file
MOST_INSIDE = 20  # a paragraph inside a paragraph (a text box) inside a paragraph
LONGEST = 600.0  # seconds for one file
PARAGRAPH = 1200  # signs: a longer paragraph is cut at a sentence
TEXT_PAGE = 3000  # plain text has no pages: one page every this many signs, or at a form feed

KINDS = {"pdf": "PDF", "word": "Word", "powerpoint": "PowerPoint", "picture": "picture", "text": "text"}


class Unreadable(ValueError):
    """The file cannot be used. The text says why, in one sentence for the admin."""


def folder() -> Path:
    place = data() / "knowledge" / "files"
    place.mkdir(parents=True, exist_ok=True)
    return place


def keep(content: bytes) -> str:
    """Stores the file under its hash and gives the hash. The same file twice is stored once."""
    name = hashlib.sha256(content).hexdigest()
    path = folder() / name
    if not path.exists():
        vault.write(path, content)  # sealed on the disk
    return name


def kept(file_hash: str) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{64}", file_hash):
        raise Unreadable("This file is not there.")
    try:
        return vault.read(folder() / file_hash)
    except (OSError, vault.Locked):
        raise Unreadable("This file is not there any more.") from None


def kind_of(content: bytes) -> str:
    """What the file is, from its first bytes."""
    if not content:
        raise Unreadable("The file is empty.")
    if len(content) > MOST_BYTES:
        raise Unreadable(f"The file is larger than {MOST_BYTES // 1024 // 1024} MB.")
    head = content[:16]
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            raise Unreadable("The file is damaged.") from None
        if "word/document.xml" in names:
            return "word"
        if "ppt/presentation.xml" in names:
            return "powerpoint"
        if books.is_book(names):
            return "text"  # an EPUB or a Common Cartridge: read like a text, once its words are out of it
        raise Unreadable("This zip file is neither a Word nor a PowerPoint file, nor a digital book (EPUB, Common Cartridge).")
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff") or head[:4] == b"RIFF" and head[8:12] == b"WEBP" or head[:6] in (b"GIF87a", b"GIF89a"):
        return "picture"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise Unreadable("This is an old Word or PowerPoint file (.doc, .ppt). Save it as .docx or .pptx and upload it again.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("This kind of file cannot be read. PDF, Word (.docx), PowerPoint (.pptx), pictures and plain text can.") from None
    if "\x00" in text:
        raise Unreadable("This kind of file cannot be read. PDF, Word (.docx), PowerPoint (.pptx), pictures and plain text can.")
    return "text"


@dataclass
class Page:
    number: int
    paragraphs: list[str] = field(default_factory=list)


def _tidy(text: str) -> str:
    text = text.replace("\u00ad", "").replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\ufffd", " ")  # a sign that the PDF does not name
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # a word broken at the end of a line
    return re.sub(r"\s+", " ", text).strip()


def paragraphs(text: str) -> list[str]:
    """Blocks of text, each at most PARAGRAPH signs, cut between sentences."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        block = _tidy(block)
        while len(block) > PARAGRAPH:
            cut = max(block.rfind(". ", 0, PARAGRAPH), block.rfind("? ", 0, PARAGRAPH), block.rfind("! ", 0, PARAGRAPH))
            cut = cut + 1 if cut > PARAGRAPH // 3 else PARAGRAPH
            out.append(block[:cut].strip())
            block = block[cut:].strip()
        if len(block) >= 2:
            out.append(block)
    return out


def _pdf(content: bytes, progress: Callable[[int, int], None]) -> Iterator[Page]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise Unreadable("The PDF is locked with a password. Upload it without the lock.")
        total = len(reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError, OSError, RecursionError) as e:
        raise Unreadable(f"The PDF is damaged: {type(e).__name__}.") from None
    if total > MOST_PAGES:
        raise Unreadable(f"The PDF has {total} pages; at most {MOST_PAGES} can be read. Split it into parts.")
    for i in range(total):
        try:
            text = reader.pages[i].extract_text() or ""
        except Exception:  # noqa: BLE001 - one bad page must not stop the book
            text = ""
        progress(i + 1, total)
        # a formula that the PDF draws instead of writing leaves a gap between two words: "Let  represent". It is marked, so that nobody takes the rest for whole.
        text = re.sub(r"(?<=\w)[ \t]{2,}(?=\w)", " … ", text)
        yield Page(i + 1, paragraphs(_lines(text)))


def _heading(line: str) -> bool:
    """A short line in Title Case without a full stop: the heading of a part, such as "Determine Whether a Number is a Solution of an Equation"."""
    words = line.split()
    if not 1 < len(words) <= 12 or line.rstrip()[-1:] in ".!?:;,":
        return False
    big = sum(w[:1].isupper() for w in words if len(w) > 3)
    return words[0][:1].isupper() and big >= max(2, len([w for w in words if len(w) > 3]) * 0.6)


def _lines(text: str) -> str:
    """pypdf gives one line per line of the page. A line that ends a sentence before a new one, and a heading, end a paragraph."""
    lines = text.split("\n")
    out = []
    for i, line in enumerate(lines):
        out.append(line)
        after = lines[i + 1].lstrip() if i + 1 < len(lines) else ""
        if after[:1].isupper() or after[:1].isdigit() or "\u0590" <= after[:1] <= "\u06ff":
            if line.rstrip()[-1:] in ".!?:" or _heading(line):
                out.append("")
        if _heading(line) and not after[:1].isupper():
            out.append("")
    return "\n".join(out)


def _zip(content: bytes) -> zipfile.ZipFile:
    z = zipfile.ZipFile(io.BytesIO(content))
    parts = z.infolist()
    if len(parts) > MOST_PARTS or sum(p.file_size for p in parts) > MOST_UNPACKED:
        raise Unreadable("The file holds far more than its size shows. It is not read.")
    return z


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _blocks(content: bytes) -> Iterator[ElementTree.Element]:
    """The paragraphs of a Word file one after the other, each let go when it was read: the whole document never stands in the memory at once."""
    with _zip(content) as z, z.open("word/document.xml") as part:
        above, inside = [], 0
        for what, node in ElementTree.iterparse(part, ("start", "end")):
            if what == "start":
                above.append(node)
                inside += node.tag == f"{W}p"
                if inside > MOST_INSIDE or len(above) > 1000:
                    raise Unreadable("The file is damaged.")
                continue
            above.pop()
            if node.tag == f"{W}p":
                inside -= 1
                if not inside:
                    yield from node.iter(f"{W}p")
                    if above:
                        above[-1].clear()


def _word(content: bytes, progress: Callable[[int, int], None]) -> Iterator[Page]:
    """Word has no fixed pages: a page ends where Word ended it the last time it was saved, or at a page break."""
    page, number = Page(1), 1
    for i, p in enumerate(_blocks(content)):
        parts: list[str] = []
        for node in p.iter():
            if node.tag == f"{W}t" and node.text:
                parts.append(node.text)
            elif node.tag == f"{W}tab":
                parts.append(" ")
            elif node.tag == f"{W}lastRenderedPageBreak" or node.tag == f"{W}br" and node.get(f"{W}type") == "page":
                if page.paragraphs or parts:
                    if parts:
                        page.paragraphs.extend(paragraphs("".join(parts)))
                        parts = []
                    yield page
                    number += 1
                    page = Page(number)
        page.paragraphs.extend(paragraphs("".join(parts)))
        progress(number, number)
        if i >= MOST_BLOCKS:
            raise Unreadable(f"The document has more than {MOST_BLOCKS} paragraphs. Split it into parts.")
        if number > MOST_PAGES:
            raise Unreadable(f"The document has more than {MOST_PAGES} pages. Split it into parts.")
    yield page


def _powerpoint(content: bytes, progress: Callable[[int, int], None]) -> Iterator[Page]:
    """One page for each slide, in the order of the slide numbers."""
    with _zip(content) as z:
        slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
        if len(slides) > MOST_PAGES:
            raise Unreadable(f"The presentation has more than {MOST_PAGES} slides.")
        if any(z.getinfo(name).file_size > MOST_SLIDE for name in slides):
            raise Unreadable("The file holds far more than its size shows. It is not read.")
        for i, name in enumerate(slides):
            root = ElementTree.fromstring(z.read(name))
            texts = ["".join(t.text or "" for t in p.iter(f"{A}t")) for p in root.iter(f"{A}p")]
            progress(i + 1, len(slides))
            yield Page(i + 1, paragraphs("\n\n".join(t for t in texts if t.strip())))


def _text(content: bytes, progress: Callable[[int, int], None]) -> Iterator[Page]:
    if content.startswith(b"PK\x03\x04"):
        with _zip(content) as z:
            text = books.text(z)
    else:
        text = content.decode("utf-8-sig").replace("\r\n", "\n")
    pieces: list[str] = []
    for part in text.split("\f"):
        while len(part) > TEXT_PAGE:
            cut = part.rfind("\n\n", 0, TEXT_PAGE)
            cut = cut if cut > TEXT_PAGE // 3 else TEXT_PAGE
            pieces.append(part[:cut])
            part = part[cut:]
        pieces.append(part)
    pieces = [p for p in pieces if p.strip()]
    if len(pieces) > MOST_PAGES:
        raise Unreadable(f"The text is longer than {MOST_PAGES} pages. Split it into parts.")
    for i, piece in enumerate(pieces):
        progress(i + 1, len(pieces))
        yield Page(i + 1, paragraphs(piece))


def _in_time(pages: Iterator[Page]) -> Iterator[Page]:
    until = time.monotonic() + LONGEST
    for page in pages:
        yield page
        if time.monotonic() > until:
            raise Unreadable("It takes far too long to read this file. Split it into parts.")


def pages(kind: str, content: bytes, progress: Callable[[int, int], None] = lambda done, total: None, words: str = "") -> Iterator[Page]:
    """The pages of a file. A picture has one page: what the admin wrote about it (`words`), until a model on this PC reads pictures."""
    try:
        if kind == "pdf":
            yield from _in_time(_pdf(content, progress))
        elif kind == "word":
            yield from _in_time(_word(content, progress))
        elif kind == "powerpoint":
            yield from _in_time(_powerpoint(content, progress))
        elif kind == "text":
            yield from _text(content, progress)
        elif kind == "picture":
            progress(1, 1)
            yield Page(1, paragraphs(words))
        else:
            raise Unreadable("This kind of file cannot be read.")
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError):
        raise Unreadable("The file is damaged.") from None
