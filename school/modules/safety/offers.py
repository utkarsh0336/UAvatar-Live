"""What module 14 does for the others (docs/school/CONTRACTS.md)."""
from __future__ import annotations

from . import datamap


def keep_days(kind: str) -> int | None:
    """Days until data of this kind is deleted, from the data map (docs/school/security/data.json and the data.json of each module).
    None: it has no fixed end, it goes with the person, the contract or the licence. A kind that the map does not know: 365."""
    return datamap.keep_days(kind)
