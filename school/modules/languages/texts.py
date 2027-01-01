"""The texts of the pages in one language as an Excel file for a translator, and back.

    python -m school.modules.languages export he texts-he.xlsx      key, English, Hebrew, and an empty column "Better words"
    python -m school.modules.languages check he texts-he.xlsx       what is wrong in it, and how many texts it would change
    python -m school.modules.languages import he texts-he.xlsx      writes them into frontend/src/school/**/texts/he.json. With one fault: nothing at all

The check is a program and knows no language: the same {places} as in English, every form for a number that the language needs, nothing that a page could take for code.
UMaster has the first two on its page; the third changes files of the program, so it is a command.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font

from school.languages import ALL, CODES, FIRST, RIGHT_TO_LEFT
from school.settings import REPO

PAGES = REPO / "frontend/src/school"
# The forms for a number, as the browser asks for them (Intl.PluralRules). A language without a row here has the two of English.
NEEDS = {"en": ("one", "other"), "he": ("one", "two", "other"), "ar": ("zero", "one", "two", "few", "many", "other")}
FORM = re.compile(r"\.(zero|one|two|few|many|other)$")
PLACE = re.compile(r"\{\w+\}")
HEAD = ("Text", "English", None, "Better words", "Remark")
LONGEST, MOST = 2000, 60_000
CODE = re.compile(r"<\s*/?\s*[a-zA-Z!]|javascript:|[\u202a-\u202e]")  # tags, and signs that turn the direction of everything behind them
OPENS, CLOSES = re.compile(r"[\u2066-\u2068]"), "\u2069"  # around a formula or a name in a line of the other direction: as many closed as opened


@dataclass
class Found:
    texts: int = 0
    changed: dict[str, str] = field(default_factory=dict)
    wrong: list[dict] = field(default_factory=list)
    """{"key", "what": "places", "form", "code", "long", "unknown", "twice", "file", "text"}"""


def files(language: str) -> list[Path]:
    return sorted([*PAGES.glob(f"kit/texts/{language}.json"), *PAGES.glob(f"modules/*/texts/{language}.json")])


def read(language: str) -> dict[str, str]:
    """Every text, with the folder before it: "modules/quizzes:quizzes.title"."""
    return {f"{f.parent.parent.relative_to(PAGES).as_posix()}:{k}": v for f in files(language) for k, v in json.loads(f.read_text("utf-8")).items() if isinstance(v, str)}


def keys(language: str) -> dict[str, str]:
    """What this language has to have, with the English beside it: a text with a number in all its own forms."""
    out: dict[str, str] = {}
    english = read(FIRST)
    for key, said in english.items():
        stem = FORM.sub("", key)
        if stem == key or f"{stem}.other" not in english:
            out[key] = said
            continue
        for form in NEEDS.get(language, NEEDS[FIRST]):
            out[f"{stem}.{form}"] = english.get(f"{stem}.{form}", english[f"{stem}.other"])
    return out


def export(language: str) -> bytes:
    name = next(t.called for t in ALL if t.code == language)
    book = Workbook()
    sheet = book.active
    sheet.title, sheet.freeze_panes = name, "A2"
    sheet.append([h or name for h in HEAD])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDE", (44, 60, 60, 60, 30), strict=True):
        sheet.column_dimensions[column].width = width
    there = read(language)
    plain, own = (Alignment(wrap_text=True, vertical="top", readingOrder=order) for order in (1, 2 if language in RIGHT_TO_LEFT else 1))
    for row, (key, english) in enumerate(keys(language).items(), 2):  # cell by cell: to ask the sheet for its last row looks at every cell again, 40 seconds for 9,000 texts
        for column, said in enumerate((key, english, there.get(key, ""), "", ""), 1):
            cell = sheet.cell(row, column, said)
            cell.data_type = "s"  # a text that begins with "=" stays a text
            cell.alignment = own if column in (3, 4) else plain
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _faults(english: str, said: str, key: str) -> list[str]:
    wrong = []
    ours, theirs = sorted(set(PLACE.findall(english))), sorted(set(PLACE.findall(said)))
    one = re.search(r"\.(zero|one|two)$", key)  # "a question" says the number by itself
    if theirs != ours and not (one and set(ours) - set(theirs) <= {"{n}"} and set(theirs) <= set(ours)):
        wrong.append("places")
    if re.search(r"[{}]", PLACE.sub("", said)):
        wrong.append("places")
    if CODE.search(said) and not CODE.search(english) or len(OPENS.findall(said)) != said.count(CLOSES):
        wrong.append("code")
    if len(said) > LONGEST:
        wrong.append("long")
    return list(dict.fromkeys(wrong))


def check(language: str, content: bytes) -> Found:
    """Reads the file and changes nothing. Only the column "Better words" counts; an empty cell leaves the text as it is."""
    found = Found()
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000:
                raise ValueError("too large")
        sheet = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        rows = [[str(v).strip() if v is not None else "" for v in row[:4]] for row in sheet.iter_rows(max_row=MOST, max_col=5, values_only=True)]
    except Exception:  # noqa: BLE001 - whatever openpyxl says about a file that is none
        return Found(wrong=[{"key": "", "what": "file", "text": ""}])
    if not rows or rows[0][0] != HEAD[0] or rows[0][3] != HEAD[3] or rows[0][2] != next(t.called for t in ALL if t.code == language):
        return Found(wrong=[{"key": "", "what": "file", "text": ""}])
    wanted, there, seen = keys(language), read(language), set()
    for key, _, _, new in rows[1:]:
        if not key:
            continue
        found.texts += 1
        if key not in wanted:
            found.wrong.append({"key": key, "what": "unknown", "text": new[:200]})
            continue
        if key in seen:
            found.wrong.append({"key": key, "what": "twice", "text": new[:200]})
        seen.add(key)
        if not new or new == there.get(key):
            continue
        faults = _faults(wanted[key], new, key)
        found.wrong += [{"key": key, "what": w, "text": new[:200]} for w in faults]
        if not faults:
            found.changed[key] = new
    after = there | found.changed
    found.wrong += [{"key": k, "what": "form" if FORM.search(k) else "missing", "text": ""} for k in wanted if k not in after]
    return found


def bring(language: str, content: bytes) -> Found:
    """Writes the better words into the files of the pages. Nothing when one of them is wrong."""
    found = check(language, content)
    if found.wrong:
        return found
    by: dict[str, dict[str, str]] = {}
    for key, new in found.changed.items():
        folder, _, name = key.partition(":")
        by.setdefault(folder, {})[name] = new
    for folder, new in by.items():
        file = PAGES / folder / "texts" / f"{language}.json"
        texts = json.loads(file.read_text("utf-8")) if file.is_file() else {}
        file.write_text(json.dumps(texts | new, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    return found


def whole(language: str) -> dict:
    """How far the texts of this language are: {"texts", "there", "wrong"}. Counted again only when a file of texts has changed: it takes seconds."""
    stats = [f.stat() for name in (FIRST, language) for f in files(name)]
    return _whole(language, tuple((s.st_mtime_ns, s.st_size) for s in stats))


@lru_cache(maxsize=2 * len(CODES))
def _whole(language: str, _files: tuple) -> dict:
    wanted, there = keys(language), read(language)
    return {"texts": len(wanted), "there": sum(1 for k in wanted if there.get(k)), "wrong": sum(1 for k, v in there.items() if k in wanted and _faults(wanted[k], v, k))}


__all__ = ["CODES", "Found", "bring", "check", "export", "whole"]
