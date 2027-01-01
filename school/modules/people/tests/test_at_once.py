"""Thirty students sign in together when the lesson begins: never more passwords at once than the PC has room for, and everybody else is answered meanwhile."""
from __future__ import annotations

import asyncio
import threading
import time

import httpx

from school import db
from school.app import application
from school.modules.people import api, guard

ADDRESS = "203.0.113.91"


def test_a_class_that_signs_in_together_does_not_stop_the_others(database, monkeypatch):
    now, most, lock = 0, 0, threading.Lock()

    def slow(password: str, kept: str) -> bool:
        nonlocal now, most
        with lock:
            now += 1
            most = max(most, now)
        time.sleep(0.05)
        with lock:
            now -= 1
        return False

    async def morning() -> tuple[list[int], float]:
        place = httpx.ASGITransport(application(), client=(ADDRESS, 1))
        async with httpx.AsyncClient(transport=place, base_url="http://127.0.0.1") as c:
            all_ = [asyncio.create_task(c.post("/people/sign-in", json={"login": f"nobody{n}@example.com", "password": "not the right one"})) for n in range(60)]  # more than the 40 threads of the service
            await asyncio.sleep(0.1)
            began = time.monotonic()
            assert (await c.get("/box/ping")).status_code == 200
            took = time.monotonic() - began
            assert not all(t.done() for t in all_), "the line was looked at while they still waited"
            return [a.status_code for a in await asyncio.gather(*all_)], took

    monkeypatch.setattr(guard, "check_password", slow)
    try:
        codes, took = asyncio.run(morning())
    finally:
        with db.door() as c:
            c.execute("delete from people.attempt where address = %s", (ADDRESS,))
    assert set(codes) == {401} and most <= api.AT_ONCE.total_tokens and took < 0.5
