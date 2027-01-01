"""A student list of one school, out of the database and into it (module 11, task 11.2).

Out: the active students with their classes and school years, under the ids that another program gave them (links.outside) or else their U Avatar IDs.
In: first a plan, which changes nothing, names every fault, and says name by name and field by field what would change; then the same plan, all of it or nothing,
in one transaction. Nobody is deleted because he is missing in a file.

Who is who:
- An ID decides first, if nothing in its row speaks against it: the one of the other program (links.outside) or the U Avatar ID. If the name or the e-mail beside it
  is that of another student of the school, the row is a question: a column of the sheet may have been sorted without the others. More than three such rows are also
  one question about the whole list. Classes and school years too are known by their ID; only one without an ID of the other program is found by its title, and never
  if another row of the same list has it by its ID.
- Then the e-mail together with the name.
- Then the name together with the class, if exactly one student of the school and exactly one row of the list have them and their e-mails do not differ.
- Everything else that has the name of a student of the school, or of another row, is a question to the office: the same student, or another one with the same name?
  It is never decided silently, and nothing is saved while a question is open. The answers are kept nowhere: they come with the list.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from heapq import nsmallest

import psycopg

from school import events, ids
from school.offers import ask
from school.people import Person

from . import crew
from .files import Clock, Faults, Klass, Roster, Student, Year, any_order, same_name, same_text, visible

SAVED_AT_ONCE = 1000  # rows in one insert
SLIPPED = 3  # more rows than this that contradict themselves in the same way: then the whole list is a question
MOST_CHOICES = 8  # students of the school in one question, and as many rows of the list
OWN_FORM = re.compile("[A-Z]-[0-9A-Z]{4}-[0-9A-Z]{4}")


def own_kind(text: str) -> str:
    """S, T, C ... if this is a U Avatar ID written as U Avatar writes it, else "". An ID of another program that only looks a little like one is none."""
    text = text.strip().upper()
    return text[0] if OWN_FORM.fullmatch(text) and ids.tidy(text) == text else ""


def _maps(c: psycopg.Connection) -> dict[str, dict]:
    m: dict[str, dict] = {"person": {}, "class": {}, "year": {}, "school": {}}
    for r in c.execute("select kind, sourced_id, coalesce(person_id, class_id, year_id) as row_id from links.outside").fetchall():
        m[r["kind"]][str(r["row_id"]) if r["row_id"] else "school"] = r["sourced_id"]
    return m


def today(c: psycopg.Connection):
    """The day of the school, in its own time zone."""
    return c.execute("select (now() at time zone time_zone)::date as d from core.school").fetchone()["d"]


def current_year(c: psycopg.Connection) -> str:
    row = c.execute("select name from core.year order by (current_date between starts_on and ends_on) desc, starts_on desc limit 1").fetchone()
    return row["name"] if row else ""


def read_school(c: psycopg.Connection, outside: bool = False) -> Roster:
    """outside: for another program, without the students whose parents have not said yes to that."""
    m = _maps(c)
    school = c.execute("select uid, name from core.school").fetchone()
    r = Roster(org_sid=m["school"].get("school", school["uid"]), org_name=school["name"])
    year_sid = {}
    for y in c.execute("select id, name, starts_on, ends_on from core.year").fetchall():
        year_sid[str(y["id"])] = m["year"].get(str(y["id"]), str(y["id"]))
        r.years.append(Year(year_sid[str(y["id"])], y["name"], y["starts_on"].isoformat(), y["ends_on"].isoformat()))
    class_sid = {}
    for k in c.execute("select id, uid, name, grade, year_id from core.class").fetchall():
        class_sid[str(k["id"])] = m["class"].get(str(k["id"]), k["uid"])
        r.classes.append(Klass(class_sid[str(k["id"])], k["name"], k["grade"], year_sid[str(k["year_id"])]))
    joined: dict[str, list[str]] = {}
    for j in c.execute("select s.person_id, s.class_id from core.class_student s join core.person p on p.id = s.person_id where p.left_on is null").fetchall():
        joined.setdefault(str(j["person_id"]), []).append(class_sid[str(j["class_id"])])
    for p in c.execute("select id, uid, given_name, family_name, coalesce(email, '') as email from core.person where kind = 'student' and left_on is null").fetchall():
        if outside and not ask("people.agreed", c, p["id"], "outside", stand_in=True):
            continue
        r.students.append(Student(m["person"].get(str(p["id"]), p["uid"]), p["given_name"], p["family_name"], p["email"].lower(), sorted(joined.get(str(p["id"]), []))))
    return r


@dataclass
class Plan:
    ops: list[dict] = field(default_factory=list)
    faults: Faults = field(default_factory=Faults)
    questions: list[dict] = field(default_factory=list)
    notes: dict[str, list[str]] = field(default_factory=dict)
    same: int = 0
    absent: list[dict] = field(default_factory=list)  # students of the school who are not in the list: they stay as they are
    others: int = 0
    names: dict[str, dict] = field(default_factory=dict)  # of every person in the ops: {"uid", "given", "family"}
    classes: dict[str, str] = field(default_factory=dict)  # of every class in the ops: its name after this list
    unclear: list[dict] = field(default_factory=list)  # teachers and parents who may be somebody of the school: not brought in, only said (crew.py)

    def add(self, **op) -> None:
        self.ops.append(op)

    @property
    def open(self) -> int:
        return sum(1 for q in self.questions if not q["answer"])

    @property
    def ready(self) -> bool:
        return not self.faults and not self.open

    @property
    def mark(self) -> str:
        return hashlib.sha256(json.dumps(self.ops, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]

    def _of(self, *kinds: str) -> list[dict]:
        return [o for o in self.ops if o["op"] in kinds]

    def moved(self) -> list[dict]:
        """Every student who was there before and sits in other classes afterwards: which he leaves and which he joins."""
        rows: dict[str, dict] = {}
        for o in self._of("join", "leave_class"):
            if not o["person"].startswith("new:"):
                row = rows.setdefault(o["person"], {**self.names[o["person"]], "leaves": [], "joins": []})
                row["joins" if o["op"] == "join" else "leaves"].append(self.classes[o["class"]])
        return list(rows.values())

    def counts(self) -> dict[str, int]:
        n = lambda *kinds: len(self._of(*kinds))
        return {"new": n("student"), "changed": n("student_change"), "back": n("back"), "moved": len(self.moved()), "same": self.same, "linked": n("map_person", "remap_person"),
                "classes": n("class"), "class_changes": n("class_change"), "years": n("year"), "not_in_file": len(self.absent), "others": self.others} | crew.counts(self)

    def shown(self, kind: str, where: str) -> dict:
        """Everything that would happen, name by name and field by field: what stands here is what apply() does, and nothing else."""
        pick = lambda o, *keys: {k: o[k] for k in keys}
        files = list(dict.fromkeys(f.where for f in self.faults))
        faults = sorted(self.faults, key=lambda f: (files.index(f.where), f.row))  # as somebody goes through the list to repair it
        return {
            "kind": kind, "where": where, "plan": self.mark, "ready": self.ready, "nothing": not self.ops and not self.questions, "counts": self.counts(),
            "new": [{"uid": "", **pick(o, "given", "family", "email", "classes", "sid")} for o in self._of("student")],
            "changed": [{**self.names[o["person"]], "fields": o["fields"]} for o in self._of("student_change")],
            "back": [self.names[o["person"]] for o in self._of("back")],
            "moved": self.moved(),
            "linked": [{**self.names[o["person"]], "sid": o["sid"], "was": o.get("was", "")} for o in self._of("map_person", "remap_person")],
            "classes": [pick(o, "name", "grade", "year_name") for o in self._of("class")],
            "class_changes": [pick(o, "name", "grade", "before") for o in self._of("class_change")],
            "class_links": [{"name": self.classes[o["class"]], "sid": o["sid"]} for o in self._of("map_class", "remap_class")],
            "years": [pick(o, "name", "starts", "ends") for o in self._of("year")],
            "year_links": [pick(o, "name", "sid") for o in self._of("map_year", "remap_year")],
            "school_link": next((o["sid"] for o in self._of("school")), ""),
            "absent": self.absent, "notes": [{"code": k, "n": len(v), "values": v[:200]} for k, v in self.notes.items()],
            "questions": self.questions, "open": self.open,
            "faults": [f.said() for f in faults[:1000]], "more_faults": max(0, len(self.faults) - 1000),
        } | crew.shown(self)


@dataclass
class _Who:
    """One student after all rows that mean him were found."""
    pid: str  # "" for a new one
    rows: list[Student]
    key: str  # of his first row

    def first(self, what: str) -> str:
        return next((v for v in (getattr(s, what) for s in self.rows) if v), "")

    @property
    def classes(self) -> list[str]:
        return list(dict.fromkeys(k for s in self.rows for k in s.classes))


def plan(c: psycopg.Connection, r: Roster, kind: str, faults: Faults, answers: dict[str, str] | None = None, clock: Clock | None = None) -> Plan:
    """What would change, every question and every fault. Changes nothing."""
    return compared(c, r, kind, faults, answers, clock).p


def compared(c: psycopg.Connection, r: Roster, kind: str, faults: Faults, answers: dict[str, str] | None = None, clock: Clock | None = None) -> _Compare:
    """The same, with all that was found on the way: crew.py goes on from there with the teachers, the parents and those who have left."""
    x = _Compare(c, r, kind, faults, answers or {}, clock or Clock())
    x.run()
    return x


class _Compare:
    def __init__(self, c: psycopg.Connection, r: Roster, kind: str, faults: Faults, answers: dict[str, str], clock: Clock) -> None:
        self.c, self.r, self.oneroster, self.faults, self.answers, self.clock = c, r, kind == "oneroster", faults, answers, clock
        self.p = Plan(faults=faults, others=r.others, notes=r.notes)
        self.maps = _maps(c)
        self.school = c.execute("select id, uid, name from core.school").fetchone()
        self.where = r.where or "users.csv"
        # a fault names the column as it stands in the file: in Excel in the language of the sheet
        self.title = {"id": "sourcedId", "given": "givenName", "family": "familyName", "class": "title", "grade": "grades", "year": "title", "email": "email"} if self.oneroster else {
            "id": "ID", "given": "Given name", "family": "Family name", "class": "Class", "grade": "Grade", "year": "School year", "email": "E-mail"} | r.titles

    def run(self) -> Plan:
        self._school()
        if self._strange():
            return self.p  # every other fault or question would only be the shadow of this one
        self._years()
        self._classes()
        self._people()
        return self.p

    def _ask(self, key: str, of: str, why: str, row: int, choices: list[dict], other: bool = True, **about) -> str:
        """The answer of the office to this question, "" while there is none. An answer that is no choice (any more) is none. other: "new" is one of them."""
        answer = self.answers.get(key, "")
        answer = answer if answer == "new" and other or answer in {x["id"] for x in choices} else ""
        self.p.questions.append({"key": key, "of": of, "why": why, "row": row, "choices": choices, "other": other, "answer": answer, **about})
        return answer

    # ---- the school: whose list it is is asked once and noted; a list with the IDs of another school is refused

    def _school(self) -> None:
        sid = self.r.org_sid
        if not self.oneroster or not sid or (ids.tidy(sid) or sid) == self.school["uid"]:
            return
        own = self.maps["school"].get("school")
        if own and own != sid:
            self.faults.add("orgs.csv", 2, "sourcedId", "two_schools", self.r.org_name or sid)
        elif not own and not own_kind(sid) and self._ask("list:school", "school", "other_school", 0, [{"id": "yes", "uid": self.school["uid"], "name": self.school["name"], "sid": ""}],
                                                         other=False, name=self.r.org_name, sid=sid):
            self.p.add(op="school", sid=sid)

    def _strange(self) -> bool:
        """U Avatar IDs that this school does not have: the list of another school. One fault, which does not say whose they are. An ID of a teacher is a fault of its row."""
        where = "orgs.csv" if self.oneroster and own_kind(self.r.org_sid) and self.r.org_sid.upper() != self.school["uid"] else ""
        row = 2 if where else 0
        known = set(self.maps["person"].values()) | set(self.maps["class"].values())
        if not where:
            here = {r["uid"] for r in self.c.execute("select uid from core.person where kind = 'student' union all select uid from core.class").fetchall()}
            for x, kind, file in [*((s, "S", self.where) for s in self.r.students), *((k, "C", "classes.csv") for k in self.r.classes)]:
                found = own_kind(x.sid)
                if not found or x.sid in known or x.sid.upper() in here and found == kind:
                    continue
                if found != kind and kind == "S":
                    self.faults.add(file, x.row, self.title["id"], "not_a_student", x.sid)
                elif not where:
                    where, row = file, x.row
        if where:
            self.faults.add(where, row, self.title["id"], "other_school")
        return bool(where)

    # ---- school years: by their ID; by their title only when no other row has them by its ID. Names and dates of a year that is there stay as they are.

    def _years(self) -> None:
        own = {str(y["id"]): y for y in self.c.execute("select id, name, starts_on, ends_on from core.year").fetchall()}
        by_name = {y["name"]: yid for yid, y in own.items()}
        self.year_ref: dict[str, str] = {}  # the year of a class in the file -> its id, or new:<sid>
        self.year_name: dict[str, str] = {yid: y["name"] for yid, y in own.items()}
        if not self.oneroster:
            for k in self.r.classes:
                if k.year in by_name:
                    self.year_ref[k.year] = by_name[k.year]
                elif k.year not in self.year_ref:
                    self.faults.add(self.where, k.row, self.title["year"], "unknown_year", k.year or "-")
                    self.year_ref[k.year] = ""
            return
        by_sid = {sid: yid for yid, sid in self.maps["year"].items()}
        known = {y.sid: yid for y in self.r.years if (yid := by_sid.get(y.sid) or (y.sid if y.sid in own else ""))}
        taken, new = set(known.values()), set()
        for y in self.r.years:
            yid = known.get(y.sid, "")
            if not yid and (yid := by_name.get(y.name, "")):
                if yid in taken:
                    self.faults.add("academicSessions.csv", y.row, "title", "year_twice", y.name)
                    self.year_ref[y.sid] = ""
                    continue
                taken.add(yid)
                self.p.add(op="remap_year" if yid in self.maps["year"] else "map_year", year=yid, sid=y.sid, name=y.name)
            if yid:
                self.year_ref[y.sid] = yid
                if (y.name, y.starts, y.ends) != (own[yid]["name"], own[yid]["starts_on"].isoformat(), own[yid]["ends_on"].isoformat()):
                    self.r.note("year_kept", f"{own[yid]['name']}: {own[yid]['starts_on']} – {own[yid]['ends_on']}")
            elif y.name in new:
                self.faults.add("academicSessions.csv", y.row, "title", "year_twice", y.name)
                self.year_ref[y.sid] = ""
            else:
                new.add(y.name)
                self.year_ref[y.sid] = f"new:{y.sid}"
                self.year_name[f"new:{y.sid}"] = y.name
                self.p.add(op="year", ref=y.sid, name=y.name, starts=y.starts, ends=y.ends, sid=y.sid)

    # ---- classes: by their ID; by their title only in Excel, or when the school's class has no ID of the other program and no other row has it by its ID

    def _classes(self) -> None:
        self.own_class = own = {str(k["id"]): k for k in self.c.execute("select id, uid, name, grade, year_id from core.class").fetchall()}
        self.p.classes = {cid: k["name"] for cid, k in own.items()}
        self.class_ref: dict[str, str] = {}  # the key of a class in the file -> its id, or new:<key>
        by_sid = {sid: cid for cid, sid in self.maps["class"].items()}
        by_uid = {k["uid"]: cid for cid, k in own.items()}
        plain = (lambda name: name) if self.oneroster else same_text
        by_name = {(str(k["year_id"]), plain(k["name"])): cid for cid, k in own.items()}
        where, column = "classes.csv" if self.oneroster else self.where, self.title["class"]
        said = {f.row for f in self.faults if f.code == "bad_grade"}  # that a grade cannot be read is said once, not also that it is missing
        known: dict[str, str] = {}
        rows: dict[str, Klass] = {}  # which row of the file has this class of the school
        for k in self.r.classes:
            if k.sid and (cid := by_sid.get(k.sid) or by_uid.get(ids.tidy(k.sid) or k.sid)):
                if cid in rows:
                    self.faults.add(where, k.row, "sourcedId", "duplicate_id", k.sid)
                else:
                    known[k.key], rows[cid] = cid, k
        final = {cid: (str(k["year_id"]), k["name"]) for cid, k in own.items()}  # the names of all classes after this list
        for k in self.r.classes:
            yid = self.year_ref.get(k.year, "")
            if not yid:
                continue
            cid = known.get(k.key, "")
            if not cid and (there := by_name.get((yid, plain(k.name)))) and there not in rows:
                if not k.sid:
                    cid = there
                elif there not in self.maps["class"]:
                    cid = there
                    self.p.add(op="map_class", **{"class": cid}, sid=k.sid)
                else:  # the school knows this class under another ID of the other program, which is not in this list
                    answer = self._ask(f"class:{k.sid}", "class", "class_id", k.row, [{"id": own[there]["uid"], "name": own[there]["name"], "sid": self.maps["class"][there]}], name=k.name, sid=k.sid)
                    if not answer:
                        self.class_ref[k.key] = "?"
                        continue
                    if answer != "new":
                        cid = there
                        self.p.add(op="remap_class", **{"class": cid}, sid=k.sid)
                if cid:
                    rows[cid] = k
            if cid:
                had = own[cid]
                self.class_ref[k.key] = cid
                if str(had["year_id"]) != yid:
                    self.faults.add(where, k.row, "termSourcedIds", "class_other_year", k.name)
                    continue
                name, grade = k.name if self.oneroster else had["name"], k.grade if k.grade is not None else had["grade"]
                if (name, grade) != (had["name"], had["grade"]):
                    self.p.add(op="class_change", **{"class": cid}, name=name, grade=grade, before={"name": had["name"], "grade": had["grade"]})
                    self.p.classes[cid] = name
                final[cid] = (yid, name)
            elif k.grade is None:
                if k.row not in said:
                    self.faults.add(where, k.row, self.title["grade"], "grade_needed", k.name)
            else:
                ref = f"new:{k.key}"
                self.class_ref[k.key], self.p.classes[ref], final[ref], rows[ref] = ref, k.name, (yid, k.name), k
                self.p.add(op="class", ref=k.key, name=k.name, grade=k.grade, year=yid, year_name=self.year_name.get(yid, ""), sid=k.sid)
        holders: dict[tuple[str, str], list[str]] = {}
        for cid, name in final.items():
            holders.setdefault(name, []).append(cid)
        for (_, name), held in holders.items():
            if len(held) > 1:
                listed = [rows[cid] for cid in held if cid in rows]
                for k in listed[1:] if len(listed) == len(held) else listed:
                    self.faults.add(where, k.row, column, "class_twice" if len(listed) > 1 else "class_taken", name)

    # ---- students

    def _people(self) -> None:
        self.own = own = {str(s["id"]): s for s in self.c.execute("""select id, uid, given_name, family_name, coalesce(lower(email), '') as email, left_on from core.person
                                                                     where kind = 'student'""").fetchall()}
        self.member: dict[str, set[str]] = {}
        for j in self.c.execute("select person_id, class_id from core.class_student").fetchall():
            self.member.setdefault(str(j["person_id"]), set()).add(str(j["class_id"]))
        self.name = {pid: same_name(s["given_name"], s["family_name"]) for pid, s in own.items()}
        self.named: dict[str, list[str]] = {}  # a name -> who has it
        self.words: dict[str, list[str]] = {}  # the words of a name in any order -> who has them
        for pid, name in self.name.items():
            self.named.setdefault(name, []).append(pid)
            self.words.setdefault(any_order(name), []).append(pid)
        self.mail = {s["email"]: pid for pid, s in own.items() if s["email"] and not s["left_on"]}
        self.by_key = {s.key: s for s in self.r.students}
        self.who: dict[str, _Who] = {}  # the key of a row -> who it is; a row with an open question is not in it
        self.by_pid: dict[str, _Who] = {}
        self.whos: list[_Who] = []

        # first everybody whose ID the school knows, if his row does not contradict it
        by_sid = {sid: pid for pid, sid in self.maps["person"].items()}
        by_uid = {s["uid"]: pid for pid, s in own.items()}
        known: dict[str, Student] = {}
        others: list[Student] = []
        for s in self.r.students:
            pid = (by_sid.get(s.sid) or by_uid.get(ids.tidy(s.sid) or s.sid)) if s.sid else None
            if pid is None:
                others.append(s)
            elif pid in known:
                self.faults.add(self.where, s.row, self.title["id"], "duplicate_id", s.sid)
            else:
                known[pid] = s
        doubts = {pid: doubt for pid, s in known.items() if (doubt := self._doubt(s, pid))}
        self._slipped(known, doubts, others)
        self.by_id = known.keys() - doubts.keys()
        for pid, s in known.items():
            if pid not in doubts:
                self._is(s, pid)
        for pid, (why, choices, about) in doubts.items():
            s = known[pid]
            self.clock.tick()
            answer = self._ask(s.key, "student", why, s.row, choices, other=why == "id_stranger", **about, **self._about(s))
            if answer == "new":
                self._is(s, "", ("id",))
            elif answer:
                found = next(x for x in choices if x["id"] == answer)
                self._is(s, by_uid[found["uid"]], tuple(found["aside"]))

        # then the others: who has an ID of the other program first, so that the rows without one can be asked about them
        self.at: dict[tuple[str, str], list[Student]] = {}  # (name, class) -> the rows
        for s in others:
            if not s.off:
                for ref in self._refs(s):
                    self.at.setdefault((same_name(s.given, s.family), ref), []).append(s)
        self.free: dict[tuple[str, str], list[Student]] = {}  # (the words of a name, e-mail or "" or "*" for any) -> the rows so far that are nobody of the school
        self.seen: dict[tuple, tuple] = {}
        for s in sorted(others, key=lambda s: not s.sid):
            self.clock.tick()
            if s.off:  # switched off in the other program and not known here: he does not come in
                self.r.note("off_new", f"{s.given} {s.family}")
                continue
            found = self._find(s)
            if found.startswith("="):  # the same student as another row
                w = self.who[s.key] = self.who[found[1:]]
                w.rows.append(s)
            elif found != "?":
                aside = ("email",) if found.endswith("|email") else ()
                self._is(s, found.removesuffix("|email"), aside)
            if not found or found == "?":
                words = any_order(same_name(s.given, s.family))
                for mail in {s.email, "*"}:
                    self.free.setdefault((words, mail), []).append(s)
        self._ops(self.whos)
        self.p.questions.sort(key=lambda q: (q["of"] != "school", q["of"] != "list", q["of"] != "class", q["row"]))

    def _is(self, s: Student, pid: str, aside: tuple[str, ...] = ()) -> None:
        """This row is this student of the school, or somebody new (""). aside: what of the row is not his, its ID or its e-mail."""
        row = replace(s, sid="" if "id" in aside else s.sid, email="" if "email" in aside else s.email) if aside else s
        if pid and pid in self.by_pid:
            w = self.by_pid[pid]
            w.rows.append(row)
        else:
            w = _Who(pid, [row], s.key)
            self.whos.append(w)
            if pid:
                self.by_pid[pid] = w
        self.who[s.key] = w

    def _refs(self, s: Student) -> set[str]:
        return {ref for k in s.classes if (ref := self.class_ref.get(k)) and ref != "?"}

    def _classes_of(self, refs) -> list[str]:
        return sorted({self.p.classes[ref] for ref in refs if ref in self.p.classes})

    def _about(self, s: Student) -> dict:
        return {"given": s.given, "family": s.family, "email": s.email, "classes": self._classes_of(self._refs(s)), "sid": s.sid}

    def _choice(self, pid: str, *aside: str) -> dict:
        """A student of the school as an answer. aside: what of the row is then not taken over."""
        x = self.own[pid]
        return {"id": x["uid"] + ("|email" if "email" in aside else ""), "uid": x["uid"], "row": 0, "given": x["given_name"], "family": x["family_name"], "email": x["email"],
                "classes": self._classes_of(self.member.get(pid, ())), "left": bool(x["left_on"]), "sid": self.maps["person"].get(pid, ""), "aside": list(aside)}

    def _doubt(self, s: Student, pid: str) -> tuple[str, list[dict], dict] | None:
        """What in this row speaks against its ID: the name or the e-mail of another student of the school, or a name that has nothing in common with the one he had."""
        self.clock.tick()
        had, name = self.name[pid], same_name(s.given, s.family or ("" if self.oneroster else self.own[pid]["family_name"]))
        holder = self.mail.get(s.email, "") if s.email else ""
        other = [x for x in self.named.get(name) or self.words.get(any_order(name), ()) if x != pid] if any_order(name) != any_order(had) else []
        if other:
            why = "id_name"
        elif holder and holder != pid:
            why = "id_email"
        elif not self.oneroster and holder != pid and not set(name.split()) & set(had.split()):
            return "id_stranger", [self._choice(pid)], {}  # somebody has written a new child over the row of one who was there
        else:
            return None
        choices = [self._choice(pid)] + ([self._choice(pid, "email")] if holder and holder != pid else [])
        other = nsmallest(MOST_CHOICES, other, key=lambda x: bool(self.own[x]["left_on"]))
        choices += [self._choice(x, "id", *(["email"] if holder and holder != x else [])) for x in other]
        if holder and holder != pid and holder not in other and name != had:
            choices.append(self._choice(holder, "id"))
        x = self.own.get(holder if holder != pid else "", {"given_name": "", "family_name": ""})
        return why, choices, {"holder": f"{x['given_name']} {x['family_name']}".strip()}

    def _slipped(self, known: dict[str, Student], doubts: dict[str, tuple], others: list[Student]) -> None:
        """One column was sorted and the others were not: then many rows contradict themselves, each in the same way. Asked once for the whole list, before all else."""
        n: Counter[str] = Counter({"id_name": 0} | Counter(why for why, _, _ in doubts.values()))
        changed = {pid: s for pid, s in known.items() if pid not in doubts and s.family and same_name(s.given, s.family) != self.name[pid]}
        for part, now, was in (("given", lambda s: s.given, "given_name"), ("family", lambda s: s.family, "family_name")):
            moved = {pid: same_name(now(s)) for pid, s in changed.items() if same_name(now(s)) != same_name(self.own[pid][was])}
            there = {same_name(self.own[pid][was]) for pid in moved}
            n["part"] = max(n["part"], sum(name in there for name in moved.values()))
        n["order"] = sum(any_order(same_name(s.given, s.family)) == any_order(self.name[pid]) for pid, s in changed.items())
        for s in others:  # no ID beside the name: the e-mail of one student and the name of another, or the two names in each other's column
            name, holder = same_name(s.given, s.family), self.mail.get(s.email, "") if s.email else ""
            n["id_email"] += bool(holder and self.name[holder] != name and name in self.named)
            n["order"] += name not in self.named and any_order(name) in self.words
        why = next((why for why in ("id_name", "id_email", "part", "order") if n[why] > SLIPPED), "")
        if why:
            self._ask("list:slipped", "list", {"id_name": "slipped_ids", "id_email": "slipped_emails", "part": "slipped_names", "order": "names_exchanged"}[why], 0, [{"id": "rows"}], other=False, n=n[why])

    def _find(self, s: Student) -> str:
        """Who this row without a known ID is: the id of a student of the school (with "|email" if the e-mail of the row is not his); "=<key>" the same as another row;
        "" somebody new; "?" the office has to say it first."""
        own, name, here = self.own, same_name(s.given, s.family), self._refs(s)
        words, listed = any_order(name), self.by_id
        foreign = lambda pid: bool(s.sid) and (pid in listed or pid in self.maps["person"])  # he has an ID of his own in the other program, this row has another one
        mail = self.mail.get(s.email, "") if s.email else ""
        namesakes = self.named.get(name, [])
        there, pool, alike, place, plain = self._near(name, words, frozenset(here), bool(s.sid))
        if mail and mail not in listed:
            if self.name[mail] == name:
                return mail if not foreign(mail) else self._answer(s, "new_id", [mail], [], mail)  # the e-mail and the name
            return self._answer(s, "email", [mail, *(pid for pid in pool if pid != mail)], [], mail)
        if mail and not s.sid and self.name[mail] == name:
            return mail  # an Excel row without an ID for a student who stands in the list with his ID as well
        if s.email and len(back := [pid for pid in namesakes if own[pid]["left_on"] and own[pid]["email"] == s.email and not foreign(pid)]) == 1:
            return back[0]  # he had left, with the same name and e-mail
        if there and len(there) == len(alike):  # the name and the class, if exactly one student of the school and exactly one row have them and nothing speaks against it
            if len(there) == 1 and not (s.email and own[there[0]]["email"]):
                return there[0]
            if plain:
                return there[place[s.key]]  # as many students of this name in this class as rows that say no more than that: nothing changes for anybody
        # with two IDs in one list they are two, unless they sit in the same class and no e-mail tells them apart
        two = lambda pid: bool(s.sid) and pid in listed and (not self.member.get(pid, set()) & here or bool(s.email and own[pid]["email"] and s.email != own[pid]["email"]))
        pids = [pid for pid in pool if pid != mail and not two(pid)][:MOST_CHOICES]
        rows = [] if s.sid else [t for k in ((words, s.email), (words, "")) for t in self.free.get(k, ())[:MOST_CHOICES]] if s.email else self.free.get((words, "*"), [])[:MOST_CHOICES]
        if not pids and not rows:
            return ""
        why = "order" if pids and not any(self.name[pid] == name for pid in pids) else "name" if pids else "twice"
        return self._answer(s, why, pids, sorted(rows, key=lambda t: t.row)[:MOST_CHOICES], mail)

    def _near(self, name: str, words: str, here: frozenset[str], with_id: bool) -> tuple:
        """What all rows with this name in these classes have in common, looked up once: a list may have thousands of rows with one name.
        -> the students of the school with this name in these classes who may be meant; everybody who has the words of this name, the nearest first; the rows with
        this name in these classes; the place of each among them; and do these rows say nothing but the name and the class?"""
        if (key := (name, here, with_id)) not in self.seen:
            taken = lambda pid: with_id and (pid in self.by_id or pid in self.maps["person"])
            sits = lambda pid: bool(self.member.get(pid, set()) & here)
            of = [pid for pid in self.words.get(words, ())]
            active = [pid for pid in self.named.get(name, ()) if not self.own[pid]["left_on"] and sits(pid) and pid not in self.by_id]
            there = sorted(active) if not any(map(taken, active)) else []
            alike = list({t.key: t for ref in here for t in self.at.get((name, ref), ())}.values())
            near = lambda pid: (pid in self.by_id, self.name[pid] != name, bool(self.own[pid]["left_on"]), not sits(pid))  # who is in the school first, and of them who sits in this class
            self.seen[key] = (there, nsmallest(8 * MOST_CHOICES, of, key=near), alike, {t.key: i for i, t in enumerate(alike)}, not any(t.email or t.sid for t in alike))
        return self.seen[key]

    def _answer(self, s: Student, why: str, pids: list[str], rows: list[Student], holder: str) -> str:
        """Puts the question to the office, or takes the answer that came with the list. holder: whose e-mail stands in the row."""
        said = self.answers.get(s.key, "")
        if said.startswith("=") and (t := self.by_key.get(said[1:])) and t.key in self.who and t not in rows and not (s.sid and t.sid) and not (s.email and t.email and s.email != t.email) \
                and any_order(same_name(t.given, t.family)) == any_order(same_name(s.given, s.family)):
            rows = [*rows, t]  # the other row has got its own answer meanwhile
        choices = [self._choice(pid, *(["email"] if holder and holder != pid else [])) for pid in pids[:MOST_CHOICES]]
        choices += [{"id": f"={t.key}", "uid": "", "row": t.row, "given": t.given, "family": t.family, "email": t.email, "classes": self._classes_of(self._refs(t)), "left": False, "sid": t.sid,
                     "aside": []} for t in rows]
        answer = self._ask(s.key, "student", why, s.row, choices, **self._about(s))
        if answer == "new":
            return ""
        if answer.startswith("="):
            return answer if answer[1:] in self.who else "?"  # the other row waits for its own answer first
        return next((pid + ("|email" if answer.endswith("|email") else "") for pid in pids if self.own[pid]["uid"] == answer.removesuffix("|email")), "?") if answer else "?"

    def _ops(self, whos: list[_Who]) -> None:
        """What happens to each student, and the e-mails of the school afterwards: each belongs to one active person."""
        p, own = self.p, self.own
        years = {ref for ref in self.year_ref.values() if ref and not ref.startswith("new:")} if self.r.seats else set()
        if years and not any(s.classes for s in self.r.students):  # nobody in the whole list has a class: is that meant, or was it only not written down?
            sit = sum(any(str(self.own_class[cid]["year_id"]) in years for cid in self.member.get(w.pid, ())) for w in whos if w.pid)
            if sit and self._ask("list:classes", "list", "no_classes", 0, [{"id": "stay"}, {"id": "leave"}], other=False, n=sit) != "leave":
                years = set()
        holds: dict[str, str] = {}  # e-mail -> who has it afterwards
        coming = {w.pid for w in whos if w.pid}
        for x in self.c.execute("select id, lower(email) as email from core.person where email is not null and left_on is null").fetchall():
            if str(x["id"]) not in coming:
                holds[x["email"]] = str(x["id"])
        after: list[tuple[_Who, str]] = []
        for w in whos:  # those whose e-mail stands in the list come first, then those who keep the one they had
            mails = {s.email for s in w.rows if s.email}
            if len(mails) > 1:
                self.faults.add(self.where, w.rows[-1].row, self.title["email"], "two_emails", min(mails - {w.rows[-1].email}))
            after.append((w, w.first("email")))
        email_of: dict[int, str] = {}
        for w, email in sorted(after, key=lambda x: not x[1]):
            row, had = w.rows[0], own.get(w.pid)
            if email:
                if holds.get(email):
                    self.faults.add(self.where, next(s.row for s in w.rows if s.email), self.title["email"], "email_taken", email)
            elif had:
                email = had["email"]
                if email and holds.get(email):  # somebody else has it now: he had left, or this list gives it away
                    email = ""
            if email:
                holds[email] = w.pid or w.key
            email_of[id(w)] = email
        for w in whos:
            self.clock.tick()
            given, family, email, sid = w.first("given"), w.first("family"), email_of[id(w)], w.first("sid")
            refs = [self.class_ref[k] for k in w.classes if self.class_ref.get(k) not in (None, "", "?")]
            if not w.pid:
                ref = f"new:{w.key}"
                if not family:  # some have only one name; more often the cell was forgotten
                    self.r.note("no_family", given)
                p.add(op="student", ref=ref, given=given, family=family, email=email, sid=sid, classes=[p.classes[x] for x in refs])
                for cid in refs:
                    p.add(op="join", person=ref, **{"class": cid})
                continue
            had, before = own[w.pid], len(p.ops)
            p.names[w.pid] = {"uid": had["uid"], "given": had["given_name"], "family": had["family_name"]}
            if any(s.off for s in w.rows):
                if had["left_on"]:
                    p.same += 1  # he had left and is switched off there too: he stays away
                    continue
                self.r.note("off", f"{had['given_name']} {had['family_name']}")
            family = family if family or self.oneroster else had["family_name"]
            now = {"given": given or had["given_name"], "family": family, "email": email}
            was = {"given": had["given_name"], "family": had["family_name"], "email": had["email"]}
            now = {f: was[f] if visible(was[f]).strip() == v else v for f, v in now.items()}  # a sign that nobody sees is no change
            if fields := [{"field": f, "before": was[f], "after": now[f]} for f in was if was[f] != now[f]]:
                p.add(op="student_change", person=w.pid, **now, fields=fields)
            if had["left_on"]:
                p.add(op="back", person=w.pid)
            old = self.maps["person"].get(w.pid, "")
            if sid and sid != old and (ids.tidy(sid) or sid) != had["uid"]:
                p.add(op="remap_person" if old else "map_person", person=w.pid, sid=sid, was=old)
            sits = self.member.get(w.pid, set())
            for cid in sorted(set(refs) - sits):
                p.add(op="join", person=w.pid, **{"class": cid})
            if "?" not in {self.class_ref.get(k) for k in w.classes}:
                for cid in sorted(sits - set(refs)):
                    if str(self.own_class[cid]["year_id"]) in years and (not self.r.linked_only or cid in self.maps["class"]):
                        p.add(op="leave_class", person=w.pid, **{"class": cid})
            if len(p.ops) == before:
                p.same += 1
        asked = {x.get("uid") for q in p.questions if not q["answer"] for x in q["choices"]}
        p.absent = [{"uid": s["uid"], "given": s["given_name"], "family": s["family_name"]} for pid, s in own.items() if not s["left_on"] and pid not in self.by_pid and s["uid"] not in asked]
        self._seats()

    def _seats(self) -> None:
        """The licence says how many students the school may have (module 12)."""
        more = len(self.p._of("student", "back"))
        if not more:
            return
        sid = str(self.school["id"])
        licence = ask("licences.state", self.c, sid, stand_in={"state": "none"})
        if licence["state"] in ("ended", "future"):
            self.faults.add(self.where, 0, "", "licence_ended")
        elif licence["state"] != "none" and (after := licence["students"] + more) > licence["seats"]:
            self.faults.add(self.where, 0, "", "no_seats", f"{after} / {licence['seats']}")


# ---- saving

def tried(c: psycopg.Connection, me: Person, p: Plan, kind: str, again: bool = True) -> None:
    """The same work as saving, thrown away at once: whatever the database would refuse becomes a fault of the preview, never an error after it."""
    try:
        with c.transaction():
            apply(c, me, p, kind, log=False)
            raise psycopg.Rollback
    except (psycopg.IntegrityError, psycopg.DataError, psycopg.errors.RaiseException) as e:
        wall = e.diag.constraint_name or ""
        if again and wall.endswith("_uid_key"):  # two people got the same random U Avatar ID: with thousands of new ones it happens once in some hundred lists. The next try draws new ones
            return tried(c, me, p, kind, False)
        logging.getLogger("school.links").warning("a list that the preview found clean could not be saved: %s %s", type(e).__name__, wall)
        p.faults.add("", 0, "", "not_savable")


def apply(c: psycopg.Connection, me: Person, p: Plan, kind: str, log: bool = True) -> dict:
    """Everything of the plan, in the transaction of the call: if one step fails, nothing stays. Every change stands in the audit log."""
    school = c.execute("select id, language from core.school").fetchone()
    sid = str(school["id"])
    made: dict[str, str] = {}
    notes: list[tuple[str, str, dict]] = []
    note = lambda what, target, **detail: notes.append((what, str(target), detail))
    real = lambda ref: made[ref] if ref.startswith("new:") else ref

    def many(sql: str, rows: list[tuple]) -> None:
        """One statement for up to a thousand rows: `from unnest(...)` gets one list for each column."""
        for i in range(0, len(rows), SAVED_AT_ONCE):
            c.execute(sql, [list(column) for column in zip(*rows[i:i + SAVED_AT_ONCE])])

    def outside(column: str, rows: list[tuple[str, str]]) -> None:
        many(f"insert into links.outside (school_id, {column}, sourced_id) select core.this_school(), x.id, x.sid from unnest(%s::uuid[], %s::text[]) as x(id, sid)", rows)

    for o in p._of("school"):
        c.execute("insert into links.outside (school_id, sourced_id) values (%s, %s)", (sid, o["sid"]))
        note("school.linked", sid, sourced_id=o["sid"])
    # an old ID of the other program goes first, so that the list may give it to somebody else
    for column, kinds in (("year_id", ("map_year", "remap_year")), ("class_id", ("map_class", "remap_class")), ("person_id", ("map_person", "remap_person"))):
        what, rows = column.removesuffix("_id"), p._of(*kinds)
        many(f"delete from links.outside where {column} = any(%s::uuid[])", [(o[what],) for o in rows if o["op"].startswith("remap")])
        for o in rows:
            note({"year": "year.linked", "class": "class.linked", "person": "student.linked"}[what], o[what], sourced_id=o["sid"])
    outside("year_id", [(o["year"], o["sid"]) for o in p._of("map_year", "remap_year")])
    outside("class_id", [(o["class"], o["sid"]) for o in p._of("map_class", "remap_class")])
    outside("person_id", [(o["person"], o["sid"]) for o in p._of("map_person", "remap_person")])
    for o in p._of("year"):
        made[f"new:{o['ref']}"] = yid = str(c.execute("insert into core.year (school_id, name, starts_on, ends_on) values (%s, %s, %s, %s) returning id",
                                                       (sid, o["name"], o["starts"], o["ends"])).fetchone()["id"])
        outside("year_id", [(yid, o["sid"])])
        note("year.added", yid, name=o["name"])
    # names of classes: first out of the way, then the new ones, so that two classes may change their names, or a new one take the old name of another
    changes = p._of("class_change")
    many("update core.class set name = '~' || id where id = any(%s::uuid[])", [(o["class"],) for o in changes if o["name"] != o["before"]["name"]])
    many("update core.class k set name = x.name, grade = x.grade from unnest(%s::uuid[], %s::text[], %s::int[]) as x(id, name, grade) where k.id = x.id",
         [(o["class"], o["name"], o["grade"]) for o in changes])
    for o in changes:
        note("class.changed", o["class"], before=o["before"], after={"name": o["name"], "grade": o["grade"]})
    for o in p._of("class"):
        made[f"new:{o['ref']}"] = cid = str(c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, %s, %s) returning id",
                                                       (sid, real(o["year"]), o["grade"], o["name"])).fetchone()["id"])
        if o["sid"]:
            outside("class_id", [(cid, o["sid"])])
        note("class.added", cid, name=o["name"], grade=o["grade"])
    # e-mails likewise: two students may change theirs
    changes = p._of("student_change")
    many("update core.person set email = null where id = any(%s::uuid[])", [(o["person"],) for o in changes])
    many("""update core.person p set given_name = x.given, family_name = x.family, email = nullif(x.email, ''), shown_name = case when p.shown_name = p.given_name then x.given else p.shown_name end
            from unnest(%s::uuid[], %s::text[], %s::text[], %s::text[]) as x(id, given, family, email) where p.id = x.id""", [(o["person"], o["given"], o["family"], o["email"]) for o in changes])
    for o in changes:
        note("student.changed", o["person"], fields=[f["field"] for f in o["fields"]])
    many("update core.person set left_on = null where id = any(%s::uuid[])", [(o["person"],) for o in p._of("back")])
    for o in p._of("back"):
        note("student.returned", o["person"])
    new = p._of("student")
    fresh = [str(x["id"]) for x in c.execute("select core.uuid7() as id from generate_series(1, %s)", (len(new),)).fetchall()]
    made |= {o["ref"]: pid for o, pid in zip(new, fresh)}
    language = "'" + school["language"].replace("'", "''") + "'"
    many(f"""insert into core.person (id, school_id, kind, given_name, family_name, shown_name, email, language)
             select x.id, core.this_school(), 'student', x.given, x.family, x.given, nullif(x.email, ''), {language} from unnest(%s::uuid[], %s::text[], %s::text[], %s::text[]) as x(id, given, family, email)""",
         [(made[o["ref"]], o["given"], o["family"], o["email"]) for o in new])
    many("insert into core.role (person_id, school_id, role) select x.id, core.this_school(), 'student' from unnest(%s::uuid[]) as x(id)", [(pid,) for pid in fresh])
    outside("person_id", [(made[o["ref"]], o["sid"]) for o in new if o["sid"]])
    for pid in fresh:
        note("student.added", pid)
    gone, joined = [(o["class"], o["person"]) for o in p._of("leave_class")], [(real(o["class"]), real(o["person"])) for o in p._of("join")]
    many("delete from core.class_student s using unnest(%s::uuid[], %s::uuid[]) as x(class_id, person_id) where s.class_id = x.class_id and s.person_id = x.person_id", gone)
    many("""insert into core.class_student (class_id, person_id, school_id) select x.class_id, x.person_id, core.this_school() from unnest(%s::uuid[], %s::uuid[]) as x(class_id, person_id)
            on conflict do nothing""", joined)
    for what, rows in (("student.left_class", gone), ("student.joined_class", joined)):
        for cid, pid in rows:
            note(what, pid, class_id=cid)
    crew.apply(c, p, many, outside, real, note)
    counts = p.counts()
    if log:
        with c.pipeline():  # thousands of lines, without waiting for the answer to each
            for what, target, detail in notes:
                events.audit(c, me, what, target, source=kind, **detail)
            events.audit(c, me, "roster.imported", sid, source=kind, counts=counts)
    return counts
