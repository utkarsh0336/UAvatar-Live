"""A practice school program that speaks OneRoster (1.2 and 1.1): lists page by page, only the changes, a token for a client, and a mark book that takes marks.
Invented people. next_day() lets something happen in it: a new student, one who moves to another class, one who leaves, a new name."""
from __future__ import annotations

import base64
import json
import re
import secrets
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from school.settings import data, port

from .stands import PLACES, Said, as_json, form

CLIENT, SECRET = "uavatar-practice", "practice-only-not-a-secret"
_ID = re.compile(r"[0-9a-f-]{36}")


def stamp(at: datetime | None = None) -> str:
    return (at or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def invented(size: int = 12, year: tuple[str, str] = ("2026-09-01", "2027-06-30"), old: datetime | None = None) -> dict[str, list[dict]]:
    """One school, one year, two classes, `size` students, two teachers, three parents, one administrator."""
    at = stamp(old or datetime.now(UTC) - timedelta(days=30))
    row = lambda sid, **more: {"sourcedId": sid, "status": "active", "dateLastModified": at} | more
    given = ["Noa", "Karim", "Lea", "Jonas", "Maya", "Omar", "Tamar", "Samir", "Ida", "Emil", "Yael", "Rami"]
    family = ["Example", "Muster", "Beispiel", "Ejemplo"]
    person = lambda sid, role, first, last, email="", **more: row(sid, givenName=first, familyName=last, email=email, enabledUser="true", username=sid, grades=[], primaryOrg={"sourcedId": "pr-org", "type": "org"},
                                                                 roles=[{"roleType": "primary", "role": role, "org": {"sourcedId": "pr-org", "type": "org"}}], role=role if role != "siteAdministrator" else "administrator", agents=[], **more)
    users = [person(f"pr-s{i}", "student", given[i % 12] + ("" if i < 12 else f" {i // 12 + 1}"), family[i % 4], f"s{i}@practice-program.example") for i in range(size)]
    users += [person("pr-t1", "teacher", "Ruth", "Practice", "ruth@practice-program.example"), person("pr-t2", "teacher", "Adam", "Practice", "adam@practice-program.example"),
              person("pr-a1", "siteAdministrator", "Olga", "Practice", "olga@practice-program.example")]
    users += [person(f"pr-g{i}", "guardian", ["Dana", "Musa", "Nils"][i], family[i % 4], f"parent{i}@practice-program.example") for i in range(3)]
    for i in range(3):
        users[i]["agents"] = [{"sourcedId": f"pr-g{i}", "type": "user"}]
    classes = [row(f"pr-c{k}", title=f"9{k}", grades=["09"], terms=[{"sourcedId": "pr-term", "type": "academicSession"}], school={"sourcedId": "pr-org", "type": "org"}, subjects=["Mathematics"], classType="scheduled") for k in "AB"]
    sits = lambda user, k, role: row(f"pr-e-{user}-{k}", user={"sourcedId": user, "type": "user"}, school={"sourcedId": "pr-org", "type": "org"}, role=role, primary="false", beginDate=year[0], endDate=year[1], **{"class": {"sourcedId": k, "type": "class"}})
    places = [sits(f"pr-s{i}", "pr-cA" if i % 2 == 0 else "pr-cB", "student") for i in range(size)] + [sits("pr-t1", "pr-cA", "teacher"), sits("pr-t2", "pr-cB", "teacher")]
    return {"orgs": [row("pr-org", name="Practice program", type="school")],
            "academicSessions": [row("pr-year", title="2026-2027", type="schoolYear", startDate=year[0], endDate=year[1]), row("pr-term", title="First term", type="term", startDate=year[0], endDate="2027-01-31", parent={"sourcedId": "pr-year", "type": "academicSession"})],
            "classes": classes, "users": users, "enrollments": places}


class RosterStand:
    def __init__(self, lists: dict[str, list[dict]] | None = None, version: str = "v1p2", client: str = CLIENT, secret: str = SECRET, most: int = 100) -> None:
        self.lists, self.version, self.client, self.secret, self.most = lists if lists is not None else invented(), version, client, secret, most
        self.tokens: dict[str, str] = {}
        self.book: dict[str, dict[str, dict]] = {"categories": {}, "lineItems": {}, "results": {}}
        self.asked: list[str] = []
        self.total = True  # does it say how many rows there are (X-Total-Count)?

    def _find(self, what: str, sid: str) -> dict:
        return next(x for x in self.lists[what] if x["sourcedId"] == sid)

    def touch(self, what: str, sid: str, **more) -> None:
        self._find(what, sid).update(more, dateLastModified=stamp())

    def add(self, what: str, like: str, sid: str, **more) -> None:
        self.lists[what].append(deepcopy(self._find(what, like)) | {"sourcedId": sid, "dateLastModified": stamp()} | more)

    def next_day(self) -> None:
        n = len(self.lists["users"])
        self.add("users", "pr-s1", f"pr-n{n}", givenName="Nele", familyName=f"Newcomer {n}", email=f"n{n}@practice-program.example", agents=[])
        self.add("enrollments", "pr-e-pr-s1-pr-cB", f"pr-e-n{n}", user={"sourcedId": f"pr-n{n}", "type": "user"})
        here = [u["sourcedId"] for u in self.lists["users"] if u["status"] == "active" and re.fullmatch(r"pr-s\d+", u["sourcedId"])]
        if len(here) > 3:
            self.touch("users", here[-1], status="tobedeleted")
            self.touch("users", here[0], familyName="Example-New")
            seat = next(e for e in self.lists["enrollments"] if e["user"]["sourcedId"] == here[1] and e["status"] == "active")
            self.touch("enrollments", seat["sourcedId"], status="tobedeleted")
            self.add("enrollments", seat["sourcedId"], f"{seat['sourcedId']}-{n}", status="active", **{"class": {"sourcedId": "pr-cA" if seat["class"]["sourcedId"] == "pr-cB" else "pr-cB", "type": "class"}})

    def answer(self, method: str, path: str, query: dict[str, str], headers: dict[str, str], body: bytes) -> Said:
        self.asked.append(f"{method} {path}")
        said = headers.get("authorization", "")
        if path == "/token" and method == "POST":
            given = form(body)
            try:
                who = [unquote(x) for x in base64.b64decode(said.removeprefix("Basic ")).decode().split(":")]
            except ValueError:
                who = []
            if who != [self.client, self.secret] or given.get("grant_type") != "client_credentials":
                return as_json({"error": "invalid_client"}, 401)
            token = secrets.token_urlsafe(24)
            self.tokens[token] = given.get("scope", "")
            return as_json({"access_token": token, "token_type": "bearer", "expires_in": 3600, "scope": given.get("scope", "")})
        scope = self.tokens.get(said.removeprefix("Bearer "), "")
        if not scope:
            return as_json({"imsx_codeMajor": "failure"}, 401)
        base = "/ims/oneroster/v1p1" if self.version == "v1p1" else "/ims/oneroster/rostering/v1p2"
        book = "/ims/oneroster/v1p1" if self.version == "v1p1" else "/ims/oneroster/gradebook/v1p2"
        if method == "PUT" and path.startswith(book + "/"):
            what, _, sid = path.removeprefix(book + "/").partition("/")
            if what not in self.book or "gradebook.createput" not in scope:
                return as_json({"imsx_codeMajor": "failure"}, 403)
            new = json.loads(body)[{"categories": "category", "lineItems": "lineItem", "results": "result"}[what]]
            if what == "results" and new["lineItem"]["sourcedId"] not in self.book["lineItems"]:
                return as_json({"imsx_codeMajor": "failure"}, 422)
            self.book[what][unquote(sid)] = new
            return Said(201)
        if method != "GET" or not path.startswith(base + "/") or "roster" not in scope:
            return as_json({"imsx_codeMajor": "failure"}, 404 if method == "GET" else 405)
        what, _, sid = path.removeprefix(base + "/").partition("/")
        if what not in self.lists:
            return as_json({"imsx_codeMajor": "failure"}, 404)
        if sid:
            one = next((x for x in self.lists[what] if x["sourcedId"] == unquote(sid)), None)
            return as_json({"user": one}) if one else as_json({"imsx_codeMajor": "failure"}, 404)
        rows = self.lists[what]
        if since := re.fullmatch(r"dateLastModified>'([^']+)'", query.get("filter", "")):
            rows = [x for x in rows if x["dateLastModified"] > since[1]]
        start, most = int(query.get("offset", 0)), min(int(query.get("limit", 100)), self.most)
        return as_json({what: rows[start:start + most]}, **({"X_Total_Count": str(len(rows))} if self.total else {}))


# ---- on a PC: one practice program for each school, which keeps its days in a file

_stands: dict[str, RosterStand] = {}


def _file(school_id: str):
    return data() / "links-practice" / f"roster-{school_id}.json"


def of_school(school_id: str) -> RosterStand:
    if school_id not in _stands:
        try:
            lists = json.loads(_file(school_id).read_text("utf-8"))
        except (OSError, ValueError):
            lists = None
        _stands[school_id] = RosterStand(lists)
    return _stands[school_id]


def a_day_passes(school_id: str) -> None:
    stand = of_school(school_id)
    stand.next_day()
    _file(school_id).parent.mkdir(parents=True, exist_ok=True)
    _file(school_id).write_text(json.dumps(stand.lists, ensure_ascii=False), "utf-8")


def address(school_id: str) -> dict[str, str]:
    base = f"http://127.0.0.1:{port()}/links/practice/roster/{school_id}"
    return {"address": f"{base}/ims/oneroster/rostering/v1p2", "token_address": f"{base}/token", "client_id": CLIENT, "secret": SECRET}


def _place(path: str) -> tuple[RosterStand, str] | None:
    school_id, _, rest = path.partition("/")
    return (of_school(school_id), rest) if _ID.fullmatch(school_id) else None


PLACES["roster"] = _place
