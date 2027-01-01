"""Google Classroom and Microsoft Teams (points 268 and 269): one interface, two clients.

What a teacher can do once the office has switched it on and the teacher has said yes at Google or Microsoft:
    see the courses that are his there, and say which class of ours each one is;
    compare the class list (by e-mail of the school's domain; names are shown to this teacher and not kept);
    put a quiz or a lesson into the course as an assignment with a link to our page;
    and the marks of the quiz go back by themselves after he gave them out here (marks.py).

The yes of the teacher is a refresh token. It is sealed, it is used for nothing else, and it goes away with him. The rights asked for are only those in SCOPES.
Nobody is made, changed or taken away in our lists by this: the lists of the school decide (roster.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal, Protocol
from urllib.parse import quote, urlencode
from uuid import UUID

import psycopg
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from school import db, events
from school.people import Person, need
from school.problems import Refused

from . import arrive, lti, marks, oidc, out, sealed, where
from .accounts import PROVIDERS, Name
from .aside import aside
from .files import bad

router = APIRouter()
SCOPES = {
    "google": ("https://www.googleapis.com/auth/classroom.courses.readonly", "https://www.googleapis.com/auth/classroom.rosters.readonly", "https://www.googleapis.com/auth/classroom.profile.emails",
               "https://www.googleapis.com/auth/classroom.coursework.students"),
    "microsoft": ("EduRoster.Read", "EduAssignments.ReadWrite"),
}
MOST_COURSES, MOST_PEOPLE = 200, 2000


class Far(BaseModel):
    """Somebody in a course there. Kept nowhere."""
    id: str
    name: str
    email: str


class Room(Protocol):
    """What a program with courses has to be able to do for us."""
    def courses(self) -> list[dict]: ...  # [{"id", "name"}] of this teacher
    def students(self, course: str) -> list[Far]: ...
    def assign(self, course: str, title: str, link: str, out_of: float, due: date) -> tuple[str, str]: ...  # -> (its number there, the address where the teacher sees it)
    def mark(self, course: str, assignment: str, student: str, points: float) -> None: ...


def _text(value: object, most: int = 255) -> str:
    """A text of the other side, as a page may show it."""
    return value.strip()[:most] if isinstance(value, str) and not bad(value) else ""


def _rows(said: object, name: str) -> list[dict]:
    rows = said.get(name, []) if isinstance(said, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise out.NoAnswer("strange")
    return rows


def _id(row: object) -> str:
    """A number of the other side goes into the next address: only plain signs."""
    said = row.get("id") if isinstance(row, dict) else None
    if not isinstance(said, str) or not 0 < len(said) <= 255 or not said.isascii() or not all(ch.isalnum() or ch in "-_.=" for ch in said) or set(said) <= {"."}:
        raise out.NoAnswer("strange")
    return said


@dataclass
class Classroom:
    at: str
    token: str

    def _all(self, path: str, name: str, most: int, **fields: str) -> list[dict]:
        first = f"{self.at}{path}?{urlencode({'pageSize': '100'} | fields)}"

        def get(address: str) -> tuple[list, str]:
            said = out.ask("GET", address, token=self.token).json()
            more = said.get("nextPageToken") if isinstance(said, dict) else None
            return _rows(said, name), f"{first}&{urlencode({'pageToken': more})}" if isinstance(more, str) and more else ""

        return out.many(first, get, most)

    def courses(self) -> list[dict]:
        return [{"id": _id(r), "name": _text(r.get("name"))} for r in self._all("/courses", "courses", MOST_COURSES, teacherId="me", courseStates="ACTIVE")]

    def students(self, course: str) -> list[Far]:
        found = []
        for r in self._all(f"/courses/{quote(course)}/students", "students", MOST_PEOPLE):
            p = r.get("profile") if isinstance(r.get("profile"), dict) else {}
            name = p.get("name") if isinstance(p.get("name"), dict) else {}
            found.append(Far(id=_id({"id": r.get("userId")}), name=_text(name.get("fullName")), email=_text(p.get("emailAddress"), 254).lower()))
        return found

    def assign(self, course: str, title: str, link: str, out_of: float, due: date) -> tuple[str, str]:
        said = out.ask("POST", f"{self.at}/courses/{quote(course)}/courseWork", token=self.token, body={
            "title": title, "workType": "ASSIGNMENT", "state": "PUBLISHED", "materials": [{"link": {"url": link, "title": title}}],
            "dueDate": {"year": due.year, "month": due.month, "day": due.day}, "dueTime": {"hours": 20, "minutes": 0}} | ({"maxPoints": out_of} if out_of else {})).json()
        return _id(said), _text(said.get("alternateLink"), 2000)

    def mark(self, course: str, assignment: str, student: str, points: float) -> None:
        at = f"{self.at}/courses/{quote(course)}/courseWork/{quote(assignment)}/studentSubmissions"
        rows = _rows(out.ask("GET", f"{at}?{urlencode({'userId': student})}", token=self.token).json(), "studentSubmissions")
        if not rows:
            raise out.NoAnswer("not_there")
        one = f"{at}/{quote(_id(rows[0]))}"
        out.ask("PATCH", f"{one}?updateMask=assignedGrade,draftGrade", token=self.token, body={"assignedGrade": points, "draftGrade": points})
        out.ask("POST", f"{one}:return", token=self.token, body={})


@dataclass
class Teams:
    at: str
    token: str

    def _all(self, path: str, most: int) -> list[dict]:
        def get(address: str) -> tuple[list, str]:
            said = out.ask("GET", address, token=self.token).json()
            more = said.get("@odata.nextLink") if isinstance(said, dict) else None
            return _rows(said, "value"), more if isinstance(more, str) else ""

        return out.many(f"{self.at}{path}", get, most)

    def courses(self) -> list[dict]:
        return [{"id": _id(r), "name": _text(r.get("displayName"))} for r in self._all("/education/me/taughtClasses?$top=100", MOST_COURSES)]

    def students(self, course: str) -> list[Far]:
        rows = self._all(f"/education/classes/{quote(course)}/members?$select=id,displayName,mail,userPrincipalName,primaryRole", MOST_PEOPLE)
        return [Far(id=_id(r), name=_text(r.get("displayName")), email=(_text(r.get("mail"), 254) or _text(r.get("userPrincipalName"), 254)).lower()) for r in rows if r.get("primaryRole") != "teacher"]

    def assign(self, course: str, title: str, link: str, out_of: float, due: date) -> tuple[str, str]:
        at, kind = f"{self.at}/education/classes/{quote(course)}/assignments", "#microsoft.graph.education"
        end = datetime.combine(due, time(20), UTC).isoformat().replace("+00:00", "Z")
        said = out.ask("POST", at, token=self.token, body={"displayName": title, "dueDateTime": end} | ({"grading": {"@odata.type": f"{kind}AssignmentPointsGradeType", "maxPoints": out_of}} if out_of else {})).json()
        id = _id(said)
        out.ask("POST", f"{at}/{quote(id)}/resources", token=self.token, body={"distributeForStudentWork": False, "resource": {"@odata.type": f"{kind}LinkResource", "displayName": title, "link": link}})
        out.ask("POST", f"{at}/{quote(id)}/publish", token=self.token, body={})
        return id, _text(said.get("webUrl"), 2000)

    def mark(self, course: str, assignment: str, student: str, points: float) -> None:
        at, kind = f"{self.at}/education/classes/{quote(course)}/assignments/{quote(assignment)}/submissions", "#microsoft.graph.education"
        for r in self._all(f"/education/classes/{quote(course)}/assignments/{quote(assignment)}/submissions?$expand=outcomes", MOST_PEOPLE):
            to = r.get("recipient")
            if not isinstance(to, dict) or to.get("userId") != student:
                continue
            one = f"{at}/{quote(_id(r))}"
            for o in _rows(r, "outcomes"):
                if o.get("@odata.type") == f"{kind}PointsOutcome":
                    out.ask("PATCH", f"{one}/outcomes/{quote(_id(o))}", token=self.token, body={"@odata.type": f"{kind}PointsOutcome", "points": {"@odata.type": f"{kind}AssignmentPointsGrade", "points": points}})
                    out.ask("POST", f"{one}/return", token=self.token, body={})
                    return
        raise out.NoAnswer("not_there")


CLIENTS = {"google": Classroom, "microsoft": Teams}


# ---- the yes of a teacher

def keep(s: oidc.Setting, person_id: str, said: dict, email: str) -> bool:
    """After the teacher came back from Google or Microsoft (oidc.came_back): the refresh token is sealed. False: a right is missing that he took away on their page, or it is the account of somebody else."""
    refresh, given = said.get("refresh_token"), said.get("scope")
    given = {g.rpartition("/")[2].lower() for g in given.split()} if isinstance(given, str) else set()
    if not isinstance(refresh, str) or not refresh or not {g.rpartition("/")[2].lower() for g in SCOPES[s.at.name]} <= given:
        return False
    with db.school_by_id(s.school_id) as c:
        me = c.execute("select p.shown_name as name from core.person p join core.role r on r.person_id = p.id where p.id = %s and p.left_on is null and r.role = 'teacher'", (person_id,)).fetchone()
        other = arrive.by_mail(c, email)
        if not me or other and other["id"] != person_id:
            return False
        c.execute("""insert into links.permit (school_id, provider, person_id, refresh, scopes, practice) values (%s, %s, %s, %s, %s, %s)
                     on conflict (provider, person_id) do update set refresh = excluded.refresh, scopes = excluded.scopes, practice = excluded.practice, made_at = now()""",
                  (s.school_id, s.at.name, person_id, sealed.close(refresh, f"permit/{s.school_id}/{s.at.name}/{person_id}"), " ".join(sorted(given))[:2000], s.practice))
        events.audit(c, Person(person_id, "", me["name"], frozenset({"teacher"}), s.school_id), "rooms.allowed", s.at.name, practice=s.practice)
    return True


def _setting(school_id: str, name: str) -> oidc.Setting:
    with db.door() as c:
        found = oidc.settings(c, name, "classes", school_id=school_id)
    if not found:
        raise Refused(409, "This is not switched on in your school.", "Ask the school office.", code="rooms_off")
    return found[0]


def room(school_id: str, name: str, person_id: str) -> Room:
    """The client for this teacher, with a fresh token. Microsoft gives a new refresh token each time: the old one is replaced at once."""
    s, about = _setting(school_id, name), f"permit/{school_id}/{name}/{person_id}"
    with db.school_by_id(school_id) as c:
        row = c.execute("select id, refresh from links.permit where provider = %s and person_id = %s and practice = %s", (name, person_id, s.practice)).fetchone()
    if not row:
        raise out.NoAnswer("no_permit")
    try:
        said = out.ask("POST", s.at.token, form={"grant_type": "refresh_token", "refresh_token": sealed.open_(row["refresh"], about), "client_id": s.client_id, "client_secret": s.opened()}, most=200_000).json()
    except out.NoAnswer as no:
        if no.code in ("said_no", "not_let_in"):  # the teacher or his school took it back there
            raise out.NoAnswer("no_permit") from None
        raise
    token = said.get("access_token") if isinstance(said, dict) else None
    if not isinstance(token, str) or not token:
        raise out.NoAnswer("strange")
    fresh = said.get("refresh_token")
    with db.school_by_id(school_id) as c:
        c.execute("update links.permit set used_at = now(), refresh = %s where id = %s", (sealed.close(fresh, about) if isinstance(fresh, str) and fresh else row["refresh"], row["id"]))
    return CLIENTS[name](s.at.api, token)


def _far(no: Exception) -> Refused:
    code = no.code if isinstance(no, out.NoAnswer) else "secret_locked"
    if code == "no_permit":
        return Refused(409, "Say yes once more: this permission is over.", code="no_permit")
    return Refused(424, "The other program did not answer as it should.", "Try again in a few minutes.", code=f"far_{code}")


# ---- the page of the teacher

class Course(BaseModel):
    id: UUID | None = None  # once a class of ours belongs to it
    course: str
    name: str
    class_id: UUID | None = None


class Given(BaseModel):
    course_id: UUID
    what: str
    thing_id: UUID
    title: str
    link: str


class Way(BaseModel):
    provider: Name
    on: bool
    practice: bool
    allowed: bool
    linked: list[Course]
    given: list[Given]


class OwnClass(BaseModel):
    id: UUID
    name: str


class Rooms(BaseModel):
    ways: list[Way]
    classes: list[OwnClass]


@router.get("/rooms")
def rooms(me: Person = need("teacher")) -> Rooms:
    with db.door() as c:
        on = {p: oidc.settings(c, p, "classes", school_id=me.school_id) for p in PROVIDERS}
    with db.school(me) as c:
        allowed = {(r["provider"], r["practice"]) for r in c.execute("select provider, practice from links.permit where person_id = %s", (me.id,)).fetchall()}
        linked = c.execute("select id, provider, course, name, class_id from links.course where person_id = %s order by name", (me.id,)).fetchall()
        given = c.execute("""select p.course_id, p.what, p.thing_id, p.title, p.link, k.provider from links.place p join links.course k on k.id = p.course_id where k.person_id = %s order by p.at desc limit 50""", (me.id,)).fetchall()
        classes = c.execute("select distinct k.id, k.name from core.class k join core.teaches t on t.class_id = k.id where t.person_id = %s order by k.name", (me.id,)).fetchall()
    return Rooms(classes=classes, ways=[Way(provider=p, on=bool(s), practice=bool(s) and s[0].practice, allowed=bool(s) and (p, s[0].practice) in allowed,
                                           linked=[r for r in linked if r["provider"] == p], given=[r for r in given if r["provider"] == p]) for p, s in on.items()])


@router.post("/rooms/{provider}/permit")
def permit(provider: Name, request: Request, answer: Response, me: Person = need("teacher")) -> oidc.Go:
    """To the page of Google or Microsoft where the teacher reads what we want and says yes or no."""
    s = _setting(me.school_id, provider)
    with db.school(me) as c:
        mail = c.execute("select coalesce(email, '') as e from core.person where id = %s", (me.id,)).fetchone()["e"]
    hint = mail if mail.lower().endswith(f"@{s.domain}") else ""
    more = {"access_type": "offline", "prompt": "consent"} if provider == "google" else {"prompt": "consent"}
    return oidc.go(request, answer, s, "grant", {"person": me.id}, " ".join(("openid", "email", "profile", *(() if provider == "google" else ("offline_access",)), *SCOPES[provider])), hint, **more)


@router.delete("/rooms/{provider}/permit", status_code=204)
def no_permit(provider: Name, me: Person = need("teacher")) -> None:
    """The token is deleted here. In the account at Google or Microsoft the teacher can take the permission away as well."""
    with db.school(me) as c:
        if c.execute("delete from links.permit where provider = %s and person_id = %s", (provider, me.id)).rowcount:
            events.audit(c, me, "rooms.stopped", provider)


@router.get("/rooms/{provider}/courses")
async def courses(provider: Name, me: Person = need("teacher")) -> list[Course]:
    def work() -> list[Course]:
        try:
            far = room(me.school_id, provider, me.id).courses()
        except (out.NoAnswer, sealed.Locked) as no:
            raise _far(no) from None
        with db.school(me) as c:
            linked = {r["course"]: r for r in c.execute("select id, course, class_id from links.course where provider = %s and person_id = %s", (provider, me.id)).fetchall()}
        return [Course(course=f["id"], name=f["name"], id=linked.get(f["id"], {}).get("id"), class_id=linked.get(f["id"], {}).get("class_id")) for f in far]
    return await aside(me, work, far=True)


class Join(BaseModel):
    course: str = Field(min_length=1, max_length=255)
    class_id: UUID


class Compared(BaseModel):
    id: UUID
    same: int
    only_there: list[str]  # in the course, not in our class
    only_here: list[str]


@router.put("/rooms/{provider}/courses")
async def join(provider: Name, new: Join, me: Person = need("teacher")) -> Compared:
    """This course is this class of ours. Compares both lists; changes neither."""
    def work() -> Compared:
        with db.school(me) as c:
            if not c.execute("select 1 from core.teaches where class_id = %s and person_id = %s", (str(new.class_id), me.id)).fetchone():
                raise Refused(404, "This is not a class of yours.", code="no_class")
        try:
            r = room(me.school_id, provider, me.id)
            course = next((x for x in r.courses() if x["id"] == new.course), None)
            far = r.students(new.course) if course else []
        except (out.NoAnswer, sealed.Locked) as no:
            raise _far(no) from None
        if not course:
            raise Refused(404, "This course is not one of yours there.", code="no_course")
        domain = _setting(me.school_id, provider).domain
        with db.school(me) as c:
            row = c.execute("""insert into links.course (school_id, provider, person_id, course, name, class_id) values (%s, %s, %s, %s, %s, %s)
                               on conflict (school_id, provider, course) do update set name = excluded.name, class_id = excluded.class_id where links.course.person_id = excluded.person_id returning id""",
                            (me.school_id, provider, me.id, new.course, course["name"], str(new.class_id))).fetchone()
            if not row:
                raise Refused(409, "A colleague has linked this course already.", code="course_taken")
            here = {str(p["id"]): p for p in c.execute("""select p.id, p.shown_name as name, lower(coalesce(p.email, '')) as email from core.person p join core.class_student s on s.person_id = p.id
                                                          where s.class_id = %s and p.left_on is null and p.kind = 'student'""", (str(new.class_id),)).fetchall()}
            mails, same, extra = {p["email"]: id for id, p in here.items() if p["email"]}, set(), []
            for f in far:
                id = mails.get(f.email) if f.email.endswith(f"@{domain}") else None
                if id and id not in same:
                    same.add(id)
                    arrive.remember(c, me.school_id, provider, "", f.id, id, "email")
                else:
                    extra.append(f.name or "?")
            events.audit(c, me, "rooms.linked", provider, same=len(same), only_there=len(extra), only_here=len(here) - len(same))
        return Compared(id=row["id"], same=len(same), only_there=sorted(extra)[:200], only_here=sorted(p["name"] for id, p in here.items() if id not in same)[:200])
    return await aside(me, work, far=True)


class Give(BaseModel):
    course_id: UUID
    what: Literal["quiz", "lesson"]
    id: UUID
    due: date | None = None


@router.post("/rooms/give", status_code=201)
async def give(new: Give, request: Request, me: Person = need("teacher")) -> Given:
    """Puts a quiz or a lesson into the course as an assignment. The same one twice is not put there twice."""
    def work() -> Given:
        with db.school(me) as c:
            k = c.execute("select id::text, provider, course, class_id::text from links.course where id = %s and person_id = %s", (str(new.course_id), me.id)).fetchone()
            thing = lti.thing(c, f"{new.what}:{new.id}")
            if not k or not thing:
                raise Refused(404, "This is not there any more.", "Choose another one.", code="no_thing")
            if thing["class"] and thing["class"] != k["class_id"]:
                raise Refused(409, "This quiz belongs to another class.", code="other_class")
            if old := c.execute("select course_id, what, thing_id, title, link from links.place where course_id = %s and what = %s and thing_id = %s", (k["id"], new.what, str(new.id))).fetchone():
                return Given(**old)
        due = new.due if new.due and new.due > datetime.now(UTC).date() else datetime.now(UTC).date() + timedelta(days=7)
        try:
            number, link = room(me.school_id, k["provider"], me.id).assign(k["course"], thing["title"], where.pages(request, f"/links/open/{new.what}/{new.id}"), thing["out_of"], due)
        except (out.NoAnswer, sealed.Locked) as no:
            raise _far(no) from None
        link = link if link.startswith("https://") or out.here_address(link) else ""
        with db.school(me) as c:
            c.execute("""insert into links.place (school_id, course_id, outside_id, what, thing_id, title, marks_to, link) values (%s, %s, %s, %s, %s, %s, %s, %s)""",
                      (me.school_id, k["id"], number, new.what, str(new.id), thing["title"], number if new.what == "quiz" else "", link))
            events.audit(c, me, "rooms.given", k["provider"], title=thing["title"])
        return Given(course_id=new.course_id, what=new.what, thing_id=new.id, title=thing["title"], link=link)
    return await aside(me, work, far=True)


# ---- the marks (marks.py calls this at night and when somebody presses the button)

def _marks(school_id: str) -> None:
    with db.school_by_id(school_id) as c:
        places = c.execute("""select p.id::text, p.marks_to, k.provider, k.course, k.person_id::text as teacher from links.place p join links.course k on k.id = p.course_id join core.person t on t.id = k.person_id
                              where p.what = 'quiz' and p.marks_to <> '' and t.left_on is null""").fetchall()
    for p in places:
        with db.school_by_id(school_id) as c:
            rows = marks.due(c, "m.place_id = %s", p["id"])
            subjects = {r["person"]: r["subject"] for r in c.execute("select person_id::text as person, subject from links.known where program = %s", (p["provider"],)).fetchall()}
        if not rows:
            continue
        try:
            r = room(school_id, p["provider"], p["teacher"])
        except (out.NoAnswer, sealed.Locked, Refused) as no:
            marks.done(school_id, [x["id"] for x in rows], no.code if isinstance(no, (out.NoAnswer, Refused)) else "secret_locked")
            continue
        marks.each(school_id, rows, lambda m, p=p, r=r, subjects=subjects: r.mark(p["course"], p["marks_to"], subjects[m["person"]], m["points"]) if m["person"] in subjects else "not_known_there")


marks.ROOMS.append(_marks)
