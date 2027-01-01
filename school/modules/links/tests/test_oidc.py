"""Sign in with Google and Microsoft (point 271): only who is in the list, only of the school's domain, and nothing that was changed, used twice or begun somewhere else."""
from __future__ import annotations

import time
from urllib.parse import parse_qsl, urlencode, urlsplit

import psycopg
import pytest

from school import db
from school.modules.links import arrive, jose, lti, oidc
from school.modules.links.stand_rooms import AccountStand
from school.modules.links.stands import serve

from .test_lists import school

PEOPLE = lambda d: [{"id": "11111111-0000-4000-8000-000000000001", "name": "Tea", "email": f"tea@{d}", "teacher": True}, {"id": "11111111-0000-4000-8000-000000000002", "name": "Zero", "email": f"zero@{d}", "teacher": False},
                    {"id": "11111111-0000-4000-8000-000000000003", "name": "One", "email": f"one@{d}", "teacher": False}, {"id": "11111111-0000-4000-8000-000000000004", "name": "New", "email": f"new@{d}", "teacher": False},
                    {"id": "11111111-0000-4000-8000-000000000005", "name": "Far", "email": "far@other.example", "teacher": False}]


class House:
    """A school with a teacher and two students, and a practice Google or Microsoft of its own on a port."""
    def __init__(self, client, as_, monkeypatch, name: str, stand: AccountStand) -> None:
        self.client, self.name, self.stand, self.as_ = client, name, stand, as_
        self.domain = f"{name}.example"
        self.sid, self.office = school(f"Sign {name}", students=2, classes=("8A",), office=f"office@{name}")
        self.head = as_(f"office@{name}")
        with db.school_by_id(self.sid) as c:
            self.klass = str(c.execute("select id from core.class").fetchone()["id"])
            subject = c.execute("insert into core.subject (school_id, code, name) values (%s, 'MATH', 'Mathematics') returning id", (self.sid,)).fetchone()["id"]
            self.subject = str(subject)
            self.students = [str(r["id"]) for r in c.execute("select id from core.person where kind = 'student' order by uid").fetchall()]
            for mail, s in zip(("zero", "one"), self.students):
                c.execute("update core.person set email = %s where id = %s", (f"{mail}@{self.domain}", s))
            self.teacher = str(c.execute("insert into core.person (school_id, kind, given_name, shown_name, email) values (%s, 'staff', 'Tea', 'Tea', %s) returning id", (self.sid, f"tea@{self.domain}")).fetchone()["id"])
            c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'teacher')", (self.teacher, self.sid))
            c.execute("insert into core.teaches (school_id, class_id, subject_id, person_id) values (%s, %s, %s, %s)", (self.sid, self.klass, self.subject, self.teacher))
        made = client.post(f"/links/accounts/{stand.name}/practice", headers=self.head)
        assert made.status_code == 200 and made.json()["state"] == "practice" and made.json()["domain"] == self.domain, made.text
        monkeypatch.setattr(oidc, "practice_at", lambda _: stand.at)
        stand.redirect, stand.domains = made.json()["redirect"], {self.domain}
        stand.people[:] = PEOPLE(self.domain)
        stand.courses[:] = [{"id": "c1", "name": "Practice course 1", "teacher": stand.people[0]["id"]}]

    def begin(self, email: str | None = None, jar: dict | None = None) -> tuple[dict, dict]:
        self.client.cookies.clear()
        jar = jar if jar is not None else {}
        said = self.client.post("/links/signin/start", json={"provider": self.stand.name, "email": email if email is not None else f"zero@{self.domain}"}, cookies=jar)
        assert said.status_code == 200, said.text
        jar.update(said.cookies)
        self.client.cookies.clear()
        return dict(parse_qsl(urlsplit(said.json()["go"]).query)), jar

    def chosen(self, asked: dict, who: int) -> dict:
        said = self.stand.answer("GET", "/auth/as", asked | {"who": self.stand.people[who]["id"]}, {}, b"")
        assert said.status == 302, said.body
        return dict(parse_qsl(urlsplit(said.headers["Location"]).query))

    def back(self, fields: dict, jar: dict) -> tuple[str, dict]:
        self.client.cookies.clear()
        done = self.client.get(f"/links/accounts/{self.stand.name}/back", params=fields, cookies=jar, follow_redirects=False)
        assert done.status_code == 303, done.text
        jar.update(done.cookies)
        self.client.cookies.clear()
        return done.headers["location"].partition("#")[2], jar

    def sign_in(self, who: int) -> tuple[str, dict]:
        asked, jar = self.begin()
        return self.back(self.chosen(asked, who), jar)

    def arrive(self, jar: dict):
        self.client.cookies.clear()
        done = self.client.post("/links/arrive", cookies=jar)
        self.client.cookies.clear()
        return done

    def why(self) -> str:
        with db.school_by_id(self.sid) as c:
            row = c.execute("select detail from core.audit where what = 'account.refused' order by n desc limit 1").fetchone()
        return row["detail"]["why"] if row else ""


@pytest.fixture(params=["google", "microsoft"])
def house(client, as_, monkeypatch, request):
    lti._keys.clear()
    stand = AccountStand(request.param, "", "x.example", "", PEOPLE("x.example"))
    with serve(stand) as stand.at:
        yield lambda name: House(client, as_, monkeypatch, f"{name}{request.param[0]}", stand)
    client.cookies.clear()
    lti._keys.clear()


def test_a_student_signs_in(house):
    h = house("in")
    assert h.stand.name in [w["provider"] for w in h.client.get("/links/signin/ways").json()]
    to, jar = h.sign_in(1)
    assert to == "/links/arrive"
    said = h.arrive(jar)
    assert said.status_code == 200 and said.json()["state"] == "in" and said.json()["to"] == "/", said.text
    assert h.arrive(jar).json()["code"] == "arrive_again"
    with db.school_by_id(h.sid) as c:
        row = c.execute("select person_id::text as p, program, subject, how from links.known").fetchone()
    assert row == {"p": h.students[0], "program": h.stand.name, "subject": h.stand.people[1]["id"], "how": "email"}
    # he is known by his number from now on: another e-mail there changes nothing, and his old e-mail given to somebody new there opens nothing
    h.stand.people[1]["email"], h.stand.people[3]["email"] = f"renamed@{h.domain}", f"zero@{h.domain}"
    assert h.arrive(h.sign_in(1)[1]).json()["state"] == "in"
    assert h.sign_in(3)[0] == "/links/arrive?no=signin_other_account" and h.why() == "other_account"


def test_only_who_is_in_the_list(house):
    h = house("list")
    assert h.sign_in(3)[0] == "/links/arrive?no=signin_not_in_list" and h.why() == "not_in_list"
    assert h.sign_in(4)[0] == "/links/arrive?no=signin_domain" and h.why() == "domain"  # right provider, another house
    with db.school_by_id(h.sid) as c:
        before = c.execute("select count(*) as n from core.person").fetchone()["n"]
        c.execute("update core.person set left_on = current_date where id = %s", (h.students[1],))
    assert h.sign_in(2)[0] == "/links/arrive?no=signin_not_in_list"
    with db.school_by_id(h.sid) as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == before and not c.execute("select 1 from links.known").fetchone()


def test_what_the_signed_answer_may_not_say(house):
    h = house("says")
    now, google = int(time.time()), h.stand.name == "google"
    wrong = [({"iss": "https://accounts.google.com"}, "issuer"), ({"aud": "other"}, "audience"), ({"exp": now - 500}, "time"), ({"nonce": "other"}, "nonce"), ({"sub": None}, "person"), ({"email": f"zero@{h.domain}.evil.example", "preferred_username": "x"}, "domain")]
    wrong += [({"hd": None}, "domain"), ({"hd": "evil.example"}, "domain"), ({"email_verified": False}, "domain"), ({"email_verified": "true"}, "domain")] if google else [({"tid": "22222222-0000-4000-8000-000000000001"}, "domain"), ({"oid": None}, "person"), ({"oid": "../x"}, "person")]
    for change, why in wrong:
        h.stand.change = lambda claims: claims | change
        to, jar = h.sign_in(1)
        assert to == f"/links/arrive?no={'signin_domain' if why == 'domain' else 'signin_wrong'}" and h.why() == why, (change, to, h.why())
        assert arrive._cookie("a") not in jar
    h.stand.change = lambda claims: claims
    his = jose.make()
    h.stand.sign = lambda claims: jose.sign(claims, his.private, h.stand.key.kid)
    assert h.sign_in(1)[0] == "/links/arrive?no=signin_wrong" and h.why() == "signature"
    with db.school_by_id(h.sid) as c:
        assert not c.execute("select 1 from links.known").fetchone()


def test_a_step_counts_once_and_only_in_its_browser(house):
    h = house("once")
    asked, jar = h.begin()
    fields = h.chosen(asked, 1)
    assert h.back(fields, {})[0] == "/links/arrive?no=signin_again"  # somebody was given this address by another person
    assert h.back(fields, jar)[0] == "/links/arrive?no=signin_again"  # and it is used up now
    asked, jar = h.begin()
    fields = h.chosen(asked, 1)
    assert h.back(fields, dict(jar))[0] == "/links/arrive"
    assert h.back(fields, dict(jar))[0] == "/links/arrive?no=signin_again"
    a, jar = h.begin()
    b, jar = h.begin(jar=jar)
    assert h.back({"state": b["state"], "code": h.chosen(a, 1)["code"]}, jar)[0] == "/links/arrive?no=signin_no_line"  # the code of another step: PKCE says no at the provider
    asked, jar = h.begin()
    assert h.back({"state": asked["state"], "error": "access_denied"}, jar)[0] == "/links/arrive?no=signin_said_no"
    asked, jar = h.begin()
    assert h.back({"state": asked["state"], "code": "x" * 5000}, jar)[0] == "/links/arrive?no=signin_said_no"


def test_the_question_to_the_provider(house):
    h = house("asks")
    asked, _ = h.begin()
    assert asked["code_challenge_method"] == "S256" and len(asked["code_challenge"]) == 43 and asked["scope"] == "openid email profile" and "secret" not in str(asked)
    assert asked.get("hd", h.domain) == h.domain and asked["login_hint"] == f"zero@{h.domain}"
    # whoever is not in the list gets the same answer as everybody: nobody learns from it who is at this school
    assert set(h.begin(f"nobody@{h.domain}")[0]) == set(asked)
    assert h.client.post("/links/signin/start", json={"provider": h.stand.name, "email": "a@no-such-house.example"}).json()["code"] == "no_such_way"


def test_switched_off(house):
    h = house("off")
    asked, jar = h.begin()
    fields = h.chosen(asked, 1)
    with db.school_by_id(h.sid) as c:
        c.execute("update links.account set sign_in = false where provider = %s", (h.stand.name,))
    assert h.back(fields, jar)[0] == "/links/arrive?no=signin_again"
    assert h.client.post("/links/signin/start", json={"provider": h.stand.name, "email": f"zero@{h.domain}"}).status_code == 404


def test_the_secret_stays_here(house, caplog):
    h = house("sealed")
    shown = h.client.get("/links/accounts", headers=h.head).text
    assert "practice-secret" not in shown and '"has_secret":true' in shown.replace(" ", "")
    with db.school_by_id(h.sid) as c:
        assert "practice-secret" not in c.execute("select secret from links.account where provider = %s", (h.stand.name,)).fetchone()["secret"]
    h.stand.secret = "changed-there"
    assert h.sign_in(1)[0] == "/links/arrive?no=signin_no_line" and "practice-secret" not in caplog.text


CLIENT = {"google": "123456789-abcdefghij0123456789.apps.googleusercontent.com", "microsoft": "11111111-2222-3333-4444-555555555555"}


def test_the_entry_of_uavatar(client, as_):
    us = as_("platform@uavatar")
    for who in ("admin@haifa", "teacher@haifa", "student1@haifa"):
        assert client.get("/links/clients", headers=as_(who)).status_code == 403 and client.put("/links/clients/google", headers=as_(who), json={}).status_code == 403
    assert client.put("/links/clients/google", headers=us, json={"client_id": "nonsense", "secret": "s"}).json()["code"] == "bad_client"
    assert client.put("/links/clients/google", headers=us, json={"client_id": CLIENT["google"]}).json()["code"] == "secret_again"
    kept = client.put("/links/clients/google", headers=us, json={"client_id": CLIENT["google"], "secret": "very-secret-words"})
    assert kept.status_code == 200 and "very-secret" not in kept.text and kept.json()[0]["has_secret"]
    me = as_("admin@haifa")
    saved = client.put("/links/accounts/google", headers=me, json={"domain": "haifa-real.example.org", "sign_in": True}).json()
    assert saved["state"] == "ready" and saved["uavatar"]  # the school needs only its domain
    go = client.post("/links/signin/start", json={"provider": "google", "email": "a@haifa-real.example.org"}).json()["go"]
    assert go.startswith("https://accounts.google.com/o/oauth2/v2/auth?") and "very-secret" not in go and urlencode({"client_id": CLIENT["google"]}) in go
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school_by_id("00000000-0000-4000-8000-000000000000") as c:
        c.execute("select secret from links.client")
    client.put("/links/clients/google", headers=us, json={})
    assert client.get("/links/accounts", headers=me).json()[0]["state"] == "account_needed"
    client.put("/links/accounts/google", headers=me, json={})


def test_a_secret_belongs_to_its_client(client, as_):
    me = as_("admin@bergen")
    full = {"domain": "bergen-real.example.org", "client_id": CLIENT["google"], "secret": "abc-secret"}
    assert client.put("/links/accounts/google", headers=me, json=full).json()["state"] == "ready"
    assert client.put("/links/accounts/google", headers=me, json=full | {"secret": ""}).json()["state"] == "ready"  # kept
    other = full | {"secret": "", "client_id": "999999999-abcdefghij0123456789.apps.googleusercontent.com"}
    assert client.put("/links/accounts/google", headers=me, json=other).json()["state"] == "account_needed"  # never sent with another client ID
    assert client.post("/links/accounts/google/practice", headers=me).json()["code"] == "real_values"
    client.put("/links/accounts/google", headers=me, json={})


def test_the_provider_addresses():
    """Written down from what is known of both; not compared with the real ones here."""
    g, m = oidc.provider("google", "", False), oidc.provider("microsoft", "T", False)
    assert g.issuer == "https://accounts.google.com" and m.issuer == "https://login.microsoftonline.com/T/v2.0" and "/T/" in m.token and "/T/" in m.keys
    assert all(a.startswith("https://") for p in (g, m) for a in (p.auth, p.token, p.keys, p.api))


def test_two_schools_of_one_domain(client, as_, monkeypatch):
    """A town with one Google for two schools: the e-mail finds the right one; who stands in both is asked to use his password."""
    stand = AccountStand("google", "", "x.example", "", PEOPLE("x.example"))
    lti._keys.clear()
    with serve(stand) as stand.at:
        a = House(client, as_, monkeypatch, "twoa", stand)
        b = House(client, as_, monkeypatch, "twob", stand)
        with db.school_by_id(a.sid) as c:
            c.execute("update links.account set domain = %s where provider = 'google'", (b.domain,))
        assert b.arrive(b.sign_in(1)[1]).json()["state"] == "in"
        with db.school_by_id(a.sid) as c:
            assert not c.execute("select 1 from links.known").fetchone()
            c.execute("update core.person set email = %s where id = %s", (f"one@{b.domain}", a.students[1]))
        assert b.sign_in(2)[0] == "/links/arrive?no=signin_two_schools"
    lti._keys.clear()


def test_the_switches_in_practice_and_taken_away(house):
    """Found in the walk of 1 January: saving only the switches ended the practice."""
    h = house("switches")
    at = f"/links/accounts/{h.stand.name}"
    start = lambda: h.client.post("/links/signin/start", json={"provider": h.stand.name, "email": f"zero@{h.domain}"})
    assert h.client.put(at, headers=h.head, json={"sign_in": False, "classes": True}).json() | {"saved_at": ""} == h.client.get("/links/accounts", headers=h.head).json()[h.stand.name == "microsoft"] | {"saved_at": ""}
    assert start().json()["code"] == "no_such_way"
    assert h.client.put(at, headers=h.head, json={"sign_in": True, "classes": True}).json()["state"] == "practice" and start().status_code == 200
    assert h.client.delete(at, headers=h.as_("teacher@haifa")).status_code == 403
    assert h.client.delete(at, headers=h.head).status_code == 204 and start().json()["code"] == "no_such_way"
    left = next(a for a in h.client.get("/links/accounts", headers=h.head).json() if a["provider"] == h.stand.name)
    assert (left["state"], left["domain"], left["client_id"], left["has_secret"]) == ("account_needed", "", "", False)
