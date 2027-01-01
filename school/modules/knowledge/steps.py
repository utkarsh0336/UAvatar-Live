"""A sum explained once more: in smaller steps, with other numbers, and then as a short question to the student.

    task = task_in("First we take 5 from both sides: 3x equals 15.")   the sum that was talked about: 3x + 5 = 20
    smaller(task, "en")      every step said by itself
    another(task, "en", ..)  the same kind of sum with other numbers, and its way
    question(task, "en", ..) a third one for the student: {"question", "choices", "right"}

Only two kinds: an equation such as 3x + 5 = 20 with whole numbers, and one sign between two whole numbers. Every number in a sentence comes out of whole-number
arithmetic here; a wrong choice is one that students often take (the number added instead of taken away, the division forgotten), never a trick.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

import sympy

from . import sums

MOST = 9999  # a larger number is no sum to be worked out step by step aloud

WORDS = {
    "en": {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
           "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
           "seventy": 70, "eighty": 80, "ninety": 90},
    "he": {"אפס": 0, "אחת": 1, "אחד": 1, "שתיים": 2, "שניים": 2, "שלוש": 3, "שלושה": 3, "ארבע": 4, "ארבעה": 4, "חמש": 5, "חמישה": 5, "שש": 6, "שישה": 6, "שבע": 7, "שבעה": 7,
           "שמונה": 8, "תשע": 9, "תשעה": 9, "עשר": 10, "עשרה": 10, "עשרים": 20, "שלושים": 30, "ארבעים": 40, "חמישים": 50},
    "ar": {"صفر": 0, "واحد": 1, "اثنان": 2, "اثنين": 2, "ثلاثة": 3, "أربعة": 4, "خمسة": 5, "ستة": 6, "سبعة": 7, "ثمانية": 8, "تسعة": 9, "عشرة": 10, "عشرون": 20, "عشرين": 20,
           "ثلاثون": 30, "ثلاثين": 30, "أربعون": 40, "أربعين": 40, "خمسون": 50, "خمسين": 50},
}
SIGNS = ((r"\b(?:is equal to|equals|equal)\b|שווה(?: ל-?)?|يساوي", "="), (r"\bplus\b|ועוד|פלוס|زائد", "+"), (r"\bminus\b|פחות|מינוס|ناقص", "-"),
         (r"\b(?:multiplied by|times)\b|כפול|(?<=\d)\s+في\s+(?=\d)", "*"), (r"\bdivided by\b|חלקי|(?<=\d)\s+على\s+(?=\d)", "/"))
# what sums.how says of the first step: with it an equation is whole again, although only its second line was named
FIRST = {lang: [(1 if key == "take" else -1, re.compile(re.escape(words[key]).replace(re.escape("{n}"), r"(\d+)"))) for key in ("take", "add")] for lang, words in sums.STEPS.items()}

SAY = {
    "en": {"means": "{a}{x} means {a} times {x}.", "take": "First we take {q} from both sides.", "add": "First we add {q} to both sides.",
           "minus_so": "{p} minus {q} is {r}, so {left} equals {r}.", "plus_so": "{p} plus {q} is {r}, so {left} equals {r}.",
           "divide": "Then we divide {p} by {q}.", "only": "We divide {p} by {q}.", "that_is": "That is {r}, so {x} equals {r}.", "proof": "We check it: {task}.",
           "start": "We start at {a}.", "on": "We count {b} on: {list}.", "back": "We count {b} back: {list}.", "split": "{n} is {p} and {q}.",
           "groups": "{a} times {b} means {a} groups of {b}.", "fits": "How many times does {b} fit into {a}?", "is": "{task} is {r}.", "so": "So {task} is {r}.",
           "other": "Here is another one: {task}.", "now_x": "Now you. {task}. What is {x}?", "now": "Now you. How much is {task}?",
           "+": "plus", "-": "minus", "*": "times", "/": "divided by", "=": "equals"},
    "he": {"means": "{a}{x} זה {a} כפול {x}.", "take": "קודם נחסר {q} משני האגפים.", "add": "קודם נוסיף {q} לשני האגפים.",
           "minus_so": "{p} פחות {q} זה {r}, אז {left} שווה {r}.", "plus_so": "{p} ועוד {q} זה {r}, אז {left} שווה {r}.",
           "divide": "אחר כך נחלק את {p} ב-{q}.", "only": "נחלק את {p} ב-{q}.", "that_is": "זה {r}, אז {x} שווה {r}.", "proof": "נבדוק: {task}.",
           "start": "מתחילים ב-{a}.", "on": "סופרים עוד {b}: {list}.", "back": "סופרים {b} אחורה: {list}.", "split": "{n} זה {p} ועוד {q}.",
           "groups": "{a} כפול {b} זה {a} קבוצות של {b}.", "fits": "כמה פעמים {b} נכנס ב-{a}?", "is": "{task} זה {r}.", "so": "אז {task} זה {r}.",
           "other": "הנה תרגיל אחר: {task}.", "now_x": "עכשיו תורכם. {task}. כמה זה {x}?", "now": "עכשיו תורכם. כמה זה {task}?",
           "+": "ועוד", "-": "פחות", "*": "כפול", "/": "חלקי", "=": "שווה"},
    "ar": {"means": "{a}{x} يعني {a} في {x}.", "take": "أولًا نطرح {q} من الطرفين.", "add": "أولًا نضيف {q} إلى الطرفين.",
           "minus_so": "{p} ناقص {q} يساوي {r}، إذن {left} يساوي {r}.", "plus_so": "{p} زائد {q} يساوي {r}، إذن {left} يساوي {r}.",
           "divide": "ثم نقسم {p} على {q}.", "only": "نقسم {p} على {q}.", "that_is": "الناتج {r}، إذن {x} يساوي {r}.", "proof": "نتأكد: {task}.",
           "start": "نبدأ من {a}.", "on": "نعدّ {b} إلى الأمام: {list}.", "back": "نعدّ {b} إلى الوراء: {list}.", "split": "{n} هو {p} و{q}.",
           "groups": "{a} في {b} يعني {a} مجموعات من {b}.", "fits": "كم مرة يدخل {b} في {a}؟", "is": "{task} يساوي {r}.", "so": "إذن {task} يساوي {r}.",
           "other": "إليكم مثالًا آخر: {task}.", "now_x": "الآن دوركم. {task}. كم يساوي {x}؟", "now": "الآن دوركم. كم يساوي {task}؟",
           "+": "زائد", "-": "ناقص", "*": "في", "/": "على", "=": "يساوي"},
}


@dataclass(frozen=True)
class Task:
    """sign "=": a·x + b = c. Else a, sign, b, and c is what it gives."""

    sign: str
    a: int
    b: int
    c: int
    x: str = "x"

    @property
    def value(self) -> int:
        return (self.c - self.b) // self.a if self.sign == "=" else self.c

    def _left(self, signs: dict | None = None) -> str:
        head = f"{self.a if self.a != 1 else ''}{self.x}"
        return head if not self.b else f"{head} {(signs or {}).get('+' if self.b > 0 else '-', '+' if self.b > 0 else '−')} {abs(self.b)}"

    def said(self, language: str) -> str:
        """In the words of the language: "3x plus 5 equals 20", "12 plus 7"."""
        say = SAY.get(language, SAY["en"])
        return f"{self._left(say)} {say['=']} {self.c}" if self.sign == "=" else f"{self.a} {say[self.sign]} {self.b}"

    def written(self) -> str:
        """For the board: "3x + 5 = 20", "12 + 7"."""
        return f"{self._left()} = {self.c}" if self.sign == "=" else f"{self.a} {'−' if self.sign == '-' else '×' if self.sign == '*' else '÷' if self.sign == '/' else self.sign} {self.b}"


def _sum(a: int, sign: str, b: int) -> Task | None:
    if max(a, b) > MOST or min(a, b) < 0:
        return None
    if sign == "/":
        return Task("/", a, b, a // b) if b and a % b == 0 else None
    c = a + b if sign == "+" else a - b if sign == "-" else a * b
    return Task(sign, a, b, c) if 0 <= c <= MOST else None


def _equation(left: str, right: str) -> Task | None:
    """a·x + b = c with a whole, positive answer: the way to it is one or two steps."""
    one, two = sums._expr(left), sums._expr(right)
    if one is None or two is None or len((one - two).free_symbols) != 1:
        return None
    if two.free_symbols:
        one, two = two, one  # 20 = 3x + 5
    if two.free_symbols or not one.free_symbols or not two.is_Integer:
        return None
    x = next(iter(one.free_symbols))
    one = sympy.expand(one)
    a, b = one.coeff(x, 1), one.coeff(x, 0)
    if sympy.expand(one - a * x - b) != 0 or not (a.is_Integer and b.is_Integer) or a <= 0 or (two - b) % a != 0 or (two - b) / a <= 0 or max(a, abs(b), two) > MOST or a == 1 and b == 0:
        return None
    return Task("=", int(a), int(b), int(two), str(x))


@cache
def _numbers() -> re.Pattern:
    every = sorted({w for words in WORDS.values() for w in words}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(" + "|".join(every) + r")(?!\w)")


def digits(text: str) -> str:
    """Numbers and signs that were said as words, as they are written: "three x plus five equals twenty" -> "3 x + 5 = 20"."""
    value = {w: n for words in WORDS.values() for w, n in words.items()}
    text = _numbers().sub(lambda m: str(value[m[1]]), text.lower())
    text = re.sub(r"\b([2-9]0)[\s-]([1-9])\b(?!\s*[a-z]\b)", lambda m: str(int(m[1]) + int(m[2])), text)  # twenty-one
    for words, sign in SIGNS:
        text = re.sub(words, f" {sign} ", text)
    return re.sub(r"\s+", " ", text)


def task_in(*texts: str) -> Task | None:
    """The sum these texts talk about, the first text first. An equation before one of its own later lines: 3x + 5 = 20 before 3x = 15."""
    for text in texts:
        text = (text or "")[:600]
        plain = sums._plain(re.sub(r"\.(?=\s|$)", ";", digits(text)))  # a full stop ends a sum
        found = [t for left, right in sums._sides(plain) if (t := _equation(left, right))]
        for t in found:
            if t.b:
                return t
        if found:
            for patterns in FIRST.values():
                for sign, pattern in patterns:
                    if m := pattern.search(text.lower()):  # "First we take 5 from both sides: 3x equals 15."
                        n = sign * int(m[1])
                        return Task("=", found[0].a, n, found[0].c + n, found[0].x)
            return found[0]
        if m := re.search(r"(?<![\d.*+/=-])\s*\b(\d{1,4})\s*([-+*/])\s*(\d{1,4})\b(?!\s*[-+*/.]\s*[\da-z]|\s*[a-z]\b)", plain):
            if t := _sum(int(m[1]), m[2], int(m[3])):
                return t
    return None


def _split(n: int) -> tuple[int, int]:
    """345 -> 300 and 45."""
    place = 10 ** (len(str(n)) - 1)
    return n // place * place, n % place


def _plain_steps(t: Task, language: str) -> list[str]:
    say = SAY.get(language, SAY["en"])
    end = say["so"].format(task=t.said(language), r=t.c)
    is_ = lambda a, sign, b, r: say["is"].format(task=f"{a} {say[sign]} {b}", r=r)  # noqa: E731
    if t.sign in "+-":
        back = t.sign == "-"
        top, rest = _split(t.b)
        if rest and top:
            if t.b < 10:
                top, rest = t.b, 0
            else:
                half = t.a - top if back else t.a + top
                return [say["split"].format(n=t.b, p=top, q=rest), is_(t.a, t.sign, top, half), is_(half, t.sign, rest, t.c), end]
        size = 10 ** (len(str(t.b)) - 1)
        count = [t.a + (-size if back else size) * i for i in range(1, t.b // size + 1)]
        return [say["start"].format(a=t.a), say["back" if back else "on"].format(b=t.b, list=", ".join(map(str, count))), end] if count else [end]
    if t.sign == "/":
        return [say["fits"].format(a=t.a, b=t.b), is_(t.b, "*", t.c, t.a), end]
    first = say["groups"].format(a=t.a, b=t.b)
    if 2 <= t.a <= 5:
        return [first, is_(f" {say['+']} ".join([str(t.b)] * (t.a - 1)), "+", t.b, t.c), end]
    top, rest = (5, t.a - 5) if 5 < t.a < 10 else _split(t.a)
    if not rest or not top:
        return [first, end]
    return [say["split"].format(n=t.a, p=top, q=rest), is_(top, "*", t.b, top * t.b), is_(rest, "*", t.b, rest * t.b), is_(top * t.b, "+", rest * t.b, t.c)]


def smaller(t: Task, language: str = "en") -> list[str]:
    """Every step by itself, at most five short sentences."""
    say = SAY.get(language, SAY["en"])
    if t.sign != "=":
        return _plain_steps(t, language)
    out, now, head = [], t.c, f"{t.a if t.a != 1 else ''}{t.x}"
    if t.a != 1:
        out.append(say["means"].format(a=t.a, x=t.x))
    if t.b:
        now = t.c - t.b
        out += [say["take" if t.b > 0 else "add"].format(q=abs(t.b)), say["minus_so" if t.b > 0 else "plus_so"].format(p=t.c, q=abs(t.b), r=now, left=head)]
    if t.a != 1:
        out += [say["divide" if t.b else "only"].format(p=now, q=t.a), say["that_is"].format(r=t.value, x=t.x)]
    else:
        out.append(say["proof"].format(task=f"{t.value} {say['+' if t.b > 0 else '-']} {abs(t.b)} {say['=']} {t.c}"))
    return out


def _seed(text: str) -> int:
    return sum(ord(ch) * (i % 7 + 1) for i, ch in enumerate(text))


def like(t: Task, seed: str, *without: Task | None) -> Task:
    """The same kind of sum with other numbers. Which ones follows from `seed` (what was said last), so that the next one is another one again, and never by chance."""
    n, seen = _seed(seed), {w for w in (t, *without) if w}
    if t.sign == "=":
        ways = [Task("=", a, b * (1 if t.b > 0 else -1), a * v + b * (1 if t.b > 0 else -1), t.x) for a in ((1,) if t.a == 1 else (2, 3, 4, 5)) for v in range(2, 10)
                for b in ((0,) if not t.b else range(1, 10)) if t.b >= 0 or a * v > b]
    elif t.sign == "*":
        ways = [Task("*", a, b, a * b) for a in range(3, 13) for b in range(3, 10)]
    elif t.sign == "/":
        ways = [Task("/", b * q, b, q) for b in range(2, 10) for q in range(3, 11)]
    else:
        one, few = t.a < 10 and t.b < 10, t.b < 10  # as large as those of the student: one digit, or a small number added to a larger one
        pairs = [(a, b) for a in (range(5, 10) if one else range(11, 60) if few else range(21, 80)) for b in (range(3, 10) if few else range(11, 40)) if b % 10]
        ways = [s for a, b in pairs if (s := _sum(a, t.sign, b)) and s.c > 0]
    ways = [w for w in ways if w not in seen and w.a != w.b and w.value != t.value]
    return ways[n % len(ways)]


def another(t: Task, language: str = "en", seed: str = "", *without: Task | None) -> tuple[Task, list[str]]:
    """A new example with other numbers, and its way: the task itself, then at most three sentences."""
    say, other = SAY.get(language, SAY["en"]), like(t, seed, *without)
    way = sums.how(f"solve {other.written().replace('−', '-')}", language) if other.sign == "=" else _plain_steps(other, language)
    return other, [say["other"].format(task=other.said(language)), *way]


def question(t: Task, language: str = "en", seed: str = "", *without: Task | None) -> tuple[Task, dict]:
    """A short check: a third sum of this kind, with three numbers to choose from. `right` is one of the choices, as it stands there."""
    say, mine = SAY.get(language, SAY["en"]), like(t, seed + "?", *without)
    v = mine.value
    if mine.sign == "=":
        ask = say["now_x"].format(task=mine.said(language), x=mine.x)
        wrong = [(mine.c + mine.b) // mine.a if (mine.c + mine.b) % mine.a == 0 else 0, mine.c - mine.b, v + 1, v - 1, v + 2]  # added instead of taken away; not divided
    else:
        ask = say["now"].format(task=mine.said(language))
        wrong = {"+": [v + 10, v - 1, v + 1], "-": [v + 10, v + 1, v - 1, v + 2], "*": [mine.a + mine.b, v + mine.b, v - mine.b], "/": [v + 1, v - 1, v + 2]}[mine.sign]
    wrong = list(dict.fromkeys(w for w in wrong if w > 0 and w != v))[:2]
    choices = [str(w) for w in wrong]
    choices.insert(_seed(ask) % 3, str(v))
    return mine, {"question": ask, "choices": choices, "right": str(v)}
