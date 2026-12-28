"""Small exact calculator for spoken questions. No execution of visitor input."""
from fractions import Fraction
from math import isqrt
import re


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(n):
    if n >= 1000000000:
        return "too large"
    if n < 0:
        return "minus " + number(-n)
    if n < 20:
        return ONES[n]
    for limit, label in [(1000000, "million"), (1000, "thousand"), (100, "hundred"), (10, "")]:
        if n >= limit:
            a, b = divmod(n, limit)
            start = number(a) + " " + label if label else TENS[a]
            return start + (" " + number(b) if b else "")


SMALL = {word: n for n, word in enumerate(ONES)}
SMALL.update({word: n*10 for n, word in enumerate(TENS) if n > 1})
SMALL.update(a=1, an=1)
UNITS = {
    "second": ("time", 1), "minute": ("time", 60), "hour": ("time", 3600),
    "day": ("time", 86400), "week": ("time", 604800),
    "millimeter": ("length", 1), "centimeter": ("length", 10),
    "meter": ("length", 1000), "kilometer": ("length", 1000000),
    "gram": ("mass", 1), "kilogram": ("mass", 1000),
    "milliliter": ("volume", 1), "liter": ("volume", 1000),
}


def amount(s):
    if re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4})?", s):
        return Fraction(s)
    if s in SMALL:
        return Fraction(SMALL[s])
    parts = s.split()
    if len(parts) == 2 and parts[0] in TENS[2:] and parts[1] in ONES[1:10]:
        return Fraction(SMALL[parts[0]] + SMALL[parts[1]])
    return None


def speak(n):
    if abs(n) >= 10**9:
        return None
    if n < 0:
        result = speak(-n)
        return "minus " + result if result else None
    whole, rem = divmod(n.numerator, n.denominator)
    if not rem:
        return number(whole)
    digits = []
    for _ in range(6):
        digit, rem = divmod(rem*10, n.denominator)
        digits.append(ONES[digit])
        if not rem:
            return number(whole) + " point " + " ".join(digits)
    if n.denominator < 10**9 and n.numerator < 10**9:
        return number(n.numerator) + " over " + number(n.denominator)
    return None


def convert(s):
    m = re.fullmatch(r"how many ([a-z]+) (?:are (?:there )?)?in (.+?) ([a-z]+)", s)
    if m:
        target, value, source = m.groups()
    else:
        m = re.fullmatch(r"(?:convert )?(.+?) ([a-z]+) (?:in|to|into) ([a-z]+)", s)
        if not m:
            return None
        value, source, target = m.groups()
    x = amount(value)
    source, target = (unit.removesuffix("s").replace("tre", "ter") for unit in (source, target))
    if x is None or source not in UNITS or target not in UNITS:
        return None
    base, scale = UNITS[source]
    if base != UNITS[target][0]:
        return "Those units measure different things."
    y = x * scale / UNITS[target][1]
    words = speak(y)
    return (words.capitalize() + " " + target + ("." if y == 1 else "s.")) if words else "unsure_live"


def calculate(question):
    s = question.lower().strip().rstrip(" ?!.").replace("×", "*").replace("÷", "/").replace("−", "-")
    s = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", " ".join(s.split()))
    s = re.sub(r"^(?:please )?(?:what is |what's |how much is |compute |calculate |solve )?", "", s)
    units = convert(s)
    if units:
        return units
    result = None
    if m := re.fullmatch(r"(.+?) *(plus|minus|times|multiplied by|divided by|[+*/-]|(?<=\d)x(?=\d)|\bx\b|percent of|% of) *(.+)", s):
        a, op, b = m.groups()
        x, y = amount(a.strip()), amount(b.strip())
        if x is None or y is None:
            return None
        if op in ("divided by", "/"):
            if not y:
                return "Division by zero is undefined."
            result = x/y
        elif op in ("percent of", "% of"):
            result = x*y/100
        elif op in ("times", "multiplied by", "*", "x"):
            result = x*y
        else:
            result = x+y if op in ("+", "plus") else x-y
    elif m := re.fullmatch(r"(?:the )?(half of|square root of|square of|double) (.+)", s):
        x = amount(m[2])
        if x is None:
            return None
        if m[1] == "square root of":
            n = isqrt(int(x))
            if n*n != x:
                return None
            result = Fraction(n)
        else:
            result = {"half of": x/2, "square of": x*x, "double": 2*x}[m[1]]
    elif s.endswith(" squared"):
        x = amount(s[:-8])
        if x is not None:
            result = x*x
    if result is None:
        return None
    words = speak(result)
    return "The answer is " + words + "." if words and len(words.split()) <= 40 else "unsure_live"
