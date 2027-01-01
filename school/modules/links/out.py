"""The one door through which this module asks another program. An address comes from a person or from another program, so it is never trusted:

- only https, and only addresses that everybody on the internet can reach: never this computer, the school's own network, a link-local address (where clouds keep their keys)
  or anything that only leads there (an IPv4 address inside an IPv6 one). The name is looked up once, and the line goes to exactly the address that was checked: a name that
  leads somewhere else a moment later changes nothing.
- no redirect is followed, no proxy of the surroundings is used, nothing is unpacked on the way;
- an answer has an end: so many bytes, so many seconds altogether, however slowly it comes;
- nothing of an address behind the name, of a header or of a body goes into a log or into a fault: there lie keys and names of students.

On a PC in practice mode there is one more place: this computer itself, without https, where the practice programs stand (stands.py, and the small servers of the tests).
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import re
import socket
import ssl
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlencode, urlsplit

from school.settings import practice

MOST = 8 * 1024 * 1024  # bytes of one answer
SECONDS = 20.0  # for one question and its answer
LONGEST = 2000  # signs of an address
HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
HERE = frozenset({"127.0.0.1", "localhost"})
log = logging.getLogger("school.links")


class NoAnswer(Exception):
    """It did not work, and why, in one word for our pages (`links.no.<code>`). Never what stood in the question or in the answer."""

    def __init__(self, code: str, status: int = 0) -> None:
        super().__init__(f"{code} {status}" if status else code)
        self.code, self.status = code, status


@dataclass(frozen=True)
class Answer:
    status: int
    body: bytes = field(repr=False)
    headers: dict[str, str] = field(repr=False)

    def json(self) -> object:
        try:
            return json.loads(self.body.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise NoAnswer("not_json") from None


def here(host: str) -> bool:
    """Is this our own PC in practice mode?"""
    return practice() and host in HERE


def tidy(address: str) -> str:
    """An address that somebody typed, or NoAnswer with what is wrong with it. Nothing is looked up yet."""
    address = address.strip()
    try:
        parts = urlsplit(address)
        port, host = parts.port, (parts.hostname or "").rstrip(".")
    except ValueError:
        raise NoAnswer("bad_address") from None
    if not address.isascii() or not address.isprintable() or " " in address or "\\" in address or len(address) > LONGEST or parts.username is not None or parts.password is not None or parts.fragment:
        raise NoAnswer("bad_address")
    if here(host):
        if parts.scheme not in ("http", "https"):
            raise NoAnswer("bad_address")
        return address
    if parts.scheme != "https":
        raise NoAnswer("no_https")
    if not HOST.fullmatch(host):  # also a bare number such as 10.0.0.1, 0x7f000001 or [::1]: a program of a school has a name
        raise NoAnswer("bad_address")
    if port is not None and port != 443 and port < 1024:
        raise NoAnswer("bad_address")
    return address


def here_address(address: str) -> bool:
    """An address of a practice program on this computer."""
    return here(urlsplit(address).hostname or "")


def origin(address: str) -> str:
    parts = urlsplit(address)
    return f"{parts.scheme}://{(parts.hostname or '').rstrip('.')}:{parts.port or (443 if parts.scheme == 'https' else 80)}"


def open_to_all(address: str) -> bool:
    """Can everybody on the internet reach this number? Also looks at what is hidden inside an IPv6 address."""
    try:
        ip = ipaddress.ip_address(address.partition("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        inside = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inside is None and (ip in ipaddress.ip_network("64:ff9b::/96") or int(ip) >> 32 == 0):
            inside = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if ip in ipaddress.ip_network("64:ff9b:1::/48"):
            return False
        if inside is not None:
            return open_to_all(str(inside))
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def places(host: str, port: int) -> list[tuple[int, str]]:
    """Where this name leads: every number has to be one that we may ask, else none of them is."""
    try:
        found = list(dict.fromkeys((family, where[0]) for family, _, _, _, where in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        raise NoAnswer("no_such_name") from None
    allowed = (lambda a: ipaddress.ip_address(a).is_loopback) if here(host) else open_to_all
    if not found or not all(allowed(a) for _, a in found):
        raise NoAnswer("inside")
    return found[:3]


class _Line(http.client.HTTPConnection):
    """A line to a number that was checked, with the name of the server in its certificate checked as always."""

    def __init__(self, host: str, port: int, secure: bool, at: list[tuple[int, str]], end: float) -> None:
        super().__init__(host, port)
        self.default_port = 443 if secure else 80  # so that the header Host is written as everybody writes it
        self.secure, self.at, self.end = secure, at, end

    def connect(self) -> None:
        last: OSError | None = None
        for _, number in self.at:
            try:
                left = max(0.1, min(8.0, self.end - time.monotonic()))
                self.sock = socket.create_connection((number, self.port), left)
                break
            except OSError as e:
                last = e
        else:
            raise last or OSError()
        self.sock.settimeout(max(0.1, self.end - time.monotonic()))
        if self.secure:
            self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)


def ask(method: str, address: str, *, token: str = "", headers: dict[str, str] | None = None, form: dict[str, str] | None = None, body: object = None, kind: str = "application/json",
        most: int = MOST, seconds: float = SECONDS) -> Answer:
    """One question. `form`: fields as of a form; `body`: something for JSON. An answer that says no (4xx, 5xx) comes back as NoAnswer with its number."""
    address = tidy(address)
    parts, end = urlsplit(address), time.monotonic() + seconds
    host, secure = (parts.hostname or "").rstrip("."), parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    send = {"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": "UAvatar-school/1.0", "Connection": "close"} | (headers or {})
    if token:
        send["Authorization"] = f"Bearer {token}"
    content = None
    if form is not None:
        content, send["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif body is not None:
        content, send["Content-Type"] = json.dumps(body, ensure_ascii=False).encode(), kind
    if any("\r" in v or "\n" in v or not v.isascii() for v in send.values()):
        raise NoAnswer("bad_address")
    line = _Line(host, port, secure, places(host, port), end)
    late = threading.Event()

    def cut() -> None:  # an answer that comes one byte in a while would otherwise never end
        late.set()
        try:
            line.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    clock = threading.Timer(max(0.1, end - time.monotonic()), cut)
    clock.daemon = True
    clock.start()
    try:
        line.request(method, (parts.path or "/") + (f"?{parts.query}" if parts.query else ""), content, send)
        said = line.getresponse()
        status, got = said.status, {k.lower(): v for k, v in said.getheaders()}
        if 300 <= status < 400 and status != 304:
            raise NoAnswer("redirect", status)
        if (length := got.get("content-length", "")).isdigit() and int(length) > most:
            raise NoAnswer("too_large")
        if got.get("content-encoding", "identity").strip().lower() not in ("", "identity"):
            raise NoAnswer("strange")
        content = said.read(most + 1)
        if late.is_set():
            raise NoAnswer("too_slow")
        if len(content) > most:
            raise NoAnswer("too_large")
    except NoAnswer as no:
        log.warning("%s: %s", host, no)
        raise
    except ssl.SSLError:
        log.warning("%s: no safe line", host)
        raise NoAnswer("too_slow" if late.is_set() else "certificate") from None
    except (OSError, http.client.HTTPException, ValueError) as e:  # only the kind: the text may hold the address
        code = "too_slow" if late.is_set() or isinstance(e, TimeoutError) else "no_line"
        log.warning("%s: %s (%s)", host, code, type(e).__name__)
        raise NoAnswer(code) from None
    finally:
        clock.cancel()
        line.close()
    if status >= 400:
        log.warning("%s: said %s", host, status)
        raise NoAnswer({401: "not_let_in", 403: "not_allowed", 404: "not_there", 429: "too_often"}.get(status, "said_no"), status)
    return Answer(status, content, got)


def many(first: str, get: Callable[[str], tuple[list, str]], most: int) -> list:
    """Page after page, each from the same server as the first one: the next address comes from outside."""
    rows, address, seen = [], first, set()
    while address:
        if address in seen or origin(address) != origin(first):
            raise NoAnswer("strange")
        seen.add(address)
        some, address = get(address)
        rows += some
        if len(rows) > most or len(seen) > 2000:
            raise NoAnswer("too_many")
    return rows
