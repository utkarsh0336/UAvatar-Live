"""What the machine says about an answer. Choices by the key, numbers and formulas by calculation (SymPy), short texts by a rubric: one point for each idea,
with the place in the text that shows it. Only key and calculation are certain; a rubric is a suggestion until the teacher says yes (PDF 8.3).

Nothing a student writes is ever run as code: only digits, one letter as the unknown, + - * / ^ ( ) and the point are read. Its size is bounded before
anything is calculated (no tower of powers, one-digit powers, few digits), and the calculation itself runs in a process of its own with a hard limit of
time and memory (worker.py). A number that can be read in two ways ("1,000" in Arabic, "1,5" in English, "2 3") is not calculated: the teacher decides.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from tokenize import TokenError

import sympy
from sympy.parsing.sympy_parser import implicit_multiplication, parse_expr, standard_transformations

KINDS = ("one", "many", "number", "text", "match", "picture")
LETTERS = {c: sympy.Symbol(c) for c in "abcdefghijklmnopqrstuvwxyz"}
READ = standard_transformations + (implicit_multiplication,)
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
SIGNS = {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-", "：": ":", "⁄": "/"}
MOST = 60  # signs of one number or formula
MOST_DIGITS = 30  # digits in all
MOST_POWERS = 3
MOST_TERMS = 1000  # terms once multiplied out: (x + 1)^2 has 4 at most, (a + b + ... + z)^9 millions
# One number as it is written: digits with signs between groups. NFKC has made every kind of space (no-break, thin, narrow) a plain one already.
RUN = re.compile(r"\d+(?:[ ,.٬٫،]\d+)*")
COMMAS = ",،"


@dataclass
class Judged:
    points: Decimal
    out_of: Decimal
    correct: bool | None
    how: str  # key, sum, rubric, nobody (the teacher decides), late (the teacher decides), teacher
    why: dict = field(default_factory=dict)

    @property
    def final(self) -> bool:
        return self.how in ("key", "sum")


def two(n: float | Decimal) -> Decimal:
    return Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def number(run: str, language: str = "en") -> str | None:
    """One number as written, with its signs between the digits: as plain digits with a point, or None when it can be read in two ways.

    The point and ٫ are decimal signs, a space and ٬ separate groups of three. A comma separates groups in English and Hebrew (1,000) and is a decimal
    sign in Arabic (2,5); "1,000" in Arabic and "1,5" in English can mean two things. Groups must be of three digits, so two numbers side by side
    ("2 3") are never read as one, and never multiplied.
    """
    signs, parts = re.findall(r"\D", run), re.split(r"\D", run)
    if not signs:
        return run
    points = [i for i, s in enumerate(signs) if s in ".٫"]
    if len(points) > 1:
        return None
    point = points[0] if points else None
    commas = [i for i, s in enumerate(signs) if s in COMMAS]
    if point is None and language == "ar" and len(commas) == 1 and commas[0] == len(signs) - 1 and len(parts[-1]) != 3:
        point = commas[0]  # 2,5 in Arabic
    if point is not None and point != len(signs) - 1:
        return None  # 1.000,5 or 1.5 000
    whole, groups = (parts[: point + 1], signs[:point]) if point is not None else (parts, signs)
    if groups:
        kinds = {"," if s in COMMAS else s for s in groups}
        if len(kinds) > 1:
            return None
        if kinds == {","} and language == "ar" and point is None and len(groups) == 1:
            return None  # 1,000 in Arabic: a thousand, or one point nought nought nought
        if not (1 <= len(whole[0]) <= 3 and all(len(p) == 3 for p in whole[1:])):
            return None  # 1,5 in English, 2 3, 12 34
    return "".join(whole) + (f".{parts[-1]}" if point is not None else "")


def terms(text: str) -> int:
    """How many terms a formula can have at most once it is multiplied out, counted on its signs alone (no SymPy): (x + 1)^2 4, (a+b)(c+d) 4,
    (a + b + ... + z)^9 26^9. A sum of many letters to a power is cheap to type and expensive to calculate."""
    at, most = 0, MOST_TERMS * 1000

    def group() -> int:
        nonlocal at
        total, now = 0, 1  # a sum of products
        while at < len(text):
            sign = text[at]
            if sign == ")":
                break
            at += 1
            if sign in "+-":
                total, now = min(total + now, most), 1
                continue
            if sign == "(":
                size = group()
                at += 1  # its ")"
            elif sign.isalnum():
                size = 1
            else:
                continue  # * / . and spaces
            if power := re.match(r"\s*\^\s*(\d)", text[at:]):
                size, at = min(size ** int(power.group(1)), most), at + power.end()
            now = min(now * size, most)
        return min(total + now, most)

    count = group()
    while at < len(text):  # a ")" too many: what follows counts as well
        at += 1
        count = min(count * group(), most)
    return count


def _too_big(text: str) -> str:
    """'' when a formula is small enough to be calculated at once; else why not. Looked at before anything is calculated."""
    if re.search(r"[a-z]{2}|\*\*|\.\d*\.", text):  # one letter at a time, no ** of Python
        return "unreadable"
    if re.search(r"\d{13}", text):  # no endless numbers
        return "too_big"
    if sum(c.isdigit() for c in text) > MOST_DIGITS or text.count("^") > MOST_POWERS:
        return "too_big"
    for hit in re.finditer(r"\^", text):
        after = text[hit.end():].lstrip()
        if not re.match(r"\d(?![\d.])", after) or after[1:].lstrip().startswith("^"):
            return "too_big"  # powers of one digit only, never a tower: 9^9^9, 9^(9^9)
        before = text[: hit.start()].rstrip()
        if before.endswith(")"):  # a group raised to a power has no power inside: (9^9)^9
            depth, i = 0, len(before) - 1
            while i >= 0:
                depth += {")": 1, "(": -1}.get(before[i], 0)
                if depth == 0:
                    break
                i -= 1
            if "^" in before[max(i, 0):]:
                return "too_big"
    if terms(text) > MOST_TERMS:
        return "too_big"
    return ""


PLAIN_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def quick(key: dict, given: dict, marks: float | Decimal, language: str = "en") -> Judged | None:
    """A plain number against a plain number ("7", "-3", "2.5", also "1 000" or "x = 7"): decided at once, without SymPy and without the marking process.
    None: it needs calculating (a fraction, a formula) or it cannot be read; judge() says which."""
    written = str(given.get("value", ""))
    text, why = plain(written, language)
    wanted, why_key = plain(str(key.get("value", "")), "en")
    if why or why_key or not PLAIN_NUMBER.fullmatch(text.replace(" ", "")) or not PLAIN_NUMBER.fullmatch(wanted.replace(" ", "")):
        return None
    value, right, marks = Decimal(text.replace(" ", "")), Decimal(wanted.replace(" ", "")), two(marks)
    ok = abs(value - right) <= Decimal(str(key.get("within") or 0))
    return Judged(marks if ok else Decimal("0.00"), marks, ok, "sum", {"read": format(value.normalize(), "f"), "wanted": format(right.normalize(), "f"), "written": written})


def plain(text: str, language: str = "en") -> tuple[str, str]:
    """A number or a formula as a student types it, as plain signs that can be calculated at once ("1 000" -> "1000"), or "" and why not: "two_ways"
    (it can be read in two ways), "too_big", "unreadable". Only text work, no calculation: the service does it before anything goes to the marking process."""
    raw = unicodedata.normalize("NFKC", str(text)).translate(DIGITS).strip().lower()
    if len(raw) > MOST:
        return "", "too_big"
    for a, b in SIGNS.items():
        raw = raw.replace(a, b)
    raw = re.sub(r"^\s*[a-z]\s*=", "", raw)  # x = 4
    raw = re.sub(r"=\s*[a-z]\s*$", "", raw)  # 4 = x
    out, at = [], 0
    for run in RUN.finditer(raw):
        digits = number(run.group(), language)
        if digits is None:
            return "", "two_ways"
        out += [raw[at:run.start()], digits]
        at = run.end()
    text = ("".join(out) + raw[at:]).strip()
    if not text or not re.fullmatch(r"[0-9a-z.+\-*/()^ ]+", text):
        return "", "unreadable"
    if re.search(r"[\d.]\s+[\d.]", text):
        return "", "two_ways"  # two numbers side by side are never multiplied
    if why := _too_big(text):
        return "", why
    return text, ""


def read(text: str, language: str = "en") -> tuple[sympy.Expr | None, str]:
    """A number or a formula as a student types it: "4", "8/2", "x = 4", "2(x+3)", "٤", "1 000", "2,5" in Arabic. The value, or None and why not."""
    text, why = plain(text, language)
    if why:
        return None, why
    try:
        e = parse_expr(text.replace("^", "**"), local_dict=dict(LETTERS), global_dict={"Integer": sympy.Integer, "Float": sympy.Float, "Rational": sympy.Rational, "Symbol": sympy.Symbol},
                       transformations=READ, evaluate=True)
    except (sympy.SympifyError, SyntaxError, TypeError, ValueError, ZeroDivisionError, TokenError, OverflowError, RecursionError):
        return None, "unreadable"
    if not isinstance(e, sympy.Expr) or e.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo):
        return None, "unreadable"
    return (sympy.nsimplify(e, rational=True) if e.is_number else e), ""


def formula(text: str, language: str = "en") -> sympy.Expr | None:
    return read(text, language)[0]


def same(given: sympy.Expr, wanted: sympy.Expr, within: float = 0) -> bool | None:
    """True or False; None when it cannot be decided for certain (a root of a negative number, say): then the teacher decides."""
    try:
        if given.is_number and wanted.is_number:
            if within:
                difference = complex(sympy.N(given - wanted))
                return abs(difference.imag) < 1e-12 and abs(difference.real) <= within
            return bool(sympy.simplify(given - wanted) == 0)
        return bool(sympy.simplify(sympy.expand(given - wanted)) == 0)
    except (TypeError, ValueError, ArithmeticError, RecursionError):
        return None


# --- short texts: one point for each idea of the rubric -------------------------------------------------------------------------------------------------------

# Letters that are written in another form in the same word: alef with hamza or madda, final yeh, tatweel.
SAME_LETTER = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ـ": ""}
HEBREW = range(0x05D0, 0x05EB)
# Words that can stand before one of the rubric: a conjunction, a preposition or the article, joined to the word in Hebrew and Arabic.
PREFIX = {"he": "(?:[והבכלמש]{1,3})?", "ar": "(?:[وفبلك]?(?:ال)?)?", "en": ""}
# A word that turns the idea round when it stands just before it, in the same sentence: "I did not subtract 5".
NOT = {"en": {"not", "no", "never", "dont", "didnt", "doesnt", "cannot", "cant", "wont", "without", "nor"},
       "he": {"לא", "אין", "בלי", "מבלי", "אסור"},  # not אל: it is also "to"
       "ar": {"لا", "لم", "لن", "ليس", "ليست", "ما", "بدون", "دون", "غير"}}
BEFORE = 3  # words before a hit that are looked at for a "not"


def _fold(text: str) -> tuple[str, list[int]]:
    """For finding an idea: small letters, without accents and without the vowel signs of Hebrew and Arabic, one form of each Arabic letter, and no
    maqaf or hyphen right after a Hebrew letter (ב־3 = ב-3 = ב3). With the place of each sign in the text."""
    kept, places = [], []
    for i, c in enumerate(text):
        if unicodedata.category(c) == "Mn":
            continue
        if c in "־-" and kept and ord(kept[-1][-1]) in HEBREW and i + 1 < len(text) and not text[i + 1].isspace():
            continue
        c = SAME_LETTER.get(c, c)
        if not c:
            continue
        small = c.lower()
        kept.append(small if len(small) == 1 else c)
        places.append(i)
    return "".join(kept), places


def _turned(plain: str, start: int) -> bool:
    """A "not" among the few words before this place, in the same sentence."""
    sentence = re.split(r"[.!?;:\n]", plain[:start])[-1]
    words = re.findall(r"\w+(?:['’]\w+)?", sentence)[-BEFORE:]
    every = set().union(*NOT.values())
    bare = lambda w: w.replace("'", "").replace("’", "")
    # "and not" is one word in Hebrew and Arabic: ולא, ولا, فلا
    return any(bare(w) in every or (len(w) > 2 and w[0] in "וوف" and w[1:] in every) or w.endswith(("n't", "n’t")) for w in words)


def ideas(text: str, rubric: list[dict], language: str = "en") -> tuple[list[dict], list[int], list[dict]]:
    """For each idea of the rubric: the first place in the text where one of its words stands, not turned round by a "not" just before it.
    Returns the found ones, the numbers of the missing ones, and the ones found only after a "not" (they count nothing; the teacher sees them)."""
    plain, places = _fold(text)
    prefix = PREFIX.get(language, "")
    found, missing, turned = [], [], []
    for i, idea in enumerate(rubric):
        at, against = None, None
        for words in idea.get("words", []):
            parts = [re.escape(_fold(w)[0]) for w in str(words).split()]
            if not parts:
                continue
            for hit in re.finditer(r"(?<!\w)" + prefix + r"\s+".join(parts) + r"(?!\w)", plain):
                if _turned(plain, hit.start()):
                    against = against or (hit.start(), hit.end())
                    continue
                if at is None or hit.start() < at[0]:
                    at = (hit.start(), hit.end())
                break
        if at:
            at = (places[at[0]], places[at[1] - 1] + 1)
            found.append({"idea": i, "says": idea.get("says", ""), "at": list(at), "words": text[at[0]:at[1]]})
        else:
            missing.append(i)
            if against:
                against = (places[against[0]], places[against[1] - 1] + 1)
                turned.append({"idea": i, "says": idea.get("says", ""), "at": list(against), "words": text[against[0]:against[1]]})
    return found, missing, turned


# --- the judgement ---------------------------------------------------------------------------------------------------------------------------------------------

def judge(kind: str, body: dict, key: dict, given: dict, marks: float | Decimal, language: str = "en") -> Judged:
    """language: the language of the page the student answered in; it says how a number is written."""
    marks = two(marks)
    zero = Decimal("0.00")
    if kind in ("one", "picture"):
        ok = given.get("choice") == key.get("right")
        return Judged(marks if ok else zero, marks, ok, "key", {"right": key.get("right")})
    if kind == "many":
        ok = sorted(set(given.get("choices") or [])) == sorted(set(key.get("right") or []))
        return Judged(marks if ok else zero, marks, ok, "key", {"right": key.get("right")})
    if kind == "match":
        wanted, chosen = list(key.get("pairs") or []), list(given.get("pairs") or [])
        good = sum(1 for a, b in zip(chosen, wanted) if a == b)
        share = good / len(wanted) if wanted else 0
        return Judged(two(marks * Decimal(str(share))), marks, good == len(wanted) and bool(wanted), "key", {"good": good, "of": len(wanted)})
    if kind == "number":
        written = str(given.get("value", ""))
        value, why = read(written, language)
        wanted = read(str(key.get("value", "")), "en")[0] if value is not None else None
        if value is None or wanted is None:
            return Judged(zero, marks, None, "nobody", {"read": False, "reason": why or "unreadable", "written": written})
        ok = same(value, wanted, float(key.get("within") or 0))
        if ok is None:
            return Judged(zero, marks, None, "nobody", {"read": False, "reason": "unsure", "written": written})
        return Judged(marks if ok else zero, marks, ok, "sum", {"read": str(value), "wanted": str(wanted), "written": written})
    if kind == "text":
        rubric = key.get("ideas") or []
        text = str(given.get("text", ""))
        if not rubric or not text.strip():
            return Judged(zero, marks, None if text.strip() else False, "nobody" if text.strip() else "rubric", {"found": [], "missing": list(range(len(rubric)))})
        found, missing, turned = ideas(text, rubric, language)
        each = marks / len(rubric)
        return Judged(two(each * len(found)), marks, None, "rubric", {"found": found, "missing": missing, "turned": turned})
    raise ValueError(f"There is no kind {kind}")


def check_question(kind: str, body: dict, key: dict) -> str:
    """What is wrong with a new question, or "". So that no question comes into the bank that cannot be answered or marked."""
    options = body.get("options") or []
    if kind in ("one", "many", "picture"):
        if not 2 <= len(options) <= 8 or not all(str(o).strip() for o in options):
            return "Give two to eight options."
        right = key.get("right")
        rights = right if kind == "many" else [right]
        if not isinstance(rights, list) or not rights or not all(isinstance(r, int) and 0 <= r < len(options) for r in rights):
            return "Mark the right option."
    elif kind == "number":
        if read(str(key.get("value", "")), "en")[0] is None:
            return "The right answer must be a number or a formula that can be calculated, written with a point for decimals."
    elif kind == "text":
        rubric = key.get("ideas") or []
        if not 1 <= len(rubric) <= 6 or not all(i.get("says") and i.get("words") for i in rubric):
            return "Give one to six ideas, each with the words that show it."
    elif kind == "match":
        left, right, pairs = body.get("left") or [], body.get("right") or [], key.get("pairs") or []
        if not 2 <= len(left) <= 8 or len(right) != len(left) or sorted(pairs) != list(range(len(left))):
            return "Give two to eight pairs."
    else:
        return "There is no such kind of question."
    return ""
