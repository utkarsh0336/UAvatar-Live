"""UAvatar's yes starts the real training (item 5 of the list for the rented card): with a typed limit, seen by the maker and by the admin, stopped, gone on with, ended.
Module 1 is its stand-in, in which a run at a rented place goes on until the test ends it. Nothing is rented."""
from __future__ import annotations

import pytest

from school import db
from school.modules.studio import offers, trainer
from school.modules.studio.tests.test_studio import make, png, stand_in  # noqa: F401  the same fixtures
from school.problems import Refused

ADMIN = "platform@uavatar"


@pytest.fixture
def slow(stand_in):
    stand_in.slow = True
    yield stand_in
    stand_in.slow, stand_in.closed = False, {}


@pytest.fixture
def asked(client, as_, make):
    """asked("teacher@haifa"): an avatar that is finished in practice and waits for UAvatar's yes. (its address, the address of its request)"""

    def one(who: str = "teacher@haifa", name: str = "Ms Rivka") -> tuple[str, str]:
        me, at = as_(who), f"/studio/avatars/{make(who, name=name)['id']}"
        client.post(f"{at}/practice-photos", headers=me)
        client.post(f"{at}/check", headers=me)
        client.post(f"{at}/voice", headers=me, json={"voice": "calm"})
        client.post(f"{at}/train", headers=me)
        assert client.post(f"{at}/finish", headers=me).json()["state"] == "ready"
        assert client.post(f"{at}/request", headers=me, json={}).json()["request"]["place"] == "modal", "the maker does not choose a place"
        return at, "/studio/queue/" + next(q["id"] for q in client.get("/studio/queue", headers=as_(ADMIN)).json() if q["avatar"] == name)

    return one


def inside(slow) -> tuple[str, dict]:
    return next((k, v) for k, v in reversed(slow.kept.items()) if not v["example"])


def test_from_the_yes_to_a_finished_avatar(client, as_, asked, slow):
    me, admin = as_("teacher@haifa"), as_(ADMIN)
    at, queue = asked()
    q = next(x for x in client.get("/studio/queue", headers=admin).json() if x["avatar"] == "Ms Rivka")
    assert {p["id"]: (p["ready"], bool(p["inr"])) for p in q["places"]} == {"modal": (True, True), "practice": (True, True)}, "what it is likely to cost is said before the yes"
    assert client.post(queue, headers=admin, json={"yes": True, "checked": True}).json()["code"] == "no_limit"
    for wrong in (0, -5, 2_000_000):
        assert client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": wrong}).status_code == 422
    id, a = inside(slow)
    assert not a["costs"], "nothing began without a limit"

    said = client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 500})
    assert said.status_code == 200 and said.json()["began"] is True
    assert client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 500}).status_code == 404, "a yes counts once"
    assert [(c["place"], c["limit_inr"], c["phase"]) for c in a["costs"]] == [("modal", 500, "checking")], "first the pictures and voices: what practice made does not count"
    mine = client.get(at, headers=me).json()
    assert (mine["state"], mine["percent"], mine["seconds_left"], mine["request"]["open"]) == ("checking", 40, 1800, True)
    assert "limit_inr" not in mine["request"] and "500" not in str(mine["request"]), "the maker sees no money of UAvatar"
    run = next(r for r in client.get("/studio/runs", headers=admin).json() if r["avatar"] == "Ms Rivka")
    assert (run["state"], run["works"], run["percent"], run["limit_inr"], run["used_inr"], run["place"], run["person"]) == ("checking", True, 40, 500, 10, "modal", "Dana Levi")

    assert client.post(f"{at}/stop", headers=me).json()["state"] == "stopped"
    assert client.post(f"{at}/go-on", headers=me).json()["state"] == "checking"
    assert a["costs"][-1]["limit_inr"] == 490, "what was spent before the stop is not given twice"
    slow.ended(id, inr=90)
    a["voices"] = [{"id": "calm", "name": "Calm", "state": "done", "file": "voices/calm/voice.wav"}]
    assert client.post(f"{at}/voice", headers=me, json={"voice": "calm"}).json()["first_yes"]
    assert client.post(f"{at}/train", headers=me).json()["state"] == "training"
    assert (a["costs"][-1]["place"], a["costs"][-1]["limit_inr"]) == ("modal", 400), "after the voice the same approval goes on"

    slow.ended(id, "limit", inr=400)
    mine = client.get(at, headers=me).json()
    assert (mine["state"], mine["stopped"]["code"], mine["request"]["used_up"]) == ("stopped", "limit", True)
    many = len(a["costs"])
    assert client.post(f"{at}/go-on", headers=me).json()["code"] == "limit_used"
    run = f"/studio/runs/{run['id']}"
    assert client.post(f"{run}/go-on", headers=admin, json={}).json()["code"] == "limit_used"
    assert client.post(f"{run}/go-on", headers=admin, json={"limit_inr": 450}).json()["code"] == "limit_used", "less than it has cost already"
    assert len(a["costs"]) == many, "the limit is never raised by itself"
    more = client.post(f"{run}/go-on", headers=admin, json={"limit_inr": 800}).json()
    assert more.get("works"), more
    assert a["costs"][-1]["limit_inr"] == 300
    slow.ended(id, inr=50)
    client.post(f"{at}/finish", headers=me)
    assert not [r for r in client.get("/studio/runs", headers=admin).json() if r["avatar"] == "Ms Rivka"], "finished: the approval is over"
    many = len(a["costs"])
    assert client.post(f"{at}/again", headers=me, json={"part": "voice"}).status_code == 200
    assert len(a["costs"]) == many, "after it nothing of this avatar is made on a rented machine without a new yes"


def test_what_did_not_succeed_can_be_left_out(client, as_, asked, slow):
    me = as_("teacher@haifa")
    at, queue = asked()
    client.post(queue, headers=as_(ADMIN), json={"yes": True, "checked": True, "limit_inr": 500})
    id, a = inside(slow)
    slow.ended(id, inr=20)
    a["voices"] = [{"id": "calm", "name": "Calm", "state": "done", "file": "voices/calm/voice.wav"}]
    client.post(f"{at}/voice", headers=me, json={"voice": "calm"})
    client.post(f"{at}/train", headers=me)
    slow.ended(id, "limit", inr=30)
    no = client.post(f"{at}/go-on", headers=me, json={"without": True})
    assert no.status_code == 409 and no.json()["code"] == "nothing_out", "the limit is no reason to leave a movement out"
    client.post(f"{at}/go-on", headers=me)
    slow.ended(id, "failed", inr=40)
    assert client.get(at, headers=me).json()["stopped"]["code"] == "failed"
    for who in ("student1@haifa", "teacher@bergen"):
        assert client.post(f"{at}/go-on", headers=as_(who), json={"without": True}).status_code in (403, 404), who
    assert client.post(f"{at}/go-on", headers=me, json={"without": True}).json()["state"] == "training"
    assert a["costs"][-1]["limit_inr"] == 500 - sum(c["inr"] for c in a["costs"][:-1]), "the same limit as before"


def test_when_the_place_is_closed_the_request_waits_as_before(client, as_, asked, slow):
    at, queue = asked()
    admin, yes = as_(ADMIN), {"yes": True, "checked": True, "limit_inr": 500, "say": "Go."}
    for why, code in (("The key of Modal is not on this PC yet.", "place_key"), ("No limit in rupees was given on this PC yet.", "place_limits"), ("The limits in dollars were given for 2026-12, and now it is 2027-01.", "place_limits"),
                      ("The Python for Modal is missing.", "place_program"), ("No limit ends its cost: a machine there is made by hand.", "place_no_limit")):
        slow.closed = {"modal": why}
        q = next(x for x in client.get("/studio/queue", headers=admin).json() if x["avatar"] == "Ms Rivka")
        assert next(p for p in q["places"] if p["id"] == "modal")["code"] == code
        no = client.post(queue, headers=admin, json=yes)
        assert (no.status_code, no.json()["code"]) == (409, code)
        r = client.get(at, headers=as_("teacher@haifa")).json()["request"]
        assert (r["state"], r["answer"], r["open"]) == ("waiting", "", False)
    assert not inside(slow)[1]["costs"] and not [r for r in client.get("/studio/runs", headers=admin).json() if r["avatar"] == "Ms Rivka"]
    slow.closed = {}
    assert client.post(queue, headers=admin, json=yes).status_code == 200


def test_the_whole_way_can_be_tried_for_free(client, as_, asked, slow):
    at, queue = asked()
    assert client.post(queue, headers=as_(ADMIN), json={"yes": True, "checked": True, "limit_inr": 100, "place": "practice"}).status_code == 200
    assert not inside(slow)[1]["costs"], "nothing was rented"
    run = next(r for r in client.get("/studio/runs", headers=as_(ADMIN)).json() if r["avatar"] == "Ms Rivka")
    assert (run["place"], run["used_inr"]) == ("practice", 0)
    assert client.post(queue.replace("queue", "runs") + "/end", headers=as_(ADMIN)).status_code == 204


def test_when_module_1_falls_silent_after_the_yes_the_approval_is_not_lost(client, as_, asked, slow, monkeypatch):
    """The service or the line ends between the written yes and the start: it may run or not. The approval stays, and "go on" begins what did not."""
    at, queue = asked()
    admin, real = as_(ADMIN), slow.run

    def silent(id, what, body):
        raise Refused(503, "The avatar trainer (module 1) does not answer.", code="no_trainer")
    monkeypatch.setattr(slow, "run", silent)
    assert client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 500}).status_code == 503
    monkeypatch.setattr(slow, "run", real)
    run = next(r for r in client.get("/studio/runs", headers=admin).json() if r["avatar"] == "Ms Rivka")
    assert run["works"] is False and run["used_inr"] == 0
    assert client.post(f"/studio/runs/{run['id']}/go-on", headers=admin, json={}).json()["works"]
    assert client.post(f"/studio/runs/{run['id']}/go-on", headers=admin, json={}).json()["code"] == "run_going", "and never twice at the same time"
    assert len(inside(slow)[1]["costs"]) == 1


@pytest.mark.parametrize("what", ["class", "all"])
def test_the_yes_says_how_much_it_learns(client, as_, asked, slow, what):
    admin = as_(ADMIN)
    _, queue = asked()
    at = next(p for p in client.get("/studio/queue", headers=admin).json()[0]["places"] if p["id"] == "modal")
    assert at["class_inr"] < at["inr"] and at["class_seconds"] < at["seconds"], "both prices are said before the yes"
    yes = {"yes": True, "checked": True, "limit_inr": 500} | ({"movements": what} if what == "all" else {})
    assert client.post(queue, headers=admin, json=yes | {"movements": "few"}).status_code == 422
    assert client.post(queue, headers=admin, json=yes).status_code == 200
    assert inside(slow)[1]["short"] is (what == "class"), "without a word it is what a class needs"


def test_one_avatar_that_module_1_lost_does_not_take_the_list_away(client, as_, asked, slow):
    admin = as_(ADMIN)
    for name in ("Ms Gone", "Ms Here"):
        _, queue = asked(name=name)
        assert client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 500}).status_code == 200
    lost = next(k for k, a in slow.kept.items() if a["name"] == "Ms Gone")
    was = slow.kept.pop(lost)
    try:
        runs = {r["avatar"]: r for r in client.get("/studio/runs", headers=admin).json()}
        assert (runs["Ms Gone"]["gone"], runs["Ms Gone"]["works"], runs["Ms Here"]["gone"]) == (True, False, False)
        assert client.post(f"/studio/runs/{runs['Ms Gone']['id']}/end", headers=admin).status_code == 204
        assert "Ms Gone" not in {r["avatar"] for r in client.get("/studio/runs", headers=admin).json()}
    finally:
        slow.kept[lost] = was


def test_the_pictures_stay_those_that_uavatar_looked_at(client, as_, asked, slow):
    import io
    me, (at, queue) = as_("teacher@haifa"), asked()
    one = lambda: [("files", ("head_front.png", io.BytesIO(png(800, 800)), "image/png"))]
    photo = client.get(at, headers=me).json()["photos"][0]["id"]
    for _ in ("while it waits", "after the yes"):
        assert client.post(f"{at}/photos", headers=me, files=one()).json()["code"] == "pictures_asked"
        assert client.post(f"{at}/practice-photos", headers=me).json()["code"] == "pictures_asked"
        assert client.delete(f"{at}/photos/{photo}", headers=me).json()["code"] == "pictures_asked"
        client.post(queue, headers=as_(ADMIN), json={"yes": True, "checked": True, "limit_inr": 500})
    assert client.request("DELETE", f"{at}/request", headers=me).json()["request"]["state"] == "withdrawn"
    assert inside(slow)[1]["state"] == "stopped", "the maker may always take it back: it stands still at once"
    assert client.post(f"{at}/photos", headers=me, files=one()).status_code == 200


def test_only_uavatar_sees_and_steers_the_runs(client, as_, asked, slow):
    at, queue = asked()
    client.post(queue, headers=as_(ADMIN), json={"yes": True, "checked": True, "limit_inr": 500})
    run = queue.replace("queue", "runs")
    for who in ("teacher@haifa", "admin@haifa", "principal@haifa", "student1@haifa", "parent@haifa", "teacher@bergen"):
        assert client.get("/studio/runs", headers=as_(who)).status_code == 403, who
        for what in ("stop", "go-on", "end"):
            assert client.post(f"{run}/{what}", headers=as_(who), json={"limit_inr": 9000}).status_code == 403, (who, what)
    for who in ("teacher2@haifa", "teacher@bergen"):  # another class, another school
        for what in ("stop", "go-on", "train", "check"):
            assert client.post(f"{at}/{what}", headers=as_(who)).status_code == 404, (who, what)
    assert inside(slow)[1]["state"] == "checking", "nobody of them stopped it"
    assert client.post(f"{run}/stop", headers=as_(ADMIN)).json()["state"] == "stopped"
    assert client.post(f"{run}/end", headers=as_(ADMIN)).status_code == 204
    assert client.post(f"{run}/go-on", headers=as_(ADMIN), json={}).json()["code"] == "no_run"
    many = len(inside(slow)[1]["costs"])
    client.post(f"{at}/go-on", headers=as_("teacher@haifa"))
    assert len(inside(slow)[1]["costs"]) == many, "after the end the maker goes on in practice only"


def test_uavatars_own_avatar_goes_the_same_way(client, as_, asked, slow):
    admin = as_(ADMIN)
    at, queue = asked(ADMIN, "Noa")
    assert client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 300}).status_code == 200
    run = next(r for r in client.get("/studio/runs", headers=admin).json() if r["avatar"] == "Noa")
    assert run["school"] == "UAvatar" and run["works"]
    assert client.get(at, headers=admin).json()["request"]["open"]
    assert client.post(f"/studio/runs/{run['id']}/end", headers=admin).status_code == 204


def test_the_log_of_the_school_names_every_step(client, as_, asked, slow, haifa):
    at, queue = asked()
    client.post(queue, headers=as_(ADMIN), json={"yes": True, "checked": True, "limit_inr": 500})
    client.post(queue.replace("queue", "runs") + "/stop", headers=as_(ADMIN))
    client.post(queue.replace("queue", "runs") + "/go-on", headers=as_(ADMIN), json={"limit_inr": 700})
    with db.school(haifa) as c:
        rows = c.execute("select what, detail from core.audit where what like 'training.%%' order by n desc limit 4").fetchall()
    assert [r["what"] for r in rows] == ["training.limit", "training.stopped", "training.answered", "training.asked"]
    assert rows[0]["detail"]["limit_inr"] == 700 and rows[2]["detail"]["limit_inr"] == 500


def test_the_speed_of_a_voice_for_the_classroom(client, as_, make, haifa):
    a = make(speed="0.85")
    with db.school(haifa) as c:
        name = c.execute("select trainer_id from studio.avatar where id = %s", (a["id"],)).fetchone()["trainer_id"]
        assert (offers.speed(c, name), offers.speed(c, "eitan")) == (0.85, 1.0)
    assert trainer.door().practice


def test_everything_is_judged_side_by_side(client, as_, make, stand_in):
    me, at = as_("teacher@haifa"), f"/studio/avatars/{make()['id']}"
    client.post(f"{at}/practice-photos", headers=me)
    client.post(f"{at}/check", headers=me)
    first = client.get(f"{at}/judge", headers=me).json()
    assert {r["kind"] for r in first["rows"]} == {"pictures"} and len(first["rows"]) == 8 and not first["can_start"]
    client.post(f"{at}/voice", headers=me, json={"voice": "calm"})
    client.post(f"{at}/train", headers=me)
    seen = client.get(f"{at}/judge", headers=me).json()
    assert {r["item"] for r in seen["rows"]} == {"movements/talk_open", "poses/ready"} and all(r["practice"] for r in seen["rows"])
    say = lambda **said: client.post(f"{at}/judge", headers=me, json=said)
    assert next(r for r in say(item="poses/ready", word="good").json()["rows"] if r["kind"] == "poses")["word"] == "good"
    again = say(item="movements/talk_open", word="again", wrong="a finger is missing").json()
    assert again["marked"] == 1 and again["can_start"] and next(r for r in again["rows"] if r["kind"] == "movements")["wrong"] == "a finger is missing"
    assert client.post(f"{at}/finish", headers=me).json()["code"] == "marked_again", "a mark is never passed over"
    for wrong in ({"item": "movements/nobody", "word": "good"}, {"item": "consent/form", "word": "good"}, {"item": "movements/../x", "word": "good"}, {"item": "poses/ready", "word": "bad"}):
        assert say(**wrong).status_code in (404, 422), wrong
    for who in ("teacher2@haifa", "teacher@bergen", "platform@uavatar"):
        assert client.get(f"{at}/judge", headers=as_(who)).status_code == 404 == client.post(f"{at}/judge", headers=as_(who), json={"item": "poses/ready", "word": "good"}).status_code, who
    for who in ("student1@haifa", "admin@haifa"):
        assert client.get(f"{at}/judge", headers=as_(who)).status_code == 403
    assert client.post(f"{at}/judge/start", headers=me).json()["state"] == "second_yes"
    say(item="movements/talk_open", word="")
    assert client.post(f"{at}/judge/start", headers=me).json()["code"] == "nothing_marked"
    assert client.post(f"{at}/finish", headers=me).json()["state"] == "ready"
