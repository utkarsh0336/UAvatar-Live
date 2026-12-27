"""Reads the sum of a visitor, or says that it did not understand it. It never guesses.

The text comes from anybody on an open page. So: it is short, it is read once from left to right, sign by sign, with no pattern (regular expression) that could
run long, and nothing of it is ever run as code. Every word and every sign has to be known: one that is not (a "not", a "²", a second unknown), or a spelling
with two meanings (1/2x, 3 x 5, 2,5), ends it with NotSure. What was read is worked out with exact fractions; SymPy then has to find the same (`_sympy_agrees`),
through the reader of module 1 (trainer/live/sums.py), which builds its terms by hand as well.

    look("5 + 3x = 20")            Look(kind="solved", ...)
    look("2x + 3 = 11, x = 5")     Look(kind="claim_no", ...)
    look("Is 9 not a prime?")      raises NotSure
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, field, replace
from fractions import Fraction

MOST_SIGNS, MOST_TOKENS, MOST_DIGITS = 100, 48, 6


class NotSure(Exception):
    """This is not surely understood. The teacher says so and shows how to ask."""


# ---------------------------------------------------------------- words
ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SIGN_WORDS = {"plus": "+", "minus": "-", "negative": "-", "times": "*", "over": "/", "equals": "=", "equal": "=",
              "פלוס": "+", "ועוד": "+", "מינוס": "-", "פחות": "-", "כפול": "*", "חלקי": "/", "שווה": "=", "שווים": "=",
              "زائد": "+", "ناقص": "-", "ضرب": "*", "يساوي": "=", "تساوي": "="}
IS = {"is", "הוא", "היא", "هو", "هي"}
ENDS = set("so then therefore thus hence and because אז לכן ולכן וגם כי اذن اذا فان لان".split())  # a new line of thought: like a comma
# Words around a sum that change nothing in it. A word that is not here (not, half, twice, more, wrong, why ...) ends the reading.
AROUND = set("""solve please pls find calculate compute what whats what's which the value of answer solution equation how much can you could would me us for to this that it its it's in with work out if when where given
let let's lets eitan hi hello hey show tell do does i we get got think right correct true check whether be must my our ok okay thanks thank here help number behind hiding hidden unknown root satisfy satisfies fit fits
פתור פתרי פתרו פתרון הפתרון לפתור נא בבקשה מצא מצאי מצאו חשב חשבי חשבו מה מהו מהי כמה זה זו זאת את של הערך ערך ערכו התשובה תשובה תשובתי האם אם כאשר נכון המשוואה משוואה במשוואה עבור לי לנו אפשר תוכל איתן שלום היי תודה בדוק בדקו לבדוק יוצא יצא קיבלתי שלי גם
حل احسب اوجد جد ما ماذا كم هل من فضلك قيمة القيمة الجواب الاجابة جوابي الحل ان كان كانت عندما في المعادلة معادلة لي لنا يمكنك صحيح الصحيح مرحبا شكرا تحقق اجابتي""".split())
ASKS = set("what whats what's how mean means meaning מה מהו מהי כמה פירוש אומר הפירוש ما ماذا كم معنى يعني".split())
MEANS = set("mean means meaning stand stands פירוש הפירוש אומר משמעות המשמעות معنى يعني".split())
MINUS, TIMES, OVER = "-\u2212\u2013\u2010\u2011\ufe63\uff0d", "*\u00d7\u00b7\u22c5\u2219\u2715\u2716", "/\u00f7\u2044\u2215"
BREAKS = ",;?!\n\r\"\u201c\u201d\u00ab\u00bb\u201e\u060c\u061b\u061f\u2192\u21d2\u27f9\u27f6"
SILENT = {0xFEFF, 0x061C, *range(0x200B, 0x2010), *range(0x202A, 0x202F), *range(0x2066, 0x206A)}  # marks of direction and of no width
ARABIC_X = {"س": "x", "ص": "y", "ع": "z"}  # the letters of unknowns in Arabic school books; answered as x, y, z


@dataclass(frozen=True)
class T:
    kind: str  # number, letter, sign, word, end
    value: object
    space: bool = False  # a space stands before it


# ---------------------------------------------------------------- signs to tokens
def _tokens(text: str) -> list[T]:
    if len(text) > MOST_SIGNS:
        raise NotSure
    signs = []
    for ch in text:
        if ord(ch) in SILENT or unicodedata.category(ch) == "Mn":
            continue
        if unicodedata.category(ch) == "No":
            raise NotSure  # ², ½, ①
        if (d := unicodedata.decimal(ch, None)) is not None:
            ch = str(d)
        elif len(plain := unicodedata.normalize("NFKC", ch)) == 1:
            ch = plain  # full-width and italic letters and signs
        signs.append({"أ": "ا", "إ": "ا", "آ": "ا", "\u066b": ".", "\u2019": "'"}.get(ch, ch.lower()[:1]))
    out: list[T] = []
    i, space = 0, False
    at = lambda n: signs[n] if 0 <= n < len(signs) else ""
    digit = lambda ch: ch != "" and ch in "0123456789"

    def put(kind: str, value: object) -> None:
        nonlocal space
        out.append(T(kind, value, space))
        space = False

    while i < len(signs):
        ch = signs[i]
        if ch in BREAKS:
            put("end", ch)
        elif ch.isspace():
            space = True
        elif digit(ch) or ch == "." and digit(at(i + 1)) and not digit(at(i - 1)) and not at(i - 1).isalpha():
            start = i
            while digit(at(i)):
                i += 1
            if at(i) == "." and digit(at(i + 1)):
                i += 1
                while digit(at(i)):
                    i += 1
                if at(i) == "." and digit(at(i + 1)):
                    raise NotSure  # 1.2.3
            if at(i) == "," and digit(at(i + 1)) or sum(map(digit, signs[start:i])) > MOST_DIGITS:
                raise NotSure  # 2,5 or 1,000: it can mean two things
            put("number", Fraction("0" + "".join(signs[start:i])))
            continue
        elif ch.isalpha():
            start = i
            while at(i).isalpha() or at(i) == "'" and at(i - 1).isalpha() and at(i + 1).isalpha():
                i += 1
            word = "".join(signs[start:i])
            if "\u05d0" <= word <= "\u05ea" and len(word) == 1 and at(i) == "-" and at(i + 1) != " ":
                i += 1  # a Hebrew prefix with its hyphen: "ב-3x + 5 = 20" is no minus
                space = True
                continue
            if at(i) in MINUS and at(i) and len(word) > 1 and at(i + 1).isalpha() and at(i + 2).isalpha():
                i += 1  # twenty-five
                put("word", word)
                space = True
                continue
            if at(i) in MINUS and at(i) and len(word) > 1:
                raise NotSure  # "answer-3x", "three-x": a hyphen or a minus?
            put(*(("letter", ARABIC_X.get(word, word)) if len(word) == 1 and (word in ARABIC_X or "a" <= word <= "z" and word not in "eio") else ("word", word)))
            continue
        elif ch in MINUS:
            if at(i + 1) == ">":
                put("end", ">")
                i += 2
                continue
            put("sign", "-")
        elif ch == "=" and at(i + 1) == ">":
            put("end", ">")
            i += 2
            continue
        elif ch in TIMES:
            put("sign", "*")
        elif ch in OVER:
            put("sign", "/")
        elif ch in "+=():":
            put("sign", ch)
        elif ch == ".":
            put("end", ch)
        else:
            raise NotSure
        i += 1
    if len(out) > MOST_TOKENS:
        raise NotSure
    return out


def _words(tokens: list[T]) -> list[T]:
    """Words become numbers and signs where they are ones. Every other word has to be a known one."""
    out: list[T] = []
    i = 0
    while i < len(tokens):
        t, after = tokens[i], [n.value if n.kind == "word" else None for n in tokens[i + 1:i + 3]]
        i += 1
        if t.kind != "word":
            out.append(t)
        elif t.value in ONES or t.value in TENS:
            n = ONES.get(t.value, TENS.get(t.value))
            if t.value in TENS and after and ONES.get(after[0], 0) in range(1, 10):
                n, i = n + ONES[after[0]], i + 1
            out.append(T("number", Fraction(n), t.space))
        elif t.value in ("divided", "multiplied") and after and after[0] == "by":
            out.append(T("sign", "/" if t.value == "divided" else "*", True))
            i += 1
        elif t.value in SIGN_WORDS:
            if t.value in ("equal", "equals") and out and out[-1].kind == "word" and out[-1].value in IS:
                out.pop()  # "is equal to"
            i += t.value in ("equal", "equals") and bool(after) and after[0] == "to"
            out.append(T("sign", SIGN_WORDS[t.value], True))
        elif t.value in ENDS:
            out.append(T("end", t.value))
        elif t.value in IS or t.value in AROUND or t.value in MEANS:
            out.append(t)
        else:
            raise NotSure
    return out


# ---------------------------------------------------------------- tokens to terms
@dataclass(frozen=True)
class Line:
    """a times the unknown, plus b."""
    a: Fraction
    b: Fraction

    def at(self, x: Fraction) -> Fraction:
        return self.a * x + self.b


def _side(ts: list[T]) -> Line:
    """One side, by the usual order of the signs."""
    at = 0
    sign = lambda n, which: n < len(ts) and ts[n].kind == "sign" and ts[n].value in which

    def atom() -> Line:
        nonlocal at
        if at >= len(ts):
            raise NotSure
        t, at = ts[at], at + 1
        if t.kind == "number":
            return Line(Fraction(0), t.value)
        if t.kind == "letter":
            return Line(Fraction(1), Fraction(0))
        if t.value == "(":
            inside = summed()
            if not sign(at, ")"):
                raise NotSure
            at += 1
            return inside
        raise NotSure

    def signed() -> Line:
        """A number after × or ÷, perhaps with its own minus: 3 · -5. The minus has to stand at its number."""
        nonlocal at
        if sign(at, "-"):
            if at + 1 >= len(ts) or ts[at + 1].space or ts[at + 1].kind != "number":
                raise NotSure
            at += 1
            got = atom()
            return Line(-got.a, -got.b)
        return atom()

    def product() -> Line:
        nonlocal at
        value, after_division = atom(), False
        while at < len(ts):
            t = ts[at]
            if sign(at, "*"):
                at, after_division = at + 1, False
                by = signed()
            elif sign(at, "/:"):
                at, after_division = at + 1, True
                by = signed()
                if by.a or not by.b:
                    raise NotSure  # 3/x, 3/0
                value = Line(value.a / by.b, value.b / by.b)
                continue
            elif t.kind == "letter" or t.kind == "sign" and t.value == "(":
                before = ts[at - 1]
                if after_division or before.kind == "letter":
                    raise NotSure  # 1/2x can be half of x or 1 over 2x; x(3); xx
                by = atom()
            elif t.kind == "number":
                raise NotSure  # 3 5; x 3; (x + 1)2
            else:
                break
            if value.a and by.a:
                raise NotSure  # x · x is no line
            value = Line(value.a * by.b + by.a * value.b, value.b * by.b)
        return value

    def summed() -> Line:
        nonlocal at
        minus = sign(at, "-")
        at += sign(at, "+-")
        first = product()
        value = Line(-first.a, -first.b) if minus else first
        while sign(at, "+-"):
            minus, at = ts[at].value == "-", at + 1
            if sign(at, "-"):  # 3x - -5: the second one stands apart from the first and at its number
                if not ts[at].space or at + 1 >= len(ts) or ts[at + 1].space or ts[at + 1].kind != "number":
                    raise NotSure
                minus, at = not minus, at + 1
            by = product()
            value = Line(value.a - by.a, value.b - by.b) if minus else Line(value.a + by.a, value.b + by.b)
        return value

    value = summed()
    if at != len(ts):
        raise NotSure
    return value


def number(f: Fraction, decimals: bool = False) -> str:
    """5, −3, 7/3; and 2.5 where the visitor writes decimals himself and it comes out even."""
    minus, f = "\u2212" if f < 0 else "", abs(f)
    if max(f.numerator, f.denominator) >= 10 ** 12:
        raise NotSure  # no sum of a lesson
    if f.denominator == 1:
        return f"{minus}{f.numerator}"
    if decimals:
        places = next((n for n in range(1, 7) if (f * 10 ** n).denominator == 1), 0)
        if places:
            whole = str((f * 10 ** places).numerator).rjust(places + 1, "0")
            return f"{minus}{whole[:-places]}.{whole[-places:]}"
    return f"{minus}{f.numerator}/{f.denominator}"


def written(ts: list[T], decimals: bool = False) -> str:
    """The visitor's own sum in our spelling: 3*x+5=20 -> 3x + 5 = 20."""
    out, inside = "", False  # inside: after a minus of its own, 3x - -5 is written 3x − (−5)
    for n, t in enumerate(ts):
        before = ts[n - 1] if n else None
        if t.kind == "number":
            out += number(t.value, decimals) + (")" if inside else "")
            inside = False
        elif t.kind == "letter":
            out += str(t.value)
        elif t.value in "()":
            out += str(t.value)
        elif t.value in "/:":
            out += "/"
        elif t.value == "-" and (before is None or before.kind == "sign" and before.value != ")"):
            inside = before is not None and before.value not in "(="
            out += "(\u2212" if inside else "\u2212"
        elif t.value == "+" and (before is None or before.kind == "sign" and before.value != ")"):
            pass
        else:
            out += {"*": " \u00b7 ", "+": " + ", "-": " \u2212 ", "=": " = "}[t.value]
    return out


def line(side: Line, x: str, decimals: bool = False) -> str:
    """3x + 5, −x, 2x/3, 7."""
    if not side.a:
        return number(side.b, decimals)
    top, minus = abs(side.a), "\u2212" if side.a < 0 else ""
    shown = number(top, decimals)
    if "/" in shown:
        first = f"{'' if top.numerator == 1 else top.numerator}{x}/{top.denominator}"
    else:
        first = f"{'' if top == 1 else shown}{x}"
    rest = f" {'+' if side.b > 0 else chr(0x2212)} {number(abs(side.b), decimals)}" if side.b else ""
    return f"{minus}{first}{rest}"


# ---------------------------------------------------------------- what the visitor means
@dataclass
class Equation:
    left: Line
    right: Line
    shown: str
    tokens: list[T]

    @property
    def claim(self) -> Fraction | None:
        """The value in "x = 4", "x = -7/3" or "4 = x". "x = 20 - 5" is still to be worked out."""
        ts = self.tokens
        for x, equals, rest, other in ((ts[0], ts[1], ts[2:], self.right), (ts[-1], ts[-2], ts[:-2], self.left)):
            if x.kind == "letter" and equals.value == "=" and all(t.kind == "number" or t.value in ("-", "/") for t in rest) and sum(t.kind == "number" for t in rest) <= 2 and not any(t.value == "-" for t in rest[1:]):
                return other.b
        return None

    def solve(self) -> Fraction | str:
        a, b = self.left.a - self.right.a, self.right.b - self.left.b
        return b / a if a else "none" if b else "every"


@dataclass
class Look:
    """What was read, in words that no language needs: demo.py makes sentences of it."""
    kind: str  # solved, every, none, claim_yes, claim_no, riddle_yes, riddle_no, same, differ, number_yes, number_no, value, put, meaning
    x: str = "x"
    arabic: str = ""  # the visitor's own Arabic letter for x
    equation: str = ""
    other: str = ""
    claim: str = ""
    value: str = ""
    second: str = ""
    left: str = ""
    right: str = ""
    n: int = 0
    steps: list[tuple[str, str, str]] = field(default_factory=list)  # (what was done, with how much, the equation after it)


def _parts(text: str) -> tuple[list[list[T]], set[str], str]:
    """The pieces of mathematics of a text, each a list of tokens; the words around them; the unknown."""
    tokens = _words(_tokens(text))
    letters = {t.value for t in tokens if t.kind == "letter"}
    if len(letters) > 1:
        raise NotSure  # two unknowns
    words = {str(t.value) for t in tokens if t.kind == "word"}
    is_math = lambda t: t.kind in ("number", "letter", "sign")
    pieces: list[list[T]] = []
    run: list[T] = []
    before_word = ""  # the word right before the run

    def close(after_word: bool, broken: str = "") -> None:
        nonlocal run
        if not run:
            return
        if len(run) == 1 and run[0].kind == "letter":  # "find x", "what is x if ...": only the name of the unknown
            if not (before_word or after_word):
                raise NotSure
        elif run[-1].kind == "sign" and run[-1].value == "=" and len(run) > 1 and broken in ("", "?"):
            pieces.append(run[:-1])  # 2 + 2 = ?
            if any(t.kind == "letter" for t in run) or len(run) < 4:
                raise NotSure
        elif before_word in IS | {"does", "האם", "هل"} and len(run) == 2 and run[0].kind == "letter" and run[1].kind == "number" and run[1].space:
            pieces.append([run[0], T("sign", "="), run[1]])  # is x 5?
        else:
            pieces.append(run)
        run = []

    for n, t in enumerate(tokens):
        if is_math(t):
            if t.kind == "sign" and t.value == ":" and (not run or run[-1].kind == "letter" and len(run) == 1 and before_word):
                close(True)  # "solve for x: 3x + 5 = 20"
                before_word = ""
                continue
            if not run and before_word and t.kind == "sign" and t.value != "(":
                if t.value != "-" or len(before_word) == 1 or n + 1 >= len(tokens) or tokens[n + 1].space:
                    raise NotSure  # "i + 3 = 5", "it - 3 = 5": the word may be a part of the sum; "solve -3x = 12" is clear
            run.append(t)
        elif t.kind == "word" and t.value in IS and run and n + 1 < len(tokens) and is_math(tokens[n + 1]) and not any(r.value == "=" for r in run):
            run.append(T("sign", "=", True))  # x is 5
        else:
            close(t.kind == "word", str(t.value) if t.kind == "end" else "")
            before_word = str(t.value) if t.kind == "word" else ""
    close(False)
    return pieces, words, letters.pop() if letters else ""


def _sympy_agrees(shown: str, found: Fraction | str, x: str) -> bool:
    """The second opinion: module 1's reader makes terms of SymPy from our spelling of an equation, and the same answer has to come out."""
    import sympy
    from trainer.live import sums
    pairs = sums.equations(shown.replace(x, "x") if x else shown)
    if len(pairs) != 1:
        return False
    rest, unknown = sympy.expand(pairs[0][0] - pairs[0][1]), sympy.Symbol("x")
    if isinstance(found, str):
        return bool(rest.is_number) and bool(rest == 0) == (found == "every")
    return rest.coeff(unknown, 1) != 0 and rest.subs(unknown, sympy.Rational(found.numerator, found.denominator)) == 0


def _solve(e: Equation, x: str, decimals: bool) -> list[tuple[str, str, str]]:
    """The way of the lesson: the same on both sides, until x stands alone."""
    n, steps = lambda f: number(f, decimals), []
    left, right = e.left, e.right

    def step(what: str, with_: str, new_left: Line, new_right: Line) -> None:
        nonlocal left, right
        left, right = new_left, new_right
        steps.append((what, with_, f"{line(left, x, decimals)} = {line(right, x, decimals)}"))

    times = lambda side, f: Line(side.a * f, side.b * f)
    fractions = 1 if decimals or left.b.denominator == right.b.denominator == 1 else math.lcm(*(f.denominator for f in (left.a, left.b, right.a, right.b)))
    if fractions > 1:
        step("multiply", str(fractions), times(left, fractions), times(right, fractions))
    elif f"{line(left, x, decimals)} = {line(right, x, decimals)}" != e.shown:
        step("tidy", "", left, right)
    if left.a != right.a and (not left.a or right.a and right.a > left.a):
        step("turn", "", right, left)
    if right.a:
        a = right.a
        step("take" if a > 0 else "add", line(Line(abs(a), Fraction(0)), x, decimals), Line(left.a - a, left.b), Line(Fraction(0), right.b))
    if not left.a:
        return steps  # every number fits, or none
    if left.b:
        b = left.b
        step("take" if b > 0 else "add", n(abs(b)), Line(left.a, Fraction(0)), Line(Fraction(0), right.b - b))
    if left.a.denominator > 1 and not decimals:
        step("multiply", str(left.a.denominator), times(left, left.a.denominator), times(right, left.a.denominator))
    if left.a != 1:
        step("divide", n(left.a), Line(Fraction(1), Fraction(0)), Line(Fraction(0), right.b / left.a))
    return steps


def _checked(found: Look, put: str) -> Look:
    """12 + 7 = 19, or 3x + 5 = 20 with 5 in the place of x: right for SymPy as well."""
    if not _sympy_agrees(f"{found.equation.replace(found.x, f'({put})') if put else found.equation} = {found.value}", "every", ""):
        raise NotSure
    return found


def look(text: str, riddle: str = "3x + 5 = 20") -> Look | None:
    """None: there is no sum in it. NotSure: there may be one, and it is not surely understood."""
    pieces, words, x = _parts(text)
    if not pieces:
        return None
    decimals = any(t.kind == "number" and t.value.denominator > 1 for p in pieces for t in p)
    arabic = next((a for a, latin in ARABIC_X.items() if latin == x and a in text), "")
    n = lambda f: number(f, decimals)
    equations: list[Equation] = []
    alone: list[tuple[Line, list[T]]] = []
    for p in pieces:
        cuts = [i for i, t in enumerate(p) if t.kind == "sign" and t.value == "="]
        if len(cuts) > 1:
            raise NotSure
        if cuts:
            equations.append(Equation(_side(p[:cuts[0]]), _side(p[cuts[0] + 1:]), written(p, decimals), p))
        else:
            alone.append((_side(p), p))
    out = Look("", x=x or "x", arabic=arabic)
    claims = [e.claim for e in equations if e.claim is not None]
    tasks = [e for e in equations if e.claim is None and any(t.kind == "letter" for t in e.tokens)]
    numeric = [e for e in equations if not any(t.kind == "letter" for t in e.tokens)]
    only = lambda ts: ts[-1].kind == "number" and (len(ts) == 1 or len(ts) == 2 and ts[0].value == "-")  # one number, with its own minus or without; 20 - 5 is a sum
    bare = [s.b for s, ts in alone if only(ts)]
    worked = [(s, ts) for s, ts in alone if not only(ts)]

    if numeric:  # 2 + 2 = 5
        if len(pieces) != 1:
            raise NotSure
        e = numeric[0]
        same = e.left == e.right
        if not _sympy_agrees(e.shown, "every" if same else "none", ""):
            raise NotSure
        return replace(out, kind="number_yes" if same else "number_no", equation=e.shown, left=n(e.left.b), right=n(e.right.b))

    said = {*claims, *bare}
    if len(said) > 1 or len(bare) > 1:
        raise NotSure
    claim = next(iter(said), None)
    if worked:
        if len(worked) != 1 or tasks:
            raise NotSure
        side, ts = worked[0]
        if not any(t.kind == "letter" for t in ts):  # 12 + 7
            if claim is not None or sum(t.kind == "number" for t in ts) < 2:  # "+5"
                raise NotSure
            return _checked(replace(out, kind="value", equation=written(ts, decimals), value=n(side.b)), "")
        if claim is not None and claims:  # what is 3x + 5 if x = 5
            return _checked(replace(out, kind="put", claim=f"{out.x} = {n(claim)}", equation=written(ts, decimals), value=n(side.at(claim))), n(claim))
        if claim is None and words & ASKS and len(ts) == 2 and ts[0].kind == "number" and ts[0].value.denominator == 1 and ts[0].value > 1:  # what does 5x mean
            return replace(out, kind="meaning", equation=f"{n(side.a)}{out.x}", n=int(side.a))
        raise NotSure
    if words & MEANS:
        raise NotSure

    on_riddle = not tasks
    if on_riddle:  # "x = 7", "is it 5?": his answer to the riddle of the lesson
        if claim is None or bare and words & ASKS or x not in ("", "x"):
            raise NotSure
        (piece,), _, _ = _parts(riddle)
        cut = next(i for i, t in enumerate(piece) if t.value == "=")
        tasks = [Equation(_side(piece[:cut]), _side(piece[cut + 1:]), written(piece), piece)]
    first = tasks[0]
    answers = [e.solve() for e in tasks]
    if not all(_sympy_agrees(e.shown, a, x or "x") for e, a in zip(tasks, answers)):
        raise NotSure
    shown = lambda a: a if isinstance(a, str) else f"{out.x} = {n(a)}"
    out.equation, out.value = first.shown, shown(answers[0])
    if other := next((k for k, a in enumerate(answers) if a != answers[0]), 0):
        return replace(out, kind="differ", other=tasks[other].shown, second=shown(answers[other]))
    if claim is not None:
        out.claim, left, right = f"{out.x} = {n(claim)}", first.left.at(claim), first.right.at(claim)
        out.left, out.right = n(left), n(right)
        out.kind = f"{'riddle' if on_riddle else 'claim'}_{'yes' if left == right else 'no'}"
        out.steps = _solve(first, out.x, decimals) if out.kind == "claim_no" and not isinstance(answers[0], str) else []
        return out
    if isinstance(answers[0], str):
        return replace(out, kind=answers[0], steps=_solve(first, out.x, decimals))
    if len(tasks) > 1:
        return replace(out, kind="same")
    out.left, out.right = n(first.left.at(answers[0])), n(first.right.at(answers[0]))
    return replace(out, kind="solved", steps=_solve(first, out.x, decimals))
