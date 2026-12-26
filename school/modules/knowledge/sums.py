"""Sums with SymPy: a sentence with a wrong sum is never said, and a sum that a student asks is worked out, not guessed.

Only digits, one letter as the unknown, + - * / ( ) and = are read; nothing of the question is ever run as code."""

from __future__ import annotations

import re

import sympy

SIGNS = {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-"}
SUM = re.compile(r"(?<![\w.])((?:\d{1,6}(?:\.\d{1,4})?|[a-z](?![a-z])|[-+*/() ])+?)=((?:\d{1,6}(?:\.\d{1,4})?|[a-z](?![a-z])|[-+*/() ])+)(?!\w)")
ASK = re.compile(r"^\s*(?:what\s+is|what's|how\s+much\s+is|work\s+out|calculate|solve(?:\s+for\s+[a-z])?|כמה\s+זה|פתרו?|كم\s+يساوي|احسب|حل)\s*:?\s*(.+?)\s*[?؟.]?\s*$", re.I)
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


def wrong(sentence: str) -> bool:
    """True if the sentence holds a sum of numbers only that is not right, such as "3 + 4 = 8"."""
    for left, right in SUM.findall(_plain(sentence.lower())):
        a, b = _expr(left), _expr(right)
        if a is None or b is None or a.free_symbols or b.free_symbols or not re.search(r"[-+*/]", left + right):
            continue
        if sympy.simplify(a - b) != 0:
            return True
    return False


def work_out(question: str, language: str = "en") -> tuple[str, str] | None:
    """A sum that the student asks: "What is 12 + 7?" or "Solve 3x + 5 = 20". The sentence to say and the line for the board, or None."""
    m = ASK.match(question.lower())
    if not m:
        return None
    task = _plain(m.group(1))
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
    shown = re.sub(r"\s+", " ", m.group(1).strip())
    return say.format(left=shown, right=str(value)), f"{shown} = {value}"
