"""Files that explode (task 14.3, round 3): half a megabyte that wants to be hundreds of megabytes, or sixty thousand parts. Every call of every module that takes a file
gets each of them, found by itself in the app; the answer is a refusal or a "later", it comes soon, and the service goes on."""
from __future__ import annotations

import io
import struct
import time
import zipfile
import zlib

import pytest

from school import db
from school.modules.safety import attack

MB = 1024 * 1024
WHO = {"student": "student1@haifa", "teacher": "teacher@haifa", "school_admin": "admin@haifa", "guardian": "parent@haifa", "platform_admin": "platform@uavatar"}
SOON = 20.0  # seconds, on a PC with other programs


def _zip(parts: dict[str, int], first: bytes = b"") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, size in parts.items():
            with z.open(name, "w", force_zip64=True) as f:
                f.write(first)
                for _ in range(size):
                    f.write(b" " * MB)
    return out.getvalue()


def _picture(side: int) -> bytes:
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    c = zlib.compressobj(9)
    data = b"".join(c.compress(bytes(side * 3 + 1)) for _ in range(side)) + c.flush()
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def _paper(size: int) -> bytes:
    c = zlib.compressobj(9)
    stream = b"".join(c.compress(b" " * MB) for _ in range(size)) + c.flush()
    return (b"%PDF-1.7\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 9 9]/Contents 4 0 R>>endobj\n"
            + b"4 0 obj<</Filter/FlateDecode/Length %d>>stream\n" % len(stream) + stream + b"\nendstream endobj\ntrailer<</Root 1 0 R>>")


def _many() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for i in range(60_000):
            z.writestr(f"ppt/slides/slide{i}.xml", "")
    return out.getvalue()


BOMBS = {
    "a table of 300 MB": ("list.xlsx", lambda: _zip({"[Content_Types].xml": 0, "xl/workbook.xml": 0, "xl/worksheets/sheet1.xml": 300}, b"<worksheet>")),
    "a text of 400 MB": ("book.docx", lambda: _zip({"[Content_Types].xml": 0, "word/document.xml": 400}, b"<w:document>")),
    "a page of 400 MB": ("book.pdf", lambda: _paper(400)),
    "a picture of 400 million pixels": ("face.png", lambda: _picture(20_000)),
    "60000 parts": ("book.pptx", _many),
}


@pytest.mark.parametrize("name", BOMBS)
def test_a_file_that_explodes(client, as_, name):
    spec, found = client.get("/openapi.json").json(), attack.calls(client)[0]
    takes = [c for c in found if "multipart/form-data" in c.op.get("requestBody", {}).get("content", {})]
    assert len(takes) >= 8, [c.name for c in takes]
    (file, make), content, wrong = BOMBS[name], None, []
    content, own = make(), attack.other_school("haifa")
    with attack.alone():
        for call in takes:
            who = next(WHO[r] for r in WHO if call.roles is None or r in call.roles)
            r = attack.Builder(spec, own, "pool", "plain").request(call)
            began = time.monotonic()
            answer = client.request(call.method, r["path"], params=r["params"], data=r["data"], files={k: (file, content, "application/octet-stream") for k in r["files"]}, headers=as_(who))
            took = time.monotonic() - began
            if answer.status_code >= 500 or took > SOON:
                wrong.append(f"{call.name}: {answer.status_code} after {took:.1f} s {answer.text[:100]}")
    assert not wrong, "\n".join(wrong)
    end = time.monotonic() + 60  # what is read behind the page ends too
    while time.monotonic() < end:
        with db.pool().connection() as c:
            reading = c.execute("select (select count(*) from knowledge.book where state = 'reading') + (select count(*) from library.item where reading = 'reading') + (select count(*) from library.ours where reading = 'reading') as n").fetchone()["n"]
        if not reading:
            break
        time.sleep(0.5)
    assert not reading and client.get("/health").status_code == 200
