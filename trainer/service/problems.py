"""How a call says no."""
from __future__ import annotations

from ..contract import Problem


class Refused(Exception):
    """`status` is the HTTP status. `say` is one plain sentence, `do` and `button` are what helps."""

    def __init__(self, status: int, say: str, do: str = "", button: str = "") -> None:
        super().__init__(say)
        self.status = status
        self.problem = Problem(say=say, do=do, button=button)
