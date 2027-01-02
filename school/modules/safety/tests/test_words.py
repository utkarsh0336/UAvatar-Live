"""No code of the program stands in the log: every event that a module writes, every detail that is shown and every fixed value has a word in English, Hebrew and Arabic,
on the page and in the file. A module that writes a new event sees here which word is missing (reviewers 1 and 2 of 27 December)."""
from __future__ import annotations

import ast
import csv
import io
import json
import re
from functools import cache
from zoneinfo import ZoneInfo

import pytest

from school import db
from school.modules.safety import datamap, logbook, words
from school.settings import REPO

EVENT = re.compile(r"[a-z]+\.[a-z_]*[a-z]")
WRITERS = {"audit", "_audit", "logged", "note", "_platform_note", "_state"}  # the functions with which modules write a line; the word stands in one of their arguments, or in a constant of the file
OTHER_CALLS = {"ask", "there", "record", "getLogger", "execute"}  # what stands in their arguments looks like an event and is none
NO_EVENT = re.compile(r"(core\..*|.*\.(json|csv|xlsx|zip|html|jpg|png|read)|ask\.class|.*_id)")  # tables of the core, names of files, the rights of a key, a text of module 21, columns in SQL
NEVER_SHOWN = {"text", "licence", "allowed_by", "say", "tenant", "call", "answer", "lesson", "fields", "scopes", "alarms", "source", "remark"}  # logbook.SHOWN does not let them out
VALUES = {"uavatar", "office", "in_address", "key", "excel", "oneroster", "student", "class", "subject", "school", "day", "trustee", "teacher", "guardian", "school_admin", "principal", "class_in_charge",
          "password", "factor", "start", "down", "memory", "disk", "gpu_long", "may_run", "ledger", "money", "modal", "lesson_over", "other_place", "gone", "alone", "no_yes"}


@cache
def written() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """From the code of all modules: the events, the names of their details, and the fixed values among them, each with a place where it stands."""
    events, details, values = {}, {}, {}
    name = lambda c: c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", "")
    for file in sorted((REPO / "school").rglob("*.py")):
        if "tests" in file.parts or file.name == "logbook.py":
            continue
        tree = ast.parse(file.read_text("utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
        writers = [c for c in calls if name(c) in WRITERS]
        if not any(name(c) in WRITERS - {"note", "_state"} for c in writers):
            continue
        where = file.relative_to(REPO).as_posix()
        not_here = {n.value for c in calls if name(c) in OTHER_CALLS for n in ast.walk(c) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and EVENT.fullmatch(n.value) and not NO_EVENT.fullmatch(n.value) and n.value not in not_here:
                events.setdefault(n.value, where)
        for c in writers:
            for k in c.keywords:
                if k.arg:
                    details.setdefault(k.arg, f"{where}:{c.lineno}")
                    values |= {v.value: f"{where}:{c.lineno}" for v in [k.value] if isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value and k.arg not in NEVER_SHOWN}
        if file.parent.name == "masters":  # _saved(c, me, "student", ...) writes masters.student_added or masters.student_changed
            for c in calls:
                if name(c) == "_saved" and len(c.args) > 2 and isinstance(c.args[2], ast.Constant):
                    events |= {f"masters.{c.args[2].value}_{e}": where for e in ("added", "changed")}
    recorded = {k for file in (REPO / "school").rglob("events.json") for k in json.loads(file.read_text("utf-8"))}  # what happens in a lesson stands in core.event, not in the log
    return {k: v for k, v in events.items() if k not in recorded}, details, values


def _missing(language: str, front: str, wanted) -> list[str]:
    return [k for k in wanted if not words.texts(language).get(front + k, "").strip()]


@pytest.mark.parametrize("language", ["en", "he", "ar"])
def test_every_event_detail_and_value_has_a_word(language, database):
    events, details, values = written()
    with db.pool().connection() as c:
        tables = set(datamap.columns(c))
    events = {k: v for k, v in events.items() if k not in tables}
    assert {"people.signed_in", "people.settings_changed", "camera.started", "roster.imported", "training.answered", "student.left_class", "masters.student_added", "masters.device_changed"} <= set(events)
    say = lambda missing, of: "\n".join(f"  {k}  ({of.get(k, '')})" for k in missing)
    if missing := _missing(language, "safety.what.", events):
        pytest.fail(f"The log shows a code in {language}. Give module 14 a word safety.what.<event> in frontend/src/school/modules/safety/texts for:\n{say(missing, events)}")
    if missing := _missing(language, "safety.key.", set(details) - NEVER_SHOWN - {"practice"}):
        pytest.fail(f"The log shows the name of a detail as a code in {language}: safety.key.<detail> is missing for\n{say(missing, details)}")
    if missing := _missing(language, "safety.value.", set(values) | VALUES):
        pytest.fail(f"The log shows a fixed value as a code in {language}: safety.value.<value> is missing for\n{say(missing, values)}")
    parts = {logbook.module_of(k) for k in events}
    assert not _missing(language, "safety.part.", parts), "the name of a part of the platform"
    assert parts <= set(logbook.PARTS), "each first word belongs to a module in logbook.PARTS"
    for kind in ("refused", "wrong_sign_ins", "wrong_from_address", "exports", "rights", "knowledge"):
        assert len(words.say(language, f"safety.look.{kind}.means")) > 80, f"{kind}: what it was, whether it is harmless and what to do"
    kinds = [k for k, v in datamap.load()["keep"].items() if v.get("days") and not v.get("fixed") and k not in ("default", "practice", "licence_ended")]
    assert not _missing(language, "safety.value.", kinds), "the kinds of data in the log of the clean-up"


def test_what_the_page_says_holds_no_code_of_the_program():
    """Nobody of a school knows a number of a module, git, a hash or a GPU: neither on the pages nor in the words of the data map."""
    code = re.compile(r"\(PDF|\bmodules? \d|מודול|الوحدة \d|الوحدتان|\bgit\b|\bhash|גיבוב|تجزئ|\bGPU\b|הבינה המלאכותית|المعلّم الذكاء", re.I)
    found = []
    for language in datamap.LANGUAGES:
        own = json.loads((words.PAGES / "safety/texts" / f"{language}.json").read_text("utf-8"))
        found += [(k, v) for k, v in own.items() if code.search(v)]

    def look(at, where: str) -> None:
        if isinstance(at, dict):
            for k, v in at.items():
                look(v, f"{where}/{k}")
        elif isinstance(at, str) and where.rsplit("/", 1)[-1] in datamap.LANGUAGES and code.search(at):
            found.append((where, at))

    look(datamap.load(), "")
    assert not found, found


def test_the_details_in_words():
    detail = {"after": {"roles": ["teacher", "school_admin"]}, "before": {"roles": ["teacher"]}, "module": "people", "action": "people.sign_in_failed", "place": "modal", "ends_on": "2026-12-27", "yes": True}
    assert [f"{d['key']}: {d['value']}" for d in words.details("he", detail)] == [
        "חלק: כניסה למערכת", "מה: כניסה שגויה", "מקום: מכונה שכורה (Modal)", "עד: 27.12.2026", "אושר: כן", "לפני כן: תפקידים מורה", "עכשיו: תפקידים מורה, מזכירות בית הספר"]
    assert words.details("en", {"ends_on": "2026-12-27", "scope": "students.read", "functions": ["camera"]}) == [
        {"key": "Until", "value": "27 Dec 2026"}, {"key": "What it read", "value": "Class lists"}, {"key": "Functions", "value": "Classroom camera"}]
    assert words.details("en", {"why": "office", "by": "office"}) == [{"key": "Why", "value": "the school office ended it"}, {"key": "By", "value": "the school office"}]
    opened = {"by": "gone", "at": "2026-12-27T22:30:05.123456+00:00"}  # the camera of a page that was closed: the line came later than that
    assert words.details("en", opened, ZoneInfo("Asia/Jerusalem"))[1] == {"key": "Time it happened", "value": "28 Dec 2026, 00:30"}
    assert words.details("he", opened, ZoneInfo("Asia/Jerusalem"))[1] == {"key": "שעת האירוע", "value": "28.12.2026, 00:30"}
    assert words.details("en", {"at": "what somebody wrote"}) == [], "only a time comes out"
    assert words.about("ar", "day teacher 2026-12-27", "", False) == "يوم معلم 27/12/2026"
    assert words.details("en", {"rows": {"core.session": 1, "core.event": 4}}) == [{"key": "Entries", "value": "Lessons held 1, What happened in a lesson 4"}]


def test_what_never_had_a_name_is_not_called_lost():
    """"Name not known here" is for what had one: a person, an avatar or a quiz that has been deleted. A report to UAvatar, a moved day or a request has none, and the office looked for a mistake."""
    id = "01a2d4c3-6416-734e-bf29-f478838aa036"
    for kind in ("um.help_asked", "um.help_closed", "um.help_answered", "um.access_answered", "safety.looked", "safety.look_ended", "masters.day_moved", "masters.day_cancelled", "training.answered"):
        assert words.about("en", id, "", True, kind) == "", kind
    for kind in ("avatar.deleted", "safety.seen", "people.person_changed", "training.asked"):
        assert words.about("en", id, "", True, kind) == "name not known here", kind
    assert words.about("en", id, "Report 3", True, "um.help_asked") == "Report 3"


def test_a_movement_has_its_own_words_in_the_page_and_in_the_file(client, as_):
    """"down" is a movement here, and "a service stands still" in another line. The page and the file are made of the same words."""
    from typing import get_args

    from school import events
    from school.modules.studio.api import Movement
    from school.people import by_email

    for language in datamap.LANGUAGES:
        said = [words.about(language, m, "", False, "lead.added") for m in get_args(Movement)]
        assert len(set(said)) == len(said) and not [m for m, s in zip(get_args(Movement), said, strict=True) if s == m or s == words.value(language, "down")], (language, said)
    assert words.about("en", "to_board", "", False, "lead.used") == "Turning to the board" and words.about("en", "down", "", False, "machines.state") == "a service stands still"
    me = by_email("platform@uavatar.example")
    with db.platform() as c:
        events.audit(c, me, "lead.used", "down", on=True)
    line = client.get("/safety/log", headers=as_("platform@uavatar"), params={"what": "lead.used"}).json()["lines"][0]
    assert line["about"] == "Lowering the arm"
    file = client.get("/safety/log/export", headers=as_("platform@uavatar"), params={"what": "lead.used"}).content.decode("utf-8-sig")
    assert next(csv.reader(io.StringIO(file.split("\r\n", 1)[1])))[6] == "Lowering the arm"
