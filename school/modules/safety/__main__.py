"""Module 14 from the command line, in the folder of the repository (the Python of the school, see school/README.md):

    python -m school.modules.safety clean-up            what is over its time now, school by school, and at UAvatar itself: a look, nothing is gone afterwards
    python -m school.modules.safety clean-up --really   deletes it, with a line in the audit log of each school. A server may run this every night (module 15);
                                                        until then the office of each school does it on the page "How long data stays"
    python -m school.modules.safety draft               a start of data.json for the tables that the data map does not know yet
    python -m school.modules.safety walls               the walls of the database

The attack test runs in a database of its own, never in the practice data of this session: python -m school test safety -k attack
(every person with every hostile value: set SCHOOL_ATTACK=full first; pytest -s shows the report).
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

from school import db

from . import datamap, keeping, walls


def _say(name: str, found: list[keeping.Found]) -> None:
    print(f"{name}: " + (", ".join(f"{t} {n}" for t, n in keeping.by_table(found).items()) or "nothing is over its time"))


def main(args: list[str]) -> int:
    what = args[0] if args else ""
    if what == "clean-up":
        really, at = "--really" in args, datetime.now(UTC)
        with db.platform() as c:
            schools = c.execute("select id, name from core.school order by name").fetchall()
        for s in schools:
            with db.school_by_id(str(s["id"])) as c:
                found = keeping.clean(c, at, really)
                if really and keeping.total(found):
                    keeping.note(c, keeping.by_command(str(s["id"])), found)
            _say(s["name"], found)
        _say("UAvatar", keeping.clean_uavatar(at, really))
        print("Deleted." if really else "A look: nothing was deleted.")
        return 0
    if what == "draft":
        with db.pool().connection() as c:
            print(json.dumps(datamap.draft(c), indent=2, ensure_ascii=False))
        return 0
    if what == "walls":
        with db.pool().connection() as c:
            wrong = walls.problems(c)
        print("\n".join(wrong) or "Every wall stands.")
        return 1 if wrong else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
