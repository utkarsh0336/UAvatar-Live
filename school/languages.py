"""The languages of the platform: the one list for the service. It is that of the avatar (trainer/data/languages.json); the pages have theirs in frontend/src/school/kit/texts-core.ts.
A new language is one more row in each of the two, and the texts. school/modules/languages/tests/test_one_list.py names every file that keeps a list of its own.

    language: Language = "en"                     # in a form of pydantic: one of CODES
    if row["language"] in CODES: ...
"""
from __future__ import annotations

from typing import Literal

from trainer.languages import CODES, all_

FIRST = CODES[0]  # the language of the code; where nothing else is known
Language = Literal[CODES]  # type: ignore[valid-type]
ALL = all_()  # code, name in the language itself, called (in English), dir
RIGHT_TO_LEFT = frozenset(t.code for t in ALL if t.dir == "rtl")


def direction(code: str) -> str:
    return "rtl" if code in RIGHT_TO_LEFT else "ltr"
