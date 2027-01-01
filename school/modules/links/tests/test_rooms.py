"""Google Classroom and Microsoft Teams (points 268 and 269): courses, class list, a quiz as an assignment, marks back; and what must not work."""
from __future__ import annotations

from urllib.parse import parse_qsl, urlsplit

import pytest

from school import db
from school.modules.links import marks, rooms

from .test_lti import OFFERS, answered, quiz
from .test_oidc import House, house  # noqa: F401 - the school with its practice Google or Microsoft


def allow(h: House, who: int = 0, person: str = "tea") -> str:
    """The teacher says yes on the page of the provider. -> where he lands"""
    h.client.cookies.clear()
    said = h.client.post(f"/links/rooms/{h.stand.name}/permit", headers=h.as_(f"{person}@{h.name}"))
    assert said.status_code == 200, said.text
    jar = dict(said.cookies)
    return h.back(h.chosen(dict(parse_qsl(urlsplit(said.json()["go"]).query)), who), jar)[0]


def way(h: House) -> dict:
    return next(w for w in h.client.get("/links/rooms", headers=h.as_(f"tea@{h.name}")).json()["ways"] if w["provider"] == h.stand.name)


def test_a_teacher_says_yes_and_takes_it_back(house):  # noqa: F811
    h = house("r-yes")
    me = h.as_(f"tea@{h.name}")
    assert (way(h)["on"], way(h)["practice"], way(h)["allowed"]) == (True, True, False)
    assert h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=me).json()["code"] == "no_permit"
    assert allow(h) == "/links/rooms" and way(h)["allowed"]
    with db.school_by_id(h.sid) as c:
        kept = c.execute("select refresh, scopes from links.permit").fetchone()
    assert not any(t in kept["refresh"] for t in h.stand.refresh)  # sealed
    assert [c["name"] for c in h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=me).json()] == ["Practice course 1"]
    assert [c["name"] for c in h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=me).json()] == ["Practice course 1"]  # a second time, with the token of a second time
    h.stand.refresh.clear()  # taken back there
    assert h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=me).json()["code"] == "no_permit"
    assert h.client.delete(f"/links/rooms/{h.stand.name}/permit", headers=me).status_code == 204 and not way(h)["allowed"]


def test_the_yes_of_somebody_else_or_half_a_yes(house):  # noqa: F811
    h = house("r-half")
    assert allow(h, who=1) == "/links/rooms?no=no_permit"  # the account of a student of ours
    assert allow(h, who=4) == "/links/arrive?no=signin_domain"  # an account of another house
    h.stand.withheld = {rooms.SCOPES[h.stand.name][0]}
    assert allow(h) == "/links/rooms?no=no_permit" and not way(h)["allowed"]
    h.stand.withheld = set()
    for who in (f"zero@{h.name}", f"office@{h.name}", "parent@haifa"):
        assert h.client.post(f"/links/rooms/{h.stand.name}/permit", headers=h.as_(who)).status_code == 403, who
        assert h.client.get("/links/rooms", headers=h.as_(who)).status_code == 403


def test_the_class_list_is_compared_and_changes_nothing(house):  # noqa: F811
    h = house("r-list")
    me = h.as_(f"tea@{h.name}")
    allow(h)
    with db.school_by_id(h.sid) as c:
        before = c.execute("select count(*) as n from core.person").fetchone()["n"]
    done = h.client.put(f"/links/rooms/{h.stand.name}/courses", headers=me, json={"course": "c1", "class_id": h.klass})
    assert done.status_code == 200, done.text
    assert (done.json()["same"], done.json()["only_there"], done.json()["only_here"]) == (2, ["Far", "New"], [])
    with db.school_by_id(h.sid) as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == before
        assert {r["p"] for r in c.execute("select person_id::text as p from links.known").fetchall()} == set(h.students)
        assert "Far" not in str(c.execute("select detail from core.audit where what = 'rooms.linked'").fetchall())
    assert way(h)["linked"][0]["class_id"] == h.klass
    for body, code in (({"course": "c1", "class_id": "00000000-0000-4000-8000-000000000000"}, "no_class"), ({"course": "other", "class_id": h.klass}, "no_course")):
        assert h.client.put(f"/links/rooms/{h.stand.name}/courses", headers=me, json=body).json()["code"] == code


@OFFERS
def test_a_quiz_goes_into_the_course_and_its_marks_come_after_it(house, client, as_):  # noqa: F811
    h = house("r-gives")
    me = as_(f"tea@{h.name}")
    allow(h)
    course = h.client.put(f"/links/rooms/{h.stand.name}/courses", headers=me, json={"course": "c1", "class_id": h.klass}).json()["id"]
    z = quiz(h, client, as_)
    done = h.client.post("/links/rooms/give", headers=me, json={"course_id": course, "what": "quiz", "id": z})
    assert done.status_code == 201, done.text
    w = h.stand.work["w1"]
    assert w["title"] == "Fractions quiz" and w["link"].endswith(f"/school.html#/links/open/quiz/{z}") and w["out_of"] == 4 and w.get("published", True)
    assert h.client.post("/links/rooms/give", headers=me, json={"course_id": course, "what": "quiz", "id": z}).status_code == 201 and len(h.stand.work) == 1  # not twice
    assert h.client.post("/links/rooms/give", headers=as_(f"zero@{h.name}"), json={"course_id": course, "what": "quiz", "id": z}).status_code == 403
    assert h.client.post("/links/rooms/give", headers=as_("teacher@haifa"), json={"course_id": course, "what": "quiz", "id": z}).json()["code"] == "no_thing"
    answered(h, z, h.students[0], 2, 1, release=False)
    marks.send(h.sid)
    assert w["marks"] == {}
    answered(h, z, h.students[1], 0, 1)
    marks.send(h.sid)
    zero, one = h.stand.people[1]["id"], h.stand.people[2]["id"]
    assert w["marks"] == {zero: 3, one: 1} and w["returned"] == {zero, one}
    seen = h.stand.answer("GET", "/seen/w1", {}, {}, b"").body.decode()  # what the practice course shows in the browser
    assert "Fractions quiz" in seen and w["link"] in seen and ": 3 / 4 (returned)" in seen
    assert client.get("/links/marks", headers=h.head).json()["sent"] == 2
    # the teacher leaves the school: nothing is sent in his name any more
    with db.school_by_id(h.sid) as c:
        c.execute("update core.person set left_on = current_date where id = %s", (h.teacher,))
        c.execute("update links.mark set state = 'waits', points = 2")
    marks.send(h.sid)
    assert w["marks"] == {zero: 3, one: 1}


def test_strange_answers_of_the_other_side(house, monkeypatch):  # noqa: F811
    from school.modules.links.stands import as_json
    h = house("r-odd")
    me = h.as_(f"tea@{h.name}")
    allow(h)
    good = h.stand.answer
    at = lambda: h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=me)
    for body in ([], {"courses": "x", "value": "x"}, {"courses": [{"id": "../../admin", "name": "x"}], "value": [{"id": "../../admin", "displayName": "x"}]}, {"courses": [{"id": 7}], "value": [{"id": 7}]},
                 {"courses": [], "value": [], "@odata.nextLink": "https://evil.example/next"} if h.stand.name == "microsoft" else {"courses": [7]}):
        monkeypatch.setattr(h.stand, "answer", lambda m, p, *a: as_json(body) if p.startswith("/api") else good(m, p, *a))
        said = at()
        assert said.status_code == 424 and said.json()["code"] == "far_strange", (body, said.text)
    monkeypatch.setattr(h.stand, "answer", lambda m, p, *a: as_json({}, 403) if p.startswith("/api") else good(m, p, *a))
    assert at().json()["code"] == "far_not_allowed"


def test_switched_off_by_the_office(house):  # noqa: F811
    h = house("r-stop")
    allow(h)
    with db.school_by_id(h.sid) as c:
        c.execute("update links.account set classes = false")
    assert not way(h)["on"] and h.client.get(f"/links/rooms/{h.stand.name}/courses", headers=h.as_(f"tea@{h.name}")).json()["code"] == "rooms_off"
