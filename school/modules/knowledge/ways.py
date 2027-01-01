"""The same thing explained another way: "I did not understand" gets a simpler sentence of the approved book, then an example, then a short check.

    again(c, "simpler", question, about, how, sets)     Reply or None: the books and the sums give nothing more, the question goes on to the human teacher

`about` is what the AI teacher said last. Like the question it is data: it only says what to look for. What is said comes from an approved book of the
avatar's sets, with its page, or from a sum that is worked out here (steps.py). Nothing is made up, and no sentence is said twice.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

import psycopg

from . import find as f
from . import steps

WAYS = ("simpler", "example", "check")
NOT_CLEAR = re.compile(r"\b(?:i|we)\s+(?:still\s+)?(?:do\s*n[o'’]t|don['’]?t|do not|did\s*n[o'’]t|didn['’]?t|did not|can['’]?t|cannot)\s+(?:understand|get|follow)(?:\s+(?:it|this|that|you|anything))?\b|"
                       r"\b(?:explain|say|tell)\s+(?:(?:me|us)\s+)?(?:(?:it|this|that)\s+)?(?:again|once more|(?:more\s+)?(?:simply|slowly)|simpler|differently|in other words|(?:in\s+)?another way)\b|"
                       r"\bi\s*['’]?a?m\s+(?:lost|confused)\b|\bnot\s+clear\b|^\s*(?:once\s+)?again\b|^\s*(?:what|huh|pardon)\s*\?*\s*$|"
                       r"לא הבנתי|לא הבנו|לא ברור|(?:תסביר|תסבירי|הסבר)\s+(?:לי\s+|לנו\s+)?(?:את זה\s+)?(?:שוב|עוד פעם|יותר פשוט)|עוד פעם|"
                       r"لم أفهم|لا أفهم|لم نفهم|ما فهمت|غير واضح|اشرح(?:ه|ها|ي|وا)?\s+(?:لي\s+)?(?:مرة أخرى|من جديد|ببساطة)|مرة أخرى", re.I)
EXAMPLE = re.compile(r"\b(?:(?:can|could)\s+(?:you|i|we)\s+)?(?:(?:give|show|tell|get|have)\s+)?(?:(?:me|us)\s+)?(?:an?|another|one more|some)\s+(?:\w+\s+)?examples?(?:\s+(?:of|for))?\b|^\s*(?:for\s+)?example\s*\?*\s*$|"
                     r"(?:תן|תני|תנו|אפשר)?\s*(?:לי|לנו)?\s*(?:עוד\s+)?דוגמ[הא](?:\s+(?:אחרת|נוספת))?|(?:أعطني|أعطنا|أريد)?\s*مثالا?ً?ا?(?:\s+آخر)?(?:\s+(?:على|عن))?", re.I)
CHECK = re.compile(r"\b(?:ask|test|quiz|check)\s+me\b|(?:תשאל|תבחן|תבדוק)\s+אותי|(?:اسألني|اختبرني)", re.I)
# a sentence of a book that gives an example
GIVES = re.compile(r"\b(?:for example|for instance|such as|imagine|suppose|think of|picture|is like|are like)\b|\be\.g\.|לדוגמה|לדוגמא|למשל|דמיינו|כמו\s|مثلا|على سبيل المثال|تخيل|يشبه|مثل\s", re.I)
CUT = re.compile(r"\s*[;؛]\s+|,\s+(?:and|so|but|then)\s+(?=(?:the|an?|it|they|we|you|this|that|both|each)\b)", re.I)
HANGS = re.compile(r"^(?:if|when|because|since|although|while|after|before|as|unless|once)\b", re.I)  # cut in two, its halves would be no sentences
HEAD = {"en": re.compile(r"^(?:an?|the)\s+((?:[a-z-]+\s+){0,2}?[a-z-]+)\s+(?:is|are|means|stands|states|says|compares|tells)\b", re.I),
        "he": re.compile(r"^(\S+(?:\s\S+)?)\s+(?:הוא|היא|הם|הן)\s"), "ar": re.compile(r"^(\S+(?:\s\S+)?)\s+(?:هو|هي)\s")}
MISSING = {"en": "Which word is missing? “{sentence}”", "he": "איזו מילה חסרה? „{sentence}”", "ar": "ما الكلمة الناقصة؟ «{sentence}»"}
OWN_WORDS = {"en": "Say it in your own words: what did you understand?", "he": "אמרו במילים שלכם: מה הבנתם?", "ar": "قولوا بكلماتكم: ماذا فهمتم؟"}


def heard(question: str) -> tuple[str, str]:
    """What somebody asks for who types instead of pressing a button: ("simpler", "why we divide") from "I don't understand why we divide". ("", question): a plain question."""
    for way, pattern in (("example", EXAMPLE), ("check", CHECK), ("simpler", NOT_CLEAR)):
        if m := pattern.search(question):
            rest = re.sub(r"^[\s,.;:!?-]*(?:(?:please|but|and|so)\b)?[\s,]*|[\s,.;:-]+$", "", question[:m.start()] + " " + question[m.end():], flags=re.I)
            return way, rest
    return "", question


def pieces(sentence: str) -> list[str]:
    """A long sentence in two or three short ones, with its own words: "A is b; c is d." -> "A is b." "C is d.". A sentence that cannot be cut stays whole."""
    parts = [p.strip() for p in CUT.split(sentence.rstrip(" .!"))]
    if len(parts) < 2 or HANGS.match(sentence) or any(len(p.split()) < 3 for p in parts):
        return [sentence]
    return [p[0].upper() + p[1:] + "." for p in parts]


@dataclass
class Line:
    score: float
    text: str
    after: str  # the sentence that follows it in the book
    of: f.Found


def _about(c: psycopg.Connection, question: str, about: str, language: str, sets: list[str] | None) -> tuple[dict[str, float], bool]:
    """What it is about: the words of the question and how much each counts, or, if the question names nothing ("I don't understand"), the rarest words of what was said last."""
    own = f.content(c, question, language)
    of = lambda text: [w for w in f.content(c, text, language) if not w.isdigit() and len(w) > 2]  # noqa: E731
    named = [m[1] for s in f.sentences_of(about) if (m := HEAD[f.tongue(s, language)].match(s))]  # "A variable is a letter ...": it was about the variable
    words = own or of(" ".join(named)) or of(about)
    if not words:
        return {}, bool(own)
    total, df = f.frequency(c, words, sets)
    weight = {w: math.log((total + 1) / (df[w] + 0.5)) + 0.1 for w in words if df[w]}
    if not own and not named:
        weight = {w: v for w, v in weight.items() if df[w] > 1} or weight  # a word of this one sentence finds no other one
        weight = dict(sorted(weight.items(), key=lambda x: -x[1])[:4])
    return weight, bool(own)


def _lines(c: psycopg.Connection, weight: dict[str, float], own: bool, about: str, how: f.How, sets: list[str] | None) -> list[Line]:
    """The sentences of the books about it that were not said yet, best first."""
    language = f.tongue(about or " ".join(weight), how.language)
    spoken = {s.strip().lower() for s in [*f.sentences_of(about), *how.said]}
    whole, out, seen = sum(weight.values()) or 1, [], set()
    for rank, found in enumerate(f.near(c, " ".join(weight), sets, 12, how)):
        every = f.sentences_of(found.text)
        for i, sentence in enumerate(every):
            sentence = f.shorter(sentence)
            if sentence.lower() in spoken or sentence.lower() in seen or not f.sayable(sentence):
                continue
            words = set(f.stems(c, sentence, language))
            cover = sum(v for w, v in weight.items() if w in words) / whole
            if cover < (0.5 if own else 0.34):
                continue
            seen.add(sentence.lower())
            long, letters = len(sentence.split()), [len(w) for w in re.findall(r"\w+", sentence)]
            plain = 0.03 * max(0, long - 9) + 0.06 * max(0.0, sum(letters) / len(letters) - 4.6)  # short sentences with short words first
            after = next((x for x in every[i + 1:i + 2] if f.sayable(x) and x.lower() not in spoken), "")
            out.append(Line(cover - plain - 0.01 * rank + (0.1 if f.DEFINITION.search(sentence) else 0), sentence, after, found))
    return sorted(out, key=lambda x: -x.score)


def _reply(way: str, sentences: list[str], lines: list[Line], how: f.How, board: str = "") -> f.Reply:
    return f.Reply(kind="about the lesson", sure=True, sentences=sentences, side_note=board[:24], sources=list(dict.fromkeys(x.of.source(how.language) for x in lines)) or ["SymPy"],
                   found=[x.of for x in lines], way=way)


def _simpler(c, task, weight, own, about, how, sets, lines) -> f.Reply | None:
    if task and not own:  # the last thing he said was a sum
        return _reply("simpler", steps.smaller(task, how.language), [], how, f"{task.x} = {task.value}" if task.sign == "=" else f"{task.written()} = {task.value}")
    plain = [x for x in lines if not GIVES.search(x.text)] or lines
    if plain:
        first = plain[:1] if len(plain) < 2 or plain[1].score < plain[0].score * 0.6 else plain[:2]
        return _reply("simpler", [p for x in first for p in pieces(x.text)][:f.MOST_SENTENCES], first, how)
    spoken = f.sentences_of(about)
    for found in f.near(c, " ".join(weight), sets, 6, how) if weight else []:  # the book has only this one sentence: the same words in short pieces
        for sentence in f.sentences_of(found.text):
            if sentence in spoken and len(short := pieces(sentence)) > 1:
                return _reply("simpler", short, [Line(0, sentence, "", found)], how)
    return None


def _example(c, task, weight, own, about, how, sets, lines) -> f.Reply | None:
    if given := next((x for x in lines if GIVES.search(x.text)), None):
        return _reply("example", [given.text, *([given.after] if given.after else [])], [given], how)
    if task is None:  # a sum that the book itself works with, for example "Solve: x + 7 = 15"
        for found in f.near(c, " ".join(weight), sets, 6, how) if weight else []:
            if (there := steps.task_in(*f.sentences_of(found.text))) and there.sign == "=":
                line = Line(0, "", "", found)
                other, said = steps.another(there, how.language, about)
                return _reply("example", said, [line], how, other.written())
        return None
    other, said = steps.another(task, how.language, about)
    return _reply("example", said, [], how, other.written())


def _check(c, task, weight, own, about, how, sets, lines) -> f.Reply | None:
    if task:
        mine, check = steps.question(task, how.language, about)
        return replace(_reply("check", [check["question"]], [], how, mine.written()), check=check)
    for line in _lines(c, weight, own, "", how, sets):  # here also a sentence that was said: now the student says its word
        language = f.tongue(line.text, how.language)
        if not (m := HEAD[language].match(line.text)):
            continue
        right = m[1].lower() if language == "en" else m[1]
        rest = line.text[:m.start(1)] + "____" + line.text[m.end(1):]
        if right in rest.lower() or right in ("number", "same", "answer", "first", "next", "other", "two sides"):
            continue
        ask = MISSING.get(language, MISSING["en"]).format(sentence=re.sub(r"^An (?=____)", "A(n) ", re.sub(r"^A (?=____)", "A(n) ", rest)))
        others = [w for w in _heads(c, line.of, sets, language) if w != right and w not in rest.lower() and right not in w and w not in right]
        choices = None
        if len(others) >= 2:
            choices = others[:2]
            choices.insert(sum(map(ord, right)) % 3, right)
        return replace(_reply("check", [ask], [line], how), check={"question": ask, "choices": choices, "right": right})
    say = OWN_WORDS.get(how.language, OWN_WORDS["en"])
    return f.Reply(kind="about the lesson", sure=True, sentences=[say], way="check", check={"question": say, "choices": None, "right": None})


def _heads(c: psycopg.Connection, near: f.Found, sets: list[str] | None, language: str) -> list[str]:
    """The words that the same book explains close to this page: a wrong choice is a word of the lesson too, not one from nowhere."""
    rows = c.execute("""select p.text from knowledge.passage p join knowledge.book b on b.id = p.book_id where p.book_id = %s and b.state = 'approved'
                        order by abs(p.page - %s), p.page, p.paragraph limit 120""", (near.book_id, near.page)).fetchall()
    found = (m[1] for r in rows for s in f.sentences_of(r["text"]) if f.DEFINITION.search(s) and (m := HEAD[language].match(s)))
    return list(dict.fromkeys(w.lower() if language == "en" else w for w in found if len(w) > 2 and w.lower() not in ("number", "same", "answer", "next step", "first step", "two sides")))


def again(c: psycopg.Connection, way: str, question: str, about: str, how: f.How, sets: list[str] | None) -> f.Reply | None:
    """The way that was asked for, or the nearest one that there is: no simpler sentence in the books gives an example, no example a simpler sentence."""
    task = steps.task_in(question, about)
    weight, own = _about(c, question, about, how.language, sets)
    own = own and steps.task_in(question) is None
    lines = _lines(c, weight, own, about, how, sets) if weight else []
    order = {"simpler": (_simpler, _example), "example": (_example, _simpler), "check": (_check,)}[way]
    for make in order:
        if reply := make(c, task, weight, own, about, how, sets, lines):
            return reply
    return None
