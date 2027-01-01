"""Teachers, parents and those who have left, in a list that comes by itself (oneroster.py). A file brings students only; a program that the school has connected may bring these too,
if the office has switched it on.

- Who is who: the ID of the other program, or the e-mail together with the name. Everything else that looks like somebody of the school is not decided here: it stands under
  "unclear", nothing of it is brought in, and the office puts it right in its own list (the e-mail), after which the next run finds the person.
- Nobody gets the rights of the office from another program, and nobody who has them is changed or marked as gone by one. A new teacher still needs the start code of the office.
- Gone: somebody whom this program had brought (he has its ID) and whom it has deleted or switched off, or who is missing in a whole list. He is marked as gone, as the office would do
  it, never deleted. Who was never in the other program stays. How many may go at once says the source (runs.py).
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import psycopg

from .files import LONGEST, EMAIL, Adult, same_name, same_text

if TYPE_CHECKING:
    from .roster import Plan, _Compare

OURS = ("gone", "adult", "adult_change", "adult_back", "adult_link", "child", "no_child", "teach", "no_teach")


def counts(p: Plan) -> dict[str, int]:
    """Only what there is, so that the preview of a file stays as it was."""
    kinds = lambda op, kind: sum(1 for o in p._of(op) if o["kind"] == kind)
    n = {"gone": len(p._of("gone")), "teachers": kinds("adult", "staff"), "parents": kinds("adult", "guardian"), "adults_changed": len(p._of("adult_change", "adult_back", "adult_link")),
         "children": len(p._of("child", "no_child")), "teaching": len(p._of("teach", "no_teach"))}
    return {k: v for k, v in n.items() if v}


def taken(p: Plan) -> int:
    """How many people this list would take away: who is marked as gone, and who loses his class without getting another one. This number has a limit."""
    return len(p._of("gone")) + sum(1 for m in p.moved() if m["leaves"] and not m["joins"])


def shown(p: Plan) -> dict:
    found = [o for o in p.ops if o["op"] in OURS]
    if not found and not p.unclear:
        return {}
    pick = lambda o, *keys: {k: o[k] for k in keys}
    return {"gone": [pick(o, "uid", "kind", "given", "family") for o in p._of("gone")],
            "adults": [pick(o, "kind", "given", "family", "email") for o in p._of("adult")],
            "adults_changed": [pick(o, "uid", "kind", "given", "family", "fields") for o in p._of("adult_change")] + [pick(o, "uid", "kind", "given", "family") | {"fields": []} for o in p._of("adult_back", "adult_link")],
            "children": [pick(o, "parent", "child") | {"on": o["op"] == "child"} for o in p._of("child", "no_child")],
            "teaching": [pick(o, "teacher", "class_name", "subject_name") | {"on": o["op"] == "teach"} for o in p._of("teach", "no_teach")],
            "unclear": p.unclear}


def add(x: _Compare, *, whole: bool, gone: set[str], staff: bool, parents: bool, day: date) -> None:
    """Goes on where the comparison of the students ended. gone: the ids that the other program names as deleted."""
    c, r, p = x.c, x.r, x.p
    r.notes.pop("off", None)  # "switched off there, stays here": here he goes
    people = {str(q["id"]): q for q in c.execute("""select p.id, p.uid, p.kind, p.given_name, p.family_name, coalesce(lower(p.email), '') as email, p.left_on,
                                                           coalesce((select array_agg(role) from core.role r where r.person_id = p.id), '{}') as roles from core.person p""").fetchall()}
    by_sid = {sid: pid for pid, sid in x.maps["person"].items()}
    kinds = {"student"} | ({"staff"} if staff else set()) | ({"guardian"} if parents else set())
    who: dict[str, str] = {}  # the id there -> who it is here, or new:<id>
    for s in r.students:
        if (w := x.who.get(s.key)) and not s.off:
            who[s.sid] = w.pid or f"new:{w.key}"
    adults = [a for a in r.adults if a.kind in kinds]
    _adults(x, adults, people, by_sid, who)
    here = {s.sid for s in r.students if not s.off} | {a.sid for a in r.adults if not a.off}
    for pid, sid in x.maps["person"].items():
        q = people[pid]
        if q["left_on"] or q["kind"] not in kinds or sid in here or not (whole or sid in gone):
            continue
        if "school_admin" in q["roles"]:
            r.note("admin_stays", f"{q['given_name']} {q['family_name']}")
            continue
        p.add(op="gone", person=pid, uid=q["uid"], kind=q["kind"], given=q["given_name"], family=q["family_name"], on=day.isoformat())
    left = {o["person"] for o in p._of("gone")}
    p.absent = [a for a in p.absent if a["uid"] not in {people[pid]["uid"] for pid in left}]
    if parents:
        _children(x, adults, people, who, left)
    if staff:
        _teaching(x, adults, people, who, whole)


def _adults(x: _Compare, adults: list[Adult], people: dict[str, dict], by_sid: dict[str, str], who: dict[str, str]) -> None:
    p = x.p
    mail = {q["email"]: pid for pid, q in people.items() if q["email"] and not q["left_on"]}
    for o in p._of("student", "student_change"):  # a student of this list has it now
        if o["email"]:
            mail[o["email"]] = o.get("person", o.get("ref", ""))
    named: dict[tuple[str, str], list[str]] = {}
    for pid, q in people.items():
        named.setdefault((q["kind"], same_name(q["given_name"], q["family_name"])), []).append(pid)
    seen: set[str] = set()
    for a in adults:
        x.clock.tick()
        name = f"{a.given} {a.family}".strip()
        unclear = lambda why, n=name, k=a.kind: p.unclear.append({"kind": k, "name": n, "why": why})
        pid = by_sid.get(a.sid, "")
        if a.off:
            continue
        if not a.given or max(len(a.given), len(a.family)) > LONGEST["name"] or a.email and (len(a.email) > LONGEST["email"] or not EMAIL.match(a.email)):
            unclear("row")
            continue
        if pid and people[pid]["kind"] != a.kind:  # a teacher who is a parent too: here he is one person of one kind
            unclear("both")
            continue
        holder = mail.get(a.email, "") if a.email else ""
        twins = named.get((a.kind, same_name(a.given, a.family)), [])
        link = False
        if not pid:
            if holder and holder in twins and holder not in x.maps["person"]:
                pid, link = holder, True
            elif holder:
                unclear("email")
                continue
            elif any(t not in x.maps["person"] for t in twins):
                unclear("name")
                continue
        elif holder and holder != pid:
            unclear("email")
            continue
        if pid and pid in seen:
            unclear("twice")
            continue
        if not pid:
            ref = who[a.sid] = f"new:a:{a.sid}"
            p.add(op="adult", ref=ref, kind=a.kind, given=a.given, family=a.family, email=a.email, sid=a.sid)
        else:
            q = people[pid]
            if "school_admin" in q["roles"]:  # only the office itself changes the office
                x.r.note("admin_stays", name)
                who[a.sid] = pid
                continue
            seen.add(pid)
            who[a.sid] = pid
            about = {"uid": q["uid"], "kind": a.kind, "given": q["given_name"], "family": q["family_name"]}
            if link:
                p.add(op="adult_link", person=pid, sid=a.sid, **about)
            if q["left_on"]:
                p.add(op="adult_back", person=pid, **about)
            now, was = {"given": a.given, "family": a.family, "email": a.email or q["email"]}, {"given": q["given_name"], "family": q["family_name"], "email": q["email"]}
            if fields := [{"field": f, "before": was[f], "after": now[f]} for f in was if was[f] != now[f]]:
                p.add(op="adult_change", person=pid, now=now, fields=fields, **about)
        if a.email:
            mail[a.email] = who[a.sid]


def _said(people: dict[str, dict], names: dict[str, str], ref: str) -> str:
    return names.get(ref) or f"{people[ref]['given_name']} {people[ref]['family_name']}".strip()


def _names(p: Plan) -> dict[str, str]:
    return {o["ref"]: f"{o['given']} {o['family']}".strip() for o in p._of("student", "adult")}


def _children(x: _Compare, adults: list[Adult], people: dict[str, dict], who: dict[str, str], left: set[str]) -> None:
    """Whose parent somebody is: what the row of the child says counts as a whole; the row of the parent only adds. Parents whom the office wrote down itself stay."""
    p, names = x.p, _names(x.p)
    parents = {a.sid: who[a.sid] for a in adults if a.kind == "guardian" and a.sid in who}
    by_ref = {ref: sid for sid, ref in parents.items()} | {pid: sid for pid, sid in x.maps["person"].items() if people[pid]["kind"] == "guardian" and pid not in left}
    want = {(by, who[child]) for child, by_ids in x.r.agents.items() if child in who for a in by_ids if (by := parents.get(a) or next((ref for ref, sid in by_ref.items() if sid == a), ""))}
    want |= {(parents[a.sid], who[k]) for a in adults if a.sid in parents for k in a.children if k in who}
    have = {(str(g["guardian_id"]), str(g["student_id"])) for g in x.c.execute("select guardian_id, student_id from core.guardian_of").fetchall()}
    for by, child in sorted(want - have):
        p.add(op="child", guardian=by, student=child, parent=_said(people, names, by), child=_said(people, names, child))
    told = {who[child] for child in x.r.agents if child in who}
    for by, child in sorted(have - want):
        if child in told and by in by_ref:
            p.add(op="no_child", guardian=by, student=child, parent=_said(people, names, by), child=_said(people, names, child))


def _teaching(x: _Compare, adults: list[Adult], people: dict[str, dict], who: dict[str, str], whole: bool) -> None:
    """Who teaches which class: only in subjects that the school has here. Another program names them in its own words, so a name that is not the same is only said."""
    p, c, names = x.p, x.c, _names(x.p)
    subject: dict[str, tuple[str, str]] = {}
    for s in c.execute("select id, code, name from core.subject").fetchall():
        subject[same_text(s["code"])] = subject[same_text(s["name"])] = (str(s["id"]), s["name"])
    of_class: dict[str, list[tuple[str, str]]] = {}
    for sid, ref in x.class_ref.items():
        said = x.r.subjects.get(sid, [])
        of_class[ref] = [subject[same_text(w)] for w in said if same_text(w) in subject]
        for w in said:
            if same_text(w) not in subject:
                x.r.note("no_subject", w)
        if not said:
            x.r.note("no_subject_said", x.p.classes.get(ref, ""))
    have = {(str(t["person_id"]), str(t["class_id"]), str(t["subject_id"])) for t in c.execute("select person_id, class_id, subject_id from core.teaches").fetchall()}
    for a in adults:
        ref = who.get(a.sid, "")
        if a.kind != "staff" or not ref:
            continue
        mine = {(ref, cref, sid): (p.classes.get(cref, ""), name) for k in a.teaches if (cref := x.class_ref.get(k)) not in (None, "", "?") for sid, name in of_class[cref]}
        about = lambda key, words: {"person": key[0], "class": key[1], "subject": key[2], "teacher": _said(people, names, ref), "class_name": words[0], "subject_name": words[1]}
        for key in sorted(mine.keys() - have):
            p.add(op="teach", **about(key, mine[key]))
        if whole or a.sid in x.r.taught:  # a class that the other program gave, in a subject that it names, and no longer with this teacher
            for cref, subjects in of_class.items():
                for sid, name in subjects:
                    key = (ref, cref, sid)
                    if key in have and key not in mine:
                        p.add(op="no_teach", **about(key, (p.classes.get(cref, ""), name)))


def apply(c: psycopg.Connection, p: Plan, many, outside, real, note) -> None:
    """After the students, in the same transaction (roster.apply)."""
    if not any(o["op"] in OURS for o in p.ops):
        return
    new = p._of("adult")
    made: dict[str, str] = {}
    for o in new:
        made[o["ref"]] = pid = str(c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, email, language)
                                               values (core.this_school(), %s, %s, %s, %s, nullif(%s, ''), (select language from core.school)) returning id""",
                                            (o["kind"], o["given"], o["family"], f"{o['given']} {o['family']}".strip(), o["email"])).fetchone()["id"])
        role = "teacher" if o["kind"] == "staff" else "guardian"
        c.execute("insert into core.role (person_id, school_id, role) values (%s, core.this_school(), %s)", (pid, role))
        note("masters.rights_given", pid, before={}, after={role: ""})
    to = lambda ref: made.get(ref) or real(ref)
    outside("person_id", [(made[o["ref"]], o["sid"]) for o in new] + [(o["person"], o["sid"]) for o in p._of("adult_link")])
    for o in p._of("adult_back"):
        c.execute("update core.person set left_on = null where id = %s", (o["person"],))
        note("masters.person_back", o["person"], on=None)
    changes = p._of("adult_change")
    many("update core.person set email = null where id = any(%s::uuid[])", [(o["person"],) for o in changes])
    for o in changes:
        now = o["now"]
        c.execute("""update core.person p set given_name = %(given)s, family_name = %(family)s, email = nullif(%(email)s, ''),
                       shown_name = case when p.shown_name = btrim(p.given_name || ' ' || p.family_name) then btrim(%(given)s || ' ' || %(family)s) else p.shown_name end where id = %(id)s""", now | {"id": o["person"]})
        note("person.changed", o["person"], fields=[f["field"] for f in o["fields"]])
    for o in p._of("gone"):
        c.execute("update core.person set left_on = %s where id = %s and not exists (select from core.role r where r.person_id = core.person.id and r.role = 'school_admin')", (o["on"], o["person"]))
        note("masters.person_left", o["person"], on=o["on"])
    many("delete from core.guardian_of g using unnest(%s::uuid[], %s::uuid[]) as x(a, b) where g.guardian_id = x.a and g.student_id = x.b", [(o["guardian"], o["student"]) for o in p._of("no_child")])
    many("insert into core.guardian_of (guardian_id, student_id, school_id) select x.a, x.b, core.this_school() from unnest(%s::uuid[], %s::uuid[]) as x(a, b) on conflict do nothing",
         [(to(o["guardian"]), to(o["student"])) for o in p._of("child")])
    for o in p._of("child", "no_child"):
        note("masters.guardian_changed", to(o["guardian"]), child=to(o["student"]), on=o["op"] == "child")
    many("delete from core.teaches t using unnest(%s::uuid[], %s::uuid[], %s::uuid[]) as x(p, k, s) where t.person_id = x.p and t.class_id = x.k and t.subject_id = x.s",
         [(o["person"], o["class"], o["subject"]) for o in p._of("no_teach")])
    many("insert into core.teaches (person_id, class_id, subject_id, school_id) select x.p, x.k, x.s, core.this_school() from unnest(%s::uuid[], %s::uuid[], %s::uuid[]) as x(p, k, s) on conflict do nothing",
         [(to(o["person"]), real(o["class"]), o["subject"]) for o in p._of("teach")])
    for o in p._of("teach", "no_teach"):
        note("teacher.class", to(o["person"]), class_id=real(o["class"]), subject_id=o["subject"], on=o["op"] == "teach")
