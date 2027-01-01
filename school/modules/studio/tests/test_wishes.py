"""What a maker chooses for an avatar: other clothes, another voice also later, and whether the own school may use it. Module 1 is its stand-in."""
from __future__ import annotations

import pytest

from school import db
from school.modules.studio import api
from school.modules.studio.tests.test_runs import ADMIN, asked, inside, slow  # noqa: F401  the same fixtures
from school.modules.studio.tests.test_studio import PDF, make, stand_in  # noqa: F401


@pytest.fixture
def ready(client, as_, make):
    """ready("teacher@haifa"): the address of an avatar that is finished in practice."""

    def one(who: str = "teacher@haifa", **fields) -> str:
        me, at = as_(who), f"/studio/avatars/{make(who, **fields)['id']}"
        client.post(f"{at}/practice-photos", headers=me)
        for what, body in (("check", None), ("voice", {"voice": "calm"}), ("train", None), ("finish", None)):
            a = client.post(f"{at}/{what}", headers=me, json=body).json()
        assert a["state"] == "ready", a
        return at

    return one


def forget(client, me, id: str) -> None:
    client.request("DELETE", f"/studio/avatars/{id}", headers=me, json={"name": client.get(f"/studio/avatars/{id}", headers=me).json()["name"]})


def test_clothes_are_chosen_when_it_is_made_or_for_a_second_one(client, as_, make, ready, stand_in):
    me = as_("teacher@haifa")
    form = {"name": "Ms Dress", "language": "en", "person": "ai", "adult": "true"}
    for odd in ("shirt green", "jacket white", "crown gold"):
        assert client.post("/studio/avatars", headers=me, data=form | {"clothes": odd}).status_code == 422
    a = make("teacher@haifa", clothes="jacket grey")
    assert a["clothes"] == "jacket grey" and inside(stand_in)[1]["clothes"] == "jacket grey"

    at = ready(name="Ms Plain")
    assert client.get(at, headers=me).json()["clothes"] == ""
    assert client.post(f"{at}/dressed", headers=me, json={"name": "Ms Blue", "clothes": ""}).status_code == 422, "a second one in the same clothes is none"
    new = client.post(f"{at}/dressed", headers=me, json={"name": "Ms Blue", "clothes": "shirt blue"})
    assert new.status_code == 201, new.text
    new = new.json()
    try:
        assert (new["name"], new["clothes"], new["state"], new["person"], new["in_use"], len(new["photos"])) == ("Ms Blue", "shirt blue", "first_yes", "ai", False, 8)
        assert {p["place"] for p in new["photos"]} == {p["place"] for p in client.get(at, headers=me).json()["photos"]}
        old = client.get(at, headers=me).json()
        assert (old["state"], old["clothes"], old["name"]) == ("ready", "", "Ms Plain"), "the old one stays as it is"
    finally:
        forget(client, me, new["id"])


def test_the_picture_of_a_real_person_is_never_dressed(client, as_, make):
    me = as_("teacher@haifa")
    fields = {"name": "Ms Real", "language": "en", "person": "real", "adult": "true", "clothes": "shirt blue"}
    assert client.post("/studio/avatars", headers=me, data=fields, files={"consent": PDF()}).json()["code"] == "clothes_real"
    a = make("teacher@haifa", person="real", consent=PDF())
    assert client.post(f"/studio/avatars/{a['id']}/dressed", headers=me, json={"name": "Ms Blue", "clothes": "shirt blue"}).json()["code"] == "clothes_real"


def test_a_second_one_that_fails_leaves_nothing(client, as_, ready, stand_in, monkeypatch):
    me, at = as_("teacher@haifa"), ready()
    there, mine = set(stand_in.kept), len(client.get("/studio/avatars", headers=me).json()["avatars"])
    monkeypatch.setattr(stand_in, "photos", lambda id, files: (_ for _ in ()).throw(api.Refused(503, "gone", code="no_trainer")))
    assert client.post(f"{at}/dressed", headers=me, json={"name": "Ms Blue", "clothes": "shirt blue"}).status_code == 503
    assert set(stand_in.kept) == there and len(client.get("/studio/avatars", headers=me).json()["avatars"]) == mine


def test_another_voice_for_a_finished_avatar(client, as_, ready, stand_in):
    me, at = as_("teacher@haifa"), ready()
    assert client.post(f"{at}/voice", headers=me, json={"voice": "nobody"}).json()["code"] == "no_voice"
    assert client.post(f"{at}/voice", headers=me, json={"voice": "calm"}).json()["state"] == "ready", "the same voice changes nothing"
    other = next(v["id"] for v in client.get(at, headers=me).json()["voices"] if v["id"] != "calm")
    a = client.post(f"{at}/voice", headers=me, json={"voice": other}).json()
    assert (a["voice"], a["state"]) == (other, "second_yes"), "the maker listens and says yes once more"
    assert client.post(f"{at}/finish", headers=me).json()["state"] == "ready"

    inside(stand_in)[1]["practice"] = False  # as after a real training, whose approval is over
    for what, body in (("voice", {"voice": "calm"}), ("again", {"part": "voice"})):
        assert client.post(f"{at}/{what}", headers=me, json=body).json()["code"] == "yes_needed", "practice never puts a stand-in in the place of something real"
    a = client.get(at, headers=me).json()
    assert (a["voice"], a["state"]) == (other, "ready"), "and nothing of it was touched"


def test_with_an_open_approval_the_other_voice_is_made_at_its_place(client, as_, asked, slow):
    me, admin = as_("teacher@haifa"), as_(ADMIN)
    at, queue = asked()
    client.post(queue, headers=admin, json={"yes": True, "checked": True, "limit_inr": 500})
    id, a = inside(slow)
    slow.ended(id)
    a["state"], a["practice"], other = "second_yes", False, next(v["id"] for v in a["voices"] if v["id"] != "calm")
    assert client.post(f"{at}/voice", headers=me, json={"voice": other}).json()["state"] == "training"
    assert (a["costs"][-1]["place"], a["costs"][-1]["limit_inr"]) == ("modal", 490)
    slow.ended(id)


def test_a_finished_avatar_is_switched_on_for_the_classes_of_its_school(client, as_, make, ready, haifa, stand_in, monkeypatch):
    me, draft = as_("teacher@haifa"), make(name="Ms Draft")
    assert client.put(f"/studio/avatars/{draft['id']}/in-class", headers=me, json={"on": True}).json()["code"] == "not_trained"
    at = ready(name="Zz Ready")

    def choices(who: str) -> list[str]:
        return [a["name"] for a in client.get("/classroom/today", headers=as_(who)).json()["avatars"]]

    assert client.get(at, headers=me).json()["in_use"] is False and "Zz Ready" not in choices("teacher@haifa")
    for who, code in (("teacher2@haifa", 404), ("teacher@bergen", 404), ("student1@haifa", 403), ("admin@haifa", 403)):
        assert client.put(f"{at}/in-class", headers=as_(who), json={"on": True}).status_code == code, who
    assert client.put(f"{at}/in-class", headers=me, json={"on": True}).json()["in_use"] is True
    assert "Zz Ready" in choices("teacher@haifa") and "Zz Ready" in choices("teacher2@haifa") and "Zz Ready" not in choices("teacher@bergen")
    assert "Zz Ready" in [a["name"] for a in client.get("/classroom/manner", headers=as_("admin@haifa")).json()["avatars"]], "the school's admin can give it to a grade"
    with db.school(haifa) as c:
        assert c.execute("select detail from core.audit where what = 'avatar.in_class' order by n desc limit 1").fetchone()["detail"] == {"on": True}

    client.post(f"{at}/again", headers=me, json={"part": "voice"})
    assert "Zz Ready" not in choices("teacher@haifa"), "while a part of it is made again no class can choose it"
    client.post(f"{at}/finish", headers=me)
    assert client.put(f"{at}/in-class", headers=me, json={"on": True}).json()["in_use"] is True
    assert client.put(f"{at}/in-class", headers=me, json={"on": False}).json()["in_use"] is False and "Zz Ready" not in choices("teacher@haifa")

    monkeypatch.setattr(api, "practice", lambda: False)  # a school that really works: no stand-ins before students
    assert client.put(f"{at}/in-class", headers=me, json={"on": True}).json()["code"] == "practice_only"
    inside(stand_in)[1]["practice"] = False
    assert client.put(f"{at}/in-class", headers=me, json={"on": True}).json()["in_use"] is True


def test_an_avatar_of_uavatar_itself_is_in_no_school(client, as_, make):
    a = make(ADMIN, name="Mr Ours")
    assert client.put(f"/studio/avatars/{a['id']}/in-class", headers=as_(ADMIN), json={"on": True}).json()["code"] == "no_school"
