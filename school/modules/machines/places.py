"""Places on graphics cards for the live faces of the classes (module 15, task 15.2): a queue, a limit, and the end of every card.

    machines.face(c, session_id)       a class asks for its place, and asks again every few seconds while it has none (offers.py)
    machines.wanted(c, session_id)     somebody is there: the class says so at least every 30 seconds while its face is on
    PUT /machines/places               the switch of the operator, the number of places and his limits for an hour, a day and a month

A card never starts by itself. It needs the switch, a price for an hour and all three limits; the database refuses the switch without them. It starts only
when a class asked, a place is free, the hour pays for one more card beside those that run, and the day and the month pay for a lesson.

A card always ends, and whoever comes first ends it: the class is over; nobody said "somebody is there" for `idle_seconds` (silence counts as an empty class); the lesson
was longer than `longest_minutes`; a limit is reached, then all of them end; the operator ends one or switches off. The last end lies on the card itself: start() hands over
the longest time and the time of silence, so a card ends too when this service is gone and nobody is left to stop it.

One thread in one copy of the service does the work (the lock LOCK in the database); every copy answers the questions of the classes. The row is written before the card is
started and carries its name, so that a service that died in between finds its card again; a card without a row is stopped.

A provider is four words (Provider). Here is the stand-in: no card, no money, no network. The real one is cards_modal.py: nobody can choose it before the owner's trial of a live
class with one card has passed (trainer/gpu/class_try.py).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg import sql

from school import db
from school.settings import practice

from . import keep

log = logging.getLogger("school.machines")
LOCK = 4715  # advisory lock in the database: one copy of the service looks after the cards
EVERY, QUIET = 5.0, 30.0  # seconds between two rounds: while a place is asked for or a card runs, and else
GAVE_UP = 60  # seconds without a question before a waiting class does not wait any more
START_MOST = timedelta(minutes=12)  # a card that is not ready by then is ended
LATE = timedelta(seconds=60)  # so long the list of a provider may not show a card that was just started
LESSON = timedelta(minutes=10)  # the day and the month must still pay for at least so much before a card starts
TRIES = 3  # cards for one lesson that died or did not start
AGAIN = ("died", "start_failed", "nobody_there", "gave_up", "limit_hour", "limit_day", "limit_month", "switched_off")  # after these a class may ask again
NONE = {"state": "none", "address": "", "wait": 0}


@dataclass(frozen=True)
class Card:
    state: str  # "starting" or "ready"
    address: str = ""


class Provider(Protocol):
    """Where cards come from. Each word may be said twice and then changes nothing; an error of the network is an exception."""

    practice: bool
    start_s: int  # how long a card usually needs until the face is ready

    def start(self, place: str, longest_s: int, silent_s: int) -> None:
        """One card with the name `place`. It must end by itself after `longest_s`, and when nobody used it for `silent_s`, also when nobody can reach it any more."""

    def stop(self, place: str) -> None: ...

    def running(self) -> dict[str, Card]:
        """Every card that is paid for now, by its name: also those that nobody here remembers."""


class StandIn:
    """No card at all: a file that says since when one would run. After a few seconds it is "ready" with the address "practice", the drawn face of the classroom that says what it is."""

    practice, start_s = True, 8
    FILE = "places_stand_in.json"

    def _cards(self) -> dict[str, dict]:
        now = time.time()
        return {n: c for n, c in keep.read(self.FILE).items() if now < c["ends"]}

    def start(self, place: str, longest_s: int, silent_s: int) -> None:
        cards, now = self._cards(), time.time()
        cards.setdefault(place, {"began": now, "ends": now + longest_s})
        keep.write(self.FILE, cards)

    def stop(self, place: str) -> None:
        keep.write(self.FILE, {n: c for n, c in self._cards().items() if n != place})

    def running(self) -> dict[str, Card]:
        return {n: Card("ready", "practice") if time.time() - c["began"] >= self.start_s else Card("starting") for n, c in self._cards().items()}


PROVIDERS: dict[str, Provider] = {"practice": StandIn()}  # "modal" is added at the end of this file


def there() -> dict[str, Provider]:
    """A server has no stand-in: there a class either gets a real face or none. A real one that could not start a card (`can`) is not there either."""
    return {n: p for n, p in PROVIDERS.items() if (practice() or not p.practice) and getattr(p, "can", lambda: True)()}


# ---- what the classes ask

def face(school: object, session: UUID) -> dict:
    """For machines.face: the place of this class, or its place in the queue. The caller has found the session in this school already."""
    from .watch import connection
    with connection() as m:
        rule = of(m)
        provider = there().get(rule["provider"]) if rule["is_on"] else None
        if provider is None:
            return dict(NONE)
        row = m.execute("select * from machines.place where session_id = %s order by asked_at desc, id desc limit 1 for update", (session,)).fetchone()
        if row and row["state"] in ("waiting", "starting", "ready"):
            m.execute("update machines.place set wanted_at = now() where id = %s", (row["id"],))
        elif row and row["state"] == "ending":
            return NONE | {"state": "waiting"}
        elif _may_ask(m, session, row):
            row = m.execute("""insert into machines.place (school_id, session_id, practice, provider) values (%s, %s, %s, %s)
                               on conflict (session_id) where state <> 'ended' do update set wanted_at = now() returning *""", (school, session, provider.practice, rule["provider"])).fetchone()
        else:
            return dict(NONE)
        WORK.hurry()
        if row["state"] == "ready":
            return {"state": "ready", "address": row["address"], "wait": 0}
        if row["state"] == "starting":
            return {"state": "starting", "address": "", "wait": max(1, round(provider.start_s - (datetime.now(UTC) - row["started_at"]).total_seconds()))}
        return NONE | {"state": "waiting"} | _why(m, rule)  # wait 0: nobody knows when another class ends


def _why(m: psycopg.Connection, rule: dict) -> dict:
    """What a class waits for, for the word at the door (module "online"): "limit": the money allows no card more now. "full": other classes have them all. Nothing: it is the next one."""
    n = m.execute("select count(*) as n from machines.place where state in ('starting', 'ready', 'ending')").fetchone()["n"]
    return {"why": "full"} if n >= rule["places"] else {"why": "limit"} if not _pays(rule, spent(m), n) else {}


def _may_ask(m: psycopg.Connection, session: UUID, last: dict | None) -> bool:
    if last is None:
        return True
    if last["why"] not in AGAIN:  # the operator ended it, or the lesson was too long: then it stays so
        return False
    return m.execute("select count(*) as n from machines.place where session_id = %s and why in ('died', 'start_failed')", (session,)).fetchone()["n"] < TRIES


def wanted(session: UUID) -> None:
    from .watch import connection
    with connection() as m:
        m.execute("update machines.place set wanted_at = now() where session_id = %s and state in ('waiting', 'starting', 'ready')", (session,))


# ---- money

def of(m: psycopg.Connection) -> dict:
    """The switch and the limits."""
    return m.execute("select * from machines.place_rule").fetchone()


def spent(m: psycopg.Connection) -> dict[str, Decimal]:
    """What the cards cost in the last 60 minutes, the last 24 hours and this month (UTC), counted here from the start to the end that was seen. The bill of the provider can be higher."""
    return m.execute("""
      with w(name, since) as (values ('hour', now() - interval '1 hour'), ('day', now() - interval '24 hours'), ('month', date_trunc('month', now() at time zone 'utc') at time zone 'utc')),
      cost as (select w.name, sum(greatest(0, extract(epoch from coalesce(p.ended_at, now()) - greatest(p.started_at, w.since)))::numeric * p.hour_price / 3600) as n
               from w left join machines.place p on p.started_at is not null and coalesce(p.ended_at, now()) > w.since group by w.name)
      select coalesce(max(n) filter (where name = 'hour'), 0) as hour, coalesce(max(n) filter (where name = 'day'), 0) as day, coalesce(max(n) filter (where name = 'month'), 0) as month from cost""").fetchone()


def _reached(rule: dict, cost: dict, paid: list[dict]) -> str:
    """Which limit ends the cards now. The month and the day a moment before they are passed: two rounds are still paid while the cards stop. The hour when more runs than it pays for."""
    rate = sum((r["hour_price"] for r in paid), Decimal(0))
    soon = rate * Decimal(2 * EVERY / 3600)
    return next((f"limit_{k}" for k in ("month", "day") if cost[k] + soon > rule[f"per_{k}"]), "limit_hour" if max(cost["hour"], rate) > rule["per_hour"] else "")


def _pays(rule: dict, cost: dict, n: int) -> bool:
    """One card more beside n: the hour pays for all that then run, the day and the month for a lesson of each."""
    lesson = rule["hour_price"] * (n + 1) * Decimal(LESSON.total_seconds() / 3600)
    return rule["hour_price"] * (n + 1) <= rule["per_hour"] and cost["day"] + lesson <= rule["per_day"] and cost["month"] + lesson <= rule["per_month"]


# ---- the one that looks after the cards

def round_(now: datetime | None = None) -> bool:
    """One round, if no other copy of the service does it. True while there is something to look after."""
    from .watch import connection
    with db.platform() as lock:  # the lock holds as long as this transaction
        if not lock.execute("select pg_try_advisory_xact_lock(%s) as mine", (LOCK,)).fetchone()["mine"]:
            return True
        with connection() as m:
            rule = of(m)
            rows = m.execute("""select p.*, s.state as lesson from machines.place p left join core.session s on s.id = p.session_id
                                where p.state <> 'ended' order by p.asked_at, p.id""").fetchall()
            cost = spent(m)
        busy = bool(rows)
        for name in {*(r["provider"] for r in rows), *([rule["provider"]] if rule["is_on"] else [])}:
            _provider(PROVIDERS.get(name), name, rule, [r for r in rows if r["provider"] == name], cost, now or datetime.now(UTC))
        return busy


def _provider(provider: Provider | None, name: str, rule: dict, rows: list[dict], cost: dict, now: datetime) -> None:
    on = rule["is_on"] and rule["provider"] == name and name in there()
    if provider is None:  # its module is gone: nobody here can stop anything, so the rows stay open and the page shows them
        log.error("machines: places of the provider %s are open, and this program does not know it", name)
        return
    cards = provider.running()  # an error here ends the round: without the list nothing is started, and the cards have their own end
    for stranger in set(cards) - {str(r["id"]) for r in rows}:
        log.warning("machines: a card that nobody asked for is stopped")
        provider.stop(stranger)
    paid = [r for r in rows if r["state"] != "waiting"]
    limit = _reached(rule, cost, paid) if on else ""  # off: they all end anyway
    for r in rows:
        card = cards.get(str(r["id"]))
        why = _over(r, card, rule, on, limit, now)
        if r["state"] == "waiting":
            if why:
                _set(r, state="ended", why=why, ended_at=now)
        elif card is None:  # gone. What it was told to do stands there already
            if r["state"] != "starting" or now - r["started_at"] > LATE:
                _set(r, state="ended", why=r["why"] or "died", ended_at=now)
        elif r["state"] == "ending" or why:
            if r["state"] != "ending":
                _set(r, state="ending", why=why, ending_at=now)
            provider.stop(str(r["id"]))  # again in every round until the card is no longer in the list
        elif card.state == "ready" and r["state"] == "starting":
            _set(r, state="ready", address=card.address, ready_at=now)
    if on and not limit:
        _start(provider, rule, [r for r in rows if r["state"] == "waiting"], paid, cost, now)


def _over(r: dict, card: Card | None, rule: dict, on: bool, limit: str, now: datetime) -> str:
    """Why this place ends now, or "". A waiting class ends its waiting; it has no card."""
    if r["lesson"] in (None, "ended"):
        return "lesson_over"
    if not on:
        return "switched_off"
    if r["state"] == "waiting":
        return "gave_up" if now - r["wanted_at"] > timedelta(seconds=GAVE_UP) else ""
    if limit:
        return limit
    if now >= r["ends_by"]:
        return "too_long"
    if r["state"] == "starting" and card and card.state != "ready" and now - r["started_at"] > START_MOST:
        return "start_failed"
    return "nobody_there" if now - max(r["wanted_at"], r["ready_at"] or r["wanted_at"]) > timedelta(seconds=rule["idle_seconds"]) else ""


def _start(provider: Provider, rule: dict, waiting: list[dict], paid: list[dict], cost: dict, now: datetime) -> None:
    """Who waits longest, but a school that has fewer faces at the moment comes first: one large school does not take all places."""
    has: dict = {}
    for r in paid:
        has[r["school_id"]] = has.get(r["school_id"], 0) + 1
    n, waiting = len(paid), [r for r in waiting if r["lesson"] not in (None, "ended") and now - r["wanted_at"] <= timedelta(seconds=GAVE_UP)]
    while waiting and n < rule["places"] and _pays(rule, cost, n):
        r = min(waiting, key=lambda x: (has.get(x["school_id"], 0), x["asked_at"]))
        waiting.remove(r)
        longest = timedelta(minutes=rule["longest_minutes"])
        _set(r, state="starting", started_at=now, ends_by=now + longest, hour_price=rule["hour_price"])  # saved first: if this service dies now, the card is found by its name
        n, has[r["school_id"]] = n + 1, has.get(r["school_id"], 0) + 1
        try:
            provider.start(str(r["id"]), int(longest.total_seconds()), rule["idle_seconds"])
        except Exception:  # noqa: BLE001 - whether a card runs in spite of it shows the next list
            log.exception("machines: a card did not start")
            _set(r, state="ending", why="start_failed", ending_at=now)


def _set(r: dict, **new: object) -> None:
    """Saved at once: what was done to a card is never lost with the rest of a round."""
    from .watch import connection
    with connection() as m:
        m.execute(sql.SQL("update machines.place set {} where id = %s").format(sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in new)), (*new.values(), r["id"]))


class Work:
    """The thread. It ends with the service; the cards then end by themselves, or the next start of the service finds them."""

    def __init__(self) -> None:
        self.stopping, self.bell, self.thread = threading.Event(), threading.Event(), None

    def start(self) -> None:
        if self.thread or "pytest" in sys.modules or os.environ.get("MACHINES_PLACES") == "0":
            return
        self.thread = threading.Thread(target=self._run, name="machines-places", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.bell.set()

    def hurry(self) -> None:
        self.bell.set()

    def _run(self) -> None:
        while not self.stopping.is_set():
            self.bell.clear()
            try:
                busy = round_()
            except Exception:  # noqa: BLE001 - the next round comes
                log.exception("machines: a round over the places failed")
                busy = True
            self.stopping.wait(EVERY) if busy else self.bell.wait(QUIET)


WORK = Work()


def old(m: psycopg.Connection, days: int) -> None:
    m.execute("delete from machines.place where state = 'ended' and ended_at < now() - make_interval(days => %s)", (days,))


from .cards_modal import Modal  # noqa: E402 - it needs Card from above

PROVIDERS["modal"] = Modal()
