"""The timetable on real dates: one lesson moved or cancelled, a teacher who is away and who stands in, holidays, and the terms of a year.

    GET    /masters/days?since=&until=      every lesson on these dates, as it really takes place, and the days without school
    PUT    /masters/slots/{id}/days/{day}   this lesson on this one date: cancelled, moved, or as always again
    GET    /masters/away                    who is away now or soon, and who stands in
    GET    /masters/away/look               what a teacher has to give in these days, and who is free then. Nothing is saved
    POST   /masters/away                    it is so: who stands in gets the rights of the class for these days, and no longer
    DELETE /masters/away/{id}               the teacher comes after all
    GET    /masters/calendar                the school years with their terms, and the days without school
    POST   /masters/free                    a holiday
    DELETE /masters/free/{id}
    PUT    /masters/years/{id}/terms        the terms of a year, all of them
    GET    /masters/changes                 a teacher: what is different in the own next two weeks

What takes place is worked out in the database (masters.planned), and so is the end of the rights of who stands in (core.teaches.during): no page and no clock has to think of it.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from school import events
from school.offers import ask, there
from school.people import Person, need
from school.problems import Refused

from . import store as s

router = APIRouter()
OFFICE = need("school_admin")
MOST = 62  # days that one call reads
AHEAD = 400  # days: nothing is planned for later
HAPPENS = ("usual", "moved", "cover")
SAID = {"cancel": "masters.day_cancelled", "move": "masters.day_moved", "usual": "masters.day_as_always"}  # the lines in the log
State = Literal["usual", "moved", "cover", "gone", "cancelled", "away", "free"]
NO_LESSON = Refused(404, "There is no such lesson on this day.", code="no_row")


class Lesson(BaseModel):
    day: date
    at: str
    minutes: int
    slot_id: UUID
    class_id: UUID
    class_name: str
    subject_id: UUID
    subject: str
    person_id: UUID | None
    teacher: str
    instead_of: str  # the teacher who is away
    state: State
    other_day: date | None  # moved: from where; gone: to where
    other_at: str


class Change(Lesson):
    mine: bool  # this teacher gives the lesson on that day


class FreeDay(BaseModel):
    day: date
    name: str  # "": between two terms


class Days(BaseModel):
    today: date
    clock: str
    lessons: list[Lesson]
    free: list[FreeDay]


class OneDay(s.In):
    what: Literal["cancel", "move", "usual"]
    to_day: date | None = None
    starts: time | None = None


class Group(BaseModel):
    class_id: UUID
    class_name: str
    subject_id: UUID
    subject: str
    lessons: int
    able: list[UUID]  # the teachers who have no lesson at any of these times, those who teach this subject somewhere first


class AwayLook(BaseModel):
    groups: list[Group]
    lessons: int


class Instead(s.In):
    class_id: UUID
    subject_id: UUID
    person_id: UUID | None  # None: these lessons do not take place


class AwayIn(s.In):
    person_id: UUID
    from_on: date
    until_on: date
    who: list[Instead] = Field(min_length=1, max_length=60)


class Away(BaseModel):
    id: UUID
    person_id: UUID
    name: str
    from_on: date
    until_on: date
    who: list[str]  # the names of those who stand in; "" for lessons that do not take place


class FreeIn(s.In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    from_on: date
    until_on: date

    @field_validator("until_on")
    @classmethod
    def _order(cls, v: date, info: ValidationInfo) -> date:
        first = info.data.get("from_on")
        if first and not first <= v < first + timedelta(days=200):
            raise PydanticCustomError("days_order", "The last day has to come after the first one, at most 200 days later")
        return v


class TermIn(s.In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    starts_on: date
    ends_on: date


class Free(FreeIn):
    id: UUID


class Year(BaseModel):
    id: UUID
    name: str
    starts_on: date
    ends_on: date
    now: bool
    classes: int
    terms: list[TermIn]


class Calendar(BaseModel):
    today: date
    years: list[Year]
    free: list[Free]  # those that are not over, and those of the year that runs


class Saved(BaseModel):
    id: UUID


# ---------------------------------------------------------------- what takes place


def today(c: psycopg.Connection) -> dict:
    return c.execute("select (now() at time zone time_zone)::date as today, to_char(now() at time zone time_zone, 'HH24:MI') as clock from core.school where id = core.this_school()").fetchone()


def _span(since: date, until: date, most: int = MOST) -> None:
    if not since <= until < since + timedelta(days=most):
        raise Refused(422, f"The last day has to come after the first one, at most {most} days later.", code="days_order", field="until_on")


def lessons(c: psycopg.Connection, since: date, until: date, *, person_id: object = None, class_id: object = None, subject_id: object = None, happens: bool = True) -> list[dict]:
    """The lessons of the timetable on these dates, with the names of a page. person_id: of this teacher, also those in which somebody else stands in when happens=False."""
    return c.execute("""select l.day, to_char(l.starts, 'HH24:MI') as at, l.minutes, l.slot_id, l.class_id, k.name as class_name, l.subject_id, b.name as subject, l.person_id, coalesce(p.shown_name, '') as teacher,
                               case when l.state in ('cover', 'away') then coalesce(r.shown_name, '') else '' end as instead_of, l.state, l.why, l.other_day, coalesce(to_char(l.other_starts, 'HH24:MI'), '') as other_at
                        from masters.planned(%(since)s, %(until)s) l join core.class k on k.id = l.class_id join core.subject b on b.id = l.subject_id
                             left join core.person p on p.id = l.person_id left join core.person r on r.id = l.regular_id
                        where (l.happens or not %(happens)s) and (%(class)s::uuid is null or l.class_id = %(class)s::uuid) and (%(subject)s::uuid is null or l.subject_id = %(subject)s::uuid)
                          and (%(person)s::uuid is null or l.person_id = %(person)s::uuid or (not %(happens)s and l.regular_id = %(person)s::uuid))
                        order by l.day, l.starts, k.grade, k.name""",
                     {"since": since, "until": until, "happens": happens, "person": person_id and str(person_id), "class": class_id and str(class_id), "subject": subject_id and str(subject_id)}).fetchall()


def free_days(c: psycopg.Connection, since: date, until: date) -> list[dict]:
    """The days without school: a holiday with its name, or "" for a day between the terms of the year."""
    return c.execute("""select d::date as day, coalesce(f.name, '') as name from generate_series(%(since)s::date, %(until)s::date, interval '1 day') d
                        left join lateral (select name from masters.free f where d::date between f.from_on and f.until_on order by from_on, id limit 1) f on true
                        where f.name is not null or exists (select from core.year y where d::date between y.starts_on and y.ends_on and exists (select from masters.term m where m.year_id = y.id)
                                                            and not exists (select from masters.term m where m.year_id = y.id and d::date between m.starts_on and m.ends_on)) order by 1""",
                     {"since": since, "until": until}).fetchall()


@router.get("/days")
def days(since: date, until: date, me: Person = OFFICE) -> Days:
    _span(since, until)
    with s.school(me) as c:
        return Days(**today(c), lessons=lessons(c, since, until, happens=False), free=free_days(c, since, until))


@router.get("/changes")
def changes(me: Person = need("teacher")) -> list[Change]:
    """What is not as every week in the next fourteen days of this teacher: own lessons that are moved, dropped or taken by somebody else, and those of others where this teacher stands in."""
    with s.school(me) as c:
        now = today(c)["today"]
        return [Change(**r, mine=str(r["person_id"]) == str(me.id)) for r in lessons(c, now, now + timedelta(days=13), person_id=me.id, happens=False) if r["state"] not in ("usual", "free")]


# ---------------------------------------------------------------- one lesson on one date


def _clash(c: psycopg.Connection, day: date, starts: time, minutes: int, class_id: object, person_id: object, but: object, of: date) -> None:
    """Neither the class nor the teacher has another lesson then, on this very date. but, of: the lesson itself, which belongs to the week of that day."""
    row = c.execute("""select k.name as class_name, coalesce(p.shown_name, '') as teacher, to_char(l.starts, 'HH24:MI') as starts, l.class_id = %(class)s as same_class
                       from masters.planned(%(day)s, %(day)s) l join core.class k on k.id = l.class_id left join core.person p on p.id = l.person_id
                       where l.happens and not (l.slot_id = %(but)s and coalesce(l.other_day, l.day) = %(of)s) and (l.class_id = %(class)s or l.person_id = %(person)s::uuid)
                         and l.starts < %(starts)s::time + make_interval(mins => %(minutes)s) and %(starts)s::time < l.starts + make_interval(mins => l.minutes) order by l.starts limit 1""",
                    {"day": day, "starts": starts, "minutes": minutes, "class": str(class_id), "person": person_id and str(person_id), "but": str(but), "of": of}).fetchone()
    if row:
        who = row["class_name"] if row["same_class"] else f"{row['teacher']} ({row['class_name']})"
        raise Refused(409, f"At this time {who} has another lesson, from {row['starts']}.", "Choose another time or another teacher.", code="clash")


def _moment(c: psycopg.Connection, day: date, at: time | str) -> datetime:
    return c.execute("select (%s::date + %s::time) at time zone time_zone as at from core.school where id = core.this_school()", (day, at)).fetchone()["at"]


def _with_ai(c: psycopg.Connection, class_id: object, subject_id: object, since: datetime, until: datetime, **how: object) -> None:
    """The lessons with the AI teacher that are planned between these moments (core.session, which only module 2 writes)."""
    if there("classroom.replan"):
        ask("classroom.replan", c, class_id, subject_id, since, until, stand_in=0, **how)


@router.put("/slots/{id}/days/{day}", status_code=204)
def one_day(id: UUID, day: date, new: OneDay, me: Person = OFFICE) -> None:
    with s.school(me) as c, s.plain():
        slot = c.execute("select id, class_id, subject_id, person_id, weekday, starts, minutes from core.slot where id = %s for update", (str(id),)).fetchone()
        now = today(c)["today"]
        if not slot or slot["weekday"] != day.isoweekday() or not now <= day <= now + timedelta(days=AHEAD):
            raise NO_LESSON
        was = c.execute("select kind, to_day, to_starts from masters.change where slot_id = %s and day = %s", (str(id), day)).fetchone()
        before = _moment(c, was["to_day"], was["to_starts"]) if was and was["kind"] == "moved" else _moment(c, day, slot["starts"])
        c.execute("delete from masters.change where slot_id = %s and day = %s", (str(id), day))
        usual = next((r for r in lessons(c, day, day, class_id=slot["class_id"], happens=False) if str(r["slot_id"]) == str(id) and r["state"] != "moved"), None)
        if not usual:
            raise NO_LESSON
        after: datetime | None = None
        if new.what == "usual":
            if usual["state"] in HAPPENS:
                _clash(c, day, slot["starts"], slot["minutes"], slot["class_id"], usual["person_id"], id, day)
                after = _moment(c, day, slot["starts"])
        elif new.what == "move":
            if not new.to_day or not new.starts or new.to_day < now or new.to_day > now + timedelta(days=AHEAD) or (new.to_day, new.starts) == (day, slot["starts"]):
                raise Refused(422, "Choose another day or hour, from today on.", code="wrong_day", field="to_day")
            if new.starts.hour * 60 + new.starts.minute + slot["minutes"] > 24 * 60:
                raise Refused(422, "The lesson has to end on the same day.", code="lesson_past_midnight", field="starts")
            c.execute("insert into masters.change (school_id, slot_id, day, kind, to_day, to_starts) values (core.this_school(), %s, %s, 'moved', %s, %s)", (str(id), day, new.to_day, new.starts))
            then = next((r for r in lessons(c, new.to_day, new.to_day, class_id=slot["class_id"], happens=False) if str(r["slot_id"]) == str(id) and r["other_day"] == day and r["state"] not in ("gone", "usual")), None)
            if not then or then["state"] == "free":
                raise Refused(409, "There is no school on that day.", "Choose another day.", code="no_school_day", field="to_day")
            _clash(c, new.to_day, new.starts, slot["minutes"], slot["class_id"], then["person_id"], id, day)
            after = _moment(c, new.to_day, new.starts)
        else:
            c.execute("insert into masters.change (school_id, slot_id, day, kind) values (core.this_school(), %s, %s, 'cancelled')", (str(id), day))
        # what the teacher has planned with the AI teacher for this hour goes along: to the new time, or away
        _with_ai(c, slot["class_id"], slot["subject_id"], before, before + timedelta(minutes=1), to=after, drop=after is None)
        last = new.to_day.isoformat() if new.what == "move" and new.to_day else day.isoformat()
        events.audit(c, me, SAID[new.what], str(id), since=day.isoformat(), until=last)


# ---------------------------------------------------------------- a teacher is away


def _groups(c: psycopg.Connection, person_id: object, since: date, until: date) -> list[Group]:
    """The classes and subjects that this teacher would teach on these dates, each with who could stand in: no other lesson at any of these times."""
    rows = c.execute("""with mine as (select l.day, l.starts, l.minutes, l.class_id, l.subject_id from masters.planned(%(since)s, %(until)s) l where l.regular_id = %(who)s and l.state in ('usual', 'moved')),
                             others as (select l.day, l.starts, l.minutes, l.person_id from masters.planned(%(since)s, %(until)s) l where l.happens and l.person_id <> %(who)s),
                             staff as (select p.id, p.shown_name from core.person p join core.role r on r.person_id = p.id and r.role = 'teacher' where p.kind = 'staff' and p.left_on is null and p.id <> %(who)s)
                        select m.class_id, k.name as class_name, m.subject_id, b.name as subject, count(*) as lessons,
                               array(select x.id from staff x where not exists (select from others o join mine n on n.class_id = m.class_id and n.subject_id = m.subject_id and n.day = o.day
                                                                                 and n.starts < o.starts + make_interval(mins => o.minutes) and o.starts < n.starts + make_interval(mins => n.minutes) where o.person_id = x.id)
                                     order by not exists (select from core.teaches t where t.person_id = x.id and t.subject_id = m.subject_id and t.during is null), x.shown_name) as able
                        from mine m join core.class k on k.id = m.class_id join core.subject b on b.id = m.subject_id group by 1, 2, 3, 4, k.grade order by k.grade, k.name, b.name""",
                     {"who": str(person_id), "since": since, "until": until}).fetchall()
    return [Group(**r) for r in rows]


@router.get("/away/look")
def away_look(person_id: UUID, from_on: date, until_on: date, me: Person = OFFICE) -> AwayLook:
    _span(from_on, until_on, 200)
    with s.school(me) as c:
        s.staff_member(c, person_id, teacher=True)
        groups = _groups(c, person_id, from_on, until_on)
        return AwayLook(groups=groups, lessons=sum(g.lessons for g in groups))


@router.get("/away")
def away(me: Person = OFFICE) -> list[Away]:
    with s.school(me) as c:
        return c.execute("""select v.away as id, v.instead_of as person_id, r.shown_name as name, v.from_on, v.until_on, array_agg(distinct coalesce(p.shown_name, '')) as who
                            from masters.cover v join core.person r on r.id = v.instead_of left join core.person p on p.id = v.person_id where v.until_on >= %s
                            group by 1, 2, 3, 4, 5 order by v.from_on, r.shown_name""", (today(c)["today"],)).fetchall()


@router.post("/away", status_code=201)
def add_away(new: AwayIn, me: Person = OFFICE) -> Saved:
    _span(new.from_on, new.until_on, 200)
    with s.school(me) as c, s.plain():
        now = today(c)["today"]
        if new.until_on < now or new.from_on > now + timedelta(days=AHEAD):
            raise Refused(422, "These days are over, or too far away.", code="wrong_day", field="from_on")
        s.staff_member(c, new.person_id, teacher=True)
        c.execute("select id from core.person where id = %s for update", (str(new.person_id),))  # two people of the office at the same moment: one after the other
        if c.execute("select 1 from masters.cover where instead_of = %s and from_on <= %s and until_on >= %s", (str(new.person_id), new.until_on, new.from_on)).fetchone():
            raise Refused(409, "For some of these days it is settled already who stands in.", "Take that back first, or choose other days.", code="away_twice")
        groups = {(g.class_id, g.subject_id): g for g in _groups(c, new.person_id, new.from_on, new.until_on)}
        said = {(w.class_id, w.subject_id): w.person_id for w in new.who}
        if set(groups) != set(said):
            raise Refused(409, "The timetable has changed in the meantime.", "Look at it again.", code="changed_meanwhile")
        for (klass, subject), person in said.items():
            if person:
                s.staff_member(c, person, teacher=True)
                if person not in groups[klass, subject].able:
                    raise Refused(409, "This teacher has another lesson at one of these times.", "Choose another teacher.", code="clash")
        id = uuid4()
        for (klass, subject), person in said.items():
            c.execute("insert into masters.cover (school_id, away, instead_of, class_id, subject_id, person_id, from_on, until_on) values (core.this_school(), %s, %s, %s, %s, %s, %s, %s)",
                      (id, str(new.person_id), klass, subject, person, new.from_on, new.until_on))
        _twice(c, [p for p in set(said.values()) if p], new.from_on, new.until_on)
        _replan(c, id)
        events.audit(c, me, "masters.teacher_away", str(new.person_id), since=new.from_on.isoformat(), until=new.until_on.isoformat(), number=len([p for p in said.values() if p]))
        return Saved(id=id)


def _twice(c: psycopg.Connection, people: list[UUID], since: date, until: date) -> None:
    """Two of the lessons that were just given to one teacher may lie at the same time."""
    if c.execute("""select 1 from masters.planned(%(since)s, %(until)s) a join masters.planned(%(since)s, %(until)s) b on b.person_id = a.person_id and b.day = a.day and (b.slot_id, b.starts) > (a.slot_id, a.starts)
                    where a.happens and b.happens and a.person_id = any(%(who)s) and a.starts < b.starts + make_interval(mins => b.minutes) and b.starts < a.starts + make_interval(mins => a.minutes) limit 1""",
                 {"since": since, "until": until, "who": people}).fetchone():
        raise Refused(409, "This teacher would have two lessons at the same time.", "Choose another teacher for one of them.", code="clash")


def _replan(c: psycopg.Connection, away: UUID, back: bool = False) -> None:
    """Lessons with the AI teacher that are planned already go to who stands in, and back again when the teacher comes after all."""
    for v in c.execute("""select v.class_id, v.subject_id, v.instead_of, v.person_id, v.from_on::timestamp at time zone z.time_zone as since, (v.until_on + 1)::timestamp at time zone z.time_zone as until
                          from masters.cover v join core.school z on z.id = v.school_id where v.away = %s and v.person_id is not null""", (away,)).fetchall():
        _with_ai(c, v["class_id"], v["subject_id"], v["since"], v["until"], teacher=v["instead_of"] if back else v["person_id"], of=v["person_id"] if back else v["instead_of"])


@router.delete("/away/{id}", status_code=204)
def no_away(id: UUID, me: Person = OFFICE) -> None:
    with s.school(me) as c:
        row = c.execute("select instead_of from masters.cover where away = %s limit 1", (id,)).fetchone()
        if not row:
            raise Refused(404, "This does not exist (any more).", code="no_row")
        _replan(c, id, back=True)
        c.execute("delete from masters.cover where away = %s", (id,))
        events.audit(c, me, "masters.teacher_back", str(row["instead_of"]))


# ---------------------------------------------------------------- holidays and terms


@router.get("/calendar")
def calendar(me: Person = OFFICE) -> Calendar:
    with s.school(me) as c:
        now = today(c)["today"]
        years = c.execute("""select y.id, y.name, y.starts_on, y.ends_on, %s between y.starts_on and y.ends_on as now, (select count(*) from core.class k where k.year_id = y.id) as classes,
                                    coalesce((select json_agg(json_build_object('name', t.name, 'starts_on', t.starts_on, 'ends_on', t.ends_on) order by t.starts_on) from masters.term t where t.year_id = y.id), '[]') as terms
                             from core.year y order by y.starts_on""", (now,)).fetchall()
        free = c.execute("""select id, name, from_on, until_on from masters.free f where until_on >= %(now)s or exists (select from core.year y where %(now)s between y.starts_on and y.ends_on and f.from_on >= y.starts_on)
                            order by from_on, name""", {"now": now}).fetchall()
        return Calendar(today=now, years=years, free=free)


@router.post("/free", status_code=201)
def add_free(new: FreeIn, me: Person = OFFICE) -> Saved:
    with s.school(me) as c, s.plain():
        if c.execute("select 1 from masters.free where name = %s and from_on = %s and until_on = %s", (new.name, new.from_on, new.until_on)).fetchone():
            raise Refused(409, "This is there already.", code="twice")
        id = c.execute("insert into masters.free (school_id, name, from_on, until_on) values (core.this_school(), %s, %s, %s) returning id", (new.name, new.from_on, new.until_on)).fetchone()["id"]
        events.audit(c, me, "masters.holiday_added", str(id), since=new.from_on.isoformat(), until=new.until_on.isoformat())
        return Saved(id=id)


@router.delete("/free/{id}", status_code=204)
def no_free(id: UUID, me: Person = OFFICE) -> None:
    with s.school(me) as c:
        if not c.execute("delete from masters.free where id = %s", (id,)).rowcount:
            raise Refused(404, "This does not exist (any more).", code="no_row")
        events.audit(c, me, "masters.holiday_deleted", str(id))


@router.put("/years/{id}/terms", status_code=204)
def terms(id: UUID, new: list[TermIn], me: Person = OFFICE) -> None:
    """All terms of the year at once; an empty list: the year has none, and every school day counts."""
    with s.school(me) as c, s.plain():
        year = c.execute("select starts_on, ends_on from core.year where id = %s for update", (id,)).fetchone()
        if not year:
            raise Refused(404, "There is no such school year.", code="no_year")
        last = None
        for t in sorted(new, key=lambda t: t.starts_on):
            if t.ends_on <= t.starts_on or t.starts_on < year["starts_on"] or t.ends_on > year["ends_on"] or (last and t.starts_on <= last):
                raise Refused(422, "The terms have to lie inside the school year, one after the other.", code="term_order", field="starts_on")
            last = t.ends_on
        c.execute("delete from masters.term where year_id = %s", (id,))
        for t in new:
            c.execute("insert into masters.term (school_id, year_id, name, starts_on, ends_on) values (core.this_school(), %s, %s, %s, %s)", (id, t.name, t.starts_on, t.ends_on))
        events.audit(c, me, "masters.terms_changed", str(id), number=len(new))
