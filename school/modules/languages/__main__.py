"""Module 7 from the command line, in the folder of the repository:

    python -m school.modules.languages export he texts-he.xlsx      the texts of the pages for a translator
    python -m school.modules.languages check he texts-he.xlsx       what is wrong in the file, and how many texts it would change
    python -m school.modules.languages import he texts-he.xlsx      writes them into the pages, when nothing is wrong
    python -m school.modules.languages lesson he class8-integers lesson.json      one of the ten lessons in this language, for the voice (trainer/checks/speak_school.py)
    python -m school.modules.languages meaning heard.json                         whether the class understood what the ear heard (trainer/checks/hear.py)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import texts

WHAT = {"places": "other {places} than in English", "form": "a form for a number is missing", "code": "looks like code", "long": "too long", "unknown": "no page has this text",
        "twice": "stands there twice", "file": "this is no file of this program, or one of another language", "missing": "has no text"}


def _lesson(language: str, id: str, file: Path) -> int:
    from school.modules.classroom.says import always  # what he says around every lesson
    from school.modules.lessons.sample import class8_words as ten
    if language not in ten.languages() or id not in ten.ids():
        print("There is:", ", ".join(ten.ids()), "in", ", ".join(ten.languages()))
        return 2
    file.write_text(json.dumps({"lesson": ten.body(id, language)[0], "also": always(language)}, ensure_ascii=False, indent=1), "utf-8")
    print(file)
    return 0


def _meaning(file: Path) -> int:
    from .heard import count
    for (language, accent, room), x in count(json.loads(file.read_text("utf-8"))).items():
        print(f"{language} {accent or 'no accent written down'}, {room or 'no noise written down'}: {x.right} of {x.of} understood, {x.wrong} taken for another question")
    return 0


def main(args: list[str]) -> int:
    if len(args) == 2 and args[0] == "meaning":
        return _meaning(Path(args[1]))
    if len(args) == 4 and args[0] == "lesson":
        return _lesson(args[1], args[2], Path(args[3]))
    if len(args) != 3 or args[0] not in ("export", "check", "import") or args[1] not in texts.CODES:
        print(__doc__)
        return 2
    what, language, file = args[0], args[1], Path(args[2])
    if what == "export":
        file.write_bytes(texts.export(language))
        print(f"{file}: {len(texts.keys(language))} texts. Write into the column “Better words”; an empty cell leaves the text as it is.")
        return 0
    found = (texts.bring if what == "import" else texts.check)(language, file.read_bytes())
    for w in found.wrong[:200]:
        print(f"{w['key']}: {WHAT[w['what']]}{': ' + w['text'] if w['text'] else ''}")
    print(f"{found.texts} texts read, {len(found.changed)} changed, {len(found.wrong)} wrong." + (" Nothing was written." if what == "import" and found.wrong else ""))
    return 1 if found.wrong else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
