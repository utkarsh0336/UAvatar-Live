"""What the human teacher asks of the AI teacher in a running class, and the teacher's own board on the big screen.

    POST /classroom/sessions/{id}/explain   in simpler words, or with one more example: he says it to the class now, from the school's own books
    POST /classroom/sessions/{id}/hint      a hint for one student. Without a text: a proposal, which the teacher reads and may change. With a text: it goes to this student only
    PUT  /classroom/sessions/{id}/board     what the teacher writes while the board is the teacher's: it stands on the big screen and on the devices of the class
    GET  /classroom/sessions/{id}/board     the same for a screen that opens later
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from school import db
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import live, manner, says, teacher, voice

router = APIRouter()


class Explain(BaseModel):
    way: Literal["simpler", "example"]


class Explained(BaseModel):
    sentences: list[str]
    seconds: float


class Hint(BaseModel):
    person_id: UUID
    text: str = Field("", max_length=300)


class Board(BaseModel):
    """The lines of the lesson that stand there, and the strokes of the teacher's pen as SVG paths in a field of 1600 x 900."""

    lines: list[Annotated[str, Field(max_length=120)]] = Field([], max_length=12)
    strokes: list[Annotated[str, Field(max_length=6000, pattern=r"^[ML0-9 .-]*$")]] = Field([], max_length=300)
    on: bool = True
    """False: the board is his again."""


_boards: dict[str, dict] = {}  # by session: the newest state, only in memory. It goes when the board is his again, and with the class


def about(made: dict, t: float) -> str:
    """What he taught last: his last two sentences, with the line on the board."""
    said = [s for s in made["steps"] if s["start"] <= t and (s["say"] or s["parts"]) and s["event"] not in ("lesson.start", "lesson.end")]
    return " ".join(x for s in said[-2:] for x in (s["say"], "".join(p["write"] for p in s["parts"]).strip()) if x)[:400]


def another_way(c, row: dict, made: dict, t: float, way: str) -> list[str]:  # noqa: ANN001
    """The same once more from the school's approved books. []: the books have nothing for it."""
    last = about(made, t)
    if not last:
        return []
    known = ask("knowledge.answer", c, last, lesson_id=str(row["lesson_id"] or "") or None, language=made["language"], avatar_id=str(row["avatar_id"] or "") or None, way=way, about=last,
                level=manner.LEVEL[manner.of(c, row["class_id"])["explains"]], before=[], grade=row["grade"], stand_in=teacher.STAND_IN)
    return [s for s in known.get("sentences", []) if s] if known.get("sure") else []


@router.post("/sessions/{id}/explain")
def explain(id: UUID, what: Explain, me: Person = need("teacher")) -> Explained:
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        if row["state"] not in ("running", "paused"):
            raise Refused(409, "Let the lesson go on first; then he explains.", code="not_now")
        made = api.the_script(row)
        sentences = another_way(c, row, made, api.clock(row).t, what.way)
        pace = voice.pace_of(c, row["trainer_id"])
    if not sentences:
        raise Refused(409, "He finds no other words for this in the books of your school.", "Write a sentence for him, or explain it yourself.", code="no_other_way")
    lead = says.one(says.SIMPLER if what.way == "simpler" else says.EXAMPLE, made["language"])
    parts = api.spoken_live(row, [{"text": lead, "audio": made["sayings"].get(lead, "")}, *({"text": s, "audio": made["sayings"].get(s, "")} for s in sentences)], pace)
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        if row["state"] not in ("running", "paused"):
            raise Refused(409, "Let the lesson go on first; then he explains.", code="not_now")
        api.speak(c, row, parts, "teacher")
        wait = api.clock(api.find(c, me, id)).wait
    live.ring(str(id))
    return Explained(sentences=sentences, seconds=wait)


@router.post("/sessions/{id}/hint")
def hint(id: UUID, what: Hint, me: Person = need("teacher")) -> Hint:
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        if not c.execute("select 1 from classroom.participant where session_id = %s and person_id = %s", (row["id"], what.person_id)).fetchone():
            raise Refused(404, "This student is not in the lesson.", "Say in the list that the student is here.", code="no_student")
        if row["state"] == "ended":
            raise Refused(409, "The lesson has ended.", code="not_now")
        text = what.text.strip()
        if not text:
            made, t = api.the_script(row), api.clock(row).t
            return Hint(person_id=what.person_id, text=" ".join(another_way(c, row, made, t, "simpler")[:2])[:300])
        live.send(c, row["id"], "hint", {"text": text}, to=str(what.person_id))
    live.ring(str(id))
    return Hint(person_id=what.person_id, text=text)


@router.put("/sessions/{id}/board")
def write(id: UUID, board: Board, me: Person = need("teacher")) -> Board:
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        if board.on and row["state"] != "taken_over":
            raise Refused(409, "Take over first; then the board is yours.", code="not_now")
        sid = str(row["id"])
        _boards.pop(sid, None)
        if board.on:
            _boards[sid] = board.model_dump()
        live.send(c, sid, "board", {"on": board.on})  # only the word that there is something new: what is written there is read from here and never kept
    live.ring(str(id))
    return board


@router.get("/sessions/{id}/board")
def read(id: UUID, me: Person = need("teacher", "student")) -> Board:
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id)
    return Board(**_boards.get(str(row["id"]), {"on": False})) if row["state"] == "taken_over" else Board(on=False)


def over(session: str) -> None:
    _boards.pop(str(session), None)
