"""What module 4 does for the others (docs/school/CONTRACTS.md). `c` is the connection of the caller: a school reads only approved books, of UAvatar or its own.

    ask("knowledge.answer", c, "What does three x mean?", avatar_id=session["avatar_id"], stand_in={...})
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext

import psycopg

from school import events, rights
from school.problems import Refused

from . import find, mind, read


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
           avatar_id: object = None, way: str = "", about: str = "", grade: int | None = None, subject_id: object = None, style: dict | None = None, **_: object) -> dict:
    """{"kind", "sure", "sentences", "side_note", "sources", "to_teacher"} as in docs/avatar-trainer/KNOWLEDGE.md. Not sure: "I don't know that from our books".

    way "simpler", "example" or "check": the same once more, another way; `about` is what was said last. The dict then says `way`, the one it really is, and for "check"
    also {"check": {"question", "choices": three texts or None, "right": one of them, or None where only the student himself can say}}.
    "picture", if the sets have one that shows it: the path of an approved picture (GET, signed in), and "picture_words", what stands on it.
    level, grade, subject_id, before and style come from `reports.teach`: they choose among the sentences of the approved books and never leave this PC.
    A keyword that nobody knows here is no mistake."""
    name = None
    if avatar_id is not None:
        name = find.avatar_name(c, avatar_id) or "-"
    subject = _subject(c, subject_id)
    return find.answer(c, question, name, language, level, before or [], lesson_id, way=way, about=about, grade=grade, subject=None if subject == "-" else subject, style=style).plain()


def maker(back: object) -> object:
    """Who plans a lesson out of a chapter (lessons/maker.Maker): with a language model set (SCHOOL_MIND, see mind.py) one whose facts it chooses word for word out of the book;
    else `back`, as today."""
    own = mind.mind()
    return mind.Planner(own, back) if own else back


def sets(c: psycopg.Connection, avatar_id: object) -> list[dict]:
    """The sets attached to that avatar, each with its approved books: for the lesson maker (module 21) and the choice of a teacher. Each book with
    its licence and who allows its use, as the knowledge admin wrote them when he approved it (module 21 shows them with each lesson)."""
    if c.execute("select current_setting('role') as role").fetchone()["role"] == "school_platform":  # an avatar of UAvatar itself, by its name in module 1
        with _as_knowledge(c):
            return sets(c, avatar_id)
    ids = _sets(c, avatar_id) or []
    if not ids:
        return []
    rows = c.execute("""select k.id, k.name, k.subject, k.grade, k.language, k.version,
                               coalesce(json_agg(json_build_object('id', b.id, 'title', b.title, 'pages', b.pages, 'licence', b.licence, 'allowed_by', b.allowed_by) order by b.title) filter (where b.id is not null), '[]') as books
                        from knowledge.kset k left join knowledge.set_book sb on sb.set_id = k.id
                        left join knowledge.book b on b.id = sb.book_id and b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                        where k.id = any(%s::uuid[]) group by k.id order by k.name""", (ids,)).fetchall()
    return [dict(r, id=str(r["id"])) for r in rows]


def pictures(c: psycopg.Connection, avatar_id: object) -> list[dict]:
    """The approved pictures in the sets of that avatar, for a step of a lesson (module 21): [{"id", "title", "words"}]. The page fetches one at GET /knowledge/pictures/{id}."""
    ids = _sets(c, avatar_id) or []
    rows = c.execute("""select b.id, b.title, coalesce((select string_agg(p.text, ' ' order by p.page, p.paragraph) from knowledge.passage p where p.book_id = b.id), '') as words
                        from knowledge.book b where b.kind = 'picture' and b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                          and exists (select from knowledge.set_book sb where sb.book_id = b.id and sb.set_id = any(%s::uuid[])) order by b.title limit 200""", (ids,)).fetchall() if ids else []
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


# --- for the knowledge base with folders (module library): a document of a folder becomes a book of an avatar ---------------------------------
# The owner's rule of 27 December 2026 stays: only UAvatar's knowledge admin lets an avatar know something. A school hands in; `teach` asks for that right itself.
SET = "Knowledge base"  # the sets that `teach` makes: one for each avatar, subject, class level and language
_one = threading.Lock()  # one document after the other: a whole folder at once would make the same set twice


@contextmanager
def _as_knowledge(c: psycopg.Connection) -> Iterator[None]:
    """The role school_knowledge for a few lines inside the caller's transaction, as in forget_avatar."""
    was = c.execute("select current_setting('role') as role").fetchone()["role"]
    c.execute("select set_config('role', 'school_knowledge', true)")
    try:
        yield
    finally:
        if c.info.transaction_status != psycopg.pq.TransactionStatus.INERROR:  # after a fault the whole transaction goes, and the role with it
            c.execute("select set_config('role', %s, true)", (was,))


def _of_uavatar(c: psycopg.Connection):
    """UAvatar's own connection (db.platform) may not read the tables of this module; a school reads them through its own wall."""
    return _as_knowledge(c) if c.execute("select current_setting('role') as role").fetchone()["role"] == "school_platform" else nullcontext()


def kind_of(content: bytes) -> str:
    """pdf, word, powerpoint, picture or text, from the first bytes; what cannot be read is refused with its reason."""
    try:
        return read.kind_of(content)
    except read.Unreadable as e:
        raise Refused(422, str(e), code="unreadable") from None


def look_into(kind: str, content: bytes, words: str = "") -> dict:
    """What an avatar would read in this file: {"pages", "begins": the first words, "outline": [{"page", "text"}], "empty": pages without text}. Nothing is kept."""
    n, begins, outline, empty = 0, "", [], []
    try:
        for page in read.pages(kind, content, words=words):
            n = page.number
            if not page.paragraphs:
                empty.append(n)
                continue
            begins = begins or "\n\n".join(page.paragraphs)[:1500]
            if len(outline) < 60:
                outline.append({"page": n, "text": page.paragraphs[0][:90]})
    except read.Unreadable as e:
        raise Refused(422, str(e), code="unreadable") from None
    return {"pages": n, "begins": begins, "outline": outline, "empty": empty[:200]}


def avatars(c: psycopg.Connection) -> list[dict]:
    """[{"avatar", "name"}] of every school and of the studio. Only for UAvatar's admin, with db.platform()."""
    from . import api

    with _of_uavatar(c):
        return sorted(({"avatar": a["avatar"], "name": a["name"]} for a in api._avatars(c).values()), key=lambda a: a["name"].lower())


def standing(c: psycopg.Connection, books: list, proposals: list) -> tuple[dict, dict]:
    """What became of them: {book: {"state", "avatars": who teaches from it}} and {proposal: {"state", "answer", "book_id"}}. A school sees only approved books."""
    with _of_uavatar(c):
        found = c.execute("""select b.id::text as id, b.state, coalesce(array_agg(distinct a.avatar) filter (where a.avatar is not null), '{}') as avatars
                             from knowledge.book b left join knowledge.set_book sb on sb.book_id = b.id left join knowledge.attached a on a.set_id = sb.set_id
                             where b.id = any(%s::uuid[]) group by b.id""", ([str(b) for b in books],)).fetchall()
        asked = c.execute("select id::text as id, state, answer, book_id::text as book_id from knowledge.proposal where id = any(%s::uuid[])", ([str(p) for p in proposals],)).fetchall()
    return {b["id"]: b for b in found}, {p["id"]: p for p in asked}


def hand_in(c: psycopg.Connection, me, *, person_id: str, by_name: str, content: bytes, kind: str, title: str, note: str, subject: str, grade: int, language: str, file_name: str) -> str:
    """A document of a school for UAvatar's yes: the same proposal as a teacher's own on the page "Hand in material"."""
    id = str(c.execute("""insert into knowledge.proposal (school_id, person_id, by_name, title, note, subject, grade, language, kind, file_name, file_hash, size)
                          values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                       (me.school_id, person_id, by_name, title, note, subject, grade, language, kind, file_name, read.keep(content), len(content))).fetchone()["id"])
    events.audit(c, me, "knowledge.proposed", id, title=title)
    return id


def handed_in(c: psycopg.Connection) -> list[dict]:
    """The proposals of all schools that wait for UAvatar, the oldest first: [{"id", "school_id", "school"}]. Only for UAvatar's admin, with db.platform()."""
    with _of_uavatar(c):
        return c.execute("""select p.id::text as id, p.school_id::text as school_id, s.name as school from knowledge.proposal p join knowledge.school_names() s on s.id = p.school_id
                            where p.state = 'proposed' order by p.at limit 300""").fetchall()


def refuse(me, proposal: str, answer: str) -> None:
    from . import api

    _admin(me)
    api.refuse(uuid.UUID(proposal), api.Refusal(answer=answer), me=me)


def teach(me, avatar: str, *, subject: str, grade: int, language: str, licence: str, allowed_by: str, proposal: str = "", book: str = "",
          content: bytes = b"", kind: str = "", title: str = "", file_name: str = "", words: str = "") -> str:
    """UAvatar's admin says yes: the document becomes a book, is read, checked and approved, and goes into this avatar's set for that subject, class level and language.
    From a proposal (then the book is only that school's), from an approved book, or from a file. Gives the book at once; the reading goes on in the background."""
    from . import api, store

    _admin(me)
    approval = api.Approval(licence=licence, allowed_by=allowed_by, sure=True)
    with store.admin(me) as c:
        avatar = api._known_avatar(c, avatar)
        if book and (there := c.execute("select state from knowledge.book where id = %s", (book,)).fetchone()) and there["state"] == "approved":
            made = None
        elif proposal:
            p = api._proposal(c, uuid.UUID(proposal))
            content, words = read.kept(p["file_hash"]), p["note"] if p["kind"] == "picture" else ""
            made = api._new_book(c, me, content, p["kind"], p["title"], subject, grade, language, p["file_name"], words, owner_school=str(p["school_id"]), proposal_id=proposal)
            c.execute("update knowledge.proposal set state = 'accepted', decided_at = now(), book_id = %s where id = %s", (made["id"], proposal))
            events.audit(c, me, "knowledge.proposal_accepted", proposal, title=p["title"], book=made["id"], by=me.name)
        else:
            made = api._new_book(c, me, content, kind, title, subject, grade, language, file_name, words)
    id = uuid.UUID(made["id"] if made else book)

    def go_on() -> None:
        try:
            with _one:
                if made:
                    store._read(made["id"], made["kind"], made["file_hash"], made["language"], made["words"])
                    api.check(id, me=me)
                    api.approve(id, approval, me=me)
                _into_set(me, avatar, id, subject, grade, language)
        except Refused as no:  # an unreadable file stays with its reason on the page "Knowledge admin"
            logging.getLogger("school").warning("a document of the knowledge base did not reach the avatar: %s", no)

    if made:
        threading.Thread(target=go_on, name=f"knowledge-teach-{id}", daemon=True).start()
    else:
        go_on()
    return str(id)


def _into_set(me, avatar: str, book: uuid.UUID, subject: str, grade: int, language: str) -> None:
    from . import api, store

    name = f"{SET}: {avatar}, {subject} {grade}, {language}"[:120]
    with store.admin(me) as c:
        row = c.execute("select id from knowledge.kset where name = %s order by version desc limit 1", (name,)).fetchone()
    set_id = uuid.UUID(str(row["id"] if row else api.new_set(api.NewSet(name=name, subject=subject, grade=grade, language=language), me=me)["id"]))
    api.add_book(set_id, api.BookId(book_id=book), me=me)
    api.attach(avatar, api.SetId(set_id=set_id), me=me)


def _admin(me) -> None:
    if not rights.may_manage_knowledge(me):
        raise Refused(403, "You do not have the right for this.", "Only the knowledge admin of UAvatar decides what an avatar knows.", code="no_right")


def let_go(c: psycopg.Connection, me, book: str, avatar: str) -> int:
    """This avatar no longer teaches from this book: a school for a book of its own, UAvatar for UAvatar's. Less knowledge needs no yes. Gives the number of sets it left."""
    with _as_knowledge(c):
        left = c.execute("""delete from knowledge.set_book sb using knowledge.attached a, knowledge.book b, knowledge.kset k
                            where sb.book_id = %s and b.id = sb.book_id and k.id = sb.set_id and a.set_id = sb.set_id and a.avatar = %s and b.owner_school is not distinct from %s::uuid
                            returning k.id, k.name, k.version, b.title""", (book, avatar, me.school_id or None)).fetchall()
        for r in left:
            _log(c, me, "knowledge.set_book_removed", str(r["id"]), set=r["name"], version=r["version"], title=r["title"], book_id=str(book))
    return len(left)


def erase(c: psycopg.Connection, me, books: list[str], proposals: list[str]) -> None:
    """Somebody deleted the document for good: undecided proposals go, and of the books of the same owner the text and the file; a line without content stays as their history."""
    hashes = [r["file_hash"] for r in c.execute("delete from knowledge.proposal where id = any(%s::uuid[]) and state = 'proposed' returning file_hash", (proposals,)).fetchall()] if proposals else []
    with _as_knowledge(c):
        for r in c.execute("select id, title, state, file_hash from knowledge.book where id = any(%s::uuid[]) and owner_school is not distinct from %s::uuid", (books, me.school_id or None)).fetchall():
            c.execute("delete from knowledge.passage where book_id = %s", (r["id"],))
            c.execute("delete from knowledge.set_book where book_id = %s", (r["id"],))
            c.execute("update knowledge.book set state = 'withdrawn', withdrawn_at = coalesce(withdrawn_at, now()), file_hash = '' where id = %s", (r["id"],))
            if r["state"] != "withdrawn":
                _log(c, me, "knowledge.withdrawn", str(r["id"]), title=r["title"])
            hashes.append(r["file_hash"])
        for h in filter(None, set(hashes)):
            if not c.execute("select 1 from knowledge.book where file_hash = %(h)s union all select 1 from knowledge.proposal where file_hash = %(h)s limit 1", {"h": h}).fetchone():
                (read.folder() / h).unlink(missing_ok=True)


def _log(c: psycopg.Connection, me, what: str, target: str, **detail) -> None:
    """A line of the knowledge log, also when somebody of a school did it."""
    c.execute("insert into core.platform_audit (person_id, what, target, detail, n, before_hash, hash) values (%s, %s, %s, %s::jsonb, 0, '', '')",
              (me.id, what, target, json.dumps(detail | {"by": me.name})))
