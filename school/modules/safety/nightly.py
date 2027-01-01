"""What module 14 does at night, once a day, and when somebody asks for it (school/keeper.py calls it, with the owner's login).

The clean-up of data that is over its time runs here only when SCHOOL_CLEAN_UP=1: it deletes for good, and until somebody decides that it may do so by itself, the office of each
school says yes to exactly what it sees on its page (keeping.py).
"""
from __future__ import annotations

import os
from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from school import db, keeper
from school.settings import data

from . import keeping, leaving, marks

keeper.WORK |= {"school_file": leaving.pack, "school_end": leaving.finish}


def daily(at: datetime) -> dict:
    with psycopg.connect(db.owner(), row_factory=dict_row, autocommit=True) as c:
        return {"marks": marks.mark_all(c), "files_without_a_row": leaving.sweep(c, data()), "school_files_ended": leaving.old_files(at)}


def run(at: datetime) -> dict:
    with psycopg.connect(db.owner(), row_factory=dict_row, autocommit=True) as c:
        for id in leaving.due():  # two people said yes, and the days of waiting are over
            c.execute("insert into core.task (kind, about) values ('school_end', %s) on conflict (kind, about) where state in ('asked', 'running') do nothing", (id,))
        said = {"log_lines_archived": sum(marks.archive(c, at).values()), "log_files_ended": marks.forget_old(at)}
    return said | ({"deleted": clean_up(at)} if os.environ.get("SCHOOL_CLEAN_UP") == "1" else {})


def clean_up(at: datetime) -> int:
    n = 0
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school").fetchall()]
    for school in schools:
        with db.school_by_id(school) as c:
            found = keeping.clean(c, at, True)
            if keeping.total(found):
                keeping.note(c, keeping.by_command(school), found)
                n += keeping.total(found)
    return n + keeping.total(keeping.clean_uavatar(at, True))
