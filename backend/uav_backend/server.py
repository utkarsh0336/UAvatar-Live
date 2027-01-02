"""UAvatar-Live voice-preview backend: `python -m uav_backend.server` from backend/.

Serves GET /api/health and the WebSocket /ws on 127.0.0.1 only. Models load once at startup.
"""
from __future__ import annotations

import argparse
import http.client
import io
import ipaddress
import json
import mimetypes
import socket
import sys
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import seeing_models
from .access import AccessGate
from .config import load_settings
from .conversation import Conversation
from .llm import make_llm
from .speech import KokoroTTS, WhisperSTT
from .video_replies import BoundedRenderer, ClipStore, FixtureClipRenderer
from .ws import WebSocket, accept_key

HEAD_S = 15         # so long the head of a request may take from its first byte, and a new line until that byte
BODY_S = 15         # and its body after it (an access code, a question to Sofia)
IDLE_S = 150        # a line that waits for its next request; longer than the 2 minutes of Caddy, so that the proxy lets go first
MAX_HEAD = 32768    # bytes
PER_ADDRESS = 64    # lines at the same time from one address: a page loads many files at once, and an office shares one address
LINES = 160         # in all; each one is a thread, and the container may have 256 of them (pids_limit in compose.yml)
ALLOWED_ORIGINS = {"http://127.0.0.1:5173", "http://localhost:5173"}


SPANISH = {"f": "ef_dora", "m": "em_alex"}  # voices of Kokoro, for the women and the men among the avatars; until the owner chooses (2 January 2027)


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class App:
    def __init__(self, settings, stt=None, tts=None, llm=None):
        self.settings = settings
        if settings.llm_provider in {"sales-pilot-local", "groq-sales-local", "groq-sales"}:
            from .sales_pilot import validate_hosted_sales, validate_local_settings
            (validate_hosted_sales if settings.llm_provider == "groq-sales" else validate_local_settings)(settings)
            if stt is None and not all((Path(settings.whisper_model_dir) / name).is_file()
                                       for name in ("model.bin", "config.json", "tokenizer.json")):
                raise ValueError("sales-pilot-local needs installed Whisper files; no automatic downloads")
            if tts is None and not all(Path(name).is_file() for name in (settings.kokoro_model, settings.kokoro_voices)):
                raise ValueError("sales-pilot-local needs installed Kokoro model and voice files")
        t0 = time.perf_counter()
        self.stt = stt or WhisperSTT(settings.whisper_model_dir, settings.whisper_device, settings.whisper_compute_type)
        if stt is None and "languages" in settings.interaction:
            from .speech import both_languages
            self.stt = both_languages(self.stt, settings.whisper_languages_dir, log)
        self.tts = tts or KokoroTTS(settings.kokoro_model, settings.kokoro_voices, settings.kokoro_voice,
                                    settings.kokoro_speed)
        for m in (self.stt, self.tts):
            if hasattr(m, "warm"):
                m.warm()
        self.llm = llm or make_llm(settings)
        if (settings.llm_provider in {"sales-pilot-local", "groq-sales-local", "groq-sales"}
                and settings.sales_pilot_prewarm and tts is None):
            from .sales_pilot import AVATAR_DEFINITION, PilotSpeechCache, QUICK_FACTS
            from .sales_grounded import PREWARM
            from .sales_flow import PREWARM_TEXTS
            from .sales_coaching import FUNNEL, SKILLS, PRACTICE_CLARIFY, PRACTICE_REPLIES
            local_groq = settings.sales_pipeline
            # The welcome and small talk first: right after a deploy the cache is still filling.
            replies = (*PREWARM_TEXTS, *QUICK_FACTS.values(), AVATAR_DEFINITION, *(a.text for a in PREWARM),
                       FUNNEL, *(skill.reply for skill in SKILLS), PRACTICE_CLARIFY,
                       *PRACTICE_REPLIES.values()) if local_groq else None
            self.tts = PilotSpeechCache(self.tts, replies, whole_reply=local_groq,
                                        background=settings.hosted, log=log)
        self.load_s = time.perf_counter() - t0
        self.active = 0
        warm_every = float(os.environ.get("SPEECH_KEEP_WARM_S", "180"))
        if warm_every > 0:
            threading.Thread(target=self._keep_warm, args=(warm_every,), daemon=True, name="speech-keep-warm").start()
        self.lock = threading.Lock()
        self.clips = ClipStore()
        inner = make_video_renderer(settings)
        self.video_renderer = BoundedRenderer(inner, 1, settings.video_max_waiting) if inner else None
        hashes = [h for h in settings.access_code_hashes.split(",") if h.strip()]
        self.gate = AccessGate(hashes, settings.session_secret, secure_cookie=settings.hosted,
                               invites_file=os.environ.get("ACCESS_INVITES_FILE", ""))
        if os.environ.get("ACCESS_OPEN", "") == "1":  # owner decision: anyone with the link may call (GPU caps still apply)
            self.gate.required = False
            log("access: OPEN (ACCESS_OPEN=1), no invite code required")
        from .live_provider import make_live_provider
        self.live_provider = make_live_provider(settings, log=log)
        from .sales import SalesSessionStore
        self.sales_store = SalesSessionStore()  # in memory only: reconnect of the same call (SALES_NANCY=1)
        self.profiles, self.packs, self.voices, self.learned = {}, {}, {}, None
        if settings.knowledge:
            self.stt.one_try = True  # an unsure line is asked again, never tried several times
            from .brain import packs_from
            from .profiles import load
            self.profiles, self.packs = load(), {p.name: p for p in packs_from(settings)}
            log("knowledge: " + ", ".join(f"{n} with {len(p.cards)} approved cards" for n, p in self.packs.items()) + f"; avatars: {', '.join(self.profiles)}")
            from .learned import Learned
            self.learned = Learned.load(settings.knowledge_dir, list(self.packs.values()))
            if self.learned:
                log(f"knowledge: which of {sum(len(p.talks.all) for p in self.packs.values())} prepared answers is meant was learned from the ways of asking")
        self.visitors = None
        if settings.public_calls:
            if not self.packs:
                raise ValueError("PUBLIC_CALLS=1 needs KNOWLEDGE: a visitor hears approved cards only")
            if self.gate.required:
                log("public calls: OFF, because an access code is required (ACCESS_OPEN=1 opens the calls)")
            else:
                from .visitors import Visitors
                self.visitors = Visitors(self.gate.key, settings.max_calls, settings.public_call_s, settings.visitors_file, settings.hosted,
                                         per_day=settings.public_calls_a_day, gap_s=settings.public_gap_s, log=log)
                log(f"public calls: ON, {settings.public_call_s} s each")
                threading.Thread(target=self._sweep_visitors, daemon=True, name="visitors-day").start()
                if settings.hosted and not settings.trust_proxy:
                    log("public calls: TRUST_PROXY is off, so all visitors count as one address")
        from .costs import Costs, where
        self.costs = None
        if file := where(settings):
            self.costs = Costs(file, getattr(getattr(self.live_provider, "m", None), "ledger", None), log=log)
            if self.visitors:
                self.visitors.count = self.costs.count
            self.costs.run()
        elif settings.public_calls or settings.live_gpu in ("runpod", "modal"):
            log("costs: no log is kept (COSTS_FILE)")
        if settings.sales_nancy:
            log("sales: Sales Nancy instructions ON (SALES_NANCY=1)")
        self.hms: dict[str, bytes] = {}  # UAV_INTERACTION with `pause`: the small "hmm" of each avatar, in his own voice
        for avatar in self.profiles if self.packs else ():  # their voices lay the first sentences ready before anybody calls
            self.brain_for(avatar)
        if settings.interaction:
            log(f"interaction: {', '.join(settings.interaction)}" + ("" if self.packs else ", but OFF: it needs KNOWLEDGE"))
        if "pause" in settings.interaction and self.packs:
            threading.Thread(target=self._make_hms, daemon=True, name="hm").start()

    def brain_for(self, avatar):
        """The core and the voice of the avatar that the page named; None while KNOWLEDGE is off. An unknown name gets the first avatar of the page, Nancy."""
        if not self.packs:
            return None
        from .brain import Brain, spoken
        from .speech import clean_for_speech
        from .voice_choice import choose
        profile = self.profiles.get(avatar if isinstance(avatar, str) else "") or self.profiles.get("nancy") or next(iter(self.profiles.values()))
        brain = Brain(profile, [self.packs[n] for n in profile.knowledge if n in self.packs], topics=self.settings.brain_topics, learned=self.learned, parts=self.settings.interaction)
        with self.lock:
            of = profile.id if profile.id in self.settings.voices else profile.voice
            voice = self.voices.get(of)
            if voice is None:
                voice = self.voices[of] = choose(self.settings, profile, getattr(self.tts, "tts", self.tts), frozenset(clean_for_speech(spoken(s)) for p in self.packs.values() for s in p.lines()), log)
        voice.lay_ready(brain.fixed_lines(), brain.likely)
        return brain, voice

    def voice_in(self, avatar: str, tongue: str):
        """Who speaks Hebrew or Spanish for this avatar. Kokoro has Spanish voices and no Hebrew one; a voice of many languages (expressive.py) says itself what it can. None: nobody here."""
        profile = self.profiles.get(avatar)
        own = self.voices.get(avatar if avatar in self.settings.voices else getattr(profile, "voice", ""))
        if tongue in getattr(getattr(own, "program", None), "languages", ()):
            return own
        tts = getattr(self.tts, "tts", self.tts)
        name = SPANISH.get(profile.voice[1:2]) if profile and tongue == "es" else None
        if name is None or not hasattr(tts, "k") or name not in tts.k.get_voices():
            return None
        with self.lock:
            if name not in self.voices:
                from .voices import Voiced
                self.voices[name] = Voiced(tts, name)
        return self.voices[name]

    def _make_hms(self) -> None:
        """Before the first call, and only then: in a call it would be too late."""
        from .interaction import hm_sound
        for avatar in self.profiles:
            try:
                for name, body in hm_sound(avatar, self.brain_for(avatar)[1]):
                    self.hms[name] = body
            except Exception as exc:  # noqa: BLE001  without it he is only silent
                log(f"interaction: no hmm for {avatar} ({type(exc).__name__})")

    def _sweep_visitors(self) -> None:
        """At midnight the hashes of the day go, also when nobody visits."""
        while True:
            time.sleep(60)
            self.visitors.tick()

    def _keep_warm(self, every: float) -> None:
        """After hours idle the first reply took 10 s (STT 1.8 s, TTS 6.6 s on the VPS, 2026-12-23).
        Re-run the speech models every few minutes, only while no call is active."""
        while True:
            time.sleep(every)
            if self.active:
                continue
            for model in (self.stt, getattr(self.tts, "tts", self.tts)):
                try:
                    if hasattr(model, "warm"):
                        model.warm()
                except Exception as exc:  # noqa: BLE001 - warming is best effort, never fatal
                    log(f"keep-warm: {type(exc).__name__}")


def make_video_renderer(settings):
    kind = settings.video_renderer
    if kind == "fixture":
        fail = {int(x) for x in settings.fixture_fail_turns.split(",") if x.strip()}
        return FixtureClipRenderer(Path(settings.presenter_image), settings.fixture_render_delay_s, fail_turns=fail)
    if kind == "infinitetalk":
        from .infinitetalk_remote import InfiniteTalkRemoteRenderer, SshPod
        if not settings.it_ssh_host:
            raise SystemExit("VIDEO_RENDERER=infinitetalk needs IT_SSH_HOST and IT_SSH_PORT (the test pod's SSH).")
        pod = SshPod(settings.it_ssh_host, settings.it_ssh_port, Path(settings.it_ssh_key),
                     Path(settings.it_known_hosts), settings.it_remote_root)
        return InfiniteTalkRemoteRenderer(pod, log=log)
    return None


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "microphone=(self), camera=(self), geolocation=()",
}


class HeadTooBig(http.client.HTTPException):  # http.server answers this kind with 431 while it reads the headers
    pass


class Line(io.RawIOBase):
    """What comes in on one connection. While `until` is set, a read waits no longer than that; `room` is what the head may still bring.
    A call and the queue read without both."""

    def __init__(self, sock: socket.socket):
        self.sock, self.until, self.room = sock, None, None

    def readable(self) -> bool:
        return True

    def within(self, seconds: float | None, room: int | None = None) -> None:
        self.until, self.room = None if seconds is None else time.monotonic() + seconds, room

    def readinto(self, b) -> int:
        if self.room is not None and self.room <= 0:
            raise HeadTooBig("head")
        if self.until is None:
            n = self.sock.recv_into(b)
        else:
            left = self.until - time.monotonic()
            if left <= 0:
                raise TimeoutError("the request takes too long")
            self.sock.settimeout(left)
            try:
                n = self.sock.recv_into(b)
            finally:
                self.sock.settimeout(None)  # an answer that is taken slowly is no fault
        if self.room is not None:
            self.room -= n
        return n


INSIDE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "fc00::/7", "::1/128")]


def inside(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.strip().split("%")[0])
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip in n for n in INSIDE if n.version == ip.version)


class Door:
    """How many lines are open, in all and for each address."""

    def __init__(self):
        self.lock, self.lines, self.by = threading.Lock(), 0, {}

    def line(self) -> bool:
        with self.lock:
            if self.lines >= LINES:
                return False
            self.lines += 1
            return True

    def line_gone(self) -> None:
        with self.lock:
            self.lines -= 1

    def enter(self, address: str) -> bool:
        with self.lock:
            if self.by.get(address, 0) >= PER_ADDRESS:
                return False
            self.by[address] = self.by.get(address, 0) + 1
            return True

    def leave(self, address: str) -> None:
        with self.lock:
            self.by[address] -= 1
            if not self.by[address]:
                del self.by[address]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # the 5 of socketserver turned visitors away when some 60 came in the same moment (Windows: refused, or 2 s late)

    def __init__(self, *a, by_line: bool = True):
        self.door, self.by_line = Door(), by_line  # by_line: the address of the line counts; behind the proxy each request names its own
        super().__init__(*a)

    def process_request(self, request, client_address):
        if not self.door.line():
            return self.shutdown_request(request)
        if self.by_line and not self.door.enter(client_address[0]):
            self.door.line_gone()
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:  # no thread could start
            self._gone(client_address)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._gone(client_address)

    def _gone(self, client_address) -> None:
        self.door.line_gone()
        if self.by_line:
            self.door.leave(client_address[0])


def make_handler(app: App, extra_origins: set[str]):
    settings = app.settings
    public = {o.strip().rstrip("/") for o in settings.public_origins.split(",") if o.strip()}
    origins = (set() if settings.hosted else ALLOWED_ORIGINS) | public | extra_origins
    static_root = Path(settings.static_dir).resolve() if settings.static_dir else None
    media_root = Path(settings.media_dir).resolve() if settings.media_dir else None

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            self.rfile.close()
            self.line, self.fresh = Line(self.connection), True
            self.rfile = io.BufferedReader(self.line)

        def handle_one_request(self):
            self.entered = None
            self.requestline = self.request_version = self.command = ""
            try:
                self.line.within(HEAD_S if self.fresh else IDLE_S)
                self.fresh = False
                if not self.rfile.peek(1):
                    self.close_connection = True
                    return
                self.line.within(HEAD_S, MAX_HEAD)
                super().handle_one_request()
            except HeadTooBig:  # already in its first line
                self.close_connection = True
                self.send_error(431)
            except (TimeoutError, ConnectionError):
                self.close_connection = True
            finally:
                if self.entered is not None:
                    self.server.door.leave(self.entered)

        def parse_request(self) -> bool:
            """The head is here: from now on the body has its time, and behind the proxy the visitor is known."""
            if not super().parse_request():
                return False
            self.line.within(BODY_S)
            if settings.trust_proxy:
                address = self._visitor()
                if address and not self.server.door.enter(address):
                    self.close_connection = True
                    self._json(503, {"error": "too many connections"})
                    return False
                self.entered = address or None
            return True

        def log_message(self, fmt, *args):  # quiet default access log (no query strings or headers)
            pass

        def _json(self, code: int, obj: dict, cookie: str | None = None) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self._body(body)

        def _client(self) -> str:
            if settings.trust_proxy:
                fwd = self.headers.get("X-Forwarded-For", "")
                if fwd:
                    return fwd.split(",")[-1].strip()  # the address our own edge proxy appended
            return self.client_address[0]

        def _visitor(self) -> str:
            """The visitor's own address, or "" when a second proxy stands in front: then everybody comes from its address inside the network, and a limit for it would hold for all."""
            client = self._client()
            return "" if settings.trust_proxy and inside(client) else client

        def _allowed(self) -> bool:
            return app.gate.allowed(self.headers.get("Cookie"))

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/health":
                if settings.hosted:  # no configuration details on a public host
                    return self._json(200, {"ok": True, "active_calls": app.active})
                return self._json(200, {"ok": True, "load_s": round(app.load_s, 1), "active_calls": app.active,
                                        **app.settings.describe()})
            if path == "/api/local-pilot/portrait.png":
                if (settings.host not in {"127.0.0.1", "localhost"}
                        or settings.deploy_mode != "local" or settings.llm_provider != "groq-sales-local"
                        or not self._allowed()):
                    return self._json(404, {"error": "not found"})
                portrait = Path(settings.presenter_image)
                try:
                    if portrait.suffix.lower() != ".png" or not 0 < portrait.stat().st_size <= 8_000_000:
                        return self._json(404, {"error": "not found"})
                    body = portrait.read_bytes()
                except OSError:
                    return self._json(404, {"error": "not found"})
                if not body.startswith(bytes.fromhex("89504e470d0a1a0a")):
                    return self._json(404, {"error": "not found"})
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "private, no-store")
                for key, value in SECURITY_HEADERS.items():
                    self.send_header(key, value)
                self.end_headers()
                return self._body(body)
            if path == "/api/access":
                public, cookie, video = {}, None, app.live_provider is not None
                if v := getattr(app, "visitors", None):
                    from .live_provider import on_the_card, video_for
                    from .language import LANGUAGES
                    from .visitors import contact_lines, video_full
                    video = video and not video_full(app.live_provider)
                    browser = v.browser(self.headers.get("Cookie"))
                    cookie = v.cookie(browser)
                    no = v.refusal(browser, v.address(self._visitor())) if browser else None
                    if no and no.code == "day":  # the page asks here before a call, so a visitor without calls left is not seen later
                        v.refused(v.address(self._visitor()), no)
                    public = {"public_calls": {"avatars": list(app.profiles), "video": video_for(app.live_provider, list(app.profiles)) if video else [], "call_s": v.call_s, "contact": contact_lines(app.packs.values()),
                                               **({"sees": True} if settings.sees and seeing_models.ready() else {}),  # the page may ask the visitor whether his browser may look (seeing.py)
                                               **({"languages": list(LANGUAGES)} if "languages" in settings.interaction else {}),  # the sheet asks in which one the call begins
                                               "rented_gpu": video and settings.live_gpu in ("runpod", "modal") and on_the_card()["ear"],  # the sheet says where the voice goes
                                               "refused": no.told() if no else None}}
                return self._json(200, {"required": app.gate.required, "ok": self._allowed(),
                                        "video_replies": app.video_renderer is not None,
                                        "live_video": video,
                                        **({"local_video_rehearsal": True}
                                           if getattr(app.live_provider, "name", "") == "local-fixture" else {}),
                                        "calls_available": app.active < settings.max_calls, **public}, cookie=cookie)
            if path == "/ws" or (path == "/ws/wait" and getattr(app, "visitors", None)):
                if not self._allowed():
                    return self._json(401, {"error": "access code required"})
                return self._websocket()
            if path.startswith("/api/clip/") and path.endswith(".mp4"):
                if not self._allowed():
                    return self._json(401, {"error": "access code required"})
                return self._clip(path[len("/api/clip/"):-len(".mp4")],
                                  app.gate.session_id(self.headers.get("Cookie")))
            if path.startswith("/api/seeing/") and settings.sees and self._allowed() and (body := seeing_models.read(path[len("/api/seeing/"):])):
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "private, max-age=86400")
                for key, value in SECURITY_HEADERS.items():
                    self.send_header(key, value)
                self.end_headers()
                return self._body(body)
            if path.startswith("/api/hm/") and self._allowed() and (body := app.hms.get(path[len("/api/hm/"):].removesuffix(".wav"))):
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "private, max-age=3600")
                for key, value in SECURITY_HEADERS.items():
                    self.send_header(key, value)
                self.end_headers()
                return self._body(body)
            if path.startswith("/api/"):
                return self._json(404, {"error": "not found"})
            if media_root and path.startswith("/local-media/") and not path.startswith("/local-media/sofia/"):  # her face is part of the built website
                return self._file(media_root, path[len("/local-media/"):], fallback=None)
            if static_root:
                return self._file(static_root, path.lstrip("/"), fallback="index.html")
            self._json(404, {"error": "not found"})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/sofia/ask":
                from .sofia_live import handle
                preview = {"http://127.0.0.1:5290", "http://localhost:5290"}
                return handle(self, app, origins if settings.hosted else origins | preview)
            if path != "/api/access":
                return self._json(404, {"error": "not found"})
            origin = self.headers.get("Origin", "")
            if origin and origin not in origins:
                return self._json(403, {"error": "origin not allowed"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = 0
            if n <= 0 or n > 2048:
                return self._json(400, {"error": "bad request"})
            client = self._client()
            if app.gate.limited(client):
                return self._json(429, {"error": "too many attempts, try again in 10 minutes"})
            try:
                code = str(json.loads(self.rfile.read(n)).get("code", ""))
            except (ValueError, AttributeError):
                return self._json(400, {"error": "bad request"})
            if not app.gate.required:
                return self._json(200, {"ok": True})
            inv = app.gate.admit(code, client)
            if inv is not None:
                log(f"access granted{' (invitation ' + inv + ')' if inv else ''}")
                return self._json(200, {"ok": True}, cookie=app.gate.issue(inv))
            log("access refused (wrong code)")
            return self._json(401, {"error": "wrong access code"})

        def _file(self, root: Path, rel: str, fallback: str | None):
            target = (root / rel).resolve() if rel else root / (fallback or "")
            if root not in target.parents and target != root:
                return self._json(404, {"error": "not found"})
            if not target.is_file():
                if fallback is None or "." in rel.rsplit("/", 1)[-1]:
                    return self._json(404, {"error": "not found"})
                target = root / fallback  # single-page app route
            body = target.read_bytes()
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            hashed = "/assets/" in target.as_posix()
            self.send_header("Cache-Control", "public, max-age=31536000, immutable" if hashed else "no-cache")
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            self._body(body)

        def do_HEAD(self):  # monitors and link checkers: headers of the GET answer, no body
            self._head = True
            try:
                self.do_GET()
            finally:
                self._head = False

        def _body(self, data: bytes) -> None:
            if not getattr(self, "_head", False):
                self.wfile.write(data)

        def _clip(self, token: str, owner: str | None):
            path = app.clips.get(token, owner)
            if not path or not path.is_file():
                return self._json(404, {"error": "not found"})
            size = path.stat().st_size
            start, end = 0, size - 1
            rng = self.headers.get("Range", "")
            if rng.startswith("bytes="):
                a, _, b = rng[6:].split(",")[0].partition("-")
                try:
                    if a:
                        start = int(a)
                        end = min(int(b), size - 1) if b else size - 1
                    elif b:
                        start = max(0, size - int(b))
                except ValueError:
                    start, end = 0, size - 1
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if getattr(self, "_head", False):
                return
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                try:
                    while left > 0:
                        b = f.read(min(1 << 16, left))
                        if not b:
                            break
                        self.wfile.write(b)
                        left -= len(b)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

        def _upgrade(self, key: str) -> None:
            self.send_response(101, "Switching Protocols")
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept_key(key))
            self.end_headers()
            self.wfile.flush()
            self.line.within(None)
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def _websocket(self):
            origin = self.headers.get("Origin", "")
            if origin and origin not in origins:
                return self._json(403, {"error": "origin not allowed"})
            key = self.headers.get("Sec-WebSocket-Key")
            if self.headers.get("Upgrade", "").lower() != "websocket" or not key:
                return self._json(400, {"error": "expected websocket upgrade"})
            visit = conv = timer = None
            full = ""
            if v := getattr(app, "visitors", None):
                from .visitors import Refusal, Visit, full_by, wait_in_queue
                browser, address = v.browser(self.headers.get("Cookie")), v.address(self._visitor())
                if self.path.split("?", 1)[0] == "/ws/wait":
                    self._upgrade(key)
                    self.close_connection = True
                    return wait_in_queue(v, WebSocket(self.connection, self.rfile), self.connection, browser, address)
                place = v.claim(browser, address)
                if isinstance(place, Refusal):
                    v.refused(address, place)
                    return self._json(409, {"error": "this call cannot start now", **place.told()})
                visit = Visit(v, place)
            with app.lock:
                if visit is None and app.active >= settings.max_calls:
                    return self._json(409, {"error": "a call is already active"})
                app.active += 1
            try:  # from here on the place is given back, whatever breaks
                full = full_by(app.live_provider) if visit else ""
                self._upgrade(key)
                ws = WebSocket(self.connection, self.rfile)
                log("call started")
                conn = self.connection

                def _limit():
                    log(f"call reached MAX_CALL_S={settings.max_call_s}; closing")
                    ws.close(1008)
                    try:
                        conn.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

                timer = threading.Timer(settings.max_call_s, _limit)
                timer.daemon = True
                timer.start()
                conv = Conversation(ws, app.stt.call() if hasattr(app.stt, "call") else app.stt, app.tts, app.llm, app.settings, log=log,
                                    video_renderer=app.video_renderer, clips=app.clips,
                                    presenter=Path(app.settings.presenter_image),
                                    video_dir=Path(app.settings.video_out_dir),
                                    owner=app.gate.session_id(self.headers.get("Cookie")),
                                    live_provider=app.live_provider, sales_store=app.sales_store, brain_for=app.brain_for, visit=visit,
                                    hms={name: f"/api/hm/{name}.wav" for name in list(app.hms)}, voice_in=app.voice_in)
                if visit:
                    visit.run(conv, conn)
                conv.run()
                log("call ended")
            finally:
                if timer:
                    timer.cancel()
                if visit:
                    app.visitors.done(visit.place)
                if conv and getattr(app, "costs", None) and (visit is None or visit.place.began is not None):
                    app.costs.call(conv.video_s, conv.pictures_s, conv.asked, full)
                with app.lock:
                    app.active -= 1
                self.close_connection = True

    return Handler


def serve(settings, app: App | None = None, extra_origins: set[str] | None = None) -> ThreadingHTTPServer:
    app = app or App(settings)
    srv = Server((settings.host, settings.port), make_handler(app, extra_origins or set()), by_line=not settings.trust_proxy)
    srv.app = app  # type: ignore[attr-defined]
    return srv


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="UAvatar-Live voice-preview backend")
    ap.add_argument("--env-file", type=Path, default=None, help="default: backend/.env")
    ap.add_argument("--llm", choices=["groq", "fixture", "sales-pilot-local", "groq-sales-local", "groq-sales"], default=None, help="override LLM_PROVIDER")
    ap.add_argument("--video-renderer", choices=["none", "fixture", "infinitetalk"], default=None,
                    help="override VIDEO_RENDERER (video replies mode)")
    args = ap.parse_args(argv)
    settings = load_settings(args.env_file)
    if args.llm:
        settings.llm_provider = args.llm
    if args.video_renderer:
        settings.video_renderer = args.video_renderer
    if settings.llm_provider in {"sales-pilot-local", "groq-sales-local"}:
        from .sales_pilot import validate_local_settings
        try:
            validate_local_settings(settings)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    if settings.hosted:
        missing = [k for k, ok in (("ACCESS_CODE_HASHES or ACCESS_INVITES_FILE",
                                             settings.access_code_hashes.strip() or os.environ.get("ACCESS_INVITES_FILE", "")
                                             or os.environ.get("ACCESS_OPEN", "") == "1"),
                                   ("SESSION_SECRET", len(settings.session_secret) >= 32),
                                   ("PUBLIC_ORIGINS", settings.public_origins.strip()),
                                   ("STATIC_DIR", settings.static_dir and Path(settings.static_dir, "index.html").is_file()))
                   if not ok]
        if missing:
            print("DEPLOY_MODE=hosted needs: " + ", ".join(missing) + " (SESSION_SECRET: 32+ characters).",
                  file=sys.stderr)
            return 2
    elif settings.host not in ("127.0.0.1", "localhost"):
        print("Refusing to bind outside localhost in the voice preview (set DEPLOY_MODE=hosted).", file=sys.stderr)
        return 2
    if settings.llm_provider == "groq" and not settings.groq_key_configured:
        print(f"GROQ_API_KEY is not set in {settings.env_path}. Add it, or run with --llm fixture.", file=sys.stderr)
        return 2
    log("loading models: " + json.dumps(settings.describe()))
    srv = serve(settings)
    if settings.sofia_live and settings.knowledge:  # before the first page asks: it waits 2.5 s, and without an answer she has no cards in that talk
        from .sofia_live import service_of
        log("sofia: " + service_of(srv.app).begin())
    log(f"ready on http://{settings.host}:{settings.port} (models loaded in {srv.app.load_s:.1f}s)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
