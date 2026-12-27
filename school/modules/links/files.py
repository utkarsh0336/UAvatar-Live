"""Reading and writing the files of a student list, without the database: OneRoster 1.2 as CSV in a zip, and Excel.

Safe before anything is read: the size of a file, the number and the unpacked size of its parts (a zip bomb stops here), the length of a cell, and signs
that do not belong into a name (NUL, U+FFFF and the other control signs). Every fault names its file or sheet, its row and its column.
On the way out, a text is always text: in Excel its cell has the type text, in a CSV a sign at its start that a spreadsheet would read as a formula
(= + - @, tab, CR) gets a ' before it, and the import takes that ' away again. So a list goes out and comes back unchanged, sign for sign.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date

from school.problems import Refused

MOST_PARTS = 40  # parts in one zip; an xlsx of one sheet has about 12
MOST_PART = 8 * 1024 * 1024  # unpacked size of one part
MOST_UNPACKED = 24 * 1024 * 1024  # unpacked size of all parts together
MOST_ROWS = 5000  # rows of one file or sheet
MOST_COLUMNS = 40
LONGEST = {"id": 255, "name": 100, "email": 254, "class": 40, "year": 40, "other": 255}
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
FIXED_TIME = (1980, 1, 1, 0, 0, 0)  # every part of an exported zip has the same time: the same list gives the same bytes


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
    "not_utf8": "{where} is not written in UTF-8.",
    "too_many_rows": "{where}: more than 5000 rows.",
    "too_long": "{where}, row {row}, {column}: too long.",
    "bad_sign": "{where}, row {row}, {column}: a sign that does not belong into a list (a control sign, NUL or U+FFFF).",
    "formula": "{where}, row {row}, {column}: a formula. Write the value itself.",
    "empty": "{where}, row {row}, {column}: empty, but needed.",
    "duplicate_id": "{where}, row {row}, {column}: {value} stands twice.",
    "duplicate_email": "{where}, row {row}, {column}: the e-mail {value} stands twice.",
    "email_taken": "{where}, row {row}, {column}: the e-mail {value} belongs to another person of this school.",
    "bad_email": "{where}, row {row}, {column}: {value} is not an e-mail address.",
    "bad_date": "{where}, row {row}, {column}: {value} is not a date like 2026-09-01.",
    "year_order": "{where}, row {row}, {column}: the year ends before it begins.",
    "bad_grade": "{where}, row {row}, {column}: {value} is not a grade from KG to 13.",
    "grade_needed": "{where}, row {row}, {column}: the class {value} is new and needs its grade.",
    "unknown_class": "{where}, row {row}, {column}: there is no class {value} in the list.",
    "unknown_year": "{where}, row {row}, {column}: there is no school year {value}.",
    "unknown_user": "{where}, row {row}, {column}: there is nobody with the id {value} in users.csv.",
    "unknown_session": "{where}, row {row}, {column}: there is no school year or term {value} in academicSessions.csv.",
    "delta": "{where}, row {row}, {column}: {value}. Only whole lists (bulk) are read, no changes (delta).",
    "two_schools": "{where}, row {row}, {column}: this list is of another school ({value}).",
    "ambiguous_name": "{where}, row {row}, {column}: two students in {value} have this name. Write their ID.",
    "two_names": "{where}, row {row}, {column}: the ID {value} stands with two different names.",
    "no_students": "{where}: there is no student in this list.",
    "file_damaged": "{where} cannot be read as CSV.",
}


class Faults(list):
    def add(self, where: str, row: int, column: str, code: str, value: object = "") -> None:
        self.append(Fault(where, row, column, code, shown(value)))


def shown(value: object) -> str:
    """A value in a fault, short and without control signs, so that the message itself is safe to show."""
    text = "".join(s if unicodedata.category(s) != "Cc" and s not in "\ufffe\uffff" else "\ufffd" for s in str(value))
    return text if len(text) <= 40 else text[:39] + "…"


def bad(text: str) -> bool:
    """Control signs (NUL, tab, line breaks, ...), U+FFFE and U+FFFF never reach the database or a file."""
    return any(unicodedata.category(s) == "Cc" or s in "\ufffe\uffff" or "\ud800" <= s <= "\udfff" for s in text)


def clean_out(text: str) -> str:
    """For a file that goes out: what may not stand in a file is left out (the database may hold it from elsewhere)."""
    return "".join(s for s in text if unicodedata.category(s) != "Cc" and s not in "\ufffe\uffff")


def guard_csv(text: str) -> str:
    text = clean_out(text)
    return "'" + text if text.startswith(FORMULA_START) else text


def unguard_csv(text: str) -> str:
    return text[1:] if text.startswith("'") and text[1:].startswith(FORMULA_START) else text


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def grade_code(grade: int) -> str:
    return "KG" if grade == 0 else f"{grade:02d}"


def grade_of(text: str) -> int | None:
    t = text.strip().upper()
    if t in ("KG", "K", "0", "00"):
        return 0
    return int(t) if t.isdigit() and 1 <= int(t) <= 13 else None


# ---- the zip

def open_zip(data: bytes) -> zipfile.ZipFile:
    """A zip whose parts are few and small enough, also unpacked. A damaged file is a clean refusal."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = z.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, OSError, EOFError):
        raise Refused(422, "This file is damaged or is not a zip or an Excel file.", "Save it again and send it once more.", code="file_damaged") from None
    if len(parts) > MOST_PARTS or any(p.file_size > MOST_PART for p in parts) or sum(p.file_size for p in parts) > MOST_UNPACKED:
        raise Refused(422, "Unpacked, this file is far too large for a list of students.", "Send only the list itself.", code="file_too_large_unpacked")
    if any(p.flag_bits & 0x1 for p in parts):
        raise Refused(422, "This file is locked with a password.", "Save it without a password.", code="file_locked")
    return z


def read_part(z: zipfile.ZipFile, name: str) -> bytes:
    """Never more than the size that the zip itself declared, and never more than MOST_PART (a part may lie about its size)."""
    try:
        with z.open(name) as f:
            data = f.read(MOST_PART + 1)
    except (zipfile.BadZipFile, ValueError, OSError, EOFError, RuntimeError, NotImplementedError):
        raise Refused(422, "This file is damaged or is not a zip or an Excel file.", "Save it again and send it once more.", code="file_damaged") from None
    if len(data) > MOST_PART:
        raise Refused(422, "Unpacked, this file is far too large for a list of students.", "Send only the list itself.", code="file_too_large_unpacked")
    return data


def kind_of(data: bytes) -> str:
    """oneroster, excel, or a refusal."""
    z = open_zip(data)
    names = set(z.namelist())
    if "manifest.csv" in names:
        return "oneroster"
    if "xl/workbook.xml" in names:
        return "excel"
    raise Refused(422, "This is neither a OneRoster zip (with manifest.csv) nor an Excel file (.xlsx).", "Send the zip of OneRoster 1.2 or the Excel list.", code="file_unknown")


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
NEEDED = {"academicSessions": ["sourcedId", "title", "type", "startDate", "endDate"], "orgs": ["sourcedId", "name", "type"],
          "classes": ["sourcedId", "title", "termSourcedIds"], "users": ["sourcedId", "givenName", "familyName"],
          "roles": ["userSourcedId", "role"], "enrollments": ["classSourcedId", "userSourcedId", "role"]}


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


@dataclass
class Student:
    sid: str  # "" in Excel without an ID
    given: str
    family: str
    email: str
    classes: list[str] = field(default_factory=list)  # sids of classes (OneRoster) or "year|name" (Excel)
    row: int = 0


@dataclass
class Roster:
    """A list of students with their classes and years, as it comes from a file or goes into one."""
    org_sid: str = ""
    org_name: str = ""
    years: list[Year] = field(default_factory=list)
    classes: list[Klass] = field(default_factory=list)
    students: list[Student] = field(default_factory=list)
    where: str = ""  # users.csv or the name of the sheet
    others: int = 0  # people in the file who are not students: left aside


def _csv(rows: list[list[str]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerows([[guard_csv(v) for v in row] for row in rows])
    return out.getvalue().encode("utf-8")


def write_oneroster(r: Roster) -> bytes:
    """The zip of OneRoster 1.2 (bulk): manifest, academicSessions, orgs, courses, classes, users, roles and enrollments. Sorted by sourcedId, the same list gives the same bytes."""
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
    for s in sorted(r.students, key=lambda s: s.sid):
        grades = sorted({grade_code(by_class[k].grade) for k in s.classes if k in by_class and by_class[k].grade is not None})
        files["users"].append([s.sid, "", "", "true", s.email or s.sid, "", s.given, s.family, "", "", s.email, "", "", "", ",".join(grades), "", "", "", "", "", r.org_sid, ""])
        files["roles"].append([f"{s.sid}-student", "", "", s.sid, "primary", "student", "", "", r.org_sid, ""])
        for k in sorted(s.classes):
            files["enrollments"].append([f"{k}-{s.sid}", "", "", k, r.org_sid, s.sid, "student", "", "", ""])
    manifest = [["propertyName", "value"], ["manifest.version", "1.0"], ["oneroster.version", "1.2"],
                *[[f"file.{n}", "bulk" if n in files else "absent"] for n in MANIFEST_FILES], ["source.systemName", "UAvatar"], ["source.systemCode", "uavatar-school"]]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, rows in [("manifest", manifest), *[(n, [COLUMNS[n], *files[n]]) for n in ("academicSessions", "orgs", "courses", "classes", "users", "roles", "enrollments")]]:
            z.writestr(zipfile.ZipInfo(f"{name}.csv", FIXED_TIME), _csv(rows), zipfile.ZIP_DEFLATED)
    return out.getvalue()


def _table(z: zipfile.ZipFile, name: str, faults: Faults) -> list[dict] | None:
    """One CSV file as rows of {column: value}, each with its row number in `_row`. None if it is not there."""
    where = f"{name}.csv"
    if where not in z.namelist():
        return None
    raw = read_part(z, where)
    try:
        text = raw.decode("utf-8-sig")  # a BOM is allowed and left out (OneRoster 1.2)
    except UnicodeDecodeError:
        faults.add(where, 1, "", "not_utf8")
        return []
    rows = []
    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        titles = [t.strip() for t in next(reader, [])]
        if missing := [c for c in NEEDED.get(name, []) if c not in titles]:
            for c in missing:
                faults.add(where, 1, c, "missing_column")
            return []
        for n, values in enumerate(reader, 2):
            if n > MOST_ROWS + 1:
                faults.add(where, n, "", "too_many_rows")
                break
            if not any(v.strip() for v in values):
                continue
            row = {"_row": n}
            for title, value in zip(titles[:MOST_COLUMNS], values):
                value = unguard_csv(value)
                if bad(value):
                    faults.add(where, n, title, "bad_sign", value)
                    value = ""
                elif len(value) > LONGEST["other"]:
                    faults.add(where, n, title, "too_long", value)
                    value = ""
                row[title] = value.strip()
            rows.append(row)
    except csv.Error:
        faults.add(where, 1, "", "file_damaged")
    return rows


def _check_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
        return len(text) == 10
    except ValueError:
        return False


def read_oneroster(data: bytes, faults: Faults) -> Roster:
    z = open_zip(data)
    r = Roster(where="users.csv")
    t = {n: _table(z, n, faults) for n in ("academicSessions", "orgs", "classes", "users", "roles", "enrollments")}
    for n in ("academicSessions", "orgs", "classes", "users", "enrollments"):
        if t[n] is None:
            faults.add(f"{n}.csv", 0, "", "missing_file")
    if any(t[n] is None for n in ("academicSessions", "orgs", "classes", "users", "enrollments")):
        return r
    for n, rows in t.items():
        for row in rows or []:
            if row.get("status", "") not in ("", "active"):
                faults.add(f"{n}.csv", row["_row"], "status", "delta", row["status"])
    schools = [o for o in t["orgs"] if o.get("type") == "school"]
    if len(schools) != 1:
        faults.add("orgs.csv", 2, "type", "two_schools" if schools else "missing_column", f"{len(schools)} schools")
    else:
        r.org_sid, r.org_name = schools[0]["sourcedId"], schools[0].get("name", "")
    # school years; a term stands for the school year above it
    sessions = {s["sourcedId"]: s for s in t["academicSessions"]}
    for s in t["academicSessions"]:
        if s.get("type") != "schoolYear":
            continue
        for c in ("startDate", "endDate"):
            if not _check_date(s.get(c, "")):
                faults.add("academicSessions.csv", s["_row"], c, "bad_date", s.get(c, ""))
        if _check_date(s.get("startDate", "")) and _check_date(s.get("endDate", "")) and s["endDate"] <= s["startDate"]:
            faults.add("academicSessions.csv", s["_row"], "endDate", "year_order")
        if not s.get("title"):
            faults.add("academicSessions.csv", s["_row"], "title", "empty")
        elif len(s["title"]) > LONGEST["year"]:
            faults.add("academicSessions.csv", s["_row"], "title", "too_long", s["title"])
        r.years.append(Year(s["sourcedId"], s.get("title", ""), s.get("startDate", ""), s.get("endDate", ""), s["_row"]))

    def year_of(sid: str, row: int, column: str) -> str:
        seen = set()
        while sid in sessions and sessions[sid].get("type") != "schoolYear" and sid not in seen:
            seen.add(sid)
            sid = sessions[sid].get("parentSourcedId", "")
        if sid not in sessions or sessions[sid].get("type") != "schoolYear":
            faults.add("classes.csv", row, column, "unknown_session", sid)
            return ""
        return sid

    for k in t["classes"]:
        row = k["_row"]
        if not k.get("title"):
            faults.add("classes.csv", row, "title", "empty")
        elif len(k["title"]) > LONGEST["class"]:
            faults.add("classes.csv", row, "title", "too_long", k["title"])
        grades = [g for g in k.get("grades", "").split(",") if g.strip()]
        grade = grade_of(grades[0]) if grades else None
        if grades and grade is None:
            faults.add("classes.csv", row, "grades", "bad_grade", grades[0])
        terms = [x.strip() for x in k.get("termSourcedIds", "").split(",") if x.strip()]
        year = year_of(terms[0], row, "termSourcedIds") if terms else ""
        if not terms:
            faults.add("classes.csv", row, "termSourcedIds", "empty")
        r.classes.append(Klass(k["sourcedId"], k.get("title", ""), grade, year, row))
    # who is a student: roles.csv (OneRoster 1.2); without it, the role of the enrollments
    if t["roles"] is not None:
        students = {x["userSourcedId"] for x in t["roles"] if x.get("role") == "student"}
    else:
        students = {x["userSourcedId"] for x in t["enrollments"] if x.get("role") == "student"}
    classes = {k.sid for k in r.classes}
    by_sid: dict[str, Student] = {}
    emails: dict[str, int] = {}
    for u in t["users"]:
        row, sid = u["_row"], u.get("sourcedId", "")
        if sid not in students:
            r.others += 1
            continue
        if not sid:
            faults.add("users.csv", row, "sourcedId", "empty")
            continue
        if sid in by_sid:
            faults.add("users.csv", row, "sourcedId", "duplicate_id", sid)
            continue
        s = Student(sid, u.get("givenName", ""), u.get("familyName", ""), u.get("email", "").lower(), [], row)
        _check_student(s, "users.csv", ("givenName", "familyName", "email"), emails, faults)
        by_sid[sid] = s
        r.students.append(s)
    for e in t["enrollments"]:
        if e.get("role") != "student":
            continue
        if e.get("userSourcedId") not in by_sid:
            faults.add("enrollments.csv", e["_row"], "userSourcedId", "unknown_user", e.get("userSourcedId", ""))
        elif e.get("classSourcedId") not in classes:
            faults.add("enrollments.csv", e["_row"], "classSourcedId", "unknown_class", e.get("classSourcedId", ""))
        elif e["classSourcedId"] not in by_sid[e["userSourcedId"]].classes:
            by_sid[e["userSourcedId"]].classes.append(e["classSourcedId"])
    if not r.students and not faults:
        faults.add("users.csv", 0, "", "no_students")
    return r


def _check_student(s: Student, where: str, columns: tuple[str, str, str], emails: dict[str, int], faults: Faults) -> None:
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


# ---- Excel: one sheet, one row for each student in each class. The titles in English, Hebrew or Arabic.

TITLES = {
    "en": {"sheet": "Students", "id": "ID", "given": "Given name", "family": "Family name", "class": "Class", "grade": "Grade", "year": "School year", "email": "E-mail"},
    "he": {"sheet": "תלמידים", "id": "מזהה", "given": "שם פרטי", "family": "שם משפחה", "class": "כיתה", "grade": "שכבה", "year": "שנת לימודים", "email": "דוא״ל"},
    "ar": {"sheet": "الطلاب", "id": "المعرّف", "given": "الاسم الشخصي", "family": "اسم العائلة", "class": "الصف", "grade": "المرحلة", "year": "السنة الدراسية", "email": "البريد الإلكتروني"},
}
ORDER = ("id", "given", "family", "class", "grade", "year", "email")
KNOWN = {v.casefold(): k for words in TITLES.values() for k, v in words.items() if k != "sheet"} | {"e-mail": "email", "email": "email", "u avatar id": "id"}


def write_excel(r: Roster, language: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    words = TITLES.get(language, TITLES["en"])
    by_class = {k.sid: k for k in r.classes}
    years = {y.sid: y for y in r.years}
    book = Workbook()
    sheet = book.active
    sheet.title = words["sheet"]
    sheet.sheet_view.rightToLeft = language in ("he", "ar")
    sheet.append([words[k] for k in ORDER])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for s in sorted(r.students, key=lambda s: s.sid):
        for k in sorted(s.classes, key=lambda k: (by_class[k].name, k)) if s.classes else [""]:
            klass = by_class.get(k)
            year = years.get(klass.year) if klass else None
            row = [s.sid, s.given, s.family, klass.name if klass else "", klass.grade if klass and klass.grade is not None else None, year.name if year else "", s.email]
            sheet.append([clean_out(v) if isinstance(v, str) else v for v in row])
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # a text is text: never a formula, whatever its first sign
    for column, width in zip("ABCDEFG", (16, 20, 20, 10, 8, 14, 30)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def read_excel(data: bytes, faults: Faults, current_year: str) -> Roster:
    """The sheet of students: the one whose first row has the titles (Given name and Class, in one of the three languages)."""
    open_zip(data)  # sizes and parts first
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception:  # noqa: BLE001 - whatever openpyxl finds damaged is one clean refusal
        raise Refused(422, "This file is damaged or is not an Excel file.", "Save it again as .xlsx and send it once more.", code="file_damaged") from None
    try:
        for sheet in book.worksheets[:20]:
            rows = sheet.iter_rows(max_col=MOST_COLUMNS)
            first = next(rows, ())
            columns: dict[str, tuple[int, str]] = {}
            for i, cell in enumerate(first):
                said = str(cell.value or "").strip()
                name = KNOWN.get(said.casefold())
                if name and name not in columns:
                    columns[name] = (i, said)
            if "given" in columns:
                return _excel_rows(sheet.title, rows, columns, faults, current_year)
    except Refused:
        raise
    except Exception:  # noqa: BLE001
        raise Refused(422, "This file is damaged or is not an Excel file.", "Save it again as .xlsx and send it once more.", code="file_damaged") from None
    finally:
        book.close()
    raise Refused(422, "No sheet of this file has the titles of a student list in its first row.", "Use the list that this page gives out: Export to Excel.", code="no_sheet")


def _excel_rows(where: str, rows, columns: dict[str, tuple[int, str]], faults: Faults, current_year: str) -> Roster:
    r = Roster(where=where)
    title = lambda key: columns[key][1] if key in columns else TITLES["en"][key]  # a fault names the column as it stands in the sheet
    by_id: dict[str, Student] = {}
    by_name: dict[tuple[str, str, str], Student] = {}
    classes: dict[str, Klass] = {}
    emails: dict[str, int] = {}
    for n, cells in enumerate(rows, 2):
        if n > MOST_ROWS + 1:
            faults.add(where, n, "", "too_many_rows")
            break
        values = {}
        for key, (i, _) in columns.items():
            cell = cells[i] if i < len(cells) else None
            value = getattr(cell, "value", None)
            if getattr(cell, "data_type", "") == "f":
                faults.add(where, n, title(key), "formula", value)
                value = None
            if value is None:
                text = ""
            elif isinstance(value, float) and value.is_integer():
                text = str(int(value))
            else:
                text = str(value)
            if bad(text):
                faults.add(where, n, title(key), "bad_sign", text)
                text = ""
            elif len(text) > LONGEST.get({"given": "name", "family": "name"}.get(key, key), LONGEST["other"]):
                faults.add(where, n, title(key), "too_long", text)
                text = ""
            values[key] = text.strip()
        if not any(values.values()):
            continue
        year = values.get("year", "") or current_year
        grade = None
        if values.get("grade"):
            grade = grade_of(values["grade"])
            if grade is None:
                faults.add(where, n, title("grade"), "bad_grade", values["grade"])
        key = ""
        if values.get("class"):
            key = f"{year}|{values['class']}"
            if key not in classes:
                classes[key] = Klass("", values["class"], grade, year, n)
            elif classes[key].grade is None:
                classes[key].grade = grade
        sid = values.get("id", "")
        if sid:
            s = by_id.get(sid)
            if s and (s.given, s.family) != (values.get("given", ""), values.get("family", "")):
                faults.add(where, n, title("id"), "two_names", sid)
                continue
        else:
            s = by_name.get((values.get("given", ""), values.get("family", ""), key))
        if s is None:
            s = Student(sid, values.get("given", ""), values.get("family", ""), values.get("email", "").lower(), [], n)
            _check_student(s, where, (title("given"), title("family"), title("email")), emails, faults)
            r.students.append(s)
            if sid:
                by_id[sid] = s
            else:
                by_name[(s.given, s.family, key)] = s
        if key and key not in s.classes:
            s.classes.append(key)
    r.classes = list(classes.values())
    if not r.students and not faults:
        faults.add(where, 0, "", "no_students")
    return r
