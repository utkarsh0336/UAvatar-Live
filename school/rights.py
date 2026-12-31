"""Who may see which class and which student. Every module asks here, so that the answer is the same everywhere.

The wall between schools is in the database. This is the second wall, inside one school: a teacher sees the own classes, a parent the own children, a student only himself.
A trustee has no child and no class here, so he sees totals only. What somebody may not see is answered like what does not exist.
"""
from __future__ import annotations

import psycopg
from fastapi import Depends

from .people import Person, signed_in
from .problems import Refused
from .settings import practice

# From which grade on students may use the avatar themselves. Below that only the teacher works with it, in front of the class.
# Israel: no AI tools for grades 1 to 3, only the ministry's own one for 4 to 6 (guidance of 2026). A country that is not here: ask the owner, until then as in Israel.
STUDENTS_FROM_GRADE = {"IL": 7, "NO": 7}


def classes(c: psycopg.Connection, me: Person) -> set[str]:
    """The classes of this person: taught, in charge of, or sitting in. An administrator has all of them."""
    if me.is_a("school_admin"):
        rows = c.execute("select id from core.class").fetchall()
    else:
        rows = c.execute("""select class_id as id from core.teaches where person_id = %(me)s union select id from core.class where in_charge = %(me)s
                            union select class_id from core.class_student where person_id = %(me)s""", {"me": me.id}).fetchall()
    return {str(r["id"]) for r in rows}


def students(c: psycopg.Connection, me: Person) -> set[str]:
    """The students whose own data this person may see."""
    if me.is_a("school_admin"):
        rows = c.execute("select id from core.person where kind = 'student'").fetchall()
    elif me.is_a("teacher"):
        rows = c.execute("""select distinct s.person_id as id from core.class_student s join core.class k on k.id = s.class_id
                            where k.in_charge = %(me)s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s)""", {"me": me.id}).fetchall()
    else:
        rows = c.execute("""select student_id as id from core.guardian_of where guardian_id = %(me)s
                            union select id from core.person where id = %(me)s and kind = 'student'""", {"me": me.id}).fetchall()
    return {str(r["id"]) for r in rows}


def sees_class(c: psycopg.Connection, me: Person, class_id: object) -> None:
    if str(class_id) not in classes(c, me):
        raise Refused(404, "There is no such class.", code="no_class")


def sees_student(c: psycopg.Connection, me: Person, student_id: object) -> None:
    if str(student_id) not in students(c, me):
        raise Refused(404, "There is no such student.", code="no_student")


def students_may_use(c: psycopg.Connection, class_id: object) -> bool:
    row = c.execute("select k.grade, s.country from core.class k join core.school s on s.id = k.school_id where k.id = %s", (str(class_id),)).fetchone()
    return bool(row) and row["grade"] >= STUDENTS_FROM_GRADE.get(row["country"], 7)


# What an avatar knows and teaches is decided only by UAvatar's own admin (role platform_admin): the owner's decision of 27 December 2026.
# The one switch for later (PDF 2.3): True gives the same right to the office of each school, for its own school only. Nothing else has to be built then.
KNOWLEDGE_BY_SCHOOL_OFFICE = False


def may_manage_knowledge(me: Person, school_id: object = None) -> bool:
    """Upload books and papers, approve them, bind them into sets, attach a set to an avatar, take it away, try an avatar with a question.
    Nobody else: not the maker of the avatar, not a teacher, not the school office. The admin signs in with a second factor; only practice lets a stand-in in.
    school_id: the school that the book, the set or the avatar belongs to, if it belongs to one."""
    second = me.factors >= 2 or practice()
    if me.is_a("platform_admin"):
        return second
    if KNOWLEDGE_BY_SCHOOL_OFFICE and me.is_a("school_admin") and "office" in me.positions:
        return second and (school_id is None or str(school_id) == me.school_id)
    return False


def knowledge_admin():
    """For every call of the page "Knowledge admin": `me: Person = rights.knowledge_admin()`. Everybody else is refused, call by call."""

    def allowed(me: Person = Depends(signed_in)) -> Person:
        if not may_manage_knowledge(me):
            raise Refused(403, "You do not have the right for this.", "Only the knowledge admin of UAvatar decides what an avatar knows.", code="no_right")
        return me

    allowed.roles = frozenset({"platform_admin", "school_admin"} if KNOWLEDGE_BY_SCHOOL_OFFICE else {"platform_admin"})  # as in people.need
    return Depends(allowed)


def may_make_avatar(me: Person) -> bool:
    """Only UAvatar's own people (UMaster) and teachers make avatars, and each sees only the own ones: the owner's decision of 31 December 2026. The school's office, a parent and a student may not.
    Pictures of a real person need the signed consent form, never pictures of children."""
    return me.is_a("teacher", "platform_admin") and not me.is_a("student")

