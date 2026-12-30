"""The public 2-minute call: clock, goodbye, end, limits and queue, with a clock that the test sets: python -m tests.test_visitors

No network but 127.0.0.1, no GPU, no models. The company of the cards is made up.
"""
from __future__ import annotations

import http.client
import json
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from tests.sales_eval import FakeSTT, FakeTTS, FakeWS, say
from uav_backend import server as server_mod
from uav_backend.brain import Brain, spoken
from uav_backend.config import Settings, load_settings
from uav_backend.conversation import Conversation, Turn, now
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM
from uav_backend.profiles import load
from uav_backend.server import App, serve
from uav_backend.speech import Transcript, clean_for_speech
from uav_backend.visitors import Refusal, Visit, Visitors
from uav_backend.voices import Voiced
from uav_backend.ws import WebSocket, client_connect

PASSED = 0
NOON = 1_800_000_000 - 1_800_000_000 % 86400 + 43200
FIX = Path(__file__).parent / "fixtures" / "brain_cards.json"


def check(ok: bool, what: str) -> None:
    global PASSED
    if not ok:
        raise AssertionError(what)
    PASSED += 1
    print("ok", what)


def until(f, what: str, s: float = 5) -> None:
    end = time.time() + s
    while not f():
        if time.time() > end:
            raise AssertionError(f"waited in vain: {what}")
        time.sleep(0.01)


class Clock:
    def __init__(self, t: float = NOON):
        self.t = t

    def __call__(self) -> float:
        return self.t


def visitors(clock, **k) -> Visitors:
    return Visitors("s" * 40, clock=clock, log=lambda *_: None, **k)


def whole_call(v: Visitors, clock: Clock, b: str, a: str, s: float = 120):
    p = v.claim(b, a)
    if not isinstance(p, Refusal):
        clock.t += s
        v.done(p)
    return p


def limits() -> None:
    c = Clock()
    v = visitors(c)
    a = v.address("203.0.113.7")
    for n in range(3):
        check(not isinstance(whole_call(v, c, "b1", a), Refusal), f"call {n + 1} of the day")
        if n == 0:
            c.t += 20
            no = v.refusal("b1", a)
            check(no.code == "gap" and no.wait_s in (40, 41), "20 s after a call: refused, about 40 s to wait")
            check(v.refusal("b2", a).code == "gap" and v.refusal("b1", v.address("203.0.113.8")).code == "gap", "a new address or a new cookie alone does not help")
        c.t += 61
    check(v.claim("b1", a).code == "day", "the fourth call is refused")
    check(v.claim("other", a).code == "day", "also with a new cookie from the same address")
    check(v.claim("b1", v.address("198.51.100.9")).code == "day", "also with the same cookie from a new address")
    check(v.refusal("x", v.address("198.51.100.9")) is None, "somebody else may call")
    check(v.address("2001:db8:1:2::5") == v.address("2001:db8:1:2:9::1") != v.address("2001:db8:1:3::5"), "IPv6: one home is one address")
    c.t += 86400
    check(v.refusal("b1", v.address("203.0.113.7")) is None and v.address("203.0.113.7") != a, "after midnight the count is new, and so is the salt")


def midnight() -> None:
    c = Clock(NOON + 43200 - 30)
    v = visitors(c)
    p = v.claim("b", v.address("203.0.113.7"))
    c.t += 60
    v.done(p)
    check(v.refusal("b", v.address("203.0.113.7")).code == "gap", "a call over midnight: the minute between two calls still counts")
    c.t += 61
    check(v.refusal("b", v.address("203.0.113.7")) is None and not v.addresses, "the hashes of the day before are gone")


def cookies() -> None:
    c = Clock()
    v = visitors(c, secure=True)
    whole = v.cookie()
    check(all(x in whole for x in ("HttpOnly", "SameSite=Strict", "Secure")), "the cookie is HttpOnly, SameSite and Secure")
    pair = whole.split(";")[0]
    b = v.browser(f"x=1; {pair}")
    check(bool(b) and v.browser(v.cookie(b).split(";")[0]) == b, "a browser keeps its number")
    name, _, value = pair.partition("=")
    until_, number, sig = value.split(".")
    check(all(v.browser(x) is None for x in (f"{name}={until_}.{'0' * 24}.{sig}", f"{name}={value[:-1]}{'0' if value[-1] != '0' else '1'}", f"{name}=x", f"{name}=..é", "", None)), "forged cookies count as none")
    check(Visitors("t" * 40, clock=c).browser(pair) is None, "so does a cookie of another server")
    check(v.claim(None, v.address("1.2.3.4")).code == "cookie", "without a cookie there is no call")
    c.t += 3 * 86400
    check(v.browser(pair) is None, "an old cookie has ended")


def queue() -> None:
    c = Clock()
    v = visitors(c)
    A = [v.address(f"203.0.113.{n}") for n in range(12)]
    check(v.join("b0", A[0]) is None and v.status("b0")["type"] == "turn", "a free place: at once")
    p = v.claim("b0", A[0])
    p.began = c.t
    for n in (1, 2, 3):
        check(v.join(f"b{n}", A[n]) is None, f"visitor {n} waits")
    c.t += 60
    s = [v.status(f"b{n}") for n in (1, 2, 3)]
    check([x["number"] for x in s] == [1, 2, 3] and [x["wait_s"] for x in s] == [70, 200, 330], "three wait: their numbers, and about how long")
    check(v.join("b1", A[1]).code == "busy", "a second tab of one browser does not wait twice")
    check(v.claim("b9", A[9]).code == "taken", "nobody jumps the queue")
    for n in (4, 5):
        v.join(f"b{n}", A[n])
    check(v.join("b6", A[6]).code == "full", "five wait, the sixth is refused")
    v.leave("b2")
    check(v.status("b3")["number"] == 2 and v.status("b2")["type"] == "lost", "a closed tab leaves the queue, the others move up")
    c.t += 60
    v.done(p)
    check(v.status("b1") == {"type": "turn", "keep_s": 30} and v.status("b3")["number"] == 1, "the call ends: the first has 30 s")
    check(v.claim("b3", A[3]).code == "taken", "the place is kept for the first")
    c.t += 29
    check(v.status("b1")["type"] == "turn", "after 29 s it is still kept")
    c.t += 1
    check(v.status("b1")["type"] == "lost" and v.status("b3")["type"] == "turn", "after 30 s it is lost and goes to the next")
    v.leave("b3")
    check(v.status("b4")["type"] == "turn", "a tab closed in its turn: the next at once")
    check(not isinstance(v.claim("b4", A[4]), Refusal), "and he gets his call")
    v2 = visitors(c, places=2)
    v2.claim("x", A[0]), v2.claim("y", A[1])
    v2.join("z1", A[2])
    check(v2.join("z2", A[2]).code == "near" and v2.join("z3", A[3]) is None, "one address has one waiting place, others may wait beside it")


def nobody_knows_the_address() -> None:
    """A second proxy in front: everybody seems to come from one address inside the network. Then only the browser counts."""
    from uav_backend.server import inside
    check(all(map(inside, ("172.16.7.2", "10.0.0.9", "192.168.1.4", "127.0.0.1", "::ffff:172.16.7.2", "fd00::1"))) and not any(map(inside, ("203.0.113.7", "8.8.8.8", "2001:db8::1", "172.32.0.1", "", "x"))),
          "an address inside the network of the server is not that of a visitor")
    c = Clock()
    v = visitors(c)
    a = v.address("")
    p = v.claim("anna", a)
    p.began = c.t
    check(a == "" and v.join("ben", a) is None and v.join("cleo", a) is None, "one calls, and two more may wait")
    v.done(p)
    check(v.status("ben")["type"] == "turn" and v.refusal("anna", a).code == "gap", "the next has his turn at once; the pause is only for the browser that called")
    check(not v.addresses and not any(k.startswith("a:") for k in v.ended), "nothing is counted for an address")


def one_address() -> None:
    c = Clock()
    v = visitors(c)
    a, other = v.address("203.0.113.7"), v.address("203.0.113.8")
    p = v.claim("anna", a)
    p.began = c.t
    check(v.join("ben", a) is None, "somebody calls, and one more behind the same address may wait")
    c.t += 120
    v.done(p)
    check(v.status("ben")["type"] == "queue", "in the minute after the call no place is kept for him, he could not use it")
    check(v.join("cleo", other) is None and v.status("cleo")["type"] == "turn", "somebody from another address goes first")
    v.done(v.claim("cleo", other))
    c.t += 61
    check(v.status("ben")["type"] == "turn" and not isinstance(v.claim("ben", a), Refusal), "then he has his turn, and his call")


def unused_places() -> None:
    c = Clock()
    v = visitors(c)
    a = v.address("203.0.113.7")
    v.join("b1", a)
    c.t += 30
    check(v.status("b1")["type"] == "lost" and v.join("b1", a).code == "unused", "a place that was not used: he has to pause")
    check(v.join("new", a).code == "unused" and v.join("b1", v.address("203.0.113.9")).code == "unused", "a new cookie or a new address alone does not help")
    check(v.claim("new", a).code == "unused" and 170 <= v.refusal("new", a).wait_s <= 181, "also not for a call; he hears how long")
    c.t += 181
    check(v.join("b1", a) is None, "after three minutes he may wait again")
    v.leave("b1")
    check(v.join("b1", a).code == "unused", "leaving in his turn is the same")
    c, tries, got = Clock(), 0, 0
    v = visitors(c)
    two = [v.address("203.0.113.7"), v.address("203.0.113.8")]
    for s in range(1200):  # two addresses with new cookies take every place that they can get
        for i, x in enumerate(two):
            v.join(f"x{s}-{i}", x)
        c.t += 1
        tries += 1
        got += v.join("honest", v.address("198.51.100.4")) is None or v.status("honest")["type"] != "lost"
        v.queue = [q for q in v.queue if q[0] != "honest"]
        v.places = [p for p in v.places if p.browser != "honest"]
    check(got > 0.9 * tries, f"two addresses that never call do not keep others out ({got} of {tries} seconds he finds a place or the queue)")


def private_files() -> None:
    from uav_backend import costs, private_file
    made, real = [], private_file.os.open
    private_file.os.open = lambda p, flags, mode=0o777: made.append((Path(p).name, mode, bool(flags & private_file.os.O_EXCL))) or real(p, flags, mode)
    try:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "visitors.new").write_text("left over", "utf-8")
            Visitors("s" * 40, file=str(Path(d) / "visitors.json"))
            costs.write(Path(d) / "costs.jsonl", {"2026-12-29": dict(costs.EMPTY)})
            check([x for x in made if x[0].endswith(".new")] == [("visitors.new", 0o600, True), ("costs.new", 0o600, True)] and len(costs.read(Path(d) / "costs.jsonl")) == 1, "the counts and the costs are private files from their first moment")
    finally:
        private_file.os.open = real


def kept() -> None:
    c = Clock()
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "visitors.json"
        v = visitors(c, file=str(f))
        whole_call(v, c, "b", v.address("203.0.113.7"))
        v.started(41.26)
        text = f.read_text("utf-8")
        check("203.0.113" not in text and set(json.loads(text)) == {"day", "salt", "browsers", "addresses", "ended", "starts"}, "on the disk: counts, times and hashes, no address")
        again = visitors(c, file=str(f))
        check(again.refusal("b", again.address("203.0.113.7")).code == "gap" and again.about_s() == 41, "after a restart the counts are still there")
        other = Visitors("t" * 40, clock=c, file=str(f))
        check(other.address("203.0.113.7") not in json.loads(text)["addresses"], "the file alone does not find an address: it takes the server's secret")
        c.t += 86400
        again.tick()
        check(not json.loads(f.read_text("utf-8"))["addresses"], "the next day the hashes are gone from the disk too")


class WS(FakeWS):
    closed = None

    def close(self, code=1000, reason=""):
        self.closed = (code, reason)


def talk(call_s=120, avatar="eitan"):
    c = Clock()
    v = visitors(c, call_s=call_s)
    visit = Visit(v, v.claim("b", v.address("203.0.113.7")))
    tts, profiles, pack = FakeTTS(), load(), Pack("made-up", json.loads(FIX.read_text("utf-8")))
    stt = FakeSTT()
    conv = Conversation(WS(), stt, tts, FixtureLLM(0, 0, "It is a nice day."), Settings(), log=lambda *_: None, visit=visit,
                        brain_for=lambda a: (Brain(profiles[a], [pack]), Voiced(tts, profiles[a].voice)))
    return c, v, visit, conv, stt


def kinds(conv, k):
    return [m for m in conv.ws.sent if m["type"] == k]


def heard(conv, turn):
    for ev in ("started", "ended"):
        conv.on_playback({"type": "playback", "event": ev, "turn_id": turn.turn_id})


def welcome(conv):
    conv.on_message({"type": "hello", "avatar": conv_avatar(conv)})
    until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome")
    heard(conv, conv.turn)


def conv_avatar(conv):
    return "eitan"


def spoke(conv):
    return [m["text"] for m in kinds(conv, "caption") if m["speaker"] == "avatar" and m["final"]]


def the_clock() -> None:
    c, v, visit, conv, stt = talk()
    c.t += 200
    visit.step(conv)
    check(visit.place.began is None and conv.ws.closed is None, "before the welcome the clock stands")
    welcome(conv)
    check(kinds(conv, "clock") == [{"type": "clock", "left_s": 120}], "with the welcome it starts at 120 s")
    c.t += 99
    visit.step(conv)
    check(not kinds(conv, "goodbye"), "1:39: no goodbye yet")
    c.t += 1
    visit.step(conv)
    until(lambda: conv.turn and conv.turn.audio_done, "the goodbye")
    check(spoke(conv)[-1] == load()["eitan"].goodbye and len(kinds(conv, "goodbye")) == 1, "1:40: he says the goodbye of his profile")
    say_n = len(spoke(conv))
    conv.on_audio(np.full(3200, 9000, "<i2").tobytes())
    conv.start_turn(np.zeros(16000, "float32"), time.perf_counter())
    visit.step(conv)
    check(len(spoke(conv)) == say_n and conv.turn.fallback == "local_goodbye", "after it nothing is heard or said any more, and it is said once")
    c.t += 19.9
    visit.step(conv)
    check(conv.ws.closed is None, "1:59.9, and the page did not say that the goodbye was heard: the call is still there")
    c.t += 0.1
    visit.step(conv)
    check(conv.ws.closed == (4001, "The time is over"), "2:00: the call ends by itself, with its reason")
    c, v, visit, conv, stt = talk()
    welcome(conv)
    c.t += 100
    visit.step(conv)
    until(lambda: conv.turn and conv.turn.audio_done, "the second goodbye")
    c.t += 2
    visit.step(conv)
    check(conv.ws.closed is None, "while the goodbye sounds the call stays")
    heard(conv, conv.turn)
    visit.step(conv)
    c.t += 0.9
    visit.step(conv)
    check(conv.ws.closed is None, "0.9 s after it: not yet")
    c.t += 0.1
    visit.step(conv)
    check(conv.ws.closed == (4001, "The time is over"), "one second after his goodbye the call ends, with the same reason as at 2:00")
    for name in ("live",):
        c, v, visit, conv, stt = talk()
        conv.live_started_at, conv.live_cold = time.perf_counter() - 12, True
        conv.awaiting_live, conv.live_request_id = True, "r"
        conv.live_avatar = type("A", (), {"hello": {"fake": True}})()
        conv.meet_brain("eitan")
        c.t += 50
        visit.step(conv)
        check(visit.place.began is None, "video: the clock stands while the picture is prepared")
        conv.on_live_media({"request_id": "r"})
        check(visit.place.began == c.t and v.about_s() == 12 and v.about_s(cold=False) is None, "it starts with the first picture, and the time until then is measured")
    c, v, visit, conv, stt = talk()
    c.t += 601
    visit.step(conv)
    check(conv.ws.closed[0] == 4001, "a call that never starts gives its place back")
    c, v, visit, conv, stt = talk()
    conv.on_message({"type": "hello", "avatar": "eitan", "mode": "video"})
    check(not conv.video_mode, "a visitor cannot order rendered videos")


def page_numbers() -> None:
    c, v, visit, conv, stt = talk()
    conv.on_message({"type": "hello", "avatar": "eitan"})
    until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome")
    n = conv.turn.turn_id
    conv.on_message({"type": "avatar_stats", "turn_id": n, "hold_ms": 12.5, "interrupted": False, "late_draws": "x" * 999, "frames_drawn": float("inf"), "words": "x" * 999})
    check(conv.avatar_client_stats == {n: {"hold_ms": 12.5, "interrupted": False}}, "of the page's numbers only the known ones are kept, and only numbers")
    for k in range(500):
        conv.on_message({"type": "avatar_stats", "turn_id": 1000 + k, "hold_ms": 1})
    check(list(conv.avatar_client_stats) == [n], "and none for a turn that does not exist")


class SlowTTS(FakeTTS):
    """The second sentence waits until the test lets it go."""
    def __init__(self):
        self.go, self.n = threading.Event(), 0

    def synthesize(self, text):
        self.n += 1
        if self.n == 2:
            self.go.wait(5)
        return super().synthesize(text)


def not_cut() -> None:
    c, v, visit, conv, stt = talk()
    welcome(conv)
    slow = conv.tts = conv.local_tts = SlowTTS()
    with conv.lock:
        conv.turn_seq += 1
        turn = conv.turn = Turn(conv.turn_seq)
    line = threading.Thread(target=conv.speak_stream, args=(turn, None), kwargs={"sentences": iter(["First sentence.", "Second sentence.", "Third sentence."])})
    line.start()
    until(lambda: turn.chunks_sent == 1 and slow.n == 2, "the first sentence")
    conv.on_playback({"type": "playback", "event": "started", "turn_id": turn.turn_id})
    c.t += 100
    visit.step(conv)
    visit.step(conv)
    check(kinds(conv, "finish") == [{"type": "finish", "turn_id": turn.turn_id}] and not kinds(conv, "interrupt") and not kinds(conv, "goodbye"), "1:40 in the middle of a sentence: it is not cut, the page hears that it is the last one")
    slow.go.set()
    line.join(5)
    check(turn.chunks_sent == 1, "the sentences after it are left out")
    conv.on_playback({"type": "playback", "event": "ended", "turn_id": turn.turn_id})
    c.t += 3
    visit.step(conv)
    until(lambda: conv.turn and conv.turn.audio_done, "the goodbye after the sentence")
    check(spoke(conv)[-1] == load()["eitan"].goodbye, "then he says goodbye")

    c, v, visit, conv, stt = talk()
    welcome(conv)
    conv.utter_start_sample = 0
    c.t += 101
    visit.step(conv)
    check(not kinds(conv, "goodbye"), "a visitor who is speaking may finish")
    c.t += 11
    visit.step(conv)
    until(lambda: conv.turn and conv.turn.audio_done, "the goodbye without more time")
    check(len(kinds(conv, "goodbye")) == 1, "8 s before the end he says goodbye all the same")
    c, v, visit, conv, stt = talk()
    welcome(conv)
    say(conv, stt, "What sizes does the Brisk Flow come in?")
    check("3 ml, 5 ml and 10 ml" in spoke(conv)[-1], "in between he answers from the cards")


class Mouth(FakeTTS):
    def warm(self):
        pass


def over_the_wire() -> None:
    log: list[str] = []
    server_mod.log, old = log.append, server_mod.log
    try:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spm").mkdir()
            (Path(d) / "spm" / "cards.json").write_text(FIX.read_text("utf-8"), "utf-8")
            s = Settings(port=0, knowledge="spm", knowledge_dir=d, public_calls=True, public_call_s=2, trust_proxy=True, visitors_file=str(Path(d) / "v.json"),
                         public_calls_a_day=7, public_gap_s=60)
            app = App(s, FakeSTT(), Mouth(), FixtureLLM(0, 0, "Yes."))
            check(app.visitors.per_day == 7, "PUBLIC_CALLS_A_DAY of a server for tests is its limit")
            srv = serve(s, app)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()

            def ask(ip, cookie=""):
                h = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                h.request("GET", "/api/access", headers={"X-Forwarded-For": ip, "Cookie": cookie})
                r = h.getresponse()
                return json.loads(r.read()), (r.getheader("Set-Cookie") or "").split(";")[0]

            def line(path, ip, cookie) -> WebSocket:
                import base64
                import os
                import socket
                sock = socket.create_connection(("127.0.0.1", port), timeout=8)
                sock.sendall((f"GET {path} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nX-Forwarded-For: {ip}\r\nCookie: {cookie}\r\n"
                              f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
                f = sock.makefile("rb")
                status = f.readline()
                while f.readline() not in (b"\r\n", b""):
                    pass
                if b" 101 " not in status:
                    raise ConnectionError(status.decode())
                return WebSocket(sock, f, mask_outgoing=True)

            def told(ws, kind):
                while True:
                    op, p = ws.recv()
                    if op == 1 and (m := json.loads(p))["type"] == kind:
                        return m
            a, ca = ask("203.0.113.50")
            pub = a["public_calls"]
            check(set(pub["avatars"]) == {"eitan", "nancy"} and pub["refused"] is None and "info@norvelo.example" in " ".join(pub["contact"]), "the page hears that public calls are on, and the contact from the approved cards")
            check(pub["rented_gpu"] is False, "without live video no word of a rented computer")
            s.live_gpu, srv.app.live_provider = "modal", type("P", (), {"name": "modal"})()
            check(ask("203.0.113.50")[0]["public_calls"]["rented_gpu"] is True, "with live video on a rented GPU the sheet says so")
            s.live_gpu, srv.app.live_provider = "none", None
            def broken():
                raise RuntimeError("made up")
            _, cx = ask("203.0.113.52")
            srv.app.live_provider = type("P", (), {"name": "modal", "m": type("M", (), {"full_by": staticmethod(broken)})()})()
            srv.handle_error, noisy = lambda *_: None, srv.handle_error
            try:
                line("/ws", "203.0.113.52", cx)
                check(False, "a call whose start broke")
            except ConnectionError:
                until(lambda: not srv.app.visitors.places and srv.app.active == 0, "the place of a call whose start broke")
                check(True, "a call whose start breaks gives its place back")
            srv.app.live_provider, srv.handle_error = None, noisy
            _, cb = ask("203.0.113.51")
            wa = line("/ws/wait", "203.0.113.50", ca)
            check(told(wa, "turn")["keep_s"] == 30, "over the wire: a free place at once")
            call = line("/ws", "203.0.113.50", ca)
            wa.close()
            wb = line("/ws/wait", "203.0.113.51", cb)
            check(told(wb, "queue")["number"] == 1, "the second waits")
            try:
                line("/ws", "203.0.113.51", cb)
                check(False, "a call past the queue")
            except ConnectionError as e:
                check("409" in str(e), "a call past the queue is refused")
            call.send_text(json.dumps({"type": "hello", "avatar": "eitan"}))
            check(told(call, "clock")["left_s"] == 2, "the clock of the call")
            t0, code = time.time(), None
            while code is None:
                b1, b2 = call._read_exact(2)
                n = b2 & 127
                n = int.from_bytes(call._read_exact(2 if n == 126 else 8), "big") if n > 125 else n
                p = call._read_exact(n)
                if b1 & 15 == 8:
                    code, why = int.from_bytes(p[:2], "big"), p[2:].decode()
            check(code == 4001 and why == "The time is over" and time.time() - t0 < 4, "the end reaches the browser with its code and reason")
            call._send_frame(8, (4001).to_bytes(2, "big"))
            check(told(wb, "turn")["keep_s"] in (29, 30), "then it is the turn of the second")
            wb.sock.shutdown(2)
            until(lambda: not srv.app.visitors.places, "the closed tab")
            until(lambda: srv.app.active == 0, "the end of the call is counted")
            check(True, "a closed tab gives the place back at once")
            check(ask("203.0.113.50", ca)[0]["public_calls"]["refused"]["code"] == "gap", "the first has to wait a minute")
            check("203.0.113" not in "\n".join(log) + (Path(d) / "v.json").read_text("utf-8"), "no address in the log, none on the disk")
            cost = [json.loads(x) for x in (Path(d) / "costs.jsonl").read_text("utf-8").splitlines()]
            check([x["calls"] for x in cost] == [1] and "203.0.113" not in str(cost), "the cost log has the call of the day, and no address")
            srv.shutdown()
            off = Settings(port=0, knowledge="spm", knowledge_dir=d)
            check(App(off, FakeSTT(), Mouth(), FixtureLLM()).visitors is None, "without PUBLIC_CALLS nothing of this is there")
            try:
                App(Settings(public_calls=True), FakeSTT(), Mouth(), FixtureLLM())
                check(False, "")
            except ValueError as e:
                check("KNOWLEDGE" in str(e), "public calls without approved cards: the server does not start")
        check(not load_settings(Path("__none__")).public_calls, "PUBLIC_CALLS is off unless it is set")
        check(load_settings(Path("__none__")).public_calls_a_day == 3, "three calls a day, as the page says, unless PUBLIC_CALLS_A_DAY is set")
    finally:
        server_mod.log = old


def unheard() -> None:
    """He speaks on before the first sound: that answer was never given, so the next one is whole, with the telephone number."""
    c, v, visit, conv, stt = talk()
    conv.on_message({"type": "hello", "avatar": "eitan"})
    until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome is spoken")
    for ev in ("started", "ended"):
        conv.on_playback({"event": ev, "turn_id": conv.turn.turn_id})
    stt.transcribe = lambda *a, **k: Transcript("The box of Corvane arrived damaged.", avg_logprob=-0.1)
    said = []
    for _ in range(2):
        conv.vad.utt_voiced = 0
        conv.start_turn(np.full(32000, 0.1, np.float32), now(), 1500)
        turn = conv.turn
        until(lambda: turn.audio_done, "the answer to the complaint is made")
        said.append(" ".join(turn.spoken_text))
        conv.cancel_turn(notify=True, reason="barge_in")
    check(turn.m.get("outcome") == "merged_into_next" and all("one two three" in x and "directly" in x for x in said), "an answer that nobody heard is given again in full")


def the_welcome_letter_by_letter() -> None:
    """The welcome is said in the words of the clip that was made beside the call; the caption keeps them as they are written."""
    for avatar in ("eitan", "nancy"):
        c, v, visit, conv, stt = talk(avatar=avatar)
        conv.on_message({"type": "hello", "avatar": avatar})
        until(lambda: conv.turn is not None and conv.turn.audio_done, "the welcome is spoken")
        said = [m["text"] for m in kinds(conv, "caption") if m["speaker"] == "avatar"][-1]
        check("SPM" in said and "S P M" not in said, f"{avatar}: the caption says SPM")
        check("S P M" in " ".join(conv.turn.spoken_text), f"{avatar}: the voice says S P M, letter by letter")
        check(" ".join(conv.turn.spoken_text) == clean_for_speech(spoken(said)), f"{avatar}: in the words of the clip that lies ready (voices.Voiced.lay_ready)")


def main() -> int:
    for part in (the_welcome_letter_by_letter, unheard, limits, midnight, cookies, queue, nobody_knows_the_address, one_address, unused_places, private_files, kept, the_clock, page_numbers, not_cut, over_the_wire):
        part()
    print(f"\n{PASSED} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
