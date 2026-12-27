"""Cuts a guide to the modules that are in this app.

The guides in docs/school/papers/guides are whole texts that anybody can read without the app. What belongs to one module carries a mark at the end of
its line, a Markdown comment that no reader sees:

    ## Links to other programs <!-- links: Links to other programs, such as a timetable program. -->
    - The camera was tried only with practice pictures so far. <!-- camera -->

The first word is the folder of the module in school/modules. On a heading the mark holds for the whole part, down to the next heading of its size; on a
step, a point or a paragraph for that line. If the module is not in this app, the part goes, and the words after the colon become a point at the end of
the guide, whose last part is always "Not there yet". So nobody changes a guide when a module comes or stays away.
"""
from __future__ import annotations

import re

from school import settings

MARK = re.compile(r"\s*<!--\s*(\w+)\s*(?::\s*(.*?)\s*)?-->\s*$")


def modules() -> set[str]:
    """The modules of this app, found as the service itself finds them: every folder with an api.py."""
    return {f.parent.name for f in settings.MODULES.glob("*/api.py")}


def cut(text: str, there: set[str]) -> str:
    kept: list[str] = []
    later: list[str] = []
    gone = 0  # the size of the heading whose part is left out just now; 0: nothing is left out
    for line in text.splitlines():
        size = len(line) - len(line.lstrip("#"))
        if gone and size and size <= gone:
            gone = 0
        if gone:
            continue
        mark = MARK.search(line)
        if mark and mark[1] not in there:
            if mark[2]:
                later.append(f"- {mark[2]}")
            gone = size
            continue
        kept.append(line[: mark.start()] if mark else line)
    return "\n".join([*"\n".join(kept).rstrip().split("\n"), *later]) + "\n"
