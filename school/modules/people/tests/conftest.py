"""A password hash takes the cost of a PC in the tests only a little: they make dozens of them."""
from __future__ import annotations

import pytest

from school.modules.people import guard


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(guard, "PC_COST", 2**12)
