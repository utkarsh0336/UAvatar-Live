"""Digital books and course packages (point 270): EPUB, and IMS Common Cartridge, the package in which Moodle, Canvas and publishers give a course away.

Both are zip files full of web pages. Only their words are taken, in the order of the book, and then read like a plain text (read.py); the questions about the licence are those of a PDF.
- Nothing is unpacked onto the disk, so no path inside can lead anywhere. A part is opened only if the list of contents names it and it lies in the package itself.
- Nothing inside ever runs and nothing is fetched: a page goes through a reader that knows words and paragraphs only. Scripts, forms, frames and styles are left out.
- How many parts, how large each is when unpacked, and how long the text gets, all have an end. A list of contents that brings its own definitions (the way of the "billion laughs") is refused.
- A book with a lock (DRM) or a password is refused: who may open it is for its publisher to say.
"""
from __future__ import annotations

import posixpath
import re
import zipfile
from collections.abc import Callable
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

MOST_PART = 20 * 1024 * 1024  # one page, unpacked
MOST_LIST = 3 * 1024 * 1024  # one list of contents, unpacked: as a tree in the memory it is many times as large
MOST_TEXT = 12_000_000  # signs of a whole book: about 4000 pages
MOST_CHAPTERS = 3000
PAGES = {"application/xhtml+xml", "text/html", "application/x-dtbook+xml"}
FONTS = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}  # fonts that are only mixed up, not a lock


def _no(why: str) -> Exception:
    from .read import Unreadable

    return Unreadable(why)


def is_book(names: set[str]) -> bool:
    """An EPUB or a package with a list of contents. What exactly it is, and whether it can be read, `text` says."""
    return "META-INF/container.xml" in names or "imsmanifest.xml" in names


def _part(z: zipfile.ZipFile, name: str, most: int = MOST_PART) -> bytes:
    info = z.getinfo(name)
    if info.flag_bits & 1:
        raise _no("This file has a password. It cannot be read.")
    with z.open(info) as f:
        content = f.read(most + 1)
    if len(content) > most:
        raise _no("One part of this file is far too large. It is not read.")
    return content


def _xml(content: bytes) -> ElementTree.Element:
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", content.replace(b"\x00", b""), re.I):
        # A list of contents needs no definitions of its own; an old EPUB may name the one of the standard, without a word of its own in it
        if re.search(rb"<!\s*ENTITY|<!\s*DOCTYPE[^>]*\[", content.replace(b"\x00", b""), re.I):
            raise _no("The list of contents of this file is not as it should be. It is not read.")
    return ElementTree.fromstring(content)


def _name(tag: object) -> str:
    """Without the namespace: the versions of both standards differ only in that."""
    return tag.rpartition("}")[2] if isinstance(tag, str) else ""


def _all(root: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [e for e in root.iter() if _name(e.tag) == name]


def _inside(z: zipfile.ZipFile, base: str, href: str | None) -> str | None:
    """The part that an entry of the list means, or None: another website, outside the package, or not there."""
    parts = urlsplit(href or "")
    if not parts.path or parts.scheme or parts.netloc:
        return None
    path = posixpath.normpath(posixpath.join(base, unquote(parts.path)))
    return path if not path.startswith(("/", "..")) and "\\" not in path and path in z.NameToInfo else None


class _Words(HTMLParser):
    """The words of a web page. Unlike a browser it does nothing else with it."""
    APART = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "blockquote", "figcaption", "dt", "dd", "pre", "table", "ul", "ol", "aside", "header", "footer", "caption", "hr"}
    SILENT = {"script", "style", "head", "template", "noscript", "iframe", "object", "svg", "form", "select", "textarea", "button", "audio", "video", "canvas"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.silent: list[str] = []
        self.size = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.silent:
            if tag == self.silent[-1]:
                self.silent.append(tag)
            return
        if tag == "math":  # a formula in words, when the book gives them; the parts of a formula in a row mean nothing
            if said := dict(attrs).get("alttext"):
                self._add(f" {said} ")
                self.silent.append(tag)
        elif tag in self.SILENT:
            self.silent.append(tag)
        elif tag in self.APART:
            self._add("\n\n")
        elif tag == "br":
            self._add("\n")
        elif tag in ("td", "th"):
            self._add(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SILENT or tag == "math":  # <script src="..."/> of an XHTML page has no end that would come later
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if self.silent:
            if tag == self.silent[-1]:
                self.silent.pop()
        elif tag in self.APART:
            self._add("\n\n")

    def handle_data(self, data: str) -> None:
        if not self.silent:
            self._add(re.sub(r"\s+", " ", data))

    def _add(self, text: str) -> None:
        self.size += len(text)
        if self.size > MOST_TEXT:
            raise _no("This book is far too long. Split it into parts.")
        self.out.append(text)


def words(content: bytes) -> str:
    """The text of a web page, one empty line between its paragraphs."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        page = content.decode("utf-16", "replace")
    else:
        said = re.search(rb"(?:charset|encoding)\s*=\s*[\"']?\s*([A-Za-z0-9_-]{2,20})", content[:1024])
        try:
            page = content.decode(said[1].decode() if said else "utf-8-sig", "replace")
        except LookupError:
            page = content.decode("utf-8", "replace")
    reader = _Words()
    reader.feed(page.removeprefix("\ufeff"))
    reader.close()
    text = "".join(reader.out).replace("\f", " ").replace("\x00", "")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]*\n[ \t]*", "\n", re.sub(r"[ \t]{2,}", " ", text))).strip()


def _epub(z: zipfile.ZipFile) -> list[Callable[[], str]]:
    if "META-INF/rights.xml" in z.NameToInfo:
        raise _no("This book has a lock (DRM). It can only be read with the program of its shop. Ask the publisher for a copy without it.")
    if "META-INF/encryption.xml" in z.NameToInfo:
        ways = {e.get("Algorithm") for e in _all(_xml(_part(z, "META-INF/encryption.xml", MOST_LIST)), "EncryptionMethod")}
        if not ways <= FONTS:
            raise _no("This book has a lock (DRM). It can only be read with the program of its shop. Ask the publisher for a copy without it.")
    root = next(iter(_all(_xml(_part(z, "META-INF/container.xml", MOST_LIST)), "rootfile")), None)
    place = _inside(z, "", root.get("full-path")) if root is not None else None
    if not place:
        raise _no("This EPUB has no list of contents. It is damaged.")
    opf, base = _xml(_part(z, place, MOST_LIST)), posixpath.dirname(place)
    parts = {e.get("id"): e for e in _all(opf, "item")}
    found = []
    for ref in _all(opf, "itemref"):
        item = parts.get(ref.get("idref"))
        path = _inside(z, base, item.get("href")) if item is not None and (item.get("media-type") or "") in PAGES and "nav" not in (item.get("properties") or "").split() else None
        if path:
            found.append(lambda path=path: words(_part(z, path)))
    return found


def _cartridge(z: zipfile.ZipFile) -> list[Callable[[], str]]:
    root = _xml(_part(z, "imsmanifest.xml", MOST_LIST))
    schema = " ".join((e.text or "") for e in _all(root, "schema")).lower()
    if "common cartridge" not in schema:
        raise _no("This is a package with a program inside (SCORM), not a book. Only EPUB and Common Cartridge can be read." if "scorm" in schema else
                  "This package is not an IMS Common Cartridge. It cannot be read.")
    things = {e.get("identifier"): e for e in _all(root, "resource")}
    found: list[Callable[[], str]] = []
    used: set[str] = set()

    def one(title: str, thing: ElementTree.Element | None) -> None:
        kind = (thing.get("type") or "").lower() if thing is not None else ""
        files = [] if thing is None else [thing.get("href"), *(f.get("href") for f in thing if _name(f.tag) == "file")]
        path = next((p for p in (_inside(z, "", h) for h in files if h) if p), None)
        if path in used:
            path = None
        elif path:
            used.add(path)
        if not path or not (kind == "webcontent" or kind.startswith("associatedcontent") or kind.startswith("imsdt_")):  # a test, a link to the web or a tool of somebody else has no text of a book
            if title:
                found.append(lambda: title)
            return
        found.append(lambda: f"{title}\n\n{_content(z, path, kind)}".strip())

    def go(item: ElementTree.Element, deep: int) -> None:
        title = re.sub(r"\s+", " ", next((c.text or "" for c in item if _name(c.tag) == "title"), "")).strip()[:300]
        ref = item.get("identifierref")
        if title or ref:
            one(title, things.get(ref))
        for c in item:
            if _name(c.tag) == "item" and deep < 30:
                go(c, deep + 1)

    for o in _all(root, "organization"):
        for c in o:
            if _name(c.tag) == "item":
                go(c, 0)
    return found


def _content(z: zipfile.ZipFile, path: str, kind: str) -> str:
    """One thing of a course: a web page, the text of a discussion, or a file of a kind that is read anyway. Another package inside is not opened."""
    from . import read

    name = path.lower()
    if kind.startswith("imsdt_"):
        return "\n\n".join(words((e.text or "").encode()) for e in _all(_xml(_part(z, path, MOST_LIST)), "text"))
    if name.endswith((".html", ".htm", ".xhtml")):
        return words(_part(z, path))
    if name.endswith((".pdf", ".docx", ".pptx", ".txt")):
        content = _part(z, path)
        try:
            is_kind = read.kind_of(content)
            if is_kind in ("pdf", "word", "powerpoint") or is_kind == "text" and name.endswith(".txt") and not content.startswith(b"PK"):
                return "\f".join("\n\n".join(p.paragraphs) for p in read.pages(is_kind, content))
        except read.Unreadable:
            return ""
    return ""


def text(z: zipfile.ZipFile) -> str:
    """The whole book as one text, a form feed between its chapters."""
    parts = (_epub if "META-INF/container.xml" in z.NameToInfo else _cartridge)(z)
    if len(parts) > MOST_CHAPTERS:
        raise _no(f"This book has more than {MOST_CHAPTERS} chapters. It is not read.")
    found, size = [], 0
    for part in parts:
        try:
            said = part()
        except (RuntimeError, NotImplementedError, OSError):  # a way of packing that this PC does not know, or a damaged part
            raise _no("The file is damaged.") from None
        size += len(said)
        if size > MOST_TEXT:
            raise _no("This book is far too long. Split it into parts.")
        if said:
            found.append(said)
    if not found:
        raise _no("There is no text in this file that could be read.")
    return "\f".join(found)
