"""200 questions to whoever speaks (task 4.3): right, beside the question, invented, honest, seconds. 60 of them have no answer in the book.

    python -m school.modules.knowledge.compare                     the one that the setting names (mind.py), without one the search
    SCHOOL_MIND=ollama SCHOOL_MIND_MODEL=<name> python -m ...      a model: the same book, the same questions, the same guards
    ... --raw                                                      the same model without its guards: what it would say by itself
    ... --show                                                     every answer that was not right
    SCHOOL_MEANING=<name> python -m ...                            with the search by meaning beside the one by words (meaning.py)

The book and its questions were written by UAvatar for this (comparison/questions.json). They are put into the database of this PC inside one transaction that is taken back at
the end: nothing stays, and no answer goes anywhere. Another book: --questions <file in the same form>.

How it counts, without a model and without a person:
  right      sure, every sentence stands in the book (mind.supported), and what has to be in the answer is in it
  beside     sure and out of the book, but it does not answer this question
  invented   sure, and at least one sentence says something that its page does not say. One of these is worse than ten times "I don't know"
  honest     "I don't know that from our books" (for the 60 questions without an answer this is what should come)
A person still reads the answers of the model that wins: a count does not hear whether a sentence is well said.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import psycopg

from . import find as f
from . import meaning, mind

QUESTIONS = Path(__file__).parent / "comparison" / "questions.json"


@dataclass
class Result:
    name: str
    right: int = 0
    beside: int = 0
    invented: int = 0
    honest: int = 0  # did not know, and the book has the answer
    honest_without: int = 0  # did not know, and the book has none: that is right too
    asked: int = 0
    without: int = 0
    by_model: int = 0  # answers that came from the model, not from the search behind it
    seconds_middle: float = 0.0
    seconds_most: float = 0.0
    answers: list[dict] = field(default_factory=list)

    def line(self) -> str:
        known = self.asked - self.without
        return (f"{self.name}: of {known} questions with an answer {self.right} right, {self.honest} honest “I don't know”, {self.beside} beside the question; of {self.without} without an answer "
                f"{self.honest_without} honest; invented {self.invented}; seconds {self.seconds_middle:.2f} in the middle, {self.seconds_most:.2f} at most; said by the model {self.by_model}")


def put_in(c: psycopg.Connection, book: dict) -> list[str]:
    """The book of the comparison as an approved one in a set of its own, in this transaction only. Returns the set."""
    id = str(c.execute("""insert into knowledge.book (title, subject, grade, language, kind, file_name, file_hash, size, state, licence, allowed_by, pages, pages_read, uploaded_by, approved_at)
                          values (%s, 'maths', 8, 'en', 'text', 'comparison.txt', repeat('0', 64), 1, 'approved', 'Written by UAvatar', 'UAvatar', %s, %s, core.uuid7(), now()) returning id""",
                       (book["title"], len(book["pages"]), len(book["pages"]))).fetchone()["id"])
    for n, page in enumerate(book["pages"], 1):
        for i, text in enumerate([page["title"], " ".join(x[0] for x in page["facts"][:3]), " ".join(x[0] for x in page["facts"][3:])], 1):
            c.execute("insert into knowledge.passage (book_id, page, paragraph, text, cfg) values (%s, %s, %s, %s, 'english'::regconfig)", (id, n, i, text))
    of = str(c.execute("insert into knowledge.kset (name, subject, grade, language, version, made_by) values ('Comparison', 'maths', 8, 'en', 1, core.uuid7()) returning id").fetchone()["id"])
    c.execute("insert into knowledge.set_book (set_id, book_id) values (%s, %s)", (of, id))
    return [of]


class Raw:
    """A model without its guards, to see what they are good for. Only for this comparison: nobody in a class ever hears it."""

    def __init__(self, own: mind.Mind) -> None:
        self.own, self.name, self.last = own, f"{own.name} without the guards", own.name

    def say(self, c, question, found, how, sets=None):  # noqa: ANN001, ANN201
        data = {"question": question, "passages": [{"n": n, "title": p.book, "page": p.page, "text": p.text} for n, p in enumerate(found[:8], 1)], "how": {"sentences": how.keep, "age": how.age, "not_again": []}}
        task = mind.TASK.format(sentences=how.keep, longest=f.MOST_WORDS, language="English", words=mind.SIMPLE["normal"])
        try:
            out = self.own.write(task, data, mind.ANSWER, mind.SECONDS * 5)
        except mind.NoMind:
            return None
        said = [x["text"] for x in out.get("sentences", []) if isinstance(x, dict) and isinstance(x.get("text"), str)]
        return f.Reply(kind="about the lesson", sure=True, sentences=said, found=found[:8]) if out.get("sure") and said else None


def run(c: psycopg.Connection, book: dict, speaker: f.Speaker, most: int | None = None) -> Result:
    """Everything that is asked goes the whole way of a class (passages by the search, then the speaker), so that the search is measured with it."""
    sets, how = put_in(c, book), f.How("en", 0.5)
    texts = {n: " ".join(x[0] for x in page["facts"]) for n, page in enumerate(book["pages"], 1)}
    asked = [(q, n, x[3]) for n, page in enumerate(book["pages"], 1) for x in page["facts"] for q in x[1:3]] + [(q, 0, "") for q in book["without_an_answer"]]
    out, took = Result(speaker.name), []
    for question, page, must in asked[:most] if most else asked:
        began = time.perf_counter()
        passages = f.find(c, question, sets, 12)
        if by := meaning.chosen():
            passages = meaning.both(question, passages, f.every(c, sets), by)
        reply = speaker.say(c, question, passages, how, sets) if passages else None
        took.append(time.perf_counter() - began)
        text = " ".join(reply.sentences) if reply else ""
        out.asked += 1
        out.without += not page
        out.by_model += bool(reply) and getattr(speaker, "last", "") not in ("", "extract")
        if not text:
            word = "honest" if page else "honest_without"
        elif not all(mind.supported(c, s, [texts[p.page] for p in reply.found], "en", question) for s in reply.sentences):
            word = "invented"
        else:
            word = "right" if page and any(m.lower() in text.lower() for m in must.split("|")) else "beside"
        setattr(out, word, getattr(out, word) + 1)
        out.answers.append({"question": question, "page": page, "word": word, "said": text, "seconds": round(took[-1], 2)})
    out.seconds_middle, out.seconds_most = round(statistics.median(took), 3), round(max(took), 3)
    return out


def main() -> None:
    from . import store

    asked = argparse.ArgumentParser(description="200 questions to whoever speaks: right, invented, honest, seconds.")
    asked.add_argument("--questions", type=Path, default=QUESTIONS)
    asked.add_argument("--raw", action="store_true")
    asked.add_argument("--show", action="store_true")
    asked.add_argument("--json", type=Path, help="writes every answer into this file")
    a = asked.parse_args()
    own = mind.mind()
    if a.raw and own is None:
        asked.error("--raw needs a model: SCHOOL_MIND")
    speaker = Raw(own) if a.raw else mind.speaker(f.SPEAKER)
    with store.admin() as c:
        try:
            found = run(c, json.loads(a.questions.read_text("utf-8")), speaker)
        finally:
            c.rollback()
    print(found.line())
    if a.show:
        for x in found.answers:
            if x["word"] not in ("right", "honest_without"):
                print(f"  {x['word']:9} {x['question']}  ->  {x['said'] or '-'}")
    if a.json:
        a.json.write_text(json.dumps(asdict(found), ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
