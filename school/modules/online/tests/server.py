"""A stand-in for the LiveKit server: the calls about rooms and the door of a room, with the rules that its public documents name. It is no LiveKit: it passes on no picture and no sound.
A real one has to be compared with it before the first lesson (docs/school/papers/ONLINE.md)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from school.modules.online import livekit

NEEDS = {"CreateRoom": "roomCreate", "DeleteRoom": "roomCreate", "ListRooms": "roomList", "ListParticipants": "roomAdmin", "UpdateParticipant": "roomAdmin", "RemoveParticipant": "roomAdmin"}


class StandIn:
    """auto_create: false, as in deploy/school/livekit.yaml."""

    def __init__(self, keys: livekit.Keys) -> None:
        self.keys, self.rooms, self.asked, self.silent = keys, {}, [], False
        outer = self

        class One(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                status, said = outer.call(self.path, self.headers.get("Authorization", ""), body)
                self._say(status, said)

            def do_GET(self) -> None:  # noqa: N802
                part = urlsplit(self.path)
                token = (parse_qs(part.query).get("access_token") or [""])[0]
                self._say(*outer.come(token)) if part.path == "/rtc" else self._say(404, {})

            def _say(self, status: int, said: dict) -> None:
                content = json.dumps(said).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_: object) -> None: ...

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), One)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.http.server_port}"

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()

    def call(self, path: str, signed: str, body: dict) -> tuple[int, dict]:
        name = path.removeprefix("/twirp/livekit.RoomService/")
        self.asked.append((name, body))
        if self.silent:
            return 503, {"code": "unavailable", "msg": "no"}
        said = livekit.read(self.keys, signed.removeprefix("Bearer "))
        right, room = NEEDS.get(name), body.get("room", "")
        if right is None:
            return 404, {"code": "bad_route", "msg": path}
        if said is None or not said["video"].get(right) or (right == "roomAdmin" and said["video"].get("room") != room):
            return 401, {"code": "unauthenticated", "msg": "permissions denied"}
        if name == "CreateRoom":
            self.rooms.setdefault(body["name"], {})
            return 200, {"sid": "RM_x", "name": body["name"], "empty_timeout": body["empty_timeout"]}
        if name == "ListRooms":
            return 200, {"rooms": [{"name": r, "num_participants": len(p)} for r, p in self.rooms.items()]}
        if room not in self.rooms:
            return 404, {"code": "not_found", "msg": "room does not exist"}
        if name == "DeleteRoom":
            del self.rooms[room]
            return 200, {}
        if name == "ListParticipants":
            return 200, {"participants": [{"identity": w, "permission": p} for w, p in self.rooms[room].items()]}
        if body["identity"] not in self.rooms[room]:
            return 404, {"code": "not_found", "msg": "participant does not exist"}
        if name == "RemoveParticipant":
            del self.rooms[room][body["identity"]]
            return 200, {}
        self.rooms[room][body["identity"]] = body["permission"]
        return 200, {"identity": body["identity"], "permission": body["permission"]}

    def come(self, token: str) -> tuple[int, dict]:
        """The door of a room: what a browser does when it comes in."""
        said = livekit.read(self.keys, token)
        if said is None or not said["video"].get("roomJoin"):
            return 401, {"msg": "invalid token"}
        if (room := said["video"]["room"]) not in self.rooms:
            return 404, {"msg": "requested room does not exist"}
        v = said["video"]
        self.rooms[room][said["sub"]] = {"can_subscribe": v.get("canSubscribe"), "can_publish": v.get("canPublish"), "can_publish_sources": v.get("canPublishSources"), "hidden": v.get("hidden")}
        return 200, {"room": room, "identity": said["sub"]}
