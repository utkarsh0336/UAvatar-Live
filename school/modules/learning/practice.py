"""Practice data of module 5: once in a new practice database, never on a server. Every name is invented (school/demo.py).

Both practice schools get the topics and the approved practice questions of bank.py. In class 8A of Haifa: a quiz at home that was answered by seven
students, marked and given free by the teacher; one that is open at home now; one that is ready for the class. In Bergen: one open at home. And a paper."""
from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

from school import db
from school.people import by_email
from school.settings import practice

from . import api, bank


def _students(key: str, n: int):
    return [p for p in (by_email(f"student{i}@{key}.example") for i in range(1, n + 1)) if p]


def _answer(item: dict, good: bool, chance: random.Random) -> dict:
    """What an invented student answers: right or a typical mistake."""
    kind, body = item["kind"], item["body"]
    key = item["key"]
    if kind in ("one", "picture"):
        return {"choice": key["right"] if good else (key["right"] + 1) % len(body["options"])}
    if kind == "many":
        return {"choices": key["right"] if good else key["right"][:1]}
    if kind == "match":
        return {"pairs": key["pairs"] if good else key["pairs"][1:] + key["pairs"][:1]}
    if kind == "number":
        return {"value": key["value"] if good else str(int(key["value"]) + 1) if key["value"].isdigit() else "5x"}
    ideas = key.get("ideas") or []
    said = [i["words"][0] for i in ideas] if good else [ideas[0]["words"][0]] if chance.random() < 0.6 else ["I try numbers"]
    return {"text": "First " + ", then ".join(said) + "."}


def build() -> bool:
    if not practice():
        return False
    done = False
    for key in ("haifa", "bergen"):
        teacher = by_email(f"teacher@{key}.example")
        if not teacher:
            continue
        with db.school(teacher) as c:
            if c.execute("select 1 from learning.quiz limit 1").fetchone():
                continue
            maths = c.execute("select id from core.subject where code = 'maths'").fetchone()["id"]
            topics = bank.seed(c, teacher.school_id, str(maths), teacher.id)
            group = c.execute("select id from core.class where name = '8A'").fetchone()["id"]
        everything = [uuid.UUID(t) for t in topics.values()]
        if key == "haifa":
            _given(teacher, group, everything)
            week = datetime.now(UTC) + timedelta(days=7)
            api.new_quiz(api.NewQuiz(class_id=group, title="Two-step equations at home", place="home", language="en", minutes=20, due_at=week,
                                     topics=[uuid.UUID(topics["equations.two_step"]), uuid.UUID(topics["equations.words"])], count=6), me=teacher)
            opened = api.new_quiz(api.NewQuiz(class_id=group, title="Equations: ten questions at home", place="home", language="en", due_at=week, topics=everything, count=10), me=teacher)
            api.do(opened.id, api.Do(what="open"), me=teacher)
            api.new_quiz(api.NewQuiz(class_id=group, title="משוואות בכיתה", place="class", language="he", topics=everything, count=10), me=teacher)
            api.new_paper(api.NewPaper(title="Equations: practice paper", language="en", topics=everything, marks=20), me=teacher)
        else:
            opened = api.new_quiz(api.NewQuiz(class_id=group, title="Equations: ten questions at home", place="home", language="en",
                                              due_at=datetime.now(UTC) + timedelta(days=7), topics=everything, count=10), me=teacher)
            api.do(opened.id, api.Do(what="open"), me=teacher)
        done = True
    return done


def _given(teacher, group, everything: list[uuid.UUID]) -> None:
    """A quiz of last week: seven of eight students answered, the machine marked, the teacher said yes to each suggestion and gave the marks free."""
    chance = random.Random(5)
    made = api.new_quiz(api.NewQuiz(class_id=group, title="Equations: check-up", place="home", language="en", minutes=30, topics=everything, count=10), me=teacher)
    api.do(made.id, api.Do(what="open"), me=teacher)
    with db.school(teacher) as c:
        shown = api.items(c, made.id, keys=True)
    for i, student in enumerate(_students("haifa", 7)):
        api.start(made.id, me=student)
        for item in shown:
            good = chance.random() < 0.92 - 0.1 * item["level"] - 0.03 * i
            api.answer(made.id, api.AnswerIn(id=uuid.uuid4(), question_id=item["id"], way="text" if item["kind"] != "picture" else "picture",
                                              given=_answer(item, good, chance)), me=student)
        api.send(made.id, me=student)
    api.do(made.id, api.Do(what="close"), me=teacher)
    for a in api.marks(made.id, me=teacher).answers:
        if not a.mark.final:
            api.give_mark(a.id, api.MarkIn(points=a.mark.points, note=""), me=teacher)
    api.release(made.id, me=teacher)
