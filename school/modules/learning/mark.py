"""What the machine says about an answer. Choices by the key, numbers and formulas by calculation (SymPy), short texts by a rubric: one point for each idea,
with the place in the text that shows it. Only key and calculation are certain; a rubric is a suggestion until the teacher says yes (PDF 8.3).

Nothing a student writes is ever run as code: only digits, one letter as the unknown, + - * / ^ ( ) and the point are read.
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
SIGNS = {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-", "٫": ".", "：": ":", "⁄": "/"}
MOST = 60  # signs of one number or formula


@dataclass
class Judged:
    points: Decimal
    out_of: Decimal
    correct: bool | None
    how: str  # key, sum, rubric or nobody
    why: dict = field(default_factory=dict)

    @property
    def final(self) -> bool:
        return self.how in ("key", "sum")


def two(n: float | Decimal) -> Decimal:
    return Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def formula(text: str) -> sympy.Expr | None:
    """A number or a formula as a student types it: "4", "8/2", "x = 4", "2(x+3)", "٤", "2,5". None: it cannot be read for certain."""
    text = unicodedata.normalize("NFKC", str(text)).translate(DIGITS).strip().lower()
    for a, b in SIGNS.items():
        text = text.replace(a, b)
    text = re.sub(r"^\s*[a-z]\s*=", "", text)  # x = 4
    text = re.sub(r"=\s*[a-z]\s*$", "", text)  # 4 = x
    if re.fullmatch(r"\s*-?\d+,\d+\s*", text):  # a decimal comma
        text = text.replace(",", ".")
    text = text.strip()
    if not text or len(text) > MOST or not re.fullmatch(r"[0-9a-z.+\-*/()^ ]+", text):
        return None
    if re.search(r"[a-z]{2}|\*\*|\^(?!\d(?!\d))|\d{13}|\.\d*\.", text):  # one letter at a time, small powers only, no endless numbers
        return None
    try:
        e = parse_expr(text.replace("^", "**"), local_dict=dict(LETTERS), global_dict={"Integer": sympy.Integer, "Float": sympy.Float, "Rational": sympy.Rational, "Symbol": sympy.Symbol},
                       transformations=READ, evaluate=True)
    except (sympy.SympifyError, SyntaxError, TypeError, ValueError, ZeroDivisionError, TokenError):
        return None
    if not isinstance(e, sympy.Expr) or e.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo):
        return None
    return sympy.nsimplify(e, rational=True) if e.is_number else e


def same(given: sympy.Expr, wanted: sympy.Expr, within: float = 0) -> bool:
    if given.is_number and wanted.is_number:
        return abs(float(given - wanted)) <= within if within else sympy.simplify(given - wanted) == 0
    try:
        return sympy.simplify(sympy.expand(given - wanted)) == 0
    except (TypeError, ValueError):
        return False


def _fold(text: str) -> tuple[str, list[int]]:
    """For finding an idea: small letters, without accents and without the vowel signs of Hebrew and Arabic. With the place of each sign in the text."""
    kept, places = [], []
    for i, c in enumerate(text):
        if unicodedata.category(c) == "Mn":
            continue
        small = c.lower()
        kept.append(small if len(small) == 1 else c)
        places.append(i)
    return "".join(kept), places


def ideas(text: str, rubric: list[dict]) -> tuple[list[dict], list[int]]:
    """For each idea of the rubric: the first place in the text where one of its words stands. Returns the found ones and the numbers of the missing ones."""
    plain, places = _fold(text)
    found, missing = [], []
    for i, idea in enumerate(rubric):
        at = None
        for words in idea.get("words", []):
            parts = [re.escape(_fold(w)[0]) for w in str(words).split()]
            if not parts:
                continue
            hit = re.search(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)", plain)
            if hit and (at is None or hit.start() < at[0]):
                at = (hit.start(), hit.end())
        if at:
            at = (places[at[0]], places[at[1] - 1] + 1)
            found.append({"idea": i, "says": idea.get("says", ""), "at": list(at), "words": text[at[0]:at[1]]})
        else:
            missing.append(i)
    return found, missing


def judge(kind: str, body: dict, key: dict, given: dict, marks: float | Decimal) -> Judged:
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
        read, wanted = formula(str(given.get("value", ""))), formula(str(key.get("value", "")))
        if read is None or wanted is None:
            return Judged(zero, marks, None, "nobody", {"read": False})
        ok = same(read, wanted, float(key.get("within") or 0))
        return Judged(marks if ok else zero, marks, ok, "sum", {"read": str(read), "wanted": str(wanted)})
    if kind == "text":
        rubric = key.get("ideas") or []
        text = str(given.get("text", ""))
        if not rubric or not text.strip():
            return Judged(zero, marks, None if text.strip() else False, "nobody" if text.strip() else "rubric", {"found": [], "missing": list(range(len(rubric)))})
        found, missing = ideas(text, rubric)
        each = marks / len(rubric)
        return Judged(two(each * len(found)), marks, None, "rubric", {"found": found, "missing": missing})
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
        if formula(str(key.get("value", ""))) is None:
            return "The right answer must be a number or a formula that can be calculated."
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
