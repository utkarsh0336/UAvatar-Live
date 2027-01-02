"""How a text is spoken: signs, numbers, dates, times, units and names become words (trainer/data/spoken.json). “3x² = 48” → “three x squared equals forty-eight”.

The voice gets only words, so it cannot stumble over a sign, and the ear can compare word by word what came back.
"""
from __future__ import annotations

import os
import re
from datetime import date

from ..lists import load
from .aloud import SIGNS, aloud
from .speakable import speakable

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
PLACES = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
MONTHS = "January February March April May June July August September October November December".split()
LARGE = ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred"))
MONTH = "|".join(MONTHS)
HEBREW, ARABIC = re.compile("[\u0590-\u05ff]"), re.compile("[\u0600-\u06ff]")


def number(n: int) -> str:
    """Up to 999 billion."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    size, name = next(row for row in LARGE if n >= row[0])
    return f"{number(n // size)} {name}" + (f" {number(n % size)}" if n % size else "")


def place(n: int) -> str:
    """1 → first, 22 → twenty-second."""
    head, sep, last = re.fullmatch(r"(.*?)([ -]?)([a-z]+)", number(n)).groups()
    return head + sep + (PLACES.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))


def year(n: int) -> str:
    """1948 → nineteen forty-eight, 2005 → two thousand five, 2026 → twenty twenty-six."""
    if n < 1100 or 2000 <= n < 2010 or n % 1000 == 0 or n > 2099:
        return number(n)
    return f"{number(n // 100)} " + ("hundred" if n % 100 == 0 else f"oh {ONES[n % 100]}" if n % 100 < 10 else number(n % 100))


def part(above: int, below: int) -> str:
    """3/4 → three quarters, 1/2 → one half, 7/30 → seven over thirty."""
    if below not in (*range(2, 13), 20, 100) or not above:
        return f"{number(above)} over {number(below)}"
    name = {2: "half", 4: "quarter"}.get(below) or place(below)
    return f"{number(above)} " + (name if above == 1 else "halves" if below == 2 else name + "s")


def clock(hour: int, minute: int) -> str:
    return number(hour) + (" o'clock" if not minute else f" oh {ONES[minute]}" if minute < 10 else f" {number(minute)}")


def _digits(text: str) -> str:
    whole, _, rest = text.replace(",", "").partition(".")
    said = number(int(whole)) if len(whole) < 13 and (len(whole) == 1 or whole[0] != "0") else " ".join(ONES[int(c)] for c in whole)
    return said + (" point " + " ".join(ONES[int(c)] for c in rest) if rest else "")


def _date(day: int, month: int, y: int | None, as_it_was: str) -> str:
    try:
        date(y or 2000, month, day)
    except ValueError:
        return as_it_was
    return f" {MONTHS[month - 1]} {place(day)}" + (f", {year(y)}" if y else "") + " "


def written_out(text: str, years: bool = True) -> str:
    """`years`: 1948 alone is a year, not one thousand nine hundred forty-eight. Beside a sign or a unit it is always a number."""
    lists = load("spoken")
    for short, long in lists["short_forms"].items():
        text = re.sub(rf"(?<!\w){re.escape(short)}", long, text)
    text = text.replace("’", "'").replace("–", "-")
    amount = r"\d+(?:,\d{3})*(?:\.\d+)?"

    # dates and times
    text = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda m: _date(int(m[3]), int(m[2]), int(m[1]), m[0]), text)
    text = re.sub(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({MONTH})\b(?:,? (\d{{4}})\b)?", lambda m: _date(int(m[1]), MONTHS.index(m[2]) + 1, int(m[3]) if m[3] else None, m[0]), text)
    text = re.sub(rf"\b({MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)(?:,? (\d{{4}})\b)?", lambda m: _date(int(m[2]), MONTHS.index(m[1]) + 1, int(m[3]) if m[3] else None, m[0]), text)
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lambda m: clock(int(m[1]), int(m[2])), text)

    # money and units, before the single signs
    for sign, (one, many) in lists["money"].items():
        text = re.sub(rf"{re.escape(sign)}\s?({amount})", lambda m: f"{_digits(m[1])} {one if m[1] == '1' else many}", text)
    units = lists["units"]
    unit = "|".join(sorted(map(re.escape, units), key=len, reverse=True))
    square = {"²": "square ", "³": "cubic ", "": ""}

    sums = r"[+−=×÷·*/<>≤≥≈≠±%°√]"
    in_a_sum = bool(re.search(r"[+−=×÷·]", text))

    def measured(m: re.Match) -> str:
        if in_a_sum and len(m[2]) == 1 and m[0][-1] == m[2] and m[0][-2].isdigit():
            return m[0]  # 3m + 5 = 20: a letter that stands for a number
        below = f" per {units[m[4]][0]}" if m[4] else ""
        return f"{_digits(m[1])} {square[m[3] or '']}{units[m[2]][m[1] != '1']}{below}"
    text = re.sub(rf"(?<![\d.,])({amount})(?:\s|(?<=\d))?({unit})([²³]?)(?:/({unit}))?(?![\w²³])", measured, text)

    # powers, fractions, places
    text = re.sub(r"\^\s?2\b", "²", text)
    text = re.sub(r"\^\s?3\b", "³", text)
    text = re.sub(r"\s?\^\s?(\d+|[a-z]\b)", r" to the power of \1", text)
    text = re.sub(r"(?<![\d./])(\d+)/(\d+)(?![\d/])", lambda m: part(int(m[1]), int(m[2])), text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: place(int(m[1])), text)

    # a hyphen between numbers or letters of a sum is a minus: 5 - 3, x - 1, -4
    text = re.sub(r"(?<![\d-])(\d+)-(\d+)(?![\d-])", lambda m: m[0] if in_a_sum or int(m[1]) >= int(m[2]) else f"{m[1]} to {m[2]}", text)  # pages 10-12
    text = re.sub(r"(?<=[\dx-z)²³])\s?-\s?(?=[\d(])|(?:(?<=\b[a-z])|(?<=[\d)²³])) - (?=[a-z]\b|[\d(])|(?:(?<=^)|(?<=[\s(=]))-(?=\d)", " minus ", text)
    text = re.sub(r"(?<=[\d)])\s?\(", " times (", text)
    text = re.sub(r"(?<=[\w)])\s?/\s?(?=[\w(])", " over ", text)
    if years:
        text = re.sub(rf"(?<![\d.,])(1[1-9]\d\d|20\d\d)(?![\d.,]?\d)(?!\s?{sums})", lambda m: m[0] if re.search(rf"({sums}|minus|to the power of)\s?$", text[:m.start()]) else f"{year(int(m[0]))}", text)
    text = re.sub(rf"{amount}", lambda m: f" {_digits(m[0])} ", text)
    for sign, word in lists["signs"].items():
        text = text.replace(sign, word)
    text = re.sub(r"\s+([,.;:?!)])", r"\1", re.sub(r"\s+", " ", text)).strip()
    return re.sub(r"\(\s", "(", text)


def by_letters(text: str) -> str:
    """The language of a sentence by its letters: Hebrew, Arabic, else English."""
    return "he" if HEBREW.search(text) else "ar" if ARABIC.search(text) else "en"


def tongue(text: str) -> str:
    """As `by_letters`. In a talk in four languages (TRAINER_INTERACTION with "languages") also Hinglish and Spanish, which have the letters of English (frame.tongue_of)."""
    if (code := by_letters(text)) != "en" or not os.environ.get("TRAINER_INTERACTION"):
        return code
    from .frame import tongue_of
    from .interaction import parts
    return tongue_of(text) if "languages" in parts() else code


def in_words(text: str, of: str) -> str:
    """A line with nothing but figures and signs inside a Hebrew or an Arabic lesson (“3x + 5 = 20”): in the words of that language, because nothing in it tells the voice which one it
    is. Everything else stays as it is."""
    return aloud(text, of) if of in SIGNS and tongue(text) == "en" and not re.search("[A-Za-z]{2}", text) else text


def spoken(text: str, of: str = "") -> str:
    """For the voice: everything in words, and the names as they sound. Hebrew and Arabic: aloud.py. `of`: the language, if the letters do not show it (“3x + 5”)."""
    if (of := of or tongue(text)) in ("hi", "es"):
        return speakable(text, of)  # Hindi in its own letters: in Latin ones every voice reads it as English. In Spanish only the figures become words
    if of != "en":
        return aloud(text, of)
    text = written_out(text)
    for name, sounds in load("spoken")["names"].items():
        text = re.sub(rf"\b{re.escape(name)}\b", sounds, text)
    return text
