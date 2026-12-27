"""What module 4 does for the others (docs/school/CONTRACTS.md). `c` is the connection of the caller: a school reads only approved books, of UAvatar or its own.

    ask("knowledge.answer", c, "What does three x mean?", avatar_id=session["avatar_id"], stand_in={...})
"""
from __future__ import annotations

import json
import uuid

import psycopg

from school.problems import Refused

from . import find


def _subject(c: psycopg.Connection, subject_id: object) -> str | None:
    if subject_id is None or subject_id == "":
        return None
    try:
        uuid.UUID(str(subject_id))
    except ValueError:
        return str(subject_id).lower()
    row = c.execute("select code from core.subject where id = %s", (str(subject_id),)).fetchone()
    return row["code"] if row else "-"


def _sets(c: psycopg.Connection, avatar_id: object) -> list[str] | None:
    """None: no avatar named, every approved book. A list: the sets of that avatar, maybe none."""
    if avatar_id is None:
        return None
    name = find.avatar_name(c, avatar_id)
    return find.attached(c, name) if name else []


def search(c: psycopg.Connection, text: str, subject_id: object, grade: int | None, language: str, n: int = 5, avatar_id: object = None) -> list[dict]:
    """The best passages, best first, with book and page. With avatar_id: only its attached sets; none without a set."""
    found = find.find(c, text, _sets(c, avatar_id), n, _subject(c, subject_id), grade)
    return [{"text": f.text, "book": f.book, "page": f.page, "lesson_id": None} for f in found]


def answer(c: psycopg.Connection, question: str, lesson_id: object = None, language: str = "en", level: float = 0.5, before: list[str] | None = None,
           avatar_id: object = None) -> dict:
    """{"kind", "sure", "sentences", "side_note", "sources"} as in docs/avatar-trainer/KNOWLEDGE.md. Not sure: "I don't know that from our books"."""
    name = None
    if avatar_id is not None:
        name = find.avatar_name(c, avatar_id) or "-"
    return find.answer(c, question, name, language, level, before or [], lesson_id).plain()


def sets(c: psycopg.Connection, avatar_id: object) -> list[dict]:
    """The sets attached to that avatar, each with its approved books: for the lesson maker (module 21) and the choice of a teacher. Each book with
    its licence and who allows its use, as the knowledge admin wrote them when he approved it (module 21 shows them with each lesson)."""
    ids = _sets(c, avatar_id) or []
    if not ids:
        return []
    rows = c.execute("""select k.id, k.name, k.subject, k.grade, k.language, k.version,
                               coalesce(json_agg(json_build_object('id', b.id, 'title', b.title, 'pages', b.pages, 'licence', b.licence, 'allowed_by', b.allowed_by) order by b.title) filter (where b.id is not null), '[]') as books
                        from knowledge.kset k left join knowledge.set_book sb on sb.set_id = k.id
                        left join knowledge.book b on b.id = sb.book_id and b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                        where k.id = any(%s::uuid[]) group by k.id order by k.name""", (ids,)).fetchall()
    return [dict(r, id=str(r["id"])) for r in rows]


def chapter(c: psycopg.Connection, book_id: object, first_page: int | None = None, last_page: int | None = None, avatar_id: object = None) -> list[dict]:
    """The text of an approved book, page by page, in its order. With avatar_id only a book of one of its attached sets."""
    try:
        uuid.UUID(str(book_id))
    except ValueError:
        return []
    ids = _sets(c, avatar_id)
    rows = c.execute("""select p.text, b.title as book, p.page, p.paragraph from knowledge.passage p join knowledge.book b on b.id = p.book_id
                        where b.id = %(book)s and b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                          and (%(first)s::int is null or p.page >= %(first)s) and (%(last)s::int is null or p.page <= %(last)s)
                          and (%(sets)s::uuid[] is null or exists (select from knowledge.set_book sb where sb.book_id = b.id and sb.set_id = any(%(sets)s::uuid[])))
                        order by p.page, p.paragraph""", {"book": str(book_id), "first": first_page, "last": last_page, "sets": ids}).fetchall()
    return [dict(r) for r in rows]


def forget_avatar(c: psycopg.Connection, avatar: str, *, by: str, person_id: object = None, ref: str = "") -> int:
    """Only for the delete of an avatar in the studio (module 19), by its maker or by UAvatar's admin, inside that delete's transaction: every set attached to it
    is detached, and one line goes into the knowledge log ("avatar deleted: its sets detached", who, when). No page and no route of its own calls it.
    `avatar` is its name in module 1 (knowledge.attached.avatar); `ref` names it in the log without its name. Gives the number of sets detached.
    It looks for itself: an avatar that any school still has (such as Eitan, or one of another school) keeps its sets, whoever asks. The delete removes the avatar's own
    row before it asks; one that another module still points to stays there without a name ("-")."""
    key = str(avatar or "").strip().lower()
    if not key:
        return 0
    was = c.execute("select current_setting('role') as role").fetchone()["role"]
    c.execute("select set_config('role', 'school_knowledge', true)")  # only for these lines, inside the caller's transaction; the rights of knowledge.attached stay as they are
    try:
        if c.execute("select 1 as there from knowledge.all_avatars() where lower(trainer_id) = %s and name <> '-' limit 1", (key,)).fetchone():
            raise Refused(409, "This avatar is still there: its sets stay attached.", "Only the delete of an avatar takes its sets away.", code="avatar_there")
        gone = c.execute("""delete from knowledge.attached a using knowledge.kset k where a.avatar = %s and k.id = a.set_id returning k.name""", (key,)).fetchall()
        if gone:
            c.execute("insert into core.platform_audit (person_id, what, target, detail, n, before_hash, hash) values (%s, 'knowledge.avatar_deleted', %s, %s::jsonb, 0, '', '')",
                      (person_id, ref, json.dumps({"set": ", ".join(sorted(r["name"] for r in gone)), "sets": len(gone), "by": by})))
        return len(gone)
    finally:
        c.execute("select set_config('role', %s, true)", (was,))
