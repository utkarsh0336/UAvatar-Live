"""What a step of a lesson can show on the board (point 52): an approved picture of the school, or a drawing that the program makes from a few numbers.

The form `Lesson` of module 1 has the step for it already, `board.show`, with one free word, `target`. There stands the drawing as a short JSON:

    {"kind": "line", "low": -3, "high": 5, "marks": [2]}                  a number line
    {"kind": "triangle", "sides": [3, 4, 5], "unit": "cm"}               a triangle, true to its sizes
    {"kind": "bars", "bars": [{"name": "Mon", "value": 4}, ...]}         a bar chart
    {"kind": "plane", "points": [{"name": "A", "x": 2, "y": 3}], "joined": true}     a coordinate plane
    {"kind": "picture", "id": "<picture of module 4>", "words": "..."}   an approved picture; a person writes what can be seen on it

The pages draw it (frontend/src/school/modules/lessons/drawn.ts). `words` says the same for somebody who does not see the board; for a drawing the
program writes them from the numbers, so that they cannot say something else than the drawing.
"""
from __future__ import annotations

import json
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

Number = Annotated[float, Field(ge=-1_000_000, le=1_000_000, allow_inf_nan=False)]
STEP = "board.show"  # the step of a lesson that shows it; no line of the log
MOST = 1200  # letters of a `target`


class One(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Line(One):
    kind: Literal["line"]
    low: int = Field(ge=-1000, le=1000)
    high: int = Field(ge=-1000, le=1000)
    marks: list[Number] = Field(default=[], max_length=6)

    @model_validator(mode="after")
    def fits(self) -> Line:
        if not 2 <= self.high - self.low <= 40:
            raise ValueError("A number line goes over 2 to 40 whole numbers, from the smaller one to the larger one.")
        if any(not self.low <= m <= self.high for m in self.marks):
            raise ValueError("A marked number lies outside of the number line.")
        return self


class Triangle(One):
    kind: Literal["triangle"]
    sides: tuple[Number, Number, Number]
    unit: str = Field(default="", max_length=6)

    @model_validator(mode="after")
    def fits(self) -> Triangle:
        a, b, c = sorted(self.sides)
        if a <= 0 or a + b <= c * 1.0001:
            raise ValueError("No triangle has these three sides: two of them together have to be longer than the third.")
        if a / c < 0.05:
            raise ValueError("This triangle is too narrow to be drawn.")
        return self

    def right(self) -> bool:
        a, b, c = sorted(self.sides)
        return abs(a * a + b * b - c * c) < 1e-6 * c * c


class Bar(One):
    name: str = Field(min_length=1, max_length=14)
    value: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)


class Bars(One):
    kind: Literal["bars"]
    bars: list[Bar] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def fits(self) -> Bars:
        if not any(b.value for b in self.bars):
            raise ValueError("One bar at least is larger than zero.")
        return self


class Point(One):
    name: str = Field(default="", max_length=3)
    x: float = Field(ge=-10, le=10, allow_inf_nan=False)
    y: float = Field(ge=-10, le=10, allow_inf_nan=False)


class Plane(One):
    kind: Literal["plane"]
    points: list[Point] = Field(min_length=1, max_length=8)
    joined: bool = False


class Picture(One):
    kind: Literal["picture"]
    id: UUID
    words: str = Field(min_length=3, max_length=300)


Show = Line | Triangle | Bars | Plane | Picture
_form = TypeAdapter(Annotated[Show, Field(discriminator="kind")])


def read(target: str) -> Show:
    """ValueError with one sentence when it cannot be shown."""
    if len(target) > MOST:
        raise ValueError("This drawing has too much in it.")
    try:
        return _form.validate_python(json.loads(target))
    except ValidationError as e:
        first = e.errors()[0]
        own = (first.get("ctx") or {}).get("error")
        raise ValueError(str(own) if own else f"The drawing is not complete: {'.'.join(str(x) for x in first['loc'][1:]) or 'its kind'}.") from None
    except (json.JSONDecodeError, TypeError, RecursionError):
        raise ValueError("The drawing cannot be read.") from None


def kept(show: Show) -> str:
    """As it stands in the lesson: always written in the same way, so that an unchanged drawing is an unchanged step."""
    return json.dumps(show.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


def num(x: float) -> str:
    """3.0 is 3; the real minus sign, as on the board."""
    return (str(int(x)) if x == int(x) else f"{x:g}").replace("-", "−")


SAY = {
    "en": {"line": "A number line from {low} to {high}.", "marks": "Marked: {all}.", "triangle": "A triangle with the sides {all}.", "right": "It has a right angle.", "bars": "A bar chart: {all}.",
           "bar": "{name} {value}", "plane": "A coordinate plane.", "point": "{name} at x {x}, y {y}", "joined": "The points are joined by lines.", "a": "a point"},
    "he": {"line": "ציר מספרים מ-{low} עד {high}.", "marks": "מסומן: {all}.", "triangle": "משולש שצלעותיו {all}.", "right": "יש בו זווית ישרה.", "bars": "תרשים עמודות: {all}.",
           "bar": "{name} {value}", "plane": "מערכת צירים.", "point": "{name} ב-x {x}, y {y}", "joined": "הנקודות מחוברות בקווים.", "a": "נקודה"},
    "ar": {"line": "خط أعداد من {low} إلى {high}.", "marks": "المعلَّم: {all}.", "triangle": "مثلث أضلاعه {all}.", "right": "فيه زاوية قائمة.", "bars": "مخطط أعمدة: {all}.",
           "bar": "{name} {value}", "plane": "مستوى إحداثي.", "point": "{name} عند x {x}، y {y}", "joined": "النقاط موصولة بخطوط.", "a": "نقطة"},
}


def words(show: Show, language: str) -> str:
    """The drawing in words, in the language of the lesson, for a screen reader."""
    s = SAY.get(language, SAY["en"])
    if isinstance(show, Picture):
        return show.words
    if isinstance(show, Line):
        return " ".join([s["line"].format(low=num(show.low), high=num(show.high)), *([s["marks"].format(all=", ".join(map(num, show.marks)))] if show.marks else [])])
    if isinstance(show, Triangle):
        sides = ", ".join(f"{num(x)} {show.unit}".strip() for x in show.sides)
        return " ".join([s["triangle"].format(all=sides), *([s["right"]] if show.right() else [])])
    if isinstance(show, Bars):
        return s["bars"].format(all=", ".join(s["bar"].format(name=b.name, value=num(b.value)) for b in show.bars))
    points = "; ".join(s["point"].format(name=p.name or s["a"], x=num(p.x), y=num(p.y)) for p in show.points)
    return " ".join([s["plane"], points + ".", *([s["joined"]] if show.joined and len(show.points) > 1 else [])])


LOOK = {"en": {"line": "Look at this number line.", "triangle": "Look at this triangle.", "bars": "Look at this bar chart.", "plane": "Look at this coordinate plane.", "picture": "Look at this picture."},
        "he": {"line": "הביטו בציר המספרים.", "triangle": "הביטו במשולש.", "bars": "הביטו בתרשים.", "plane": "הביטו במערכת הצירים.", "picture": "הביטו בתמונה."},
        "ar": {"line": "انظروا إلى خط الأعداد.", "triangle": "انظروا إلى المثلث.", "bars": "انظروا إلى المخطط.", "plane": "انظروا إلى المستوى الإحداثي.", "picture": "انظروا إلى الصورة."}}


def spoken(show: Show, language: str) -> str:
    """What he says when nobody wrote a sentence of their own: the program's own words, which say nothing about the matter."""
    return LOOK.get(language, LOOK["en"])[show.kind]


def pictures(body: dict) -> list[str]:
    """The pictures of module 4 that a lesson shows."""
    found = []
    for step in body.get("steps", []):
        if step.get("event") == "board.show" and re.search(r'"kind"\s*:\s*"picture"', step.get("target") or ""):
            try:
                found.append(str(read(step["target"]).id))
            except ValueError:
                continue
    return found
