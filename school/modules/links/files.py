"""Reading and writing the files of a student list, without the database: here OneRoster 1.2 as CSV in a zip; Excel stands in excel.py.

Safe before anything is read: the size of a file, the number, the kind and the unpacked size of its parts (a zip bomb stops here), the rows of each file, the length
of a cell, the time of the processor, and signs that do not belong into a name (NUL, U+FFFF and the other control signs). Every fault names its file or sheet, its row
and its column. What a file says but this version does not take over is never left out without a word: it becomes a note (Roster.note) that the preview shows.
On the way out, a text is always text: in Excel its cell has the type text, in a CSV a name that a spreadsheet would read as a formula (= + - @ at its start) gets a '
before it, and the import takes that ' away again. An ID goes out exactly as it came in. So a list goes out and comes back unchanged, sign for sign.
"""
from __future__ import annotations

import csv
import io
import re
import time
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

from school.problems import Refused

MOST_PARTS = 40  # parts in one zip; an xlsx of one sheet has about 12
MOST_PART = 8 * 1024 * 1024  # unpacked size of one part
MOST_UNPACKED = 24 * 1024 * 1024  # unpacked size of all parts together
MOST_STUDENTS = 5000  # students in one list
# Rows of one file of OneRoster: beside the students stand teachers and parents, and a student has one enrollment for each of his classes.
MOST_ROWS = {"manifest": 200, "academicSessions": 500, "orgs": 500, "classes": 5000, "users": 20_000, "roles": 30_000, "enrollments": 60_000}
MOST_COLUMNS = 60
MOST_SECONDS = 20  # of the processor, for one list; 5000 students take about two
LONGEST = {"id": 255, "name": 100, "email": 254, "class": 40, "year": 40, "other": 255}
FORMULA = re.compile(r"'*[=+\-@\t\r]")  # what a spreadsheet would read as a formula; and what already has our ' before it, so that the way back is exact
FIXED_TIME = (1980, 1, 1, 0, 0, 0)  # every part of an exported zip has the same time: the same list gives the same bytes
NO_FAMILY = "metadata.uavatar.noFamilyName"  # our own column (the standard allows metadata.*): the standard forbids an empty familyName, so the given name stands there


@dataclass
class Fault:
    where: str  # file or sheet
    row: int  # 1 is the row of the titles
    column: str
    code: str
    value: str = ""

    def said(self) -> dict:
        return {"where": self.where, "row": self.row, "column": self.column, "code": self.code, "value": self.value, "say": SAY.get(self.code, self.code).format(**self.__dict__)}


SAY = {
    "missing_file": "{where} is missing in the zip.",
    "missing_column": "{where}: the column {column} is missing.",
    "column_twice": "{where}: the column {column} stands twice.",
    "not_utf8": "{where} is not written in UTF-8.",
    "too_many_rows": "{where}: more than {value} rows.",
    "too_many_students": "{where}: more than {value} students in one list.",
    "too_long": "{where}, row {row}, {column}: too long.",
    "bad_sign": "{where}, row {row}, {column}: a sign that does not belong into a list (a control sign, NUL or U+FFFF).",
    "formula": "{where}, row {row}, {column}: a formula. Write the value itself.",
    "cell_error": "{where}, row {row}, {column}: {value} is an error of Excel, not a value.",
    "date_cell": "{where}, row {row}, {column}: Excel has made the date {value} of it. Write it as text.",
    "long_number": "{where}, row {row}, {column}: Excel has rounded this long number ({value}). Write the ID as text.",
    "unsafe_id": "{where}, row {row}, {column}: {value} is not an ID but looks like a formula.",
    "empty": "{where}, row {row}, {column}: empty, but needed.",
    "duplicate_id": "{where}, row {row}, {column}: {value} stands twice.",
    "duplicate_email": "{where}, row {row}, {column}: the e-mail {value} stands twice.",
    "two_emails": "{where}, row {row}, {column}: the same student stands with another e-mail in an earlier row ({value}).",
    "email_taken": "{where}, row {row}, {column}: the e-mail {value} belongs to another person of this school.",
    "bad_email": "{where}, row {row}, {column}: {value} is not an e-mail address.",
    "bad_date": "{where}, row {row}, {column}: {value} is not a date like 2026-09-01.",
    "year_order": "{where}, row {row}, {column}: the year ends before it begins.",
    "year_twice": "{where}, row {row}, {column}: the school year {value} stands twice, with two IDs.",
    "bad_grade": "{where}, row {row}, {column}: {value} is not a grade from KG to 13.",
    "two_grades": "{where}, row {row}, {column}: the class {value} stands with two different grades.",
    "grade_needed": "{where}, row {row}, {column}: the class {value} is new and needs its grade.",
    "class_twice": "{where}, row {row}, {column}: two classes of one school year have the name {value}. Give one of them another name.",
    "class_taken": "{where}, row {row}, {column}: the school has another class {value} in this school year. Give this one another name.",
    "class_other_year": "{where}, row {row}, {column}: the class {value} belongs to another school year in U Avatar. A class of a new year needs an ID of its own.",
    "unknown_class": "{where}, row {row}, {column}: there is no class {value} in the list.",
    "unknown_year": "{where}, row {row}, {column}: there is no school year {value}.",
    "unknown_user": "{where}, row {row}, {column}: there is nobody with the id {value} in users.csv.",
    "unknown_session": "{where}, row {row}, {column}: there is no school year or term {value} in academicSessions.csv.",
    "delta": "{where}, row {row}, {column}: {value}. Only whole lists (bulk) are read, no changes (delta).",
    "version": "{where}, row {row}, {column}: this is version {value} of OneRoster. Versions 1.2 and 1.1 are read.",
    "two_schools": "{where}, row {row}, {column}: this list is of another school ({value}).",
    "other_school": "{where}, row {row}: this list has U Avatar IDs that this school does not know, as in the list of another school. Nothing of it can be brought in here.",
    "not_a_student": "{where}, row {row}, {column}: {value} is not the ID of a student.",
    "many_schools": "{where}: the list must hold exactly one school, but holds {value}.",
    "two_names": "{where}, row {row}, {column}: the ID {value} stands with two different names.",
    "no_students": "{where}: there is no student in this list.",
    "no_seats": "{where}: with this list the school would have more students than its licence has places ({value}).",
    "licence_ended": "{where}: the licence of this school does not run now, so no new student can be added.",
    "not_savable": "{where}: the school cannot take this list as it is. Nothing was saved.",
    "file_damaged": "{where} cannot be read as CSV.",
}


class Faults(list):
    def add(self, where: str, row: int, column: str, code: str, value: object = "") -> None:
        self.append(Fault(where, row, column, code, shown(value)))


class Clock:
    """The time that one list may take: seconds of the processor, not of the clock on the wall, so that a full computer refuses nothing.
    Every few hundredths of a second it lets go for a moment, so that the calls of everybody else in this service get their turn."""

    def __init__(self, seconds: float | None = None) -> None:
        self.end = time.thread_time() + (MOST_SECONDS if seconds is None else seconds)
        self.turn = time.perf_counter() + 0.02

    def tick(self) -> None:
        if time.thread_time() > self.end:
            raise Refused(422, "This list takes too long to read.", "Send only the list itself, or a part of it.", code="list_too_slow")
        if time.perf_counter() > self.turn:
            time.sleep(0.002)
            self.turn = time.perf_counter() + 0.02


BAD = re.compile("[\x00-\x1f\x7f-\x9f\ufffe\uffff\ud800-\udfff]")  # the control signs of Unicode (category Cc), U+FFFE and U+FFFF, and half signs


def shown(value: object) -> str:
    """A value in a fault, short and without control signs, so that the message itself is safe to show."""
    text = BAD.sub("\ufffd", str(value)[:60])
    return text if len(text) <= 40 else text[:39] + "…"


def bad(text: str) -> bool:
    """Control signs (NUL, tab, line breaks, ...), U+FFFE and U+FFFF never reach the database or a file."""
    return bool(BAD.search(text))


def clean_out(text: str) -> str:
    """For a file that goes out: what may not stand in a file is left out (the database may hold it from elsewhere)."""
    return BAD.sub("", text)


def guard_csv(text: str) -> str:
    text = clean_out(text)
    return "'" + text if FORMULA.match(text) else text


def unguard_csv(text: str) -> str:
    return text[1:] if text.startswith("'") and FORMULA.match(text) else text


def unsafe_id(text: str) -> bool:
    """An ID goes out as it came in, never with a ' before it. So one that a spreadsheet could work out as a formula does not come in; -a1b2 or +972 may."""
    return text[:1] in ("=", "@") or (text[:1] in ("+", "-") and not re.fullmatch(r"[+-][0-9A-Za-z._:-]*", text))


def id_out(text: str) -> str:
    return guard_csv(text) if unsafe_id(text) else clean_out(text)


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def grade_code(grade: int) -> str:
    return "KG" if grade == 0 else f"{grade:02d}"


INVISIBLE = re.compile("[\u00ad\u061c\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")  # signs that only turn or join the line: nobody sees them
SPACES = re.compile("[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]")  # hard and narrow spaces


def visible(text: str) -> str:
    """What a person sees of a text. A list that was copied out of a web page or a letter is full of signs that nobody sees, and "Dana" with one of them is still Dana."""
    return text if text.isascii() else SPACES.sub(" ", INVISIBLE.sub("", text))


def same_text(*parts: str) -> str:
    """The name of a class or a year for comparing: without the difference of large and small letters, of spaces, and of two ways to write the same letter."""
    return " ".join(unicodedata.normalize("NFC", visible(" ".join(parts))).casefold().split())


ONE_SIGN = str.maketrans({"\u0649": "\u064a", "\u0629": "\u0647", "\u0640": None} | dict.fromkeys("'`\u00b4\u2018\u2019\u02bc\u05f3\"\u201c\u201d\u05f4") | dict.fromkeys("-\u2010\u2011\u2012\u2013\u2014\u05be_.,", " "))


@lru_cache(maxsize=30_000)
def same_name(*parts: str) -> str:
    """The name of a person for comparing. Two ways to write one name are one name: also without accents and vowel signs, with another hyphen or apostrophe, or with the
    other form of an Arabic letter at its end. It only finds who may be meant; how a name is written stays as it is."""
    text = unicodedata.normalize("NFKD", visible(" ".join(parts))).casefold().translate(ONE_SIGN)
    return " ".join("".join(x for x in text if unicodedata.category(x) not in ("Mn", "Cf")).split()) or same_text(*parts)


def any_order(name: str) -> str:
    """The words of a name (already for comparing) in one fixed order: given name and family name may stand in each other's column."""
    return " ".join(sorted(name.split()))


# Grades as schools write them: 8, 08, ٨, Grade 8, ח, ז׳, כיתה ח, גן, الثامن
_HEBREW = ("גן", "א", "ב", "ג", "ד", "ה", "ו", "ז", "ח", "ט", "י", "יא", "יב", "יג")
_ARABIC = ("روضة", "الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر", "الحادي عشر", "الثاني عشر", "الثالث عشر")
GRADES = {same_name(word): n for words in (_HEBREW, _ARABIC) for n, word in enumerate(words)} | {same_name(w): 0 for w in ("KG", "K", "kindergarten", "גן חובה", "גן ילדים", "الروضة", "تمهيدي", "البستان", "بستان")}
BEFORE_GRADE = re.compile("^(?:%s) +" % "|".join(same_name(w) for w in ("grade", "class", "year", "כיתה", "כתה", "שכבה", "שכבת", "الصف", "صف", "المرحلة")))


def grade_of(text: str) -> int | None:
    t = BEFORE_GRADE.sub("", same_name(text))
    if t in GRADES:
        return GRADES[t]
    return int(t) if re.fullmatch(r"\d{1,2}", t) and 0 <= int(t) <= 13 else None


# ---- the zip

DAMAGED = ("This file is damaged or is not a zip or an Excel file.", "Save it again and send it once more.")
BROKEN = (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, ValueError, OSError, EOFError, RuntimeError, NotImplementedError)


def open_zip(data: bytes) -> zipfile.ZipFile:
    """A zip whose parts are few and small enough, also unpacked. A damaged file is a clean refusal."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = z.infolist()
    except BROKEN:
        raise Refused(422, *DAMAGED, code="file_damaged") from None
    if len(parts) > MOST_PARTS or any(p.file_size > MOST_PART for p in parts) or sum(p.file_size for p in parts) > MOST_UNPACKED:
        raise Refused(422, "Unpacked, this file is far too large for a list of students.", "Send only the list itself.", code="file_too_large_unpacked")
    if any(p.flag_bits & 0x1 for p in parts):
        raise Refused(422, "This file is locked with a password.", "Save it without a password.", code="file_locked")
    if any(p.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for p in parts):  # the others may ask for gigabytes of memory by themselves
        raise Refused(422, *DAMAGED, code="file_damaged")
    if len({p.filename for p in parts}) != len(parts):
        raise Refused(422, "One file stands twice in this zip, so nobody can say which one counts.", "Make the zip again.", code="part_twice")
    return z


def read_part(z: zipfile.ZipFile, name: str) -> bytes:
    """Never more than the size that the zip itself declared, and never more than MOST_PART (a part may lie about its size)."""
    try:
        with z.open(name) as f:
            data = f.read(MOST_PART + 1)
    except BROKEN:
        raise Refused(422, *DAMAGED, code="file_damaged") from None
    if len(data) > MOST_PART:
        raise Refused(422, "Unpacked, this file is far too large for a list of students.", "Send only the list itself.", code="file_too_large_unpacked")
    return data


def kind_of(data: bytes) -> str:
    """oneroster, excel, or a refusal that says what the file is and what to do with it."""
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise Refused(422, "This is an old Excel file (.xls), or one that is locked with a password.", "Open it in Excel and save it as .xlsx, without a password.", code="old_excel")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[:2] != b"PK" and not (set(data[:4000]) & (set(range(9)) | set(range(14, 32)))):
        raise Refused(422, "This is a text or CSV file.", "Open it in Excel and save it as .xlsx. A list of OneRoster comes as a zip.", code="plain_text")
    names = set(open_zip(data).namelist())
    if "manifest.csv" in names:
        return "oneroster"
    if "xl/workbook.xml" in names:
        return "excel"
    raise Refused(422, "This is neither a OneRoster zip (with manifest.csv) nor an Excel file (.xlsx).", "Send the zip of OneRoster 1.2 or the Excel list.", code="file_unknown")


# ---- a list, as it comes from a file or goes into one

@dataclass
class Year:
    sid: str
    name: str
    starts: str  # 2026-09-01
    ends: str
    row: int = 0


@dataclass
class Klass:
    sid: str  # "" in Excel: the class is found by its year and name
    name: str
    grade: int | None
    year: str  # the sid of its year (OneRoster) or the name of its year (Excel; "" is the year of today)
    row: int = 0

    @property
    def key(self) -> str:
        return self.sid or f"{self.year}|{same_text(self.name)}"


@dataclass
class Student:
    sid: str  # "" in Excel without an ID
    given: str
    family: str
    email: str
    classes: list[str] = field(default_factory=list)  # the keys of his classes
    row: int = 0
    off: bool = False  # OneRoster: switched off (enabledUser=false), or no longer a student there (his role has ended)

    @property
    def key(self) -> str:
        """The name of this student in a question to the office and in its answer: his ID, or his row."""
        return f"id:{self.sid}" if self.sid else f"row:{self.row}"


@dataclass
class Adult:
    """A teacher or a parent in a list that comes over the line (oneroster.py). From a file only the students are taken."""
    sid: str
    kind: str  # staff or guardian
    given: str
    family: str
    email: str
    row: int = 0
    off: bool = False
    children: set[str] = field(default_factory=set)  # the ids of his children, as his own row says them
    teaches: set[str] = field(default_factory=set)  # the ids of the classes that he teaches now


@dataclass
class Roster:
    org_sid: str = ""
    org_name: str = ""
    years: list[Year] = field(default_factory=list)
    classes: list[Klass] = field(default_factory=list)
    students: list[Student] = field(default_factory=list)
    where: str = ""  # users.csv or the name of the sheet
    titles: dict[str, str] = field(default_factory=dict)  # Excel: the titles as they stand in the sheet, for the faults
    others: int = 0  # people in the file who are not students: left aside
    seats: bool = True  # does the list say who sits in which class? If not (enrollments absent), nobody leaves a class because of it
    notes: dict[str, list[str]] = field(default_factory=dict)  # what the file says and this version does not take over: code -> where it was seen
    linked_only: bool = False  # a list that comes by itself: a student leaves only classes that the other program gave, never one that the school made here
    adults: list[Adult] = field(default_factory=list)
    agents: dict[str, set[str]] = field(default_factory=dict)  # the id of a student -> the ids of his parents, as his row says them
    subjects: dict[str, list[str]] = field(default_factory=dict)  # the id of a class -> its subjects there
    taught: set[str] = field(default_factory=set)  # only the changes came: the ids of teachers whose classes changed

    def note(self, code: str, value: str = "") -> None:
        self.notes.setdefault(code, []).append(shown(value))


def check_student(s: Student, where: str, columns: tuple[str, str, str], emails: dict[str, int], faults: Faults) -> None:
    given, family, email = columns
    if not s.given:
        faults.add(where, s.row, given, "empty")
    for value, column in ((s.given, given), (s.family, family)):
        if len(value) > LONGEST["name"]:
            faults.add(where, s.row, column, "too_long", value)
    if s.email:
        if len(s.email) > LONGEST["email"] or not EMAIL.match(s.email):
            faults.add(where, s.row, email, "bad_email", s.email)
        elif s.email in emails:
            faults.add(where, s.row, email, "duplicate_email", s.email)
        else:
            emails[s.email] = s.row


# ---- OneRoster 1.2, CSV: the columns in the order of the standard

MANIFEST_FILES = ("academicSessions", "categories", "classes", "classResources", "courses", "courseResources", "demographics", "enrollments", "lineItemLearningObjectiveIds",
                  "lineItems", "lineItemScoreScales", "orgs", "resources", "resultLearningObjectiveIds", "results", "resultScoreScales", "roles", "scoreScales",
                  "userProfiles", "userResources", "users")
COLUMNS = {
    "academicSessions": ["sourcedId", "status", "dateLastModified", "title", "type", "startDate", "endDate", "parentSourcedId", "schoolYear"],
    "orgs": ["sourcedId", "status", "dateLastModified", "name", "type", "identifier", "parentSourcedId"],
    "courses": ["sourcedId", "status", "dateLastModified", "schoolYearSourcedId", "title", "courseCode", "grades", "orgSourcedId", "subjects", "subjectCodes"],
    "classes": ["sourcedId", "status", "dateLastModified", "title", "grades", "courseSourcedId", "classCode", "classType", "location", "schoolSourcedId", "termSourcedIds",
                "subjects", "subjectCodes", "periods"],
    "users": ["sourcedId", "status", "dateLastModified", "enabledUser", "username", "userIds", "givenName", "familyName", "middleName", "identifier", "email", "sms", "phone",
              "agentSourcedIds", "grades", "password", "userMasterIdentifier", "preferredGivenName", "preferredMiddleName", "preferredFamilyName", "primaryOrgSourcedId", "pronouns"],
    "roles": ["sourcedId", "status", "dateLastModified", "userSourcedId", "roleType", "role", "beginDate", "endDate", "orgSourcedId", "userProfileSourcedId"],
    "enrollments": ["sourcedId", "status", "dateLastModified", "classSourcedId", "schoolSourcedId", "userSourcedId", "role", "primary", "beginDate", "endDate"],
}
NEEDED = {"manifest": ["propertyName", "value"], "academicSessions": ["sourcedId", "title", "type", "startDate", "endDate"], "orgs": ["sourcedId", "name", "type"],
          "classes": ["sourcedId", "title", "termSourcedIds"], "users": ["sourcedId", "givenName", "familyName"],
          "roles": ["userSourcedId", "role"], "enrollments": ["classSourcedId", "userSourcedId", "role"]}
# Read when they are there. Every other column is left alone, whatever stands in it. `role` in users.csv: OneRoster 1.1.
ALSO = {"manifest": [], "academicSessions": ["status", "parentSourcedId"], "orgs": ["status"], "classes": ["status", "grades"], "users": ["status", "enabledUser", "email", "role", NO_FAMILY],
        "roles": ["status", "endDate"], "enrollments": ["status", "beginDate", "endDate"]}
IDS = {"sourcedId", "parentSourcedId", "userSourcedId", "classSourcedId", "termSourcedIds"}


def _csv(rows: list[list[str]], ids: set[int]) -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n").writerows([[id_out(v) if i in ids else guard_csv(v) for i, v in enumerate(row)] for row in rows])
    return out.getvalue().encode("utf-8")


def write_oneroster(r: Roster) -> bytes:
    """The zip of OneRoster 1.2 (bulk): manifest, academicSessions, orgs, courses, classes, users, roles and enrollments. Sorted by sourcedId, the same list gives the same bytes.
    A file without a row is not in the zip, and the manifest says "absent" for it, as the standard wants."""
    by_class = {k.sid: k for k in r.classes}
    courses = sorted({(k.year, k.grade) for k in r.classes if k.grade is not None}, key=lambda p: (p[0], p[1]))
    course = lambda year, grade: f"{r.org_sid}-{year}-grade-{grade_code(grade)}"
    files = {
        "academicSessions": [[y.sid, "", "", y.name, "schoolYear", y.starts, y.ends, "", y.ends[:4]] for y in sorted(r.years, key=lambda y: y.sid)],
        "orgs": [[r.org_sid, "", "", r.org_name, "school", "", ""]],
        "courses": [[course(y, g), "", "", y, f"Grade {grade_code(g)}", f"grade-{grade_code(g)}", grade_code(g), r.org_sid, "", ""] for y, g in courses],
        "classes": [[k.sid, "", "", k.name, grade_code(k.grade) if k.grade is not None else "", course(k.year, k.grade) if k.grade is not None else "", k.name, "homeroom", "",
                     r.org_sid, k.year, "", "", ""] for k in sorted(r.classes, key=lambda k: k.sid)],
        "users": [], "roles": [], "enrollments": [],
    }
    nameless = any(not s.family for s in r.students)
    for s in sorted(r.students, key=lambda s: s.sid):
        grades = sorted({grade_code(by_class[k].grade) for k in s.classes if k in by_class and by_class[k].grade is not None})
        files["users"].append([s.sid, "", "", "true", s.email or s.sid, "", s.given, s.family or s.given, "", "", s.email, "", "", "", ",".join(grades), "", "", "", "", "", r.org_sid, "",
                               *(["" if s.family else "true"] if nameless else [])])
        files["roles"].append([f"{s.sid}-student", "", "", s.sid, "primary", "student", "", "", r.org_sid, ""])
        for k in sorted(s.classes):
            files["enrollments"].append([f"{k}-{s.sid}", "", "", k, r.org_sid, s.sid, "student", "", "", ""])
    files = {n: rows for n, rows in files.items() if rows}
    manifest = [["propertyName", "value"], ["manifest.version", "1.0"], ["oneroster.version", "1.2"],
                *[[f"file.{n}", "bulk" if n in files else "absent"] for n in MANIFEST_FILES], ["source.systemName", "UAvatar"], ["source.systemCode", "uavatar-school"]]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("manifest.csv", FIXED_TIME), _csv(manifest, set()), zipfile.ZIP_DEFLATED)
        for name, rows in files.items():
            titles = COLUMNS[name] + ([NO_FAMILY] if name == "users" and nameless else [])
            ids = {i for i, t in enumerate(titles) if t.lower().endswith(("sourcedid", "sourcedids"))}
            z.writestr(zipfile.ZipInfo(f"{name}.csv", FIXED_TIME), _csv([titles, *rows], ids), zipfile.ZIP_DEFLATED)
    return out.getvalue()


def _table(z: zipfile.ZipFile, name: str, faults: Faults, clock: Clock, ours: bool = False) -> list[dict] | None:
    """One CSV file as rows of {column: value}, only the columns that are read, each with its row number in `_row`. None if it is not there."""
    where = f"{name}.csv"
    if where not in z.namelist():
        return None
    try:
        text = read_part(z, where).decode("utf-8-sig")  # a BOM is allowed and left out (OneRoster 1.2)
    except UnicodeDecodeError:
        faults.add(where, 1, "", "not_utf8")
        return []
    rows: list[dict] = []
    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        titles = [t.strip() for t in next(reader, [])[:MOST_COLUMNS]]
        for c in NEEDED[name]:
            if c not in titles:
                faults.add(where, 1, c, "missing_column")
        places = [(t, titles.index(t), 2000 if t in ("termSourcedIds", "grades") else LONGEST["other"]) for t in NEEDED[name] + ALSO[name] if t in titles]
        for t, _, _ in places:
            if titles.count(t) > 1:
                faults.add(where, 1, t, "column_twice")
        if any(f.where == where for f in faults):
            return []
        for n, values in enumerate(reader, 2):
            clock.tick()
            if n > MOST_ROWS[name] + 1:
                faults.add(where, n, "", "too_many_rows", MOST_ROWS[name])
                break
            row = {"_row": n}
            for title, i, most in places:
                value = visible(values[i]).strip(" ") if i < len(values) else ""
                if len(value) > most:
                    faults.add(where, n, title, "too_long", value)
                    value = ""
                elif value and bad(value):
                    faults.add(where, n, title, "bad_sign", value)
                    value = ""
                elif ours and title not in IDS:
                    value = unguard_csv(value)
                if value and title in IDS and unsafe_id(value):
                    faults.add(where, n, title, "unsafe_id", value)
                    value = ""
                row[title] = value.strip()
            if any(v for k, v in row.items() if k != "_row"):
                rows.append(row)
    except csv.Error:
        faults.add(where, 1, "", "file_damaged")
    return rows


def _date(row: dict, column: str, where: str, faults: Faults) -> str:
    """A date of the file, "" if there is none; a wrong one is a fault."""
    text = row.get(column, "")
    try:
        if not text or (len(text) == 10 and date.fromisoformat(text)):
            return text
    except ValueError:
        pass
    faults.add(where, row["_row"], column, "bad_date", text)
    return ""


def _when(begin: str, end: str, year: Year, today: str) -> str:
    """Is an enrollment "now", "ended" or "later"? Seen from today; in the holidays before a school year from its first day, after it from its last. An end is the first day without."""
    day = min(max(today, year.starts), year.ends) if year.starts and year.ends else today
    if end and end <= day and not (year.ends and end >= year.ends):
        return "ended"
    return "later" if begin and begin > day else "now"


def read_oneroster(data: bytes, faults: Faults, today: date, clock: Clock | None = None) -> Roster:
    clock, z, r = clock or Clock(), open_zip(data), Roster(where="users.csv")
    said = {row["propertyName"]: row for row in _table(z, "manifest", faults, clock) or []}
    for name, row in said.items():
        if name.startswith("file.") and row["value"].lower() == "delta":  # taken as a whole list, everybody who is not in it would leave his classes
            faults.add("manifest.csv", row["_row"], "value", "delta", f"{name}: delta")
    if (version := said.get("oneroster.version")) and version["value"] and not version["value"].startswith(("1.2", "1.1")):
        faults.add("manifest.csv", version["_row"], "value", "version", version["value"])
    if faults:
        return r
    ours = said.get("source.systemCode", {}).get("value") == "uavatar-school"
    t: dict[str, list[dict]] = {}
    for n in ("academicSessions", "orgs", "classes", "users", "roles", "enrollments"):
        t[n] = _table(z, n, faults, clock, ours)
        if t[n] is None and (n in ("orgs", "users") or said.get(f"file.{n}", {}).get("value", "absent" if n == "roles" else "") != "absent"):
            faults.add(f"{n}.csv", 0, "", "missing_file")
    if any(f.code in ("missing_file", "missing_column", "column_twice", "not_utf8") for f in faults):
        return r  # without one of the files, every other fault would only be its shadow
    for n, rows in t.items():
        for row in rows or []:
            if row.get("status", "") not in ("", "active"):
                faults.add(f"{n}.csv", row["_row"], "status", "delta", row["status"])
    return from_tables(t, r, faults, today, clock)


def from_tables(t: dict[str, list[dict] | None], r: Roster, faults: Faults, today: date, clock: Clock) -> Roster:
    """The same list, whether its rows came out of a zip or over the line (oneroster.py): the years, the classes, the students and where they sit."""
    now = today.isoformat()
    schools = [o for o in t["orgs"] if o["type"] == "school"]
    if len(schools) != 1:
        faults.add("orgs.csv", 0, "type", "many_schools", len(schools))
    else:
        r.org_sid, r.org_name = schools[0]["sourcedId"], schools[0]["name"]

    r.seats = t["enrollments"] is not None

    # school years; a term stands for the school year above it
    sessions = {s["sourcedId"]: s for s in t["academicSessions"] or []}
    years: dict[str, Year] = {}
    for s in t["academicSessions"] or []:
        if s["type"] != "schoolYear":
            continue
        where = "academicSessions.csv"
        starts, ends = _date(s, "startDate", where, faults), _date(s, "endDate", where, faults)
        for c in ("sourcedId", "title", "startDate", "endDate"):
            if not s[c]:
                faults.add(where, s["_row"], c, "empty")
        if starts and ends and ends <= starts:
            faults.add(where, s["_row"], "endDate", "year_order")
        if len(s["title"]) > LONGEST["year"]:
            faults.add(where, s["_row"], "title", "too_long", s["title"])
        if s["sourcedId"] in years:
            faults.add(where, s["_row"], "sourcedId", "duplicate_id", s["sourcedId"])
            continue
        years[s["sourcedId"]] = Year(s["sourcedId"], s["title"], starts, ends, s["_row"])
    r.years = list(years.values())

    def year_of(sid: str) -> str:
        seen = set()
        while sid in sessions and sid not in years and sid not in seen:
            seen.add(sid)
            sid = sessions[sid].get("parentSourcedId", "")
        return sid if sid in years else ""

    classes: dict[str, Klass] = {}
    for k in t["classes"] or []:
        row, sid = k["_row"], k["sourcedId"]
        for c in ("sourcedId", "title", "termSourcedIds"):
            if not k[c]:
                faults.add("classes.csv", row, c, "empty")
        if len(k["title"]) > LONGEST["class"]:
            faults.add("classes.csv", row, "title", "too_long", k["title"])
        grades = [g.strip() for g in k.get("grades", "").split(",") if g.strip()]
        grade = grade_of(grades[0]) if grades else None
        if grades and grade is None:
            faults.add("classes.csv", row, "grades", "bad_grade", grades[0])
        elif len(grades) > 1:
            r.note("first_grade", f"{k['title']}: {', '.join(grades)}")
        terms = [x.strip() for x in k["termSourcedIds"].split(",") if x.strip()]
        year = next(filter(None, map(year_of, terms)), "")
        if terms and not year:
            faults.add("classes.csv", row, "termSourcedIds", "unknown_session", terms[0])
        if sid in classes:
            faults.add("classes.csv", row, "sourcedId", "duplicate_id", sid)
        elif sid:
            classes[sid] = Klass(sid, k["title"], grade, year, row)
    r.classes = list(classes.values())

    # who is a student: roles.csv (OneRoster 1.2), or the column `role` of users.csv (1.1), or else the enrollments. A role that has ended counts no more.
    student: dict[str, bool] = {}  # his id -> has he a role that runs?
    if t["roles"] is not None:
        for x in t["roles"]:
            if x["role"] == "student":
                end = _date(x, "endDate", "roles.csv", faults)
                student[x["userSourcedId"]] = student.get(x["userSourcedId"], False) or not (end and end <= now)
    else:
        student = {u["sourcedId"]: True for u in t["users"] if u.get("role") == "student"} or {e["userSourcedId"]: True for e in t["enrollments"] or [] if e["role"] == "student"}
    by_sid: dict[str, Student] = {}
    emails: dict[str, int] = {}
    for u in t["users"]:
        clock.tick()
        row, sid = u["_row"], u["sourcedId"]
        if not sid:
            faults.add("users.csv", row, "sourcedId", "empty")
        elif sid not in student:
            r.others += 1
        elif sid in by_sid:
            faults.add("users.csv", row, "sourcedId", "duplicate_id", sid)
        else:
            off = u.get("enabledUser", "").lower() in ("false", "0") or not student[sid]
            s = Student(sid, u["givenName"], "" if u.get(NO_FAMILY) == "true" else u["familyName"], u.get("email", "").lower(), [], row, off)
            check_student(s, "users.csv", ("givenName", "familyName", "email"), {} if off else emails, faults)
            by_sid[sid] = s
    r.students = list(by_sid.values())
    if len(r.students) > MOST_STUDENTS:
        faults.add("users.csv", 0, "", "too_many_students", MOST_STUDENTS)
    for e in t["enrollments"] or []:
        clock.tick()
        if e["role"] != "student":
            continue
        s, k = by_sid.get(e["userSourcedId"]), classes.get(e["classSourcedId"])
        if s is None:
            faults.add("enrollments.csv", e["_row"], "userSourcedId", "unknown_user", e["userSourcedId"])
        elif k is None:
            faults.add("enrollments.csv", e["_row"], "classSourcedId", "unknown_class", e["classSourcedId"])
        else:
            begin, end = _date(e, "beginDate", "enrollments.csv", faults), _date(e, "endDate", "enrollments.csv", faults)
            when = _when(begin, end, years.get(k.year) or Year("", "", "", ""), now)
            if when != "now":
                r.note(when, f"{s.given} {s.family}, {k.name}")
            elif k.sid not in s.classes:
                s.classes.append(k.sid)
    if not r.students and not faults:
        faults.add("users.csv", 0, "", "no_students")
    return r
