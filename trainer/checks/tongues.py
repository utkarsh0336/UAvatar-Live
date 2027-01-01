"""The words of a Hebrew or an Arabic sentence, so that what was said and what the ear wrote down can be compared word by word.

An ear writes a number in figures or in words, as it likes, and in both languages the words of a number have several forms (for men and women, alone or before a noun). So
here every number becomes figures: “עשרים ושלוש”, “עשרים ושלושה” and “23” are the same. Marks for short vowels, and letters that are written in two ways, count as one.
Whether a number had the right form for its noun cannot be heard here: only a native speaker can say that.
"""
from __future__ import annotations

import re
import unicodedata

from ..live.aloud import AR_PARTS, AR_UNITS, HE_PARTS, HE_UNITS, SIGNS, aloud

MARKS = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # points of Hebrew, short vowels and the stretching line of Arabic, and the signs of direction
FIGURES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
ONE_LETTER = {"he": {}, "ar": str.maketrans("أإآٱىةؤئ", "ااااي" + "هوي")}
AND = {"he": "ו", "ar": "و"}
WORD = {"he": r"\d+(?:\.\d+)?|[a-z]+(?:'[a-z]+)?|[א-ת]+|[+−×·÷=%°]|[,.;:?!]", "ar": r"\d+(?:\.\d+)?|[a-z]+(?:'[a-z]+)?|[\u0621-\u063a\u0641-\u064a\u0671-\u06d3]+|[+−×·÷=%°]|[,.;:?!؟،؛]"}

# What each word is worth. TIMES makes more of what stands before it (שלוש מאות, ثلاثة آلاف)
HE_ONES = {0: "אפס", 1: "אחת אחד", 2: "שתיים שתים שתי שניים שני", 3: "שלוש שלושה שלושת", 4: "ארבע ארבעה ארבעת", 5: "חמש חמישה חמשה חמשת חמישת", 6: "שש שישה ששה ששת שישת", 7: "שבע שבעה שבעת",
           8: "שמונה שמונת", 9: "תשע תשעה תשעת", 10: "עשר עשרה עשרת"}
HE_TENS = {20: "עשרים", 30: "שלושים", 40: "ארבעים", 50: "חמישים חמשים", 60: "שישים ששים", 70: "שבעים", 80: "שמונים", 90: "תשעים"}
AR_ONES = {0: "صفر صفرًا", 1: "واحد واحدًا واحدة إحدى أحد", 2: "اثنان اثنين اثنتان اثنتين اثنا اثني اثنتا اثنتي", 3: "ثلاثة ثلاث", 4: "أربعة أربع", 5: "خمسة خمس", 6: "ستة ست", 7: "سبعة سبع",
           8: "ثمانية ثماني ثمان", 9: "تسعة تسع", 10: "عشرة عشر"}
AR_TENS = {20: "عشرون عشرين", 30: "ثلاثون ثلاثين", 40: "أربعون أربعين", 50: "خمسون خمسين", 60: "ستون ستين", 70: "سبعون سبعين", 80: "ثمانون ثمانين", 90: "تسعون تسعين"}
AR_STEMS = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثماني ثمان", 9: "تسع"}
HUNDRED = {"he": {"מאה": 100, "מאתיים": 200, "מאתים": 200}, "ar": {"مئة": 100, "مائة": 100, "مئتان": 200, "مئتين": 200, "مائتان": 200, "مائتين": 200}
           | {f"{stem}{hundred}": 100 * n for n, stems in AR_STEMS.items() for stem in stems.split() for hundred in ("مئة", "مائة")}}
TIMES = {"he": {"מאות": 100, "אלף": 1000, "אלפים": 1000, "מיליון": 10**6, "מיליארד": 10**9},
         "ar": {"مئة": 100, "مائة": 100, "ألف": 1000, "آلاف": 1000, "ألفا": 1000, "مليون": 10**6, "مليونا": 10**6, "ملايين": 10**6, "مليار": 10**9, "مليارا": 10**9, "مليارات": 10**9}}
TWICE = {"he": {"אלפיים": 1000}, "ar": {"ألفان": 1000, "ألفين": 1000, "مليونان": 10**6, "مليونين": 10**6, "ملياران": 10**9, "مليارين": 10**9}}
BEFORE = {"he": "בלמשהכ", "ar": "بلكف"}  # letters that stand before a noun without a space: “בחמש” is “ב-5”
# The same thing in other words. The signs of a sum get the words of trainer/live/spoken.py
SAME = {"he": {"פלוס": "ועוד", "מינוס": "פחות", "אחוזים": "אחוז", "שווים": "שווה", "שוה": "שווה", "איקס": "x", "אקס": "x"},
        "ar": {"بلس": "زائد", "نقطة": "فاصلة", "تساوي": "يساوي", "إكس": "x", "سالب": "ناقص", "بالمائة": "بالمئة"}}
SHORT = {"he": {'ס"מ': "סנטימטר", 'מ"מ': "מילימטר", 'ק"מ': "קילומטר", 'ק"ג': "קילוגרם", 'מ"ל': "מיליליטר", 'עפ"י': "על פי", 'ע"י': "על ידי", 'וכו\'': "וכולי", "ד\"ר": "דוקטור"},
         "ar": {"في المئة": "بالمئة", "في المائة": "بالمئة", "بالمية": "بالمئة", "سم": "سنتيمتر", "كم": "كيلومتر", "كجم": "كيلوغرام"}}
FIGURE = r"(?<=[\d٠-٩]\s)"  # “كم” is a kilometre only behind a figure, everywhere else it asks “how much”
PER_CENT, POINT = {"he": "אחוז", "ar": "بالمئة"}, {"he": "נקודה", "ar": "فاصلة"}


def _plain(text: str, of: str) -> str:
    return MARKS.sub("", unicodedata.normalize("NFKC", text)).translate(FIGURES).translate(ONE_LETTER[of]).lower()


def _in_figures(of: str) -> tuple[dict[str, int], ...]:
    ones, tens = (HE_ONES, HE_TENS) if of == "he" else (AR_ONES, AR_TENS)
    one, ten = ({_plain(w, of): n for n, words in some.items() for w in words.split()} for some in (ones, tens))
    return one, ten, *({_plain(w, of): n for w, n in some[of].items()} for some in (HUNDRED, TIMES, TWICE))


TABLES = {of: _in_figures(of) for of in ("he", "ar")}
# One, two or many of a unit or of a part, and the case: which one was right only a native speaker can say
MANY = {"he": {form: unit[1] for unit in (*HE_UNITS.values(), *HE_PARTS.values()) for form in unit[1:3] if " " not in form},
        "ar": {form: unit[1] for unit in AR_UNITS.values() for form in (unit[4], unit[5]) if " " not in form} | {unit[3]: unit[2] for unit in AR_UNITS.values() if " " not in unit[2]}
        | {part[2]: part[1] for part in AR_PARTS.values()} | {part[3]: part[0] for part in AR_PARTS.values()} | {"مربعة": "مربع", "مربعًا": "مربع", "مكعبة": "مكعب", "مكعبًا": "مكعب"}}
ALIKE = {of: {_plain(a, of): _plain(b, of) for a, b in (MANY[of] | SAME[of]).items()} for of in TABLES}


def words(text: str, of: str) -> list[str]:
    """`of`: "he" or "ar"."""
    text = text.replace("׳", "'").replace("״", '"').replace("”", '"').replace("“", '"').replace("’", "'").replace("־", " ")
    for short, long in SHORT[of].items():
        text = re.sub(rf"{FIGURE if short == 'كم' else ''}(?<!\w){re.escape(short)}(?!\w)", long, text)
    text = _plain(aloud(text, of), of)  # as the voice speaks it, so “5 cm”, “5 ס״מ” and “חמישה סנטימטרים” are the same
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 1,500
    text = re.sub(r"שנים(?=\s+עשר)", "שניים", text)  # twelve; alone it is “years”
    text = re.sub(r"(?<=[\da-z)])\s?[-–−]\s?(?=[\da-z(])", " − ", text)
    text = re.sub(rf"(?<!\w){AND[of]}[-\s]*(?=\d)", "", text)  # “ו-5” is the number, the “and” before it is not compared
    text = re.sub(rf"(?<!\S){AND[of]}\s+(?=\w)", AND[of], text)  # “خمسة و عشرون”
    parts = re.findall(WORD[of], text)
    signs = {sign: _plain(word, of) for sign, word in SIGNS[of].items()} | {"%": _plain(PER_CENT[of], of)}
    out, at = [], 0
    while at < len(parts):
        number, much = _number(parts, at, of)
        if not much and len(parts[at]) > 3 and parts[at][0] in BEFORE[of] and any(parts[at][1:] in table for table in TABLES[of]):
            number, much = _number([parts[at][1:], *parts[at + 1:]], 0, of)
            out.append(parts[at][0])
        if much:
            out.append(number)
            at += much
            continue
        part = parts[at]
        at += 1
        if part in signs:
            out.append(signs[part])
        elif "." in part and part[0].isdigit():
            whole, _, rest = part.partition(".")
            out += [whole.lstrip("0") or "0", _plain(POINT[of], of), *([rest] if len(rest) == 1 else list(rest))]
        elif part[0].isalnum():
            out.append(ALIKE[of].get(part, part))
    return _after_a_point(out, _plain(POINT[of], of))


def _after_a_point(parts: list[str], point: str) -> list[str]:
    """Behind the point each figure is a word of its own: 3.14 and “שלוש נקודה ארבע עשרה”."""
    out: list[str] = []
    for n, part in enumerate(parts):
        out += list(part) if n > 1 and part.isdigit() and parts[n - 1] == point and parts[n - 2].isdigit() else [part]
    return out


def _number(parts: list[str], at: int, of: str) -> tuple[str, int]:
    """The number that begins here, in figures, and how many words it takes. ("", 0): none begins here. “שלוש, ארבע” and “שלוש וחמש” stay two numbers."""
    one, ten, hundred, times, twice = TABLES[of]
    whole, now, taken, scale = 0, 0, 0, 10**12  # the thousands that are complete, what stands behind them, the words taken, the last thousand or million
    for n in range(at, len(parts)):
        part, joined = parts[n], False
        if not any(part in table for table in TABLES[of]) and part[0] == AND[of] and any(part[1:] in table for table in TABLES[of]):
            part, joined = part[1:], True
        rest, more = now % 100, joined or now >= 100 or whole > 0
        if part.isdigit() and not taken:
            now = int(part)
        elif 1000 <= times.get(part, 0) < scale and not (joined and now):
            whole, now, scale = whole + max(1, now) * times[part], 0, times[part]
        elif twice.get(part, scale) < scale and not now and (more or not taken):
            whole, scale = whole + 2 * twice[part], twice[part]
        elif times.get(part) == 100 and 2 < now < 10 and not joined:
            now *= 100
        elif part in hundred and not now and (more or not taken):
            now = hundred[part]
        elif one.get(part) == 10 and 0 < rest < 10 and not joined:
            now += 10  # eleven to nineteen
        elif part in one and (not taken or one[part] and more and (not rest or joined and of == "he" and rest >= 20 and not rest % 10 and one[part] < 10)):
            now += one[part]
        elif part in ten and (not taken or more and not rest or of == "ar" and joined and 0 < rest < 10):
            now += ten[part]
        else:
            break
        taken += 1
    return (str(whole + now), taken) if taken else ("", 0)


def near(one: str, other: str) -> bool:
    """The same word, written with a vowel letter more or less (“אומר”, “אמר”)."""
    if one == other:
        return True
    short, long = sorted((one, other), key=len)
    return len(long) == len(short) + 1 and len(short) > 2 and any(long[n] in "ויا" and long[:n] + long[n + 1:] == short for n in range(1, len(long)))
