"""What module 14 does for the others (docs/school/CONTRACTS.md)."""
from __future__ import annotations

import psycopg

from . import datamap, keeping


def keep_days(kind: str, c: psycopg.Connection | None = None) -> int | None:
    """Days until data of this kind is deleted, from the data map (docs/school/security/data.json and the data.json of each module).
    None: it has no fixed end, it goes with the person, the contract or the licence. A kind that the map does not know: 365.
    With `c`, a connection of a school: the number that this school chose, within the borders of the map."""
    return datamap.keep_days(kind) if c is None else keeping.days(c, kind)


def keep_decided(kind: str) -> bool:
    """Whether the number of days is decided ("decided": true in the data map). False: it is still module 14's proposal, until the owner and a lawyer have said yes; the pages say so."""
    return datamap.load()["keep"].get(kind, {}).get("decided") is True
