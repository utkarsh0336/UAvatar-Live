"""His language in the class. He stays in the language of the lesson, whatever language a question comes in (module 7).

- A question in another of our languages is matched with the questions that this lesson has ready in that language. He answers aloud in the language of the lesson, with one polite
  sentence before it; the same answer stands on the page of the student in the student's own language.
- An answer that is only there in another language than the lesson (a sentence of an English book in a Hebrew lesson) is never read aloud: it stands on the page of who asked.
- What nobody has an answer for goes to the human teacher, as always, and the page of the student says so in the own language.

The language is told by the letters. The ear hears a question only in the language of the lesson, so all this is for written questions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

import psycopg

from school.languages import CODES
from school.offers import ask

from . import says
from .teacher import Asked, Reply, from_the_lesson
from .teacher import prepared as in_its_own_words

LETTERS = {"he": r"[\u05d0-\u05ea]", "ar": r"[\u0620-\u064a]", "en": r"[A-Za-z]{2}"}
SAME = 0.6  # so much of two questions has to be the same
# Words that say nothing about which question it is. What kind of question it is (why, how, what) is compared alone
SMALL = {"en": set("a an the of in on to for from by at with and or is are was do does did can could may must should shall will would have has had need i we you he it its they my our your me us this that "
                   "these there if so which mean meaning means called allowed please".split()),
         "he": set("את של על זה זאת זו הם הן הוא היא אני אנחנו אנו יש אפשר מותר צריך צריכים חייב חייבים האם אז גם כי לנו לי שלי כן לא עם או פירוש פירושו המילה אומר בבקשה".split()),
         "ar": set("هذا هذه ذلك هو هي هم نحن انا في من على الي ان او مع يا لنا لي قد ثم يعني تعني معني يجب يجوز يمكن يمكنني يمكننا استطيع نستطيع كلمة من فضلك".split())}
KINDS = {"en": {"why": "why", "how": "how", "much": "much", "many": "much", "what": "what", "what's": "what", "who": "who", "when": "when", "where": "where", "which": "which"},
         "he": {"למה": "why", "מדוע": "why", "איך": "how", "כיצד": "how", "כמה": "much", "מה": "what", "מהו": "what", "מהי": "what", "מהם": "what", "מהן": "what", "מי": "who", "מתי": "when", "איפה": "where",
                "איזה": "which", "באיזה": "which", "איזו": "which"},
         "ar": {"لماذا": "why", "كيف": "how", "كم": "much", "ما": "what", "ماذا": "what", "متي": "when", "اين": "where", "اي": "which", "هل": "is"}}


def of(text: str, language: str) -> str:
    """The language of a text by its letters: the one with the most of them. An "x" between Hebrew words is no English. Without letters: `language`."""
    count = {code: len(re.findall(LETTERS[code], text)) for code in CODES if code in LETTERS}
    best = max(count, key=count.__getitem__)
    return language if not count[best] or count.get(language) == count[best] else best


def _stem(w: str, language: str) -> str:
    """A word without what stands in front of it (and, the, in, to) and without its ending: “לבדוק” and “בודקים”, “مضاعفات” and “المضاعفات”."""
    if language == "ar":
        w = re.sub(r"^(?:[وف]?[بلك]?ال|[وف]?لل)(?=\w{3})", "", w)
        w = re.sub(r"^[اتني](?=\w{2})", "", w)  # I, you, we, he: “أتحقّق”, “نتحقّق”
        return re.sub(r"(?<=\w{3})[اه]$", "", w)
    if language == "he":
        w = re.sub("(?<=.)[וי](?=.)", "", re.sub(r"(?<=\w{3})(?:ים|ות|ה)$", "", w))
        return re.sub(r"^ו?[שכ]?[הבלמ]{0,2}(?=\w{3})", "", w)
    return re.sub(r"(?<=\w{3})s$", "", w)


def stems(text: str, language: str) -> tuple[str, set[str]]:
    """What kind of question it is (why, how, what), and the words that say what it is about; numbers as figures."""
    from trainer.checks.voice import words
    kind, out, kinds = "", set(), KINDS[language]
    for w in words(text, of=language):
        if language == "ar":
            w = re.sub(r"[\u064b-\u0652\u0640]", "", w).translate(str.maketrans("أإآىة", "اااية")).replace("ة", "ه")
        if w in kinds:
            kind = "much" if kinds[w] == "much" and kind == "how" else kind or kinds[w]
        elif w not in SMALL[language] and (bare := _stem(w, language)) not in SMALL[language]:
            out.add(bare)
    return kind or "is", out


def matched(questions: list[dict], text: str, language: str) -> dict | None:
    """The one of these questions that was asked, in the same language: the same kind of question, the same numbers, most of the words. None: none of them for certain."""
    (kind, said), best, share = stems(text, language), None, 0.0
    for q in questions:
        other, theirs = stems(q["question"], language)
        if not said or not theirs or kind != other or {w for w in said if w.isdigit()} != {w for w in theirs if w.isdigit()}:
            continue
        both = len(said & theirs) / len(said | theirs)
        if both > share:
            best, share = q, both
    return best if share >= SAME else None


def which(lesson: dict, text: str, language: str) -> dict | None:
    """The question of this lesson that was asked, in `language`, the one of these questions. English keeps its rule for "why" questions in other words, but a question that has
    only small words in common ("What does quotient mean?" and "What does percent mean?") is another question."""
    if sum_in_figures(text, language) != text:
        return None  # a sum is worked out. “How much is −3 + 5?” is not “Why is −3 + (−5) = −8?”
    if language == "en" and (q := in_its_own_words(lesson, text)) and stems(text, "en")[1] & stems(q["question"], "en")[1]:
        return q
    return matched(lesson.get("questions") or [], text, language)


@dataclass
class Own:
    """The same for the page of the student, in the own language. Empty: nothing else than what he says."""
    language: str = ""
    sentences: list[str] = field(default_factory=list)
    ready: str = ""
    """Which question of the lesson it was: when the student then touches "I did not understand", he says the help that stands beside it."""

    def plain(self) -> dict:
        return ({"own": self.sentences, "own_language": self.language} if self.sentences else {}) | ({"ready": self.ready} if self.ready else {})


# What asks for a sum, and the signs as they are spoken. Only a question that is made of these words, numbers and x is a sum
ASKS = {"en": set("what what's is how much please tell me calculate work out solve the answer of can you".split()), "he": set("כמה זה יוצא הם פתרו פתור פתרי חשבו בבקשה את".split()),
        "ar": set("كم ما هو يساوي احسب احسبوا حل حلوا من فضلك ناتج".split())}
SIGNS = {"en": {"plus": "+", "minus": "-", "times": "×", "divided": "÷", "equals": "=", "point": "."}, "he": {"ועוד": "+", "פחות": "-", "כפול": "×", "חלקי": "÷", "שווה": "=", "נקודה": "."},
         "ar": {"زايد": "+", "ناقص": "-", "ضرب": "×", "علي": "÷", "يساوي": "=", "فاصلة": ".", "فاصله": "."}}
LEAD = {"en": ("What is", "Solve"), "he": ("כמה זה", "פתרו"), "ar": ("كم يساوي", "حل")}


def _english(parts: list[str]) -> list[str]:
    """Number words of English as figures; for the other two the words come as figures already."""
    from trainer.live.sums import ONES, TENS
    out: list[str] = []
    now: int | None = None
    for w in [*parts, ""]:
        n = ONES.get(w, TENS.get(w))
        if w in ("hundred", "thousand") and now:
            now *= 100 if w == "hundred" else 1000
        elif n is not None and now is not None and now and (now % 100 == 0 or n < 10 and now % 100 in TENS.values()):
            now += n
        elif w == "and" and now and now % 100 == 0:
            continue
        else:
            out += [str(now)] if now is not None else []
            now = n
            out += [w] if n is None and w else []
    return out


def _said(text: str, language: str, asks: set[str]) -> str:
    """Numbers, x and signs that were spoken, as they are written: “minus three x plus five” is “-3x + 5”. "": there is something else in it than that."""
    from trainer.checks.voice import words
    parts, signs = words(text, of=language), SIGNS[language]
    parts = _english([w for w in parts if w != "by"]) if language == "en" else parts
    while parts and parts[0] in asks:
        parts.pop(0)
    out = ""
    for w in parts:
        sign = signs.get(w, w if w in "xy" else "")
        if w.isdigit():
            if out[-1:].isdigit() and not re.search(r"\.\d*$", out) or out[-1:] in ("x", "y"):
                return ""  # two numbers side by side
            out += w
        elif sign in ("x", "y"):
            out += sign
        elif sign == ".":
            out += "."
        elif sign == "-" and (not out or out[-1] in " ("):
            out += "(-" if out else "-"
        elif sign and out and out[-1] not in " (-.":
            out += f"{')' if out.count('(') > out.count(')') else ''} {sign} "
        else:
            return ""
    out += ")" if out.count("(") > out.count(")") else ""
    return out if re.search(r"[\dxy)]$", out) else ""


def sum_in_figures(text: str, language: str) -> str:
    """“How much is minus three plus five?” as “What is -3 + 5?”: so the reader of sums understands a question that was spoken. Everything else stays as it is."""
    if len(text) > 120 or re.search(r"[()²³^%]", text):
        return text
    out = _said(text, language, ASKS[language])
    return f"{LEAD[language]['=' in out]} {out}?" if re.search(r"[\dxy)] [-+×÷=] [\dxy(]", out) else text


ANSWERS = {"en": {"the", "answer", "is", "it", "its", "it's", "equals"}, "he": set("התשובה היא זה יוצא שווה".split()), "ar": set("الجواب هو هي يساوي الاجابه".split())}


def answer_in_figures(text: str, language: str) -> str:
    """A spoken answer as a student would type it: “minus three point five” is “-3.5”, “x equals four” is “4”. Everything else stays as it was heard."""
    out = _said(text, language, ANSWERS[language])
    out = re.sub(r"^[xy] = ", "", out).strip("()") if out.count("=") <= 1 else ""
    return re.sub(r"^(-?\d+) ÷ (\d+)$", r"\1/\2", out) or text.strip()


def _questions(c: psycopg.Connection, asked: Asked, lesson: dict, language: str) -> list[dict]:
    """The questions that this lesson has ready in this language."""
    if language == lesson["language"] and lesson.get("questions"):
        return lesson["questions"]
    return (ask("languages.words_of", c, asked.lesson_id or None, language, stand_in=None) or {}).get("questions", [])


def prepared(c: psycopg.Connection, asked: Asked, lesson: dict, theirs: str, reads: str) -> tuple[Reply, Own] | None:
    """The answer that the lesson has ready for this question, in the language of the lesson, and for the page in `reads`. None: there is none."""
    language = lesson["language"]
    ours = _questions(c, asked, lesson, language)
    found = which(lesson if theirs == language else {"questions": _questions(c, asked, lesson, theirs)}, asked.text, theirs)
    if not found:
        return None
    if theirs == language and (reply := from_the_lesson(lesson | {"questions": [found]}, found["question"])):
        id = found["id"]
    else:
        q = next((q for q in ours if q["id"] == found["id"]), None)
        if not q:
            return None
        id, sounds = q["id"], [*q.get("audio", []), *[""] * (len(q["answer"]) - len(q.get("audio", [])))]
        reply = Reply(list(q["answer"]), True, audio=sounds if any(sounds) else [], seconds=q.get("seconds", 0), side_note=q.get("side_note", ""), practice="prepared")
    other = next((q for q in _questions(c, asked, lesson, reads) if q["id"] == id), None) if reads != language else None
    return reply, Own(reads, list(other["answer"]), id) if other else Own(ready=id)


def simpler(c: psycopg.Connection, asked: Asked, lesson: dict, reads: str) -> tuple[Reply, Own] | None:
    """ "I did not understand" right after a question that the lesson had ready: the same in simpler words, as they stand beside it."""
    row = c.execute("""select answer->>'ready' as id from classroom.question where session_id = %s and person_id = %s and state = 'answered' and at > clock_timestamp() - interval '5 minutes'
                       order by at desc limit 1""", (asked.session, asked.person)).fetchone() if asked.person and asked.picture == "not_understood" else None

    def help_in(language: str) -> str:
        return next((q.get("note", "") for q in _questions(c, asked, lesson, language) if q["id"] == row["id"]), "")
    if not row or not row["id"] or not (said := help_in(lesson["language"])):
        return None
    own = help_in(reads) if reads != lesson["language"] else ""
    return Reply([says.one(says.SIMPLER, lesson["language"]), said], True, greet=False, practice="prepared"), Own(reads, [own]) if own else Own()


def answer(c: psycopg.Connection, asked: Asked, lesson: dict, avatar, page: str = "") -> tuple[Reply | None, Own]:  # noqa: ANN001
    """What he answers, and what stands on the page of who asked. `page`: the language of that page; "" when the question came from the room and nobody has a page."""
    language = lesson["language"]
    theirs = of(asked.text, language) if asked.text and not asked.picture else language
    reads = theirs if theirs != language else page or language
    reply, own = simpler(c, asked, lesson, reads) or prepared(c, asked, lesson, theirs, reads) or (None, Own())
    if reply is None:
        reply = avatar.ask(c, replace(asked, text=sum_in_figures(asked.text, theirs)) if asked.text and not asked.picture else asked, lesson)
    if reply is None:
        return None, own
    if reply.sure and (written := of(" ".join(reply.sentences), language)) != language:
        if not page:  # nobody could read it
            return Reply([], False, practice=reply.practice), own
        return Reply([says.one(says.ON_YOUR_PAGE, language)], True, sources=reply.sources, practice=reply.practice), Own(written, reply.sentences)
    if theirs != language and reply.sure:
        reply.sentences, reply.audio, reply.greet = [says.one(says.STAYS, language), *reply.sentences], ["", *reply.audio] if reply.audio else [], False
    if not reply.sure and reads != language:
        own = Own(reads, [says.one(says.NOT_SURE, reads)])
    return reply, own if page else Own(ready=own.ready)


def again(c: psycopg.Connection, lesson_id: object, step: dict, language: str, reads: str) -> Own:
    """Once more the sentence of this step, for a page in another language."""
    said = ask("languages.subtitles", c, lesson_id, reads, stand_in={}).get(step["id"], "") if lesson_id and reads != language else ""
    return Own(reads, [said]) if said else Own()

