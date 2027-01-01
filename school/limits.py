"""How much a call may send: one limit at the door, before anything is read.

Every call may send at most MOST_BYTES (JSON, a short recording). A call that takes files says how much it takes:

    @router.post("/files")
    @takes_files(megabytes=30)
    async def files(files: list[UploadFile] = File(...), me: Person = need(*EVERYONE)): ...

A larger body is refused with 413 at once when its Content-Length says so, else as soon as it grows beyond the limit while it streams.
For a call that takes files the person must be signed in before a single byte is read (401); the rights are checked by the call itself.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

import re
import anyio
from starlette.exceptions import HTTPException
from starlette.requests import Request

from .people import WAYS
from .problems import Refused

# What a module looks at before anything else happens with a request, for every address of the service, also one that does not exist: it gives back the refusal,
# or None. Module 11 finds a key for other programs that somebody wrote into an address. It runs with every call, so it is quick; for the database it takes a thread.
LOOKS: list[Callable[[Request], Awaitable[Refused | None]]] = []

MOST_BYTES = 1024 * 1024  # 1 MB: every call that takes no files


def takes_files(megabytes: int) -> Callable:
    """This call takes files, up to so many megabytes in one call (all files together; 1 MB = 1024 × 1024 bytes, as on the pages)."""

    def mark(endpoint: Callable) -> Callable:
        endpoint.most_bytes = megabytes * 1024 * 1024 + MOST_BYTES  # the files, and 1 MB for the form around them
        return endpoint

    return mark


class TooLarge(HTTPException):
    """Raised before or while the body streams; it passes through the reading of a form and becomes the answer 413."""

    def __init__(self, most: int) -> None:
        super().__init__(413)
        self.most = most


class NotSignedIn(HTTPException):
    def __init__(self) -> None:
        super().__init__(401)


class TurnedAway(HTTPException):
    """A way of signing in that knows this person said no: the school is stopped, the account is locked. The same answer as without files, and no byte is read."""

    def __init__(self, no: Refused) -> None:
        super().__init__(no.status)
        self.no = no


def too_large(most: int) -> Refused:
    files = most - MOST_BYTES if most > MOST_BYTES else most  # what the call declared
    return Refused(413, f"This is more than {files / 1024 / 1024:g} MB at once.", "Send fewer or smaller files.", code="body_too_large")


class BodyLimit:
    """The door for the bodies of all calls (ASGI). It waits until the call asks for its first byte: then the route is known
    (scope["endpoint"]), and its limit, before a byte is read."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        most, got = 0, 0

        async def counted():
            nonlocal most, got
            if not most:
                most = getattr(scope.get("endpoint"), "most_bytes", MOST_BYTES)
                said = dict(scope["headers"]).get(b"content-length", b"0")
                if not said.isdigit() or int(said) > most:
                    raise TooLarge(most)
                if most > MOST_BYTES and not await anyio.to_thread.run_sync(_someone, Request(scope)):
                    raise NotSignedIn()
            message = await receive()
            got += len(message.get("body", b""))
            if got > most:
                raise TooLarge(most)
            return message

        await self.app(scope, counted, send)


def _someone(request: Request) -> bool:
    try:
        return any(way(request) for way in WAYS)
    except Refused as no:  # raised as it is, FastAPI would take it for a body that cannot be read
        raise TurnedAway(no) from None


# Calls that another website may send a form to (Moodle, school/modules/links/lti.py): each checks for itself who sends it. A module adds the pattern of its address; nothing else in the service is open to a strange page.
FROM_OUTSIDE: list[re.Pattern[str]] = []
