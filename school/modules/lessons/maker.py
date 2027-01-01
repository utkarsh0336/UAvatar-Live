"""From a chapter to a lesson for the board (task 4.4).

Two parts:
- `build(plan)` turns a short plan into the form `Lesson` of trainer/contract/openapi.json: ids, lines and heights on the board, and the seconds
  of every sentence and every group of strokes, after the numbers that the trainer itself uses (sample_lesson.json, "stroke_seconds").
- A maker writes that plan from the passages of a chapter. It stands behind one small interface, so that a language model can take its place
  later (PDF 4.1) without changing anything else. Today there is one: `Outline`, a practice maker without a model. It only takes sentences of
  the chapter as they stand, so it never says what the book does not say; the teacher reads, changes and approves every lesson.

A plan is a dictionary: {"id", "title", "language", "goals": [...], "facts": [[pdf page, "quote"], ...], "steps": [...]}. A step is a list:
    ["start", say]  ["end", say]  ["say", say]  ["say.equal", say] (any speak.*)  ["write", [[say, write], ...]]  ["point", target, say]
    ["underline", say]  ["circle", target, say]  ["ask", say]  ["page"]  ["show", drawing, say] (shown.py: it has a page of the board of its own)
and may end with a dictionary: {"fact": n} (the n-th fact, from 0), {"wait": 5}, {"color": "yellow"}, {"expression": "big_smile"}.
"""
from __future__ import annotations

import re
from typing import Protocol

from trainer.live.timeline import height_of

from school.languages import direction

from . import shown

PER_WORD, BREATH = 0.3, 0.3  # seconds: as Eitan speaks in the sample lesson
HAND = 1.25  # the hand may write a little faster than the numbers below (the timeline of the trainer allows 1.6): room for a late arrival at the board
LINES = 5  # lines on one page of the board
SHOWN = 3.0  # seconds: so long at least a picture stands there before he goes on
NOT_SURE = "I am not sure about that. I will pass your question on to your teacher."
SPEAK = {"say": "speak", "say.together": "speak.together", "say.apart": "speak.apart", "say.bigger": "speak.bigger", "say.smaller": "speak.smaller",
         "say.equal": "speak.equal", "say.steps": "speak.steps"}


def words(text: str) -> int:
    return len(text.split())


def speech(text: str) -> float:
    return round(max(0.5, PER_WORD * words(text)), 2)


def strokes(text: str) -> float:
    """sample_lesson.json, stroke_seconds: digit or letter 0.55, sign 0.4, space 0.25."""
    return round(sum(0.25 if c == " " else 0.55 if c.isalnum() or c in "²³" else 0.4 for c in text), 2)


def build(plan: dict) -> tuple[dict, dict[str, int]]:
    """The lesson in the form `Lesson`, and which of its steps says which fact {"s04": 0}. Raises ValueError with one sentence if the plan cannot be read."""
    steps: list[dict] = []
    links: dict[str, int] = {}
    line = 0
    lines: list[str] = []  # what stands on the page now, line by line
    showing = False  # a picture or a drawing stands on this page: nobody writes over it

    def add(step: dict) -> dict:
        step = {"id": f"s{len(steps) + 1:02}", **step}
        steps.append(step)
        if isinstance(extra.get("fact"), int):
            links[step["id"]] = extra["fact"]
        return step

    for n, raw in enumerate(plan["steps"], 1):
        if not raw or not isinstance(raw, list):
            raise ValueError(f"Step {n} is empty.")
        extra = raw[-1] if isinstance(raw[-1], dict) else {}
        kind, rest = raw[0], [r for r in raw[1:] if not isinstance(r, dict)]
        more = {k: extra[k] for k in ("expression",) if extra.get(k)}
        if kind in ("start", "end"):
            add({"event": f"lesson.{kind}", "say": rest[0], "audio": "", "seconds": round(speech(rest[0]) + BREATH, 2), **more})
        elif kind in SPEAK:
            add({"event": SPEAK[kind], "say": rest[0], "audio": "", "seconds": round(speech(rest[0]) + BREATH, 2), **more})
        elif kind == "ask":
            add({"event": "ask.class", "say": rest[0], "audio": "", "seconds": round(speech(rest[0]) + BREATH, 2), "wait": float(extra.get("wait", 4)), **more})
        elif kind == "page":
            steps.append({"id": f"s{len(steps) + 1:02}", "event": "board.new_page", "seconds": 1.5})
            line, lines, showing = 0, [], False
        elif kind == "show":
            what = shown.read(rest[0])
            say = (rest[1] if len(rest) > 1 else "").strip() or shown.spoken(what, plan.get("language", "en"))
            if lines or showing:
                steps.append({"id": f"s{len(steps) + 1:02}", "event": "board.new_page", "seconds": 1.5})
            line, lines, showing = 0, [], True
            add({"event": "board.show", "target": shown.kept(what), "say": say, "audio": "", "seconds": round(max(speech(say) + BREATH, SHOWN), 2), **more})
        elif kind == "write":
            if line == LINES or showing:  # the page is full, or a picture stands there: a new one
                steps.append({"id": f"s{len(steps) + 1:02}", "event": "board.new_page", "seconds": 1.5})
                line, lines, showing = 0, [], False
            line += 1
            parts, at = [], 0.0
            for say, write in rest[0]:
                part = {"say": say, "write": write, "at": round(at, 2), "speech_seconds": speech(say), "write_seconds": strokes(write)}
                parts.append(part)
                at += max(part["speech_seconds"], part["write_seconds"] / HAND) + BREATH
            last = parts[-1]
            seconds = last["at"] + max(last["speech_seconds"], last["write_seconds"] / HAND) + 0.15
            lines.append("".join(p["write"] for p in parts))
            add({"event": "board.write", "say": " ".join(p["say"] for p in parts), "line": line, "height": height_of(line), "color": extra.get("color", "white"), "parts": parts, "audio": "",
                 "seconds": round(seconds, 2), **more})
        elif kind in ("point", "circle"):
            target, say = rest
            row = next((i + 1 for i in range(len(lines) - 1, -1, -1) if target in lines[i]), None)
            if row is None:
                raise ValueError(f"Step {n}: “{target}” does not stand on this page of the board.")
            add({"event": f"board.{kind}", "line": row, "target": target, "say": say, "audio": "", "seconds": round(speech(say) + BREATH, 2), **more})
        elif kind == "underline":
            if not lines:
                raise ValueError(f"Step {n}: there is nothing on the board to underline.")
            add({"event": "board.underline", "line": len(lines), "color": "yellow", "say": rest[0], "audio": "", "seconds": round(speech(rest[0]) + BREATH, 2), **more})
        else:
            raise ValueError(f"Step {n}: “{kind}” is not a kind of step.")
    minutes = sum(s["seconds"] + s.get("wait", 0) for s in steps) / 60
    goals = "; ".join(plan.get("goals", []))
    return {
        "id": plan["id"], "title": plan["title"], "teacher": plan.get("teacher", "Eitan"), "language": plan.get("language", "en"),
        "direction": direction(plan.get("language")), "mood": plan.get("mood", "cheerful"),
        "about": f"Goals: {goals}. {plan.get('source', '')}".strip(), "sound_minutes": round(minutes, 1),
        "with_turns": f"about {max(1, round(minutes))} minutes with the questions to the class",
        "practice_voice": "", "stroke_seconds": "digit or letter 0.55, sign 0.4, space 0.25, as in the sample lesson of the trainer",
        "when_not_sure": {"say": NOT_SURE, "audio": ""}, "steps": steps, "questions": [],
    }, links


def plan_of(lesson: dict, keep: dict, links: dict[str, int]) -> dict:
    """The other way round, for a lesson that the teacher changed on the page: the plan again, so that it can be built and checked anew."""
    out: list[list] = []
    for s in lesson["steps"]:
        e, extra = s["event"], {k: s[k] for k in ("expression",) if s.get(k)}
        if e in ("lesson.start", "lesson.end"):
            step = [e.split(".")[1], s.get("say", "")]
        elif e.startswith("speak"):
            step = [next(k for k, v in SPEAK.items() if v == e), s.get("say", "")]
        elif e == "ask.class":
            step, extra = ["ask", s.get("say", "")], extra | {"wait": s.get("wait", 4)}
        elif e == "board.new_page":
            step = ["page"]
        elif e == "board.write":
            step, extra = ["write", [[p["say"], p["write"]] for p in s.get("parts", [])]], extra | {"color": s.get("color") or "white"}
        elif e in ("board.point", "board.circle"):
            step = [e.split(".")[1], s.get("target", ""), s.get("say", "")]
        elif e == "board.underline":
            step = ["underline", s.get("say", "")]
        elif e == "board.show":
            step = ["show", s.get("target", ""), s.get("say", "")]
        else:
            raise ValueError(f"{s.get('id', '?')}: the maker does not know “{e}”.")
        if s.get("id") in links:
            extra["fact"] = links[s["id"]]
        out.append([*step, extra] if extra else step)
    return {**keep, "id": lesson["id"], "title": lesson["title"], "language": lesson.get("language", "en"), "mood": lesson.get("mood", "cheerful"), "steps": out}


# --- the makers ---
class Maker(Protocol):
    name: str
    practice: bool

    def plan(self, passages: list[dict], title: str, language: str, id: str, teacher: str = "Eitan") -> dict:
        """passages: [{"text", "book", "page", "paragraph"}] of one chapter, in the order of the book (knowledge.chapter)."""
        ...


SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
DEFINES = re.compile(r"\b(is called|are called|is a|is the|means|compares|we call|states that|is solved|are solved|first we)\b", re.I)
SOLVE = re.compile(r"\bSolve:?\s+([0-9a-z+\-−×·÷=(). ]{5,40}?)\.?\s*(?:\n|$)", re.M)
EXAMPLE = re.compile(r"\bExamples?(?: \d+)?\s*:\s+([0-9a-z+\-−×·÷=(). ]{5,40}?)\s*(?:\.|\n|$)", re.M)  # a teacher's own short chapter: "Example: 2x + 3 = 11. We subtract ..."
EXERCISE = re.compile(r"\bExercises?(?: \d+)?\s*:\s+([0-9a-z+\-−×·÷=(). ]{5,40}?)\s*(?:\.|\n|$)", re.M)
TRY = re.compile(r"TRY IT\s*:\s*:\s*[\d.]+\s+([^\n]{8,90})")
NOT_A_GOAL = re.compile(r"^(If you missed|Be Prepared|BE PREPARED|EXAMPLE|TRY IT)", re.I)


def _clean(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").split())


def _writable(text: str) -> bool:
    return bool(text) and all(c.isalnum() or c in " +−×÷=·().,:?/%°√π²³" for c in text)


def _goals(raw: str) -> list[str]:
    """The goals that the section names itself ("By the end of this section, you will be able to: ..."), never a hint such as "If you missed..."."""
    if "able to:" not in raw:
        return []
    after = re.split(r"Be Prepared|BE PREPARED", raw.split("able to:", 1)[1], maxsplit=1)[0]
    return [g.strip() for g in after.split("\n") if 3 <= len(g.split()) <= 12 and not NOT_A_GOAL.match(g.strip()) and not g.strip().endswith("?")][:4]


def _number(value) -> str:
    return str(int(value)).replace("-", "−")


def solved(equation: str) -> list[str] | None:
    """An equation of the book with one unknown, worked out in lines for the board: "x + 7 = 15", "x = 15 − 7", "x = 8". None: not one the
    practice maker can work out (more than one unknown, not linear, an answer that is not a whole number, a sign the board cannot write)."""
    import sympy  # noqa: PLC0415 - only when a lesson is made

    from .checks import _term, width  # noqa: PLC0415 - checks imports this file

    text = " ".join(equation.replace("-", "−").split()).rstrip(".")
    if "=" in text and not re.search(r"[a-z]", text.split("=")[0]):
        text = " = ".join(side.strip() for side in reversed(text.split("=", 1)))  # the unknown stands on the left
    letters = set(re.findall(r"[a-z]", text))
    if text.count("=") != 1 or len(letters) != 1 or not _writable(text) or re.search(r"[a-z]{2}", text):
        return None
    left, right = (_term(side.replace("−", "-").replace("×", "*").replace("·", "*").replace("÷", "/")) for side in text.split("="))
    if not left or not right:
        return None
    x = sympy.Symbol(letters.pop())
    difference = sympy.expand(left[0] - right[0])
    if not difference.is_polynomial(x) or sympy.degree(difference, x) != 1:
        return None
    a, b = difference.coeff(x, 1), -difference.coeff(x, 0)  # a·x = b
    if not (a.is_integer and b.is_integer) or a == 0 or b % a != 0:
        return None
    lines = [text]
    constant = sympy.expand(left[0]).coeff(x, 0)
    if a == 1 and constant != 0 and right[0].is_number and sympy.expand(left[0]) == x + constant:
        lines.append(f"{x} = {_number(right[0])} {'−' if constant > 0 else '+'} {_number(abs(constant))}")  # the same number away from both sides
    middle = f"{_number(a) if a != -1 else '−'}{x} = {_number(b)}"
    if a != 1 and middle != text:
        lines.append(middle)
    lines.append(f"{x} = {_number(b / a)}")
    return lines if all(width(line) <= 780 for line in lines) else None


class Outline:
    """The practice maker: no language model. It takes the goals that the section names, for each goal a sentence of the book that explains it
    (with its page, as a fact), an example of the book worked out on the board in lines, and a task of the book ("TRY IT") as the check
    after the step. Every sentence it says is the book's own, or one of the program's sentences without mathematics, or its reading of the board."""

    name = "practice maker without a language model"
    practice = True

    def plan(self, passages: list[dict], title: str, language: str, id: str, teacher: str = "Eitan") -> dict:
        from .checks import reading  # noqa: PLC0415 - checks imports this file

        if not passages:
            raise ValueError("The chapter has no text.")
        raw = "\n".join(p["text"] for p in passages)
        plain = _clean(raw)
        goals = _goals(raw)
        sentences = [(p.get("pdf_page", p["page"]), _clean(s)) for p in passages for s in SENTENCE.split(" ".join(p["text"].split()))]
        explains = [(page, s) for page, s in sentences if DEFINES.search(s) and 6 <= words(s) <= 24 and s.endswith(".") and not NOT_A_GOAL.match(s)
                    and not re.search(r"\d|=|^(Solution|This|That|Since|It|So)\b", s) and len(re.findall(r"\s[A-Z][a-z]", s)) <= 2]
        examples = [lines for e in [*SOLVE.findall(raw), *EXAMPLE.findall(raw)] if (lines := solved(e))]
        tasks = [_clean(t).rstrip(".") for t in TRY.findall(raw) if re.search(r"\d", t) and not t.rstrip().endswith(":")]
        tasks += [lines[0] for e in EXERCISE.findall(raw) if (lines := solved(e))]
        turns = ["Say it in your own words to your neighbour.", "Who can say it in one sentence?", "Write down the word that is new for you."]  # never the same one twice in a lesson
        facts: list[list] = []
        steps: list[list] = [["start", f"Hello, class. I'm {teacher}, your AI teacher."]]
        if title and title in plain:
            steps.append(["say", f"Today we learn: {title.rstrip('.')}."])
        used: set[str] = set()
        for goal in (goals or [None] * min(3, max(len(explains), len(examples)))):
            keys = {w.lower() for w in re.findall(r"[A-Za-z]{5,}", goal or "")} - {"simplify", "expressions", "using", "with", "their", "solve", "equations"}
            found = next(((page, x) for page, x in explains if x not in used and (not keys or keys & {w.lower() for w in re.findall(r"[A-Za-z]{5,}", x)})), None)
            found = found or next(((page, x) for page, x in explains if x not in used), None)
            if goal:
                steps.append(["say", f"Goal: {goal.rstrip('.')}."])
            if found:
                used.add(found[1])
                facts.append([found[0], found[1]])
                steps.append(["say", found[1], {"fact": len(facts) - 1}])
            if examples:
                lines = examples.pop(0)
                if any(s[0] == "write" for s in steps):
                    steps.append(["page"])  # each example on a page of its own, with its question to the class
                steps.append(["say", "Look at the board."])
                steps += [["write", [[reading(line), line]]] for line in lines]
                steps.append(["underline", "Check it: put the value back into the equation."])
            task = next((t for t in tasks if t not in used), None)
            if task:
                used.add(task)
                steps.append(["ask", f"Try this in your notebook: {task}" + ("" if task.endswith("?") else "."), {"wait": 6}])
            elif turns:
                steps.append(["ask", turns.pop(0), {"wait": 5}])
        if not facts and not any(s[0] == "write" for s in steps):
            raise ValueError("These pages have no sentence that explains something and no example that the practice maker can work out.")
        steps += [["ask", "Do you have a question?"], ["end", "Well done today. See you in the next lesson."]]
        return {"id": id, "title": title, "language": language, "goals": goals or [title], "facts": facts, "steps": steps}


def maker() -> Maker:
    """The one that makes lessons: a language model when one is chosen (module 4, knowledge/mind.py), else the practice maker of this PC."""
    from school.offers import ask

    return ask("knowledge.maker", Outline(), stand_in=None) or Outline()
