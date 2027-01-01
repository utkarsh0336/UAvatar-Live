"""LTI 1.3 (points 266 and 311): a quiz or a lesson opens from a course, the right person comes in, the mark goes back; and everything that must not get through."""
from __future__ import annotations

import time
import uuid

import pytest

from school import db, limits
from school.modules.links import arrive, jose, lti, marks, stand_moodle
from school.modules.links.stands import serve
from school.offers import there
from school.people import by_email

from .test_lists import school

OFFERS = pytest.mark.skipif(not (there("learning.results") and there("learning.quiz_named")), reason="learning.results and learning.quiz_named are not in this copy yet")


class Course:
    """A school with a teacher and two students, and its practice Moodle on a port of its own."""
    def __init__(self, client, as_, name: str, stand, **more) -> None:
        name = f"lti-{name}"  # so that no other test of this module has the same people
        self.client, self.stand, self.name = client, stand, name
        self.sid, self.office = school(f"LTI {name}", students=2, classes=("8A",), office=f"office@{name}")
        self.head = as_(f"office@{name}")
        with db.school_by_id(self.sid) as c:
            self.klass = str(c.execute("select id from core.class").fetchone()["id"])
            self.subject = str(c.execute("insert into core.subject (school_id, code, name) values (%s, 'MATH', 'Mathematics') returning id", (self.sid,)).fetchone()["id"])
            self.students = [str(r["id"]) for r in c.execute("select id from core.person where kind = 'student' order by uid").fetchall()]
            for n, s in enumerate(self.students):
                c.execute("update core.person set email = %s where id = %s", (f"student{n}@{name}.example", s))
            self.teacher = str(c.execute("insert into core.person (school_id, kind, given_name, shown_name, email) values (%s, 'staff', 'Tea', 'Tea', %s) returning id", (self.sid, f"tea@{name}.example")).fetchone()["id"])
            c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'teacher')", (self.teacher, self.sid))
            c.execute("insert into core.teaches (school_id, class_id, subject_id, person_id) values (%s, %s, %s, %s)", (self.sid, self.klass, self.subject, self.teacher))
            self.lesson = str(c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body, state, approved_by, approved_at) values (%s, %s, 8, 'en', 'Fractions', '{}', 'approved', %s, now()) returning id",
                                        (self.sid, self.subject, self.teacher)).fetchone()["id"])
        made = client.post("/links/lti", headers=self.head, json={"name": "Our Moodle"})
        assert made.status_code == 201, made.text
        self.id = made.json()["id"]
        stand.tool = {"login": f"/links/lti/{self.id}/login", "launch": made.json()["ours"]["launch"]}
        stand.tool_keys = lambda: client.get(f"/links/lti/{self.id}/keys").json()["keys"]
        stand.people = [{"sub": "u-tea", "name": "Tea There", "email": f"tea@{name}.example", "teacher": True}, {"sub": "u-0", "name": "Zero There", "email": f"student0@{name}.example", "teacher": False},
                        {"sub": "u-office", "name": "Office There", "email": f"office@{name}.example", "teacher": True}, {"sub": "u-new", "name": "New There", "email": "nobody@x.example", "teacher": False}]
        stand.activities = {"a1": {"title": "Fractions", "custom": {"uavatar": f"lesson:{self.lesson}"}}}
        self.save(**more)

    def save(self, **more) -> dict:
        done = self.client.put(f"/links/lti/{self.id}", headers=self.head, json={"name": "Our Moodle", "trust_email": True} | self.stand.values() | more)
        assert done.status_code == 200, done.text
        return done.json()

    def go(self, sub: str, activity: str = "a1", jar: dict | None = None) -> tuple[str, dict]:
        """From the click in the course to the launch. -> (the address of our answer, the cookies of this browser)"""
        fields, jar = self.signed(sub, activity, jar)
        return self.launch(fields, jar)

    def signed(self, sub: str, activity: str = "a1", jar: dict | None = None) -> tuple[dict, dict]:
        self.client.cookies.clear()
        jar = jar if jar is not None else {}
        first = self.client.get(self.stand.tool["login"], params=self.stand.begin(sub, activity), cookies=jar, follow_redirects=False)
        assert first.status_code == 302, first.text
        jar.update(first.cookies)
        assert first.headers["location"].startswith(self.stand.at + "/auth?"), first.headers["location"]
        said = self.stand.answer("GET", "/auth", stand_moodle.asked(first.headers["location"]), {}, b"")
        to, fields = stand_moodle.fields(said)
        assert to == self.stand.tool["launch"]
        return fields, jar

    def launch(self, fields: dict, jar: dict) -> tuple[str, dict]:
        self.client.cookies.clear()
        done = self.client.post(f"/links/lti/{self.id}/launch", data=fields, cookies=jar, follow_redirects=False)
        assert done.status_code == 303, done.text
        jar.update(done.cookies)
        self.client.cookies.clear()
        return done.headers["location"].partition("#")[2], jar

    def arrive(self, jar: dict, path: str = "/links/arrive", **headers):
        self.client.cookies.clear()
        done = self.client.post(path, cookies=jar, headers=headers)
        self.client.cookies.clear()
        return done


@pytest.fixture
def course(client, as_, request):
    stand = stand_moodle.MoodleStand("", {}, list, [])
    with serve(stand) as stand.at:
        yield lambda name, **more: Course(client, as_, name, stand, **more)
    client.cookies.clear()


def refusal(c: Course) -> str:
    with db.school_by_id(c.sid) as q:
        row = q.execute("select detail from core.audit where what = 'lti.refused' order by n desc limit 1").fetchone()
    return row["detail"]["why"] if row else ""


def test_a_student_opens_a_lesson_from_his_course(course):
    c = course("opens")
    to, jar = c.go("u-0")
    assert to == "/links/arrive"
    said = c.arrive(jar)
    assert said.status_code == 200, said.text
    said = said.json()
    assert said["state"] == "in" and said["to"] == f"/links/open/lesson/{c.lesson}" and (said["stand_in"] == f"student0@{c.name}" or said["step"]["next"] == "done")
    assert c.arrive(jar).json()["code"] == "arrive_again"  # it counts once
    with db.school_by_id(c.sid) as q:
        assert q.execute("select person_id::text as p, how from links.known").fetchone() == {"p": c.students[0], "how": "email"}
        assert q.execute("select what, title from links.place").fetchone() == {"what": "lesson", "title": "Fractions"}
    # the address of the e-mail changes there; he is known by the number of that program now
    c.stand.people[1]["email"] = "other@x.example"
    assert c.arrive(c.go("u-0")[1]).json()["state"] == "in"


@pytest.mark.skipif(not there("people.come_in"), reason="people.come_in is not in this copy yet")
def test_the_sign_in_of_module_people(course, client):
    c = course("people")
    jar = c.go("u-0")[1]
    done = c.arrive(jar)
    assert done.json()["step"]["next"] == "done" and done.json()["stand_in"] == ""
    client.cookies.clear()
    assert client.get("/me", cookies=dict(done.cookies)).json()["uid"]
    # staff: the second step stays, and who has none sets it up in a sign-in of his own
    assert c.arrive(c.go("u-tea")[1]).json()["code"] == "sign_in_once"
    with db.school_by_id(c.sid) as q:
        q.execute("insert into people.secret (school_id, person_id) values (%s, %s)", (c.sid, c.teacher))
    with db.door() as q:
        q.execute("update people.secret set factor_on = true where person_id = %s", (c.teacher,))
    done = c.arrive(c.go("u-tea")[1])
    assert done.json()["step"]["next"] == "factor"
    assert client.get("/me", cookies=dict(done.cookies)).status_code == 401  # not in before the second step
    client.cookies.clear()
    with db.door() as q:
        q.execute("update people.secret set stopped_at = now() where person_id = %s", (c.teacher,))
    assert c.arrive(c.go("u-tea")[1]).json()["code"] == "account_stopped"


def test_what_the_signed_answer_may_not_say(course):
    c = course("says")
    now = int(time.time())
    C = lti.CLAIM
    for change, why in (({"iss": "https://other.example"}, "issuer"), ({"aud": "other"}, "audience"), ({"exp": now - 500}, "time"), ({"iat": now - 5000}, "time"), ({"nonce": "other"}, "nonce"), ({"sub": ""}, "person"),
                        ({C + "version": "1.1"}, "message"), ({C + "message_type": "Other"}, "message"), ({C + "deployment_id": "77"}, "deployment"), ({C + "deployment_id": None}, "deployment"), ({C + "deployment_id": ["1"]}, "deployment")):
        c.stand.change = lambda claims: claims | change
        to, jar = c.go("u-0")
        assert to == ("/links/arrive?no=lti_deployment" if why == "deployment" else "/links/arrive?no=lti_wrong") and refusal(c) == why, change
        assert arrive._cookie("a") not in jar
    # the office sees the number that it did not know
    assert c.client.get("/links/lti", headers=c.head).json()[0]["asked"] == "77"
    c.stand.change = lambda claims: claims
    his = jose.make()
    for sign in (lambda claims: jose.sign(claims, his.private, c.stand.key.kid), lambda claims: jose.sign(claims, his.private, his.kid), lambda claims: "a.b.c", lambda claims: "x" * 50_000):
        c.stand.sign = sign
        assert c.go("u-0")[0] == "/links/arrive?no=lti_wrong"
    with db.school_by_id(c.sid) as q:
        assert not q.execute("select 1 from links.known").fetchone() and not q.execute("select 1 from links.place").fetchone()


def test_a_step_counts_once_and_only_in_its_browser(course):
    c = course("once")
    fields, jar = c.signed("u-0")
    assert c.launch(dict(fields), dict(jar))[0] == "/links/arrive"
    assert c.launch(dict(fields), dict(jar))[0] == "/links/arrive?no=lti_again"  # the same answer a second time
    fields, jar = c.signed("u-0")
    assert c.launch(dict(fields), {})[0] == "/links/arrive?no=lti_again"  # somebody else's browser
    assert c.launch(dict(fields), dict(jar))[0] == "/links/arrive?no=lti_again"  # and after that it is worth nothing in the right one either
    _, other = c.signed("u-0")
    fields, jar = c.signed("u-0")
    assert c.launch(dict(fields), {k: v for k, v in other.items()})[0] == "/links/arrive?no=lti_again"
    assert c.launch({"id_token": fields["id_token"], "state": "x" * 43}, jar)[0] == "/links/arrive?no=lti_again"
    assert c.launch({"id_token": fields["id_token"]}, jar)[0] == "/links/arrive?no=lti_again"
    a, jar_a = c.signed("u-0")
    b, _ = c.signed("u-tea", jar=jar_a)
    assert c.launch({"id_token": a["id_token"], "state": b["state"]}, jar_a)[0] == "/links/arrive?no=lti_wrong"  # the answer to one question with the state of another
    fields, jar = c.signed("u-0")
    with db.pool().connection() as q:
        q.execute("update links.step set ends = now() - interval '1 second'")
    assert c.launch(fields, jar)[0] == "/links/arrive?no=lti_again"


def test_the_first_question(course, client):
    c = course("first")
    begin = c.stand.begin("u-0", "a1")
    for more in ({"iss": "https://evil.example"}, {"client_id": "other"}, {"login_hint": ""}, {"login_hint": "x" * 3000}):
        no = client.get(c.stand.tool["login"], params=begin | more, follow_redirects=False)
        assert no.status_code == 303 and no.headers["location"].endswith("no=lti_unknown"), more
    good = client.post(c.stand.tool["login"], data=begin | {"target_link_uri": "https://evil.example/"}, follow_redirects=False)
    assert good.status_code == 302 and "evil" not in good.headers["location"] and good.headers["location"].startswith(c.stand.at)
    assert client.get(f"/links/lti/{uuid.uuid4()}/login", params=begin, follow_redirects=False).headers["location"].endswith("no=lti_unknown")
    c.save(is_on=False)
    assert client.get(c.stand.tool["login"], params=begin, follow_redirects=False).headers["location"].endswith("no=lti_unknown")


@pytest.mark.skipif(not hasattr(limits, "FROM_OUTSIDE"), reason="limits.FROM_OUTSIDE is not in this copy yet")
def test_only_these_two_calls_take_the_form_of_another_website(course, client):
    c = course("form")
    far = {"Origin": "https://moodle.example.org"}
    assert client.post(c.stand.tool["login"], data=c.stand.begin("u-0", "a1"), headers=far, follow_redirects=False).status_code == 302
    assert client.post(f"/links/lti/{c.id}/launch", data={}, headers=far, follow_redirects=False).status_code == 303
    for path in ("/links/arrive", "/links/lti", f"/links/lti/{c.id}", f"/links/lti/{c.id}/launch/x", "/links/lti/choose", "/people/sign-in"):
        assert client.post(path, data={}, headers=far | c.head).json()["code"] == "strange_page", path


def test_who_it_is(course):
    c = course("who", trust_email=False)
    # not known for certain: nobody comes in, he says himself who he is
    jar = c.go("u-0")[1]
    said = c.arrive(jar).json()
    assert (said["state"], said["name"], said["step"]) == ("who", "Zero There", None)
    assert c.arrive(jar, "/links/arrive/me").status_code == 401  # first he signs in here
    me = {"X-Stand-In": f"student1@{c.name}"}
    assert c.arrive(jar, "/links/arrive/me", **{"X-Stand-In": "student1@haifa"}).json()["code"] == "other_school"
    jar = c.go("u-0")[1]
    assert c.arrive(jar, "/links/arrive/me", **me).json()["to"] == f"/links/open/lesson/{c.lesson}"
    assert c.arrive(c.go("u-0")[1]).json()["state"] == "in"
    with db.school_by_id(c.sid) as q:
        assert q.execute("select person_id::text as p, how from links.known").fetchone() == {"p": c.students[1], "how": "self"}
        q.execute("insert into links.outside (school_id, person_id, sourced_id) values (%s, %s, 'sis-tea')", (c.sid, c.teacher))
    # the number of the school's lists decides, also without the e-mail
    c.stand.people[0]["number"] = "sis-tea"
    said = c.arrive(c.go("u-tea")[1]).json()
    assert said.get("state") == "in" or said["code"] == "sign_in_once"  # known by his number. Who still has no second step sets it up in a sign-in of his own first
    # a teacher of ours whom Moodle calls a student is not let in by its word; nobody of the office ever is
    c.save(trust_email=True)
    with db.school_by_id(c.sid) as q:
        q.execute("delete from links.known")
    c.stand.people[0]["teacher"] = False
    assert c.arrive(c.go("u-tea")[1]).json()["state"] == "who"
    assert c.go("u-office")[0] == "/links/arrive?no=lti_office"
    assert c.arrive(c.go("u-new")[1]).json()["state"] == "who"
    with db.school_by_id(c.sid) as q:
        assert not q.execute("select 1 from core.person where given_name like 'New%%'").fetchone()  # nobody is made
    # and the office can take it back
    c.arrive(c.go("u-0")[1])
    known = c.client.get("/links/known", headers=c.head).json()
    assert len(known) == 1 and c.client.delete(f"/links/known/{known[0]['id']}", headers=c.head).status_code == 204


def test_somebody_who_has_left(course):
    c = course("left")
    assert c.arrive(c.go("u-0")[1]).json()["state"] == "in"
    with db.school_by_id(c.sid) as q:
        q.execute("update core.person set left_on = current_date where id = %s", (c.students[0],))
    assert c.arrive(c.go("u-0")[1]).json()["state"] == "who"


def test_schools_apart(course, client, as_):
    c = course("apart")
    other = as_("admin@haifa")
    assert client.get("/links/lti", headers=other).json() == []
    assert client.put(f"/links/lti/{c.id}", headers=other, json={"name": "x"}).status_code == 404 and client.delete(f"/links/lti/{c.id}", headers=other).status_code == 404
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        assert client.get("/links/lti", headers=as_(who)).status_code == 403 and client.post("/links/lti", headers=as_(who), json={"name": "x"}).status_code == 403
    with db.school(by_email("admin@haifa.example")) as q:
        foreign = q.execute("select id::text from core.lesson where state = 'approved' limit 1").fetchone()
    if foreign and foreign["id"] != c.lesson:  # a lesson of another school behind an activity is not there
        c.stand.activities["a2"] = {"title": "Foreign", "custom": {"uavatar": f"lesson:{foreign['id']}"}}
        assert c.arrive(c.go("u-0", "a2")[1]).json()["to"] == "/"
    for strange in ("lesson:../../x", "quiz:", 7, None, "file:" + c.lesson):
        c.stand.activities["a3"] = {"title": "Strange", "custom": {"uavatar": strange}}
        assert c.arrive(c.go("u-0", "a3")[1]).json()["to"] == "/"


def test_strange_values_of_the_office(course):
    c = course("values")
    for field, value in (("auth_url", "http://moodle.example.org/auth"), ("token_url", "https://10.0.0.1/token"), ("keys_url", "https://169.254.169.254/keys"), ("keys_url", "https://intranet/keys"), ("issuer", "moodle")):
        no = c.client.put(f"/links/lti/{c.id}", headers=c.head, json={"name": "x"} | c.stand.values() | {field: value})
        assert no.status_code == 422 and no.json()["field"] == field, (field, no.text)


def test_the_keys_of_the_other_program(course, monkeypatch):
    c = course("keys")
    asked = []
    good = c.stand.answer
    monkeypatch.setattr(c.stand, "answer", lambda method, path, *a: asked.append(path) or good(method, path, *a))
    for _ in range(3):
        c.go("u-0")
    assert asked.count("/keys") == 1  # kept for a while
    c.stand.key = jose.make()  # a new key there: looked up, but not again and again for a key that nobody has
    lti._keys[c.id] = (lti._keys[c.id][0], lti._keys[c.id][1] - 60, lti._keys[c.id][2])
    assert c.go("u-0")[0] == "/links/arrive" and asked.count("/keys") == 2
    his = jose.make()
    c.stand.sign = lambda claims: jose.sign(claims, his.private, his.kid)
    for _ in range(5):
        c.go("u-0")
    assert asked.count("/keys") == 2
    lti._keys.clear()
    monkeypatch.setattr(c.stand, "answer", lambda method, path, *a: stand_moodle.Said(500) if path == "/keys" else good(method, path, *a))
    assert c.go("u-0")[0] == "/links/arrive?no=lti_no_keys"


def quiz(c: Course, client, as_, title: str = "Fractions quiz") -> str:
    """A quiz of two questions of the teacher, made on his own ways."""
    me = as_(f"tea@{c.name}")
    with db.school_by_id(c.sid) as q:
        topic = q.execute("insert into learning.topic (school_id, subject_id, grade, code, names) values (%s, %s, 8, 'math.fractions', '{\"en\": \"Fractions\"}') on conflict do nothing returning id", (c.sid, c.subject)).fetchone()
        ids = [str(q.execute("""insert into learning.question (school_id, topic_id, kind, level, language, text, body, key, marks, state, made_by, approved_by, approved_at)
                                values (%s, %s, 'number', 1, 'en', %s, '{}', %s, 2, 'approved', %s, %s, now()) returning id""", (c.sid, topic["id"], f"What is {i} + {i}?", '{"value": "%s"}' % (2 * i), c.teacher, c.teacher)).fetchone()["id"]) for i in (1, 2)]
        z = str(q.execute("insert into learning.quiz (school_id, class_id, subject_id, title, language, place, state, made_by) values (%s, %s, %s, %s, 'en', 'home', 'open', %s) returning id", (c.sid, c.klass, c.subject, title, c.teacher)).fetchone()["id"])
        for n, i in enumerate(ids, 1):
            q.execute("insert into learning.quiz_question (school_id, quiz_id, question_id, n) values (%s, %s, %s, %s)", (c.sid, z, i, n))
    assert client.get(f"/learning/quizzes/{z}", headers=me).status_code == 200
    return z


def answered(c: Course, z: str, person: str, *points: float, release: bool = True) -> None:
    with db.school_by_id(c.sid) as q:
        for r, p in zip(q.execute("select question_id from learning.quiz_question where quiz_id = %s order by n", (z,)).fetchall(), points):
            a = q.execute("insert into learning.answer (id, school_id, quiz_id, question_id, person_id, way, given) values (core.uuid7(), %s, %s, %s, %s, 'text', '{}') returning id", (c.sid, z, r["question_id"], person)).fetchone()["id"]
            q.execute("insert into learning.mark (school_id, answer_id, points, out_of, how, final) values (%s, %s, %s, 2, 'teacher', true)", (c.sid, a, p))
        if release:
            q.execute("update learning.quiz set state = 'closed', released_at = now() where id = %s", (z,))


@OFFERS
def test_a_teacher_chooses_a_quiz_and_its_marks_go_back(course, client, as_):
    c = course("chooses")
    z = quiz(c, client, as_)
    tea = as_(f"tea@{c.name}")
    to = c.arrive(c.go("u-tea", "")[1]).json()
    if "code" in to:  # people.come_in wants a second step for a teacher; the way after it is the same
        with db.school_by_id(c.sid) as q:
            q.execute("insert into people.secret (school_id, person_id) values (%s, %s) on conflict do nothing", (c.sid, c.teacher))
        with db.door() as q:
            q.execute("update people.secret set factor_on = true where person_id = %s", (c.teacher,))
        to = c.arrive(c.go("u-tea", "")[1]).json()
    token = to["to"].removeprefix("/links/choose/")
    assert client.post("/links/lti/choose", headers=as_(f"student0@{c.name}"), json={"token": token, "what": "quiz", "id": z}).status_code == 403
    done = client.post("/links/lti/choose", headers=tea, json={"token": token, "what": "quiz", "id": z})
    assert done.status_code == 200, done.text
    assert client.post("/links/lti/choose", headers=tea, json={"token": token, "what": "quiz", "id": z}).json()["code"] == "choose_again"
    path = "/links/lti/back/" + done.json()["go"].rpartition("/")[2]
    page = client.get(path)
    assert "script-src 'sha256-" in page.headers["content-security-policy"] and f"form-action {c.stand.at}" in page.headers["content-security-policy"]
    assert client.get(path).status_code == 404
    at, fields = stand_moodle.fields(stand_moodle.Said(200, page.content))
    assert at == c.stand.at + "/deep"
    from urllib.parse import urlencode
    said = c.stand.answer("POST", "/deep", {}, {}, urlencode(fields).encode())
    assert said.status == 200, said.body
    new = next(k for k in c.stand.activities if k != "a1")
    assert c.stand.activities[new]["item"]["lineItem"]["scoreMaximum"] == 4
    # the student opens it from the course, answers, and the teacher gives the marks out
    assert c.arrive(c.go("u-0", new)[1]).json()["to"] == f"/links/open/quiz/{z}"
    answered(c, z, c.students[0], 2, 1, release=False)
    marks.send(c.sid)
    assert c.stand.scores == []  # nothing before the teacher said yes
    answered(c, z, c.students[1], 1)
    marks.send(c.sid)
    assert [(s["userId"], s["scoreGiven"], s["scoreMaximum"], s["activity"]) for s in c.stand.scores] == [("u-0", 3, 4, new)]  # the other one never came from there
    shown = client.get("/links/marks", headers=c.head).json()
    assert (shown["sent"], shown["waits"], shown["code"]) == (1, 1, "not_known_there")
    marks.send(c.sid)
    assert len(c.stand.scores) == 1  # once is enough
    with db.school_by_id(c.sid) as q:
        a = q.execute("select id from learning.answer where person_id = %s order by at limit 1", (c.students[0],)).fetchone()["id"]
        q.execute("insert into learning.mark (school_id, answer_id, points, out_of, how, final) values (%s, %s, 0, 2, 'teacher', true)", (c.sid, a))
    marks.send(c.sid)
    assert c.stand.scores[-1]["scoreGiven"] in (1, 2) and len(c.stand.scores) == 2  # the teacher corrected it


@OFFERS
def test_marks_go_only_to_this_moodle(course, client, as_):
    c = course("only")
    z = quiz(c, client, as_)
    c.stand.activities["q"] = {"title": "Q", "custom": {"uavatar": f"quiz:{z}"}}
    for place in ("https://evil.example/items/1/lineitem", "http://127.0.0.1:1/items/1", "javascript:alert(1)", 7):
        c.stand.change = lambda claims: claims | {lti.GRADES: {"scope": [lti.SCORE], "lineitem": place}}
        c.go("u-0", "q")
        with db.school_by_id(c.sid) as q:
            assert q.execute("select marks_to from links.place where thing_id = %s", (z,)).fetchone()["marks_to"] == "", place
    # and the page that takes the teacher's choice back has to be there too
    c.stand.change = lambda claims: claims | {lti.DEEP + "deep_linking_settings": {"deep_link_return_url": "https://evil.example/", "accept_types": ["ltiResourceLink"]}}
    assert c.go("u-tea", "")[0] == "/links/arrive?no=lti_wrong"


@OFFERS
def test_a_mark_that_does_not_get_through_is_tried_again(course, client, as_, monkeypatch):
    c = course("again")
    z = quiz(c, client, as_)
    c.stand.activities["q"] = {"title": "Q", "custom": {"uavatar": f"quiz:{z}"}}
    c.go("u-0", "q")
    answered(c, z, c.students[0], 2, 2)
    monkeypatch.setattr(c.stand, "tool_keys", list)  # it does not know our key
    for n in range(marks.TRIES):
        with db.school_by_id(c.sid) as q:
            q.execute("update links.mark set next_at = now()")
        marks.send(c.sid)
    shown = client.get("/links/marks", headers=c.head).json()
    assert (shown["failed"], shown["code"]) == (1, "said_no") and c.stand.scores == []
    monkeypatch.undo()
    assert client.post("/links/marks/send", headers=c.head).json()["sent"] == 1 and c.stand.scores[0]["scoreGiven"] == 4


def test_the_private_key_stays_here(course, client):
    c = course("private")
    public = client.get(f"/links/lti/{c.id}/keys").json()["keys"][0]
    assert set(public) == {"kty", "n", "e", "kid", "alg", "use"}
    with db.school_by_id(c.sid) as q:
        kept = q.execute("select private from links.own_key").fetchone()["private"]
    assert "PRIVATE" not in kept
    with pytest.raises(Exception), db.door() as q:
        q.execute("select private from links.own_key")


def test_nobody_fills_the_table(course, client, monkeypatch):
    c = course("fills")
    monkeypatch.setattr(arrive, "MOST", 3)
    said = [client.get(c.stand.tool["login"], params=c.stand.begin("u-0", "a1"), follow_redirects=False).status_code for _ in range(5)]
    assert said == [302, 302, 302, 429, 429]


def test_taken_away(course, client):
    c = course("taken")
    c.arrive(c.go("u-0")[1])
    assert client.delete(f"/links/lti/{c.id}", headers=c.head).status_code == 204
    with db.school_by_id(c.sid) as q:
        assert not q.execute("select 1 from links.known").fetchone() and not q.execute("select 1 from links.place").fetchone()
    assert client.get(f"/links/lti/{c.id}/keys").json() == {"keys": []}
