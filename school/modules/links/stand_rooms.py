"""Practice Google and practice Microsoft: the sign-in (OpenID Connect with PKCE) and as much of Classroom and of Teams as rooms.py uses. Written from the descriptions of both as we know them,
not copied from them and not compared with the real ones. It checks us strictly: client, secret, address to send back, the other half of PKCE, each code once, the rights of each token."""
from __future__ import annotations

import html
import json
import re
import secrets
import time
from collections.abc import Callable
from hashlib import sha256
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, uuid5

from . import jose
from .accounts import PRACTICE_CLIENT, PRACTICE_SECRET, PRACTICE_TENANT
from .rooms import SCOPES
from .stands import PLACES, Said, as_json, form

KIND = "#microsoft.graph.education"


class AccountStand:
    def __init__(self, name: str, at: str, domain: str, redirect: str, people: list[dict], client: str = PRACTICE_CLIENT, secret: str = PRACTICE_SECRET, tenant: str = PRACTICE_TENANT) -> None:
        """people: [{"id", "name", "email", "teacher": bool}]; each teacher has one course, and every student sits in it."""
        self.name, self.at, self.domains, self.redirect, self.people, self.client, self.secret, self.tenant = name, at, {domain}, redirect, people, client, secret, tenant
        self.key = jose.make()
        self.codes: dict[str, dict] = {}
        self.refresh: dict[str, dict] = {}
        self.access: dict[str, dict] = {}
        self.courses = [{"id": f"c{n}", "name": f"Practice course {n}", "teacher": p["id"]} for n, p in enumerate((p for p in people if p["teacher"]), 1)]
        self.work: dict[str, dict] = {}  # assignment -> what we put in; "marks": {student: points}, "returned": set
        self.change: Callable[[dict], dict] = lambda claims: claims
        self.sign: Callable[[dict], str] = lambda claims: jose.sign(claims, self.key.private, self.key.kid)
        self.withheld: set[str] = set()  # rights that somebody unticks on the page

    def person(self, id: str) -> dict | None:
        return next((p for p in self.people if p["id"] == id), None)

    def answer(self, method: str, path: str, query: dict[str, str], headers: dict[str, str], body: bytes) -> Said:
        if path == "/keys":
            return as_json({"keys": [self.key.public]})
        if path == "/auth" and method == "GET":
            return self._choose(query)
        if path == "/auth/as" and method == "GET":
            return self._chosen(query)
        if path == "/token" and method == "POST":
            return self._token(form(body))
        if path.startswith("/seen/") and method == "GET":
            return self._seen(path.removeprefix("/seen/"))
        if path.startswith("/api/"):
            may = self.access.get(headers.get("authorization", "").removeprefix("Bearer "))
            if not may or may["ends"] < time.time():
                return as_json({"error": "sign in"}, 401)
            try:
                said = json.loads(body) if body else {}
            except ValueError:
                return as_json({"error": "no json"}, 400)
            return (self._classroom if self.name == "google" else self._teams)(method, path[4:], query, may, said)
        return as_json({"error": "not there"}, 404)

    # ---- the sign-in

    def _right(self, q: dict[str, str]) -> bool:
        return (q.get("client_id") == self.client and q.get("redirect_uri") == self.redirect and q.get("response_type") == "code" and "openid" in q.get("scope", "").split() and bool(q.get("state")) and bool(q.get("nonce"))
                and q.get("code_challenge_method") == "S256" and re.fullmatch(r"[A-Za-z0-9_-]{43}", q.get("code_challenge", "")) is not None)

    def _choose(self, q: dict[str, str]) -> Said:
        if not self._right(q):
            return Said(400, b"This is not what the sign-in asks.")
        wants = [s for s in q["scope"].split() if s in SCOPES[self.name]]
        asks = "<p>UAvatar asks for:</p><ul>" + "".join(f"<li>{html.escape(s.rpartition('/')[2])}</li>" for s in wants) + "</ul>" if wants else ""
        rows = "".join(f'<p><a class="b" href="{html.escape(self.at + "/auth/as?" + urlencode(q | {"who": p["id"]}))}">{html.escape(p["name"])}<br><small>{html.escape(p["email"])}</small></a></p>'
                       for p in sorted(self.people, key=lambda p: p["email"] != q.get("login_hint")))
        no = html.escape(f"{self.redirect}?{urlencode({'error': 'access_denied', 'state': q['state']})}")
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Practice {self.name.capitalize()}</title>
<style>body{{font:18px/1.5 system-ui;max-width:30rem;margin:2rem auto;padding:0 1rem;color:#1b2430}}.b{{display:block;padding:.6rem 1rem;border:2px solid #1d5fbf;border-radius:.6rem;color:#1b2430;text-decoration:none}}em{{background:#fff3c4;padding:.2rem .5rem}}</style>
<p><em>Practice only. This is not {self.name.capitalize()}, and these people are invented.</em></p><h1>Who are you?</h1>{asks}{rows}<p><a href="{no}">No, go back</a></p></html>"""
        return Said(200, page.encode(), {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})

    def _chosen(self, q: dict[str, str]) -> Said:
        if not self._right(q) or not self.person(q.get("who", "")):
            return Said(400, b"This is not what the sign-in asks.")
        code = secrets.token_urlsafe(24)
        self.codes[code] = {"who": q["who"], "nonce": q["nonce"], "challenge": q["code_challenge"], "scope": [s for s in q["scope"].split() if s not in self.withheld], "offline": q.get("access_type") == "offline" or "offline_access" in q["scope"].split()}
        return Said(302, b"", {"Location": f"{self.redirect}?{urlencode({'code': code, 'state': q['state']})}"})

    def _seen(self, id: str) -> Said:
        """What a course shows of one thing that was put in: its name, the way to it, and the marks that came back."""
        w = self.work.get(id)
        if not w:
            return Said(404, b"The practice has started again and has forgotten this. Put it into the course once more.")
        marks = "".join(f"<li>{html.escape((self.person(who) or {}).get('name', who))}: {points:g} / {w['out_of']:g}{' (returned)' if who in w['returned'] else ''}</li>" for who, points in w["marks"].items())
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Practice course</title>
<style>body{{font:18px/1.5 system-ui;max-width:30rem;margin:2rem auto;padding:0 1rem;color:#1b2430}}a{{display:block;padding:.6rem 1rem;border:2px solid #1d5fbf;border-radius:.6rem;color:#1b2430;text-decoration:none}}em{{background:#ffe9b8;font-style:normal}}</style>
<p><em>Practice only. This is not {self.name.capitalize()}.</em></p><h1>{html.escape(w["title"])}</h1><p><a href="{html.escape(w["link"])}">Open it in UAvatar</a></p><h2>Marks that came back</h2>{f"<ul>{marks}</ul>" if marks else "<p>None yet.</p>"}</html>"""
        return Said(200, page.encode(), {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})

    def claims(self, who: str, nonce: str) -> dict:
        p, now = self.person(who), int(time.time())
        said = {"iss": self.at, "aud": self.client, "sub": who, "iat": now, "exp": now + 3600, "nonce": nonce, "name": p["name"], "email": p["email"]}
        return said | ({"email_verified": True} | ({"hd": p["email"].rpartition("@")[2]} if p["email"].rpartition("@")[2] in self.domains else {}) if self.name == "google" else
                       {"sub": f"pairwise-{who}", "oid": who, "tid": self.tenant, "preferred_username": p["email"]})

    def _token(self, f: dict[str, str]) -> Said:
        if f.get("client_id") != self.client or f.get("client_secret") != self.secret:
            return as_json({"error": "invalid_client"}, 401)
        if f.get("grant_type") == "authorization_code":
            begun = self.codes.pop(f.get("code", ""), None)
            if not begun or f.get("redirect_uri") != self.redirect or jose.packed(sha256(f.get("code_verifier", "").encode()).digest()) != begun["challenge"]:
                return as_json({"error": "invalid_grant"}, 400)
            said = {"id_token": self.sign(self.change(self.claims(begun["who"], begun["nonce"])))}
            if begun["offline"]:
                said["refresh_token"] = self._refresh(begun["who"], begun["scope"])
            return as_json(said | self._access(begun["who"], begun["scope"]))
        if f.get("grant_type") == "refresh_token":
            kept = self.refresh.get(f.get("refresh_token", ""))
            if not kept:
                return as_json({"error": "invalid_grant"}, 400)
            said = self._access(kept["who"], kept["scope"])
            if self.name == "microsoft":  # a new one each time, and the old one is over
                del self.refresh[f["refresh_token"]]
                said["refresh_token"] = self._refresh(kept["who"], kept["scope"])
            return as_json(said)
        return as_json({"error": "unsupported_grant_type"}, 400)

    def _refresh(self, who: str, scope: list[str]) -> str:
        token = secrets.token_urlsafe(24)
        self.refresh[token] = {"who": who, "scope": scope}
        return token

    def _access(self, who: str, scope: list[str]) -> dict:
        token = secrets.token_urlsafe(24)
        self.access[token] = {"who": who, "scope": {s.rpartition("/")[2] for s in scope}, "ends": time.time() + 3600}
        return {"access_token": token, "token_type": "Bearer", "expires_in": 3600, "scope": " ".join(scope)}

    # ---- Classroom

    def _mine(self, id: str, may: dict) -> dict | None:
        return next((c for c in self.courses if c["id"] == id and c["teacher"] == may["who"]), None)

    def _students(self, course: str) -> list[dict]:
        """Everybody of the school of its teacher (on a PC several schools practise here at once), and who has an address of another house."""
        mail = lambda p: p["email"].rpartition("@")[2]
        home = mail(self.person(next(c["teacher"] for c in self.courses if c["id"] == course)))
        return [p for p in self.people if not p["teacher"] and (mail(p) == home or mail(p) not in self.domains)]

    def _page(self, rows: list[dict], q: dict[str, str], name: str, size: int = 2) -> Said:
        """Small pages, so that going on to the next one is tried too."""
        n = int(q.get("pageToken") or 0)
        return as_json({name: rows[n:n + size]} | ({"nextPageToken": str(n + size)} if n + size < len(rows) else {}))

    def _classroom(self, method: str, path: str, q: dict[str, str], may: dict, said: dict) -> Said:
        scope = may["scope"]
        if path == "/courses" and method == "GET" and q.get("teacherId") == "me":
            return self._page([{"id": c["id"], "name": c["name"], "courseState": "ACTIVE"} for c in self.courses if c["teacher"] == may["who"]], q, "courses") if "classroom.courses.readonly" in scope else as_json({}, 403)
        m = re.fullmatch(r"/courses/([^/]+)/(students|courseWork)(?:/([^/]+)/studentSubmissions(?:/([^/:]+)(:return)?)?)?", path)
        if not m or not self._mine(m[1], may):
            return as_json({"error": "not there"}, 404)
        if m[2] == "students":
            if "classroom.rosters.readonly" not in scope:
                return as_json({}, 403)
            mail = "classroom.profile.emails" in scope
            return self._page([{"courseId": m[1], "userId": p["id"], "profile": {"id": p["id"], "name": {"fullName": p["name"]}} | ({"emailAddress": p["email"]} if mail else {})} for p in self._students(m[1])], q, "students")
        if "classroom.coursework.students" not in scope:
            return as_json({}, 403)
        if not m[3] and method == "POST":
            if not said.get("title") or said.get("workType") != "ASSIGNMENT" or not said.get("materials"):
                return as_json({"error": "bad"}, 400)
            id = f"w{len(self.work) + 1}"
            self.work[id] = {"course": m[1], "title": said["title"], "link": said["materials"][0]["link"]["url"], "out_of": said.get("maxPoints", 0), "marks": {}, "returned": set()}
            return as_json({"id": id, "alternateLink": f"{self.at}/seen/{id}"})
        w = self.work.get(m[3] or "")
        if not w or w["course"] != m[1]:
            return as_json({"error": "not there"}, 404)
        if not m[4] and method == "GET":
            return as_json({"studentSubmissions": [{"id": f"s-{p['id']}", "userId": p["id"]} for p in self._students(m[1]) if p["id"] == q.get("userId")]})
        who = (m[4] or "").removeprefix("s-")
        if method == "PATCH" and q.get("updateMask") == "assignedGrade,draftGrade" and 0 <= said.get("assignedGrade", -1) <= w["out_of"]:
            w["marks"][who] = said["assignedGrade"]
            return as_json({})
        if method == "POST" and m[5]:
            w["returned"].add(who)
            return as_json({})
        return as_json({"error": "bad"}, 400)

    # ---- Teams

    def _teams(self, method: str, path: str, q: dict[str, str], may: dict, said: dict) -> Said:
        scope = may["scope"]
        if path == "/education/me/taughtClasses":
            return as_json({"value": [{"id": c["id"], "displayName": c["name"]} for c in self.courses if c["teacher"] == may["who"]]}) if "EduRoster.Read" in scope else as_json({}, 403)
        m = re.fullmatch(r"/education/classes/([^/]+)/(members|assignments)(?:/([^/]+)/(resources|publish|submissions)(?:/([^/]+)/(return|outcomes)(?:/([^/]+))?)?)?", path)
        if not m or not self._mine(m[1], may):
            return as_json({"error": "not there"}, 404)
        if m[2] == "members":
            n, all_ = int(q.get("$skip") or 0), [{"id": p["id"], "displayName": p["name"], "mail": p["email"], "userPrincipalName": p["email"], "primaryRole": "teacher" if p["teacher"] else "student"} for p in [self.person(may["who"]), *self._students(m[1])]]
            return as_json({"value": all_[n:n + 2]} | ({"@odata.nextLink": f"{self.at}/api{path}?$skip={n + 2}"} if n + 2 < len(all_) else {})) if "EduRoster.Read" in scope else as_json({}, 403)
        if "EduAssignments.ReadWrite" not in scope:
            return as_json({}, 403)
        if not m[3] and method == "POST":
            if not said.get("displayName") or not said.get("dueDateTime"):
                return as_json({"error": "bad"}, 400)
            id = f"w{len(self.work) + 1}"
            self.work[id] = {"course": m[1], "title": said["displayName"], "link": "", "out_of": said.get("grading", {}).get("maxPoints", 0), "marks": {}, "returned": set(), "published": False}
            return as_json({"id": id, "webUrl": f"{self.at}/seen/{id}", "status": "draft"}, 201)
        w = self.work.get(m[3] or "")
        if not w or w["course"] != m[1]:
            return as_json({"error": "not there"}, 404)
        if m[4] == "resources" and method == "POST" and said["resource"]["@odata.type"] == f"{KIND}LinkResource":
            w["link"] = said["resource"]["link"]
            return as_json({"id": "r1"}, 201)
        if m[4] == "publish" and method == "POST":
            w["published"] = True
            return as_json({})
        if m[4] == "submissions" and not m[5] and w["published"]:
            return as_json({"value": [{"id": f"s-{p['id']}", "recipient": {"@odata.type": f"{KIND}SubmissionIndividualRecipient", "userId": p["id"]},
                                       "outcomes": [{"@odata.type": f"{KIND}FeedbackOutcome", "id": "o-text"}, {"@odata.type": f"{KIND}PointsOutcome", "id": "o-points"}]} for p in self._students(m[1])]})
        who = (m[5] or "").removeprefix("s-")
        if m[6] == "outcomes" and m[7] == "o-points" and method == "PATCH" and 0 <= said["points"]["points"] <= w["out_of"]:
            w["marks"][who] = said["points"]["points"]
            return as_json({})
        if m[6] == "return" and method == "POST":
            w["returned"].add(who)
            return as_json({})
        return as_json({"error": "bad"}, 400)


# ---- on a PC: one for each school that practises. What was put into a course is forgotten when the service starts again, and so are the permissions: the page then asks for the yes once more.

_stands: dict[tuple[str, str], AccountStand] = {}


def _of(name: str) -> Callable[[str], tuple[AccountStand, str] | None]:
    def place(path: str) -> tuple[AccountStand, str] | None:
        """The same address for every school, as with the real ones: the people of all schools that practise are there."""
        from school import db
        from school.settings import port

        at = f"http://127.0.0.1:{port()}/links/practice/{name}"
        with db.door() as c:
            schools = [(str(r["school_id"]), r["domain"]) for r in c.execute("select school_id, domain from links.account where provider = %s and state = 'practice' order by school_id", (name,)).fetchall()]
        if not schools:
            return None
        stand = _stands.get((name, "all"))
        if not stand:
            stand = _stands[name, "all"] = AccountStand(name, at, schools[0][1], f"http://127.0.0.1:{port()}/links/accounts/{name}/back", [])
        for id, domain in schools:
            if (name, id) in _stands:
                continue
            with db.school_by_id(id) as c:
                some = lambda role, n: c.execute("""select p.id::text as id, btrim(p.given_name || ' ' || p.family_name) as name, lower(p.email) as email from core.person p join core.role r on r.person_id = p.id
                                                   where r.role = %s and p.left_on is null and lower(p.email) like %s order by p.email limit %s""", (role, f"%@{domain}", n)).fetchall()
                new = [{"id": str(uuid5(NAMESPACE_URL, f"{name}/{p['id']}")), "name": p["name"], "email": p["email"], "teacher": role == "teacher"} for role, n in (("teacher", 2), ("student", 5)) for p in some(role, n)]
            new.append({"id": str(uuid5(NAMESPACE_URL, f"{name}/{id}/new")), "name": "Somebody New", "email": f"new.person@{domain}", "teacher": False})
            stand.people += new
            stand.domains.add(domain)
            stand.courses += [{"id": f"c{len(stand.courses) + n}", "name": f"Practice course of {p['name']}", "teacher": p["id"]} for n, p in enumerate((p for p in new if p["teacher"]), 1)]
            _stands[name, id] = stand
        return stand, path
    return place


for _name in ("google", "microsoft"):
    PLACES[_name] = _of(_name)
