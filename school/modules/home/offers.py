"""What module 17 offers the other modules (docs/school/CONTRACTS.md)."""
from __future__ import annotations

from .practice import KEY


def practice_schools() -> list[str]:
    """The keys of the practice schools that this module builds by itself (Cedar Hill): their people sign in as `principal@cedar` and so on. Only on a PC."""
    return [KEY]
