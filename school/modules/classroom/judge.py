"""Is the answer of a student to the AI teacher's question right? Worked out from the lesson itself, never by a language model and never guessed.

`expected(steps, i)` reads what the question in step i is about: a sum in it, the unknown of the equations on the board, and what he says and writes right after it.
`judge(expected, text)` says True (right), False (certainly not), or None: nobody here can say it for certain, and then he only thanks and goes on.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction

from trainer.live import sums

# "Do you have a question?" is no question with an answer.
NO_ANSWER = re.compile(r"\b(questions?|ready|clear|okay)\b.*\?|שאלה|שאלות|מוכנים|ברור|سؤال|أسئلة|جاهز|واضح", re.I)
UNKNOWN = re.compile(r"\b[xyzn]\b|\bnumber\b|מספר|נעלם|عدد|العدد|الرقم|المجهول", re.I)
HOW = re.compile(r"\b(how|why)\b(?! (many|much)\b)|איך|כיצד|למה|מדוע|كيف|لماذا", re.I)  # asks for a way, not for a number
AFTER = 3  # so many steps after the question tell the answer
DOES = {"÷": r"÷|/|:|\bdivid\w*|\bshar\w*|\bsplit\w*|חלק\w*|לחלק|מחלק\w*|قسم\w*|نقسم|اقسم|قسمة", "−": r"−|-|\bminus\b|\bsubtract\w*|\btak\w* away\b|\bremov\w*|פחות|לחסר|נחסר|מחסרים|ناقص|نطرح|اطرح|طرح",
        "+": r"\+|\bplus\b|\badd\w*|ועוד|להוסיף|נוסיף|לחבר|زائد|نضيف|أضف|نجمع", "×": r"×|·|\*|\btimes\b|\bmultipl\w*|כפול|להכפיל|נכפיל|ضرب|نضرب|اضرب"}
SMALL = set("the a an is it its to of in on by we you i so and or for that this be are do does how what which one just from with into at as they them he she my your our yes no think".split()) | {
    "את", "זה", "של", "על", "אני", "אנחנו", "הוא", "היא", "כן", "לא", "עם", "في", "من", "على", "هو", "هي", "نحن", "أنا", "نعم", "لا", "مع", "إلى"}
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class Expected:
    value: Fraction | None = None
    how: bool = False
    choices: list[str] = field(default_factory=list)
    words: frozenset[str] = frozenset()
    numbers: frozenset[str] = frozenset()
    does: frozenset[str] = frozenset()


def _line(step: dict) -> str:
    return "".join(p.get("write", "") for p in step.get("parts") or []).strip()


def _plain(text: str) -> str:
    """Signs as the reader of sums knows them, and "3x" as it stands."""
    return text.replace("−", "-").replace("·", "*").replace("×", "*").replace("÷", "/")


def _numbers(text: str) -> list[str]:
    """Every number, also one that was said as a word, in the order of the text."""
    return [t for t in sums.tokens(_plain(text)) if t and NUMBER.fullmatch(t)]


def _does(text: str) -> frozenset[str]:
    return frozenset(sign for sign, words in DOES.items() if re.search(words, text, re.I))


def _words(text: str) -> set[str]:
    """What is said, without small words; "parts" and "part" are the same, "sharing" and "share" nearly."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{2,}", text.lower()) if w not in SMALL and w not in sums.ONES and w not in sums.TENS}


def _sum_in(text: str) -> Fraction | None:
    """The value of a sum in the question itself: "What is fifteen divided by three?"."""
    run: list[str] = []
    best: Fraction | None = None
    for t in [*sums.tokens(_plain(text)), None]:
        if t and t != "=":
            run.append(t)
            continue
        if sum(x in "+-*/^" for x in run) and not any(x in sums.LETTERS for x in run):
            try:
                value = sums._term(run)
                best = Fraction(str(value)) if value is not None else best
            except (ValueError, TypeError, ZeroDivisionError):
                pass
        run = []
    return best


def _unknown(lines: list[str]) -> Fraction | None:
    """The one value of the unknown in what stands on the board so far. Of a text that is no equation nothing is taken."""
    for line in reversed(lines):
        try:
            solved = sums._solved(sums.equations(_plain(line)))
        except Exception:  # noqa: BLE001 - a line that SymPy cannot solve tells nothing
            continue
        if len(solved) == 1 and len(solved[0]) == 1:
            try:
                return Fraction(str(next(iter(solved[0].values()))))
            except (ValueError, ZeroDivisionError):
                continue
    return None


def shown(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def expected(steps: list[dict], i: int) -> Expected | None:
    """None: this step asks nothing that a student could answer."""
    step = steps[i]
    if step["event"] != "ask.class" or NO_ANSWER.search(step["say"]):
        return None
    before = [line for s in steps[:i] if (line := _line(s))]
    after: list[dict] = []
    for s in steps[i + 1:]:
        if s["event"] == "ask.class" or len(after) == AFTER:
            break
        after.append(s)
    told = " ".join(f"{s['say']} {_line(s)}" for s in after)
    value = _sum_in(step["say"])
    if value is None and UNKNOWN.search(step["say"]):
        value = _unknown([*before, *(_line(s) for s in after)])
    choices: list[str] = []
    how = bool(HOW.search(step["say"]))
    if value is not None and not how:
        near = [n for n in dict.fromkeys(reversed(_numbers(" ".join(before[-2:])))) if n != shown(value)]
        if value.denominator == 1:
            near += [str(int(value) + d) for d in (1, -1, 2) if int(value) + d >= 0 or value < 0]
        choices = sorted({shown(value), *list(dict.fromkeys(near))[:2]}, key=lambda n: float(Fraction(n.replace(",", "."))))
    return Expected(value, how, choices if len(choices) == 3 else [], frozenset(_words(told) - _words(step["say"])), frozenset(_numbers(told)), _does(told))


def judge(want: Expected, text: str) -> bool | None:
    if want.value is not None and not want.how and (worked := _sum_in(text)) is not None:
        return worked == want.value  # "fifteen divided by three" for five
    numbers, does = _numbers(text), _does(re.sub(r"(?<!\w)[-−](?=\d)", "", text))  # "-5" is a number and no order to take something away
    if numbers and not does and want.value is not None:
        try:
            last = Fraction(numbers[-1].replace(",", "."))
            return (-last if re.search(rf"(?<!\w)[-−]\s*{re.escape(numbers[-1])}\s*\W*$", text) else last) == want.value
        except ValueError:
            return None
    if want.value is not None and not want.how:
        return None  # he asked for a number, and there is none
    if does and want.does:
        if does & want.does:
            return True if set(numbers) <= want.numbers else None
        return False
    said = _words(text)
    if said and said <= want.words and set(numbers) <= want.numbers:
        return True
    return None
