"""A stand-in for the service of the avatar in a load run: `python -m school.load.face <port>`. It draws nobody. To every class that joins it sends, 25 times a second, bytes of the size
of a real picture, and every second time the small one for the phones: as many and as large as trainer/live/school.py sends. So a run shows what it costs to pass one face on to thirty screens.

POST /die   the rented card is gone: every class hears "away", and no picture comes until POST /live. What the service itself does when it is killed, the run tries by killing it.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

LARGE, SMALL = 42_000, 10_000  # bytes: a picture of 512 points in the quality 88, and one of 288 in 72 (trainer/live/face.py and school.py)
PICTURES = 25


def jpeg(size: int) -> bytes:
    """The first and the last bytes of a JPEG, and between them what no line can make smaller."""
    return b"\xff\xd8\xff\xe0" + os.urandom(size - 6) + b"\xff\xd9"


def service():  # noqa: ANN201
    app, here = FastAPI(openapi_url=None), {"card": True}
    large, small = jpeg(LARGE), jpeg(SMALL)

    @app.get("/avatars/{id}")
    def avatar(id: str) -> dict:
        return {"id": id}

    @app.get("/avatars/{id}/class")
    def can(id: str) -> dict:
        return {"voice": "none", "speaks": [], "hears": []}

    @app.post("/die")
    def die() -> dict:
        here["card"] = False
        return here

    @app.post("/live")
    def live() -> dict:
        here["card"] = True
        return here

    @app.websocket("/avatars/{id}/class")
    async def join(line: WebSocket, id: str) -> None:
        await line.accept()
        now = {"face": "", "small": False, "t": 0.0, "playing": False, "since": time.monotonic()}

        async def hears() -> None:
            while True:
                m = await line.receive()
                if m["type"] == "websocket.disconnect":
                    return
                said = json.loads(m.get("text") or "{}")
                if said.get("type") == "hello":
                    now.update(face=said["face"], small=said["small"])
                elif said.get("type") == "clock":
                    now.update(t=said["t"], playing=said["playing"], since=time.monotonic())

        async def shows() -> None:
            n, next_, told = 0, time.monotonic(), False
            while True:
                next_ += 1 / PICTURES
                await asyncio.sleep(max(0.0, next_ - time.monotonic()))
                if not here["card"]:
                    if not told:
                        await line.send_json({"type": "away", "say": "the stand-in card is gone"})
                    told = True
                    continue
                told = False
                if not now["face"]:
                    continue
                n += 1
                at = now["t"] + (time.monotonic() - now["since"] if now["playing"] else 0.0)
                words = {"type": "face", "sound": "load", "at": round(at, 3), "expression": "neutral", "label": "Practice face", "head": None}
                await line.send_json(words)
                await line.send_bytes(large)
                if now["small"] and n % 2:
                    await line.send_json(words | {"small": True})
                    await line.send_bytes(small)
        both = [asyncio.create_task(hears()), asyncio.create_task(shows())]
        try:
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
        except (WebSocketDisconnect, RuntimeError):
            pass
        for t in both:
            t.cancel()
        await asyncio.gather(*both, return_exceptions=True)
    return app


if __name__ == "__main__":
    import uvicorn
    threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start()  # it ends with the run
    uvicorn.run(service(), port=int(sys.argv[1]), log_level="warning")
