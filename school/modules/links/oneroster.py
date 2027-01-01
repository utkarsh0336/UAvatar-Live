"""The lists of a school over the line: OneRoster 1.2 and 1.1 as another program serves them (REST), and the marks back into it (gradebook).

    line = Line(address, token_address, client_id, secret)      a program of a school
    pulled = pull(line, org="")                                 the whole list
    pulled = changes(line, since, c, org="")                    only the people whose row or whose place in a class changed since then

What comes is turned into the same rows that a zip has, so that everything after it is the same work with the same checks (files.from_tables, roster.plan).
Sign-in: OAuth 2.0, client credentials, as the standard says it. The address of the program is the one of its rostering service, such as https://.../ims/oneroster/rostering/v1p2.

Written after the standards as they are known here, and tried against a small stand-in (stands.py). No real program was asked yet.
"""
from __future__ import annotations

import base64
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote, urlencode

import psycopg

from . import out
from .files import LONGEST, MOST_ROWS, Adult, Clock, Faults, Roster, bad, from_tables, unsafe_id, visible

AT_ONCE = 200  # rows in one answer
SECONDS = 240  # for everything together
AGAIN = timedelta(hours=1)  # two clocks differ, and a change can be written while we read: this much is asked for twice
MOST_SINGLE = 400  # people fetched one by one; more changes than that are a whole list
SCOPE = {"v1p2": ("https://purl.imsglobal.org/spec/or/v1p2/scope/roster.readonly", "https://purl.imsglobal.org/spec/or/v1p2/scope/gradebook.createput"),
         "v1p1": ("https://purl.imsglobal.org/spec/or/v1p1/scope/roster.readonly", "https://purl.imsglobal.org/spec/or/v1p1/scope/gradebook.createput")}
WHAT = {"academicSessions": "academicSessions", "orgs": "orgs", "classes": "classes", "users": "users", "enrollments": "enrollments"}
TEACHES, PARENT = {"teacher"}, {"parent", "guardian", "relative"}


class Line:
    def __init__(self, address: str, token_address: str, client_id: str, secret: str) -> None:
        self.base, self.token_address, self.client_id, self._secret = address.strip().rstrip("/"), token_address.strip(), client_id, secret
        self.version = "v1p1" if re.search(r"/v1p1$", self.base) else "v1p2"
        self._tokens: dict[str, str] = {}
        self.end = time.monotonic() + SECONDS

    def __repr__(self) -> str:  # never the secret, also not in a fault
        return f"Line({out.origin(self.base)})"

    def _token(self, scope: str) -> str:
        if scope not in self._tokens:
            given = base64.b64encode(f"{quote(self.client_id, safe='')}:{quote(self._secret, safe='')}".encode()).decode()
            said = out.ask("POST", self.token_address, headers={"Authorization": f"Basic {given}"}, form={"grant_type": "client_credentials", "scope": scope}, most=100_000).json()
            token = said.get("access_token") if isinstance(said, dict) else None
            if not isinstance(token, str) or not token or str(said.get("token_type", "bearer")).lower() != "bearer":
                raise out.NoAnswer("not_let_in")
            self._tokens[scope] = token
        return self._tokens[scope]

    def _left(self) -> float:
        left = self.end - time.monotonic()
        if left <= 0:
            raise out.NoAnswer("too_slow")
        return min(out.SECONDS, left)

    def rows(self, what: str, since: str = "") -> list[dict]:
        """Every row of one kind, page after page. Our own count leads through the pages, not an address that the other program names."""
        found: list[dict] = []
        most = MOST_ROWS[what]
        while True:
            ask = {"limit": str(AT_ONCE), "offset": str(len(found))} | ({"filter": f"dateLastModified>'{since}'"} if since else {})
            said = out.ask("GET", f"{self.base}/{what}?{urlencode(ask)}", token=self._token(SCOPE[self.version][0]), seconds=self._left())
            body = said.json()
            some = body.get(what) if isinstance(body, dict) else None
            if not isinstance(some, list) or not all(isinstance(x, dict) for x in some):
                raise out.NoAnswer("strange")
            found += some
            total = said.headers.get("x-total-count", "")
            if len(found) > most:
                raise out.NoAnswer("too_many")
            if not some or (len(found) >= int(total) if total.isdigit() else len(some) < AT_ONCE):
                return found

    def user(self, sid: str) -> dict | None:
        try:
            body = out.ask("GET", f"{self.base}/users/{quote(sid, safe='')}", token=self._token(SCOPE[self.version][0]), seconds=self._left()).json()
        except out.NoAnswer as no:
            if no.status == 404:
                return None
            raise
        said = body.get("user") if isinstance(body, dict) else None
        return said if isinstance(said, dict) and said.get("sourcedId") == sid else None

    def put(self, what: str, sid: str, one: str, row: dict) -> None:
        """Writes one row of the gradebook: a category, a quiz or the mark of one student. The same row twice is the same row."""
        base = self.base.replace("/rostering/", "/gradebook/")
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        out.ask("PUT", f"{base}/{what}/{quote(sid, safe='')}", token=self._token(SCOPE[self.version][1]), body={one: {"sourcedId": sid, "status": "active", "dateLastModified": now} | row}, seconds=self._left())


@dataclass
class Pulled:
    tables: dict[str, list[dict] | None]
    whole: bool
    gone: set[str] = field(default_factory=set)  # the ids that the other program names as deleted or switched off
    agents: dict[str, set[str]] = field(default_factory=dict)
    taught: set[str] = field(default_factory=set)
    subjects: dict[str, list[str]] = field(default_factory=dict)
    others: int = 0

    @property
    def nothing(self) -> bool:
        return not self.whole and not self.tables["users"] and not self.gone


class _Rows:
    """Turns what came into the rows of the files, with the same checks of every value as for a zip."""

    def __init__(self, faults: Faults, clock: Clock) -> None:
        self.faults, self.clock = faults, clock

    def text(self, value: object, where: str, row: int, column: str, most: int = LONGEST["other"], key: bool = False) -> str:
        value = "" if value is None else str(value).lower() if isinstance(value, bool) else str(value) if isinstance(value, (str, int, float)) else ""
        value = visible(value).strip()
        code = "too_long" if len(value) > most else "bad_sign" if bad(value) else "unsafe_id" if key and value and unsafe_id(value) else ""
        if code:
            self.faults.add(where, row, column, code, value)
        return "" if code else value

    def ref(self, value: object, where: str, row: int, column: str) -> str:
        return self.text(value.get("sourcedId") if isinstance(value, dict) else "", where, row, column, key=True)

    def refs(self, value: object, where: str, row: int, column: str) -> list[str]:
        return [x for v in (value if isinstance(value, list) else [])[:200] if (x := self.ref(v, where, row, column))]


def _raw(line: Line, since: str) -> dict[str, list[dict]]:
    """Years and classes always as a whole, they are few; of people and their places only the changes, when there is a time to ask from."""
    return {what: line.rows(what, since if what in ("users", "enrollments") else "") for what in WHAT}


def _active(row: dict) -> bool:
    return str(row.get("status", "active")).lower() in ("", "active")


def _tables(raw: dict[str, list[dict]], org: str, x: _Rows, whole: bool) -> Pulled:
    t: dict[str, list[dict] | None] = {k: [] for k in ("academicSessions", "orgs", "classes", "users", "roles", "enrollments")}
    p = Pulled(t, whole)
    orgs = [o for o in raw["orgs"] if _active(o) and (not org or o.get("sourcedId") == org)]
    for n, o in enumerate(orgs, 1):
        t["orgs"].append({"_row": n, "sourcedId": x.text(o.get("sourcedId"), "orgs.csv", n, "sourcedId", key=True), "name": x.text(o.get("name"), "orgs.csv", n, "name"), "type": x.text(o.get("type"), "orgs.csv", n, "type")})
    for n, s in enumerate(filter(_active, raw["academicSessions"]), 1):
        w = "academicSessions.csv"
        t["academicSessions"].append({"_row": n, "sourcedId": x.text(s.get("sourcedId"), w, n, "sourcedId", key=True), "title": x.text(s.get("title"), w, n, "title"), "type": x.text(s.get("type"), w, n, "type"),
                                      "startDate": x.text(s.get("startDate"), w, n, "startDate")[:10], "endDate": x.text(s.get("endDate"), w, n, "endDate")[:10], "parentSourcedId": x.ref(s.get("parent"), w, n, "parentSourcedId")})
    for n, k in enumerate(filter(_active, raw["classes"]), 1):
        w = "classes.csv"
        if org and x.ref(k.get("school"), w, n, "schoolSourcedId") not in ("", org):
            continue
        sid = x.text(k.get("sourcedId"), w, n, "sourcedId", key=True)
        t["classes"].append({"_row": n, "sourcedId": sid, "title": x.text(k.get("title"), w, n, "title"), "termSourcedIds": ",".join(x.refs(k.get("terms"), w, n, "termSourcedIds")),
                             "grades": ",".join(x.text(g, w, n, "grades") for g in (k.get("grades") or [])[:20]) if isinstance(k.get("grades") or [], list) else ""})
        said = k.get("subjects")
        p.subjects[sid] = [w2 for v in (said if isinstance(said, list) else [])[:20] if (w2 := x.text(v, w, n, "subjects"))]
    here = {k["sourcedId"] for k in t["classes"]}
    for n, u in enumerate(raw["users"], 1):
        x.clock.tick()
        user(p, u, n, org, x)
    # Programs let the place of somebody who has left, or a place in a class that has ended, stand as "active": such a place has ended with them
    ended = {k.get("sourcedId") for k in raw["classes"] if not _active(k)} | (p.gone - {u["sourcedId"] for u in t["users"]})
    for n, e in enumerate(raw["enrollments"], 1):
        x.clock.tick()
        w = "enrollments.csv"
        row = {"_row": n, "classSourcedId": x.ref(e.get("class"), w, n, "classSourcedId"), "userSourcedId": x.ref(e.get("user"), w, n, "userSourcedId"), "role": x.text(e.get("role"), w, n, "role").lower(),
               "beginDate": x.text(e.get("beginDate"), w, n, "beginDate")[:10], "endDate": x.text(e.get("endDate"), w, n, "endDate")[:10], "_on": _active(e)}
        row["_on"] = row["_on"] and not {row["classSourcedId"], row["userSourcedId"]} & ended
        if org and row["classSourcedId"] not in here and row["_on"]:
            continue  # a class of another school of the same program
        t["enrollments"].append(row)
    if whole:
        t["enrollments"] = [e for e in t["enrollments"] if e["_on"]]
    return p


def user(p: Pulled, u: dict, n: int, org: str, x: _Rows) -> None:
    w, t = "users.csv", p.tables
    sid = x.text(u.get("sourcedId"), w, n, "sourcedId", key=True)
    on = _active(u)
    if not on:
        if sid:
            p.gone.add(sid)
        return
    roles = [{"role": r.get("role"), "org": r.get("org"), "endDate": r.get("endDate")} for r in u.get("roles") or [] if isinstance(r, dict)] if isinstance(u.get("roles"), list) and u["roles"] else [{"role": u.get("role")}]
    if org:
        homes = {o.get("sourcedId") for o in [u.get("primaryOrg"), *(u.get("orgs") if isinstance(u.get("orgs"), list) else [])] if isinstance(o, dict)}
        roles = [r for r in roles if (r["org"].get("sourcedId") if isinstance(r.get("org"), dict) else org if org in homes or not homes else "") == org]
        if not roles:
            p.others += 1
            return
    on_here = x.text(u.get("enabledUser", True), w, n, "enabledUser").lower() not in ("false", "0")
    agents = set(x.refs(u.get("agents"), w, n, "agentSourcedIds"))
    row = {"_row": n, "sourcedId": sid, "enabledUser": str(on_here).lower(), "givenName": x.text(u.get("givenName"), w, n, "givenName"), "familyName": x.text(u.get("familyName"), w, n, "familyName"),
           "email": x.text(u.get("email"), w, n, "email").lower(), "_agents": agents}
    t["users"].append(row)
    for r in roles:
        t["roles"].append({"_row": n, "userSourcedId": sid, "role": x.text(r.get("role"), w, n, "role").lower(), "endDate": x.text(r.get("endDate"), w, n, "endDate")[:10]})
    if not on_here and sid:
        p.gone.add(sid)


def pull(line: Line, faults: Faults, clock: Clock, org: str = "") -> Pulled:
    return _tables(_raw(line, ""), org, _Rows(faults, clock), True)


def changes(line: Line, faults: Faults, clock: Clock, since: datetime, linked, org: str = "") -> Pulled | None:
    """Only the people who changed, each with his whole present state: his row, or the one we have; his places, which are those we have with the changes on them.
    linked(ids) tells what we have: {id: {"given", "family", "email", "kind", "classes": [ids of classes], "teaches": [...]}}. None: there are so many that the whole list is less work."""
    raw = _raw(line, (since - AGAIN).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    x = _Rows(faults, clock)
    p = _tables(raw, org, x, False)
    t = p.tables
    moved: dict[str, list[dict]] = {}
    for e in t["enrollments"]:
        moved.setdefault(e["userSourcedId"], []).append(e)
    rows = {u["sourcedId"]: u for u in t["users"]}
    known = linked(list(rows.keys() | moved.keys()))
    strange = [sid for sid in moved if sid and sid not in rows and sid not in known and sid not in p.gone and any(e["_on"] for e in moved[sid])]
    if len(strange) > MOST_SINGLE:
        return None
    for sid in strange:  # somebody new to us who was not new there: he has got a place in a class of this school
        if u := line.user(sid):
            user(p, u, len(t["users"]) + 1, org, x)
    rows = {u["sourcedId"]: u for u in t["users"]}
    for sid in moved:
        if sid in known and sid not in rows and sid not in p.gone:  # only his places changed: his row is the one that we have
            k = known[sid]
            t["users"].append({"_row": len(t["users"]) + 1, "sourcedId": sid, "enabledUser": "true", "givenName": k["given"], "familyName": k["family"], "email": k["email"], "_agents": None})
            t["roles"].append({"_row": 0, "userSourcedId": sid, "role": {"staff": "teacher", "guardian": "guardian"}.get(k["kind"], "student"), "endDate": ""})
    here, places = {k["sourcedId"] for k in t["classes"]}, []
    for u in t["users"]:
        sid = u["sourcedId"]
        new = moved.get(sid, [])
        touched = {e["classSourcedId"] for e in new}
        for role, had in (("student", "classes"), ("teacher", "teaches")):
            places += [{"_row": 0, "classSourcedId": k, "userSourcedId": sid, "role": role, "beginDate": "", "endDate": ""} for k in known.get(sid, {}).get(had, ()) if k not in touched and k in here]
        places += [e for e in new if e["_on"]]
        if any(e["role"] == "teacher" for e in new):
            p.taught.add(sid)
    t["enrollments"] = places
    return p


def roster(p: Pulled, faults: Faults, clock: Clock, today: date, staff: bool, parents: bool) -> Roster:
    """The list as the comparison takes it (roster.compared), with the teachers and parents beside the students."""
    r = Roster(where="users.csv", linked_only=True)
    role: dict[str, set[str]] = {}
    for x in p.tables["roles"] or []:
        if not (x["endDate"] and x["endDate"] <= today.isoformat()):
            role.setdefault(x["userSourcedId"], set()).add(x["role"])
    from_tables(p.tables, r, faults, today, clock)
    if not p.whole:
        for f in [f for f in faults if f.code == "no_students"]:  # no student changed, perhaps a teacher
            faults.remove(f)
    teaches: dict[str, set[str]] = {}
    for e in p.tables["enrollments"] or []:
        if e["role"] == "teacher" and not (e["endDate"] and e["endDate"] <= today.isoformat()) and not (e["beginDate"] and e["beginDate"] > today.isoformat()):
            teaches.setdefault(e["userSourcedId"], set()).add(e["classSourcedId"])
    students = {s.sid for s in r.students}
    for u in p.tables["users"] or []:
        sid, has = u["sourcedId"], role.get(u["sourcedId"], set())
        if sid in students:
            if u["_agents"] is not None:
                r.agents[sid] = u["_agents"]
            continue
        kind = "staff" if has & TEACHES else "guardian" if has & PARENT else ""
        if kind and (staff if kind == "staff" else parents):
            r.adults.append(Adult(sid, kind, u["givenName"], u["familyName"], u["email"], u["_row"], u["enabledUser"] == "false", u["_agents"] or set() if kind == "guardian" else set(), teaches.get(sid, set())))
    r.subjects, r.taught, r.others = p.subjects, p.taught, r.others + p.others - len(r.adults)
    return r


def mine(c: psycopg.Connection, sids: list[str]) -> dict[str, dict]:
    """What we have of these people, under the ids of the other program: for changes()."""
    found = {r["sid"]: dict(r, classes=[], teaches=[]) for r in c.execute("""select o.sourced_id as sid, p.given_name as given, p.family_name as family, coalesce(lower(p.email), '') as email, p.kind, p.id
                                                                            from links.outside o join core.person p on p.id = o.person_id where o.sourced_id = any(%s) and p.left_on is null""", (sids,)).fetchall()}
    by = {str(r["id"]): r for r in found.values()}
    for table, key in (("core.class_student", "classes"), ("core.teaches", "teaches")):
        for r in c.execute(f"select distinct s.person_id, o.sourced_id from {table} s join links.outside o on o.class_id = s.class_id where s.person_id = any(%s::uuid[])", (list(by),)).fetchall():
            by[str(r["person_id"])][key].append(r["sourced_id"])
    return found
