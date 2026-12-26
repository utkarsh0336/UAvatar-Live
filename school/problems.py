"""How a call says no: one plain sentence, and what helps."""
from __future__ import annotations

from pydantic import BaseModel


class Problem(BaseModel):
    say: str
    do: str = ""
    code: str = ""  # a fixed word for the pages: they show their own text in the language of the user


class Refused(Exception):
    def __init__(self, status: int, say: str, do: str = "", code: str = "") -> None:
        super().__init__(say)
        self.status, self.problem = status, Problem(say=say, do=do, code=code)
