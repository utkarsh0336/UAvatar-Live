"""Practice data of the knowledge base: once in a new practice database, never on a server.

A few folders of UAvatar and of Cedar Hill with short documents that UAvatar wrote itself for this purpose. None of them is a real person's work, and each says "Practice".
Two documents of teachers wait for the office, one of the school was handed in to UAvatar, and Eitan learns from one of UAvatar's own."""

from __future__ import annotations

import io
import zipfile
from html import escape

from school import db
from school.modules.knowledge import offers as knowledge
from school.people import Person, by_email
from school.settings import practice

from . import api

BALANCE = """Keeping the balance (practice)

An equation is like a scale. Both sides weigh the same.
To keep the balance, we do the same to both sides.

An example: three x plus five equals twenty.
First we take away five on both sides. Three x equals fifteen.
Then we divide both sides by three. The letter x equals five.

We check the answer: three times five is fifteen, and fifteen plus five is twenty.
"""
TWO_STEPS = """Two steps, exercises (practice)

Solve each equation in two steps and check your answer.

1. 2x + 3 = 11
2. 4x + 1 = 21
3. 5x - 4 = 16
4. 3x + 7 = 19

Answers: 1. x = 4   2. x = 5   3. x = 4   4. x = 4
"""
WORDS = """Word problems, step by step (practice)

Somebody buys three notebooks and a pen. The pen costs 5. Together it is 20. What does one notebook cost?

1. Read the question and underline what is asked.
2. Choose a letter: x is the price of one notebook.
3. Write the equation: 3x + 5 = 20.
4. Solve it, and check the answer with the story.
"""
CELLS = """What a cell is made of (practice)

Every living thing is made of cells. A cell is the smallest part that lives.
The membrane goes around the cell and decides what comes in.
The nucleus holds the plan of the cell.
A plant cell also has a wall, which keeps it firm.
"""
FORCES = """A lesson about forces (practice)

A force is a push or a pull. It can start a movement, stop it, or change its direction.
Gravity pulls everything down to the ground.

Try it: let a ball roll on a table, then on a carpet. Where does it stop sooner, and why?
"""
PAST = """The past tense (practice)

We use the past tense for what is over. Most verbs get the ending -ed: walk, walked.
Some verbs have a form of their own: go, went; see, saw; write, wrote.
For a question we use did, and the verb stays as it is: Did you see it?
"""
SOURCES = """How do we know it? (practice)

A source is something from the past that tells us about it: a letter, a coin, a building, a photograph.
We ask of each source: who made it, when, and what for?
Two sources that do not know of each other and say the same are stronger than one.
"""
YEAR = """The school year 2026-2027 (practice)

Lessons are from Sunday to Thursday. The first lesson begins at a quarter past eight.
Each lesson takes 45 minutes.
"""


def word(text: str) -> bytes:
    """A small Word file with these lines."""
    lines = "".join(f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in text.split("\n"))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{lines}</w:body></w:document>')
    return out.getvalue()


def _folder(me: Person, name: str, at: str = "top", subject: str = "", grade: int | None = None) -> str:
    return api.new_folder(api.NewFolder(name=name, at=at, subject=subject, grade=grade), me=me)["id"]


def _file(me: Person, at: str, name: str, text: str, subject: str = "", grade: int | None = None) -> str:
    return str(api._keep(me, at, word(text) if name.endswith(".docx") else text.encode(), name, subject, grade, "en", "", wait=None))


def _built(me: Person) -> bool:
    with db.school(me) if me.school_id else db.platform() as c:
        return bool(c.execute(f"select 1 from {api._table(me)} limit 1").fetchone())


def _subjects(me: Person) -> dict[str, str]:
    return {code: _folder(me, name, subject=code) for code, name in (("maths", "Mathematics"), ("science", "Science"), ("english", "English"), ("history", "History"))}


def build() -> list[str]:
    done = []
    if not practice():
        return done
    if (me := by_email("platform@uavatar.example")) and not _built(me):
        f = _subjects(me)
        eight = _folder(me, "Class 8", f["maths"], grade=8)
        balance = _file(me, eight, "Keeping the balance.docx", BALANCE)
        _file(me, _folder(me, "Class 7", f["science"], grade=7), "What a cell is made of.docx", CELLS)
        _file(me, _folder(me, "Class 7", f["english"], grade=7), "The past tense.txt", PAST)
        _file(me, _folder(me, "Class 8", f["history"], grade=8), "How do we know it.docx", SOURCES)
        _file(me, "drafts", "A lesson about forces.docx", FORCES, "science", 8)
        with db.platform() as c:
            known = {a["avatar"] for a in knowledge.avatars(c)}
        if "eitan" in known:
            api.give(balance, api.Give(avatar="eitan", licence="Written by UAvatar for practice", allowed_by="UAvatar", sure=True), me=me)
        done.append("uavatar")
    office, first, second = (by_email(f"{who}@cedar.example") for who in ("admin", "teacher", "teacher4"))
    if office and first and second and not _built(office):
        f = _subjects(office)
        steps = _file(office, _folder(office, "Class 8", f["maths"], grade=8), "Two steps, exercises.docx", TWO_STEPS)
        _file(office, _folder(office, "Class 8", f["science"], grade=8), "A lesson about forces.docx", FORCES)
        _file(office, "top", "School year 2026-2027.docx", YEAR)
        api.give(steps, api.Give(avatar="eitan"), me=office)
        for me, name, text, subject in ((first, "Word problems, step by step.docx", WORDS, "maths"), (second, "What a cell is made of.txt", CELLS, "science")):
            api.give(_file(me, "mine", name, text, subject, 8), api.Give(avatar="eitan"), me=me)
        done.append("cedar")
    return done
