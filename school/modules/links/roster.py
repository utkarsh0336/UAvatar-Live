"""A student list of one school, out of the database and into it (module 11, task 11.2).

Out: the active students with their classes and school years, under the ids that another program gave them (links.outside) or else their U Avatar IDs.
In: first a plan, which changes nothing, names every fault, and says name by name and field by field what would change; then the same plan, all of it or nothing,
in one transaction. Nobody is deleted because he is missing in a file.

Who is who:
- An ID decides first: the one of the other program (links.outside) or the U Avatar ID. Classes and school years too are known by their ID; only one without an ID
  of the other program is found by its title, and never if another row of the same list has it by its ID.
- Then the e-mail together with the name.
- Then the name together with the class, if exactly one student of the school and exactly one row of the list have them and their e-mails do not differ.
- Everything else that has the name of a student of the school, or of another row, is a question to the office: the same student, or another one with the same name?
  It is never decided silently, and nothing is saved while a question is open. The answers are kept nowhere: they come with the list.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field

import psycopg

from school import events, ids
from school.offers import ask
from school.people import Person

from .files import Clock, Faults, Klass, Roster, Student, Year, same_name

SAVED_AT_ONCE = 1000  # rows in one insert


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


def read_school(c: psycopg.Connection) -> Roster:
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
                "classes": n("class"), "class_changes": n("class_change"), "years": n("year"), "not_in_file": len(self.absent), "others": self.others}

    def shown(self, kind: str, where: str) -> dict:
        """Everything that would happen, name by name and field by field: what stands here is what apply() does, and nothing else."""
        pick = lambda o, *keys: {k: o[k] for k in keys}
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
            "faults": [f.said() for f in self.faults[:1000]], "more_faults": max(0, len(self.faults) - 1000),
        }


@dataclass
class _Who:
    """One student after all rows that mean him were found."""
    pid: str  # "" for a new one
    rows: list[Student]

    def first(self, what: str) -> str:
        return next((v for v in (getattr(s, what) for s in self.rows) if v), "")

    @property
    def classes(self) -> list[str]:
        return list(dict.fromkeys(k for s in self.rows for k in s.classes))


def plan(c: psycopg.Connection, r: Roster, kind: str, faults: Faults, answers: dict[str, str] | None = None, clock: Clock | None = None) -> Plan:
    """What would change, every question and every fault. Changes nothing."""
    return _Compare(c, r, kind, faults, answers or {}, clock or Clock()).run()


class _Compare:
    def __init__(self, c: psycopg.Connection, r: Roster, kind: str, faults: Faults, answers: dict[str, str], clock: Clock) -> None:
        self.c, self.r, self.oneroster, self.faults, self.answers, self.clock = c, r, kind == "oneroster", faults, answers, clock
        self.p = Plan(faults=faults, others=r.others, notes=r.notes)
        self.maps = _maps(c)
        self.school = c.execute("select id, uid from core.school").fetchone()
        self.where = r.where or "users.csv"

    def run(self) -> Plan:
        self._school()
        self._years()
        self._classes()
        self._people()
        return self.p

    def _ask(self, key: str, of: str, why: str, row: int, choices: list[dict], **about) -> str:
        """The answer of the office to this question, "" while there is none. An answer that is no choice (any more) is none."""
        answer = self.answers.get(key, "")
        answer = answer if answer == "new" or answer in {x["id"] for x in choices} else ""
        self.p.questions.append({"key": key, "of": of, "why": why, "row": row, "choices": choices, "answer": answer, **about})
        return answer

    # ---- the school: whose list it is is noted once; a list of another school is refused

    def _school(self) -> None:
        sid = self.r.org_sid
        if self.oneroster and sid and ids.tidy(sid) != self.school["uid"] and sid != self.school["uid"]:
            own = self.maps["school"].get("school")
            if own and own != sid:
                self.faults.add("orgs.csv", 2, "sourcedId", "two_schools", self.r.org_name or sid)
            elif not own:
                self.p.add(op="school", sid=sid)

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
                    self.faults.add(self.where, k.row, "School year", "unknown_year", k.year or "-")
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
        plain = (lambda name: name) if self.oneroster else same_name
        by_name = {(str(k["year_id"]), plain(k["name"])): cid for cid, k in own.items()}
        where, column = ("classes.csv", "title") if self.oneroster else (self.where, "Class")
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
                self.faults.add(where, k.row, "grades" if self.oneroster else "Grade", "grade_needed", k.name)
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
        self.named: dict[str, list[str]] = {}
        for pid, s in own.items():
            self.named.setdefault(same_name(s["given_name"], s["family_name"]), []).append(pid)
        self.mail = {s["email"]: pid for pid, s in own.items() if s["email"] and not s["left_on"]}
        self.rows: dict[str, list[Student]] = {}
        for s in self.r.students:
            self.rows.setdefault(same_name(s.given, s.family), []).append(s)
        self.who: dict[str, _Who] = {}  # the key of a row -> who it is; a row with an open question is not in it
        self.by_pid: dict[str, _Who] = {}
        whos: list[_Who] = []

        # first everybody whose ID the school knows
        by_sid = {sid: pid for pid, sid in self.maps["person"].items()}
        by_uid = {s["uid"]: pid for pid, s in own.items()}
        for s in self.r.students:
            if s.sid and (pid := by_sid.get(s.sid) or by_uid.get(ids.tidy(s.sid) or s.sid)):
                if pid in self.by_pid:
                    self.faults.add(self.where, s.row, "sourcedId" if self.oneroster else "ID", "duplicate_id", s.sid)
                    continue
                self.who[s.key] = self.by_pid[pid] = _Who(pid, [s])
                whos.append(self.by_pid[pid])
        self.by_id = set(self.by_pid)
        # then the others, in the order of the list
        for s in self.r.students:
            self.clock.tick()
            if s.key in self.who or (s.sid and by_sid.get(s.sid, by_uid.get(ids.tidy(s.sid) or s.sid)) in self.by_id):
                continue
            if s.off:  # switched off in the other program and not known here: he does not come in
                self.r.note("off_new", f"{s.given} {s.family}")
                continue
            found = self._find(s)
            if found == "?":
                continue
            if found.startswith("="):  # the same student as another row
                w = self.who[found[1:]]
                w.rows.append(s)
            elif found in self.by_pid:
                w = self.by_pid[found]
                w.rows.append(s)
            else:
                w = _Who(found, [s])
                whos.append(w)
                if found:
                    self.by_pid[found] = w
            self.who[s.key] = w
        self._ops(whos)

    def _different(self, s: Student, t: Student) -> bool:
        """Surely two people: two IDs, or two e-mails."""
        return bool(s.sid and t.sid) or bool(s.email and t.email and s.email != t.email)

    def _refs(self, s: Student) -> set[str]:
        return {ref for k in s.classes if (ref := self.class_ref.get(k))}

    def _find(self, s: Student) -> str:
        """Who this row is: the id of a student of the school; "=<key>" the same as another row; "" somebody new; "?" the office has to say it first."""
        own, name, here = self.own, same_name(s.given, s.family), self._refs(s)
        foreign = lambda pid: bool(s.sid) and (pid in self.by_id or pid in self.maps["person"])  # he has an ID of his own in the other program, this row has another one
        mail = self.mail.get(s.email, "") if s.email else ""
        namesakes = self.named.get(name, [])
        if mail and mail not in self.by_id:
            if mail in namesakes and not foreign(mail):
                return mail  # the e-mail and the name
            return self._answer(s, "new_id" if mail in namesakes else "email", [mail], [])
        if mail and not s.sid and mail in namesakes:
            return mail  # an Excel row without an ID for a student who stands in the list with his ID as well
        if s.email and len(back := [pid for pid in namesakes if own[pid]["left_on"] and own[pid]["email"] == s.email and not foreign(pid)]) == 1:
            return back[0]  # he had left, with the same name and e-mail
        active = [pid for pid in namesakes if not own[pid]["left_on"] and not foreign(pid) and pid != mail]
        rows = [t for t in self.rows[name] if t is not s]
        if here:  # the name and the class, if exactly one student of the school and exactly one row have them and nothing speaks against it
            there = sorted(pid for pid in active if pid not in self.by_id and self.member.get(pid, set()) & here)
            alike = [t for t in self.rows[name] if not (t.key in self.who and self.who[t.key].pid in self.by_id) and not t.off and self._refs(t) & here]
            if len(there) == len(alike) == 1 and not (s.email and own[there[0]]["email"]):
                return there[0]
            if there and len(there) == len(alike) and not any(t.email or t.sid for t in alike):
                return there[alike.index(s)]  # as many students of this name in this class as rows that say no more than that: nothing changes for anybody
        left = [pid for pid in namesakes if own[pid]["left_on"] and not foreign(pid)]
        earlier = [t for t in rows if not self._different(s, t) and (t.row < s.row or t.sid) and not t.off and not (t.key in self.who and self.who[t.key].pid)]
        if not (active or left or earlier):
            return ""
        near = lambda pid: (bool(own[pid]["left_on"]), not (self.member.get(pid, set()) & here))  # who is in the school first, and of them who sits in this class
        return self._answer(s, "name" if active or left else "twice", sorted(active + left, key=near)[:8], earlier[:8])

    def _answer(self, s: Student, why: str, pids: list[str], rows: list[Student]) -> str:
        """Puts the question to the office, or takes the answer that came with the list."""
        said = self.answers.get(s.key, "")
        if said.startswith("=") and (t := next((t for t in self.rows[same_name(s.given, s.family)] if t.key == said[1:]), None)) and t.key in self.who and t not in rows and not self._different(s, t):
            rows = [*rows, t]  # the other row has got its own answer meanwhile
        names = lambda refs: sorted({self.p.classes[ref] for ref in refs if ref in self.p.classes})
        choices = [{"id": self.own[pid]["uid"], "uid": self.own[pid]["uid"], "row": 0, "given": self.own[pid]["given_name"], "family": self.own[pid]["family_name"], "email": self.own[pid]["email"],
                    "classes": names(self.member.get(pid, ())), "left": bool(self.own[pid]["left_on"]), "sid": self.maps["person"].get(pid, "")} for pid in pids]
        choices += [{"id": f"={t.key}", "uid": "", "row": t.row, "given": t.given, "family": t.family, "email": t.email, "classes": names(self._refs(t)), "left": False, "sid": t.sid} for t in rows]
        answer = self._ask(s.key, "student", why, s.row, choices, given=s.given, family=s.family, email=s.email, classes=names(self._refs(s)), sid=s.sid)
        if answer == "new":
            return ""
        if answer.startswith("="):
            return answer if answer[1:] in self.who else "?"  # the other row waits for its own answer first
        return next((pid for pid in pids if self.own[pid]["uid"] == answer), "?")

    def _ops(self, whos: list[_Who]) -> None:
        """What happens to each student, and the e-mails of the school afterwards: each belongs to one active person."""
        p, own, columns = self.p, self.own, ("givenName", "familyName", "email") if self.oneroster else ("Given name", "Family name", "E-mail")
        years = {ref for ref in self.year_ref.values() if ref and not ref.startswith("new:")} if self.r.seats else set()
        holds: dict[str, str] = {}  # e-mail -> who has it afterwards
        coming = {w.pid for w in whos if w.pid}
        for x in self.c.execute("select id, lower(email) as email from core.person where email is not null and left_on is null").fetchall():
            if str(x["id"]) not in coming:
                holds[x["email"]] = str(x["id"])
        after: list[tuple[_Who, str]] = []
        for w in whos:  # those whose e-mail stands in the list come first, then those who keep the one they had
            mails = {s.email for s in w.rows if s.email}
            if len(mails) > 1:
                self.faults.add(self.where, w.rows[-1].row, columns[2], "two_emails", min(mails - {w.rows[-1].email}))
            after.append((w, w.first("email")))
        email_of: dict[int, str] = {}
        for w, email in sorted(after, key=lambda x: not x[1]):
            row, had = w.rows[0], own.get(w.pid)
            if email:
                if holds.get(email):
                    self.faults.add(self.where, next(s.row for s in w.rows if s.email), columns[2], "email_taken", email)
            elif had:
                email = had["email"]
                if email and holds.get(email):  # somebody else has it now: he had left, or this list gives it away
                    email = ""
            if email:
                holds[email] = w.pid or row.key
            email_of[id(w)] = email
        for w in whos:
            self.clock.tick()
            given, family, email, sid = w.first("given"), w.first("family"), email_of[id(w)], w.first("sid")
            refs = [self.class_ref[k] for k in w.classes if self.class_ref.get(k) not in (None, "", "?")]
            if not w.pid:
                ref = f"new:{w.rows[0].key}"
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
                    if str(self.own_class[cid]["year_id"]) in years:
                        p.add(op="leave_class", person=w.pid, **{"class": cid})
            if len(p.ops) == before:
                p.same += 1
        asked = {x["id"] for q in p.questions if not q["answer"] for x in q["choices"]}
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

def tried(c: psycopg.Connection, me: Person, p: Plan, kind: str) -> None:
    """The same work as saving, thrown away at once: whatever the database would refuse becomes a fault of the preview, never an error after it."""
    try:
        with c.transaction():
            apply(c, me, p, kind, log=False)
            raise psycopg.Rollback
    except (psycopg.IntegrityError, psycopg.DataError, psycopg.errors.RaiseException) as e:
        logging.getLogger("school.links").warning("a list that the preview found clean could not be saved: %s", type(e).__name__)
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
    counts = p.counts()
    if log:
        with c.pipeline():  # thousands of lines, without waiting for the answer to each
            for what, target, detail in notes:
                events.audit(c, me, what, target, source=kind, **detail)
            events.audit(c, me, "roster.imported", sid, source=kind, counts=counts)
    return counts
