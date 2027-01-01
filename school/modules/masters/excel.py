"""A whole school from one Excel file (task 3.3 and 3.4): a template to download, everything as Excel, and the way in with a preview.

The preview is the same work as the saving, done in a transaction that is then thrown away: so it names exactly the faults that saving would meet, by sheet,
row and column, and the possible doubles. Saving runs it again and keeps it only if no row has a fault: everything or nothing.
Titles of sheets and columns, and words such as yes, teacher or Monday, are read in English, Hebrew and Arabic (labels.json).
"""
from __future__ import annotations

import json
import re
import zipfile
import zlib
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from functools import cache
from io import BytesIO
from pathlib import Path
from typing import Any, get_args

import psycopg
from fastapi import APIRouter, File, Response, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import ValidationError
from pydantic_core.core_schema import ErrorType

from school import events, ids
from school.languages import CODES as LANGUAGES
from school.limits import takes_files
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import store as s

router = APIRouter()
BUILT_IN = frozenset(get_args(ErrorType))  # the checks of pydantic itself
MOST_MB, MOST_ROWS = 5, 5000
MOST_BYTES = MOST_MB * 1024 * 1024

# The sheets in the order in which they are saved: what a row points to comes before it. (column, must be filled)
SHEETS: dict[str, list[tuple[str, bool]]] = {
    "years": [("name", True), ("starts_on", True), ("ends_on", True)],
    "subjects": [("code", True), ("name", True)],
    "curriculum": [("subject", True), ("grade", True), ("code", True), ("name", True), ("place", False)],
    "staff": [("uid", False), ("given_name", True), ("family_name", False), ("email", True), ("language", False), ("rights", True), ("position", False), ("also_teaches", False),
              ("job_title", False), ("phone", False), ("started_on", False), ("left_on", False)],
    "classes": [("uid", False), ("year", True), ("name", True), ("grade", True), ("in_charge", False)],
    "teaching": [("class", True), ("subject", True), ("teacher", True)],
    "students": [("uid", False), ("given_name", True), ("family_name", False), ("shown_name", False), ("language", False), ("email", False), ("class", True), ("seat", False),
                 ("since", False), ("left_on", False)],
    "parents": [("uid", False), ("given_name", True), ("family_name", False), ("email", False), ("language", False), ("children", False), ("trustee", False), ("left_on", False)],
    "timetable": [("class", True), ("day", True), ("starts", True), ("minutes", True), ("subject", True), ("teacher", False)],
    "devices": [("uid", False), ("name", True), ("kind", False), ("blocked", False)],
    "avatars": [("uid", False), ("name", True), ("trainer_id", True), ("languages", False), ("active", False)],
}
CHOICES = {"rights": ("teacher", "school_admin"), "position": ("class_in_charge", "principal", "office"), "language": LANGUAGES, "kind": ("classroom", "student", "box"),
           "also_teaches": ("yes", "no"), "trustee": ("yes", "no"), "blocked": ("yes", "no"), "active": ("yes", "no"), "day": tuple("1234567")}
DATES = {"starts_on", "ends_on", "started_on", "left_on", "since"}
NUMBERS = {"grade", "place", "minutes"}
# Which column a "no" of the store belongs to.
COLUMN_OF = {"no_class": "class", "no_subject": "subject", "no_year": "year", "no_teacher": "teacher", "email_taken": "email", "bad_id": "uid", "no_id": "uid",
             "no_person": "uid", "clash": "starts", "twice": "name", "no_student": "children", "last_admin": "rights", "own_rights": "rights", "maybe_twice": "given_name"}


@cache
def labels() -> dict:
    return json.loads((Path(__file__).parent / "labels.json").read_text("utf-8"))


def _plain(text: object) -> str:
    return re.sub(r"[\s*]+", " ", str(text or "")).strip().casefold()


@cache
def _known(part: str) -> dict[str, str]:
    """Every title of a sheet or a column, in every language, to its key."""
    return {_plain(word): key for key, words in labels()[part].items() for word in [key, *words.values()]}


@cache
def _words(value: str) -> set[str]:
    """Every way to write one value: yes, כן, نعم, 1 ..."""
    return {_plain(w) for w in [value, *(w for words in labels()["values"].get(value, {}).values() for w in words)]}


def word(value: str, language: str) -> str:
    """yes, teacher or 1 in the language of the file."""
    return labels()["values"].get(value, {}).get(language, [value])[0] if value else ""


class Fault(Exception):
    def __init__(self, column: str | None, code: str, say: str, **values: Any) -> None:
        super().__init__(say)
        self.column, self.code, self.say, self.values = column, code, say, values


# ---------------------------------------------------------------- reading


NOT_EXCEL = ("This is not an Excel file, or it is damaged.", "Save it as .xlsx and choose it again.")
# A packed file can unpack to far more than it weighs: every part is limited before a byte of it is read, and so is every cell.
MOST_PART, MOST_UNPACKED, MOST_CELL = 24 * 1024 * 1024, 64 * 1024 * 1024, 2000
BROKEN = (zipfile.BadZipFile, zlib.error, InvalidFileException, KeyError, OSError, ValueError, EOFError, SyntaxError)  # SyntaxError: XML cut in half


# Excel never writes a DOCTYPE or an ENTITY; an entity can unpack a few bytes into hundreds of megabytes while the XML is parsed.
MARKERS = tuple(m.encode(e) for m in ("<!DOCTYPE", "<!ENTITY") for e in ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"))


def _declares(packed: zipfile.ZipFile, part: zipfile.ZipInfo) -> bool:
    """Read in pieces, before anything parses the part: does it declare a DOCTYPE or an ENTITY, in any encoding the parser knows?"""
    tail = b""
    with packed.open(part) as stream:
        while piece := stream.read(1 << 20):
            window = tail + piece
            if any(m in window for m in MARKERS):
                return True
            tail = window[-40:]
    return False


def read(data: bytes) -> tuple[dict[str, list[tuple[int, dict]]], list[dict]]:
    """The rows of every known sheet: {sheet: [(row number, {column: value})]}, and what is wrong with the file itself."""
    if len(data) > MOST_BYTES:
        raise Refused(413, "The file is larger than 5 MB.", "Split it into two files.", code="too_large")
    try:
        with zipfile.ZipFile(BytesIO(data)) as packed:
            parts = packed.infolist()  # the sizes of the header; reading never gives more than they say
            if any(p.file_size > MOST_PART for p in parts) or sum(p.file_size for p in parts) > MOST_UNPACKED:
                raise Refused(413, "Unpacked, this file is far larger than the lists of a school.", "Save it again from the template, or split it into two files.",
                              code="too_large_unpacked")
            if any(_declares(packed, p) for p in parts if not p.is_dir()):
                raise Refused(422, "This file declares XML entities of its own, which Excel never writes.", "Save it again from Excel or from the template.", code="xml_entities")
    except BROKEN as e:
        raise Refused(422, *NOT_EXCEL, code="not_excel") from e
    try:
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except BROKEN as e:
        raise Refused(422, *NOT_EXCEL, code="not_excel") from e
    found: dict[str, list[tuple[int, dict]]] = {}
    faults: list[dict] = []
    readme = {_plain(t) for t in labels()["sheets"]["readme"].values()}
    try:
        for sheet in book.worksheets:
            key = _known("sheets").get(_plain(sheet.title))
            if key not in SHEETS:
                if _plain(sheet.title) not in readme:
                    faults.append(_fault("", 1, None, "unknown_sheet", f"UAvatar does not know the sheet {sheet.title}.", title=sheet.title))
                continue
            if key in found:
                faults.append(_fault(key, 1, None, "two_sheets", f"Two sheets hold the same list: {sheet.title}.", title=sheet.title))
                continue
            rows = sheet.iter_rows(values_only=True)
            titles = next(rows, None) or ()
            columns = [_known("columns").get(_plain(t)) for t in titles]
            for name, must in SHEETS[key]:
                if must and name not in columns:
                    faults.append(_fault(key, 1, name, "no_column", f"The column {labels()['columns'][name]['en']} is missing."))
            got = []
            for n, values in enumerate(rows, start=2):
                row, long = {}, False
                for column, v in zip(columns, values, strict=False):
                    if column not in dict(SHEETS[key]) or v in (None, ""):
                        continue
                    if isinstance(v, str) and len(v) > MOST_CELL:
                        faults.append(_fault(key, n, column, "too_long", f"More than {MOST_CELL} letters in one cell.", most=MOST_CELL))
                        long = True
                        continue
                    row[column] = v
                if not row or long:  # a row with a cell far too long is named once, and not worked through
                    continue
                if len(got) >= MOST_ROWS:
                    faults.append(_fault(key, n, None, "too_many", f"More than {MOST_ROWS} rows in one sheet.", most=MOST_ROWS))
                    break
                got.append((n, row))
            found[key] = got
    except BROKEN as e:
        raise Refused(422, *NOT_EXCEL, code="not_excel") from e
    finally:
        book.close()
    if not found and all(f["code"] == "unknown_sheet" for f in faults):
        raise Refused(422, "The file has no sheet that UAvatar knows.", "Download the template and fill it in.", code="no_sheets")
    return found, faults


def _fault(sheet: str, row: int, column: str | None, code: str, say: str, **values: Any) -> dict:
    return {"sheet": sheet, "row": row, "column": column, "code": code, "say": say, "values": {k: str(v) for k, v in values.items()}}


def _text(v: object) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        v = v.date()
    return str(v).strip() if v is not None else ""


def _date(column: str, v: object) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    text = _text(v)
    for form in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            pass
    raise Fault(column, "wrong_date", f"{text} is not a date.", value=text)


def _time(column: str, v: object) -> time:
    if isinstance(v, datetime):
        return v.time().replace(second=0, microsecond=0)
    if isinstance(v, time):
        return v.replace(second=0, microsecond=0)
    if isinstance(v, (int, float)) and 0 <= v < 1:  # Excel keeps a time as a part of a day
        return (datetime.min + timedelta(minutes=round(v * 24 * 60))).time()
    text = _text(v)
    if found := re.fullmatch(r"(\d{1,2})[:.](\d{2})", text):
        hour, minute = int(found[1]), int(found[2])
        if hour < 24 and minute < 60:
            return time(hour, minute)
    raise Fault(column, "wrong_time", f"{text} is not a time such as 08:30.", value=text)


def _number(column: str, v: object) -> int:
    text = _text(v)
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    raise Fault(column, "wrong_number", f"{text} is not a whole number.", value=text)


def _choice(column: str, v: object, default: str = "") -> str:
    text = _text(v)
    if not text:
        return default
    for value in CHOICES[column]:
        if _plain(text) in _words(value):
            return value
    raise Fault(column, "wrong_choice", f"{text} is not one of the choices.", value=text)


def _yes(column: str, v: object, default: bool) -> bool:
    return _choice(column, v, "yes" if default else "no") == "yes"


# ---------------------------------------------------------------- what the rows point to


def _class(c: psycopg.Connection, v: object, column: str = "class") -> str:
    text = _text(v)
    if uid := ids.tidy(text):
        row = c.execute("select id from core.class where uid = %s", (uid,)).fetchone()
    else:  # by its name: in the newest school year that has it
        row = c.execute("select k.id from core.class k join core.year y on y.id = k.year_id where lower(k.name) = lower(%s) order by y.starts_on desc limit 1", (text,)).fetchone()
    if not row:
        raise Fault(column, "no_class", f"There is no class {text}.", value=text)
    return str(row["id"])


def _subject(c: psycopg.Connection, v: object) -> str:
    text = _text(v)
    row = c.execute("select id from core.subject where lower(code) = lower(%s) or lower(name) = lower(%s) order by lower(code) = lower(%s) desc limit 1", (text, text, text)).fetchone()
    if not row:
        raise Fault("subject", "no_subject", f"There is no subject {text}.", value=text)
    return str(row["id"])


def _staff(c: psycopg.Connection, v: object, column: str) -> str:
    text = _text(v)
    uid = ids.tidy(text)
    row = c.execute("select id from core.person where kind = 'staff' and left_on is null and (uid = %s or lower(email) = lower(%s))", (uid or None, text)).fetchone()
    if not row:
        raise Fault(column, "no_teacher", f"There is no teacher {text}.", value=text)
    return str(row["id"])


def _year(c: psycopg.Connection, v: object) -> str:
    text = _text(v)
    row = c.execute("select id from core.year where lower(name) = lower(%s)", (text,)).fetchone()
    if not row:
        raise Fault("year", "no_year", f"There is no school year {text}.", value=text)
    return str(row["id"])


# Between children ";" (also the Arabic "؛"), between name and class "," (also the Arabic "،" and the full-width "，"), as the read-me teaches.
BETWEEN_CHILDREN, BEFORE_CLASS = re.compile(r"[;؛]"), re.compile(r"[,،，]")


def _children(c: psycopg.Connection, v: object) -> list[str]:
    found = []
    for part in filter(None, (p.strip() for p in BETWEEN_CHILDREN.split(_text(v)))):
        if uid := ids.tidy(part):
            rows = c.execute("select id from core.person where kind = 'student' and uid = %s", (uid,)).fetchall()
        else:
            *names, group = BEFORE_CLASS.split(part) if BEFORE_CLASS.search(part) else (part, "")
            name = ",".join(names)
            rows = c.execute("""select p.id from core.person p where p.kind = 'student' and lower(trim(p.given_name || ' ' || p.family_name)) = lower(%(name)s)
                                and (%(group)s = '' or exists (select from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id and lower(k.name) = lower(%(group)s)))""",
                             {"name": re.sub(r"\s+", " ", name.strip()), "group": group.strip()}).fetchall()
        if not rows:
            raise Fault("children", "no_student", f"There is no student {part}.", value=part)
        if len(rows) > 1:
            raise Fault("children", "two_students", f"Two students are called {part}. Write the U Avatar ID.", value=part)
        found.append(str(rows[0]["id"]))
    return found


def _person_id(c: psycopg.Connection, kind: str, row: dict) -> str | None:
    """The person a row means: by the ID, or else by the e-mail of a person of the same kind; who has left counts too, so that nobody comes twice."""
    if row.get("uid"):
        try:
            return s.by_uid(c, "core.person", _text(row["uid"]))
        except Refused as e:
            raise Fault("uid", e.problem.code, e.problem.say, value=_text(row["uid"])) from e
    if email := _text(row.get("email")):
        found = c.execute("select id from core.person where kind = %s and lower(email) = lower(%s) order by left_on is not null, uid limit 1", (kind, email)).fetchone()
        return str(found["id"]) if found else None
    return None


# ---------------------------------------------------------------- one row of each sheet


Row = Callable[[psycopg.Connection, Person, dict, list[dict]], s.State]


def _years(c, me, r, warn):
    return s.save_year(c, s.YearIn(name=_text(r.get("name")), starts_on=_date("starts_on", r.get("starts_on")), ends_on=_date("ends_on", r.get("ends_on"))), match=True)[1]


def _subjects(c, me, r, warn):
    return s.save_subject(c, s.SubjectIn(code=_text(r.get("code")), name=_text(r.get("name"))), match=True)[1]


def _curriculum(c, me, r, warn):
    topic = s.TopicIn(subject_id=_subject(c, r.get("subject")), grade=_number("grade", r.get("grade")), code=_text(r.get("code")), name=_text(r.get("name")),
                      place=_number("place", r.get("place", 0)))
    return s.save_topic(c, topic, match=True)[1]


def _same_student(c: psycopg.Connection, f: dict) -> str | None:
    """A student without ID and e-mail: the one student of the same name in the same class (who has left counts too). So a file brought a second time
    changes the students it names instead of making them twice."""
    if not f.get("class_id"):
        return None
    rows = c.execute("""select p.id, p.left_on from core.person p join core.class_student k on k.person_id = p.id
                        where k.class_id = %s and p.kind = 'student'
                          and lower(trim(p.given_name)) = lower(trim(%s)) and lower(trim(p.family_name)) = lower(trim(%s))""",
                     (f["class_id"], f["given_name"], f["family_name"])).fetchall()
    return _one(rows)


def _one(rows: list[dict]) -> str | None:
    """The one person meant: the only one, or else the only one who has not left."""
    here = [r for r in rows if r["left_on"] is None]
    return str(rows[0]["id"]) if len(rows) == 1 else str(here[0]["id"]) if len(here) == 1 else None


def _same_parent(c: psycopg.Connection, f: dict) -> str | None:
    """A parent without ID and e-mail: the one parent of the same name who is already the parent of one of the children of the row (who has left counts too)."""
    if not f.get("children"):
        return None
    rows = c.execute("""select distinct p.id, p.left_on from core.person p join core.guardian_of g on g.guardian_id = p.id
                        where g.student_id = any(%s::uuid[]) and p.kind = 'guardian'
                          and lower(trim(p.given_name)) = lower(trim(%s)) and lower(trim(p.family_name)) = lower(trim(%s))""",
                     (f["children"], f["given_name"], f["family_name"])).fetchall()
    return _one(rows)


def _people(c, me, r, warn, kind: str, model, save) -> s.State:
    id = _person_id(c, kind, r)
    fields = _fields(c, kind, r)
    if id is None and not fields["email"]:
        id = _same_student(c, fields) if kind == "student" else _same_parent(c, fields) if kind == "guardian" else None
    person = model(**fields)
    if id is None and (twins := s.alike(c, kind, person.given_name, person.family_name)):
        warn.append({"code": "maybe_twice", "column": "given_name", "say": f"{person.given_name} {person.family_name} is there already ({twins[0]['uid']}).",
                     "values": {"name": f"{person.given_name} {person.family_name}".strip(), "uid": twins[0]["uid"]}})
    person.confirmed = True
    who, state = save(c, me, person, id)
    left_on = _date("left_on", r.get("left_on"))
    if left_on and s.leave(c, me, who, left_on) == "changed":
        state = s.worse(state, "changed")
    return state


def _fields(c, kind: str, r: dict) -> dict:
    common = {"given_name": _text(r.get("given_name")), "family_name": _text(r.get("family_name")), "language": _choice("language", r.get("language"), "en"),
              "email": _text(r.get("email"))}
    if kind == "student":
        return common | {"shown_name": _text(r.get("shown_name")), "class_id": _class(c, r.get("class")), "seat": _text(r.get("seat")), "since": _date("since", r.get("since"))}
    if kind == "staff":
        return common | {"rights": _choice("rights", r.get("rights")), "position": _choice("position", r.get("position")), "also_teaches": _yes("also_teaches", r.get("also_teaches"), False),
                         "job_title": _text(r.get("job_title")), "phone": _text(r.get("phone")), "started_on": _date("started_on", r.get("started_on"))}
    return common | {"children": _children(c, r.get("children")), "trustee": _yes("trustee", r.get("trustee"), False)}


def _staff_row(c, me, r, warn):
    return _people(c, me, r, warn, "staff", s.StaffIn, s.save_staff)


def _students(c, me, r, warn):
    return _people(c, me, r, warn, "student", s.StudentIn, s.save_student)


def _parents(c, me, r, warn):
    return _people(c, me, r, warn, "guardian", s.GuardianIn, s.save_guardian)


def _classes(c, me, r, warn):
    id = None
    if r.get("uid"):
        try:
            id = s.by_uid(c, "core.class", _text(r["uid"]))
        except Refused as e:
            raise Fault("uid", e.problem.code, e.problem.say, value=_text(r["uid"])) from e
    group = s.ClassIn(name=_text(r.get("name")), grade=_number("grade", r.get("grade")), year_id=_year(c, r.get("year")),
                      in_charge=_staff(c, r["in_charge"], "in_charge") if r.get("in_charge") else None)
    return s.save_class(c, group, id, match=id is None)[1]


def _teaching(c, me, r, warn):
    return s.add_teaching(c, s.TeachIn(class_id=_class(c, r.get("class")), subject_id=_subject(c, r.get("subject")), person_id=_staff(c, r.get("teacher"), "teacher")))[1]


def _timetable(c, me, r, warn):
    slot = s.SlotIn(class_id=_class(c, r.get("class")), subject_id=_subject(c, r.get("subject")), person_id=_staff(c, r["teacher"], "teacher") if r.get("teacher") else None,
                    weekday=int(_choice("day", r.get("day"))), starts=_time("starts", r.get("starts")), minutes=_number("minutes", r.get("minutes")))
    return s.save_slot(c, slot, match=True)[1]


def _devices(c, me, r, warn):
    id = s.by_uid(c, "core.device", _text(r["uid"])) if r.get("uid") else None
    device = s.DeviceIn(name=_text(r.get("name")), kind=_choice("kind", r.get("kind"), "classroom"), blocked=_yes("blocked", r.get("blocked"), False))
    return s.save_device(c, me, device, id, match=id is None)[1]


def _avatars(c, me, r, warn):
    id = s.by_uid(c, "core.avatar", _text(r["uid"])) if r.get("uid") else None
    languages = [_choice("language", part) for part in re.split(r"[,;،؛\s]+", _text(r.get("languages")) or "en") if part]
    avatar = s.AvatarIn(name=_text(r.get("name")), trainer_id=_text(r.get("trainer_id")), languages=languages, active=_yes("active", r.get("active"), True))
    return s.save_avatar(c, me, avatar, id, match=id is None)[1]


ROWS: dict[str, Row] = {"years": _years, "subjects": _subjects, "curriculum": _curriculum, "staff": _staff_row, "classes": _classes, "teaching": _teaching,
                        "students": _students, "parents": _parents, "timetable": _timetable, "devices": _devices, "avatars": _avatars}


# ---------------------------------------------------------------- the preview and the saving


class _Back(Exception):
    pass


def run(c: psycopg.Connection, me: Person, data: bytes, save: bool) -> dict:
    """The preview (save=False) and the saving: the same work. Kept only when saving and no row has a fault."""
    found, faults = read(data)
    warnings: list[dict] = []
    counts = {key: {"sheet": key, "rows": 0, "new": 0, "changed": 0, "same": 0, "faults": 0} for key in SHEETS if key in found}
    result = {"sheets": list(counts.values()), "faults": faults, "warnings": warnings, "saved": False}
    if any(f["code"] == "too_many" for f in faults):  # a file far too long is named at once, not worked through
        for line in counts.values():
            line["faults"] = sum(f["sheet"] == line["sheet"] for f in faults)
        return result
    try:
        with c.transaction():
            for key in SHEETS:
                for n, row in found.get(key, []):
                    counts[key]["rows"] += 1
                    warn: list[dict] = []
                    if empty := [name for name, must in SHEETS[key] if must and name not in row]:  # every cell marked * of a row, named one by one
                        faults.extend(_fault(key, n, name, "missing", "This cell has to be filled.") for name in empty)
                        continue
                    try:
                        with c.transaction(), s.plain():
                            state = ROWS[key](c, me, row, warn)
                        counts[key][state] += 1
                        warnings.extend(_fault(key, n, w["column"], w["code"], w["say"], **w["values"]) for w in warn)
                    except Fault as e:
                        faults.append(_fault(key, n, e.column, e.code, e.say, **e.values))
                    except ValidationError as e:
                        first = e.errors()[0]
                        field = str(first["loc"][0]) if first["loc"] else None
                        column = {"class_id": "class", "subject_id": "subject", "person_id": "teacher", "year_id": "year", "weekday": "day"}.get(field, field)
                        if first["type"] == "string_too_long":  # the page says the limit: "More than 80 letters in one cell."
                            faults.append(_fault(key, n, column, "too_long", f"More than {first['ctx']['max_length']} letters.", most=first["ctx"]["max_length"]))
                            continue
                        code = first["type"] if first["type"] not in BUILT_IN else "wrong_value"  # pydantic's own words are never shown: the page says it per column
                        faults.append(_fault(key, n, column, code, f"{first['msg']}.", value=_text(row.get(column or "", ""))))
                    except Refused as e:
                        code = e.problem.code
                        column = "in_charge" if code == "no_teacher" and key == "classes" else COLUMN_OF.get(code)
                        faults.append(_fault(key, n, column, code, e.problem.say))
            for line in counts.values():
                line["faults"] = sum(f["sheet"] == line["sheet"] for f in faults)
            if faults or not save:
                raise _Back
            events.audit(c, me, "masters.imported", "excel", **{k: {x: v[x] for x in ("new", "changed")} for k, v in counts.items()})
            result["saved"] = True
    except _Back:
        pass
    faults.sort(key=lambda f: (list(SHEETS).index(f["sheet"]) if f["sheet"] in SHEETS else 99, f["row"]))
    return result


async def _bytes(file: UploadFile) -> bytes:
    data = await file.read(MOST_BYTES + 1)
    if not data:
        raise Refused(422, "The file is empty.", code="not_excel")
    return data


@router.post("/excel/check")
@takes_files(megabytes=MOST_MB)
async def check(file: UploadFile = File(...), me: Person = need("school_admin")) -> dict:
    """The preview: nothing is saved."""
    data = await _bytes(file)
    with s.school(me) as c:
        return run(c, me, data, save=False)


@router.post("/excel/save")
@takes_files(megabytes=MOST_MB)
async def save(file: UploadFile = File(...), me: Person = need("school_admin")) -> dict:
    """Everything or nothing. With a fault nothing is saved, and the answer names it."""
    data = await _bytes(file)
    with s.school(me) as c:
        result = run(c, me, data, save=True)
    if not result["saved"]:
        raise Refused(422, f"Nothing was saved: {len(result['faults'])} rows have a fault.", "Look at the preview, mend the file and try again.", code="excel_faults")
    return result


# ---------------------------------------------------------------- writing


def write(rows: dict[str, list[dict]], language: str) -> bytes:
    """A workbook in the language of the user: a sheet that explains, then one sheet for each list, with choices where there are choices."""
    language = language if language in LANGUAGES else "en"
    book = Workbook()
    first = book.active
    first.title = labels()["sheets"]["readme"][language]
    first.sheet_view.rightToLeft = language != "en"
    for line in labels()["readme"][language]:
        first.append([line])
    first.column_dimensions["A"].width = 120
    head, fill = Font(bold=True, color="4C1D95"), PatternFill("solid", fgColor="EDE9FE")
    for key, columns in SHEETS.items():
        sheet = book.create_sheet(labels()["sheets"][key][language])
        sheet.sheet_view.rightToLeft = language != "en"
        sheet.append([labels()["columns"][name][language] + (" *" if must else "") for name, must in columns])
        for cell in sheet[1]:
            cell.font, cell.fill, cell.alignment = head, fill, Alignment(vertical="center")
        sheet.freeze_panes = "A2"
        for i, (name, _) in enumerate(columns, start=1):
            letter = sheet.cell(1, i).column_letter
            sheet.column_dimensions[letter].width = max(14, len(labels()["columns"][name][language]) + 4)
            if name in CHOICES:
                words = [word(v, language) for v in CHOICES[name]]  # in the language of the file: English, עברית, العربية
                rule = DataValidation(type="list", formula1='"' + ",".join(words) + '"', allow_blank=True, showErrorMessage=False)
                rule.add(f"{letter}2:{letter}{MOST_ROWS}")
                sheet.add_data_validation(rule)
        for row in rows.get(key, []):
            sheet.append([_out(row.get(name), name, language) for name, _ in columns])
            for cell in sheet[sheet.max_row]:
                _as_text(cell)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


RISKY = ("=", "+", "-", "@", "\t", "\r")  # how a formula begins in Excel and its cousins


def _as_text(cell) -> None:
    """A name is never a formula: every text is written as text, and one that looks like a formula also carries the quote prefix of Excel,
    so that =HYPERLINK(...) in a name stays words, also after the cell is edited."""
    if isinstance(cell.value, str):
        cell.data_type = "s"
        if cell.value.startswith(RISKY):
            cell.quotePrefix = True


def _out(v: object, column: str, language: str) -> object:
    if isinstance(v, bool):
        return word("yes" if v else "no", language)
    if column in ("rights", "position", "kind", "day", "language") and v not in (None, ""):
        return word(str(v), language)
    if isinstance(v, time):
        return v.strftime("%H:%M")
    if isinstance(v, list):
        return ", ".join(word(str(x), language) if column == "languages" else str(x) for x in v)
    return v


def everything(c: psycopg.Connection) -> dict[str, list[dict]]:
    """All lists of the school in the form of the file: a file that was exported comes in again unchanged."""
    q = lambda sql: c.execute(sql).fetchall()  # noqa: E731
    group = """case when (select count(*) from core.class x where lower(x.name) = lower(k.name)) = 1 then k.name else k.uid end"""
    teacher = "coalesce({p}.email, {p}.uid)"
    return {
        "years": q("select name, starts_on, ends_on from core.year order by starts_on"),
        "subjects": q("select code, name from core.subject order by code"),
        "curriculum": q("select b.code as subject, t.grade, t.code, t.name, t.place from masters.topic t join core.subject b on b.id = t.subject_id order by b.code, t.grade, t.place, t.code"),
        "staff": q("""select p.uid, p.given_name, p.family_name, p.email, p.language,
                             case when exists (select from core.role r where r.person_id = p.id and r.role = 'school_admin') then 'school_admin' else 'teacher' end as rights,
                             coalesce((select max(r.position) from core.role r where r.person_id = p.id), '') as position,
                             exists (select from core.role r where r.person_id = p.id and r.role = 'school_admin') and exists (select from core.role r where r.person_id = p.id and r.role = 'teacher') as also_teaches,
                             coalesce(h.job_title, '') as job_title, coalesce(h.phone, '') as phone, h.started_on, p.left_on
                      from core.person p left join masters.staff h on h.person_id = p.id where p.kind = 'staff' order by p.family_name, p.given_name"""),
        "classes": q(f"""select k.uid, y.name as year, k.name, k.grade, {teacher.format(p='p')} as in_charge from core.class k join core.year y on y.id = k.year_id
                         left join core.person p on p.id = k.in_charge order by y.starts_on, k.grade, k.name"""),
        "teaching": q(f"""select {group} as class, b.code as subject, {teacher.format(p='p')} as teacher from core.teaches t join core.class k on k.id = t.class_id
                          join core.subject b on b.id = t.subject_id join core.person p on p.id = t.person_id where t.during is null order by k.name, b.code"""),
        "students": q(f"""select p.uid, p.given_name, p.family_name, p.shown_name, p.language, p.email, n.class, n.seat, p.since, p.left_on from core.person p
                          left join lateral (select {group} as class, s.seat from core.class_student s join core.class k on k.id = s.class_id join core.year y on y.id = k.year_id
                                             where s.person_id = p.id order by y.starts_on desc limit 1) n on true
                          where p.kind = 'student' order by n.class, p.family_name, p.given_name"""),
        "parents": q("""select p.uid, p.given_name, p.family_name, p.email, p.language,
                               coalesce((select string_agg(q.uid, '; ' order by q.uid) from core.guardian_of g join core.person q on q.id = g.student_id where g.guardian_id = p.id), '') as children,
                               exists (select from core.role r where r.person_id = p.id and r.position = 'trustee') as trustee, p.left_on
                        from core.person p where p.kind = 'guardian' order by p.family_name, p.given_name"""),
        "timetable": q(f"""select {group} as class, l.weekday::text as day, l.starts, l.minutes, b.code as subject, {teacher.format(p='p')} as teacher from core.slot l
                           join core.class k on k.id = l.class_id join core.subject b on b.id = l.subject_id left join core.person p on p.id = l.person_id
                           order by k.name, l.weekday, l.starts"""),
        "devices": q("select uid, name, kind, blocked from core.device order by name"),
        "avatars": q("select uid, name, trainer_id, languages, active from core.avatar order by name"),
    }


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _file(data: bytes, name: str) -> Response:
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/excel/template")
def template(language: str = "en", me: Person = need("school_admin")) -> Response:
    return _file(write({}, language), "umaster-template.xlsx")


@router.get("/excel/export")
def export(language: str = "en", me: Person = need("school_admin")) -> Response:
    """Everything of the school, with the U Avatar IDs: it holds data of people, so it goes into the audit log."""
    with s.school(me) as c:
        rows = everything(c)
        events.audit(c, me, "masters.exported", "excel", students=len(rows["students"]), staff=len(rows["staff"]), parents=len(rows["parents"]))
    return _file(write(rows, language), f"umaster-{date.today().isoformat()}.xlsx")


@router.get("/excel/practice")
def practice_file(language: str = "en", me: Person = need("school_admin")) -> Response:
    """Only in practice mode: an invented school with 20 classes, to try the way in. Every name is made up."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    from .practice import school as invented
    return _file(write(invented(language), language), "umaster-practice-school.xlsx")
