"""Module 14 from the command line, in the folder of the repository (the Python of the school, see school/README.md):

    python -m school.modules.safety sweep            what the deletion at night would take now, school by school (a dry run)
    python -m school.modules.safety sweep --really   delete it, with a line in the audit log of each school (a server runs this every night, module 15)
    python -m school.modules.safety draft            a start of data.json for the tables that the data map does not know yet
    python -m school.modules.safety walls            the walls of the database

The attack test runs in a database of its own, never in the practice data of this session: python -m school test safety -k attack
(every person with every hostile value: set SCHOOL_ATTACK=full first; pytest -s shows the report).
"""
from __future__ import annotations

import json
import sys

from school import db

from . import datamap, sweep, walls


def main(args: list[str]) -> int:
    what = args[0] if args else ""
    if what == "sweep":
        really = "--really" in args
        with db.platform() as c:
            schools = c.execute("select id, name from core.school order by name").fetchall()
        for s in schools:
            with db.school_by_id(str(s["id"])) as c:
                rows = sweep.delete_school(c, str(s["id"])) if really else sweep.school_due(c)
                if not really:
                    sweep.note(c, None, str(s["id"]), rows, dry=True)
            print(f"{s['name']}: " + (", ".join(f"{d.table} {d.rows}" for d in rows if d.rows) or "nothing is due"))
        rows = sweep.delete_platform() if really else sweep.platform_due()
        print("UAvatar: " + (", ".join(f"{d.table} {d.rows}" for d in rows if d.rows) or "nothing is due"))
        print("Deleted." if really else "A dry run: nothing was deleted.")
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
