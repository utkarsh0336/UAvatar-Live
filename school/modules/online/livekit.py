"""LiveKit from its public protocol, without its program library: who may come into a room (a signed pass), and the calls that make and end rooms.

LiveKit is a server of our own that passes one picture on to many screens. It is not installed: docs/school/papers/ONLINE.md says what has to be loaded. Written from
memory of its public documents and tried only against the stand-in in tests/server.py; before the first real lesson both have to be compared with the version that is installed.

A pass is a JWT, signed with HS256. It names one person, one room and what this person may do there, and ends soon: it is needed only to come in. Rights that nobody
may ever have from here: to record, to see the list of rooms, to change a room. The pass of this service itself (`_own`) has one of them each time, for ten seconds.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, field

import httpx

TO_COME_IN = 90  # seconds: who is inside stays inside; LiveKit itself gives a fresh pass to whoever is connected
PATIENCE = 2.0  # seconds: a class never waits longer for the server
MOST_PEOPLE = 80  # in one room: a class of 30 with its screens, and some who come a second time
EMPTY = 300  # seconds until LiveKit itself ends a room that nobody is in: the last end, when this service is gone
MIC = "microphone"


class Away(Exception):
    """The server does not answer, or it refused. Without words of the server: an answer may repeat a pass."""


@dataclass(frozen=True)
class Keys:
    """Where LiveKit is and how this service signs. `secret` never stands in a text of this object."""

    inside: str  # the address for this service, http://livekit:7880
    outside: str  # for the browsers: wss://<our own name>/school-line
    key: str
    secret: str = field(repr=False)


def keys() -> Keys | None:
    """From the settings of the service; None: LiveKit is not set up. A secret that could be guessed counts as none."""
    said = {k: os.environ.get(f"LIVEKIT_{k}", "").strip() for k in ("URL", "OUTSIDE", "KEY", "SECRET")}
    if not all(said.values()) or len(said["SECRET"]) < 32:
        return None
    return Keys(said["URL"].rstrip("/"), said["OUTSIDE"].rstrip("/"), said["KEY"], said["SECRET"])


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def sign(k: Keys, claims: dict) -> str:
    head = f"{_b64(json.dumps({'alg': 'HS256', 'typ': 'JWT'}, separators=(',', ':')).encode())}.{_b64(json.dumps(claims, separators=(',', ':')).encode())}"
    return f"{head}.{_b64(hmac.new(k.secret.encode(), head.encode(), hashlib.sha256).digest())}"


def read(k: Keys, token: str, now: float | None = None) -> dict | None:
    """What a pass says, if this service signed it and it is valid now. For the stand-in and the tests."""
    try:
        head, body, mark = token.split(".")
        said = json.loads(base64.urlsafe_b64decode(head + "=="))
        good = hmac.new(k.secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
        if said.get("alg") != "HS256" or not hmac.compare_digest(good, base64.urlsafe_b64decode(mark + "==")):
            return None
        claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    except (ValueError, TypeError, AttributeError):
        return None
    now = time.time() if now is None else now
    return claims if claims.get("iss") == k.key and claims.get("nbf", 0) <= now < claims.get("exp", 0) else None


def may(speaks: bool = False) -> dict:
    """What somebody in the class may do: watch and listen. `speaks`: his microphone too, never a camera or a screen. Nobody is shown to the others as a person who came."""
    return {"canSubscribe": True, "canPublish": speaks, "canPublishSources": [MIC] if speaks else [], "canPublishData": False, "canUpdateOwnMetadata": False, "hidden": not speaks}


def person_pass(k: Keys, room: str, who: str, speaks: bool = False, seconds: int = TO_COME_IN) -> str:
    """For one screen of one person, for this one room. `who` is a number that says nothing about him (rooms.py)."""
    return sign(k, _claims(k, who, seconds) | {"video": {"roomJoin": True, "room": room} | may(speaks)})


def picture_pass(k: Keys, room: str, seconds: int = TO_COME_IN) -> str:
    """For the one that brings the picture of the AI teacher into this room. It hears and sees nobody."""
    return sign(k, _claims(k, TEACHER, seconds) | {"video": {"roomJoin": True, "room": room, "canSubscribe": False, "canPublish": True, "canPublishSources": ["camera"], "canPublishData": True,
                                                             "canUpdateOwnMetadata": False, "hidden": False}})


TEACHER = "ai-teacher"


def _claims(k: Keys, who: str, seconds: int) -> dict:
    now = int(time.time())
    return {"iss": k.key, "sub": who, "nbf": now - 10, "exp": now + seconds, "jti": secrets.token_urlsafe(9)}


class Server:
    """The calls about rooms: POST <inside>/twirp/livekit.RoomService/<name>, JSON there and back."""

    def __init__(self, k: Keys, client: httpx.Client | None = None) -> None:
        self.k, self.client = k, client or httpx.Client(timeout=PATIENCE, trust_env=False)

    def _own(self, right: dict) -> dict:
        return {"Authorization": "Bearer " + sign(self.k, _claims(self.k, "school", 10) | {"video": right})}

    def _call(self, name: str, right: dict, body: dict, gone: object = None) -> dict:
        """`gone`: what it means when the server says "there is no such thing"."""
        try:
            answer = self.client.post(f"{self.k.inside}/twirp/livekit.RoomService/{name}", json=body, headers=self._own(right))
            said = answer.json() if answer.content else {}
        except (httpx.HTTPError, ValueError) as e:
            raise Away(type(e).__name__) from None
        if answer.status_code == 200 and isinstance(said, dict):
            return said
        code = str(said.get("code", "")) if isinstance(said, dict) else ""
        if code == "not_found" and gone is not None:
            return gone
        raise Away(f"{name}: {answer.status_code} {code[:40] if code.replace('_', '').isalpha() else ''}".strip())

    def make(self, room: str) -> None:
        """Said twice it changes nothing: LiveKit gives back the room that is there."""
        self._call("CreateRoom", {"roomCreate": True}, {"name": room, "empty_timeout": EMPTY, "max_participants": MOST_PEOPLE})

    def rooms(self) -> set[str]:
        return {str(r.get("name")) for r in self._call("ListRooms", {"roomList": True}, {}).get("rooms") or []}

    def end(self, room: str) -> None:
        """Everybody in it is sent out."""
        self._call("DeleteRoom", {"roomCreate": True}, {"room": room}, gone={})

    def people(self, room: str) -> list[dict]:
        return self._call("ListParticipants", {"roomAdmin": True, "room": room}, {"room": room}, gone={}).get("participants") or []

    def let(self, room: str, who: str, speaks: bool) -> bool:
        """The right to speak, given or taken while he is inside. False: he is not inside now; then his next pass says it."""
        said = may(speaks)
        now = {"can_subscribe": said["canSubscribe"], "can_publish": said["canPublish"], "can_publish_data": said["canPublishData"], "hidden": said["hidden"],
               "can_publish_sources": ["MICROPHONE"] if speaks else []}
        return self._call("UpdateParticipant", {"roomAdmin": True, "room": room}, {"room": room, "identity": who, "permission": now}, gone={"gone": True}).get("gone") is None

    def out(self, room: str, who: str) -> None:
        self._call("RemoveParticipant", {"roomAdmin": True, "room": room}, {"room": room, "identity": who}, gone={})
