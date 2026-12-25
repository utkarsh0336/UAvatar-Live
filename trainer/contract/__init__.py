"""The one description of everything that pages, service, jobs and live lesson say to each other.

`models.py` has the things, `calls.py` the calls, `examples.py` one example of each. `python -m trainer.contract` writes openapi.json and examples.json
from them; the types of the pages are made from openapi.json.
"""
from __future__ import annotations

from pydantic import TypeAdapter, ValidationError

from .models import *  # noqa: F401,F403


def words(kind) -> list[str]:
    """All words that a kind like State or PlaceId allows."""
    return TypeAdapter(kind).json_schema()["enum"]


def sentence(e: ValidationError) -> str:
    """The first mistake, with its place: “steps, 3, line: Input should be less than or equal to 5.”"""
    first = e.errors()[0]
    return f"{', '.join(str(p) for p in first['loc']) or 'the beginning'}: {first['msg']}."
