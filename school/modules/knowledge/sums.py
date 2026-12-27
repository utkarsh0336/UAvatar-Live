"""Sums with SymPy: a sentence with a wrong sum is never said, and a sum that a student asks is worked out, not guessed.

Only digits, one letter as the unknown, + - * / ( ) and = are read; nothing of the question is ever run as code."""

from __future__ import annotations

import re

import sympy

SIGNS = {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-"}
SIDE, MOST_DIGITS, MOST_SENTENCE = 40, 6, 2000  # signs read on each side of "=", digits of one number, signs of one sentence
SUM_SIGNS = set("0123456789.+-*/() abcdefghijklmnopqrstuvwxyz")
ASK = re.compile(r"^\s*(?:how\s+(?:do|can|would|should)\s+(?:i|we|you)\s+|(?:can|could|will)\s+you\s+(?:please\s+)?)?(?:what\s+is\s+[a-z]\s+(?:if|when|in)\b|what\s+is|what's|how\s+much\s+is|work\s+out|calculate|solve(?:\s+for\s+[a-z])?|כמה\s+זה|פתרו?|كم\s+يساوي|احسب|حل)\s*:?\s*(.+?)\s*[?؟.]?\s*$", re.I)
SPOKEN = ((" times ", " × "), (" multiplied by ", " × "), (" divided by ", " ÷ "), (" plus ", " + "), (" minus ", " - "))
SAID = {"en": "{left} equals {right}.", "he": "{left} שווה {right}.", "ar": "{left} يساوي {right}."}


def _plain(text: str) -> str:
    for a, b in SIGNS.items():
        text = text.replace(a, b)
    return re.sub(r"(\d)\s*([a-z])\b", r"\1*\2", text)  # 3x -> 3*x


def _expr(text: str) -> sympy.Expr | None:
    text = _plain(text).strip()
    if not text or len(text) > 60 or not re.fullmatch(r"[\d.a-z+\-*/() ]+", text) or re.search(r"[a-z]{2}", text) or "**" in text:
        return None
    try:
        e = sympy.sympify(text, rational=True, evaluate=True)
        return None if e.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo) else e
    except (sympy.SympifyError, SyntaxError, TypeError, ZeroDivisionError):
        return None


def _sides(sentence: str):
    """Each "=" with the signs right before and after it, read by hand: no pattern that can run long, at most SIDE signs on each side."""
    for at, sign in enumerate(sentence):
        if sign != "=":
            continue
        left = at
        while left > 0 and at - left < SIDE and sentence[left - 1] in SUM_SIGNS:
            left -= 1
        right = at + 1
        while right < len(sentence) and right - at <= SIDE and sentence[right] in SUM_SIGNS:
            right += 1
        before, after = sentence[left:at], sentence[at + 1:right]
        before = re.split(r"[a-z]{2,}", before)[-1]  # only what follows the last word
        after = re.split(r"[a-z]{2,}", after)[0]  # only what comes before the next word
        # two numbers with only a space between them belong to two sums: "1 + 1 = 3 1 + 1 = 2"
        if (cut := re.search(r"\d\s+(?=[\d(])", after)) is not None:
            after = after[: cut.start() + 1]
        if (cuts := list(re.finditer(r"[\d)]\s+(?=\d)", before))):
            before = before[cuts[-1].end():]
        yield before.strip(), after.strip(" ").rstrip(".").strip()


def wrong(sentence: str) -> bool:
    """True if the sentence holds a sum of numbers only that is not right, such as "3 + 4 = 8". Never slow: a long sentence is read only in
    its first MOST_SENTENCE signs, a number of more than MOST_DIGITS digits is no sum for a lesson."""
    for n, (left, right) in enumerate(_sides(_plain(sentence[:MOST_SENTENCE].lower()))):
        if n >= 20:
            break  # a sentence with more sums than that is no sentence to be spoken
        both = left + right
        if not re.search(r"\d", left) or not re.search(r"\d", right) or re.search(r"[a-z]", both) or any(len(d) > MOST_DIGITS for d in re.findall(r"\d+", both)):
            continue  # only numbers are worked out here; a letter is an unknown
        a, b = _expr(left), _expr(right)
        if a is None or b is None or a.free_symbols or b.free_symbols or not re.search(r"[-+*/]", left + right):
            continue
        if sympy.simplify(a - b) != 0:
            return True
    return False


STEPS = {  # how an equation such as 2x + 3 = 11 is solved, said in one or two sentences
    "en": {"take": "take {n} from both sides", "add": "add {n} to both sides", "divide": "divide both sides by {n}", "one": "We {do}: {is}.", "first": "First we {do}: {is}.", "then": "Then we {do}: {is}."},
    "he": {"take": "נחסר {n} משני האגפים", "add": "נוסיף {n} לשני האגפים", "divide": "נחלק את שני האגפים ב-{n}", "one": "{do}: {is}.", "first": "קודם {do}: {is}.", "then": "אחר כך {do}: {is}."},
    "ar": {"take": "نطرح {n} من الطرفين", "add": "نضيف {n} إلى الطرفين", "divide": "نقسم الطرفين على {n}", "one": "{do}: {is}.", "first": "أولًا {do}: {is}.", "then": "ثم {do}: {is}."},
}


def how(question: str, language: str = "en") -> list[str]:
    """The way to the answer of a plain equation with one unknown and whole numbers: "First we take 3 from both sides: 2x equals 8." Empty: another kind."""
    m = ASK.match(question.lower()) if len(question) <= 200 else None
    if not m or m.group(1).count("=") != 1:
        return []
    left, right = (_expr(p) for p in _plain(m.group(1)).split("="))
    if left is None or right is None or not right.is_Integer or len(left.free_symbols) != 1:
        return []
    x = next(iter(left.free_symbols))
    left = sympy.expand(left)
    a, b = left.coeff(x, 1), left.coeff(x, 0)
    if sympy.expand(left - a * x - b) != 0 or not (a.is_Integer and b.is_Integer) or a <= 0 or (right - b) % a != 0:
        return []
    words, equals = STEPS.get(language, STEPS["en"]), SAID.get(language, SAID["en"]).rstrip(".")
    steps = []
    if b != 0:
        steps.append((words["take" if b > 0 else "add"].format(n=abs(b)), equals.format(left=f"{a if a != 1 else ''}{x}", right=right - b)))
    if a != 1:
        steps.append((words["divide"].format(n=a), equals.format(left=x, right=(right - b) / a)))
    shape = ["one"] if len(steps) == 1 else ["first", "then"]
    return [words[s].format(do=do, **{"is": now}) for s, (do, now) in zip(shape, steps)]


def work_out(question: str, language: str = "en") -> tuple[str, str] | None:
    """A sum that the student asks: "What is 12 + 7?" or "Solve 3x + 5 = 20". The sentence to say and the line for the board, or None."""
    if len(question) > 200:
        return None  # a sum to work out is short; a long text is never read by the pattern
    m = ASK.match(question.lower())
    if not m:
        return None
    asked = m.group(1)
    for word, sign in SPOKEN:
        asked = asked.replace(word, sign)
    task = _plain(asked)
    say = SAID.get(language, SAID["en"])
    if task.count("=") == 1:
        left, right = (_expr(p) for p in task.split("="))
        if left is None or right is None:
            return None
        unknown = (left - right).free_symbols
        if len(unknown) != 1:
            return None
        x = next(iter(unknown))
        found = sympy.solve(sympy.Eq(left, right), x)
        if len(found) != 1:
            return None
        value = sympy.nsimplify(found[0])
        return say.format(left=str(x), right=str(value)), f"{x} = {value}"
    e = _expr(task)
    if e is None or e.free_symbols or not re.search(r"[-+*/]", task):
        return None
    value = sympy.nsimplify(e)
    shown = re.sub(r"\s+", " ", asked.strip())
    return say.format(left=shown, right=str(value)), f"{shown} = {value}"
