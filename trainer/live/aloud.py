"""Numbers and the signs of mathematics in Hebrew and Arabic words, for the voice: “3x + 5 = 20” → “שלוש איקס ועוד חמש שווה עשרים”, “ثلاثة إكس زائد خمسة يساوي عشرين”.

Both languages have two forms of every number, and which one is right depends on what is counted. The rule of this file:
- A number that counts nothing (all of mathematics): in Hebrew the form of “אחת, שתיים, שלוש”, in Arabic the one of “واحد، اثنان، ثلاثة”.
- A number before a unit, a percent sign or a noun of the lists below: the form that belongs to that noun.
- A number before another noun: in Hebrew the ending decides (“ים” or “ות”), in Arabic “ات” or “ة”; whether that is right is asked of the reader.
What is not certain is noted in `unsure` and stands in the table for the native reader (docs/school/papers/LANGUAGES.md, trainer/data/aloud_examples.json), never silently guessed.
Nobody who speaks these languages has read this yet.
"""
from __future__ import annotations

import re

GLUE = "\ue000"  # the word behind it is written together with the letter before it: “ב-5” → “בחמש”
LETTERS = {"he": {"x": "איקס", "y": "וואי", "z": "זד", "n": "אן", "a": "איי", "b": "בי", "c": "סי", "d": "די", "h": "אייץ'", "k": "קיי", "l": "אל", "m": "אם", "p": "פי", "r": "אר", "s": "אס", "t": "טי", "e": "אי", "f": "אף", "g": "ג'י", "i": "איי", "j": "ג'יי", "o": "או", "q": "קיו", "u": "יו", "v": "וי", "w": "דאבליו"},
           "ar": {"x": "إكس", "y": "واي", "z": "زد", "n": "إن", "a": "إيه", "b": "بي", "c": "سي", "d": "دي", "h": "إتش", "k": "كيه", "l": "إل", "m": "إم", "p": "بي", "r": "آر", "s": "إس", "t": "تي", "e": "إي", "f": "إف", "g": "جي", "i": "آي", "j": "جيه", "o": "أو", "q": "كيو", "u": "يو", "v": "في", "w": "دبليو"}}
SURE_LETTERS = {"x"}
LETTER = "".join(LETTERS["he"])
AMOUNT = r"\d+(?:,\d{3})*(?:\.\d+)?"
WORDS = {"he": r"[א-ת]", "ar": r"[\u0621-\u063a\u0641-\u0652]"}
MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
FIGURES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")

# --- Hebrew ---
HE_F = "אפס אחת שתיים שלוש ארבע חמש שש שבע שמונה תשע עשר".split()
HE_M = "אפס אחד שניים שלושה ארבעה חמישה שישה שבעה שמונה תשעה עשרה".split()
HE_TEENS_F = ["אחת עשרה", "שתים עשרה", *(f"{w} עשרה" for w in HE_F[3:10])]
HE_TEENS_M = ["אחד עשר", "שנים עשר", *(f"{w} עשר" for w in HE_M[3:10])]
HE_TENS = "- - עשרים שלושים ארבעים חמישים שישים שבעים שמונים תשעים".split()
HE_THOUSANDS = {1: "אלף", 2: "אלפיים"} | dict(zip(range(3, 11), (f"{w} אלפים" for w in "שלושת ארבעת חמשת ששת שבעת שמונת תשעת עשרת".split())))
# the sign: (gender, one, many, and whether more than ten take the form of many)
HE_UNITS = {"cm": ("m", "סנטימטר", "סנטימטרים", False), "mm": ("m", "מילימטר", "מילימטרים", False), "km": ("m", "קילומטר", "קילומטרים", False), "m": ("m", "מטר", "מטרים", False),
            "kg": ("m", "קילוגרם", "קילוגרמים", False), "g": ("m", "גרם", "גרמים", False), "l": ("m", "ליטר", "ליטרים", False), "ml": ("m", "מיליליטר", "מיליליטרים", False),
            "h": ("f", "שעה", "שעות", True), "min": ("f", "דקה", "דקות", True), "s": ("f", "שנייה", "שניות", True), "°C": ("f", "מעלת צלזיוס", "מעלות צלזיוס", True), "°": ("f", "מעלה", "מעלות", True),
            "%": ("m", "אחוז", "אחוזים", True), "₪": ("m", "שקל", "שקלים", False), "$": ("m", "דולר", "דולרים", False), "€": ("m", "אירו", "אירו", False)}
HE_SHORT = {'ס"מ': "cm", 'מ"מ': "mm", 'ק"מ': "km", "מ'": "m", 'ק"ג': "kg", "ג'": "g", 'מ"ל': "ml"}
HE_PARTS = {2: ("m", "חצי", "חצאים"), 3: ("m", "שליש", "שלישים"), 4: ("m", "רבע", "רבעים"), 5: ("f", "חמישית", "חמישיות"), 6: ("f", "שישית", "שישיות"), 7: ("f", "שביעית", "שביעיות"),
            8: ("f", "שמינית", "שמיניות"), 9: ("f", "תשיעית", "תשיעיות"), 10: ("f", "עשירית", "עשיריות"), 100: ("f", "מאית", "מאיות")}
# nouns of a class whose ending does not tell the gender, and those that stay in the singular after a number
HE_NOUNS = {w: "m" for w in "מספרים מספר שולחנות לוחות לוח קירות כיסאות שמות פתרונות פתרון חלונות עפרונות מקומות רחובות יום ימים איש אנשים תלמידים תלמיד ילדים איברים איבר גורמים צעדים צעד שלבים ספרים עמודים מחברים "
            "דולר שקל שקלים דולרים אחוז אחוזים מטר קילומטר סנטימטר ליטר קילוגרם מעגלים משולשים ריבועים שבועות שבוע חודשים".split()} | {
    w: "f" for w in "שנים שנה פעמים פעם מילים מילה דקות דקה שעות שעה שניות מעלות מעלה בנות נשים ביצים אבנים תלמידות שאלות שאלה תשובות נקודות זוויות זווית צלעות צלע משוואות משוואה שורות שורה "
            "קבוצות קבוצה יחידות יחידה ספרות ספרה חוברות עוגות מפות מכוניות".split()}
HE_SIGNS = {"+": "ועוד", "−": "פחות", "×": "כפול", "·": "כפול", "*": "כפול", "÷": "חלקי", "=": "שווה", "≠": "לא שווה ל" + GLUE, "≈": "שווה בערך ל" + GLUE, "≤": "קטן או שווה ל" + GLUE, "≥": "גדול או שווה ל" + GLUE,
            "<": "קטן מ" + GLUE, ">": "גדול מ" + GLUE, "√": "שורש", "π": "פאי", "±": "פלוס מינוס"}

# --- Arabic ---
AR_M = "صفر واحد اثنان ثلاثة أربعة خمسة ستة سبعة ثمانية تسعة عشرة".split()  # before a noun that is masculine, and for a number that counts nothing
AR_F = "صفر واحدة اثنتان ثلاث أربع خمس ست سبع ثماني تسع عشر".split()
AR_TENS = "- - عشر ثلاث أربع خمس ست سبع ثمان تسع".split()  # with ون or ين
AR_HUNDREDS = {1: "مئة", 3: "ثلاثمئة", 4: "أربعمئة", 5: "خمسمئة", 6: "ستمئة", 7: "سبعمئة", 8: "ثمانمئة", 9: "تسعمئة"}
# the sign: (gender, one, two, two after a preposition, three to ten, eleven to ninety-nine)
AR_UNITS = {"cm": ("m", "سنتيمتر", "سنتيمتران", "سنتيمترين", "سنتيمترات", "سنتيمترًا"), "mm": ("m", "مليمتر", "مليمتران", "مليمترين", "مليمترات", "مليمترًا"),
            "km": ("m", "كيلومتر", "كيلومتران", "كيلومترين", "كيلومترات", "كيلومترًا"), "m": ("m", "متر", "متران", "مترين", "أمتار", "مترًا"),
            "kg": ("m", "كيلوغرام", "كيلوغرامان", "كيلوغرامين", "كيلوغرامات", "كيلوغرامًا"), "g": ("m", "غرام", "غرامان", "غرامين", "غرامات", "غرامًا"),
            "l": ("m", "لتر", "لتران", "لترين", "لترات", "لترًا"), "ml": ("m", "مليلتر", "مليلتران", "مليلترين", "مليلترات", "مليلترًا"),
            "h": ("f", "ساعة", "ساعتان", "ساعتين", "ساعات", "ساعة"), "min": ("f", "دقيقة", "دقيقتان", "دقيقتين", "دقائق", "دقيقة"), "s": ("f", "ثانية", "ثانيتان", "ثانيتين", "ثوانٍ", "ثانية"),
            "°C": ("f", "درجة مئوية", "درجتان مئويتان", "درجتين مئويتين", "درجات مئوية", "درجة مئوية"), "°": ("f", "درجة", "درجتان", "درجتين", "درجات", "درجة"),
            "₪": ("m", "شيكل", "شيكلان", "شيكلين", "شواكل", "شيكلًا"), "$": ("m", "دولار", "دولاران", "دولارين", "دولارات", "دولارًا"), "€": ("m", "يورو", "يورو", "يورو", "يورو", "يورو")}
AR_SHORT = {"سم": "cm", "ملم": "mm", "كم": "km", "كغم": "kg", "كغ": "kg", "كجم": "kg"}
AR_PARTS = {2: ("نصف", "نصفان", "نصفين", "أنصاف"), 3: ("ثلث", "ثلثان", "ثلثين", "أثلاث"), 4: ("ربع", "ربعان", "ربعين", "أرباع"), 5: ("خُمس", "خُمسان", "خُمسين", "أخماس"), 6: ("سُدس", "سُدسان", "سُدسين", "أسداس"),
            7: ("سُبع", "سُبعان", "سُبعين", "أسباع"), 8: ("ثُمن", "ثُمنان", "ثُمنين", "أثمان"), 9: ("تُسع", "تُسعان", "تُسعين", "أتساع"), 10: ("عُشر", "عُشران", "عُشرين", "أعشار")}
AR_NOUNS = {w: "m" for w in "طلاب طالب كتب كتاب دروس درس أسئلة سؤال أعداد عدد حدود حد أطراف طرف أضلاع ضلع أيام يوم أجزاء جزء أمتار متر أقلام قلم صفوف صف أسابيع أشهر مثلثات مربعات مستطيلات عوامل عامل أسطر سطر".split()} | {
    w: "f" for w in "صفحات صفحة خطوات خطوة دقائق دقيقة ساعات ساعة ثوان زوايا زاوية تفاحات تفاحة درجات درجة مرات مرة سنوات سنة قطع قطعة طالبات طالبة معادلات معادلة نقاط نقطة كلمات كلمة مجموعات مجموعة وحدات وحدة منازل".split()}
AR_SIGNS = {"+": "زائد", "−": "ناقص", "×": "ضرب", "·": "ضرب", "*": "ضرب", "÷": "على", "=": "يساوي", "≠": "لا يساوي", "≈": "يساوي تقريبًا", "≤": "أصغر من أو يساوي", "≥": "أكبر من أو يساوي",
            "<": "أصغر من", ">": "أكبر من", "√": "جذر", "π": "باي", "±": "زائد أو ناقص"}
AR_HOURS = "- الواحدة الثانية الثالثة الرابعة الخامسة السادسة السابعة الثامنة التاسعة العاشرة".split() + ["الحادية عشرة", "الثانية عشرة"]
# after these a number stands in the other case (عشرين, not عشرون)
AR_BEFORE = re.compile(rf"(?:[=+−×÷·*<>≤≥≈≠√(]|[بلك]{GLUE}|(?:^|\s)(?:يساوي|زائد|ناقص|ضرب|على|إلى|من|في|عن|سالب|تقريبًا|جذر|حوالي|أس|نفتح القوس،?))\s*$")
SIGNS = {"he": HE_SIGNS, "ar": AR_SIGNS}
NEVER_COUNTED = set("פחות לפחות יותר שווים שוות גדולים קטנים גדולות קטנות שלמים שלמות חיוביים שליליים חיוביות שליליות להיות סוגריים האחרים האחרות هات مضروبة قسمة إضافة بالمئة القسمة الناتجة".split())


def hebrew(n: int, gender: str = "f") -> str:
    """Up to 999 thousand million. 1948 → אלף תשע מאות ארבעים ושמונה."""
    one, teens = (HE_F, HE_TEENS_F) if gender == "f" else (HE_M, HE_TEENS_M)
    if n <= 10:
        return one[n]
    pieces = []
    for size, name in ((10**9, "מיליארד"), (10**6, "מיליון")):
        if n >= size:
            pieces.append(name if n // size == 1 else f"{'שני' if n // size == 2 else hebrew(n // size, 'm')} {name}")
            n %= size
    if n >= 1000:
        pieces.append(HE_THOUSANDS.get(n // 1000) or f"{hebrew(n // 1000, 'm')} אלף")
        n %= 1000
    if n >= 100:
        pieces.append({1: "מאה", 2: "מאתיים"}.get(n // 100) or f"{HE_F[n // 100]} מאות")
        n %= 100
    if 10 < n < 20:
        pieces.append(teens[n - 11])
    else:
        pieces += [HE_TENS[n // 10]] * (n >= 20) + [one[n % 10 if n != 10 else 10]] * bool(n % 10 or n == 10)
    return " ".join([*pieces[:-1], f"ו{pieces[-1]}"]) if len(pieces) > 1 else pieces[0]


def arabic(n: int, gender: str = "m", other: bool = False) -> str:
    """`gender`: of what is counted. `other`: after a preposition or as an object (عشرين, مئتين). 125 → مئة وخمسة وعشرون."""
    one, pieces = AR_M if gender == "m" else AR_F, []
    two = lambda word, drop=0: f"{word[:len(word) - drop]}{'ين' if other else 'ان'}"  # noqa: E731
    if n <= 10:
        return ("اثنين" if gender == "m" else "اثنتين") if n == 2 and other else one[n]
    for size, name, many in ((10**9, "مليار", "مليارات"), (10**6, "مليون", "ملايين"), (1000, "ألف", "آلاف")):
        if n >= size:
            k = n // size
            rest = k % 100
            pieces.append(name if k == 1 else two(name) if k == 2 else f"{arabic(k, 'm', other)} {many if 3 <= rest <= 10 else name + ('ًا' if rest > 10 else '')}")
            n %= size
    if n >= 100:
        pieces.append(two("مئت") if n // 100 == 2 else AR_HUNDREDS[n // 100])
        n %= 100
    if n == 11:
        pieces.append("أحد عشر" if gender == "m" else "إحدى عشرة")
    elif n == 12:
        pieces.append(("اثني" if other else "اثنا") + " عشر" if gender == "m" else ("اثنتي" if other else "اثنتا") + " عشرة")
    elif 12 < n < 20:
        pieces.append(f"{one[n - 10]} {'عشر' if gender == 'm' else 'عشرة'}")
    elif n >= 20:
        if n % 10:
            pieces.append(("إحدى" if gender == "f" else "واحد") if n % 10 == 1 else two("اثن" if gender == "m" else "اثنت") if n % 10 == 2 else one[n % 10])
        pieces.append(AR_TENS[n // 10] + ("ين" if other else "ون"))
    elif n:
        pieces.append(two("اثن" if gender == "m" else "اثنت") if n == 2 else one[n])
    return " و".join(pieces)


def number(n: int, of: str, gender: str = "", other: bool = False) -> str:
    if n >= 10**12:
        return " ".join((HE_F if of == "he" else AR_M)[int(c)] for c in str(n))
    return hebrew(n, gender or "f") if of == "he" else arabic(n, gender or "m", other)


def digits(text: str, of: str, other: bool = False, gender: str = "") -> str:
    """A number as it stands: 0.75 → אפס נקודה שבע חמש."""
    whole, _, rest = text.replace(",", "").partition(".")
    said = number(int(whole), of, gender, other) if whole == "0" or whole[0] != "0" else " ".join(number(int(c), of) for c in whole)
    return said + (f" {'נקודה' if of == 'he' else 'فاصلة'} " + " ".join(number(int(c), of) for c in rest) if rest else "")


def counted(text: str, unit: tuple, of: str, other: bool = False, raised: str = "") -> str:
    """A number with its unit. `raised`: ² or ³."""
    n = None if "." in text else int(text.replace(",", ""))
    if of == "he":
        gender, single, many, always = unit
        power = {"²": ("רבוע", "רבועים"), "³": ("מעוקב", "מעוקבים"), "": ("", "")}[raised]
        name = lambda one_: " ".join(w for w in ((single, power[0]) if one_ else (many, power[1])) if w)  # noqa: E731
        if n == 1:
            return f"{name(True)} {'אחד' if gender == 'm' else 'אחת'}"
        if n == 2:
            return f"{'שני' if gender == 'm' else 'שתי'} {name(False)}"
        return f"{digits(text, of, gender=gender)} {name(not always and (n is None or n > 10))}"
    gender, single, two, two_other, few, many = unit
    a = "ة" if gender == "f" else ""
    power = {"²": (f"مربع{a}", "مربعان", "مربعين", "مربعة", f"مربع{a or 'ًا'}"), "³": (f"مكعب{a}", "مكعبان", "مكعبين", "مكعبة", f"مكعب{a or 'ًا'}"), "": ("",) * 5}[raised]
    name = lambda word, p: f"{word} {p}".strip()  # noqa: E731
    if n == 1:
        return f"{name(single, power[0])} {'واحد' if gender == 'm' else 'واحدة'}"
    if n == 2:
        return name(two_other, power[2]) if other else name(two, power[1])
    if n is None:
        return f"{digits(text, of, other)} {name(single, power[0])}"
    rest = n % 100
    return f"{digits(text, of, other, gender)} " + (name(few, power[3]) if 3 <= rest <= 10 else name(many, power[4]) if rest > 10 else name(single, power[0]))


LIKE_TENS = (5, 7, 9, 10)  # without the short vowels “two fifths” and “fifty” are written and nearly spoken the same: خُمسين, خمسين


def part(above: int, below: int, of: str, other: bool = False) -> str:
    """3/4 → שלושה רבעים, 7/12 → שבע חלקי שתים עשרה."""
    if of == "he":
        if below not in HE_PARTS or not above:
            return f"{hebrew(above)} חלקי {hebrew(below)}"
        gender, single, many = HE_PARTS[below]
        return single if above == 1 else f"{'שני' if gender == 'm' else 'שתי'} {many}" if above == 2 else f"{hebrew(above, gender)} {many}"
    if below == 100 and above:
        return f"{arabic(above, 'm', other)} من مئة"
    if below not in AR_PARTS or not above or above > 10 or other and above == 2 and below in LIKE_TENS:
        return f"{arabic(above, 'm', other)} على {arabic(below, 'm', True)}"
    single, two, two_other, many = AR_PARTS[below]
    return single if above == 1 else (two_other if other else two) if above == 2 else f"{arabic(above, 'm')} {many}"


def clock(hour: int, minute: int, of: str) -> str:
    if of == "he":
        said = hebrew(hour % 12 or 12)
        return said + ("" if not minute else f" ו{hebrew(minute)}" + (" דקות" if minute < 11 and minute > 1 else ""))
    return AR_HOURS[hour % 12 or 12] + ("" if not minute else f" و{counted(str(minute), AR_UNITS['min'], 'ar')}")


def gender_of(noun: str, of: str) -> tuple[str, bool]:
    """("m" or "f", whether that is certain). "": not a word that is counted."""
    if noun in NEVER_COUNTED:
        return "", True
    bare = noun[1:] if of == "he" and noun[:1] == "ה" and noun[1:] in HE_NOUNS else noun
    known = (HE_NOUNS if of == "he" else AR_NOUNS).get(bare)
    if known:
        return known, True
    if of == "he":
        return ("m", False) if noun.endswith("ים") and len(noun) > 3 else ("f", False) if noun.endswith("ות") and len(noun) > 3 else ("", True)
    return ("f", False) if re.search("(ات|ة)[\u064b-\u0652]*$", noun) and len(noun) > 3 else ("", True)


def aloud(text: str, of: str, unsure: list[tuple[str, str]] | None = None) -> str:
    """The sentence in words only. `unsure` gets (the place, why) for everything that a native reader has to look at."""
    note = unsure.append if unsure is not None else lambda _: None
    units, short = (HE_UNITS, HE_SHORT) if of == "he" else (AR_UNITS, AR_SHORT)
    word = WORDS[of]
    text = MARKS.sub("", text).translate(FIGURES).replace("׳", "'").replace("״", '"').replace("־", "-").replace("–", "-").replace("⋅", "·")
    text = re.sub(r"(?<=\d)٬(?=\d{3})", ",", text)
    other = lambda m: of == "ar" and bool(AR_BEFORE.search(text[:m.start()]))  # noqa: E731 - `text` is always the sentence as it is at this moment

    def change(pattern: str, make) -> None:  # noqa: ANN001
        """Each place by itself and from left to right: the words before it decide the case of an Arabic number."""
        nonlocal text
        at = 0
        while m := re.compile(pattern).search(text, at):
            new = make(m)
            text, at = text[:m.start()] + new + text[m.end():], m.start() + max(1, len(new))

    def said(m: re.Match, new: str, why: str = "") -> str:
        if why:
            note((m[0].strip(), why))
        return f" {new} "

    # a letter that belongs to the number: “ב-5”, “ל-−3”, “ו-20”. In Arabic it stands without a sign
    change(rf"(?<!{word})([ובלמשהכ]{{1,3}})-(?=[−(]?\d|[a-z]\b)" if of == "he" else r"(?<!\w)([وبلكف]{1,2})-?(?=\d)", lambda m: m[1] + GLUE)
    if of == "he" and re.search(rf"ה{GLUE}\d", text):
        note((text.replace(GLUE, "-").strip(), "a number with “the” before it: may be “the third”"))

    # a minus: between two parts of a sum, or the sign of a number
    def until(m: re.Match) -> str:
        if int(m[1]) >= int(m[2]) or re.search("[+−×÷·=]", text):
            return m[0]
        return said(m, f"{m[1]} {'עד' if of == 'he' else 'إلى'} {m[2]}", "from one number to another")
    change(r"(?<![\d.])(\d{1,4})-(\d{1,4})(?![\d-])(?!\s?[+−×÷·=])", until)
    text = re.sub(r"(?<![\w\"'])-(?=\d|[a-z]\b|\()", "−", re.sub(r"(?<=[\da-z)²³%°])\s?-\s?(?=[\da-z(−])", " − ", text))
    change(r"(?<=[\da-z)²³%°])(\s*)−\s*", lambda m: f" {SIGNS[of]['−']} ")
    change(r"−\s*(?=[\d(a-z])", lambda m: f" {'מינוס' if of == 'he' else 'سالب'} ")
    text = text.replace(f"{GLUE} ", GLUE)

    # a time of day
    change(r"(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])", lambda m: said(m, clock(int(m[1]), int(m[2]), of), "a time of day"))
    change(r"(?<=\d)\s?:\s?(?=\d)", lambda m: (" ל" + GLUE) if of == "he" else " إلى ")  # the ratio 12 : 20

    # a number with its unit, a percent sign, money
    for sign, same in short.items():
        text = re.sub(rf"(?<=\d)\s?{re.escape(sign)}(?!\w)", f" {same}", text)
    in_a_sum = bool(re.search(r"[+×÷·=]|פחות|ناقص", text))
    names = "|".join(sorted(map(re.escape, (u for u in units if u not in "₪$€")), key=len, reverse=True))
    per = {"he": {"h": "לשעה", "s": "לשנייה", "min": "לדקה"}, "ar": {"h": "في الساعة", "s": "في الثانية", "min": "في الدقيقة"}}[of]

    money = lambda n: "more than ten with a unit: one or many" if of == "he" and "." not in n and int(n.replace(",", "")) > 10 else ""  # noqa: E731

    def measured(m: re.Match) -> str:
        if len(m[2]) == 1 and m[2].isalpha() and in_a_sum and m[0][-2:-1].isdigit():
            return m[0]  # 3m + 5 = 20: a letter that stands for a number
        new = counted(m[1], units[m[2]], of, other(m), m[3] or "")
        why = "more than ten with a unit: one or many" if of == "he" and not units[m[2]][3] and "." not in m[1] and int(m[1].replace(",", "")) > 10 else \
            "the ending of a number behind “equals”" if of == "ar" and units[m[2]][0] == "f" and re.search(r"=\s*$", text[:m.start()]) and "." not in m[1] and int(m[1].replace(",", "")) % 10 > 2 and int(m[1].replace(",", "")) % 100 > 20 else ""
        return said(m, new + (f" {per[m[4]]}" if m[4] else ""), why)
    change(r"([₪$€])\s?(" + AMOUNT + ")", lambda m: said(m, counted(m[2], units[m[1]], of, other(m)), money(m[2])))
    change(rf"({AMOUNT})\s?([₪$€])", lambda m: said(m, counted(m[1], units[m[2]], of, other(m)), money(m[1])))
    if of == "ar":
        change(rf"({AMOUNT})\s?%", lambda m: said(m, digits(m[1], of, other(m)) + " بالمئة"))
    change(rf"(?<![\d.,])({AMOUNT})\s?({names})([²³])?(?:/(h|s|min))?(?![\w²³/])", measured)

    # powers, parts of a whole
    change(r"²|\^\s?2\b", lambda m: " בריבוע " if of == "he" else " تربيع ")
    change(r"³|\^\s?3\b", lambda m: " בשלישית " if of == "he" else " تكعيب ")
    change(r"\s?\^\s?(\d+|[a-z]\b)", lambda m: f" {'בחזקת' if of == 'he' else 'أس'} {m[1]} ")
    change(r"(?<![\d./])(\d+)\s(\d)/(\d{1,3})(?![\d/])", lambda m: said(m, f"{number(int(m[1]), of, other=other(m))} ו{part(int(m[2]), int(m[3]), of)}" if of == "he" else f"{number(int(m[1]), of, other=other(m))} و{part(int(m[2]), int(m[3]), of, other(m))}", "a whole number with a part"))
    change(r"(?<![\d./])(\d+)/(\d+)(?![\d/])", lambda m: said(m, part(int(m[1]), int(m[2]), of, other(m)), "a part with “over”" if int(m[2]) not in (HE_PARTS if of == "he" else AR_PARTS) else ""))

    # brackets: around one negative number nobody says them
    text = re.sub(r"\(\s*((?:מינוס|سالب)\s+\d+(?:\.\d+)?)\s*\)", r" \1 ", text)
    if re.search(r"\([^()\u0590-\u06ff]*[\da-z][^()]*\)", text):
        opens, shuts = ("פותחים סוגריים", "סוגרים סוגריים") if of == "he" else ("نفتح القوس", "نغلق القوس")
        note((text.strip(), "how brackets are said"))
        text = re.sub(r"(?<=[\da-z)])\s?\(", f" {SIGNS[of]['·']} (", text)
        comma = "," if of == "he" else "،"
        text = re.sub(r"\(", f"{comma} {opens}{comma} ", re.sub(r"\)", f"{comma} {shuts}{comma} ", text))

    if of == "he":
        for m in re.finditer(r"(?<![\d.,])2(?=[a-z]\b)", text):
            note((text[m.start():m.start() + 2], "two of a letter: “שתיים איקס” or “שני איקס”"))

    # a number before the thing that is counted
    def things(m: re.Match) -> str:
        gender, sure = gender_of(m[2], of)
        n = int(m[1].replace(",", ""))
        if not gender:
            return m[0]
        why = "" if sure else "the gender of this word is taken from its ending"
        if of == "he":
            if n == 1:
                return said(m, f"{m[2]} {'אחד' if gender == 'm' else 'אחת'}", why)
            return said(m, f"{('שני' if gender == 'm' else 'שתי') if n == 2 else number(n, of, gender)} {m[2]}", why)
        if n in (1, 2):
            return said(m, f"{m[2]} {'واحد' if gender == 'm' else 'واحدة'}" if n == 1 else f"{number(n, of, gender, other(m))} {m[2]}", why or ("two of something has a form of its own" if n == 2 else ""))
        return said(m, f"{number(n, of, gender, other(m))} {m[2]}", why)
    change(rf"(?<![\d.,/])(\d+(?:,\d{{3}})*)\s+({word}+)(?!{word})", things)

    # what is left: letters, numbers, signs
    change(rf"(?<![A-Za-z])([{LETTER}{LETTER.upper()}])(?![A-Za-z'])", lambda m: said(m, LETTERS[of][m[1].lower()], "" if m[1] in SURE_LETTERS else "the name of this letter"))
    if of == "ar":  # what he makes equal is an object: يساوي صفرًا
        change(r"(?<==)\s*([01])(?![\d.,/])", lambda m: said(m, "صفرًا" if m[1] == "0" else "واحدًا"))
        change(r"(?<=≠)\s*([01])(?![\d.,/])", lambda m: said(m, "صفرًا" if m[1] == "0" else "واحدًا"))
        for m in re.finditer(r"(?:العدد|الرقم|عدد|رقم)\s+(\d+)", text):
            if m[1] == "2" or int(m[1]) > 11 and int(m[1]) % 100 not in range(13, 20):
                note((m[0], "the case of a number behind “the number”"))
    change(AMOUNT, lambda m: said(m, digits(m[0], of, other(m)), "the figures after the point, one by one" if re.search(r"\.\d\d", m[0]) else ""))
    for sign, name in SIGNS[of].items():
        text = text.replace(sign, f" {name} ")
    text = re.sub(rf"{GLUE}\s*", "", re.sub(r"\s+", " ", text))
    text = re.sub(r"\s+([,.;:?!)،؛؟])", r"\1", text)
    return re.sub(r"([,،])(?:\s*[,،])+", r"\1", re.sub(r"[,،]\s*([.?!؟])", r"\1", text)).strip(" ,،")
