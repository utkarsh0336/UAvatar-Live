"""The places for live faces (places.py): a card only with the switch and the limits, one queue for all classes, and always an end. With cards that are only words."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import psycopg
import pytest

from school import db
from school.modules.machines import keep, places, watch
from school.offers import ask

ADMIN = {"X-Stand-In": "platform@uavatar"}
ON = {"is_on": True, "provider": "practice", "places": 2, "idle_seconds": 60, "longest_minutes": 60, "hour_price": "10", "per_hour": "20", "per_day": "100", "per_month": "1000"}


class Cards:
    """A provider in the memory of the test."""

    practice, start_s = True, 30

    def __init__(self) -> None:
        self.there: dict[str, places.Card] = {}
        self.started, self.stopped, self.broken, self.deaf = [], [], False, False

    def start(self, place: str, longest_s: int, silent_s: int) -> None:
        self.started.append((place, longest_s, silent_s))
        if self.broken:
            raise OSError("no card")
        self.there[place] = places.Card("starting")

    def stop(self, place: str) -> None:
        self.stopped.append(place)
        if not self.deaf:
            self.there.pop(place, None)

    def running(self) -> dict[str, places.Card]:
        return dict(self.there)

    def ready(self) -> None:
        self.there = {n: places.Card("ready", f"10.0.0.1:{i}") for i, n in enumerate(self.there)}


@pytest.fixture
def cards(monkeypatch, tmp_path):
    made = Cards()
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))  # module 1 of this computer may have had a good trial: then "modal" could be chosen here
    monkeypatch.setitem(places.PROVIDERS, "practice", made)
    monkeypatch.delenv("TRAINER_FACE", raising=False)
    yield made
    with db.pool().connection() as c:
        c.execute("delete from machines.place")
        c.execute("update machines.place_rule set is_on = false, provider = '', places = 1, hour_price = null, per_hour = null, per_day = null, per_month = null")


def switch(client, **other):
    return client.put("/machines/places", headers=ADMIN, json=ON | other)


def lesson(person) -> str:
    with db.school(person) as c:
        row = c.execute("select class_id, subject_id from core.session limit 1").fetchone()
        return str(c.execute("insert into core.session (school_id, class_id, subject_id, state) values (%s, %s, %s, 'running') returning id", (person.school_id, row["class_id"], row["subject_id"])).fetchone()["id"])


def face(person, session: str) -> dict:
    with db.school(person) as c:
        return ask("machines.face", c, session, stand_in=None)


def one(session: str) -> dict:
    with db.pool().connection() as c:
        return c.execute("select * from machines.place where session_id = %s order by asked_at desc limit 1", (session,)).fetchone()


def older(session: str, **by: int) -> None:
    """Puts moments of a place so many seconds back, instead of waiting."""
    with db.pool().connection() as c:
        for column, seconds in by.items():
            c.execute(f"update machines.place set {column} = {column} - make_interval(secs => %s) where session_id = %s and state <> 'ended'", (seconds, session))


def test_nothing_starts_without_the_switch(client, haifa, cards):
    session = lesson(haifa)
    assert face(haifa, session) == {"state": "none", "address": "", "wait": 0}
    places.round_()
    assert cards.started == [] and one(session) is None


@pytest.mark.parametrize("missing", ["hour_price", "per_hour", "per_day", "per_month"])
def test_no_switch_without_every_limit(client, cards, missing):
    said = switch(client, **{missing: None})
    assert said.status_code == 422 and said.json()["code"] == "limits_missing"
    assert switch(client, per_day="5").json()["code"] == "limits_wrong"
    assert switch(client, provider="modal").json()["code"] == "no_provider"
    with pytest.raises(psycopg.errors.CheckViolation), db.pool().connection() as c:
        c.execute("update machines.place_rule set is_on = true, provider = 'practice'")  # nor past the page


def test_only_the_admin_of_uavatar(client):
    for who in ("principal@haifa", "teacher@haifa", "student1@haifa"):
        assert client.get("/machines/places", headers={"X-Stand-In": who}).status_code == 403
        assert client.put("/machines/places", headers={"X-Stand-In": who}, json=ON).status_code == 403
        assert client.post(f"/machines/places/{uuid.uuid4()}/end", headers={"X-Stand-In": who}).status_code == 403
        assert client.get("/machines/updates", headers={"X-Stand-In": who}).status_code == 403
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school_by_id(str(uuid.uuid4())) as c:
        c.execute("select * from machines.place")


def test_from_the_question_to_the_face_and_its_end(client, haifa, bergen, cards):
    assert switch(client).status_code == 200
    session = lesson(haifa)
    assert face(bergen, session)["state"] == "none", "the lesson of another school does not exist"
    assert face(haifa, session)["state"] == "waiting"
    places.round_()
    assert cards.started == [(str(one(session)["id"]), 3600, 60)], "the card knows its own end"
    said = face(haifa, session)
    assert said["state"] == "starting" and 0 < said["wait"] <= 30
    cards.ready()
    places.round_()
    assert face(haifa, session) == {"state": "ready", "address": "10.0.0.1:0", "wait": 0}
    now = client.get("/machines/places", headers=ADMIN).json()
    assert [p["state"] for p in now["open"]] == ["ready"] and now["open"][0]["school"] and "address" not in now["open"][0]
    with db.school(haifa) as c:
        c.execute("update core.session set state = 'ended', ended_at = now() where id = %s", (session,))
    places.round_()
    places.round_()
    assert cards.there == {} and (one(session)["state"], one(session)["why"]) == ("ended", "lesson_over")
    assert face(haifa, session)["state"] == "none"


def test_a_silent_class_loses_its_card_and_may_ask_again(client, haifa, cards):
    switch(client)
    session = lesson(haifa)
    face(haifa, session)
    places.round_()
    cards.ready()
    places.round_()
    older(session, wanted_at=50, ready_at=50)
    places.round_()
    assert one(session)["state"] == "ready", "50 seconds are not yet 60"
    older(session, wanted_at=20, ready_at=20)
    with db.school(haifa) as c:
        ask("machines.wanted", c, session, stand_in=None)
    places.round_()
    assert one(session)["state"] == "ready", "somebody is there"
    older(session, wanted_at=70)
    places.round_()
    places.round_()
    assert cards.there == {} and one(session)["why"] == "nobody_there"
    assert face(haifa, session)["state"] == "waiting", "somebody came back"


def test_no_place_is_free(client, haifa, bergen, cards):
    """Two places, four classes. The third waits; a school without a face comes before the second class of a school that has one."""
    switch(client)
    first, second, third, other = lesson(haifa), lesson(haifa), lesson(haifa), lesson(bergen)
    for s in (first, second):
        face(haifa, s)
        places.round_()
    face(haifa, third)
    face(bergen, other)
    places.round_()
    assert len(cards.there) == 2 and face(haifa, third) == {"state": "waiting", "address": "", "wait": 0, "why": "full"} and face(bergen, other)["state"] == "waiting"
    with db.pool().connection() as c:
        c.execute("update core.session set state = 'ended', ended_at = now() where id = %s", (first,))
    places.round_()
    places.round_()
    places.round_()
    assert one(other)["state"] == "starting" and one(third)["state"] == "waiting"
    older(third, wanted_at=61)
    places.round_()
    assert (one(third)["state"], one(third)["why"]) == ("ended", "gave_up")


def test_the_hour_pays_for_so_many(client, haifa, cards):
    switch(client, places=10, per_hour="25")
    sessions = [lesson(haifa) for _ in range(4)]
    for s in sessions:
        face(haifa, s)
    places.round_()
    assert len(cards.there) == 2, "three cards would cost 30 in an hour, and 25 are allowed"


@pytest.mark.parametrize(("limit", "ago"), [("per_day", 3600 * 5), ("per_month", 0)])
def test_a_limit_ends_every_card_before_it_is_passed(client, haifa, cards, limit, ago):
    switch(client, **({"per_day": "20"} if limit == "per_day" else {"per_day": "20", "per_month": "20"}))
    old, session = lesson(haifa), lesson(haifa)
    with db.pool().connection() as c:  # what was spent before: 111 minutes. The nine that are left are less than a lesson has to have
        c.execute("""insert into machines.place (school_id, session_id, state, hour_price, started_at, ends_by, ended_at, provider)
                     values (%s, %s, 'ended', 10, now() - interval '111 minutes' - make_interval(secs => %s), now(), now() - make_interval(secs => %s), 'practice')""", (haifa.school_id, old, ago, ago))
    face(haifa, session)
    places.round_()
    if datetime.now(UTC).day == 1 and datetime.now(UTC).hour < 2 and limit == "per_month":
        pytest.skip("the month is younger than what this test needs")
    assert cards.started == [], "what is left does not pay for a lesson"
    with db.pool().connection() as c:
        c.execute("update machines.place set started_at = started_at + interval '60 minutes' where session_id = %s", (old,))
    places.round_()
    assert len(cards.there) == 1
    with db.pool().connection() as c:
        spent = places.spent(c)[limit.removeprefix("per_")]
        c.execute("update machines.place set started_at = started_at - make_interval(secs => %s) where session_id = %s", (float((Decimal("19.98") - spent) * 360), session))
    places.round_()
    places.round_()
    assert cards.there == {} and one(session)["why"] == f"limit_{limit.removeprefix('per_')}"
    with db.pool().connection() as c:
        assert places.spent(c)[limit.removeprefix("per_")] <= 20


def test_too_long_by_hand_and_the_switch(client, haifa, cards):
    switch(client)
    long, hand, off = lesson(haifa), lesson(haifa), lesson(haifa)
    face(haifa, long), face(haifa, hand)
    places.round_()
    older(long, ends_by=3601)
    assert client.post(f"/machines/places/{one(hand)['id']}/end", headers=ADMIN).status_code == 200
    places.round_()
    places.round_()
    assert cards.there == {} and one(long)["why"] == "too_long" and one(hand)["why"] == "operator"
    assert face(haifa, long)["state"] == face(haifa, hand)["state"] == "none", "these classes do not get another one"
    face(haifa, off)
    places.round_()
    assert len(cards.there) == 1
    switch(client, is_on=False)
    places.round_()
    places.round_()
    assert cards.there == {} and one(off)["why"] == "switched_off"


def test_a_card_that_does_not_stop_is_told_again_and_still_counts(client, haifa, cards):
    switch(client)
    session = lesson(haifa)
    face(haifa, session)
    places.round_()
    cards.deaf = True
    client.post(f"/machines/places/{one(session)['id']}/end", headers=ADMIN)
    for _ in range(3):
        places.round_()
    assert len(cards.stopped) == 3 and one(session)["state"] == "ending" and face(haifa, session)["state"] == "waiting"
    cards.deaf = False
    places.round_()
    places.round_()
    assert one(session)["state"] == "ended"


def test_a_card_that_dies_comes_again_but_not_for_ever(client, haifa, cards):
    switch(client)
    session = lesson(haifa)
    for n in range(places.TRIES):
        assert face(haifa, session)["state"] == "waiting", n
        places.round_()
        cards.ready()
        places.round_()
        cards.there.clear()
        places.round_()
        assert one(session)["why"] == "died"
    assert face(haifa, session)["state"] == "none"
    again = lesson(haifa)
    cards.broken = True
    face(haifa, again)
    places.round_()
    places.round_()
    assert one(again)["why"] == "start_failed"


def test_after_a_crash_every_card_is_found_or_stopped(client, haifa, cards):
    """The row is saved before the card starts. What runs without a row is nobody's and is stopped."""
    switch(client)
    session = lesson(haifa)
    face(haifa, session)
    places.round_()
    cards.there["a-stranger"] = places.Card("ready", "x")
    cards.ready()
    places.round_()  # a new service, as good as: nothing is remembered between two rounds
    assert one(session)["state"] == "ready" and cards.stopped == ["a-stranger"]


def test_two_copies_of_the_service_do_not_work_at_once(client, haifa, cards):
    switch(client)
    face(haifa, lesson(haifa))
    with db.platform() as other:
        other.execute("select pg_advisory_xact_lock(%s)", (places.LOCK,))
        places.round_()
        assert cards.started == []
    places.round_()
    assert len(cards.started) == 1


def test_the_stand_in(client, haifa, monkeypatch):
    stand_in = places.StandIn()
    monkeypatch.setitem(places.PROVIDERS, "practice", stand_in)
    stand_in.start("a", 60, 60)
    stand_in.start("a", 60, 60)
    monkeypatch.setattr(stand_in, "start_s", 3600, raising=False)
    assert stand_in.running() == {"a": places.Card("starting")}
    assert set(places.StandIn().running()) == {"a"}, "another copy of the service sees it too"
    monkeypatch.setattr(stand_in, "start_s", 0, raising=False)
    assert stand_in.running() == {"a": places.Card("ready", "practice")}
    stand_in.stop("a")
    stand_in.stop("a")
    assert stand_in.running() == {}
    stand_in.start("b", 0, 60)
    assert stand_in.running() == {}, "it ends by itself"
    keep._reset()


def test_a_server_has_no_stand_in(monkeypatch):
    monkeypatch.setattr(places, "practice", lambda: False)
    assert places.there() == {}


def test_old_places_go(haifa):
    with db.pool().connection() as c:
        for days in (399, 401):
            c.execute("insert into machines.place (school_id, session_id, state, started_at, ends_by, ended_at) values (%s, %s, 'ended', %s, now(), %s)",
                      (haifa.school_id, uuid.uuid4(), datetime.now(UTC) - timedelta(days=days), datetime.now(UTC) - timedelta(days=days)))
    with watch.connection() as c:
        places.old(c, watch.KEEP_DAYS)
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from machines.place where ended_at < now() - interval '300 days'").fetchone()["n"] == 1
        c.execute("delete from machines.place")


def test_the_updates_of_a_server(client, monkeypatch, tmp_path):
    monkeypatch.delenv("SCHOOL_UPDATES", raising=False)
    assert client.get("/machines/updates", headers=ADMIN).json() == {"there": False, "updates": []}
    file = tmp_path / "updates.jsonl"
    file.write_text('{"began": "2027-01-02T20:00:00+00:00", "version": "b", "result": "running", "step": "backup"}\n'
                    '{"began": "2027-01-02T20:00:00+00:00", "ended": "2027-01-02T20:04:00+00:00", "before": "a", "version": "b", "result": "went_back", "step": "check"}\n{"began": "2027-01-03', "utf-8")
    monkeypatch.setenv("SCHOOL_UPDATES", str(file))
    said = client.get("/machines/updates", headers=ADMIN).json()
    assert said["there"] and [(u["version"], u["result"], u["step"]) for u in said["updates"]] == [("b", "went_back", "check")]


def test_a_wrong_id_changes_nothing(haifa):
    with db.school(haifa) as c:
        ask("machines.wanted", c, "not an id", stand_in=None)
        c.execute("select 1")  # the transaction of the caller still works
