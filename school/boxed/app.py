"""What a box serves: the pages (a folder with the built pages) and behind /school-api/ the same service as in the centre.

What belongs to the centre is not changed here: classes, people, lessons, passwords, marks. Whoever tries it gets one clear sentence. Only what happens in a class is written on a box, because
only that is brought back (school/modules/box/rows.py).
"""
from __future__ import annotations

import json
import mimetypes
import re
from pathlib import Path

import httpx
from starlette.responses import FileResponse, RedirectResponse, Response

CALLS = "/school-api"
# Every call that writes and is allowed on a box. Everything else that is not only reading belongs to the centre.
HERE = re.compile(r"""^/(classroom/(sessions|sessions/[\w/.-]+|ticket|join)           # the class itself
                        |learning/quizzes/[0-9a-f-]+/(do|start|answers|send)   # a quiz in the class, and its answers
                        |box/(answers|here)                                    # what a device kept
                        |people/(sign-in|factor|enrol|sign-out)
                        |languages/mine
                        |camera/classes/[0-9a-f-]+/(start|count|stop)|camera/sessions/[0-9a-f-]+/count)$""", re.X)
EAR = "/classroom/ear"  # a student says an answer instead of typing it: only on a box with an ear (speech.py). It writes nothing
NO = json.dumps({"say": "This can only be changed in the school's own place on the internet, not on the box of a classroom.", "do": "Open the school's address there. The box gets it by itself.",
                 "code": "only_centre"}).encode()
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/webp", ".webp")


class Box:
    """`pages`: the folder with the built pages, or for a try-out the address of the service that makes them (http://127.0.0.1:5350)."""

    def __init__(self, service, pages: str, say, ear: bool = False) -> None:  # noqa: ANN001
        self.service, self.pages, self.say, self.ear = service, pages, say, ear
        self.folder = None if pages.startswith("http://127.0.0.1") else Path(pages).resolve()
        self.maker = httpx.AsyncClient(base_url=pages, timeout=30) if self.folder is None else None

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        if scope["type"] == "lifespan":
            return await self.service(scope, receive, send)
        path = scope["path"]
        if path == CALLS or path.startswith(CALLS + "/"):
            inner = path[len(CALLS):] or "/"
            if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS") and not HERE.match(inner) and not (self.ear and inner == EAR):
                return await Response(NO, 409, media_type="application/json")(scope, receive, send)
            return await self.service(scope | {"path": inner, "raw_path": scope.get("raw_path", b"")[len(CALLS):] or b"/"}, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        return await (await self.page(scope, path))(scope, receive, send)

    async def page(self, scope, path: str) -> Response:  # noqa: ANN001
        if scope["method"] not in ("GET", "HEAD"):
            return Response(status_code=405)
        if path == "/box-here":  # for `python -m school.boxed look` and for a screen that wants to know whether the box runs: no name of a person, no lesson
            return Response(json.dumps(self.say(), default=str), media_type="application/json", headers={"Cache-Control": "no-store"})
        if path == "/":
            return RedirectResponse("/school.html")
        if self.maker:
            query = scope["query_string"].decode()
            answer = await self.maker.get(path + (f"?{query}" if query else ""), headers={"accept": dict(scope["headers"]).get(b"accept", b"*/*").decode()})
            return Response(answer.content, answer.status_code, media_type=answer.headers.get("content-type"))
        file = (self.folder / path.lstrip("/")).resolve()
        if self.folder not in file.parents or not file.is_file():
            return Response("There is no such page.", 404)
        always = {"Cache-Control": "no-cache"} if file.suffix in (".html", ".webmanifest") or file.name == "school-sw.js" else {"Cache-Control": "max-age=31536000, immutable"} if "/assets/" in path else {}
        return FileResponse(file, headers=always | {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
