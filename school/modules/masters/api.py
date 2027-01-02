"""The lists of a school (PDF 2.3, 7 and 15). Years, subjects, curriculum, classes with their teachers and students, the timetable, students, parents,
staff, devices and avatars, each with a form, and a whole school from one Excel file (excel.py).

Only the school's administrator (the office, the principal) calls these: a teacher sees no list that he may not change. The rows of other schools are behind
the wall of the database. What an avatar knows is shown, never changed: only UAvatar's knowledge admin decides it (CONTRACTS.md, section 5).
"""
from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from school import events
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import days, excel, guard, rooms, up
from . import store as s

router = APIRouter()
router.include_router(excel.router)
router.include_router(rooms.router)
router.include_router(days.router)
router.include_router(up.router)
ADMIN = ("school_admin",)


class Saved(BaseModel):
    id: str
    state: s.State


def _saved(c, me: Person, what: str, done: tuple[str, s.State]) -> Saved:
    """Every change is written into the audit log in the same transaction: who, what, which row."""
    if done[1] != "same":
        events.audit(c, me, f"masters.{what}_{'added' if done[1] == 'new' else 'changed'}", done[0])
    return Saved(id=done[0], state=done[1])


class Left(BaseModel):
    on: date | None = None  # None: back again


class Place(s.In):
    person_id: UUID
    seat: str = ""


# ---------------------------------------------------------------- overview and school


@router.get("/summary")
def summary(me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c:
        counts = c.execute("""select (select count(*) from core.year) as years, (select count(*) from core.subject) as subjects, (select count(*) from masters.topic) as topics,
            (select count(*) from core.class) as classes, (select count(*) from core.slot) as slots, (select count(*) from core.device) as devices, (select count(*) from core.avatar) as avatars,
            (select count(*) from core.person where kind = 'student' and left_on is null) as students, (select count(*) from core.person where kind = 'guardian' and left_on is null) as parents,
            (select count(*) from core.person where kind = 'staff' and left_on is null) as staff""").fetchone()
        school = c.execute("select uid, name, country, language, time_zone from core.school").fetchone()
        return {"school": school, "counts": counts, "practice": practice()}


@router.get("/school")
def school(me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c:
        return c.execute("select uid, name, country, language, time_zone from core.school").fetchone()


@router.patch("/school")
def change_school(new: s.SchoolIn, me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c, s.plain():
        return {"state": s.save_school(c, me, new)}


@router.get("/zones")
def zones(me: Person = need(*ADMIN)) -> list[str]:
    with s.school(me) as c:
        return [r["name"] for r in c.execute("select name from pg_timezone_names where name ~ '^(Africa|America|Asia|Atlantic|Australia|Europe|Indian|Pacific)/' order by name").fetchall()]


# ---------------------------------------------------------------- years, subjects, curriculum


@router.get("/years")
def years(me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return c.execute("""select y.id, y.name, y.starts_on, y.ends_on, (select count(*) from core.class k where k.year_id = y.id) as classes,
                                   current_date between y.starts_on and y.ends_on as now from core.year y order by y.starts_on desc""").fetchall()


@router.post("/years", status_code=201)
def add_year(new: s.YearIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "year", s.save_year(c, new))


@router.patch("/years/{id}")
def change_year(id: UUID, new: s.YearIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "year", s.save_year(c, new, id))


@router.delete("/years/{id}", status_code=204)
def remove_year(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c, s.plain():
        if not c.execute("delete from core.year where id = %s", (id,)).rowcount:
            raise Refused(404, "This school year does not exist.", code="no_year")
        events.audit(c, me, "masters.year_deleted", str(id))


@router.get("/subjects")
def subjects(me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return c.execute("""select b.id, b.code, b.name, (select count(*) from masters.topic t where t.subject_id = b.id) as topics,
                                   (select count(distinct t.person_id) from core.teaches t where t.subject_id = b.id) as teachers from core.subject b order by b.name""").fetchall()


@router.post("/subjects", status_code=201)
def add_subject(new: s.SubjectNew, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "subject", s.save_subject(c, s.SubjectIn(name=new.name, code=new.code or s.free_code(c, "core.subject", s.code_of(new.name)))))


@router.patch("/subjects/{id}")
def change_subject(id: UUID, new: s.SubjectIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "subject", s.save_subject(c, new, id))


@router.delete("/subjects/{id}", status_code=204)
def remove_subject(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c, s.plain():
        if not c.execute("delete from core.subject where id = %s", (id,)).rowcount:
            raise Refused(404, "This subject does not exist.", code="no_subject")
        events.audit(c, me, "masters.subject_deleted", str(id))


@router.get("/topics")
def topics(subject_id: UUID | None = None, me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return c.execute("""select t.id, t.subject_id, b.name as subject, t.grade, t.code, t.name, t.place from masters.topic t join core.subject b on b.id = t.subject_id
                            where %(subject)s::uuid is null or t.subject_id = %(subject)s::uuid order by b.name, t.grade, t.place, t.code""", {"subject": subject_id}).fetchall()


@router.post("/topics", status_code=201)
def add_topic(new: s.TopicNew, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "topic", s.save_topic(c, s.with_code(c, new)))


@router.patch("/topics/{id}")
def change_topic(id: UUID, new: s.TopicIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "topic", s.save_topic(c, new, id))


@router.delete("/topics/{id}", status_code=204)
def remove_topic(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c:
        if not c.execute("delete from masters.topic where id = %s", (id,)).rowcount:
            raise Refused(404, "This topic does not exist.", code="no_row")
        events.audit(c, me, "masters.topic_deleted", str(id))


# ---------------------------------------------------------------- classes


CLASSES = """select k.id, k.uid, k.name, k.grade, k.year_id, y.name as year, k.in_charge, p.shown_name as in_charge_name,
                    (select count(*) from core.class_student s join core.person q on q.id = s.person_id where s.class_id = k.id and q.left_on is null) as students,
                    (select count(*) from core.slot l where l.class_id = k.id) as slots,
                    coalesce((select array_agg(distinct b.name) from core.teaches t join core.subject b on b.id = t.subject_id where t.class_id = k.id), '{}') as subjects,
                    y.id = masters.this_year() as now
             from core.class k join core.year y on y.id = k.year_id left join core.person p on p.id = k.in_charge"""


@router.get("/classes")
def classes(me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return c.execute(f"{CLASSES} order by y.starts_on desc, k.grade, k.name").fetchall()


@router.get("/classes/{id}")
def one_class(id: UUID, me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c:
        found = c.execute(f"{CLASSES} where k.id = %s", (id,)).fetchone()
        if not found:
            raise Refused(404, "There is no such class.", code="no_class")
        found["students_list"] = c.execute("""select p.id, p.uid, p.given_name, p.family_name, p.shown_name, s.seat, p.left_on from core.class_student s join core.person p on p.id = s.person_id
                                              where s.class_id = %s order by p.left_on nulls first, p.family_name, p.given_name""", (id,)).fetchall()
        found["teaching"] = c.execute("""select t.id, t.subject_id, b.name as subject, t.person_id, p.shown_name as teacher from core.teaches t join core.subject b on b.id = t.subject_id
                                         join core.person p on p.id = t.person_id where t.class_id = %s and t.during is null order by b.name, p.shown_name""", (id,)).fetchall()
        found["timetable"] = _slots(c, id)
        return found


@router.post("/classes", status_code=201)
def add_class(new: s.ClassIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "class", s.save_class(c, new))


@router.patch("/classes/{id}")
def change_class(id: UUID, new: s.ClassIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        s.year_of(c, id)
        return _saved(c, me, "class", s.save_class(c, new, id))


@router.delete("/classes/{id}", status_code=204)
def remove_class(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c, s.plain():
        s.remove_class(c, me, id)


@router.post("/classes/{id}/students", status_code=201)
def add_to_class(id: UUID, place: Place, me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c, s.plain():
        if not c.execute("select 1 from core.person where id = %s and kind = 'student'", (place.person_id,)).fetchone():
            raise Refused(404, "There is no such student.", code="no_student")
        changed = s.place_in_class(c, str(place.person_id), id, place.seat)
        if changed:
            events.audit(c, me, "masters.student_placed", str(place.person_id), class_id=str(id), seat=place.seat)
        return {"changed": changed}


@router.delete("/classes/{id}/students/{person_id}", status_code=204)
def remove_from_class(id: UUID, person_id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c:
        if not c.execute("delete from core.class_student where class_id = %s and person_id = %s", (id, person_id)).rowcount:
            raise Refused(404, "This student is not in this class.", code="no_student")
        events.audit(c, me, "masters.student_unplaced", str(person_id), class_id=str(id))


@router.get("/teaching")
def teaching(me: Person = need(*ADMIN)) -> list[dict]:
    """Who teaches what in which class, for the whole school: the page of the teachers shows all of them at once."""
    with s.school(me) as c:
        return c.execute("""select t.id, t.class_id, k.name as class_name, t.subject_id, b.name as subject, t.person_id, p.shown_name as teacher
                            from core.teaches t join core.class k on k.id = t.class_id join core.subject b on b.id = t.subject_id join core.person p on p.id = t.person_id
                            where p.left_on is null and t.during is null order by k.grade, k.name, b.name, p.shown_name""").fetchall()


@router.post("/teaching", status_code=201)
def add_teaching(new: s.TeachIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "teaching", s.add_teaching(c, new))


@router.delete("/teaching/{id}", status_code=204)
def remove_teaching(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c:
        if not c.execute("delete from core.teaches where id = %s", (id,)).rowcount:
            raise Refused(404, "This does not exist (any more).", code="no_row")
        events.audit(c, me, "masters.teaching_deleted", str(id))


# ---------------------------------------------------------------- timetable


def _slots(c, class_id: object = None, person_id: object = None) -> list[dict]:
    return c.execute("""select l.id, l.class_id, k.name as class_name, l.subject_id, b.name as subject, l.person_id, p.shown_name as teacher, l.weekday, l.starts, l.minutes
                        from core.slot l join core.class k on k.id = l.class_id join core.subject b on b.id = l.subject_id left join core.person p on p.id = l.person_id
                        where (%(class)s::uuid is null or l.class_id = %(class)s::uuid) and (%(person)s::uuid is null or l.person_id = %(person)s::uuid)
                        order by l.weekday, l.starts, k.name""", {"class": class_id, "person": person_id}).fetchall()


@router.get("/slots")
def slots(class_id: UUID | None = None, person_id: UUID | None = None, me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return _slots(c, class_id, person_id)


@router.post("/slots", status_code=201)
def add_slot(new: s.SlotIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "lesson", s.save_slot(c, new))


@router.patch("/slots/{id}")
def change_slot(id: UUID, new: s.SlotIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "lesson", s.save_slot(c, new, id))


@router.delete("/slots/{id}", status_code=204)
def remove_slot(id: UUID, me: Person = need(*ADMIN)) -> None:
    with s.school(me) as c:
        if not c.execute("delete from core.slot where id = %s", (id,)).rowcount:
            raise Refused(404, "This does not exist (any more).", code="no_row")
        events.audit(c, me, "masters.lesson_deleted", str(id))


# ---------------------------------------------------------------- people


PEOPLE = """select p.id, p.uid, p.kind, p.given_name, p.family_name, p.shown_name, p.language, p.email, p.since, p.left_on,
                   coalesce((select array_agg(r.role order by r.role) from core.role r where r.person_id = p.id), '{}') as roles,
                   coalesce((select max(r.position) from core.role r where r.person_id = p.id), '') as position,
                   k.id as class_id, k.name as class_name, k.seat"""
NEWEST_CLASS = """left join lateral (select k.id, k.name, s.seat from core.class_student s join core.class k on k.id = s.class_id join core.year y on y.id = k.year_id
                                     where s.person_id = p.id order by y.starts_on desc limit 1) k on true"""


def people(c, kind: str, left: bool, id: object = None) -> list[dict]:
    rows = c.execute(f"""{PEOPLE}, h.job_title, h.phone, h.started_on,
                            coalesce((select json_agg(json_build_object('id', q.id, 'uid', q.uid, 'name', q.given_name || ' ' || q.family_name) order by q.given_name)
                                      from core.guardian_of g join core.person q on q.id = g.student_id where g.guardian_id = p.id), '[]') as children,
                            coalesce((select json_agg(json_build_object('id', q.id, 'uid', q.uid, 'name', q.given_name || ' ' || q.family_name) order by q.given_name)
                                      from core.guardian_of g join core.person q on q.id = g.guardian_id where g.student_id = p.id), '[]') as guardians,
                            coalesce((select array_agg(distinct x.name) from core.class x where x.in_charge = p.id), '{{}}') as in_charge_of,
                            (select count(*) from core.teaches t where t.person_id = p.id and t.during is null) as teaching
                         from core.person p {NEWEST_CLASS} left join masters.staff h on h.person_id = p.id
                         where p.kind = %(kind)s and (%(id)s::uuid is null or p.id = %(id)s::uuid) and (p.left_on is not null) = %(left)s
                         order by p.family_name, p.given_name""", {"kind": kind, "left": left, "id": str(id) if id else None}).fetchall()
    return rows


KINDS = {"students": "student", "staff": "staff", "parents": "guardian"}


def _kind(list_name: str) -> str:
    if list_name not in KINDS:
        raise Refused(404, "There is no such list.", code="no_call")
    return KINDS[list_name]


@router.get("/people/{list_name}")
def list_people(list_name: str, left: bool = False, me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return people(c, _kind(list_name), left)


@router.get("/alike")
def look_alike(kind: str, given_name: str, family_name: str = "", but: UUID | None = None, me: Person = need(*ADMIN)) -> list[dict]:
    try:
        s.no_nul([kind, given_name, family_name])
    except ValueError as e:  # PydanticCustomError is a ValueError
        raise Refused(422, "A text holds an invisible character.", code="hidden_character") from e
    with s.school(me) as c:
        return s.alike(c, kind, given_name, family_name, but)


@router.post("/people/students", status_code=201)
def add_student(new: s.StudentIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "student", s.save_student(c, me, new))


@router.patch("/people/students/{id}")
def change_student(id: UUID, new: s.StudentIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "student", s.save_student(c, me, new, id))


@router.post("/people/staff", status_code=201)
def add_staff(new: s.StaffIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "staff", s.save_staff(c, me, new))


@router.patch("/people/staff/{id}")
def change_staff(id: UUID, new: s.StaffIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "staff", s.save_staff(c, me, new, id))


@router.post("/people/parents", status_code=201)
def add_parent(new: s.GuardianIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "parent", s.save_guardian(c, me, new))


@router.patch("/people/parents/{id}")
def change_parent(id: UUID, new: s.GuardianIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "parent", s.save_guardian(c, me, new, id))


@router.post("/people/{id}/left")
def left(id: UUID, when: Left, me: Person = need(*ADMIN)) -> dict:
    with s.school(me) as c, s.plain():
        return {"state": s.leave(c, me, id, when.on)}


# ---------------------------------------------------------------- devices and avatars


@router.get("/devices")
def devices(me: Person = need(*ADMIN)) -> list[dict]:
    with s.school(me) as c:
        return c.execute("select id, uid, name, kind, blocked, last_seen from core.device order by name").fetchall()


@router.post("/devices", status_code=201)
def add_device(new: s.DeviceIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "device", s.save_device(c, me, new))


@router.patch("/devices/{id}")
def change_device(id: UUID, new: s.DeviceIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "device", s.save_device(c, me, new, id))


@router.get("/avatars")
def avatars(me: Person = need(*ADMIN)) -> list[dict]:
    """Name, languages, whether the school uses it, and who made it. What it knows comes from the knowledge admin (module 4), only to be read here."""
    with s.school(me) as c:
        rows = c.execute("""select a.id, a.uid, a.name, a.trainer_id, a.languages, a.active, a.made_by, p.shown_name as made_by_name,
                                   (select count(*) from core.session x where x.avatar_id = a.id) as sessions
                            from core.avatar a left join core.person p on p.id = a.made_by order by a.name""").fetchall()
        for row in rows:
            row["knows"] = _knows(c, str(row["id"]))
        return rows


def _knows(c, avatar_id: str) -> list[dict] | None:
    """Only to show it. None: module 4 does not tell it yet. A missing list never stops the page of the avatars."""
    try:
        return ask("knowledge.sets", c, avatar_id, stand_in=None)
    except RuntimeError:
        return None


class Guard(BaseModel):
    """What one avatar may teach in this school. An empty list: no limit."""
    subjects: list[str] = Field([], max_length=30)
    grades: list[Annotated[int, Field(ge=1, le=12)]] = Field([], max_length=12)
    languages: list[Language] = []
    not_topics: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]] = Field([], max_length=40)


class GuardTry(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language: Language = "en"


def _avatar(c, id: UUID) -> None:
    if not c.execute("select 1 from core.avatar where id = %s", (id,)).fetchone():
        raise Refused(404, "There is no such avatar.", code="no_avatar")


@router.get("/avatars/{id}/guard")
def guard_of(id: UUID, me: Person = need(*ADMIN)) -> Guard:
    with s.school(me) as c:
        _avatar(c, id)
        return Guard(**guard.settings(c, id))


@router.put("/avatars/{id}/guard")
def set_guard(id: UUID, new: Guard, me: Person = need(*ADMIN)) -> Guard:
    """It counts from the next question on. What no avatar ever does (guard.json) cannot be switched off here."""
    with s.school(me) as c:
        _avatar(c, id)
        known = {r["code"] for r in c.execute("select code from core.subject").fetchall()}
        if wrong := [x for x in new.subjects if x not in known]:
            raise Refused(422, f"There is no subject {wrong[0]}.", "Choose subjects of your school.", code="no_subject")
        kept = {k: list(dict.fromkeys(v)) for k, v in new.model_dump().items()}
        c.execute("""insert into masters.guard (school_id, avatar_id, subjects, grades, languages, not_topics) values (%s, %s, %s, %s, %s, %s)
                     on conflict (avatar_id) do update set subjects = excluded.subjects, grades = excluded.grades, languages = excluded.languages, not_topics = excluded.not_topics""",
                  (me.school_id, id, kept["subjects"], kept["grades"], kept["languages"], kept["not_topics"]))
        events.audit(c, me, "masters.guard_changed", str(id), subjects=len(kept["subjects"]), grades=len(kept["grades"]), languages=kept["languages"], topics=len(kept["not_topics"]))
        return Guard(**kept)


@router.post("/avatars/{id}/guard/try")
def try_guard(id: UUID, what: GuardTry, me: Person = need(*ADMIN)) -> dict:
    """What he would say to this question: {"ok", "say", "why"}. Nothing is kept."""
    from .offers import allowed

    with s.school(me) as c:
        _avatar(c, id)
        return allowed(c, id, what.text, what.language)


@router.post("/avatars", status_code=201)
def add_avatar(new: s.AvatarIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "avatar", s.save_avatar(c, me, new))


@router.patch("/avatars/{id}")
def change_avatar(id: UUID, new: s.AvatarIn, me: Person = need(*ADMIN)) -> Saved:
    with s.school(me) as c, s.plain():
        return _saved(c, me, "avatar", s.save_avatar(c, me, new, id))

