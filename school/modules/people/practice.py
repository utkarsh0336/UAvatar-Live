"""Practice data of module 3: once in a practice database, never on a server. The parents of the practice students have said yes, a few have not answered yet, and one took it back."""
from __future__ import annotations

from school import db
from school.offers import ask
from school.people import by_email
from school.settings import practice

from .agreed import ALL, APART, possible


def build() -> list[str]:
    if not practice():
        return []
    done = []
    for key in ("haifa", "bergen", *ask("home.practice_schools", stand_in=[])):
        if not (admin := by_email(f"admin@{key}.example")):
            continue
        with db.school(admin) as c:
            c.execute("select pg_advisory_xact_lock(hashtextextended('people-practice', 0))")  # two services that start together
            if c.execute("select 1 from people.agreed limit 1").fetchone():
                continue
            # The last of the last class: a class with one open answer has no camera, and the first classes are the ones that are shown.
            ids = [r["id"] for r in c.execute("""select p.id from core.person p join core.class_student s on s.person_id = p.id join core.class k on k.id = s.class_id
                                                 where p.kind = 'student' and p.left_on is null group by p.id order by min(k.grade), min(k.name), min(s.seat), p.id""").fetchall()]
            still_open, back = (3, 1) if len(ids) > 100 else (0, 0)
            words = ALL + (APART if possible(c) else ())
            for i, id in enumerate(ids[:len(ids) - still_open]):
                away = i >= len(ids) - still_open - back
                c.execute("""insert into people.agreed (school_id, person_id, yes, back_at, by_name, practice) values (%s, %s, %s, case when %s then now() end, %s, true)""",
                          (admin.school_id, id, [f for f in words if not (away and f in ("camera", "attention"))], away, admin.name))
        done.append(key)
    return done
