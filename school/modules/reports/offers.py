"""What module 6 does for the others (docs/school/CONTRACTS.md).

    ask("reports.levels", c, student_id, stand_in={})       the level of each topic, for quizzes (module 5) and the knowledge of the teacher (module 4)
    ask("reports.pdf", html, landscape=False, stand_in=None)  a PDF, A4, through the Chrome or Edge of this PC; None: the browser prints
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg

from . import count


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
