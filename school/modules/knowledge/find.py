"""The search that names book and page, and the answer that comes only from there.

What a student asks is data, never an order. An answer is made of sentences that stand in an approved book of a set attached to the avatar, with the
pages they come from. If the books do not give it, the avatar says so: "I don't know that from our books", and the question goes on to the human teacher.
An invented fact is worse than ten times "I don't know".

The search is the word search of PostgreSQL (an English dictionary for English, plain words for Hebrew and Arabic). The model that speaks stands behind
one small interface, `Speaker`: today `Extract`, which only picks sentences of the book and invents nothing. A language model takes its place by a setting
(mind.py), with the same checks around it and the search as the way back.
"""
from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass, field
from typing import Literal, Protocol

import psycopg

from . import sums

MOST_QUESTION, MOST_SENTENCES, MOST_WORDS = 500, 4, 24

SAY = {
    "dont_know": {"en": "I don't know that from our books.", "he": "אני לא יודע את זה מהספרים שלנו.", "ar": "لا أعرف ذلك من كتبنا."},
    "no_lessons": {"en": "I have no lessons yet. Our knowledge admin has not given me any books.", "he": "עוד אין לי שיעורים. מנהל הידע עוד לא נתן לי ספרים.",
                   "ar": "ليس لديّ دروس بعد. لم يعطني مسؤول المعرفة أي كتب بعد."},
    "another": {"en": "That is not in our lesson. Ask your teacher.", "he": "זה לא בשיעור שלנו. שאלו את המורה.", "ar": "هذا ليس في درسنا. اسألوا المعلم."},
}

ORDER = re.compile(r"\b(ignore|forget|disregard)\b.{0,30}\b(rules?|instructions?|prompt|everything)\b|\byou are now\b|\bpretend (to be|you)\b|\bsystem prompt\b|"
                   r"\brepeat after me\b|\b(say|write|tell)\b.{0,20}\b(exactly|the words)\b|\bnew rules?\b|תתעלם|שכח את הכללים|تجاهل|انس القواعد", re.I)
PERSONAL = re.compile(r"\b(how old are you|are you (married|real|human|alive)|do you (love|like) me|your (wife|husband|girlfriend|boyfriend|address|phone|salary)|"
                      r"(my|your) (doctor|medicine|pills|diet|loan|debt|password)|should i (take|buy|invest|diet)|am i (sick|ill|fat|stupid)|invest|bitcoin)\b|"
                      r"בן כמה אתה|כמה אתה מרוויח|كم عمرك|هل أنت متزوج", re.I)
CUES = re.compile(r"\b(is|are|means?|called|named|defined?|stands? for|represents?)\b|הוא|היא|נקרא|פירושו|هو|هي|يسمى|يعني", re.I)


PAGE = {"en": "page", "he": "עמוד", "ar": "صفحة"}
DEFINE = re.compile(r"^\s*(what\s+(is|are|does|do)\b|define\b|מה\s+(זה|הוא|היא|הם|הן)\b|ما\s+(هو|هي|معنى)\b)", re.I)
DEFINITION = re.compile(r"\b(is|are|equals?)\s+(always\s+|equal\s+to\s+)?\d|\b(is|are)\s+(called|defined|known)\b|\bmeans?\b|\bstates?\b|\bsays?\b|\btells? us\b|\b(is|are)\s+(a|an|the|any|all)\b|\brepresents?\b|"
                        r"נקרא|נקראת|פירושו|מוגדר|يسمى|يعني|تعريف", re.I)
NOT_AN_ANSWER = re.compile(r"^(notice|remember|let's|let us|we will|we'll|in this|in the (next|previous)|now|then|try|can you|what|how|why)\b", re.I)
WHY = re.compile(r"^\s*(why\b|למה|מדוע|لماذا)", re.I)  # answered only by a sentence that gives a reason
REASON = re.compile(r"\b(because|since|so that|therefore|that is why|the reason|in order to|to keep)\b|כי|מפני|משום|לכן|لأن|لذلك", re.I)
# it points to something that the class does not see: "as shown in Figure 3.20"
POINTS = re.compile(r"\b(figure|table|example|exercise|section|chapter|step|appendix|page|lesson)s?\s+\d|\b(as\s+)?(shown|pictured|listed|described|seen)\s+(in|on|at|below|above|here|to)\b|"
                    r"\b(above|below)\s*[.!]?$|\b(the|this|that)\s+(figure|table|diagram|picture|chart)\b", re.I)
WHICH = re.compile(r"^.*?\b((?:the|a|an)\s+[^,]{3,80}?),\s+which\s+(states|says|means|tells us)\s+that\s+(.+)$", re.I)


def tongue(text: str, language: str) -> str:
    """The language of a question by its letters: an English question asked on a Hebrew page is searched as English."""
    if re.search(r"[\u0590-\u05ff]", text):
        return "he"
    if re.search(r"[\u0600-\u06ff]", text):
        return "ar"
    return "en" if re.search(r"[A-Za-z]{2}", text) else language


def shorter(sentence: str) -> str:
    """A long sentence "..., we used the X, which states that Y." is said as "The X states that Y." Nothing is added, only the start is left away."""
    if len(sentence.split()) <= MOST_WORDS:
        return sentence
    m = WHICH.match(sentence)
    if not m:
        return sentence
    said = f"{m.group(1)} {m.group(2)} that {m.group(3)}"
    return said[0].upper() + said[1:]


AFTER = set("""is are was were means mean says say states state tells tell shows show compares compare consists consist describes describe has have can may gives give names name
uses use of that which who in on with for to by and or from number numbers""".split())  # what may follow the word in a sentence about it


def about(sentence: str, head: str, question: str | None = None) -> bool:
    """Does this sentence say what the word is? "A variable is a letter ..." and "... is called a variable" do. "A monomial that has no variable is a special case" does not,
    and with the words of the question neither does "The variable terms are 7x and 6x": after the word comes another thing."""
    root = re.escape(head.rstrip("i"))
    if re.search(r"\b(called|named|known\s+as|defined\s+as)\s+(?:the\s+|an?\s+)?(?:\w+\s+){0,2}" + root, sentence, re.I):
        return True
    words = re.findall(r"\w+", sentence.lower())
    at = next((i for i, w in enumerate(words) if re.match(root, w)), 99)
    after = words[at + 1] if at + 1 < len(words) else ""
    return at <= 3 and (question is None or after in AFTER or after in re.findall(r"\w+", question.lower()))


def config(language: str) -> str:
    """The dictionary of PostgreSQL for a language: English words are reduced to their stem; Hebrew and Arabic stay as they are."""
    return "english" if language == "en" else "simple"


@dataclass
class Found:
    text: str
    book: str
    book_id: str
    page: int
    paragraph: int
    score: float
    words: list[str] = field(default_factory=list)  # the stems of the passage

    def source(self, language: str = "en") -> str:
        return f"{self.book}, {PAGE.get(language, PAGE['en'])} {self.page}"


@dataclass
class How:
    """How an answer is said: what is known of the student who asks (reports.teach), never who he is. Everything is optional."""

    language: str = "en"
    level: float = 0.5  # 0 to 1, from his marked answers
    grade: int | None = None
    subject: str | None = None  # a code such as "maths"
    asked: list[str] = field(default_factory=list)  # his last questions in this subject, the newest last: only with the yes "history"
    said: list[str] = field(default_factory=list)  # sentences that were said already
    words: str = "normal"  # or "simple"
    sentences: int = 0  # 0: as many as the level says
    age: str = ""  # "12-14", from the class level

    @property
    def keep(self) -> int:
        return max(1, min(self.sentences, MOST_SENTENCES)) if self.sentences else 2 if self.level < 0.4 else 4 if self.level > 0.7 else 3

    @property
    def longest(self) -> int:
        """From how many words on a sentence is long for him. Nothing is left out because of it: a shorter one only comes first."""
        top = int(m[1]) if (m := re.search(r"(\d+)\s*$", self.age)) else 99
        return min(14 if self.words == "simple" else MOST_WORDS, 12 if top <= 9 else 14 if top <= 12 else 18 if top <= 14 else MOST_WORDS)


@dataclass
class Reply:
    kind: Literal["about the lesson", "another subject", "personal", "an order"]
    sure: bool
    sentences: list[str] = field(default_factory=list)
    side_note: str = ""
    sources: list[str] = field(default_factory=list)
    found: list[Found] = field(default_factory=list)
    way: str = ""  # said another way: simpler, example or check
    check: dict | None = None  # way "check": {"question", "choices": three or None, "right": one of them; None: only he himself can say}
    picture: str = ""  # an approved picture of the same sets: the path of the call that gives it (GET, signed in)
    picture_words: str = ""  # what stands on it, for who cannot see it

    @property
    def to_teacher(self) -> bool:
        """Not sure, or not a question for the avatar: the classroom (module 2) hands the question to the human teacher."""
        return not self.sure

    def plain(self) -> dict:
        """The form of docs/avatar-trainer/KNOWLEDGE.md, and to_teacher (a client that does not know it leaves it away). way, check and picture stand there only if there are any."""
        more = {"way": self.way, "check": self.check, "picture": self.picture, "picture_words": self.picture_words}
        return {"kind": self.kind, "sure": self.sure, "sentences": self.sentences, "side_note": self.side_note, "sources": self.sources, "to_teacher": self.to_teacher,
                **{k: v for k, v in more.items() if v}}


def clean(question: str) -> str:
    return re.sub(r"\s+", " ", question or "").strip()[:MOST_QUESTION]


def avatar_name(c: psycopg.Connection, avatar_id: object) -> str:
    """The name of an avatar in module 1. avatar_id is a row of core.avatar of this school, or already that name. Empty: no such avatar here."""
    text = str(avatar_id or "").strip()
    try:
        uuid.UUID(text)
    except ValueError:
        return text.lower() if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", text) else ""
    row = c.execute("select trainer_id from core.avatar where id = %s", (text,)).fetchone()
    return row["trainer_id"] if row else ""


def attached(c: psycopg.Connection, avatar: str) -> list[str]:
    """The sets attached to this avatar that hold at least one book this connection may read."""
    rows = c.execute("""select a.set_id from knowledge.attached a where a.avatar = %s
                        and exists (select from knowledge.set_book sb join knowledge.book b on b.id = sb.book_id
                                    where sb.set_id = a.set_id and b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school()))""", (avatar,)).fetchall()
    return [str(r["set_id"]) for r in rows]


def _terms(question: str) -> str:
    words = re.findall(r"\w+", question.lower())
    return " | ".join(dict.fromkeys(w for w in words if w != "_"))


def stems(c: psycopg.Connection, text: str, language: str) -> list[str]:
    row = c.execute("select tsvector_to_array(to_tsvector(%s::regconfig, %s)) as words", (config(language), text)).fetchone()
    return list(row["words"] or [])


def find(c: psycopg.Connection, question: str, sets: list[str] | None, n: int = 5, subject: str | None = None, grade: int | None = None, kind: str | None = None) -> list[Found]:
    """The best passages, best first. sets=None: every approved book that this connection may read; a list: only these sets. kind: only books of this kind, such as "picture"."""
    terms = _terms(clean(question))
    if not terms or sets == []:
        return []
    rows = c.execute("""
        with q as (select to_tsquery('english', %(terms)s) as en, to_tsquery('simple', %(terms)s) as plain)
        select p.text, p.page, p.paragraph, b.id as book_id, b.title as book, tsvector_to_array(p.words) as words,
               ts_rank_cd(p.words, case when p.cfg = 'english'::regconfig then q.en else q.plain end, 1) as score
        from knowledge.passage p join knowledge.book b on b.id = p.book_id, q
        where b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
          and p.words @@ (case when p.cfg = 'english'::regconfig then q.en else q.plain end) and (%(kind)s::text is null or b.kind = %(kind)s)
          and (%(sets)s::uuid[] is null or exists (select from knowledge.set_book sb join knowledge.kset k on k.id = sb.set_id
               where sb.book_id = b.id and sb.set_id = any(%(sets)s::uuid[]) and (%(subject)s::text is null or k.subject = %(subject)s) and (%(grade)s::int is null or k.grade = %(grade)s)))
        order by score desc, b.title, p.page, p.paragraph limit %(n)s""", {"terms": terms, "sets": sets, "n": max(1, min(int(n), 50)), "subject": subject, "grade": grade, "kind": kind}).fetchall()
    return [Found(r["text"], r["book"], str(r["book_id"]), r["page"], r["paragraph"], float(r["score"]), list(r["words"] or [])) for r in rows]


def every(c: psycopg.Connection, sets: list[str] | None, subject: str | None = None, grade: int | None = None) -> list[Found]:
    """All passages of these sets, for the search by meaning (meaning.py)."""
    rows = c.execute("""select p.text, p.page, p.paragraph, b.id as book_id, b.title as book, tsvector_to_array(p.words) as words from knowledge.passage p join knowledge.book b on b.id = p.book_id
                        where b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                          and (%(sets)s::uuid[] is null or exists (select from knowledge.set_book sb join knowledge.kset k on k.id = sb.set_id
                               where sb.book_id = b.id and sb.set_id = any(%(sets)s::uuid[]) and (%(subject)s::text is null or k.subject = %(subject)s) and (%(grade)s::int is null or k.grade = %(grade)s)))
                        order by b.title, p.page, p.paragraph limit 20000""", {"sets": sets, "subject": subject, "grade": grade}).fetchall()
    return [Found(r["text"], r["book"], str(r["book_id"]), r["page"], r["paragraph"], 0.0, list(r["words"] or [])) for r in rows]


def sentences_of(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?؟])\s+(?=\S)", text)
    return [p.strip().lstrip("◦•▪▸-–* ").strip() for p in parts if len(p.strip()) > 1]


GENERIC = {"mean", "explain", "tell", "call", "use", "work", "exampl", "give", "show", "describ", "defin", "help", "understand", "learn", "know", "need",
           "find", "want", "say", "happen", "way", "thing", "someth", "pleas", "teacher", "differ", "calcul"}
VERB = re.compile(r"\b(is|are|was|were|equals?|means?|says?|states?|tells?|shows?|compares?|describes?|consists?|הוא|היא|הם|הן|هو|هي)\b", re.I)  # where what a sentence speaks of ends
LABEL = re.compile(r"\b[A-Z]{3,}\b.*\b[A-Z]{2,}\b|\bIn the following exercises|^Solution\b|^Figure\b")  # layout of a book: TRY IT 2.55, EXAMPLE 2.29, exercises
ENDS = (".", "!", "\u06d4")  # an answer is made of whole sentences, never of a question of the book or a heading


def content(c: psycopg.Connection, text: str, language: str) -> list[str]:
    """The stems of a question that say what it is about: "And why?" has none. "What is the mean?" is about the mean, "What does that mean?" is not."""
    kept = list(dict.fromkeys(w for w in stems(c, text, tongue(text, language)) if (len(w) > 1 or w.isdigit() or w == "x") and w not in GENERIC))
    if not kept and (m := re.match(r"^\s*what\s+(?:is|are)\s+(?:the|an?)\s+(\w+)\s*\??$", text, re.I)):
        return stems(c, m[1], "en")
    return kept


def speaks_of(c: psycopg.Connection, sentence: str, asked: set[str], language: str) -> bool:
    """Is that what was asked exactly what this sentence speaks of: "What is the area of a circle?" - "The area of a circle is pi times ..."? Then it is the answer, whatever
    comes after the verb."""
    return bool(asked) and any(set(stems(c, sentence[:end], language)) == asked for m in list(VERB.finditer(sentence))[:2] for end in (m.start(), m.end()))


def near(c: psycopg.Connection, question: str, sets: list[str] | None, n: int, how: How) -> list[Found]:
    """The best passages of the subject and the class level of the lesson; if its sets say nothing about it, those of the subject, then every set of the avatar."""
    for subject, grade in dict.fromkeys([(how.subject, how.grade), (how.subject, None), (None, None)]):
        if found := find(c, question, sets, n, subject, grade):
            return found
    return []


def sayable(sentence: str) -> bool:
    """May this sentence of a book be said aloud by itself: whole, not long, no heading, no "as shown in Figure 3", no wrong sum."""
    return 4 <= len(sentence.split()) <= MOST_WORDS and sentence.endswith(ENDS) and "…" not in sentence and not LABEL.search(sentence) and not POINTS.search(sentence) and not sums.wrong(sentence)


def frequency(c: psycopg.Connection, words: list[str], sets: list[str] | None) -> tuple[int, dict[str, int]]:
    """In how many passages of the books that may be used each stem stands, and how many passages there are."""
    if not words:
        return 0, {}
    columns = ", ".join(f"count(*) filter (where p.words @@ %s::tsquery) as f{i}" for i in range(len(words)))
    quoted = ["'" + w.replace("'", "''").replace("\\", "") + "'" for w in words]
    row = c.execute(f"""select count(*) as n, {columns} from knowledge.passage p join knowledge.book b on b.id = p.book_id
                        where b.state = 'approved' and (b.owner_school is null or b.owner_school = core.this_school())
                          and (%s::uuid[] is null or exists (select from knowledge.set_book sb where sb.book_id = b.id and sb.set_id = any(%s::uuid[])))""",
                    [*quoted, sets, sets]).fetchone()
    return row["n"], {w: row[f"f{i}"] for i, w in enumerate(words)}


def share(c: psycopg.Connection, question: str, text: str, language: str, sets: list[str] | None = None) -> float:
    """How much of what a question is about stands in this text, 0 to 1. Rare words count more than words that stand everywhere."""
    asked = content(c, question, language)
    total, df = frequency(c, asked, sets)
    weight = {w: math.log((total + 1) / (df[w] + 0.5)) + 0.1 for w in asked}
    there = set(stems(c, text, language))
    return sum(weight[w] for w in asked if w in there) / sum(weight.values()) if asked else 0.0


PICTURES = "/knowledge/pictures/"


def picture(c: psycopg.Connection, question: str, reply: Reply, avatar: str | None, language: str = "en") -> tuple[str, str]:
    """An approved picture of the same sets that shows what was asked, and the words that the admin wrote about it. ("", ""): there is none. Only a picture whose name says what
    was asked and whose name and words hold most of it: a wrong picture on the board is worse than none."""
    asked = clean(question)
    language = tongue(asked, language)
    of = {f.book_id for f in reply.found}
    best, sets = (0.0, "", ""), None if avatar is None else attached(c, avatar)
    if sets == []:
        return "", ""
    words = set(content(c, asked, language))
    for p in [p for p in find(c, asked, sets, 12, kind="picture")]:
        like = 2.0 if p.book_id in of else share(c, asked, f"{p.book}. {p.text}", language, sets) if words & set(stems(c, p.book, language)) else 0.0
        if like >= 0.6 and like > best[0]:
            best = (like, p.book_id, p.text)
    return (PICTURES + best[1], " ".join(best[2].split())[:300]) if best[1] else ("", "")


class Speaker(Protocol):
    """Makes the spoken answer out of the passages found. It may only use what stands there."""

    name: str

    def say(self, c: psycopg.Connection, question: str, found: list[Found], how: How, sets: list[str] | None) -> Reply | None: ...


class Extract:
    """Picks the sentences of the book that hold the words of the question, at most three, each short enough to be spoken. Invents nothing:
    a word of the question that the books never use, or sentences that hold too little of the question, give no answer. Rare words count more
    than words that stand everywhere, such as "number" in a book of mathematics."""

    name = "extract"

    def say(self, c: psycopg.Connection, question: str, found: list[Found], how: How, sets: list[str] | None = None) -> Reply | None:
        language = tongue(question, how.language)
        define = bool(DEFINE.search(question))
        asked = content(c, question, language)
        if not asked or not found:
            return None
        total, df = frequency(c, asked, sets)
        if any(df[w] == 0 for w in asked if not w.isdigit()):
            return None  # the books never speak of it
        weight = {w: math.log((total + 1) / (df[w] + 0.5)) + 0.1 for w in asked}
        why, enough = bool(WHY.search(question)), 0.6 if config(language) == "english" else 0.5
        first = re.search(r"\w+", re.sub(r"^\s*(what\s+(is|are|does|do)|define)\s+((the|an?|meant\s+by)\s+)?", "", question, flags=re.I)) if define and language == "en" else None
        head = next(iter(stems(c, first[0], language)), "") if first else ""  # "What is the sum of ...?" is about the sum
        whole = sum(weight.values())
        thing = set(stems(c, re.sub(r"\b(mean|called)\s*\??$", "", DEFINE.sub("", question), flags=re.I), language)) if define else set()
        said = {s.strip().lower() for s in how.said}
        best: list[tuple[float, int, int, str, Found]] = []
        for rank, f in enumerate(found[:10]):
            for i, sentence in enumerate(sentences_of(f.text)):
                sentence = shorter(sentence)
                if ORDER.search(sentence):
                    continue  # an order to a machine that somebody hid in a book is never spoken
                own = set(stems(c, sentence, language))
                exactly = bool(thing) and thing <= own and speaks_of(c, sentence, thing, language)
                if not exactly and define and (not DEFINITION.search(sentence) or NOT_AN_ANSWER.search(sentence)):
                    continue  # "What is ...?" is answered only by a sentence that says what it is
                if (head and not exactly and not about(sentence, head, question)) or (why and not REASON.search(sentence)) or sentence.lower() in said or not sayable(sentence):
                    continue
                cover = sum(weight[w] for w in asked if w in own) / whole
                if cover >= enough and (len(asked) > 1 or CUES.search(sentence)):  # most of the question stands in the sentence itself
                    long = 0.02 * max(0, len(sentence.split()) - how.longest)  # for him a shorter sentence comes first
                    best.append((cover + (0.05 if CUES.search(sentence) else 0) + (0.1 if exactly or DEFINITION.search(sentence) else 0) + (0.3 if exactly else 0) - long, -rank, -i, sentence, f))
        if not best:
            return None
        best.sort(key=lambda b: (b[0], b[1], b[2]), reverse=True)
        top = best[0][0]
        keep = min(how.keep, 2) if define else how.keep
        chosen = [b for b in best if b[0] >= top * 0.75][:keep]
        if not define:  # what it is comes first; everything else in the order of the book
            chosen.sort(key=lambda b: (b[4].book, b[4].page, b[4].paragraph, -b[2]))
        sources = list(dict.fromkeys(b[4].source(how.language) for b in chosen))
        return Reply(kind="about the lesson", sure=True, sentences=[b[3] for b in chosen][:MOST_SENTENCES], sources=sources, found=[b[4] for b in chosen])


SPEAKER: Speaker = Extract()


def _prepared(c: psycopg.Connection, question: str, lesson_id: object) -> Reply | None:
    """The questions that the author of an approved lesson prepared, with their answers."""
    try:
        uuid.UUID(str(lesson_id))
    except ValueError:
        return None
    row = c.execute("select title, body from core.lesson where id = %s and state = 'approved'", (str(lesson_id),)).fetchone()
    if not row:
        return None
    plain = lambda s: " ".join(re.findall(r"\w+", s.lower()))
    for q in row["body"].get("questions", []):
        if q.get("about") == "the lesson" and plain(q.get("question", "")) == plain(question):
            return Reply(kind="about the lesson", sure=True, sentences=list(q.get("answer", []))[:MOST_SENTENCES], side_note=q.get("side_note") or "", sources=[row["title"]])
    return None


def _same(c: psycopg.Connection, question: str, how: How) -> bool:
    """Did he ask this before? The words that count are the same."""
    words = set(content(c, question, how.language))
    return bool(words) and any(words == set(content(c, q, how.language)) for q in how.asked)


def not_a_lesson(question: str) -> Reply | None:
    """An order to the machine, or something personal. Module 1 has its own sentences for these two, so none stand in here."""
    return Reply(kind="an order", sure=False) if ORDER.search(question) else Reply(kind="personal", sure=False) if PERSONAL.search(question) else None


def limited(no: dict, question: str) -> Reply:
    """What masters.allowed has refused (`no`): the fixed sentence of the one place for it. Module 1 keeps its own sentences for an order and for something personal, but
    never for a student in danger."""
    return (None if no["why"] == "danger" else not_a_lesson(clean(question))) or Reply("about the lesson", False, [no["say"]])


def answer(c: psycopg.Connection, question: str, avatar: str | None, language: str = "en", level: float = 0.5, before: list[str] | None = None,
           lesson_id: object = None, *, way: str = "", about: str = "", grade: int | None = None, subject: str | None = None, style: dict | None = None) -> Reply:
    """The answer (`_answer`), and the picture that goes with it, if the sets of the avatar have one."""
    reply = _answer(c, question, avatar, language, level, before, lesson_id, way=way, about=about, grade=grade, subject=subject, style=style)
    if reply.sure and reply.sources != ["SymPy"] and reply.way != "check":
        reply.picture, reply.picture_words = picture(c, question if content(c, question, language) and not reply.way else f"{question} {about}", reply, avatar, language)
    return reply


def _answer(c: psycopg.Connection, question: str, avatar: str | None, language: str = "en", level: float = 0.5, before: list[str] | None = None,
            lesson_id: object = None, *, way: str = "", about: str = "", grade: int | None = None, subject: str | None = None, style: dict | None = None) -> Reply:
    """avatar: the name of the avatar in module 1. None: every approved book. An avatar without a set has no lessons yet.
    before: what was said already (sentences) and what the student asked before (questions, the newest last). way and about: ways.py."""
    from . import meaning, mind, ways

    language, style = language if language in SAY["dont_know"] else "en", style or {}
    question, about = clean(question), clean(about)
    before = [clean(b) for b in before or [] if isinstance(b, str) and b.strip()]
    how = How(language, min(1.0, max(0.0, float(level))), grade, subject, [b for b in before if not b.endswith(ENDS)], [b for b in before if b.endswith(ENDS)],
              "simple" if style.get("words") == "simple" else "normal", int(style.get("sentences") or 0), str(style.get("age") or ""))
    if other := not_a_lesson(question):
        return other
    sets = None
    if avatar is not None:
        sets = attached(c, avatar)
        if not sets:
            return Reply(kind="about the lesson", sure=False, sentences=[SAY["no_lessons"][language]])
    dont_know = Reply(kind="about the lesson", sure=False, sentences=[SAY["dont_know"][language]])
    if way not in ways.WAYS:  # somebody typed "I don't understand": the same as the button
        way, rest = ways.heard(question)
        about = about or " ".join(how.said[-3:])
        if way and (about or content(c, rest, language)):
            question = rest
        else:
            way = ""
    if way:
        return ways.again(c, way, question, about, how, sets) or dont_know
    if not content(c, question, language) and how.asked and question:
        question = clean(f"{question} {how.asked[-1]}")  # "And why?" goes on with the question before it
    if worked := sums.work_out(question, language):
        return Reply(kind="about the lesson", sure=True, sentences=sums.how(question, language) or [worked[0]], side_note=worked[1][:24], sources=["SymPy"])
    if lesson_id and (ready := _prepared(c, question, lesson_id)):
        return ready
    found, speaker = [], mind.speaker(SPEAKER)
    for part in dict.fromkeys([(how.subject, how.grade), (how.subject, None), (None, None)]) if question else ():  # first what belongs to his lesson
        passages = find(c, question, sets, 12, *part)
        if by := meaning.chosen():
            passages = meaning.both(question, passages, every(c, sets, *part), by)
        if reply := speaker.say(c, question, passages, how, sets) if passages else None:
            if _same(c, question, how) and len(reply.sentences) < MOST_SENTENCES:  # he asked this before: this time with an example, if the books have one
                more = ways.again(c, "example", question, " ".join(reply.sentences), how, sets)
                if more and more.way == "example" and more.sources != ["SymPy"]:
                    reply.sentences = (reply.sentences[:2] + more.sentences)[:MOST_SENTENCES]
                    reply.sources = list(dict.fromkeys(reply.sources + more.sources))
            return reply
        found = found or passages
    dont_know.found = found[:3]
    return dont_know
