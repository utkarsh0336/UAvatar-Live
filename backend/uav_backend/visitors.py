"""Public calls (PUBLIC_CALLS=1, off by default): the 2-minute call for a visitor without an account, its limits, and the queue.

Kept: counts and times, nothing else. No sound, no word, no address in clear. An address is kept only as a keyed hash; the key needs the
secret of the server and a random salt that is new each day (UTC), and at midnight the hashes of the day before are deleted.
Every time comes from the `clock` that is given, so the tests need not wait.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .private_file import write_private

COOKIE = "uav_visitor"
COOKIE_S = 2 * 86400
PER_DAY, GAP_S, WAITING, KEEP_S = 3, 60, 5, 30
PAUSE_S = 180                # after a place that was kept and not used
GOODBYE_BEFORE_END_S = 20   # 1:40 of 2:00
AFTER_GOODBYE_S = 1         # from the end of his goodbye to the end of the call
LAST_CHANCE_S = 8           # so long before the end he says goodbye, even if the visitor is still speaking
NO_START_S = 600            # a place without a first picture or a welcome is given back after this
BETWEEN_S = 10              # from one call to the next, for the time that the queue is told
OVER, REFUSED = 4001, 4003  # close codes that the page knows


@dataclass(frozen=True)
class Refusal:
    code: str        # cookie | day | gap | busy | full | taken | near | unused
    wait_s: int = 0

    def told(self) -> dict:
        return {"code": self.code, "wait_s": self.wait_s}


@dataclass
class Place:
    browser: str
    address: str
    claimed: bool               # False: kept for the first of the queue
    since: float
    began: float | None = None  # the first picture, or the welcome of a voice call
    waited: float = 0.0         # seconds in the queue


class Visitors:
    def __init__(self, secret: str | bytes, places: int = 1, call_s: int = 120, file: str = "", secure: bool = False, clock=time.time,
                 per_day: int = PER_DAY, gap_s: int = GAP_S, log=print):
        self.key = secret.encode() if isinstance(secret, str) else secret
        self.places_n, self.call_s, self.file, self.secure = max(1, places), call_s, file, secure
        self.clock, self.per_day, self.gap_s, self.log = clock, per_day, gap_s, log
        self.lock = threading.RLock()
        self.places: list[Place] = []
        self.queue: list[tuple[str, str]] = []   # (browser, address), the first is the next
        self.day, self.salt = "", ""
        self.browsers: dict[str, int] = {}       # calls of today
        self.addresses: dict[str, int] = {}
        self.ended: dict[str, float] = {}        # when the last call of a browser or an address ended
        self.unused: dict[str, float] = {}       # until when a browser or an address pauses that did not use its place; not on the disk
        self.starts: dict[str, list[float]] = {}  # measured seconds from the wish for video to the first picture: "cold" and "warm", the last five of each
        self.joined: dict[str, float] = {}       # since when a browser waits
        self.told: set[tuple[str, str]] = set()  # (address, limit) of today: each visitor counts once for a limit; not on the disk
        self.count = lambda field, what: None    # the cost log (costs.py)
        self._load()

    # ---- the browser's cookie: a random number, signed
    def _sign(self, payload: str) -> str:
        return hmac.new(self.key, f"visitor:{payload}".encode(), hashlib.sha256).hexdigest()

    def browser(self, cookie_header: str | None) -> str | None:
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            payload, _, sig = value.rpartition(".")
            until, _, number = payload.partition(".")
            if (name == COOKIE and sig.isascii() and hmac.compare_digest(sig, self._sign(payload)) and until.isdigit()
                    and int(until) > self.clock()):
                return number
        return None

    def cookie(self, browser: str | None = None) -> str:
        payload = f"{int(self.clock()) + COOKIE_S}.{browser or secrets.token_hex(12)}"
        return f"{COOKIE}={payload}.{self._sign(payload)}; Path=/; Max-Age={COOKIE_S}; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure else "")

    def address(self, client: str) -> str:
        """The hash of a network address. Of IPv6 the first half: one home has all of the second half for itself. "" stays "": an address that nobody knows counts for nobody."""
        if not client:
            return ""
        try:
            ip = ipaddress.ip_address(client.strip().split("%")[0])
            ip = getattr(ip, "ipv4_mapped", None) or ip
            net = str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))
        except ValueError:
            net = client
        with self.lock:
            self._today()
            return hmac.new(self.key, f"address:{self.salt}:{net}".encode(), hashlib.sha256).hexdigest()[:32]

    # ---- what is kept
    def _today(self) -> None:
        day = time.strftime("%Y-%m-%d", time.gmtime(self.clock()))
        if day != self.day:
            self.day, self.salt = day, secrets.token_hex(16)
            self.browsers, self.addresses, self.told = {}, {}, set()
            self.ended = {k: t for k, t in self.ended.items() if k.startswith("b:") and self.clock() - t < self.gap_s}
            self._save()

    def _load(self) -> None:
        with self.lock:
            try:
                kept = json.loads(Path(self.file).read_text("utf-8")) if self.file else {}
                self.day, self.salt = str(kept.get("day", "")), str(kept.get("salt", ""))
                self.browsers, self.addresses = dict(kept.get("browsers", {})), dict(kept.get("addresses", {}))
                self.ended, self.starts = dict(kept.get("ended", {})), dict(kept.get("starts", {}))
            except (OSError, ValueError, AttributeError, TypeError):
                pass
            self._today()

    def _save(self) -> None:
        if not self.file:
            return
        try:
            write_private(self.file, json.dumps({"day": self.day, "salt": self.salt, "browsers": self.browsers, "addresses": self.addresses,
                                                 "ended": self.ended, "starts": self.starts}))
        except OSError as e:
            self.log(f"visitors: the counts could not be written ({type(e).__name__})")

    # ---- the limits
    def refusal(self, browser: str | None, address: str) -> Refusal | None:
        """Why this visitor may not call now. None: he may."""
        with self.lock:
            self.tick()
            if not browser:
                return Refusal("cookie")
            if any(p.browser == browser and p.claimed for p in self.places):
                return Refusal("busy")
            now = self.clock()
            if max(self.browsers.get(browser, 0), self.addresses.get(address, 0)) >= self.per_day:
                return Refusal("day", int(86400 - now % 86400) + 1)
            left = self.gap_s - (now - max(self.ended.get(f"b:{browser}", 0), self.ended.get(f"a:{address}", 0)))
            if left > 0:
                return Refusal("gap", int(left) + 1)
            pause = max(self.unused.get(f"b:{browser}", 0), self.unused.get(f"a:{address}", 0)) - now
            return Refusal("unused", int(pause) + 1) if pause > 0 else None

    def refused(self, address: str, no: Refusal) -> None:
        """A visitor hears that he may not call: for the morning report."""
        with self.lock:
            if (address, no.code) not in self.told:
                self.told.add((address, no.code))
                self.count("refused", no.code)

    def _resting(self, browser: str, address: str) -> bool:
        """Is it still the minute after a call from here? Then a place would be kept for nobody."""
        return self.clock() - max(self.ended.get(f"b:{browser}", 0), self.ended.get(f"a:{address}", 0)) < self.gap_s

    @staticmethod
    def _mark(table: dict[str, float], place: Place, t: float) -> None:
        table[f"b:{place.browser}"] = t
        if place.address:
            table[f"a:{place.address}"] = t

    def _not_used(self, place: Place) -> None:
        self.places.remove(place)
        self._mark(self.unused, place, self.clock() + PAUSE_S)

    # ---- places and queue
    def tick(self) -> None:
        """Gives kept places back after 30 s, and free places to the first of the queue. It also deletes what is older than the day."""
        with self.lock:
            self._today()
            now = self.clock()
            for p in [p for p in self.places if not p.claimed and now - p.since >= KEEP_S]:
                self._not_used(p)
            self.unused = {k: t for k, t in self.unused.items() if t > now}
            while len(self.places) < self.places_n and (first := next((q for q in self.queue if not self._resting(*q)), None)):
                self.queue.remove(first)
                self.places.append(Place(*first, False, now, waited=now - self.joined.pop(first[0], now)))

    def join(self, browser: str | None, address: str) -> Refusal | None:
        """Takes a place, or the end of the queue: `status` says which."""
        with self.lock:
            if refused := self.refusal(browser, address):
                return refused
            if self.status(browser)["type"] != "lost":
                return Refusal("busy")  # another tab of this browser waits already
            if address and (any(a == address for _, a in self.queue) or any(p.address == address and not p.claimed for p in self.places)):
                return Refusal("near", self._waits()[-1])  # one for each address, else one person could take all places
            if len(self.queue) >= WAITING:
                return Refusal("full", self._waits()[-1])
            self.queue.append((browser, address))
            self.joined[browser] = self.clock()
            self.tick()
            return None

    def status(self, browser: str) -> dict:
        with self.lock:
            self.tick()
            for p in self.places:
                if p.browser == browser:
                    return {"type": "turn", "keep_s": max(0, round(KEEP_S - (self.clock() - p.since)))}
            for i, (b, _) in enumerate(self.queue):
                if b == browser:
                    return {"type": "queue", "number": i + 1, "wait_s": self._waits()[i]}
            return {"type": "lost"}

    def _waits(self) -> list[int]:
        """About how long each of the queue still waits, and one more behind them."""
        now = self.clock()
        free = sorted(max(0.0, self.call_s - (now - p.began)) if p.began is not None else float(self.call_s) for p in self.places)
        free += [0.0] * (self.places_n - len(free))
        out = []
        for _ in range(len(self.queue) + 1):
            free.sort()
            out.append(round(free[0] + BETWEEN_S))
            free[0] += self.call_s + BETWEEN_S
        return out

    def leave(self, browser: str) -> None:
        """The tab was closed: out of the queue, and a place that was kept for it is free. A call that runs is not touched."""
        with self.lock:
            self.queue = [q for q in self.queue if q[0] != browser]
            self.joined.pop(browser, None)
            for p in [p for p in self.places if not p.claimed and p.browser == browser]:
                self._not_used(p)
            self.tick()

    def claim(self, browser: str | None, address: str) -> Place | Refusal:
        """The call begins: it takes the place that was kept, or a free one when nobody waits. From here on it counts."""
        with self.lock:
            if refused := self.refusal(browser, address):
                return refused
            place = next((p for p in self.places if p.browser == browser), None)
            if place is None:
                if self.queue or len(self.places) >= self.places_n:
                    return Refusal("taken")
                place = Place(browser, address, True, self.clock())
                self.places.append(place)
            place.claimed, place.since, place.address = True, self.clock(), address
            self.browsers[browser] = self.browsers.get(browser, 0) + 1
            if address:
                self.addresses[address] = self.addresses.get(address, 0) + 1
            self._save()
            self.count("queue_s", place.waited)
            return place

    def done(self, place: Place) -> None:
        with self.lock:
            if place in self.places:
                self.places.remove(place)
                self._mark(self.ended, place, self.clock())
                self.tick()
                self._save()

    def started(self, seconds: float, cold: bool = True) -> None:
        with self.lock:
            kind = "cold" if cold else "warm"
            self.starts[kind] = [*self.starts.get(kind, []), round(seconds, 1)][-5:]
            self._save()

    def about_s(self, cold: bool = True) -> int | None:
        """The seconds until the picture is there, as measured in the last calls of this kind (the middle one). `cold`: the GPU had to start first."""
        with self.lock:
            s = sorted(self.starts.get("cold" if cold else "warm", []))
            return max(1, round(s[len(s) // 2])) if s else None


class Visit:
    """One public call: its clock. The Conversation calls `begin`; `step` says goodbye and ends the call."""

    def __init__(self, visitors: Visitors, place: Place):
        self.v, self.place = visitors, place
        self.call_s, self.goodbye_at = visitors.call_s, max(1.0, visitors.call_s - GOODBYE_BEFORE_END_S)
        self.said = self.over = False
        self.bye_ended: float | None = None

    def begin(self, conv, video_after_s: float | None = None, cold: bool = True) -> None:
        with self.v.lock:
            if self.place.began is not None:
                return
            self.place.began = self.v.clock()
        if video_after_s is not None:
            self.v.started(video_after_s, cold)
        conv.send({"type": "clock", "left_s": self.call_s})

    def about_s(self, cold: bool) -> int | None:
        return self.v.about_s(cold)

    def step(self, conv) -> None:
        if self.over:
            return
        now = self.v.clock()
        if self.place.began is None:
            if now - self.place.since >= NO_START_S:
                self.over = True
                conv.finish_call(OVER, "The call did not start")
            return
        gone = now - self.place.began
        if self.said and self.bye_ended is None and conv.goodbye_done:
            self.bye_ended = now
        if gone >= self.call_s or (self.bye_ended is not None and now - self.bye_ended >= AFTER_GOODBYE_S):
            self.over = True
            conv.finish_call(OVER, "The time is over")
        elif gone >= self.goodbye_at and not self.said:
            self.said = conv.say_goodbye(hurry=gone >= self.call_s - LAST_CHANCE_S)

    def run(self, conv, conn) -> None:
        """Beside the call. The browser answers the end; when it does not, the line is cut after 3 s."""
        def loop() -> None:
            while not conv.closed and not self.over:
                self.step(conv)
                time.sleep(0.1)
            if self.over:
                time.sleep(3)
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        threading.Thread(target=loop, daemon=True, name="visit-clock").start()


def wait_in_queue(visitors: Visitors, ws, conn, browser: str | None, address: str) -> None:
    """The line of a waiting page (/ws/wait): it hears its number, and that it is its turn. When the line ends, the visitor is out of the queue."""
    if refused := visitors.join(browser, address):
        visitors.refused(address, refused)
        ws.send_text(json.dumps({"type": "refused", **refused.told()}))
        ws.close(REFUSED)
        return
    conn.settimeout(25)  # the browser answers every ping by itself, also in a tab in the background
    stop = threading.Event()

    def tell() -> None:
        last, n = None, 0
        try:
            while not stop.is_set():
                now = visitors.status(browser)
                if now != last:
                    ws.send_text(json.dumps(now))
                    last = now
                if now["type"] == "lost":
                    ws.close(1000)
                    return
                n += 1
                if n % 20 == 0:
                    ws._send_frame(0x9, b"")
                stop.wait(0.5)
        except OSError:
            pass
    threading.Thread(target=tell, daemon=True, name="visit-queue").start()
    try:
        while True:
            ws.recv()
    except Exception:  # noqa: BLE001 - closed, lost or silent: all the same
        pass
    finally:
        stop.set()
        visitors.leave(browser)


def video_full(provider) -> bool:
    """A cap or the kill switch refuses video now: the page offers the voice call."""
    ask = getattr(getattr(provider, "m", None), "refused_now", None)
    return getattr(provider, "name", "") == "disabled" or bool(ask and ask())


def full_by(provider) -> str:
    """Which limit that is, for the morning report; "" while video is there."""
    ask = getattr(getattr(provider, "m", None), "full_by", None)
    return ask() if ask else "video is switched off" if getattr(provider, "name", "") == "disabled" else ""


def contact_lines(packs, limit: int = 4) -> list[str]:
    """The contact of the company, only from approved cards."""
    return [c.say for p in packs for c in p.cards if c.product == "company" and c.field == "contact"][:limit]
