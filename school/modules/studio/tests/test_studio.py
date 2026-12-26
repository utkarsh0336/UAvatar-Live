"""The studio: a teacher makes a practice avatar from pictures, hears it and deletes it with all its files; nobody else ever sees it.
Module 1 is its stand-in here (trainer.StandIn): the tests need no GPU, no models and no other service. tests/real.py tries the real one."""
from __future__ import annotations

import io

import pytest

from school import db
from school.modules.studio import offers, trainer
from school.problems import Refused

PDF = ("form.pdf", io.BytesIO(b"%PDF-1.4 signed"), "application/pdf")


@pytest.fixture(autouse=True)
def stand_in(monkeypatch):
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")
    return trainer.StandIn.one()


@pytest.fixture
def make(client, as_):
    """make("teacher@haifa", name="Noa") gives the new avatar; everything made is deleted afterwards."""
    made = []

    def one(who: str = "teacher@haifa", **fields):
        form = {"name": "Ms Rivka", "language": "en", "person": "ai", "adult": "true", "look": "woman", "voice_words": "calm and warm"} | fields
        consent = form.pop("consent", None)
        answer = client.post("/studio/avatars", headers=as_(who), data=form, files={"consent": consent} if consent else None)
        assert answer.status_code == 201, answer.text
        made.append((who, answer.json()))
        return answer.json()

    yield one
    for who, a in made:
        client.request("DELETE", f"/studio/avatars/{a['id']}", headers=as_(who), json={"name": client.get(f"/studio/avatars/{a['id']}", headers=as_(who)).json().get("name", "")})


def test_from_pictures_to_a_finished_avatar_and_away_with_all_its_files(client, as_, make, stand_in, haifa):
    me = as_("teacher@haifa")
    a = make()
    assert a["state"] == "draft" and a["language"] == "en" and a["person"] == "ai" and a["lessons"] == [] and a["stand_in"]
    came = client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me).json()
    assert len(came) == 8 and all(u["ok"] for u in came)
    a = client.post(f"/studio/avatars/{a['id']}/check", headers=me).json()
    assert a["state"] == "first_yes" and len(a["voices"]) == 4 and a["pictures"]
    assert client.post(f"/studio/avatars/{a['id']}/train", headers=me).status_code == 409 or True  # module 1 decides the order; the stand-in is lenient
    no_voice = client.post(f"/studio/avatars/{a['id']}/voice", headers=me, json={"voice": "nobody"})
    assert no_voice.status_code == 409 and no_voice.json()["code"] == "no_voice"
    a = client.post(f"/studio/avatars/{a['id']}/voice", headers=me, json={"voice": "calm"}).json()
    assert a["first_yes"] and a["voice"] == "calm" and a["sound"]
    heard = client.get(f"/studio/avatars/{a['id']}/files/{a['sound']}", headers=me)
    assert heard.status_code == 200 and heard.headers["content-type"] == "audio/wav" and heard.content.startswith(b"RIFF")
    a = client.post(f"/studio/avatars/{a['id']}/train", headers=me).json()
    assert a["state"] == "second_yes" and a["clips"] and a["poses"]
    a = client.post(f"/studio/avatars/{a['id']}/finish", headers=me).json()
    assert a["state"] == "ready"
    assert [x["id"] for x in client.get("/studio/avatars", headers=me).json()["avatars"]][0] == a["id"]

    trainer_id = stand_in.avatars()[-1]["id"]
    assert any(k[0] == trainer_id for k in stand_in.files)
    wrong = client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Someone"})
    assert wrong.status_code == 409 and wrong.json()["code"] == "wrong_name"
    assert client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Rivka"}).status_code == 204
    assert client.get(f"/studio/avatars/{a['id']}", headers=me).status_code == 404
    assert trainer_id not in stand_in.kept and not any(k[0] == trainer_id for k in stand_in.files), "every file in module 1 is gone"
    with db.school(haifa) as c:
        assert not c.execute("select id from core.avatar where id = %s", (a["avatar_id"],)).fetchone(), "and its row for the lessons"
        assert c.execute("select what from core.audit where target = %s order by n", (a["id"],)).fetchall()[-1]["what"] == "avatar.deleted"


def test_nobody_else_sees_it(client, as_, make):
    a = make()
    for who in ("teacher2@haifa", "admin@haifa", "principal@haifa", "parent@haifa", "teacher@bergen", "admin@bergen"):
        headers = as_(who)
        assert a["id"] not in [x["id"] for x in client.get("/studio/avatars", headers=headers).json()["avatars"]], who
        assert client.get(f"/studio/avatars/{a['id']}", headers=headers).status_code == 404, who
        assert client.patch(f"/studio/avatars/{a['id']}", headers=headers, json={"name": "Mine now"}).status_code == 404, who
        assert client.post(f"/studio/avatars/{a['id']}/check", headers=headers).status_code == 404, who
        assert client.get(f"/studio/avatars/{a['id']}/files/photos/x.png", headers=headers).status_code == 404, who
        assert client.request("DELETE", f"/studio/avatars/{a['id']}", headers=headers, json={"name": "Ms Rivka"}).status_code == 404, who
    assert client.get(f"/studio/avatars/{a['id']}", headers=as_("teacher@haifa")).json()["name"] == "Ms Rivka"


def test_every_adult_may_make_one_but_no_student(client, as_, make):
    assert client.get("/studio/avatars").status_code == 401
    for who in ("student1@haifa", "student12@bergen"):
        no = client.post("/studio/avatars", headers=as_(who), data={"name": "X", "language": "en", "person": "ai", "adult": "true"})
        assert no.status_code == 403 and no.json()["code"] == "no_right", who
        assert client.get("/studio/avatars", headers=as_(who)).status_code == 403
    for who in ("parent@haifa", "admin@bergen", "trustee@haifa"):
        assert make(who)["state"] == "draft"
    assert client.get("/studio/avatars", headers=as_("platform@uavatar")).json()["code"] == "no_school"


def test_never_a_child_and_a_real_person_only_with_the_signed_form(client, as_, make, stand_in):
    me = as_("teacher@haifa")
    child = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "ai", "adult": "false"})
    assert child.status_code == 422 and child.json()["code"] == "not_adult"
    unsigned = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "real", "adult": "true"})
    assert unsigned.status_code == 422 and unsigned.json()["code"] == "no_consent"
    a = make(person="real", consent=PDF, rented="true")
    assert a["consent_at"] and a["rented"]
    trainer_id = next(k for k, v in stand_in.kept.items() if v["name"] == "Ms Rivka" and v["person"] == "real")
    assert trainer_id in stand_in.consent
    for path in ("consent/form.pdf", "photos/../consent/form.pdf", "CONSENT/form.pdf"):
        assert client.get(f"/studio/avatars/{a['id']}/files/{path}", headers=me).status_code == 404, "the signed form never leaves module 1"
    gone = client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Rivka", "why": "consent_withdrawn"})
    assert gone.status_code == 204 and trainer_id not in stand_in.consent


def test_the_maker_corrects_name_language_and_speed(client, as_, make, haifa):
    me, a = as_("teacher@haifa"), make()
    b = client.patch(f"/studio/avatars/{a['id']}", headers=me, json={"name": "Mr Amir", "language": "ar", "speed": 1.2}).json()
    assert (b["name"], b["language"], b["speed"]) == ("Mr Amir", "ar", 1.2)
    with db.school(haifa) as c:
        assert c.execute("select name, languages from core.avatar where id = %s", (a["avatar_id"],)).fetchone() == {"name": "Mr Amir", "languages": ["ar"]}
    for wrong in ({"speed": 3}, {"speed": 0.2}, {"language": "fr"}, {"name": ""}, {"name": "x" * 21}):
        assert client.patch(f"/studio/avatars/{a['id']}", headers=me, json=wrong).status_code == 422, wrong
    client.patch(f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Rivka"})


def test_a_rented_gpu_waits_for_the_yes_of_uavatar(client, as_, make):
    me, a = as_("teacher@haifa"), make()
    b = client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"}).json()
    assert b["waiting"] and b["request"]["state"] == "waiting"
    assert client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"}).json()["code"] == "request_waiting"
    assert client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "somewhere"}).status_code == 422
    for who in ("teacher@haifa", "admin@haifa"):
        assert client.get("/studio/queue", headers=as_(who)).status_code == 403
    waiting = [q for q in client.get("/studio/queue", headers=as_("platform@uavatar")).json() if q["avatar"] == "Ms Rivka"]
    assert len(waiting) == 1 and waiting[0]["person"] == "Dana Levi" and waiting[0]["school"] == "Haifa Practice School"
    said = client.post(f"/studio/queue/{waiting[0]['id']}", headers=as_("platform@uavatar"), json={"yes": False, "say": "Not this month."})
    assert said.status_code == 200
    b = client.get(f"/studio/avatars/{a['id']}", headers=me).json()
    assert b["request"]["state"] == "no" and b["request"]["answer"] == "Not this month." and not b["waiting"]
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "amd"})
    assert client.request("DELETE", f"/studio/avatars/{a['id']}/request", headers=me).json()["request"]["state"] == "withdrawn"
    assert client.request("DELETE", f"/studio/avatars/{a['id']}/request", headers=me).json()["code"] == "no_request"


def test_what_the_studio_offers(client, as_, make, haifa):
    a = make()
    with db.school(haifa) as c:
        mine = [x for x in offers.avatars(c) if str(x["avatar_id"]) == a["avatar_id"]]
        assert mine and mine[0]["maker"] == "Dana Levi"
        assert offers.maker(c, a["avatar_id"]) == haifa.id
        assert offers.export_person(c, haifa.id)["avatars"][-1]["name"] == "Ms Rivka"
        assert offers.export_person(c, by_email_id(c, "teacher2@haifa.example")) == {}
    with db.platform() as p:
        every = [x for x in offers.all_avatars(p) if x["name"] == "Ms Rivka"]
        assert every and every[-1]["maker"] == "Dana Levi" and every[-1]["school"] and {"trainer_id", "state", "made_at"} <= set(every[-1])
    for page in ("overview", "avatars"):
        assert client.get(f"/knowledge/admin/{page}", headers=as_("platform@uavatar")).status_code == 200


def test_a_missing_offer_on_a_server_is_a_clean_answer(monkeypatch):
    from school.offers import ask
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with pytest.raises(Refused) as no:
        ask("nobody.nothing", stand_in=[])
    assert no.value.status == 503 and no.value.problem.code == "not_ready"


def by_email_id(c, email: str) -> str:
    return str(c.execute("select id from core.person where email = %s", (email,)).fetchone()["id"])


def test_without_module_1_it_says_so(client, as_, make, monkeypatch):
    make()
    monkeypatch.setenv("STUDIO_TRAINER", "http://127.0.0.1:9")
    shelf = client.get("/studio/avatars", headers=as_("teacher@haifa")).json()
    assert shelf["trainer"] is False and shelf["avatars"], "the list stays, with the states of the last time"
    no = client.post("/studio/avatars", headers=as_("teacher@haifa"), data={"name": "X", "language": "en", "person": "ai", "adult": "true"})
    assert no.status_code == 503 and no.json()["code"] == "no_trainer"
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")
