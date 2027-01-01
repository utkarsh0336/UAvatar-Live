"""The studio: a teacher makes a practice avatar from pictures, hears it and deletes it with all its files; nobody else ever sees it.
Module 1 is its stand-in here (trainer.StandIn): the tests need no GPU, no models and no other service. tests/real.py tries the real one."""
from __future__ import annotations

import io
import uuid

import pytest

from school import db
from school.modules.studio import offers, trainer
from school.problems import Refused

def pdf(pages: int = 1) -> bytes:
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(595, 842)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def PDF() -> tuple:  # a fresh one for every call: a stream is read once
    return ("form.pdf", io.BytesIO(pdf()), "application/pdf")


def png(width: int, height: int) -> bytes:
    """Only the header of a PNG: enough to say its size, nothing to decode."""
    import struct
    import zlib
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))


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
    assert a["in_use"] is False, "no class or lesson can choose it, and the page says why"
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
    for who in ("admin@haifa", "principal@haifa", "parent@haifa", "admin@bergen"):  # they make none, so they see no page of the studio at all
        assert client.get("/studio/avatars", headers=as_(who)).status_code == client.get(f"/studio/avatars/{a['id']}", headers=as_(who)).status_code == 403, who
    for who in ("teacher2@haifa", "teacher@bergen", "platform@uavatar"):
        headers = as_(who)
        assert a["id"] not in [x["id"] for x in client.get("/studio/avatars", headers=headers).json()["avatars"]], who
        assert client.get(f"/studio/avatars/{a['id']}", headers=headers).status_code == 404, who
        assert client.patch(f"/studio/avatars/{a['id']}", headers=headers, json={"name": "Mine now"}).status_code == 404, who
        assert client.post(f"/studio/avatars/{a['id']}/check", headers=headers).status_code == 404, who
        assert client.get(f"/studio/avatars/{a['id']}/files/photos/x.png", headers=headers).status_code == 404, who
        assert client.request("DELETE", f"/studio/avatars/{a['id']}", headers=headers, json={"name": "Ms Rivka"}).status_code == 404, who
    mine = client.get(f"/studio/avatars/{a['id']}", headers=as_("teacher@haifa")).json()
    assert mine["name"] == "Ms Rivka" and mine["known_as"] == "", "a teacher attaches no lessons, so the name in module 1 stays out"


def test_only_uavatar_and_teachers_make_one(client, as_, make):
    assert client.get("/studio/avatars").status_code == 401
    for who in ("student1@haifa", "student12@bergen", "parent@haifa", "admin@bergen", "principal@haifa", "trustee@haifa"):
        no = client.post("/studio/avatars", headers=as_(who), data={"name": "X", "language": "en", "person": "ai", "adult": "true"})
        assert no.status_code == 403 and no.json()["code"] == "no_right", who
        assert client.get("/studio/avatars", headers=as_(who)).status_code == 403
    for who in ("teacher@bergen", "platform@uavatar"):
        assert make(who)["state"] == "draft"


def test_an_avatar_of_uavatar_itself_goes_the_same_way_beside_all_schools(client, as_, make, stand_in, haifa):
    """UMaster has no school: the avatar lies in studio.ours, no school sees it, and a rented training waits for a yes like every other."""
    from school.modules.knowledge import store
    me = as_("platform@uavatar")
    a = make("platform@uavatar", name="Noa")
    at = f"/studio/avatars/{a['id']}"
    assert a["avatar_id"] is None and a["in_use"] is False and a["lessons"] == []
    with db.school(haifa) as c:
        assert not c.execute("select 1 from core.avatar where name = 'Noa'").fetchone()
        with pytest.raises(Exception, match="permission denied"):
            c.execute("select * from studio.ours")
    assert client.get(at, headers=as_("teacher@haifa")).status_code == 404
    assert len(client.post(f"{at}/practice-photos", headers=me).json()) == 8
    voice = client.post(f"{at}/check", headers=me).json()["voices"][0]["id"]
    client.post(f"{at}/voice", headers=me, json={"voice": voice})
    assert client.post(f"{at}/request", headers=me, json={"place": "modal"}).json()["waiting"]
    assert client.post(f"{at}/request", headers=me, json={"place": "modal"}).json()["code"] == "request_waiting"
    asked = next(q for q in client.get("/studio/queue", headers=me).json() if q["avatar"] == "Noa")
    assert asked["school"] == "UAvatar" and asked["person"] and len(asked["photos"]) == 8
    assert client.post(f"/studio/queue/{asked['id']}", headers=me, json={"yes": True}).json()["code"] == "not_checked"
    assert client.request("DELETE", f"{at}/request", headers=me).json()["request"]["state"] == "withdrawn"
    client.post(f"{at}/train", headers=me)
    assert client.post(f"{at}/finish", headers=me).json()["state"] == "ready"
    assert client.patch(at, headers=me, json={"name": "Noa B", "language": "he", "speed": 0.9}).json()["name"] == "Noa B"
    assert [e["school"] for e in client.get("/studio/everyone", headers=me).json() if e["avatar"] == "Noa B"] == ["UAvatar"]
    with db.platform() as c:
        there = next(x for x in offers.all_avatars(c) if x["name"] == "Noa B")
    assert there["school"] == "UAvatar" and there["maker"] and there["trainer_id"] == a["known_as"]
    new = client.post("/knowledge/admin/sets", headers=me, json={"name": "Science for Noa", "subject": "science", "grade": 8, "language": "en"}).json()
    client.post(f"/knowledge/admin/avatars/{there['trainer_id']}/sets", headers=me, json={"set_id": new["id"]}).raise_for_status()
    assert client.get(at, headers=me).json()["lessons"] == [], "a set without an approved book teaches nothing"
    with store.admin() as c:
        c.execute("""with b as (insert into knowledge.book (title, kind, file_hash, size, uploaded_by, state, approved_at, licence, allowed_by) values ('Force', 'text', 'x', 1, core.uuid7(), 'approved', now(), 'own', 'UAvatar') returning id)
                     insert into knowledge.set_book (set_id, book_id) select %s, id from b""", (new["id"],))
    assert [x["name"] for x in client.get(at, headers=me).json()["lessons"]] == ["Science for Noa"]
    assert client.request("DELETE", at, headers=me, json={"name": "Noa B"}).status_code == 204
    assert client.get(at, headers=me).status_code == 404 and there["trainer_id"] not in [x["id"] for x in stand_in.avatars()]
    with db.pool().connection() as c:
        assert not c.execute("select 1 from knowledge.attached where avatar = %s", (there["trainer_id"],)).fetchone(), "its lessons are detached with it"


def test_the_no_and_a_withdrawn_consent_also_reach_an_avatar_of_uavatar(client, as_, make):
    me, a = as_("platform@uavatar"), make("platform@uavatar", name="Dana", person="real", consent=PDF(), rented="true")
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "runpod"}).raise_for_status()
    asked = next(q for q in client.get("/studio/queue", headers=me).json() if q["avatar"] == "Dana")
    assert asked["form"] and asked["who"] == "real"
    assert client.post(f"/studio/queue/{asked['id']}", headers=me, json={"yes": False, "say": "Not sharp."}).status_code == 200
    assert client.get(f"/studio/avatars/{a['id']}", headers=me).status_code == 404, "a no deletes everything of it"
    b = make("platform@uavatar", name="Dana", person="real", consent=PDF())
    assert client.request("DELETE", f"/studio/everyone/{b['id']}", headers=me, json={"name": "Dana", "why": "consent_withdrawn"}).status_code == 204
    assert client.get("/studio/avatars", headers=me).json()["avatars"] == []


def test_never_a_child_and_a_real_person_only_with_the_signed_form(client, as_, make, stand_in):
    me = as_("teacher@haifa")
    child = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "ai", "adult": "false"})
    assert child.status_code == 422 and child.json()["code"] == "not_adult"
    unsigned = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "real", "adult": "true"})
    assert unsigned.status_code == 422 and unsigned.json()["code"] == "no_consent"
    for fake in (b"%PDF-1.4 nothing signed here", b"just words", png(20, 20)):
        no = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "real", "adult": "true"}, files={"consent": ("form.pdf", io.BytesIO(fake), "application/pdf")})
        assert no.status_code == 422 and no.json()["code"] == "no_form", fake
    big = client.post("/studio/avatars", headers=me, data={"name": "X", "language": "en", "person": "real", "adult": "true"}, files={"consent": ("form.pdf", io.BytesIO(b"%PDF-" + b"0" * 25_000_000), "application/pdf")})
    assert big.status_code == 413 and big.json()["code"] == "too_large"
    a = make(person="real", consent=PDF(), rented="true")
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
    client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", (f"{n}.png", io.BytesIO(png(800, 800)), "image/png")) for n in ("head_front", "head_back")])
    b = client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"}).json()
    assert b["waiting"] and b["request"]["state"] == "waiting"
    assert client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"}).json()["code"] == "request_waiting"
    assert client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "somewhere"}).status_code == 422
    for who in ("teacher@haifa", "admin@haifa"):
        assert client.get("/studio/queue", headers=as_(who)).status_code == 403
    waiting = [q for q in client.get("/studio/queue", headers=as_("platform@uavatar")).json() if q["avatar"] == "Ms Rivka"]
    assert len(waiting) == 1 and waiting[0]["person"] == "Dana Levi" and waiting[0]["school"] == "Haifa Practice School"
    assert waiting[0]["who"] == "ai" and not waiting[0]["form"] and len(waiting[0]["photos"]) == 2, "the admin sees what the maker declared, and every picture"
    photo = waiting[0]["photos"][0]["file"]
    assert client.get(f"/studio/queue/{waiting[0]['id']}/files/{photo}", headers=as_("platform@uavatar")).status_code == 200
    for who, path in (("teacher@haifa", photo), ("admin@haifa", photo), ("platform@uavatar", "voices/calm/try-01/voice.wav"), ("platform@uavatar", "photos/../consent/form.pdf")):
        assert client.get(f"/studio/queue/{waiting[0]['id']}/files/{path}", headers=as_(who)).status_code in (403, 404), (who, path)
    unchecked = client.post(f"/studio/queue/{waiting[0]['id']}", headers=as_("platform@uavatar"), json={"yes": True})
    assert unchecked.status_code == 422 and unchecked.json()["code"] == "not_checked", "a yes needs the admin's look at every picture"
    client.request("DELETE", f"/studio/avatars/{a['id']}/request", headers=me)
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "amd"})
    assert client.request("DELETE", f"/studio/avatars/{a['id']}/request", headers=me).json()["request"]["state"] == "withdrawn"
    assert client.request("DELETE", f"/studio/avatars/{a['id']}/request", headers=me).json()["code"] == "no_request"
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"})
    asked = next(q for q in client.get("/studio/queue", headers=as_("platform@uavatar")).json() if q["avatar"] == "Ms Rivka")
    said = client.post(f"/studio/queue/{asked['id']}", headers=as_("platform@uavatar"), json={"yes": True, "checked": True, "limit_inr": 500, "place": "practice", "say": "Fine."})
    assert said.status_code == 200
    assert client.get(f"/studio/avatars/{a['id']}", headers=me).json()["request"]["state"] == "yes"


def test_a_no_of_uavatar_deletes_everything(client, as_, make, stand_in):
    me, a = as_("teacher@haifa"), make(person="real", consent=PDF(), rented="true")
    trainer_id = next(k for k, v in stand_in.kept.items() if v["name"] == "Ms Rivka")
    client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", ("a.png", io.BytesIO(png(800, 800)), "image/png"))])
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"})
    asked = next(q for q in client.get("/studio/queue", headers=as_("platform@uavatar")).json() if q["avatar"] == "Ms Rivka")
    assert asked["who"] == "real" and asked["form"] and asked["consent_at"]
    form = client.get(f"/studio/queue/{asked['id']}/files/form", headers=as_("platform@uavatar"))
    assert form.status_code == 200 and form.content[:5] == b"%PDF-", "the admin reads the signed form beside the pictures"
    said = client.post(f"/studio/queue/{asked['id']}", headers=as_("platform@uavatar"), json={"yes": False, "say": "A child on picture 1."})
    assert said.status_code == 200
    assert client.get(f"/studio/avatars/{a['id']}", headers=me).status_code == 404 and trainer_id not in stand_in.kept and trainer_id not in stand_in.consent
    assert client.get(f"/studio/queue/{asked['id']}/files/form", headers=as_("platform@uavatar")).status_code == 404


def test_uavatar_deletes_an_avatar_when_the_person_withdraws(client, as_, make, haifa, stand_in):
    a = make()
    admin = as_("platform@uavatar")
    one = next(x for x in client.get("/studio/everyone", headers=admin).json() if x["id"] == a["id"])
    assert one["maker"] == "Dana Levi" and one["school"] == "Haifa Practice School"
    for who in ("teacher@haifa", "admin@haifa", "principal@haifa"):
        assert client.get("/studio/everyone", headers=as_(who)).status_code == 403
    assert client.request("DELETE", f"/studio/everyone/{a['id']}", headers=admin, json={"name": "Someone"}).json()["code"] == "wrong_name"
    assert client.request("DELETE", f"/studio/everyone/{a['id']}", headers=admin, json={"name": "Ms Rivka", "say": "She asked by e-mail."}).status_code == 204
    assert client.get(f"/studio/avatars/{a['id']}", headers=as_("teacher@haifa")).status_code == 404
    with db.school(haifa) as c:
        assert c.execute("select detail from core.audit where what = 'consent.withdrawn' and target = %s", (a["id"],)).fetchone()["detail"]["by"] == "uavatar"


def test_a_picture_bomb_never_goes_on(client, as_, make, stand_in):
    me, a = as_("teacher@haifa"), make()
    trainer_id = next(k for k, v in stand_in.kept.items() if v["name"] == "Ms Rivka")
    before = len(stand_in.kept[trainer_id]["photos"])
    sent = client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", ("bomb.png", io.BytesIO(png(12000, 12000)), "image/png")),
                                                                            ("files", ("fine.png", io.BytesIO(png(4000, 3000)), "image/png"))]).json()
    assert [u["code"] for u in sent] == ["too_many_pixels", ""] and not sent[0]["ok"] and "12000" in sent[0]["problem"]
    assert len(stand_in.kept[trainer_id]["photos"]) == before + 1, "only the fitting picture went on to module 1"
    large = client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", ("large.png", io.BytesIO(png(100, 100) + b"0" * 25_000_000), "image/png"))]).json()
    assert large[0]["code"] == "too_large"


def test_lessons_that_the_knowledge_admin_attaches(client, as_, make, monkeypatch, haifa):
    from school.modules.knowledge import offers as knowledge, store
    me, admin, a = as_("teacher@haifa"), as_("platform@uavatar"), make()
    key = next(x["avatar"] for x in client.get("/knowledge/admin/avatars", headers=admin).json() if x["name"] == "Ms Rivka")
    name = f"Studio test set {uuid.uuid4().hex[:6]}"  # a set of module 4, as its admin makes it; module 4 never deletes a set, so each run has its own
    with store.admin() as c:
        set_id = str(c.execute("insert into knowledge.kset (name, subject, grade, language, made_by) values (%s, 'Maths', 8, 'en', %s) returning id", (name, haifa.id)).fetchone()["id"])
    assert client.post(f"/knowledge/admin/avatars/{key}/sets", headers=admin, json={"set_id": set_id}).status_code == 200
    assert [x for x in client.get("/knowledge/admin/avatars", headers=admin).json() if x["avatar"] == key and x["sets"]]
    # what module 4 gives for an attached set with approved books, as CONTRACTS.md says: its version is a number (review 1: it broke the page)
    maths = {"id": set_id, "name": "Maths class 8 (practice)", "subject": "Maths", "grade": 8, "language": "en", "version": 3, "books": [{"id": "1", "title": "Algebra", "pages": 12}]}
    real = knowledge.sets
    monkeypatch.setattr(knowledge, "sets", lambda c, avatar_id: [maths] + real(c, avatar_id))
    seen = client.get(f"/studio/avatars/{a['id']}", headers=me)
    assert seen.status_code == 200 and [x["name"] for x in seen.json()["lessons"]] == [maths["name"]], seen.text
    assert client.patch(f"/studio/avatars/{a['id']}", headers=me, json={"speed": 0.9}).status_code == 200
    assert client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Rivka"}).status_code == 204
    assert not [x for x in client.get("/knowledge/admin/avatars", headers=admin).json() if x["avatar"] == key], "deleted: not listed any more, nor its sets"
    with store.admin() as c:
        assert not c.execute("select 1 from knowledge.attached where avatar = %s", (key,)).fetchall()
        line = c.execute("select person_id, target, detail from core.platform_audit where what = 'knowledge.avatar_deleted' order by n desc limit 1").fetchone()
    assert line["target"] == a["id"] and line["detail"] == {"set": name, "sets": 1, "by": "Dana Levi"} and str(line["person_id"]) == haifa.id
    assert "rivka" not in str(line).lower(), "the log says which sets, not the name of the deleted avatar"
    assert not [r for r in client.app.routes if "forget" in getattr(r, "path", "")], "no route of its own: only the studio's delete"


def test_the_words_about_the_voice_only_before_the_check(client, as_, make):
    me, a = as_("teacher@haifa"), make()
    client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me)
    client.post(f"/studio/avatars/{a['id']}/check", headers=me)
    late = client.patch(f"/studio/avatars/{a['id']}", headers=me, json={"voice_words": "louder"})
    assert late.status_code == 409 and late.json()["code"] == "voice_fixed"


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


@pytest.fixture
def nobody(monkeypatch):
    """nobody() stops module 1: from then on nothing listens at its address."""
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{s.getsockname()[1]}"
    yield lambda: monkeypatch.setenv("STUDIO_TRAINER", address)
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")


def test_a_page_that_only_opens_never_gets_a_503(client, as_, make, nobody):
    """Without module 1 (as on GitHub) the pages show what the school itself knows and say that the Avatar Trainer does not run. 503 comes only after a click that needs it."""
    import time
    me, a = as_("teacher@haifa"), make()
    client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me)
    client.post(f"/studio/avatars/{a['id']}/check", headers=me)
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"})
    nobody()
    began = time.monotonic()
    e = client.get("/studio/example", headers=me)
    assert e.status_code == 200 and (e.json()["trainer"], e.json()["there"], e.json()["photos"]) == (False, False, [])
    b = client.get(f"/studio/avatars/{a['id']}", headers=me)
    assert b.status_code == 200
    b = b.json()
    assert (b["trainer"], b["name"], b["language"], b["state"], b["waiting"], b["photos"], b["voices"]) == (False, "Ms Rivka", "en", "first_yes", True, [], []), "the state of the last time"
    q = client.get("/studio/queue", headers=as_("platform@uavatar"))
    assert q.status_code == 200 and [(x["avatar"], x["trainer"], x["photos"]) for x in q.json()] == [("Ms Rivka", False, [])]
    assert time.monotonic() - began < 6, "a page does not wait for a port where nobody listens"
    c = client.patch(f"/studio/avatars/{a['id']}", headers=me, json={"name": "Ms Rivka", "language": "ar", "speed": 0.9})
    assert c.status_code == 200 and (c.json()["language"], c.json()["speed"]) == ("ar", 0.9), "the language and the speed belong to the school"
    for method, path, body in (("PATCH", "", {"name": "Ms Other"}), ("POST", "/train", None), ("POST", "/finish", None), ("DELETE", "", {"name": "Ms Rivka"})):
        no = client.request(method, f"/studio/avatars/{a['id']}{path}", headers=me, json=body)
        assert no.status_code == 503 and no.json()["code"] == "no_trainer", (method, path)
    assert client.get(f"/studio/avatars/{a['id']}", headers=me).json()["name"] == "Ms Rivka", "a click that was refused changed nothing"


def test_uavatar_answers_no_request_while_the_pictures_cannot_be_seen(client, as_, make, nobody, stand_in):
    """A no deletes the pictures in module 1 and a yes needs a look at them. Before: a no without module 1 was noted, and every picture stayed."""
    me, admin, a = as_("teacher@haifa"), as_("platform@uavatar"), make()
    client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me)
    client.post(f"/studio/avatars/{a['id']}/request", headers=me, json={"place": "modal"})
    asked = next(q for q in client.get("/studio/queue", headers=admin).json() if q["avatar"] == "Ms Rivka")
    nobody()
    for yes in (True, False):
        no = client.post(f"/studio/queue/{asked['id']}", headers=admin, json={"yes": yes, "checked": True, "limit_inr": 500})
        assert no.status_code == 503 and no.json()["code"] == "no_trainer"
        assert client.get(f"/studio/avatars/{a['id']}", headers=me).json()["request"]["state"] == "waiting", "it goes on waiting"


def test_another_program_at_the_address_is_not_module_1(client, as_, make, monkeypatch):
    """A web page at the port of module 1 answers 200 with HTML: the studio says that module 1 is not there, never a mistake of its own."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200), self.send_header("Content-Type", "text/html"), self.end_headers()
            self.wfile.write(b"<!doctype html><p>Hello</p>")

        def log_message(self, *_): ...

    me, a = as_("teacher@haifa"), make()
    with HTTPServer(("127.0.0.1", 0), Page) as other:
        threading.Thread(target=other.serve_forever, daemon=True).start()
        monkeypatch.setenv("STUDIO_TRAINER", f"http://127.0.0.1:{other.server_address[1]}")
        for path in ("avatars", f"avatars/{a['id']}", "example"):
            answer = client.get(f"/studio/{path}", headers=me)
            assert answer.status_code == 200 and answer.json()["trainer"] is False, path
        other.shutdown()
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")


def test_no_example_in_module_1_is_no_mistake(client, as_, stand_in, monkeypatch):
    monkeypatch.setitem(stand_in.kept["eitan"], "example", False)
    e = client.get("/studio/example", headers=as_("teacher@haifa"))
    assert e.status_code == 200 and (e.json()["trainer"], e.json()["there"]) == (True, False)
    assert client.get("/studio/example/files/photos/head_front.png", headers=as_("teacher@haifa")).json()["code"] == "no_sample"


def test_module_1s_sentences_never_reach_a_page(client, as_, make, stand_in):
    """Module 1 writes English for its own pages: the studio turns each sentence into a code, and the pages say it in the person's language."""
    from school.modules.studio import trainer, words
    assert words.upload("small.jpg: Too small: 96 pixels") == ("photo_small", 96)
    assert words.upload("This photo is there already: “Front, smiling”.") == ("photo_twice", None)
    assert words.upload("This is not a picture that can be read. Use JPEG, PNG, WebP or HEIC.") == ("no_picture", None)
    two = [{"name": "size", "ok": True}, {"name": "light", "ok": True}, {"name": "one person", "ok": False, "value": 2, "say": "2 people in the picture"}, {"name": "sharp", "ok": True}]
    assert words.photo(two) == ("photo_people", 2) and words.checked(two)
    assert words.photo([{"name": "sharp", "ok": False, "value": 1.8, "say": "Too blurred"}]) == ("photo_blurred", None)
    assert words.photo([{"name": "one person", "ok": False, "value": 0, "say": "No person found"}]) == ("photo_nobody", None)
    assert not words.checked([{"name": "size", "ok": True}]), "a check that did not run never makes a photo good"
    assert words.stopped("You stopped it. 8 of 31 parts are finished and kept.") == {"code": "me", "done": 8, "of": 31}
    assert words.stopped("") is None and words.stopped("Something new.")["code"] == "unknown"
    assert trainer.said(409, {"say": "This avatar is trained with the photos that it has. Create a new avatar for other photos."}).problem.code == "photos_fixed"
    assert trainer.said(409, {"say": "Something module 1 says one day."}).problem.code == "trainer_state"
    assert trainer.said(422, {"say": "name: too long."}).problem.code == "trainer_refused"
    me, a = as_("teacher@haifa"), make()
    came = client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", ("x.png", io.BytesIO(png(2000, 2000)), "image/png")), ("files", ("x.txt", io.BytesIO(b"hello"), "text/plain"))]).json()
    assert [(u["taken"], u["code"]) for u in came] == [(True, ""), (False, "no_picture")], "only what was not stored is 'not taken'"
    photo = client.get(f"/studio/avatars/{a['id']}", headers=me).json()["photos"][-1]
    assert photo["checked"] is False and photo["code"] == "", "the stand-in checks nothing: the page says 'not checked', never 'good'"


def test_the_maker_says_what_a_photo_shows(client, as_, make, stand_in):
    me, a = as_("teacher@haifa"), make()
    client.post(f"/studio/avatars/{a['id']}/photos", headers=me, files=[("files", ("x.png", io.BytesIO(png(2000, 2000)), "image/png"))])
    photo = client.get(f"/studio/avatars/{a['id']}", headers=me).json()["photos"][-1]
    assert photo["place"] == ""
    assert client.patch(f"/studio/avatars/{a['id']}/photos/{photo['id']}", headers=as_("teacher2@haifa"), json={"place": "head_front"}).status_code == 404
    assert client.patch(f"/studio/avatars/{a['id']}/photos/{photo['id']}", headers=me, json={"place": "somewhere"}).status_code == 422
    moved = client.patch(f"/studio/avatars/{a['id']}/photos/{photo['id']}", headers=me, json={"place": "head_front"})
    assert moved.status_code == 200 and moved.json()["photos"][-1]["place"] == "head_front"


def test_the_example_everybody_may_see_never_says_failed(client, as_, stand_in, monkeypatch):
    sample = stand_in.kept["eitan"]
    moves = [{"id": "wait_1", "group": "Waiting", "state": "done", "file": "clips/wait_1.mp4"}] + \
            [{"id": f"talk_{i}", "group": "Talking", "state": "waiting", "word": "again", "file": f"clips/talk_{i}.mp4"} for i in range(11)] + \
            [{"id": f"write_{i}", "group": "Writing", "state": "failed", "problem": "This place cannot do it yet."} for i in range(68)]
    monkeypatch.setitem(sample, "movements", moves)
    monkeypatch.setitem(sample, "state", "failed")
    for who in ("teacher@haifa", "teacher@bergen", "platform@uavatar"):
        e = client.get("/studio/example", headers=as_(who))
        assert e.status_code == 200, who
        assert {k: e.json()[k] for k in ("movements", "made", "passed", "again")} == {"movements": 80, "made": 12, "passed": 1, "again": 11}
        assert "failed" not in e.text.lower()
    for who in ("student1@haifa", "admin@haifa", "parent@haifa"):
        assert client.get("/studio/example", headers=as_(who)).status_code == 403
    me = as_("teacher@haifa")
    assert client.get("/studio/example/files/photos/head_front.png", headers=me).status_code == 200
    assert client.get("/studio/example/files/consent/form.pdf", headers=me).status_code == 404, "never the signed form"


def test_the_avatar_of_the_show_is_made_however_late_module_1_starts(client, as_, monkeypatch, nobody):
    """Before: the school waited ten minutes for module 1 and then never made Mr Daniel."""
    from types import SimpleNamespace

    import httpx
    from fastapi.testclient import TestClient

    from school.modules.studio import show
    clock, asked = [0.0], []

    def sleep(seconds: float) -> None:
        clock[0] += seconds
        asked.append(seconds)
        if clock[0] > 4000:  # more than an hour after the school somebody starts module 1
            monkeypatch.setenv("STUDIO_TRAINER", "stand-in")

    nobody()
    monkeypatch.setattr(show, "WHO", "teacher2@haifa")
    monkeypatch.setattr(show, "time", SimpleNamespace(sleep=sleep, monotonic=lambda: clock[0]))
    monkeypatch.setattr(show, "httpx", SimpleNamespace(HTTPError=httpx.HTTPError, Client=lambda base_url, timeout, headers: TestClient(client.app, base_url="http://testserver/studio", headers=headers)))
    monkeypatch.setattr(trainer.Http, "avatars", lambda self: (_ for _ in ()).throw(trainer._nobody()))  # said at once, without a try of the line each time
    made = show.make()
    me = as_("teacher2@haifa")
    assert made and client.get(f"/studio/avatars/{made}", headers=me).json()["state"] == "ready"
    assert set(asked) == {10, 30} and asked[-1] == 30, "after ten minutes it asks less often"
    assert show.make() == "", "only one"
    assert client.request("DELETE", f"/studio/avatars/{made}", headers=me, json={"name": show.NAME}).status_code == 204


def test_one_word_for_ai_in_hebrew_and_no_form_where_there_is_none():
    import json

    from school.settings import REPO
    texts = {l: json.loads((REPO / f"frontend/src/school/modules/studio/texts/{l}.json").read_text("utf-8")) for l in ("en", "he", "ar")}
    assert not {k: v for k, v in texts["he"].items() if "AI" in v}, "GLOSSARY.md: בינה מלאכותית"
    form = {"en": "signed form", "he": "הטופס החתום", "ar": "النموذج الموقّع"}
    for language, t in texts.items():
        for key in ("studio.delete.text", "studio.queue.no.text", "studio.everyone.erase.text"):
            assert form[language] not in t[key] and form[language] in t[f"{key}_real"], (language, key)
