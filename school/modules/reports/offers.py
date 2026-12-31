"""What module 6 does for the others (docs/school/CONTRACTS.md).

    ask("reports.levels", c, student_id, stand_in={})       the level of each topic, for quizzes (module 5) and the knowledge of the teacher (module 4)
    ask("reports.pdf", html, landscape=False, stand_in=None)  a PDF, A4, through the Chrome or Edge of this PC; None: the browser prints
    ask("reports.trustee_classes", c, since, until=None, stand_in={})  the trustee's counts per class, from the days as first kept (the start page, module 17)
    ask("reports.export_person", c, person_id, stand_in={})  the notes of teachers about a student, for the copy a family asks for (module 14)
    ask("reports.ideas", c, me, stand_in=0)                 how many ideas wait for this teacher (the bell and the start page, module 17)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg

from school.people import Person

from . import build, count
from . import ideas as found


def trustee_classes(c: psycopg.Connection, since: object, until: object = None) -> dict:
    """{class id: {"lessons", "present", "expected", "answers", "right", "wrong"}} for the ended days from `since` (a date) to `until` (default: yesterday at the
    school). "lessons": all lessons held; the other counts only of lessons that are a block of their own for the trustee (at least ten students there and ten who
    answered), as module 6 kept each day the first time it was asked for: a late mark or a late answer never changes them. Sums of these over whole classes
    never stand for fewer than ten students. `c` is the trustee's or the school's connection."""
    return build.trustee_classes(c, since, until)


def ideas(c: psycopg.Connection, me: Person) -> int:
    """How many ideas of the page "AI Recommendations" this teacher has not decided about yet. `c` is his connection."""
    return len(found.ideas(c, me)["ideas"])


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """What teachers wrote down about this student. Only the office gets it, for the copy a family has asked for; the report itself is counted each time and kept nowhere."""
    c.execute("select set_config('app.family_copy', %s, true)", (str(person_id),))  # opens the wall of reports.note for this one student, to read (migrations/2026-12-31_2310)
    rows = c.execute("select text, at from reports.note where person_id = %s and author_id <> core.this_person() order by at", (str(person_id),)).fetchall()
    c.execute("select set_config('app.family_copy', '', true)")
    return {"notes": [{"text": r["text"], "at": str(r["at"])} for r in rows]} if rows else {}


def levels(c: psycopg.Connection, student_id: object) -> dict:
    """{topic code: {"level": 0 to 1, "answers": n}}; a topic with fewer than five marked answers is missing. `c` is the caller's connection:
    the caller has asked `rights.sees_student` before, if a person asks."""
    return count.levels(c, str(student_id))


def browser() -> str | None:
    """The installed Chrome or Edge, or CHROME. Nothing is loaded from the internet."""
    if own := os.environ.get("CHROME"):
        return own if Path(own).is_file() else None
    places = [Path(os.environ.get(base, "")) / tail for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(base)
              for tail in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
    for place in places:
        if place.is_file():
            return str(place)
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        if found := shutil.which(name):
            return found
    return None


def pdf(html: str, landscape: bool = False) -> bytes | None:
    """The bytes of a PDF of this page, A4. Write every text of a person or a book into it escaped (html.escape): it is a page like any other.
    No script runs (Content-Security-Policy), no address outside this PC is reached, in a folder of its own that is deleted afterwards. None: no browser here."""
    chrome = browser()
    if not chrome:
        return None
    shield = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:\">"
    page = f"<!doctype html><meta charset=\"utf-8\">{shield}<style>@page {{ size: A4{' landscape' if landscape else ''}; margin: 12mm; }}</style>{html}"
    with tempfile.TemporaryDirectory(prefix="school-pdf-") as folder:
        source, out = Path(folder) / "page.html", Path(folder) / "page.pdf"
        source.write_text(page, "utf-8")
        args = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--no-pdf-header-footer",
                "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={Path(folder) / 'profile'}",
                f"--print-to-pdf={out}", source.as_uri()]
        if hasattr(os, "getuid") and os.getuid() == 0:
            args.insert(1, "--no-sandbox")
        try:
            subprocess.run(args, capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return out.read_bytes() if out.is_file() and out.stat().st_size else None
