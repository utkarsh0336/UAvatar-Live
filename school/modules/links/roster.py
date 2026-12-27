"""A student list of one school, out of the database and into it (module 11, task 11.2).

Out: the active students with their classes and school years, under the ids that another program gave them (links.outside) or else their U Avatar IDs.
In: first a plan, which changes nothing and names every fault; then the same plan, all of it or nothing, in one transaction. Who is already there is found
again, by the id of the other program, by the U Avatar ID or (Excel without an ID) by name and class: the same file twice makes nobody twice,
and a student who had left comes back instead of being made again. Nobody is deleted because he is missing in a file.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import psycopg

from school import events, ids
from school.people import Person

from .files import Faults, Klass, Roster, Student, Year


def _maps(c: psycopg.Connection) -> dict[str, dict]:
    m: dict[str, dict] = {"person": {}, "class": {}, "year": {}, "school": {}}
    for r in c.execute("select kind, sourced_id, coalesce(person_id, class_id, year_id) as row_id from links.outside").fetchall():
        m[r["kind"]][str(r["row_id"]) if r["row_id"] else "school"] = r["sourced_id"]
    return m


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
    same: int = 0
    not_in_file: int = 0
    others: int = 0

    def add(self, **op) -> None:
        self.ops.append(op)

    @property
    def mark(self) -> str:
        return hashlib.sha256(json.dumps(self.ops, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]

    def shown(self, kind: str, where: str, most: int = 200) -> dict:
        count = lambda op: sum(1 for o in self.ops if o["op"] == op)
        listed = lambda op, keys: [{k: o.get(k) for k in keys} for o in self.ops if o["op"] == op][:most]
        moved = {o["person"] for o in self.ops if o["op"] in ("join", "leave_class") and not str(o["person"]).startswith("new:")}
        return {
            "kind": kind, "where": where, "plan": self.mark, "ready": not self.faults,
            "counts": {"new": count("student"), "changed": count("student_change"), "back": count("back"), "moved": len(moved), "same": self.same,
                       "classes": count("class"), "years": count("year"), "not_in_file": self.not_in_file, "others": self.others},
            "new": listed("student", ("given", "family", "classes", "sid")),
            "changed": listed("student_change", ("given", "family", "before")),
            "back": listed("back", ("given", "family")),
            "classes": listed("class", ("name", "grade", "year_name")),
            "years": listed("year", ("name", "starts", "ends")),
            "faults": [f.said() for f in self.faults[:1000]],
            "more_faults": max(0, len(self.faults) - 1000),
        }


def plan(c: psycopg.Connection, r: Roster, kind: str, faults: Faults) -> Plan:
    """What would change, and every fault. Changes nothing."""
    p = Plan(faults=faults, others=r.others)
    m = _maps(c)
    school = c.execute("select uid from core.school").fetchone()
    # the school: a list of another program's school is noted once; a list of a different one is refused
    if kind == "oneroster" and r.org_sid and r.org_sid != school["uid"]:
        own = m["school"].get("school")
        if own and own != r.org_sid:
            faults.add("orgs.csv", 2, "sourcedId", "two_schools", r.org_sid)
        elif not own:
            p.add(op="school", sid=r.org_sid)
    # school years
    years = {str(y["id"]): y for y in c.execute("select id, name from core.year").fetchall()}
    year_of_sid = {sid: yid for yid, sid in m["year"].items()}
    by_name = {y["name"]: yid for yid, y in years.items()}
    year_ref: dict[str, str] = {}  # the year of a class in the file -> its id, or new:<sid>
    year_names: dict[str, str] = {}
    new_names: set[str] = set()
    if kind == "oneroster":
        for y in r.years:
            yid = year_of_sid.get(y.sid) or (y.sid if y.sid in years else None) or by_name.get(y.name)
            if yid:
                year_ref[y.sid], year_names[y.sid] = yid, years[yid]["name"]
                if y.sid != yid and yid not in m["year"]:
                    p.add(op="map_year", year=yid, sid=y.sid)
            elif y.name in new_names:
                faults.add("academicSessions.csv", y.row, "title", "duplicate_id", y.name)
            else:
                new_names.add(y.name)
                year_ref[y.sid], year_names[y.sid] = f"new:{y.sid}", y.name
                p.add(op="year", ref=y.sid, name=y.name, starts=y.starts, ends=y.ends, sid=y.sid)
    else:
        for k in r.classes:
            if k.year in by_name:
                year_ref[k.year], year_names[k.year] = by_name[k.year], k.year
            elif k.year not in year_ref:
                faults.add(r.where, k.row, "School year", "unknown_year", k.year or "-")
                year_ref[k.year] = ""
    # classes
    classes = {str(k["id"]): k for k in c.execute("select id, uid, name, grade, year_id from core.class").fetchall()}
    class_of_sid = {sid: cid for cid, sid in m["class"].items()} | {k["uid"]: cid for cid, k in classes.items() if cid not in m["class"]}
    class_by_name = {(str(k["year_id"]), k["name"]): cid for cid, k in classes.items()}
    class_ref: dict[str, str] = {}
    new_class_names: dict[str, str] = {}
    names_taken = set(class_by_name)
    where = "classes.csv" if kind == "oneroster" else r.where
    for k in r.classes:
        ref = k.sid or f"{k.year}|{k.name}"
        yid = year_ref.get(k.year, "")
        if not yid:
            continue
        cid = (class_of_sid.get(k.sid) if k.sid else None) or class_by_name.get((yid, k.name))
        if cid:
            class_ref[ref] = cid
            had = classes[cid]
            grade = k.grade if k.grade is not None else had["grade"]
            if k.name != had["name"] or grade != had["grade"]:
                if k.name != had["name"] and (str(had["year_id"]), k.name) in names_taken:
                    faults.add(where, k.row, "title", "duplicate_id", k.name)
                else:
                    names_taken.add((str(had["year_id"]), k.name))
                    p.add(op="class_change", **{"class": cid}, name=k.name, grade=grade, before={"name": had["name"], "grade": had["grade"]})
            if k.sid and k.sid != had["uid"] and cid not in m["class"]:
                p.add(op="map_class", **{"class": cid}, sid=k.sid)
        elif k.grade is None:
            faults.add(where, k.row, "grades" if kind == "oneroster" else "Grade", "grade_needed", k.name)
        elif (yid, k.name) in names_taken:
            faults.add(where, k.row, "title" if kind == "oneroster" else "Class", "duplicate_id", k.name)
        else:
            names_taken.add((yid, k.name))
            class_ref[ref] = f"new:{ref}"
            new_class_names[f"new:{ref}"] = k.name
            p.add(op="class", ref=ref, name=k.name, grade=k.grade, year=yid, year_name=year_names.get(k.year, ""), sid=k.sid if k.sid else "")
    # students
    people = {str(s["id"]): s for s in c.execute("""select id, uid, given_name, family_name, coalesce(lower(email), '') as email, left_on from core.person
                                                     where kind = 'student'""").fetchall()}
    person_of_sid = {sid: pid for pid, sid in m["person"].items()}
    by_uid = {s["uid"]: pid for pid, s in people.items()}
    emails = {r2["email"]: str(r2["id"]) for r2 in c.execute("select id, lower(email) as email from core.person where email is not null and left_on is null").fetchall()}
    member: dict[str, set[str]] = {}
    for j in c.execute("select person_id, class_id from core.class_student").fetchall():
        member.setdefault(str(j["person_id"]), set()).add(str(j["class_id"]))
    by_name_class: dict[tuple[str, str, str], list[str]] = {}
    for pid, s in people.items():
        for cid in member.get(pid, ()):
            by_name_class.setdefault((s["given_name"], s["family_name"], cid), []).append(pid)
    touched_years = {v for v in year_ref.values() if v and not v.startswith("new:")}
    found: set[str] = set()
    columns = ("givenName", "familyName", "email") if kind == "oneroster" else ("Given name", "Family name", "E-mail")
    for s in r.students:
        pid = None
        if s.sid:
            pid = person_of_sid.get(s.sid) or by_uid.get(ids.tidy(s.sid) or s.sid)
        else:
            cid = next((class_ref.get(k) for k in s.classes if class_ref.get(k) and not class_ref[k].startswith("new:")), None)
            matches = by_name_class.get((s.given, s.family, cid), []) if cid else []
            if len(matches) > 1:
                faults.add(r.where, s.row, "Given name", "ambiguous_name", classes[cid]["name"])
                continue
            pid = matches[0] if matches else None
        if pid in found:
            faults.add(r.where if kind != "oneroster" else "users.csv", s.row, "sourcedId" if kind == "oneroster" else "ID", "duplicate_id", s.sid or f"{s.given} {s.family}")
            continue
        if s.email and emails.get(s.email, pid) != pid:
            faults.add(r.where if kind != "oneroster" else "users.csv", s.row, columns[2], "email_taken", s.email)
        targets = [class_ref[k] for k in s.classes if k in class_ref]
        if pid:
            before = len(p.ops)
            found.add(pid)
            had = people[pid]
            change = {k: v for k, v in (("given", s.given), ("family", s.family), ("email", s.email)) if v and v != had[{"given": "given_name", "family": "family_name", "email": "email"}[k]]}
            if s.family == "" and had["family_name"] and kind == "oneroster":
                change["family"] = ""
            if change:
                p.add(op="student_change", person=pid, given=s.given, family=change.get("family", had["family_name"]), email=s.email or had["email"],
                      before={"given": had["given_name"], "family": had["family_name"], "email": had["email"]})
            if had["left_on"]:
                p.add(op="back", person=pid, given=s.given, family=s.family)
            if s.sid and s.sid != had["uid"] and pid not in m["person"]:
                p.add(op="map_person", person=pid, sid=s.sid)
            now = member.get(pid, set())
            for cid in sorted(set(targets) - now):
                p.add(op="join", person=pid, **{"class": cid})
            for cid in sorted(now - set(targets)):
                if str(classes[cid]["year_id"]) in touched_years:
                    p.add(op="leave_class", person=pid, **{"class": cid})
            if len(p.ops) == before:
                p.same += 1
        else:
            ref = f"new:{s.sid or f'row{s.row}'}"
            p.add(op="student", ref=ref, given=s.given, family=s.family, email=s.email, sid=s.sid,
                  classes=[classes[t]["name"] if t in classes else new_class_names.get(t, "") for t in targets])
            for cid in targets:
                p.add(op="join", person=ref, **{"class": cid})
    p.not_in_file = sum(1 for pid, s in people.items() if not s["left_on"] and pid not in found)
    return p


def apply(c: psycopg.Connection, me: Person, p: Plan, kind: str) -> dict:
    """Everything of the plan, in the transaction of the call: if one step fails, nothing stays. Every change stands in the audit log."""
    school = c.execute("select id, language from core.school").fetchone()
    sid, made = str(school["id"]), {}
    note = lambda what, target, **detail: events.audit(c, me, what, str(target), source=kind, **detail)
    outside = lambda column, row_id, sourced: c.execute(f"insert into links.outside (school_id, {column}, sourced_id) values (%s, %s, %s)", (sid, row_id, sourced))
    real = lambda ref: made[ref] if str(ref).startswith("new:") else ref
    for o in p.ops:
        match o["op"]:
            case "school":
                c.execute("insert into links.outside (school_id, sourced_id) values (%s, %s)", (sid, o["sid"]))
                note("school.linked", sid, sourced_id=o["sid"])
            case "year":
                made[f"new:{o['ref']}"] = yid = str(c.execute("insert into core.year (school_id, name, starts_on, ends_on) values (%s, %s, %s, %s) returning id",
                                                               (sid, o["name"], o["starts"], o["ends"])).fetchone()["id"])
                outside("year_id", yid, o["sid"])
                note("year.added", yid, name=o["name"])
            case "map_year":
                outside("year_id", o["year"], o["sid"])
            case "class":
                made[f"new:{o['ref']}"] = cid = str(c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, %s, %s) returning id",
                                                               (sid, real(o["year"]), o["grade"], o["name"])).fetchone()["id"])
                if o["sid"]:
                    outside("class_id", cid, o["sid"])
                note("class.added", cid, name=o["name"], grade=o["grade"])
            case "class_change":
                c.execute("update core.class set name = %s, grade = %s where id = %s", (o["name"], o["grade"], o["class"]))
                note("class.changed", o["class"], before=o["before"], after={"name": o["name"], "grade": o["grade"]})
            case "map_class":
                outside("class_id", o["class"], o["sid"])
            case "student":
                pid = str(c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, email, language)
                                       values (%s, 'student', %s, %s, %s, %s, %s) returning id""",
                                    (sid, o["given"], o["family"], o["given"], o["email"] or None, school["language"])).fetchone()["id"])
                c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'student')", (pid, sid))
                made[o["ref"]] = pid
                if o["sid"]:
                    outside("person_id", pid, o["sid"])
                note("student.added", pid)
            case "student_change":
                c.execute("""update core.person set given_name = %s, family_name = %s, email = %s,
                             shown_name = case when shown_name = given_name then %s else shown_name end where id = %s""",
                          (o["given"], o["family"], o["email"] or None, o["given"], o["person"]))
                note("student.changed", o["person"], fields=sorted(k for k in ("given", "family", "email") if o[k] != o["before"][k]))
            case "back":
                c.execute("update core.person set left_on = null where id = %s", (o["person"],))
                note("student.returned", o["person"])
            case "map_person":
                outside("person_id", o["person"], o["sid"])
            case "join":
                c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s) on conflict do nothing", (real(o["class"]), real(o["person"]), sid))
                note("student.joined_class", real(o["person"]), class_id=real(o["class"]))
            case "leave_class":
                c.execute("delete from core.class_student where class_id = %s and person_id = %s", (o["class"], o["person"]))
                note("student.left_class", o["person"], class_id=o["class"])
    shown = p.shown(kind, "")
    note("roster.imported", sid, counts=shown["counts"])
    return shown["counts"]
