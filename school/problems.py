"""How a call says no: one plain sentence, and what helps."""
from __future__ import annotations

from pydantic import BaseModel


class Problem(BaseModel):
    say: str
    do: str = ""
    code: str = ""  # a fixed word for the pages: they show their own text in the language of the user
    field: str = ""  # which field of a form it is about, if one; the page marks it
    wait: int = 0  # so many seconds until it is worth trying again, where the service knows it; the page says it in minutes, and the answer has Retry-After


class Refused(Exception):
    def __init__(self, status: int, say: str, do: str = "", code: str = "", field: str = "", wait: int = 0) -> None:
        super().__init__(say)
        self.status, self.problem = status, Problem(say=say, do=do, code=code, field=field, wait=wait)
