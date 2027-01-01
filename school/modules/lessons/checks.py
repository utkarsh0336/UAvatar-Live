"""Every check that a lesson has to pass before a teacher may approve it.

The first four are the trainer's own, imported from trainer/ and never changed here: the form `Lesson` of its contract, its rules for every step
(trainer/lists.py does the same for the sample lesson), its timeline with what every timeline has to keep, and the plan of the whole body
(trainer/tests/test_live.py, `check` and `check_rules`). Then what a lesson of a school needs: the board can write every sign, every sum on
the board and in the spoken sentences is right (SymPy, as in trainer/live/sums.py), a check for the class after each step, and every fact
stands on its page of the book. Last: every sentence that the teacher says now stands in the chapter, or a maths teacher said yes to it, or it is
one of the program's own sentences without mathematics (a greeting, a question to the class) or its reading of the board; else a maths teacher
must look first, and the lesson cannot be approved.

    [{"name": "sums", "ok": True, "say": ""}]    ok None: it could not be checked on this PC (the book is not here)
"""
from __future__ import annotations

import re
import unittest
from functools import cache

import sympy
from pydantic import ValidationError

from school.settings import REPO
from trainer.contract import Lesson, sentence
from trainer.lists import load
from trainer.live import rules, sums, timeline

from . import book, shown

MOST_WORDS = 24  # a sentence of the teacher, as for an answer in trainer/live/knowledge.py
NAMES = ("form", "rules", "timeline", "movements", "board", "sums", "check after each step", "short sentences", "facts", "words")
# The program's own sentences without mathematics, and the beginnings of its sentences whose rest is the book's own text.
OWN = re.compile(r"^(Hello, class\. I'm [A-Z][\w' -]{0,30}, your AI teacher\.|Do you have a question\?|Well done today\. See you in the next lesson\.|"
                 r"Say it in your own words to your neighbour\.|Who can say it in one sentence\?|Write down the word that is new for you\.|Check it: put the value back into the equation\.|Look at the board\.)$")
FROM_BOOK = ("Today we learn: ", "Goal: ", "Try this in your notebook: ", "From the book: ")


@cache
def signs() -> frozenset[str]:
    """What the board can write: the shapes of frontend/src/teacher/board/signs.ts (module 1), read as they are."""
    text = (REPO / "frontend/src/teacher/board/signs.ts").read_text("utf-8")
    shapes = text.split("export const SIGNS", 1)[1].split("};", 1)[0]
    found = {m[0] or m[1] for m in re.findall(r'^\s+(?:"([^"]+)"|([A-Za-z]))\s*:', shapes, re.M)}
    same = re.search(r"export const SAME[^=]*=\s*\{([^}]*)\}", text)[1]
    raised = re.search(r"export const RAISED[^=]*=\s*\{([^}]*)\}", text)[1]
    return frozenset(found | set(re.findall(r'"(.)":', same)) | set(re.findall(r'"(.)":', raised)) | {" "})


def run(body: dict, facts: list | None = None, links: dict | None = None, pages: dict[int, str] | None = None, seen: set[str] | None = None) -> list[dict]:
    """All checks, in the order of NAMES. `facts`: [[page, quote], ...] of the plan; `links`: which step says which fact; `pages`: the text of the
    chapter page by page (module 4); None: the practice book of book.py, by its PDF pages. `seen`: the sentences a maths teacher said yes to."""
    out: list[dict] = []

    def put(name: str, problems: list[str], unknown: str = "") -> None:
        out.append({"name": name, "ok": None if unknown else not problems, "say": unknown or "; ".join(problems[:3])})

    try:
        lesson = Lesson.model_validate(body)
    except ValidationError as e:
        put("form", [f"The lesson does not have the form of the trainer: {sentence(e)}"])
        return out + [{"name": n, "ok": False, "say": "Not checked: the form is wrong."} for n in NAMES[1:]]
    put("form", [])

    known = {r["event"] for r in load("choice_rules")["rules"]}
    expressions = {e["id"] for e in load("expressions")["expressions"]}
    put("rules", [f"{s.id}: there is no rule for “{s.event}”." for s in lesson.steps if s.event not in known]
        + [f"{s.id}: there is no expression “{s.expression}”." for s in lesson.steps if s.expression and s.expression not in expressions])

    test = unittest.TestCase()
    for name, check in (("timeline", lambda: _timeline(test, lesson)), ("movements", lambda: _movements(test, lesson))):
        try:
            check()
            put(name, [])
        except AssertionError as e:
            put(name, [str(e).split("\n")[-1][:200]])
        except Exception as e:  # noqa: BLE001 - a lesson that the trainer cannot plan at all
            put(name, [f"The trainer cannot plan this lesson: {e}"[:200]])

    put("board", _board(lesson))
    put("sums", _sums(lesson))
    put("check after each step", _asked(lesson))
    put("short sentences", [f"{s.id}: {len(s.say.split())} words, at most {MOST_WORDS}." for s in lesson.steps if len(s.say.split()) > MOST_WORDS])
    out.append(_facts(lesson, facts or [], links or {}, pages))
    out.append(_words(lesson, pages, seen or set()))
    return out


def said(lesson: Lesson | dict) -> list[tuple[str, str, str]]:
    """Every sentence the teacher says: (step, sentence, what he writes with it or "")."""
    steps = lesson.steps if isinstance(lesson, Lesson) else [Lesson.model_validate(lesson).steps][0]
    out = []
    for s in steps:
        if s.parts:
            out += [(s.id, p.say.strip(), p.write) for p in s.parts if p.say.strip()]
        elif s.say.strip():
            out += [(s.id, s.say.strip(), "")]
    return out


def reading(write: str) -> str:
    """How the program reads a line of the board aloud: "x + 7 = 15" is "x plus seven equals fifteen"."""
    words: list[str] = []
    for token in re.findall(r"\d+(?:\.\d+)?|[A-Za-z]|[−\-+×·÷=/()%]", write):
        if token[0].isdigit():
            words.append(_number(token))
        elif token.isalpha():
            words.append(token)
        else:
            words.append({"+": "plus", "−": "minus", "-": "minus", "×": "times", "·": "times", "÷": "divided by", "=": "equals", "/": "over", "%": "percent"}.get(token, ""))
    text = " ".join(w for w in words if w)
    return (text[:1].upper() + text[1:] + ".") if text else ""


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _number(token: str) -> str:
    if "." in token:
        whole, part = token.split(".")
        return f"{_number(whole)} point {' '.join(ONES[int(d)] for d in part)}"
    n = int(token)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{ONES[n // 100]} hundred" + (f" and {_number(str(n % 100))}" if n % 100 else "")
    if n < 1_000_000:
        return f"{_number(str(n // 1000))} thousand" + (f" {_number(str(n % 1000))}" if n % 1000 else "")
    return token


def _words(lesson: Lesson, pages: dict[int, str] | None, seen: set[str]) -> dict:
    """Every sentence stands in the chapter, or a maths teacher said yes to it, or it is the program's own (see OWN, FROM_BOOK, reading)."""
    text = _plain(" ".join((pages if pages is not None else {n: t for n, t in enumerate(book.pages(), 1)}).values()))
    seen = {_plain(x) for x in seen}
    for s in lesson.steps:  # "Look at this triangle." is the program's own
        if s.event == "board.show" and '"kind"' in s.target:
            try:
                seen.add(_plain(shown.spoken(shown.read(s.target), lesson.language)))
            except ValueError:
                pass
    new = []
    for step, sentence, write in said(lesson):
        plain = _plain(sentence)
        rest = next((plain[len(b):] for b in FROM_BOOK if plain.startswith(b)), None)
        if plain in seen or OWN.match(plain) or (write and plain == _plain(reading(write))) or (text and (plain in text or (rest and rest.rstrip(".") in text))):
            continue
        new.append(f"{step}: “{sentence[:60]}”")
    if not new:
        return {"name": "words", "ok": True, "say": ""}
    return {"name": "words", "ok": False, "say": f"{len(new)} sentences are not in the book: a teacher of the subject must look. " + "; ".join(new[:3])}


def passed(checks: list[dict]) -> bool:
    """Approval needs every check; one that could not be made on this PC (None) does not stop it, the page says so."""
    return all(c["ok"] is not False for c in checks) and len(checks) == len(NAMES)


def _timeline(test: unittest.TestCase, lesson: Lesson) -> None:
    from trainer.tests.test_live import check  # the trainer's own test of every timeline
    check(test, lesson, timeline.plan(lesson))


def _movements(test: unittest.TestCase, lesson: Lesson) -> None:
    from trainer.tests.test_live import check_rules
    check_rules(test, lesson, rules.full(lesson))


def pages(lesson: Lesson) -> list[list]:
    """The board, page by page: [(step, written line)]. A line that begins with a sign (“= 3x + 12”, “+ (x² − 5x)”) goes on with the line above it."""
    out: list[list] = [[]]
    for s in lesson.steps:
        if s.event == "board.new_page":
            out.append([])
        elif s.event == "board.write":
            text = "".join(p.write for p in s.parts)
            if re.match(r"=|[-+−×÷·]\s", text.strip()) and out[-1]:
                text = f"{out[-1][-1][1]} {text.strip()}"
            out[-1].append((s, text))
    return out


NARROW, WIDE, SMALL = set(".,:;()1il|!'"), set("mwMW"), set("²³°")


def width(text: str) -> float:
    """About how wide a line is on the board, in pixels of the stage: the shapes of signs.ts are about 52 wide, with a gap of 13, at letter_height/100."""
    size = stage()["text_area"]["letter_height"] / 100
    return sum(40 * size if c == " " else (13 + (22 if c in NARROW else 75 if c in WIDE else 30 if c in SMALL else 52)) * 1.08 * size for c in text)


@cache
def stage() -> dict:
    poses = load("poses")
    return poses.get("stage", poses)


def _board(lesson: Lesson) -> list[str]:
    can, problems, page = signs(), [], {}
    drawn = False  # a picture or a drawing stands on this page
    for s in lesson.steps:
        if s.event == "board.new_page":
            page, drawn = {}, False
        elif s.event == "board.show":
            try:
                shown.read(s.target)
            except ValueError as e:
                problems.append(f"{s.id}: {e}")
            if page or drawn:
                problems.append(f"{s.id}: a picture or a drawing needs a page of the board of its own.")
            drawn = True
        elif s.event == "board.write":
            text = "".join(p.write for p in s.parts)
            if strange := sorted({c for c in text if c not in can}):
                problems.append(f"{s.id}: the board cannot write “{''.join(strange)}”.")
            if s.line is None or s.height != timeline.height_of(s.line):
                problems.append(f"{s.id}: line {s.line} is written in height {s.height}, it has to be {timeline.height_of(s.line or 1)}.")
            if not s.parts or any(not p.write.strip() for p in s.parts):
                problems.append(f"{s.id}: a part writes nothing.")
            if drawn:
                problems.append(f"{s.id}: he would write over the picture or the drawing on this page.")
            room = stage()["text_area"]["right"] - stage()["text_area"]["left"]
            if width(text) > room:
                problems.append(f"{s.id}: “{text.strip()}” is too long for one line of the board. Write the rest in the next line, beginning with “=”.")
            page[s.line] = text
        elif s.event in ("board.point", "board.circle", "board.underline"):
            if s.line not in page:
                problems.append(f"{s.id}: line {s.line} is empty on this page.")
            elif s.event != "board.underline" and s.target not in page[s.line]:
                problems.append(f"{s.id}: “{s.target}” does not stand in line {s.line}.")
    return problems


# --- sums ---
NUMBER = re.compile(r"\d+(?:\.\d+)?(?:\.\.\.)?")


def _read(text: str) -> list[list[tuple[sympy.Expr, float] | None]]:
    """The chains “a = b = c” of a line of the board, read without running anything: numbers, letters as unknowns, + − × ÷ · : / ^ ² ³ % °, brackets.
    A word of two letters or more ends a chain; such a part is text, not a sum. 1.333... is a repeating decimal, cut short: right within its last place."""
    text = (text.replace("−", "-").replace("–", "-").replace("×", "*").replace("·", "*").replace("÷", "/").replace(":", "/")
            .replace("²", "^2").replace("³", "^3").replace("%", "/100").replace("°", ""))
    chains: list[list] = []
    for piece in re.split(r",\s|;|\b[A-Za-z]{2,}\b", text):
        if "=" in piece:
            chains.append([_term(side) for side in piece.split("=")])
    return chains


def _term(text: str) -> tuple[sympy.Expr, float] | None:
    tokens = re.findall(r"\d+(?:\.\d+)?(?:\.\.\.)?|[A-Za-z]|[-+*/^()]", text)
    if not tokens or "".join(tokens) != re.sub(r"\s", "", text):
        return None
    at, near = 0, [0.0]

    def atom():
        nonlocal at
        t, at = tokens[at], at + 1
        if t == "(":
            inside = summed()
            if tokens[at] != ")":
                raise ValueError
            at += 1
            return inside
        if t == "-":
            return -power()
        if t[0].isdigit():
            if t.endswith("..."):
                t = t[:-3]
                near[0] = max(near[0], 10.0 ** -len(t.split(".")[1]) if "." in t else 1.0)
            return sympy.Rational(t)
        if t.isalpha():
            return sympy.Symbol(t)
        raise ValueError

    def power():
        nonlocal at
        base = atom()
        if at < len(tokens) and tokens[at] == "^":
            at += 1
            top = atom()
            if not (top.is_Integer and 0 <= top <= 12):
                raise ValueError
            return base**top
        return base

    def product():
        nonlocal at
        value = power()
        while at < len(tokens) and (tokens[at] in "*/" or tokens[at].isalpha() or tokens[at] == "("):
            if tokens[at] in "*/":
                sign, at = tokens[at], at + 1
                by = power()
                if sign == "/" and by == 0:
                    raise ValueError
                value = value / by if sign == "/" else value * by
            else:
                value *= power()  # 3x, 3(x + 4)
        return value

    def summed():
        nonlocal at
        if tokens[at] in "+-":
            sign, at = tokens[at], at + 1
            value = -product() if sign == "-" else product()
        else:
            value = product()
        while at < len(tokens) and tokens[at] in "+-":
            sign, at = tokens[at], at + 1
            value = value + product() if sign == "+" else value - product()
        return value

    try:
        value = summed()
        return (value, near[0]) if at == len(tokens) else None
    except (ValueError, IndexError, TypeError, ZeroDivisionError):
        return None


def _sums(lesson: Lesson) -> list[str]:
    problems = []
    for page in pages(lesson):
        open_ones: list[tuple[str, sympy.Expr]] = []
        for step, text in page:
            for chain in _read(text):
                for one, two in zip(chain, chain[1:]):
                    if one is None or two is None:
                        continue
                    (a, near_a), (b, near_b) = one, two
                    if not (a - b).free_symbols:
                        near = max(near_a, near_b)
                        if (abs(float(a - b)) >= near) if near else sympy.simplify(a - b) != 0:
                            problems.append(f"{step.id}: “{text.strip()}” is not right.")
                    elif sympy.simplify(a - b) != 0:
                        open_ones.append((step.id, a - b))
        if open_ones and not sympy.solve([e for _, e in open_ones], dict=True):
            problems.append(f"{open_ones[-1][0]}: the equations on this page do not fit together.")
    # The spoken sentences, as the trainer checks an answer: what stands on the board gives the unknowns their values, page by page (on the
    # next page x may be another number).
    groups: list[list] = [[]]
    for s in lesson.steps:
        if s.event == "board.new_page":
            groups.append([])
        groups[-1].append(s)
    for n, group in enumerate(groups):  # a question at the end of a page may announce what the next page works out
        after = next((g for g in groups[n + 1:] if any(s.parts for s in g)), [])  # a page with only a picture stands between them
        board = [p.write for s in group + after for p in s.parts if "=" in p.write and not re.search(r"[A-Za-z]{2,}|\.\.\.", p.write)]
        said = [s.say for s in group if s.say and not s.parts] + [p.say for s in group for p in s.parts]
        problems += [f"Spoken: “{x}” is not right." for x in sums.wrong(said, [t.replace("²", "^2").replace("³", "^3") for t in board])]
    return list(dict.fromkeys(problems))


def _asked(lesson: Lesson) -> list[str]:
    """A check after each step: every page of the board on which something is taught has a question to the class, or it shows the answer to the
    question that ended the page before."""
    problems, part, wrote, asked, answer, drew = [], 1, False, False, False, False
    for s in [*lesson.steps, None]:
        if s is None or s.event == "board.new_page":
            if drew and not wrote and not asked:  # a picture between two pages: the page after it may still be the answer to the question before it
                part, drew = part + 1, False
                continue
            if wrote and not asked and not answer:
                problems.append(f"Page {part} of the board has no question to the class.")
            answer, part, wrote, asked, drew = last == "ask.class" if s is not None else False, part + 1, False, False, False
            continue
        wrote |= s.event == "board.write"
        asked |= s.event == "ask.class"
        drew |= s.event == "board.show"
        last = s.event
    if not any(s.event == "ask.class" for s in lesson.steps):
        problems.append("The class is never asked.")
    return problems


def _facts(lesson: Lesson, facts: list, links: dict, pages: dict[int, str] | None = None) -> dict:
    """Each fact stands on its page of the book, word for word; each step that names a fact exists."""
    if not facts:
        return {"name": "facts", "ok": None, "say": "This lesson names no page of a book. Read every sentence yourself."}
    ids = {s.id for s in lesson.steps}
    problems = [f"{step}: there is no such step." for step in links if step not in ids]
    problems += [f"{step}: fact {n + 1} does not exist." for step, n in links.items() if not 0 <= n < len(facts)]
    if pages is None:
        text = book.pages()
        pages, shown = {n: t for n, t in enumerate(text, 1)}, book.printed
        if not text:
            return {"name": "facts", "ok": None if not problems else False, "say": "; ".join(problems) or "The book is not on this PC: python -m school.modules.lessons.book"}
    elif not pages:
        return {"name": "facts", "ok": None if not problems else False, "say": "; ".join(problems) or "The book is no longer in a set of this avatar: the facts were not read again."}
    else:
        shown = int
    for n, (page, quote) in enumerate(facts, 1):
        if page not in pages or _plain(quote) not in _plain(pages[page]):
            problems.append(f"Fact {n} does not stand on page {shown(page)}: “{quote[:60]}”.")
    return {"name": "facts", "ok": not problems, "say": "; ".join(problems[:3])}


def _plain(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').split())
