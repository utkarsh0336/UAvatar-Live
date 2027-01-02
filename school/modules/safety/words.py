"""The log in words, in the language of the reader: for the page and for the file alike, so both say the same and neither shows a code of the program.

The words themselves are those of the pages (texts/*.json of module 14; the names of functions and of rights from the modules 12 and 11, the names of tables from the
data map). tests/test_words.py reads the code of every module and says which event, detail or fixed value has no word yet.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime, tzinfo
from functools import cache
from typing import Any

from school.languages import Language  # noqa: F401 - words.Language in the calls of this module
from school.settings import REPO

from . import datamap

PAGES = REPO / "frontend/src/school/modules"
A_DAY = re.compile(r"(\d{4})-(\d\d)-(\d\d)")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@cache
def texts(language: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for module in ("licences", "links", "safety"):
        file = PAGES / module / "texts" / f"{language}.json"
        out |= json.loads(file.read_text("utf-8")) if file.is_file() else {}
    return out


def say(language: str, key: str, otherwise: str = "", **values: Any) -> str:
    said = texts(language).get(key, otherwise)
    for name, value in values.items():
        said = said.replace("{" + name + "}", str(value))
    return said


def plain(word: str) -> str:
    return re.sub(r"[._]", " ", word)


def what(language: str, kind: str) -> str:
    return say(language, f"safety.what.{kind}", plain(kind))


def part(language: str, module: str) -> str:
    return say(language, f"safety.part.{module}", plain(module))


def key(language: str, name: str) -> str:
    return say(language, f"safety.key.{name}", plain(name))


def value(language: str, v: Any, of: str = "") -> str:
    """One value in words. `of`: the detail it belongs to; some have words of their own: the part and the action of a filter, a function of the plan, a table, a reason."""
    if isinstance(v, bool):
        return say(language, f"safety.value.{'yes' if v else 'no'}")
    if isinstance(v, str):
        if of == "module" and v:
            return part(language, v)
        if of == "action" and v:
            return what(language, v)
        if of in ("key", "functions"):
            return say(language, f"licences.switch.{v}", v)
        if of == "scope":
            return say(language, f"links.scope.{v.replace('.', '_')}", v)
        if day := A_DAY.fullmatch(v):
            return _day(language, *(int(n) for n in day.groups()))
        return say(language, f"safety.value.{of}.{v}") or say(language, f"safety.value.{v}", v)
    if isinstance(v, list):
        return ", ".join(value(language, one, of) for one in v)
    if isinstance(v, dict):
        return ", ".join(f"{_name(language, k, of)} {value(language, one)}" for k, one in _in_order(v))
    return "" if v is None else str(v)


def _day(language: str, y: int, m: int, d: int) -> str:
    return f"{d} {MONTHS[m - 1]} {y}" if language == "en" and 1 <= m <= 12 else f"{d}.{m}.{y}" if language == "he" else f"{d}/{m}/{y}"


def _moment(language: str, v: Any, clock: tzinfo) -> str:
    """When it really happened, by the clock of the school: a line can be written later than that (a camera whose page was closed)."""
    try:
        at = datetime.fromisoformat(str(v)).astimezone(clock)
    except ValueError:
        return ""
    return f"{_day(language, at.year, at.month, at.day)}, {at:%H:%M}"


def _name(language: str, name: str, of: str) -> str:
    if of == "rows":  # the clean-up: how many of which table
        words = datamap.load()["tables"].get(name, {}).get("what", {})
        return words.get(language) or plain(name)
    return say(language, f"safety.value.{name}", "") or key(language, name) if of == "days" else key(language, name)


def _in_order(detail: dict) -> list[tuple[str, Any]]:
    """What was before stands before what is now; the rest as it is."""
    return sorted(detail.items(), key=lambda x: {"before": 1, "paid_was": 1, "after": 2, "paid_on": 2}.get(x[0], 0))


def details(language: str, detail: dict, clock: tzinfo = UTC) -> list[dict[str, str]]:
    return [{"key": key(language, k), "value": said} for k, v in _in_order(detail) if (said := _moment(language, v, clock) if k == "at" else value(language, v, k)) != ""]


# What never had a name: a report to UAvatar, a request (to look into the school, to train), a moved day. What happened says it all there; "name not known here" would look like a loss.
NO_NAME = re.compile(r"um\.(help_\w+|access_answered)|safety\.(looked|look_ended)|masters\.day_\w+|training\.answered")


def about(language: str, target: str, name: str, an_id: bool, kind: str = "") -> str:
    """Whom or what a line is about: the name, or the words of a target like "day teacher 2026-12-27". `kind`: what happened; its part can have words of its own for a target:
    "down" is a movement in `lead.added`, and a service that stands still elsewhere."""
    if name or an_id:
        return name or ("" if NO_NAME.fullmatch(kind) else say(language, "safety.log.gone"))
    if own := say(language, f"safety.value.{kind.split('.')[0]}.{target}"):
        return own
    return " ".join(value(language, w) for w in target.split(" ")) if re.fullmatch(r"([a-z_]+ )+\d{4}-\d\d-\d\d", target) else value(language, target)


def doer(language: str, who: str, by: str) -> str:
    return who if not by else say(language, "safety.by.unknown" if by == "key" and not who else f"safety.by.{by}", name=who)
