"""EPUB and Common Cartridge (point 270): the words come in their order, and a package made to do harm does none."""
from __future__ import annotations

import io
import time
import zipfile

import pytest

from school.modules.knowledge import books, read

CONTAINER = '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'


def packed(parts: dict[str, str | bytes], first: str = "") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if first:
            z.writestr(zipfile.ZipInfo("mimetype"), first)
        for name, content in parts.items():
            z.writestr(name, content)
    return out.getvalue()


def epub(chapters: dict[str, str], more: dict[str, str | bytes] | None = None, order: list[str] | None = None, opf: str = "") -> bytes:
    items = "".join(f'<item id="i{n}" href="{h}" media-type="application/xhtml+xml"/>' for n, h in enumerate(chapters))
    names = list(chapters)
    refs = "".join(f'<itemref idref="i{names.index(h)}"/>' for h in order or names)
    opf = opf or f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest>{items}<item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/></manifest><spine>{refs}<itemref idref="nav"/></spine></package>'
    return packed({"META-INF/container.xml": CONTAINER, "OEBPS/book.opf": opf, "OEBPS/nav.xhtml": "<p>Contents</p>", **{f"OEBPS/{h}".replace("%20", " "): c for h, c in chapters.items()}, **(more or {})}, "application/epub+zip")


def cartridge(items: str, things: str, parts: dict[str, str | bytes], schema: str = "IMS Common Cartridge") -> bytes:
    return packed({"imsmanifest.xml": f"""<?xml version="1.0"?><manifest identifier="m" xmlns="http://www.imsglobal.org/xsd/imsccv1p3/imscp_v1p1"><metadata><schema>{schema}</schema><schemaversion>1.3.0</schemaversion></metadata>
      <organizations><organization identifier="o" structure="rooted-hierarchy"><item identifier="root">{items}</item></organization></organizations><resources>{things}</resources></manifest>""", **parts})


def seen(content: bytes) -> list[str]:
    assert read.kind_of(content) == "text"
    return [p for page in read.pages("text", content) for p in page.paragraphs]


def test_an_epub_in_the_order_of_the_book():
    page = lambda title, text: f'<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd"><html><head><title>no</title><style>p{{}}</style><script src="x.js"/></head><body><h1>{title}</h1><p>{text}</p></body></html>'
    book = epub({"b.xhtml": page("Second", "After the first&nbsp;one."), "a%20one.xhtml": page("Ein erstes", "שלום עולם, &amp; مرحبا.")}, order=["a%20one.xhtml", "b.xhtml"])
    assert seen(book) == ["Ein erstes", "שלום עולם, & مرحبا.", "Second", "After the first one."]
    assert [p.number for p in read.pages("text", book)] == [1, 2]  # a chapter begins a new page


def test_a_formula_and_what_is_left_out():
    text = books.words(b'<p>So <math alttext="x squared"><mi>x</mi><mn>2</mn></math> it is.</p><script>alert("1")</script><iframe src="https://evil.example">in</iframe><form><button>Send</button></form><p>A<br/>B</p><table><tr><td>1</td><td>2</td></tr></table>')
    assert "So x squared it is." in text and "alert" not in text and "Send" not in text and "evil" not in text and "1 2" in text
    assert books.words("<p>é</p>".encode("latin-1").replace(b"<p>", b'<meta charset="iso-8859-1"><p>')) == "é"


def test_a_cartridge_in_the_order_of_the_course():
    pdf_like = "A plain text of the course."
    course = cartridge('<item identifier="1"><title>Unit 1</title><item identifier="2" identifierref="r1"><title>Fractions</title></item><item identifier="3" identifierref="r2"><title>What do you think?</title></item></item>'
                       '<item identifier="4" identifierref="r3"><title>Test 1</title></item><item identifier="5" identifierref="r4"><title>Notes</title></item><item identifier="6" identifierref="r5"><title>Far</title></item>',
                       '<resource identifier="r1" type="webcontent" href="web/a.html"><file href="web/a.html"/></resource><resource identifier="r2" type="imsdt_xmlv1p3"><file href="d.xml"/></resource>'
                       '<resource identifier="r3" type="imsqti_xmlv1p2/imscc_xmlv1p3/assessment"><file href="q.xml"/></resource><resource identifier="r4" type="webcontent" href="n.txt"/><resource identifier="r5" type="webcontent" href="https://evil.example/x.html"/>',
                       {"web/a.html": "<h2>Half</h2><p>One of two equal parts.</p>", "d.xml": '<topic xmlns="http://www.imsglobal.org/xsd/imsccv1p3/imsdt_v1p3"><title>t</title><text texttype="text/html">&lt;p&gt;Is a half more than a third?&lt;/p&gt;</text></topic>',
                        "q.xml": "<questestinterop>secret answer</questestinterop>", "n.txt": pdf_like})
    assert seen(course) == ["Unit 1", "Fractions", "Half", "One of two equal parts.", "What do you think?", "Is a half more than a third?", "Test 1", "Notes", pdf_like, "Far"]


@pytest.mark.parametrize("name", ["../../secret.xhtml", "/etc/passwd", "..%2F..%2Fsecret.xhtml", "https://evil.example/x.xhtml", "//evil.example/x.xhtml", "file:///C:/x.xhtml", "..\\x.xhtml", "missing.xhtml"])
def test_a_path_that_leads_outside_is_not_followed(name):
    opf = f'<package><manifest><item id="a" href="{name}" media-type="application/xhtml+xml"/><item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>'
    assert seen(epub({"b.xhtml": "<p>Only this.</p>"}, {"../../secret.xhtml": "<p>Not this.</p>", "/etc/passwd": "<p>Not this.</p>"}, opf=opf)) == ["Only this."]


def refused(content: bytes) -> str:
    with pytest.raises(read.Unreadable) as no:
        list(read.pages(read.kind_of(content), content))
    return str(no.value)


def test_nothing_is_written_to_the_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(zipfile.ZipFile, "extract", None)
    monkeypatch.setattr(zipfile.ZipFile, "extractall", None)
    seen(epub({"a.xhtml": "<p>Words.</p>"}, {"../../../evil.exe": b"MZ", "OEBPS/run.js": "x"}))
    assert list(tmp_path.iterdir()) == []


def test_definitions_of_its_own():
    laughs = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "ha"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]><package><manifest>&b;</manifest></package>'
    assert "not as it should be" in refused(epub({"a.xhtml": "<p>x</p>"}, opf=laughs))
    assert "not as it should be" in refused(epub({"a.xhtml": "<p>x</p>"}, opf='<?xml version="1.0"?><!DOCTYPE x SYSTEM "file:///C:/Windows/win.ini" [ ]><package/>'))
    # in a page such definitions mean nothing: they stay as they are written
    assert "haha" not in " ".join(seen(epub({"a.xhtml": '<!DOCTYPE html [<!ENTITY a "haha">]><html><body><p>It says &a; here.</p></body></html>'})))


def test_far_too_much(monkeypatch):
    began = time.monotonic()
    assert "too large" in refused(epub({"a.xhtml": "<p>" + "a" * (books.MOST_PART + 10)}))
    assert "far more than its size" in refused(epub({"a.xhtml": "<p>x</p>"}, {f"z{n}": b"" for n in range(read.MOST_PARTS + 1)}))
    monkeypatch.setattr(read, "MOST_UNPACKED", 1_000_000)
    assert "far more than its size" in refused(epub({"a.xhtml": "<p>x</p>"}, {"zeros": b"\0" * 2_000_000}))
    monkeypatch.undo()
    monkeypatch.setattr(books, "MOST_TEXT", 10_000)
    assert "too long" in refused(epub({f"{n}.xhtml": f"<p>{'word ' * 500}</p>" for n in range(6)}))
    monkeypatch.undo()
    monkeypatch.setattr(books, "MOST_CHAPTERS", 3)
    assert "chapters" in refused(epub({f"{n}.xhtml": "<p>x y</p>" for n in range(5)}))
    assert time.monotonic() - began < 30


def test_a_lock_and_a_password():
    lock = '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><EncryptedData xmlns="http://www.w3.org/2001/04/xmlenc#"><EncryptionMethod Algorithm="{}"/></EncryptedData></encryption>'
    assert "lock" in refused(epub({"a.xhtml": "<p>x</p>"}, {"META-INF/encryption.xml": lock.format("http://www.w3.org/2001/04/xmlenc#aes128-cbc")}))
    assert "lock" in refused(epub({"a.xhtml": "<p>x</p>"}, {"META-INF/rights.xml": "<rights/>"}))
    assert seen(epub({"a.xhtml": "<p>Words.</p>"}, {"META-INF/encryption.xml": lock.format("http://www.idpf.org/2008/embedding")})) == ["Words."]
    secret = bytearray(epub({"a.xhtml": "<p>x</p>"}))
    at = secret.rfind(b"PK\x01\x02", 0, secret.rfind(b"OEBPS/a.xhtml"))
    secret[at + 8] |= 1
    assert "password" in refused(bytes(secret))


def test_other_packages():
    assert "SCORM" in refused(cartridge("", "", {}, schema="ADL SCORM"))
    assert "not an IMS Common Cartridge" in refused(cartridge("", "", {}, schema="Other"))
    assert "no text" in refused(cartridge("", "", {}))
    assert "neither" in str(pytest.raises(read.Unreadable, read.kind_of, packed({"a.txt": "x"})).value)
    inner = epub({"a.xhtml": "<p>Inner.</p>"})
    assert seen(cartridge('<item identifier="1" identifierref="r"><title>Box</title></item>', '<resource identifier="r" type="webcontent" href="in.docx"/>', {"in.docx": inner})) == ["Box"]  # a package in a package stays closed
    assert "damaged" in refused(epub({"a.xhtml": "<p>x</p>"}, opf="<package><manifest>"))


def test_as_a_book_of_the_library(client, as_):
    """The same call and the same questions as for a PDF."""
    made = client.post("/library/files", headers=as_("admin@haifa"), files={"file": ("course.epub", epub({"a.xhtml": "<h1>Fractions</h1><p>A half is one of two equal parts.</p>"}), "application/epub+zip")})
    assert made.status_code == 201, made.text
    assert made.json()["format"] == "text" and made.json()["reading"] == "read" and "one of two equal parts" in made.text
    no = client.post("/library/files", headers=as_("admin@haifa"), files={"file": ("x.zip", packed({"run.exe": b"MZ"}), "application/zip")})
    assert no.status_code == 422 and no.json()["code"] == "unreadable"
