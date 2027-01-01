"""The lists of a school, for the forms and for the Excel file alike: one function for each kind of row.

Each function checks what it gets, says no with one plain sentence (Refused with a code), and tells whether the row was new, changed or the same.
Only the school's administrator calls them (api.py). The wall between schools is in the database: every row goes in with core.this_school().
An ID never changes, nobody is deleted: who leaves gets left_on. What an avatar knows is not here: only UAvatar's knowledge admin decides it (module 4).
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from pydantic import BaseModel, Field, StringConstraints, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from school import db, events, ids, offers
from school.languages import Language
from school.people import Person
from school.problems import Refused

State = Literal["new", "changed", "same"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
Mail = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Code = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40, pattern=r"^[\w.-]+$")]
Grade = Annotated[int, Field(ge=0, le=13)]
RIGHTS = ("teacher", "school_admin")
POSITIONS = ("", "class_in_charge", "principal", "office")


# ---------------------------------------------------------------- what comes in


@contextmanager
def school(me: Person) -> Iterator[psycopg.Connection]:
    """db.school() with its transaction begun at once. Since core sets the role outside the transaction, the connection comes idle;
    a first c.transaction() would then be a transaction of its own and commit at its end. Begun here, every c.transaction() is a
    savepoint, and a refusal later in the call undoes everything (the preview of Excel, everything or nothing)."""
    with db.school(me) as c:
        c.execute("select 1")
        yield c



HIDDEN = re.compile("[\x00\u202a-\u202e\u2066-\u2069]")  # NUL, which the database refuses, and the marks that turn the direction of a sentence around


def no_nul(v: object) -> None:
    """No NUL and no direction mark in a text: refused as a fault of the form, never as a mistake of the service, and no name turns a sentence around."""
    texts = [v] if isinstance(v, str) else [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
    if any(HIDDEN.search(t) for t in texts):
        raise PydanticCustomError("hidden_character", "A text holds an invisible character")


class In(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _no_nul(cls, v: object) -> object:
        no_nul(v)
        return v


class SchoolIn(In):
    name: Name
    language: Language
    time_zone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class YearIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    starts_on: date
    ends_on: date

    @field_validator("ends_on")
    @classmethod
    def _order(cls, v: date, info: ValidationInfo) -> date:
        if "starts_on" in info.data and v <= info.data["starts_on"]:
            raise PydanticCustomError("year_order", "The year has to end after it begins")
        return v


class SubjectIn(In):
    code: Code
    name: Name


class SubjectNew(In):
    """A new subject from the page: the code may be left out, the service makes one."""
    name: Name
    code: Code | None = None


class TopicIn(In):
    subject_id: UUID
    grade: Grade
    code: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=60, pattern=r"^[a-z0-9_.-]+$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    place: Annotated[int, Field(ge=0, le=999)] = 0


class TopicNew(TopicIn):
    """A new topic from the page: without a code, and without a place it comes last."""
    code: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=60, pattern=r"^[a-z0-9_.-]+$")] | None = None  # type: ignore[assignment]
    place: Annotated[int, Field(ge=0, le=999)] | None = None  # type: ignore[assignment]


class ClassIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    grade: Grade
    year_id: UUID
    in_charge: UUID | None = None


class TeachIn(In):
    class_id: UUID
    subject_id: UUID
    person_id: UUID


class SlotIn(In):
    class_id: UUID
    subject_id: UUID
    person_id: UUID | None = None
    weekday: Annotated[int, Field(ge=1, le=7)]
    starts: time
    minutes: Annotated[int, Field(ge=5, le=240)]

    @field_validator("minutes")
    @classmethod
    def _same_day(cls, v: int, info: ValidationInfo) -> int:
        starts = info.data.get("starts")
        if starts and starts.hour * 60 + starts.minute + v > 24 * 60:
            raise PydanticCustomError("lesson_past_midnight", "The lesson has to end on the same day")
        return v


class PersonIn(In):
    given_name: Name
    family_name: Short = ""
    shown_name: Short = ""  # what the avatar says to this person; empty: the given name for a student, the whole name for the others
    language: Language = "en"
    email: Mail = ""
    confirmed: bool = False  # save even though a person with the same name is there


class StudentIn(PersonIn):
    class_id: UUID | None = None
    seat: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)] = ""
    since: date | None = None


class StaffIn(PersonIn):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    rights: Literal["teacher", "school_admin"] = "teacher"
    position: Literal["", "class_in_charge", "principal", "office"] = ""
    also_teaches: bool = False
    job_title: Short = ""
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40, pattern=r"^[0-9+()\-\s]*$")] = ""
    started_on: date | None = None


class GuardianIn(PersonIn):
    children: list[UUID] = []
    trustee: bool = False


class DeviceIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    kind: Literal["classroom", "student", "box"] = "classroom"
    blocked: bool = False


class AvatarIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    trainer_id: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=60, pattern=r"^[a-z0-9_-]+$")]
    languages: list[Language] = ["en"]
    active: bool = True

    @field_validator("languages")
    @classmethod
    def _some(cls, v: list[str]) -> list[str]:
        if not v:
            raise PydanticCustomError("no_language", "Choose at least one language")
        return list(dict.fromkeys(v))


# ---------------------------------------------------------------- helpers


@contextmanager
def plain() -> Iterator[None]:
    """What the database says no to, in the words of a page."""
    try:
        yield
    except psycopg.errors.UniqueViolation as e:
        raise Refused(409, "This is there already.", "Choose another name, or change the one that is there.", code="twice") from e
    except psycopg.errors.ForeignKeyViolation as e:
        raise Refused(409, "This is still in use.", "Remove or move what uses it first.", code="in_use") from e
    except (psycopg.errors.CheckViolation, psycopg.errors.InvalidDatetimeFormat, psycopg.errors.DatetimeFieldOverflow) as e:
        raise Refused(422, "A value is not possible.", code="wrong_value") from e


def _put(c: psycopg.Connection, table: str, values: dict, id: object = None, find: dict | None = None) -> tuple[str, State]:
    """A new row, or a change of the row with this id or with these values of `find`. Names of tables and columns come only from this file."""
    old = None
    if id is not None:
        old = c.execute(f"select * from {table} where id = %s", (str(id),)).fetchone()
        if not old:
            raise Refused(404, "This does not exist (any more).", code="no_row")
    elif find:
        old = c.execute(f"select * from {table} where " + " and ".join(f"{k} = %s" for k in find), list(find.values())).fetchone()
    if old is None:
        row = c.execute(f"insert into {table} (school_id, {', '.join(values)}) values (core.this_school(), {', '.join(['%s'] * len(values))}) returning id", list(values.values())).fetchone()
        return str(row["id"]), "new"
    if all(old[k] == v for k, v in values.items()):
        return str(old["id"]), "same"
    c.execute(f"update {table} set {', '.join(f'{k} = %s' for k in values)} where id = %s", [*values.values(), old["id"]])
    return str(old["id"]), "changed"


def by_uid(c: psycopg.Connection, table: str, typed: str) -> str:
    """The row of a U Avatar ID that a person typed."""
    uid = ids.tidy(typed)
    if not uid:
        raise Refused(422, f"{typed} is not a U Avatar ID.", code="bad_id")
    row = c.execute(f"select id from {table} where uid = %s", (uid,)).fetchone()
    if not row:
        raise Refused(404, f"There is no {uid} in this school.", code="no_id")
    return str(row["id"])


def worse(a: State, b: State) -> State:
    return "new" if "new" in (a, b) else "changed" if "changed" in (a, b) else "same"


def _exists(c: psycopg.Connection, sql: str, value: object, no: Refused) -> dict:
    row = c.execute(sql, (str(value),)).fetchone()
    if not row:
        raise no
    return row


def year_of(c: psycopg.Connection, class_id: object) -> dict:
    return _exists(c, "select id, year_id, grade, name from core.class where id = %s", class_id, Refused(404, "There is no such class.", code="no_class"))


def staff_member(c: psycopg.Connection, person_id: object, teacher: bool = False) -> dict:
    """An active member of the staff; with teacher=True one who teaches."""
    row = c.execute("""select p.id, p.shown_name from core.person p where p.id = %s and p.kind = 'staff' and p.left_on is null
                       and (not %s or exists (select from core.role r where r.person_id = p.id and r.role = 'teacher'))""", (str(person_id), teacher)).fetchone()
    if not row:
        raise Refused(404, "There is no such teacher.", code="no_teacher")
    return row


# ---------------------------------------------------------------- the school, years, subjects, curriculum


def save_school(c: psycopg.Connection, me: Person, s: SchoolIn) -> State:
    if not c.execute("select 1 from pg_timezone_names where name = %s", (s.time_zone,)).fetchone():
        raise Refused(422, f"{s.time_zone} is not a time zone.", "For example Asia/Jerusalem.", code="no_zone")
    old = c.execute("select name, language, time_zone from core.school where id = core.this_school()").fetchone()
    new = {"name": s.name, "language": s.language, "time_zone": s.time_zone}
    if old == new:
        return "same"
    c.execute("update core.school set name = %(name)s, language = %(language)s, time_zone = %(time_zone)s where id = core.this_school()", new)
    events.audit(c, me, "masters.settings_changed", "school", before=old, after=new)
    return "changed"


def save_year(c: psycopg.Connection, y: YearIn, id: object = None, match: bool = False) -> tuple[str, State]:
    return _put(c, "core.year", {"name": y.name, "starts_on": y.starts_on, "ends_on": y.ends_on}, id, {"name": y.name} if match else None)


def save_subject(c: psycopg.Connection, s: SubjectIn, id: object = None, match: bool = False) -> tuple[str, State]:
    return _put(c, "core.subject", {"code": s.code, "name": s.name}, id, {"code": s.code} if match else None)


# The names of the usual subjects in the languages of the pages, and their code: other parts of the platform know a subject by it.
CODES = {"maths": ("mathematics", "maths", "math", "מתמטיקה", "الرياضيات", "رياضيات"), "english": ("english", "אנגלית", "الإنجليزية", "اللغة الإنجليزية"), "hebrew": ("hebrew", "עברית", "العبرية", "اللغة العبرية"),
         "arabic": ("arabic", "ערבית", "العربية", "اللغة العربية"), "science": ("science", "מדעים", "العلوم"), "history": ("history", "היסטוריה", "التاريخ"), "geography": ("geography", "גיאוגרפיה", "الجغرافيا"),
         "physics": ("physics", "פיזיקה", "الفيزياء"), "chemistry": ("chemistry", "כימיה", "الكيمياء"), "biology": ("biology", "ביולוגיה", "الأحياء")}


def code_of(name: str) -> str:
    plain = name.casefold().strip()
    known = next((code for code, names in CODES.items() if plain in names), None)
    return known or re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:30] or "subject"


def free_code(c: psycopg.Connection, table: str, code: str, where: str = "true", values: tuple = ()) -> str:
    """This code, or with a number behind it when it is taken. A known subject is never made a second time: then the code stays, and the table says no."""
    taken = {r["code"] for r in c.execute(f"select code from {table} where {where}", values).fetchall()}
    if code not in taken or (table == "core.subject" and code in CODES):
        return code
    return next(f"{code}_{n}" for n in range(2, 1000) if f"{code}_{n}" not in taken)


def with_code(c: psycopg.Connection, t: TopicNew) -> TopicIn:
    subject = _exists(c, "select id, code from core.subject where id = %s", t.subject_id, Refused(404, "There is no such subject.", code="no_subject"))
    last = c.execute("select coalesce(max(place), 0) as n from masters.topic where subject_id = %s and grade = %s", (str(t.subject_id), t.grade)).fetchone()["n"]
    front = re.sub(r"[^a-z0-9]+", "_", subject["code"].casefold()).strip("_") or "subject"
    words = re.sub(r"[^a-z0-9]+", "_", t.name.casefold()).strip("_")[:36].strip("_")
    code = t.code or free_code(c, "masters.topic", f"{front}.{words or f'g{t.grade}_{last + 1}'}")
    return TopicIn(subject_id=t.subject_id, grade=t.grade, code=code, name=t.name, place=min(last + 1, 999) if t.place is None else t.place)


def save_topic(c: psycopg.Connection, t: TopicIn, id: object = None, match: bool = False) -> tuple[str, State]:
    _exists(c, "select id from core.subject where id = %s", t.subject_id, Refused(404, "There is no such subject.", code="no_subject"))
    values = {"subject_id": t.subject_id, "grade": t.grade, "code": t.code, "name": t.name, "place": t.place}
    return _put(c, "masters.topic", values, id, {"subject_id": t.subject_id, "grade": t.grade, "code": t.code} if match else None)


# ---------------------------------------------------------------- classes, teachers of a class, timetable


def save_class(c: psycopg.Connection, k: ClassIn, id: object = None, match: bool = False) -> tuple[str, State]:
    _exists(c, "select id from core.year where id = %s", k.year_id, Refused(404, "There is no such school year.", code="no_year"))
    if k.in_charge:
        staff_member(c, k.in_charge)
    values = {"name": k.name, "grade": k.grade, "year_id": k.year_id, "in_charge": k.in_charge}
    if id is not None and str(year_of(c, id)["year_id"]) != str(k.year_id):
        _may_move(c, id, k.year_id)
    return _put(c, "core.class", values, id, {"year_id": k.year_id, "name": k.name} if match else None)


def _may_move(c: psycopg.Connection, class_id: object, year_id: object) -> None:
    """A class that goes into another school year takes its students and its week with it: neither may then be twice in that year."""
    twice = c.execute("""select p.given_name || ' ' || p.family_name as name, k.name as other from core.class_student s join core.person p on p.id = s.person_id
                         join core.class_student t on t.person_id = s.person_id and t.class_id <> s.class_id join core.class k on k.id = t.class_id
                         where s.class_id = %s and k.year_id = %s limit 1""", (str(class_id), str(year_id))).fetchone()
    if twice:
        raise Refused(409, f"{twice['name']} is already in {twice['other']} of that school year.", "Take the student out of one of the two classes first.", code="student_twice")
    for lesson in c.execute("select weekday, starts, minutes, person_id from core.slot where class_id = %s", (str(class_id),)).fetchall():
        _clash(c, class_id, year_id, lesson["weekday"], lesson["starts"], lesson["minutes"], lesson["person_id"], but=None, others_only=True)


def _clash(c: psycopg.Connection, class_id: object, year_id: object, day: int, starts: time, minutes: int, person: object, but: object, others_only: bool = False) -> None:
    """No class and no teacher has two lessons at once in one school year. Minutes of the day, so that a lesson until midnight is checked too."""
    clash = c.execute("""select k.name as class_name, p.shown_name as teacher, to_char(s.starts, 'HH24:MI') as starts, s.class_id = %(class)s as same_class
                         from core.slot s join core.class k on k.id = s.class_id left join core.person p on p.id = s.person_id
                         where s.weekday = %(day)s and s.id is distinct from %(id)s::uuid and k.year_id = %(year)s
                           and ((s.class_id = %(class)s and not %(others)s) or (%(person)s::uuid is not null and s.person_id = %(person)s::uuid and s.class_id <> %(class)s)
                                or (%(person)s::uuid is not null and s.person_id = %(person)s::uuid and not %(others)s))
                           and extract(epoch from s.starts) / 60 < extract(epoch from %(starts)s::time) / 60 + %(minutes)s
                           and extract(epoch from %(starts)s::time) / 60 < extract(epoch from s.starts) / 60 + s.minutes
                         order by s.starts limit 1""",
                      {"class": str(class_id), "year": str(year_id), "day": day, "id": str(but) if but else None, "person": str(person) if person else None,
                       "starts": starts, "minutes": minutes, "others": others_only}).fetchone()
    if clash:
        who = clash["class_name"] if clash["same_class"] else f"{clash['teacher']} ({clash['class_name']})"
        raise Refused(409, f"At this time {who} has another lesson, from {clash['starts']}.", "Choose another time or another teacher.", code="clash")


def remove_class(c: psycopg.Connection, me: Person, id: object) -> None:
    row = year_of(c, id)
    used = c.execute("""select (select count(*) from core.class_student where class_id = %(id)s) as students, (select count(*) from core.session where class_id = %(id)s) as sessions""",
                     {"id": str(id)}).fetchone()
    if used["students"] or used["sessions"]:
        raise Refused(409, f"{row['name']} still has students or lessons.", "Move the students to another class first. A class with lessons stays, for its reports.", code="class_not_empty")
    c.execute("delete from core.class where id = %s", (str(id),))
    events.audit(c, me, "masters.class_deleted", str(id), name=row["name"])


def add_teaching(c: psycopg.Connection, t: TeachIn) -> tuple[str, State]:
    year_of(c, t.class_id)
    _exists(c, "select id from core.subject where id = %s", t.subject_id, Refused(404, "There is no such subject.", code="no_subject"))
    staff_member(c, t.person_id, teacher=True)
    row = c.execute("select id from core.teaches where class_id = %s and subject_id = %s and person_id = %s and during is null", (str(t.class_id), str(t.subject_id), str(t.person_id))).fetchone()
    if row:
        return str(row["id"]), "same"
    row = c.execute("insert into core.teaches (school_id, class_id, subject_id, person_id) values (core.this_school(), %s, %s, %s) returning id",
                    (str(t.class_id), str(t.subject_id), str(t.person_id))).fetchone()
    return str(row["id"]), "new"


def save_slot(c: psycopg.Connection, s: SlotIn, id: object = None, match: bool = False) -> tuple[str, State]:
    year_of(c, s.class_id)
    _exists(c, "select id from core.subject where id = %s", s.subject_id, Refused(404, "There is no such subject.", code="no_subject"))
    if s.person_id:
        staff_member(c, s.person_id, teacher=True)
    found = None
    if match and id is None:
        row = c.execute("select id from core.slot where class_id = %s and weekday = %s and starts = %s", (str(s.class_id), s.weekday, s.starts)).fetchone()
        found = row and row["id"]
    _clash(c, s.class_id, year_of(c, s.class_id)["year_id"], s.weekday, s.starts, s.minutes, s.person_id, but=id or found)
    values = {"class_id": s.class_id, "subject_id": s.subject_id, "person_id": s.person_id, "weekday": s.weekday, "starts": s.starts, "minutes": s.minutes}
    done = _put(c, "core.slot", values, id or found)
    if s.person_id:  # who has a lesson in a class teaches its subject there
        add_teaching(c, TeachIn(class_id=s.class_id, subject_id=s.subject_id, person_id=s.person_id))
    return done


# ---------------------------------------------------------------- people


def alike(c: psycopg.Connection, kind: str, given: str, family: str, but: object = None) -> list[dict]:
    """People of this kind with the same name: perhaps the same person twice."""
    return c.execute("""select p.id, p.uid, p.shown_name, p.given_name, p.family_name, p.email, p.left_on,
                               (select k.name from core.class_student s join core.class k on k.id = s.class_id join core.year y on y.id = k.year_id
                                where s.person_id = p.id order by y.starts_on desc limit 1) as class_name
                        from core.person p where p.kind = %s and lower(p.given_name) = lower(%s) and lower(p.family_name) = lower(%s) and p.id is distinct from %s::uuid
                        order by p.uid""", (kind, given.strip(), family.strip(), str(but) if but else None)).fetchall()


def _person(c: psycopg.Connection, kind: str, p: PersonIn, id: object, shown: str) -> tuple[str, State]:
    if id is not None:
        row = c.execute("select kind from core.person where id = %s", (str(id),)).fetchone()
        if not row or row["kind"] != kind:
            raise Refused(404, "This person does not exist.", code="no_person")
    elif not p.confirmed and (twins := alike(c, kind, p.given_name, p.family_name)):
        raise Refused(409, f"{p.given_name} {p.family_name} is there already ({twins[0]['uid']}).", "Check the list. If it is another person with the same name, save again.", code="maybe_twice")
    if p.email and (taken := c.execute("select uid, shown_name from core.person where lower(email) = lower(%s) and left_on is null and id is distinct from %s::uuid",
                                       (p.email, str(id) if id else None)).fetchone()):
        raise Refused(409, f"The e-mail {p.email} belongs to {taken['shown_name']} ({taken['uid']}).", code="email_taken")
    values = {"given_name": p.given_name, "family_name": p.family_name, "shown_name": p.shown_name or shown, "language": p.language, "email": p.email or None}
    return _put(c, "core.person", ({"kind": kind} if id is None else {}) | values, id)


def _role(c: psycopg.Connection, me: Person, person_id: str, wanted: dict[str, str]) -> bool:
    """Sets the roles of a person exactly: {role: position}. A change of rights goes into the audit log."""
    have = {r["role"]: r["position"] for r in c.execute("select role, position from core.role where person_id = %s", (person_id,)).fetchall()}
    if have == wanted:
        return False
    if person_id == me.id and "school_admin" in have and "school_admin" not in wanted:
        raise Refused(409, "You cannot take your own rights as administrator.", "Another administrator can do that.", code="own_rights")
    if me.school_id and "school_admin" in {*have, *wanted} and not offers.ask("um.whole", me, stand_in=True):
        raise Refused(403, "You do not have the right for this.", "Ask the administrator of your school.", code="no_right")
    c.execute("delete from core.role where person_id = %s and role <> all(%s)", (person_id, list(wanted)))
    if "school_admin" in have and "school_admin" not in wanted:
        offers.ask("um.drop_duty", c, person_id, stand_in=None)
    for role, position in wanted.items():
        c.execute("""insert into core.role (person_id, school_id, role, position) values (%s, core.this_school(), %s, %s)
                     on conflict (person_id, role) do update set position = excluded.position""", (person_id, role, position))
    events.audit(c, me, "masters.rights_changed" if have else "masters.rights_given", person_id, before=have, after=wanted)
    _admins_left(c)
    return True


def _admins_left(c: psycopg.Connection) -> None:
    if not offers.ask("um.whole_office", c, stand_in=True):
        raise Refused(409, "The school needs at least one administrator.", code="last_admin")
    if not c.execute("select 1 from core.role r join core.person p on p.id = r.person_id where r.role = 'school_admin' and p.left_on is null limit 1").fetchone():
        raise Refused(409, "The school needs at least one administrator.", code="last_admin")


def place_in_class(c: psycopg.Connection, student_id: str, class_id: object, seat: str = "") -> bool:
    """In this class, and in no other class of the same school year. True if something changed."""
    year = year_of(c, class_id)["year_id"]
    gone = c.execute("""delete from core.class_student where person_id = %s and class_id <> %s and class_id in (select id from core.class where year_id = %s)""",
                     (student_id, str(class_id), str(year))).rowcount
    row = c.execute("""insert into core.class_student (class_id, person_id, school_id, seat) values (%s, %s, core.this_school(), %s)
                       on conflict (class_id, person_id) do update set seat = excluded.seat where core.class_student.seat <> excluded.seat returning id""",
                    (str(class_id), student_id, seat)).fetchone()
    return bool(gone or row)


def _room_for_one(c: psycopg.Connection, me: Person) -> None:
    """One more student, or one who comes back: only when the licence has a place. Asked before the row is there, for the form, the list and the other programs alike."""
    no = offers.ask("licences.no_new_student", c, me.school_id, stand_in="")
    if no == "no_seats":
        raise Refused(409, "Every place of the licence is taken.", "Ask UAvatar for more places, or mark who has left the school.", code="no_seats")
    if no:
        raise Refused(403, "The licence of your school has ended, so no new student can be added. Nothing is lost.", "Ask UAvatar to go on.", code="licence_over")


def save_student(c: psycopg.Connection, me: Person, s: StudentIn, id: object = None) -> tuple[str, State]:
    if id is None:
        _room_for_one(c, me)
    who, state = _person(c, "student", s, id, s.given_name)
    if s.since and c.execute("update core.person set since = %s where id = %s and since <> %s", (s.since, who, s.since)).rowcount:
        state = worse(state, "changed")
    if state == "new":
        c.execute("insert into core.role (person_id, school_id, role) values (%s, core.this_school(), 'student')", (who,))
    if s.class_id and place_in_class(c, who, s.class_id, s.seat):
        state = worse(state, "changed")
    return who, state


def save_staff(c: psycopg.Connection, me: Person, s: StaffIn, id: object = None) -> tuple[str, State]:
    who, state = _person(c, "staff", s, id, f"{s.given_name} {s.family_name}".strip())
    wanted = {s.rights: s.position}
    if s.rights == "school_admin" and s.also_teaches:
        wanted["teacher"] = ""
    if _role(c, me, who, wanted):
        state = worse(state, "changed")
    hr = {"job_title": s.job_title, "phone": s.phone, "started_on": s.started_on}
    old = c.execute("select job_title, phone, started_on from masters.staff where person_id = %s", (who,)).fetchone()
    if old != hr and (old or any(hr.values())):
        c.execute("""insert into masters.staff (school_id, person_id, job_title, phone, started_on) values (core.this_school(), %(who)s, %(job_title)s, %(phone)s, %(started_on)s)
                     on conflict (person_id) do update set job_title = excluded.job_title, phone = excluded.phone, started_on = excluded.started_on""", hr | {"who": who})
        state = worse(state, "changed")
    return who, state


def save_guardian(c: psycopg.Connection, me: Person, g: GuardianIn, id: object = None) -> tuple[str, State]:
    who, state = _person(c, "guardian", g, id, f"{g.given_name} {g.family_name}".strip())
    children = [str(k) for k in dict.fromkeys(g.children)]
    for child in children:
        _exists(c, "select id from core.person where id = %s and kind = 'student'", child, Refused(404, "There is no such student.", code="no_student"))
    have = {str(r["student_id"]) for r in c.execute("select student_id from core.guardian_of where guardian_id = %s", (who,)).fetchall()}
    if have != set(children):
        c.execute("delete from core.guardian_of where guardian_id = %s and student_id <> all(%s::uuid[])", (who, children))
        for child in children:
            c.execute("insert into core.guardian_of (guardian_id, student_id, school_id) values (%s, %s, core.this_school()) on conflict do nothing", (who, child))
        if state != "new":
            events.audit(c, me, "masters.guardian_changed", who, before=sorted(have), after=sorted(children))
        state = worse(state, "changed")
    if _role(c, me, who, {"guardian": "trustee" if g.trustee else ""}):
        state = worse(state, "changed")
    return who, state


def leave(c: psycopg.Connection, me: Person, id: object, on: date | None) -> State:
    """on: the day this person left; None: back again. Nobody is deleted: marks stay readable for the school, and who left can no longer sign in."""
    row = _exists(c, "select id, kind, left_on, email from core.person where id = %s", id, Refused(404, "This person does not exist.", code="no_person"))
    if row["left_on"] == on:
        return "same"
    if on and str(id) == me.id:
        raise Refused(409, "You cannot mark yourself as gone.", "Another administrator can do that.", code="own_rights")
    if on is None and row["email"] and c.execute("select 1 from core.person where lower(email) = lower(%s) and left_on is null and id <> %s", (row["email"], str(id))).fetchone():
        raise Refused(409, f"The e-mail {row['email']} belongs to somebody else now.", code="email_taken")
    if on is None and row["kind"] == "student":
        _room_for_one(c, me)
    c.execute("update core.person set left_on = %s where id = %s", (on, str(id)))
    _admins_left(c)
    events.audit(c, me, "masters.person_left" if on else "masters.person_back", str(id), on=on.isoformat() if on else None)
    return "changed"


# ---------------------------------------------------------------- devices and avatars


def save_device(c: psycopg.Connection, me: Person, d: DeviceIn, id: object = None, match: bool = False) -> tuple[str, State]:
    done = _put(c, "core.device", {"name": d.name, "kind": d.kind, "blocked": d.blocked}, id, {"name": d.name} if match else None)
    if done[1] == "changed":
        events.audit(c, me, "masters.device_changed", done[0], blocked=d.blocked)
    return done


def save_avatar(c: psycopg.Connection, me: Person, a: AvatarIn, id: object = None, match: bool = False) -> tuple[str, State]:
    """Name, languages and whether the school uses it. What it knows is decided only by the knowledge admin of UAvatar (module 4): never here.
    The name in the Avatar Trainer is given once, when the avatar is added."""
    values = {"name": a.name, "languages": a.languages, "active": a.active}
    found = id
    if id is None and match:
        row = c.execute("select id from core.avatar where trainer_id = %s", (a.trainer_id,)).fetchone()
        found = row and row["id"]
    if id is not None and _exists(c, "select trainer_id from core.avatar where id = %s", id, Refused(404, "There is no such avatar.", code="no_avatar"))["trainer_id"] != a.trainer_id:
        raise Refused(409, "The name in the Avatar Trainer is given once and never changes.", "Add a new avatar for another one.", code="trainer_id_fixed", field="trainer_id")
    if found is None:
        values |= {"trainer_id": a.trainer_id, "made_by": me.id}
    done = _put(c, "core.avatar", values, found)
    if done[1] == "changed":
        events.audit(c, me, "masters.avatar_changed", done[0], active=a.active, languages=a.languages)
    return done
