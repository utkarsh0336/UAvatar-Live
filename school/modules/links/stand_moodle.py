"""A practice Moodle: one course, a few people, and as much of LTI 1.3 as a platform has to speak (sign-in question, signed answer, keys, tokens, scores, Deep Linking).
Written from the standard, not from Moodle. It checks us as strictly as we check it. On a PC it has a page of its own, so that somebody can click through it."""
from __future__ import annotations

import html
import json
import secrets
import time
from collections.abc import Callable
from urllib.parse import parse_qsl, urlencode, urlsplit

from . import jose
from .stands import PLACES, Said, as_json, form

CLAIM, DEEP = "https://purl.imsglobal.org/spec/lti/claim/", "https://purl.imsglobal.org/spec/lti-dl/claim/"
AGS = "https://purl.imsglobal.org/spec/lti-ags/"
MEMBER = "http://purl.imsglobal.org/vocab/lis/v2/membership#"


class MoodleStand:
    def __init__(self, at: str, tool: dict[str, str], tool_keys: Callable[[], list[dict]], people: list[dict], client: str = "practice-client", deployment: str = "1") -> None:
        """tool: our addresses, as the office copies them: {"login", "launch"}. people: [{"sub", "name", "email", "teacher", "number"}]"""
        self.at, self.tool, self.tool_keys, self.people, self.client, self.deployment = at, tool, tool_keys, people, client, deployment
        self.key = jose.make()
        self.activities: dict[str, dict] = {}  # id -> {"title", "custom", "item"}
        self.scores: list[dict] = []
        self.tokens: set[str] = set()
        self.change: Callable[[dict], dict | None] = lambda claims: claims  # a test lets it lie here
        self.sign: Callable[[dict], str] = lambda claims: jose.sign(claims, self.key.private, self.key.kid)

    def values(self) -> dict:
        """What this Moodle shows to the office after our addresses were typed in."""
        return {"issuer": self.at, "client_id": self.client, "deployments": [self.deployment], "auth_url": f"{self.at}/auth", "token_url": f"{self.at}/token", "keys_url": f"{self.at}/keys"}

    def _person(self, sub: str) -> dict | None:
        return next((p for p in self.people if p["sub"] == sub), None)

    def begin(self, sub: str, activity: str = "") -> dict[str, str]:
        """What the browser brings to our login address. Without an activity: the teacher adds a new one."""
        return {"iss": self.at, "login_hint": sub, "target_link_uri": self.tool["launch"], "lti_message_hint": activity or "new", "client_id": self.client, "lti_deployment_id": self.deployment}

    def claims(self, sub: str, activity: str, nonce: str) -> dict:
        who, now = self._person(sub), int(time.time())
        said = {"iss": self.at, "aud": self.client, "sub": sub, "iat": now, "exp": now + 300, "nonce": nonce, "name": who["name"], "email": who["email"], CLAIM + "version": "1.3.0", CLAIM + "deployment_id": self.deployment,
                CLAIM + "target_link_uri": self.tool["launch"], CLAIM + "roles": [MEMBER + ("Instructor" if who["teacher"] else "Learner")], CLAIM + "context": {"id": "course-1", "title": "Practice course"},
                CLAIM + "lis": {"person_sourcedid": who.get("number", ""), "course_section_sourcedid": ""}}
        if activity == "new":
            return said | {CLAIM + "message_type": "LtiDeepLinkingRequest", DEEP + "deep_linking_settings": {"deep_link_return_url": f"{self.at}/deep", "accept_types": ["ltiResourceLink"], "accept_presentation_document_targets": ["window"], "data": "course-1"}}
        a = self.activities[activity]
        return said | {CLAIM + "message_type": "LtiResourceLinkRequest", CLAIM + "resource_link": {"id": activity, "title": a["title"]}, CLAIM + "custom": a["custom"],
                       AGS + "claim/endpoint": {"scope": [AGS + "scope/score"], "lineitems": f"{self.at}/items", "lineitem": f"{self.at}/items/{activity}/lineitem?type_id=1"}}

    def answer(self, method: str, path: str, query: dict[str, str], headers: dict[str, str], body: bytes) -> Said:
        if path == "/keys":
            return as_json({"keys": [self.key.public]})
        if path == "/auth":
            return self._auth(query if method == "GET" else form(body))
        if path == "/token" and method == "POST":
            return self._token(form(body))
        if path == "/deep" and method == "POST":
            return self._deep(form(body).get("JWT", ""))
        if path.startswith("/items/") and path.endswith("/scores") and method == "POST":
            if headers.get("authorization", "").removeprefix("Bearer ") not in self.tokens or "ims.lis.v1.score" not in headers.get("content-type", ""):
                return as_json({}, 401)
            self.scores.append(json.loads(body) | {"activity": path.split("/")[2]})
            return Said(204)
        if path in ("", "/") and method == "GET":
            return self._page(query.get("as", ""))
        return as_json({"error": "not there"}, 404)

    def _auth(self, q: dict[str, str]) -> Said:
        if q.get("redirect_uri") != self.tool["launch"] or q.get("client_id") != self.client or q.get("response_type") != "id_token" or q.get("response_mode") != "form_post" or q.get("scope") != "openid" or not q.get("state") or not q.get("nonce"):
            return Said(400, b"This is not what LTI 1.3 asks.")
        if not self._person(q.get("login_hint", "")) or q.get("lti_message_hint") not in {"new", *self.activities}:
            return self._form(q["redirect_uri"], {"error": "access_denied", "state": q["state"]})
        claims = self.change(self.claims(q["login_hint"], q["lti_message_hint"], q["nonce"]))
        return self._form(q["redirect_uri"], {"id_token": self.sign(claims), "state": q["state"]})

    def _form(self, to: str, fields: dict[str, str]) -> Said:
        inputs = "".join(f'<input type="hidden" name="{k}" value="{html.escape(v, quote=True)}">' for k, v in fields.items())
        return self._html(f'<form method="post" action="{html.escape(to, quote=True)}">{inputs}<button>Go on</button></form><script>document.forms[0].submit()</script>')

    def _token(self, f: dict[str, str]) -> Said:
        try:
            said = jose.checked(f.get("client_assertion", ""), self.tool_keys())
        except jose.Wrong as no:
            return as_json({"error": "invalid_client", "error_description": no.code}, 400)
        if said.get("iss") != self.client or said.get("sub") != self.client or said.get("aud") != f"{self.at}/token" or said.get("exp", 0) < time.time() or not said.get("jti") or f.get("scope") != AGS + "scope/score":
            return as_json({"error": "invalid_client"}, 400)
        token = secrets.token_urlsafe(24)
        self.tokens.add(token)
        return as_json({"access_token": token, "token_type": "Bearer", "expires_in": 3600, "scope": f["scope"]})

    def _deep(self, token: str) -> Said:
        try:
            said = jose.checked(token, self.tool_keys())
        except jose.Wrong as no:
            return Said(400, no.code.encode())
        if said.get("iss") != self.client or self.at not in said.get("aud", []) or said.get(CLAIM + "deployment_id") != self.deployment or said.get(CLAIM + "message_type") != "LtiDeepLinkingResponse" or said.get(DEEP + "data") != "course-1":
            return Said(400, b"This is not what LTI 1.3 answers.")
        for item in said[DEEP + "content_items"]:
            self.activities[f"a{len(self.activities) + 1}"] = {"title": item["title"], "custom": item.get("custom", {}), "item": item}
        self.changed()
        return self._html("<p>The activity stands in the course now.</p>" + self._again(next((p["sub"] for p in self.people if p["teacher"]), "")))

    def changed(self) -> None:
        pass

    # ---- its page on a PC

    def _again(self, who: str) -> str:
        return f'<p><a href="{self.at}/?{urlencode({"as": who})}">Back to the course</a></p>'

    def _page(self, who: str) -> Said:
        person = self._person(who) or self.people[0]
        names = " ".join(f'<a href="{self.at}/?{urlencode({"as": p["sub"]})}"{" aria-current=true" if p is person else ""}>{html.escape(p["name"])}{" (teacher)" if p["teacher"] else ""}</a>' for p in self.people)
        open_it = lambda a: f'{self.tool["login"]}?{urlencode(self.begin(person["sub"], a))}'
        rows = "".join(f'<li><a target="_blank" rel="noopener" href="{html.escape(open_it(i))}">{html.escape(a["title"])}</a></li>' for i, a in self.activities.items()) or "<li>Nothing yet. The teacher adds the first one.</li>"
        marks = "".join(f'<li>{html.escape((self._person(s["userId"]) or {"name": "?"})["name"])}: {s["scoreGiven"]} of {s["scoreMaximum"]}</li>' for s in self.scores) or "<li>No marks yet.</li>"
        new = f'<p><a class="b" href="{html.escape(open_it(""))}">Add an activity from UAvatar</a></p>' if person["teacher"] else ""
        return self._html(f"<p>You are: {names}</p><h2>Practice course</h2><ul>{rows}</ul>{new}<h2>Marks that came back</h2><ul>{marks}</ul>")

    def _html(self, inside: str) -> Said:
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Practice Moodle</title>
<style>body{{font:18px/1.5 system-ui;max-width:44rem;margin:2rem auto;padding:0 1rem;color:#1b2430}}a{{color:#1d5fbf;margin-inline-end:.8rem}}a[aria-current]{{font-weight:700;color:#1b2430}}.b{{display:inline-block;padding:.6rem 1rem;border:2px solid;border-radius:.6rem}}em{{background:#fff3c4;padding:.2rem .5rem}}</style>
<p><em>Practice only. This is not Moodle, and these people are invented.</em></p>{inside}</html>"""
        return Said(200, page.encode(), {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"})


def fields(said: Said) -> tuple[str, dict[str, str]]:
    """For tests: where the form of a page goes, and what is in it."""
    import re
    text = said.body.decode()
    return html.unescape(re.search(r'action="([^"]*)"', text)[1]), {html.unescape(k): html.unescape(v) for k, v in re.findall(r'name="([^"]*)" value="([^"]*)"', text)}


def asked(address: str) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(address).query, keep_blank_values=True))


# ---- on a PC: one practice Moodle for each school that wants it

_stands: dict[str, MoodleStand] = {}


def _place(path: str) -> tuple[MoodleStand, str] | None:
    from uuid import UUID

    from school import db
    from school.settings import data, port

    id, _, rest = path.partition("/")
    try:
        id = str(UUID(id))
    except ValueError:
        return None
    with db.door() as c:
        row = c.execute("select school_id::text from links.lti where id = %s and practice", (id,)).fetchone()
    if not row:
        return None
    if id not in _stands:
        ours, file = f"http://127.0.0.1:{port()}/links/lti/{id}", data() / "links-practice" / f"moodle-{id}.json"

        def our_keys() -> list[dict]:
            with db.door() as c:
                return [r["public"] for r in c.execute("select public from links.own_key where school_id = %s and ended_at is null", (row["school_id"],)).fetchall()]

        with db.school_by_id(row["school_id"]) as c:
            some = lambda role, n: c.execute("""select p.id::text as id, btrim(p.given_name || ' ' || p.family_name) as name, p.email from core.person p join core.role r on r.person_id = p.id
                                               where r.role = %s and p.left_on is null and p.email like '%%.example' and not exists (select from core.role x where x.person_id = p.id and x.role = 'school_admin') order by p.email limit %s""", (role, n)).fetchall()
            people = [{"sub": f"pm-{p['id'][-8:]}", "name": p["name"], "email": p["email"], "teacher": role == "teacher"} for role, n in (("teacher", 1), ("student", 2)) for p in some(role, n)]
        stand = MoodleStand(f"http://127.0.0.1:{port()}/links/practice/moodle/{id}", {"login": f"{ours}/login", "launch": f"{ours}/launch"}, our_keys,
                            [*people, {"sub": "pm-stranger", "name": "Somebody New", "email": "new@practice-program.example", "teacher": False}])
        try:
            stand.activities = json.loads(file.read_text("utf-8"))
        except (OSError, ValueError):
            pass

        def keep() -> None:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(stand.activities, ensure_ascii=False), "utf-8")

        stand.changed = keep
        _stands[id] = stand
    return _stands[id], rest


PLACES["moodle"] = _place
