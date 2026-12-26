"""What module 5 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg


def topics(c: psycopg.Connection, subject_id: object, grade: int | None = None, language: str = "en") -> list[dict]:
    """The topics of a subject: [{"code", "name", "grade"}], name in this language (English where it has none). subject_id: the id or the code."""
    rows = c.execute("""select t.code, t.names, t.grade from learning.topic t join core.subject s on s.id = t.subject_id
                        where (s.id::text = %(s)s or s.code = %(s)s) and (%(g)s::int is null or t.grade = %(g)s) order by t.grade, t.code""",
                     {"s": str(subject_id), "g": grade}).fetchall()
    return [{"code": r["code"], "name": r["names"].get(language) or r["names"]["en"], "grade": r["grade"]} for r in rows]


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything that module 5 holds about one person: his answers to quizzes, each with all its marks, and the quizzes he began or handed in."""
    answers = c.execute("""select a.id, z.title as quiz, q.text as question, a.given, a.way, a.at,
                                  coalesce((select json_agg(json_build_object('points', m.points, 'out_of', m.out_of, 'how', m.how, 'final', m.final, 'note', m.note, 'at', m.at) order by m.at)
                                            from learning.mark m where m.answer_id = a.id), '[]') as marks
                           from learning.answer a join learning.quiz z on z.id = a.quiz_id join learning.question q on q.id = a.question_id
                           where a.person_id = %s order by a.at""", (str(person_id),)).fetchall()
    turns = c.execute("""select z.title as quiz, t.started_at, t.until, t.sent_at from learning.attempt t join learning.quiz z on z.id = t.quiz_id
                         where t.person_id = %s order by t.started_at""", (str(person_id),)).fetchall()
    return {"answers": [{k: (v if isinstance(v, (dict, list)) else str(v)) for k, v in r.items()} for r in answers],
            "quizzes": [{k: str(v) for k, v in r.items()} for r in turns]}
