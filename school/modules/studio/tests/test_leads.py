"""Films of a real adult that lead the large movements: only UAvatar's admin, only with the signed form, and off until somebody switches it on. Module 1 is its stand-in."""
from __future__ import annotations

import pytest

from school import db
from school.modules.studio.tests.test_runs import ADMIN
from school.modules.studio.tests.test_studio import PDF, stand_in  # noqa: F401

FILM = b"\x00\x00\x00\x18ftypmp42" + b"0" * 200


def files(film: bytes = FILM, form: tuple | None = None) -> list:
    return [("files", ("me.mp4", film, "video/mp4")), ("files", form or PDF())]


@pytest.fixture
def led(stand_in):  # noqa: F811
    yield stand_in
    stand_in.led.clear()
    stand_in.no_model = ""


def test_a_film_comes_with_its_form_leads_after_the_switch_and_goes(client, as_, led):
    me = as_(ADMIN)
    all_ = client.get("/studio/leads", headers=me).json()
    assert len(all_["films"]) == 9 and all_["model"] and not any(f["there"] or f["on"] for f in all_["films"])
    form = {"movement": "to_board", "adult": "true"}
    for data, sent, code in ((form | {"adult": "false"}, files(), "not_adult"), (form, files(form=("form.pdf", b"just words", "application/pdf")), "no_form"), (form, files(b"no film at all"), "film_unread")):
        no = client.post("/studio/leads", headers=me, data=data, files=sent)
        assert (no.status_code, no.json()["code"]) == (422, code)
    assert client.post("/studio/leads", headers=me, data=form, files=files()[:1]).status_code == 422, "a film without a form"
    assert client.post("/studio/leads", headers=me, data=form | {"movement": "wait"}, files=files()).status_code == 422
    assert not led.led
    assert client.patch("/studio/leads/to_board", headers=me, json={"on": True}).json()["code"] == "no_film"

    made = client.post("/studio/leads", headers=me, data=form, files=files())
    assert made.status_code == 201, made.text
    assert (made.json()["there"], made.json()["on"]) == (True, False), "it leads only after somebody switched it on"
    led.no_model = "The video model that follows a film is not at the rented place yet."
    assert client.patch("/studio/leads/to_board", headers=me, json={"on": True}).json()["code"] == "film_model"
    assert not client.get("/studio/leads", headers=me).json()["model"]
    led.no_model = ""
    assert client.patch("/studio/leads/to_board", headers=me, json={"on": True}).json()["on"]
    assert client.delete("/studio/leads/to_board", headers=me).status_code == 204
    assert not any(f["there"] for f in client.get("/studio/leads", headers=me).json()["films"])
    with db.platform() as c:
        said = [r["what"] for r in c.execute("select what from core.platform_audit where target = 'to_board' order by n").fetchall()]
    assert said == ["lead.added", "lead.used", "lead.deleted"]


@pytest.mark.parametrize("who", ["teacher@haifa", "admin@haifa", "principal@haifa", "student1@haifa"])
def test_nobody_of_a_school_sees_or_changes_them(client, as_, led, who):
    me = as_(who)
    calls = (client.get("/studio/leads", headers=me), client.post("/studio/leads", headers=me, data={"movement": "up", "adult": "true"}, files=files()),
             client.patch("/studio/leads/up", headers=me, json={"on": True}), client.delete("/studio/leads/up", headers=me))
    assert {c.status_code for c in calls} == {403}
    assert not led.led
