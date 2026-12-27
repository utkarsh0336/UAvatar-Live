"""An invented school for the next school year, in the form of the Excel file: 20 classes, 26 staff, 480 students, their parents and a timetable without a clash.

Every name is made up from lists of common first and family names, and every e-mail ends in .example. It is never a real person.
The same call always gives the same school, so tests can count on it.
"""
from __future__ import annotations

import random
from datetime import date, time

GIVEN = ["Noa", "Yonatan", "Lior", "Adi", "Itai", "Shira", "Amir", "Yael", "Omer", "Tal", "Nadia", "Karim", "Salma", "Rami", "Hiba", "Fadi", "Maya", "Daniel", "Lea", "Ido",
         "Rana", "Ziad", "Dina", "Sami", "Hila", "Elad", "Mira", "Tamir", "Leen", "Jad", "Roni", "Gal", "Ayala", "Nir", "Sahar", "Wafa", "Majd", "Rotem", "Inbar", "Bashir"]
FAMILY = ["Avrahami", "Ben-Ami", "Carmeli", "Dror", "Elkayam", "Friedland", "Golan", "Harel", "Inbari", "Kedem", "Lavi", "Meron", "Nachmani", "Oren", "Peleg", "Rosen",
          "Sharabi", "Tzur", "Yaari", "Zohar", "Abu-Rish", "Bishara", "Darwish", "Fares", "Ghanem", "Haddad", "Issa", "Jaber", "Khalil", "Mansour", "Nakhleh", "Odeh",
          "Qasem", "Rizk", "Saliba", "Toma", "Wakim", "Yassin", "Zidan", "Elias"]
ADULTS = ["Ronit", "Eyal", "Michal", "Avi", "Orly", "Gadi", "Sigal", "Yossi", "Nurit", "Ilan", "Samira", "Walid", "Huda", "Nabil", "Suha", "Hani", "Rasha", "Imad",
          "Mona", "Tarek", "Efrat", "Doron", "Keren", "Moshe", "Liat", "Boaz", "Amal", "Fuad", "Lubna", "Yusra"]
SUBJECTS = [("maths", "Mathematics"), ("english", "English"), ("hebrew", "Hebrew"), ("arabic", "Arabic"), ("science", "Science"), ("history", "History"),
            ("geography", "Geography"), ("sport", "Sport")]
TOPICS = {7: ["integers", "fractions", "ratios"], 8: ["equations.balance", "equations.one_step", "equations.two_step"], 9: ["linear.functions", "systems", "powers"],
          10: ["quadratics", "probability", "statistics"], 11: ["trigonometry", "sequences", "vectors"]}
# The words of the practice school in the language of the file, so that a Hebrew or Arabic school reads its own language.
WORDS: dict[str, dict[str, str]] = {
    "en": {"maths": "Mathematics", "english": "English", "hebrew": "Hebrew", "arabic": "Arabic", "science": "Science", "history": "History", "geography": "Geography",
           "sport": "Sport", "integers": "Integers", "fractions": "Fractions", "ratios": "Ratios", "equations.balance": "Equations: the balance",
           "equations.one_step": "Equations in one step", "equations.two_step": "Equations in two steps", "linear.functions": "Linear functions",
           "systems": "Systems of equations", "powers": "Powers", "quadratics": "Quadratic equations", "probability": "Probability", "statistics": "Statistics",
           "trigonometry": "Trigonometry", "sequences": "Sequences", "vectors": "Vectors", "teacher_of": "Teacher of {subject}", "office": "Office",
           "principal": "Principal", "room": "Room {name}", "box": "Classroom box {n}"},
    "he": {"maths": "מתמטיקה", "english": "אנגלית", "hebrew": "עברית", "arabic": "ערבית", "science": "מדעים", "history": "היסטוריה", "geography": "גאוגרפיה",
           "sport": "חינוך גופני", "integers": "מספרים שלמים", "fractions": "שברים", "ratios": "יחס", "equations.balance": "משוואות: שיווי משקל",
           "equations.one_step": "משוואות בצעד אחד", "equations.two_step": "משוואות בשני צעדים", "linear.functions": "פונקציות קוויות",
           "systems": "מערכות משוואות", "powers": "חזקות", "quadratics": "משוואות ריבועיות", "probability": "הסתברות", "statistics": "סטטיסטיקה",
           "trigonometry": "טריגונומטריה", "sequences": "סדרות", "vectors": "וקטורים", "teacher_of": "מורה ל{subject}", "office": "מזכירות",
           "principal": "מנהל/ת בית הספר", "room": "חדר {name}", "box": "קופסת כיתה {n}"},
    "ar": {"maths": "الرياضيات", "english": "اللغة الإنجليزية", "hebrew": "اللغة العبرية", "arabic": "اللغة العربية", "science": "العلوم", "history": "التاريخ",
           "geography": "الجغرافيا", "sport": "التربية البدنية", "integers": "الأعداد الصحيحة", "fractions": "الكسور", "ratios": "النسب",
           "equations.balance": "المعادلات: التوازن", "equations.one_step": "معادلات بخطوة واحدة", "equations.two_step": "معادلات بخطوتين",
           "linear.functions": "الدوال الخطية", "systems": "أنظمة المعادلات", "powers": "القوى", "quadratics": "المعادلات التربيعية", "probability": "الاحتمالات",
           "statistics": "الإحصاء", "trigonometry": "حساب المثلثات", "sequences": "المتتاليات", "vectors": "المتجهات", "teacher_of": "معلم/ة {subject}",
           "office": "السكرتارية", "principal": "مدير/ة المدرسة", "room": "غرفة {name}", "box": "صندوق الصف {n}"},
}
DAYS = [7, 1, 2, 3, 4]  # Sunday to Thursday
PERIODS = [time(8, 0), time(8, 50), time(9, 40), time(10, 40), time(11, 30)]
YEAR = "2027-2028"
CLASSES = [f"{grade}{letter}" for grade in range(7, 12) for letter in "ABCD"]


def school(language: str = "en") -> dict[str, list[dict]]:
    word = WORDS.get(language, WORDS["en"])
    chance = random.Random(18)
    used: set[tuple[str, str]] = set()

    def name(pool: list[str], family: str | None = None) -> tuple[str, str]:
        for _ in range(500):
            pick = (chance.choice(pool), family or chance.choice(FAMILY))
            if pick not in used:
                used.add(pick)
                return pick
        raise RuntimeError("not enough invented names")

    mail = lambda given, family: f"{given}-{family}@carmel-practice.example".lower()  # noqa: E731  no dot before the @: the page checks take "a.b" for a missing text
    staff = []
    leads = {(k * 7) % 24 for k in range(len(CLASSES))}  # 20 different teachers lead a class
    for i in range(24):  # three teachers for each subject
        given, family = name(ADULTS)
        staff.append({"given_name": given, "family_name": family, "email": mail(given, family), "language": "he" if i % 3 else "ar", "rights": "teacher",
                      "position": "class_in_charge" if i in leads else "", "job_title": word["teacher_of"].format(subject=word[SUBJECTS[i // 3][0]]), "phone": f"04-{8_100_000 + i * 37}",
                      "started_on": date(2015 + i % 10, 9, 1)})
    for position in ("office", "principal"):
        given, family = name(ADULTS)
        staff.append({"given_name": given, "family_name": family, "email": mail(given, family), "language": "he", "rights": "school_admin", "position": position,
                      "also_teaches": position == "principal", "job_title": word[position], "started_on": date(2012, 9, 1)})
    teacher = lambda k, s: staff[s * 3 + k // 8]["email"]  # noqa: E731  no teacher has two classes at the same time
    in_charge = [staff[(k * 7) % 24]["email"] for k in range(len(CLASSES))]
    students, parents = [], []
    for k, group in enumerate(CLASSES):
        for seat in range(24):
            given, family = name(GIVEN)
            students.append({"given_name": given, "family_name": family, "language": ("he", "ar", "en")[seat % 3] if seat % 5 else "he", "class": group,
                             "seat": f"{'ABCDEF'[seat % 6]}{seat // 6 + 1}", "since": date(2027, 9, 1)})
            adult, _ = name(ADULTS, family)
            parents.append({"given_name": adult, "family_name": family, "language": "he" if seat % 2 else "ar", "children": f"{given} {family}, {group}"})
    return {
        "years": [{"name": YEAR, "starts_on": date(2027, 9, 1), "ends_on": date(2028, 6, 30)}],
        "subjects": [{"code": code, "name": word[code]} for code, _ in SUBJECTS],
        "curriculum": [{"subject": "maths", "grade": grade, "code": code, "name": word[code], "place": place}
                       for grade, codes in TOPICS.items() for place, code in enumerate(codes, 1)],
        "staff": staff,
        "classes": [{"year": YEAR, "name": group, "grade": int(group[:-1]), "in_charge": in_charge[k]} for k, group in enumerate(CLASSES)],
        "teaching": [{"class": group, "subject": code, "teacher": teacher(k, s)} for k, group in enumerate(CLASSES) for s, (code, _) in enumerate(SUBJECTS)],
        "students": students,
        "parents": parents,
        "timetable": [{"class": group, "day": str(day), "starts": start, "minutes": 45, "subject": SUBJECTS[(k + d + p) % 8][0], "teacher": teacher(k, (k + d + p) % 8)}
                      for k, group in enumerate(CLASSES) for d, day in enumerate(DAYS) for p, start in enumerate(PERIODS)],
        "devices": [{"name": word["room"].format(name=group), "kind": "classroom"} for group in CLASSES] + [{"name": word["box"].format(n=n), "kind": "box"} for n in (1, 2)],
        "avatars": [{"name": "Eitan", "trainer_id": "eitan", "languages": ["en"], "active": True}],
    }


def build() -> bool:
    """At the start of the app (school/demo.py): nothing goes in by itself. The practice school is the Excel file of the page
    /masters/excel ("Practice file"); the school admin previews it and saves it, as with a real file."""
    return False
