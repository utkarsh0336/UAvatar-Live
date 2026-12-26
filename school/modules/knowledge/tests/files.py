"""Small files for the tests, made here: a PDF, a Word file and a PowerPoint file with invented text. No book goes into git."""
from __future__ import annotations

import io
import zipfile

PAGES = [
    "Chapter 2: Equations. An equation is a statement that two expressions are equal.\n\n"
    "A variable is a letter, such as x, that stands for a number that we do not know yet.",
    "To solve an equation, we do the same thing to both sides.\n\n"
    "If three x plus five equals twenty, we take away five from both sides. Then three x equals fifteen, so x equals five.",
    "A ratio compares two numbers by division.\n\nThe ratio of two to four is the same as the ratio of one to two.",
]


def pdf(pages: list[str] = PAGES) -> bytes:
    """A real PDF with one text line per line of each page, in Helvetica."""
    objects: list[bytes] = []
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    font = 3 + 2 * len(pages)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for i, text in enumerate(pages):
        lines = [line for line in text.replace("\n\n", "\n \n").split("\n")]
        words = []
        for line in lines:
            while len(line) > 80:  # a line of a page is short
                cut = line.rfind(" ", 0, 80)
                words.append(line[:cut])
                line = line[cut + 1:]
            words.append(line)
        body = "BT /F1 11 Tf 60 740 Td 14 TL " + " ".join(f"({w.replace('(', '[').replace(')', ']')}) Tj T*" for w in words) + " ET"
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R /Resources << /Font << /F1 {font} 0 R >> >> >>".encode())
        objects.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for n, o in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{n} 0 obj\n".encode() + o + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets))
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def word(pages: list[str] = PAGES) -> bytes:
    parts = []
    for i, page in enumerate(pages):
        for j, block in enumerate(page.split("\n\n")):
            brk = '<w:r><w:br w:type="page"/></w:r>' if i and not j else ""
            parts.append(f"<w:p>{brk}<w:r><w:t>{block}</w:t></w:r></w:p>")
    document = f'<?xml version="1.0" encoding="UTF-8"?><w:document {W}><w:body>{"".join(parts)}</w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", document)
    return out.getvalue()


A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'


def powerpoint(pages: list[str] = PAGES) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("ppt/presentation.xml", f"<p:presentation {A}/>")
        for i, page in enumerate(pages, 1):
            paragraphs = "".join(f"<a:p><a:r><a:t>{block}</a:t></a:r></a:p>" for block in page.split("\n\n"))
            z.writestr(f"ppt/slides/slide{i}.xml", f"<p:sld {A}><p:cSld><p:spTree><p:sp><p:txBody>{paragraphs}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>")
    return out.getvalue()


PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
