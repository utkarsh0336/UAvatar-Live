"""Finds the sums in an answer, spoken or written, and lets SymPy check them.

The text comes from a language model, so nothing of it is ever run: a small reader of its own knows numbers, the letters of unknowns, + − × ÷ ^ and
brackets, and builds the terms for SymPy from them. What it does not understand is not a sum, and is not judged.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

import sympy

ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
WORDS = {"plus": "+", "minus": "-", "times": "*", "over": "/", "equals": "=", "equal": "=", "gives": "=", "makes": "=", "means": "=", "is": "=", "squared": "^2",
         "−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", ":": "/", "**": "^"}
LETTERS = set("xyzn")
ENDS = set("and so too then because now again exactly here there but or as since after".split())
PART = "~"
DEGREES, PERCENT = {"°", "degree", "degrees"}, {"%", "percent"}
ROUNDED = re.compile(r"\d+\.\d+\s*(?:\.\.\.|…)")  # 1.333…: written short, so it is no exact number
EXAMPLE = re.compile(r"\b(take|example|let)\b", re.I)
SUPPOSED = re.compile(r"\b(if|suppose|imagine|say|when|would|try|not)\b", re.I)


def tokens(text: str) -> list[str | None]:
    """Numbers, letters of unknowns and signs. None: something else, which ends a sum. "": a word after which a sum may well end, such as “then”. PART: what comes next is only
    a part of something (“a quarter of 20 is 5”, “three and four makes seven”) and is not judged alone."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower().replace("divided by", "÷").replace("multiplied by", "×"))
    text = re.sub(rf"\b({'|'.join(TENS)})-(?=[a-z])", r"\1 ", text)  # twenty-five
    text = re.sub(r",?\s*\bwhich (is|equals|gives|makes)\b", " equals ", text)
    out: list[str | None] = []
    for t in re.findall(r"\d+(?:\.\d+)?|[a-z']+|\*\*|\S", text.replace("-", " - ")):
        t = WORDS.get(t, t)
        if t in ONES or t in TENS:
            n = ONES.get(t, TENS.get(t))
            if t in ONES and n < 10 and out and out[-1] in {str(v) for v in TENS.values()}:
                out[-1] = str(int(out[-1]) + n)  # twenty-five
            else:
                out.append(str(n))
        elif t == "^2":
            out += ["^", "2"]
        elif t in DEGREES and out and _ends(out[-1]):
            continue  # 43° is the number 43, as in every sum of angles
        elif t in PERCENT and out and _ends(out[-1]):
            out += ["/", "100"]
        elif t == "of":
            out.append("*" if len(out) > 2 and out[-2] == "/" and _ends(out[-1]) else PART)  # 1/4 of 20, 50% of 20
        elif t == "and":
            out.append(PART if out and _ends(out[-1]) else "")
        elif re.fullmatch(r"\d+(\.\d+)?", t) or t in LETTERS or t in "+-*/=^()":
            out.append(t)
        else:
            out.append("" if t in ENDS or not t[0].isalnum() else None)
    return out


def _ends(t: str | None) -> bool:
    """A number or an unknown, with which a term may end."""
    return bool(t) and (t[0].isdigit() or t in LETTERS)


def equations(text: str) -> list[tuple[sympy.Expr, sympy.Expr]]:
    """Every “this = that” of a text, also in a chain."""
    found, text = [], ROUNDED.sub(" ? ", text)
    for part in re.split(r"[;!?\n]|\.(?!\d)|,(?!\d{3}\b| which)", text):
        run: list[str] = []
        before: str | None = ""
        for t in [*tokens(part), ""]:
            if t and t != PART:
                run.append(t)
                continue
            if "=" in run:
                sides = " ".join(run).split("=")
                terms = [_term(side.split()) for side in sides]
                if t is None:
                    terms[-1] = None  # “three x means three parts”: a number of things, not a whole term
                if before is None and run[0] in "+-*/" or before == PART:
                    terms[0] = None  # “a number plus ten”, “a quarter of 20”
                found += [(a, b) for a, b in zip(terms, terms[1:]) if a is not None and b is not None]
            run, before = [], "" if t == PART and "=" in run else t  # “x is five and three x is fifteen”: two sums
    return found


def _term(ts: list[str]) -> sympy.Expr | None:
    """One side, read by the usual order of the signs. None: it is not a whole term."""
    if not ts or len(ts) > 60:
        return None
    at = 0

    def atom():
        nonlocal at
        t, at = ts[at], at + 1
        if t == "(":
            inside = summed()
            if ts[at] != ")":
                raise ValueError
            at += 1
            return inside
        if t in LETTERS:
            return sympy.Symbol(t)
        if t[0].isdigit():
            return sympy.Rational(t)
        raise ValueError

    def power():
        nonlocal at
        base = atom()
        if at < len(ts) and ts[at] == "^":
            at += 1
            top = atom()
            if not (top.is_Integer and 0 <= top <= 12):
                raise ValueError
            return base ** top
        return base

    def product():
        nonlocal at
        value = power()
        while at < len(ts) and (ts[at] in "*/" or ts[at] in LETTERS or ts[at] == "("):
            if ts[at] in "*/":
                sign, at = ts[at], at + 1
                by = power()
                if sign == "/" and by == 0:
                    raise ValueError
                value = value / by if sign == "/" else value * by
            else:
                value *= power()  # 3x, 3(x + 1)
        return value

    def summed():
        nonlocal at
        sign = 1
        if ts[at] in "+-":
            sign, at = (-1 if ts[at] == "-" else 1), at + 1
        value = sign * product()
        while at < len(ts) and ts[at] in "+-":
            sign, at = (-1 if ts[at] == "-" else 1), at + 1
            value += sign * product()
        return value

    try:
        value = summed()
        return value if at == len(ts) else None
    except (ValueError, IndexError):
        return None


def _solved(some: Iterable[tuple[sympy.Expr, sympy.Expr]]) -> list[dict]:
    open_ones = [sympy.Eq(a, b) for a, b in some if sympy.simplify(a - b) != 0]
    if not open_ones or any(e == sympy.false for e in open_ones):
        return []
    return sympy.solve(open_ones, dict=True)


def wrong(sentences: Iterable[str], lesson: Iterable[str] = ()) -> list[str]:
    """The sentences with a sum that is not right. `lesson`: what stands in the lesson; an unknown has its value from there, or from an example in the answer itself."""
    known = _solved(e for text in lesson for e in equations(text))
    value = known[0] if len(known) == 1 else {}
    mine = [(s, a, b) for s in sentences for a, b in equations(s)]
    out, open_ones = [], []
    for s, a, b in mine:
        if not (a - b).free_symbols:
            if sympy.simplify(a - b) != 0:
                out.append(s)
        elif not SUPPOSED.search(s) and sympy.simplify(a - b) != 0 and sympy.simplify((a - b).subs(value)) != 0:
            open_ones.append((s, a, b))
    # Not those of the lesson: then an example of its own. It says so or has two equations, one of them is more than “x = 4”, and together they have a solution.
    own = len(open_ones) > 1 or any(EXAMPLE.search(s) for s, _, _ in open_ones)
    if open_ones and not (own and any(len((a - b).args) and not (a.is_Symbol and b.is_number) for _, a, b in open_ones) and _solved((a, b) for _, a, b in open_ones)):
        out += [s for s, _, _ in open_ones]
    return list(dict.fromkeys(out))
