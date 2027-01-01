"""The student list as Excel: one sheet, one row for each student in each of his classes, the titles in English, Hebrew or Arabic.

Before openpyxl sees a file, every part of it goes once through the XML parser itself (look_through): a DTD is refused in whatever encoding it is written (an entity
makes hundreds of megabytes out of a few bytes), and the number of elements, of texts and the length of one cell have a limit. So a small file cannot keep the service busy.
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time, timedelta
from xml.parsers import expat

from school.languages import RIGHT_TO_LEFT
from school.problems import Refused

from .files import DAMAGED, LONGEST, MOST_STUDENTS, Clock, Faults, Klass, Roster, Student, bad, check_student, clean_out, grade_of, open_zip, read_part, same_name, unsafe_id, visible

MOST_ROWS = 10_000  # rows with something in them: a student stands once for each of his classes
MOST_COLUMNS = 40
LAST_ROW = 1_048_576  # of a sheet in Excel; a file may name a far higher one
MOST_ELEMENTS = 500_000  # in all parts together; 5000 students with seven columns are about 75,000
MOST_TEXTS = 100_000  # different texts in one file
LONGEST_CELL = 32_767  # signs: more does not fit into a cell of Excel

TITLES = {
    "en": {"sheet": "Students", "id": "ID", "given": "Given name", "family": "Family name", "class": "Class", "grade": "Grade", "year": "School year", "email": "E-mail"},
    "he": {"sheet": "תלמידים", "id": "מזהה", "given": "שם פרטי", "family": "שם משפחה", "class": "כיתה", "grade": "שכבה", "year": "שנת לימודים", "email": "דוא״ל"},
    "ar": {"sheet": "الطلاب", "id": "المعرّف", "given": "الاسم الشخصي", "family": "اسم العائلة", "class": "الصف", "grade": "المرحلة", "year": "السنة الدراسية", "email": "البريد الإلكتروني"},
}
ORDER = ("id", "given", "family", "class", "grade", "year", "email")
# How other programs and people write the same titles.
ALSO = {"given": ("first name", "forename", "given names", "firstname", "givenname", "الاسم الأول", "الاسم"), "family": ("surname", "last name", "lastname", "familyname", "משפחה", "الكنية", "اسم الأسرة"),
        "class": ("class name", "form", "כתה", "الشعبة"), "grade": ("grade level", "year group", "שכבת גיל"), "year": ("academic year", "שנה", "العام الدراسي"),
        "email": ("e-mail", "email", "mail", "e-mail address", "email address", 'דוא"ל', "דואל", "אימייל", "מייל", "البريد الالكتروني", "البريد", "الإيميل", "الايميل"),
        "id": ("u avatar id", "student id", "sourcedid", "رقم الطالب", "מזהה תלמיד")}


def _title(text: object) -> str:
    return same_name(str(text or "")[:200]).strip(" *:")


KNOWN = {_title(v): k for words in TITLES.values() for k, v in words.items() if k != "sheet"} | {_title(w): k for k, words in ALSO.items() for w in words}


def write_excel(r: Roster, language: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font

    words = TITLES.get(language, TITLES["en"])
    by_class = {k.sid: k for k in r.classes}
    years = {y.sid: y for y in r.years}
    book = Workbook(write_only=True)  # row by row: 5000 students in about a second
    sheet = book.create_sheet(words["sheet"])
    sheet.sheet_view.rightToLeft = language in RIGHT_TO_LEFT
    sheet.freeze_panes = "A2"
    for column, width in zip("ABCDEFG", (16, 20, 20, 10, 8, 14, 30)):
        sheet.column_dimensions[column].width = width

    def cell(value: str | int | None, bold: bool = False):
        c = WriteOnlyCell(sheet, clean_out(value) if isinstance(value, str) else value)
        if isinstance(value, str):
            c.data_type = "s"  # a text is text: never a formula, whatever its first sign
        if bold:
            c.font = Font(bold=True)
        return c

    sheet.append([cell(words[k], True) for k in ORDER])
    for s in sorted(r.students, key=lambda s: s.sid):
        for k in sorted(s.classes, key=lambda k: (by_class[k].name, k)) if s.classes else [""]:
            klass = by_class.get(k)
            year = years.get(klass.year) if klass else None
            sheet.append([cell(v or None if isinstance(v, str) else v) for v in (s.sid, s.given, s.family, klass.name if klass else "", klass.grade if klass else None, year.name if year else "", s.email)])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def look_through(z: zipfile.ZipFile, clock: Clock) -> None:
    """Every part once through a parser, with limits. What is no right XML is refused here, so that no other parser finds something else in it; only pictures and the old
    drawings of Excel (.vml, often not well-formed) are no XML, and nobody reads them."""
    count = {"elements": 0, "texts": 0}
    too_much = Refused(422, "This Excel file holds far more than a list of students.", "Copy only the list into a new file and send that.", code="excel_too_much")

    def begins(name: str, values: dict) -> None:
        nonlocal long
        long = 0
        count["elements"] += 1
        if name.rpartition(":")[2] == "si":
            count["texts"] += 1
        if count["elements"] > MOST_ELEMENTS or count["texts"] > MOST_TEXTS or any(len(v) > LONGEST_CELL for v in values.values()):
            raise too_much

    def ends(_: str) -> None:
        nonlocal long
        long = 0

    def text(piece: str) -> None:
        nonlocal long
        long += len(piece)
        if long > LONGEST_CELL:
            raise Refused(422, "One cell of this file is longer than Excel allows.", "Copy only the list into a new file and send that.", code="cell_too_long")

    def dtd(*_) -> None:
        raise Refused(422, "This file declares XML entities of its own, which Excel never does.", "Open it in Excel and save it again.", code="xml_entities")

    for part in z.infolist():
        if part.is_dir():
            continue
        data, long = read_part(z, part.filename), 0
        parser = expat.ParserCreate()
        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler, parser.StartDoctypeDeclHandler, parser.EntityDeclHandler = begins, ends, text, dtd, dtd
        try:
            for i in range(0, len(data), 1 << 16):
                clock.tick()
                parser.Parse(data[i:i + (1 << 16)], False)
            parser.Parse(b"", True)
        except (expat.ExpatError, ValueError, LookupError):  # the last two: an alphabet that the parser does not know
            if part.filename.lower().endswith((".xml", ".rels")):
                raise Refused(422, *DAMAGED, code="file_damaged") from None


def read_excel(data: bytes, faults: Faults, current_year: str, clock: Clock | None = None) -> Roster:
    """The sheet of students: the first one whose first row has the title Given name, in one of the three languages."""
    clock = clock or Clock()
    look_through(open_zip(data), clock)
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception:  # noqa: BLE001 - whatever openpyxl finds damaged is one clean refusal
        raise Refused(422, *DAMAGED, code="file_damaged") from None
    try:
        for sheet in book.worksheets[:20]:
            rows = sheet.iter_rows(max_col=MOST_COLUMNS)
            columns: dict[str, tuple[int, str]] = {}
            unread = []
            for i, cell in enumerate(next(rows, ())):
                said = clean_out(str(cell.value if cell.value is not None else "")).strip()
                name = KNOWN.get(_title(said))
                if name and name not in columns:
                    columns[name] = (i, said[:60])
                elif said:
                    unread.append(said)
            if "given" in columns:
                r = _rows(sheet.title, rows, columns, faults, current_year, clock)
                for title in unread:
                    r.note("unread", title)
                return r
    except Refused:
        raise
    except Exception:  # noqa: BLE001
        raise Refused(422, *DAMAGED, code="file_damaged") from None
    finally:
        book.close()
    raise Refused(422, "No sheet of this file has the titles of a student list in its first row.", "Use the list that this page gives out: Export to Excel.", code="no_sheet")


def _text(cell, column: str, add) -> str:
    """What a cell says, or a fault: a formula, an error of Excel, a date that Excel made of a class such as 8-1, an ID that it has rounded."""
    value = getattr(cell, "value", None)
    if value is None:
        return ""
    if getattr(cell, "data_type", "") == "f":
        return add("formula", value)
    if getattr(cell, "data_type", "") == "e" or (isinstance(value, str) and value in ("#N/A", "#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#NUM!", "#NULL!")):
        return add("cell_error", value)
    if isinstance(value, (datetime, date, time, timedelta)):
        return add("date_cell", value.date() if isinstance(value, datetime) else value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if column == "id" and abs(value) >= 1e15:
            return add("long_number", value)
        return str(int(value)) if float(value).is_integer() else str(value)
    text = visible(str(value))
    if len(text) > LONGEST.get({"given": "name", "family": "name"}.get(column, column), LONGEST["other"]):
        return add("too_long", text)
    if bad(text):
        return add("bad_sign", text)
    if column == "id" and unsafe_id(text.strip()):
        return add("unsafe_id", text)
    return text.strip()


def _rows(where: str, rows, columns: dict[str, tuple[int, str]], faults: Faults, current_year: str, clock: Clock) -> Roster:
    r = Roster(where=where)
    first = columns["given"][1]
    language = "he" if any("\u05d0" <= x <= "\u05ea" for x in first) else "ar" if any("\u0621" <= x <= "\u064a" for x in first) else "en"
    # a fault names the column as it stands in the sheet, and one that is not there in the language of the others
    r.titles = {key: columns[key][1] if key in columns else TITLES[language][key] for key in ORDER}
    title = r.titles.__getitem__
    if missing := [k for k in ("family", "class") if k not in columns]:
        for key in missing:
            faults.add(where, 1, title(key), "missing_column")
        return r
    by_id: dict[str, Student] = {}
    by_mail: dict[tuple[str, str], Student] = {}  # the same name with the same e-mail is one student in two classes
    classes: dict[str, Klass] = {}
    emails: dict[str, int] = {}
    filled, empty = 0, None
    for n, cells in enumerate(rows, 2):
        if n > LAST_ROW:
            break
        if cells is empty:  # openpyxl gives the same tuple for every row that is not there: a lone cell in the last row of the sheet makes a million of them
            continue
        clock.tick()
        if all(c.value is None for c in cells):
            empty = cells
            continue
        filled += 1
        if filled > MOST_ROWS:
            faults.add(where, n, "", "too_many_rows", MOST_ROWS)
            break
        v = {key: _text(cells[i] if i < len(cells) else None, key, lambda code, value, key=key: faults.add(where, n, title(key), code, value) or "") for key, (i, _) in columns.items()}
        if not any(v.values()):
            continue
        year, email, sid, grade = v.get("year") or current_year, v.get("email", "").lower(), v.get("id", ""), None
        if v.get("grade") and (grade := grade_of(v["grade"])) is None:
            faults.add(where, n, title("grade"), "bad_grade", v["grade"])
        key = ""
        if v["class"]:
            k = Klass("", v["class"], grade, year, n)
            key = k.key
            there = classes.setdefault(key, k)
            if there.grade is None:
                there.grade = grade
            elif grade is not None and grade != there.grade:
                faults.add(where, n, title("grade"), "two_grades", v["class"])
        name = same_name(v["given"], v["family"])
        s = by_id.get(sid) if sid else by_mail.get((name, email)) if email else None
        if s and sid and same_name(s.given, s.family) != name:
            faults.add(where, n, title("id"), "two_names", sid)
            continue
        if s and email and s.email and email != s.email:
            faults.add(where, n, title("email"), "two_emails", s.email)
            continue
        if s is None:
            s = Student(sid, v["given"], v["family"], email, [], n)
            check_student(s, where, (title("given"), title("family"), title("email")), emails, faults)
            r.students.append(s)
            if sid:
                by_id[sid] = s
            elif email:
                by_mail[name, email] = s
        elif email and not s.email:
            s.email = email
            check_student(Student("", s.given, "", email, [], n), where, (title("given"), title("family"), title("email")), emails, faults)
        if key and key not in s.classes:
            s.classes.append(key)
    r.classes = list(classes.values())
    if len(r.students) > MOST_STUDENTS:
        faults.add(where, 0, "", "too_many_students", MOST_STUDENTS)
    if not r.students and not faults:
        faults.add(where, 0, "", "no_students")
    return r
