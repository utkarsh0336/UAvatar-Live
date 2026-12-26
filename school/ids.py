"""U Avatar IDs: S-4K7Q-9XRT. The database makes them (core.new_uid). They never change, hold no name and no class, and can be read out aloud.

The last sign checks the others: a mistyped ID is noticed before it finds the wrong person.
"""
from __future__ import annotations

import re

SIGNS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U
KINDS = {"H": "school", "S": "student", "T": "staff", "G": "guardian", "P": "platform", "C": "class", "A": "avatar", "D": "device"}


def tidy(text: str) -> str:
    """What a person typed or a scanner read, in the form of the database. "" if it cannot be one."""
    plain = re.sub(r"[\s-]", "", text).upper().replace("O", "0").replace("I", "1").replace("L", "1")
    if len(plain) != 9 or plain[0] not in KINDS or any(s not in SIGNS for s in plain[1:]):
        return ""
    return f"{plain[0]}-{plain[1:5]}-{plain[5:]}" if plain[8] == check(plain[0], plain[1:8]) else ""


def check(kind: str, seven: str) -> str:
    total = ord(kind) + sum((i + 2) * SIGNS.index(s) for i, s in enumerate(seven))
    return SIGNS[total % 31]
