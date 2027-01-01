"""Lists are read and compared beside the calls of everybody else: two at the same time in the whole service, and one of each school. The others wait or hear "busy".
Another program that is asked over the line has two places of its own, so that a slow one never holds up a file that somebody sends."""
from __future__ import annotations

import asyncio
import contextvars
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from school.people import Person
from school.problems import Refused

_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="links-list")
_lines = ThreadPoolExecutor(max_workers=2, thread_name_prefix="links-line")
_busy: set[str] = set()


async def aside(me: Person, work: Callable[[], Any], far: bool = False) -> Any:
    if me.school_id in _busy:  # only ever touched on the event loop
        raise Refused(429, "Another list of this school is being read right now.", "Wait until it is finished and send this one again.", code="list_busy")
    _busy.add(me.school_id)
    try:
        return await asyncio.get_running_loop().run_in_executor(_lines if far else _workers, contextvars.copy_context().run, work)
    finally:
        _busy.discard(me.school_id)
