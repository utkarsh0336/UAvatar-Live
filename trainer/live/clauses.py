"""What each part of a sentence means for the face of the listener, while the person is still speaking (docs/STRICT_INTERACTION.md, docs/REACTIONS.md). Only with UAV_INTERACTION.

"We got the order, but delivery is a problem": a small smile at the order, an attentive look at the problem, before the sentence is over. Often nothing at all.
The words come from an ear that guesses and corrects itself: no commas, half words, words that change. So a part is answered only when it is clear enough, and taken back when a
correction makes it wrong. Fixed rules on the words; tone only makes a reaction stronger or weaker. In doubt a calm face. Nothing here is kept, logged or sent as text.

Only the standard library and clause_rules.json beside it, so that the teacher can take both files as they are. frontend/src/session/clauses.js is the same in JavaScript: whoever
changes one of them changes both. The cases in docs/reactions/cases-live.json hold them equal, number for number.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("clause_rules.json").read_text("utf-8"))
RATE = 16000
MOST_WORDS = 120  # of a line: what was said a minute ago has been answered
_MARKS = ".?!\u0964\u2026,;:\u2013\u2014"
_TOKEN = re.compile("\u00bf|[0-9]+(?:[.,:][0-9]+)*|[0-9A-Za-z'\u2019\u00c0-\u024f\u0590-\u06ff\u0900-\u0963\u0966-\u097f\u200c\u200d]+|[.?!\u0964\u2026,;:\u2013\u2014]")
_LOOSE = str.maketrans({"\u2019": "'", "\u093c": None, "\u200c": None, "\u200d": None, "\u0901": "\u0902"})
BAD, GOOD = ("grave", "trouble", "feels"), ("good", "warm", "eased")
HITS = ("insult", "grave", "denied", "irony", "eased", "trouble", "feels", "good", "glad", "warm", "likes", "surprise", "against")  # of two that begin at the same word the first one counts
WAITS = {"glad": "good", "likes": "warm"}  # what he thinks of something, not what has happened: "I like the board" often goes on with "but it is too expensive"
LANGUAGES = ("en", "hi", "he", "es")  # as in language.py; a test holds the two equal
NEWS = (*BAD, *GOOD, "surprise", "insult")  # a turn of mood; the rest are small signs of listening
MOODS = ("warm_smile", "focused", "soft_concern", "firm")  # one takes the place of the other
LARGE = ("nod", "head_tilt", "brief_surprise")
LONG_AGO = -1e9


@lru_cache(None)
def _talk(language: str) -> dict:
    table = RULES[language].get("talk")
    if not table:
        return {}
    ends = "|".join(w for w in RULES[language]["sets"]["hangs"] if w not in table["not_open"])
    return {name: re.compile(" (?:" + (table["before"] if "stop" in name else "") + "(?:" + "|".join(table[name]) + ")" + (f"|.* (?:{ends}) $" if name == "open" else "") + ")" + ("(?= |$)" if name in ("stop", "bye", "whole") else ""))
            for name in ("stop", "only_stop", "listening", "bye", "whole", "open")}


def talk(text: str, language: str) -> frozenset:
    """What a line of Hebrew or Spanish is for the course of the talk: "stop" (it begins with a word that stops him), "only_stop" (and says no more), "listening" ("sí", "vale": he goes on), "bye", "whole" (nothing more is to come),
    "open" (it stops in the air: "quiero saber sobre ..."). Several can be true: "sí" is "listening" and "whole". The same for English and Hindi stands in interaction.py and patience.py and stays there: for them this is empty."""
    said = [w for x in _TOKEN.findall(text) if (w := _bare(_loose(x))) and w not in _MARKS + "\u00bf"]
    if not said or not _talk(language):
        return frozenset()
    found, end = {name for name, rule in _talk(language).items() if rule.match(f" {' '.join(said)} ")}, text.rstrip()
    if len(said) > 1 and (end[-1] in "\u2026,;:\u2013\u2014-" or end.endswith("...")):
        found.add("open")  # the ear heard that the voice stays up
    if end.endswith("?"):
        found = found - {"open"} | {"whole"}
    return frozenset(found - ({"open", "whole"} if "only_stop" in found else {"open"} if "listening" in found else {"whole"} if "open" in found else set()))


class Luck:
    """Chance from a seed, the same numbers in Python and in JavaScript (mulberry32)."""

    def __init__(self, seed):
        self.state = 2166136261
        for c in str(seed):
            self.state = (self.state ^ ord(c)) * 16777619 & 0xFFFFFFFF

    def __call__(self) -> float:
        self.state = s = self.state + 0x6D2B79F5 & 0xFFFFFFFF
        t = (s ^ s >> 15) * (1 | s) & 0xFFFFFFFF
        t ^= t + ((t ^ t >> 7) * (61 | t) & 0xFFFFFFFF) & 0xFFFFFFFF
        return ((t ^ t >> 14) & 0xFFFFFFFF) / 4294967296

    def choose(self, ways: list[tuple[str, float]]) -> str:
        left = self() * sum(w for _, w in ways)
        for name, w in ways:
            left -= w
            if left < 0:
                return name
        return ways[-1][0]


@dataclass
class Clause:
    start: int  # its first word
    end: int  # the word after its last one
    kind: str  # a key of RULES["plans"]
    lead: str = ""  # how it hangs on the one before: but, and, so, because, comma, mark; sense: only its meaning begins anew
    hit: tuple[int, int] | None = None  # the words that tell its mood
    waits: bool = False  # only an opinion so far: it may go on with "... but it is too expensive"


def _loose(token: str) -> str:
    return unicodedata.normalize("NFC", token).translate(_LOOSE).lower().strip("'")


def _bare(token: str) -> str:
    """Without Spanish accents and Hebrew vowel points."""
    return unicodedata.normalize("NFC", re.sub("[\u0300-\u036f\u0591-\u05c7]", "", unicodedata.normalize("NFD", token)))


class _Rules:
    """Everything of clause_rules.json for some languages, ready to search. Patterns work on words with one blank between them and never on letters, so that Python and JavaScript agree."""

    def __init__(self, languages: tuple[str, ...]):
        parts = [RULES[x] for x in languages if x in RULES]
        lists = {k: "|".join(v) for p in parts for k, v in p["lists"].items()}

        def full(p: str) -> str:
            while re.search("<[a-z_]+>", p):
                p = re.sub("<([a-z_]+)>", lambda m: "(?:" + lists[m[1]] + ")", p)
            return p
        names = dict.fromkeys(n for p in parts for n in p["patterns"])
        self.search = {name: re.compile(" (?:" + "|".join(full(x) for p in parts for x in p["patterns"].get(name, ())) + ")(?= )") for name in names}
        self.word = {_loose(said): to for p in parts for to, all_ in p["words"].items() for said in all_}
        self.letters = str.maketrans({k: v for p in parts for k, v in p.get("alike", {}).items()})
        self.alike: dict[str, str] = {}  # Hindi letters that an ear takes for each other: "थीक", "दिलिवरी". Only where the exact word is not known, and never for very short ones
        for said, to in self.word.items():
            if not said.isascii() and len(said) > 2:
                self.alike.setdefault(said.translate(self.letters), to)
        self.prefixes = {k: v for p in parts for k, v in p.get("prefixes", {}).items()}  # Hebrew writes "and", "that", "the", "in" and "to" together with the next word
        self.stems = frozenset(w for p in parts if "prefixes" in p for w in re.findall("[\u05d0-\u05ea]+", json.dumps([p[k] for k in ("words", "sets", "cuts", "lists", "patterns")], ensure_ascii=False)))
        self.glued = [x for p in parts for x in p.get("glued", ())]
        self.near = {k: v for p in parts for k, v in p.get("near_hindi", {}).items()}
        self.sets = {n: frozenset(w for p in parts for w in p["sets"].get(n, ())) for n in dict.fromkeys(n for p in parts for n in p["sets"])}
        self.junk = [x.split() for p in parts for x in p.get("junk", ())]
        cuts = [(c["say"].split(), c["as"], c.get("after"), c.get("before")) for p in parts for c in p["cuts"]]
        self.cuts = sorted(cuts, key=lambda c: -len(c[0]))

    def spelled(self, token: str) -> str:
        """One spelling for a word, or for two that were written as one ("milgaya")."""
        known = self.word.get(token)  # with its accents: in Spanish "sí" is yes and "si" is if
        if known:
            return known
        token = _bare(token)
        known = self.word.get(token) or self.alike.get(token.translate(self.letters))
        if known:
            return known
        end = next((x for x in self.glued if token.endswith(x) and len(token) > len(x) + 1), "")
        if end:
            return f"{self.spelled(token[:-len(end)])} {self.spelled(end)}"
        if token in self.stems:
            return token
        for n in (1, 2):
            if len(token) - n < (2 if n == 1 and token[:1] == "\u05d4" else 3) or token[n - 1] not in self.prefixes:
                break
            if token[n:] in self.stems:
                return " ".join([*(self.prefixes[x] for x in token[:n]), self.word.get(token[n:], token[n:])])
        return token


@lru_cache(8)
def _rules(languages: tuple[str, ...]) -> _Rules:
    return _Rules(languages)


def words(text: str, rules: _Rules) -> tuple[list[str], list[str], list[int]]:
    """The words in one spelling, the mark after each, and where each ends in the text."""
    out, marks, ends = [], [], []
    for m in _TOKEN.finditer(text):
        token = m[0]
        if token in _MARKS:
            if out and marks[-1] not in (".", "?"):
                marks[-1] = "?" if token == "?" else "." if token in "!.\u0964" else ","
            continue
        token = _loose(token)
        for w in rules.spelled(token).split():
            if w in rules.sets["fillers"] or out and w == out[-1] and not marks[-1] and not w[0].isdigit():
                if out:
                    ends[-1] = m.end()
                continue
            out.append(w)
            marks.append("")
            ends.append(m.end())
    if rules.near:
        sure = [w in rules.sets["sure"] for w in out]
        for i, w in enumerate(out):  # "delivery me problem hai": not the English "me"
            if w in rules.near and any(sure[max(0, i - 3):i + 4]) and not (i and out[i - 1] in rules.sets["english"]):
                out[i], sure[i] = rules.near[w], True
    for junk in rules.junk:  # what this ear writes when it has no idea yet: nothing from there on counts
        for i in range(len(out) - len(junk) + 1):
            if out[i:i + len(junk)] == junk:
                out, marks, ends = out[:i], marks[:i], ends[:i]
                break
    return out, marks, ends


def parse(text: str, languages: tuple[str, ...] = LANGUAGES, person: str = "caller") -> tuple[list[Clause], list[str], list[int]]:
    """The parts of what was said so far, its words, and where each word ends in the text."""
    rules = _rules(tuple(languages))
    said, marks, ends = words(text, rules)
    said, marks, ends = said[-MOST_WORDS:], marks[-MOST_WORDS:], ends[-MOST_WORDS:]
    pieces, at, lead, i = [], 0, "", 0
    while i < len(said):
        for cut, kind, after, before in rules.cuts:
            n = len(cut)
            if said[i:i + n] == cut and (not after or i and said[i - 1] in rules.sets[after]) and (not before or i + n < len(said) and said[i + n] in rules.sets[before]):
                if i > at:
                    pieces.append((at, i, lead))
                at, lead, i = i, kind, i + n - 1
                break
        if marks[i] and i + 1 < len(said):
            pieces.append((at, i + 1, lead))
            at, lead = i + 1, "comma" if marks[i] == "," else "mark"
        i += 1
    if at < len(said):
        pieces.append((at, len(said), lead))
    out: list[Clause] = []
    carry = {"supposed": False, "quoted": False, "irony": False}
    for a, b, lead in pieces:
        if lead in ("mark", "but"):
            carry["supposed"] = carry["quoted"] = False
        out += _read(rules, said, marks, a, b, lead, carry, person)
    return out, said, ends


def _read(rules: _Rules, said: list[str], marks: list[str], a: int, b: int, lead: str, carry: dict, person: str) -> list[Clause]:
    t = _masked(rules, " " + " ".join(said[a:b]) + " ")
    starts, at = [], 0
    for w in t.split():
        starts.append(at)
        at += len(w) + 1
    starts.append(at)

    def spot(name: str, at: int = 0) -> tuple[int, int] | None:
        m = rules.search[name].search(t, at) if name in rules.search else None
        return (a + t.count(" ", 0, m.start()), a + t.count(" ", 0, m.end())) if m else None

    far = 10**6
    first = {n: (spot(n) or (far,))[0] for n in ("supposed", "quoted", "doubt", "maybe", "unreal", "though", "asks_if", "asks_why", "asks")}
    if first["asks_if"] != a:
        first["asks_if"] = far  # "is it ..." asks only at the beginning
    marked = marks[b - 1] == "?"
    hits = []
    for name in HITS:
        found = spot(name)
        while found:
            hits.append((found[0], HITS.index(name), name, found[1]))
            found = spot(name, starts[found[1] - a])
    hits.sort()
    kept: list[tuple[int, int, str, bool]] = []
    for s, _, name, e in hits:
        one = (s, e, WAITS.get(name, name), name in WAITS)
        if kept and s < kept[-1][1]:
            if kept[-1][2] in GOOD and name in BAD:
                kept[-1] = one
            continue
        kept.append(one)
    kept = [k for k in kept if not (k[2] in ("good", "warm") and k[1] < b and (said[k[1]] in rules.sets["spoils"] or k[2] == "warm" and (said[k[1]] in rules.sets["thanks_for"] or said[k[0]] == "thanks" and k[0] and said[k[1]] in rules.sets["subjects"])))]  # "my colleague thanks we got": he "thinks"
    if not kept and (whole := spot("praise")) == (a, b):
        kept = [(a, b, "warm", True)]
    out: list[Clause] = []
    for s, e, name, waits in kept:
        asks = first["asks"] < s or first["asks_if"] < far or e < b and said[e] in rules.sets["asks_after"] or marked and not s < first["asks"] < far
        supposed, quoted = first["supposed"] < s or carry["supposed"], first["quoted"] < s or carry["quoted"]
        kind = name
        if name == "irony":
            carry["irony"] = True
        elif name == "warm" and s and said[s - 1] in rules.sets["refuses"]:
            kind = "denied"  # "no, thank you"
        elif name in BAD:
            if supposed:
                kind = "supposed"
            elif asks and first["asks_why"] == far and not (first["asks"] < s and first["asks_if"] == far and (said[s] in rules.sets["subjects"] or said[s - 1] in rules.sets["subjects"])):
                kind = "question"  # but "can you help me my delivery is late" is a trouble
            elif quoted and name != "grave":
                kind = "quoted"
            elif first["doubt"] < far and name != "grave":
                kind = "doubt"
            elif name == "feels" and person == "student":
                kind = "tell"  # nothing about the feelings of a student
        elif name in GOOD:
            after = spot("unreal_after", starts[e - a])
            if supposed:
                kind = "supposed"
            elif asks or first["asks_why"] < s:
                kind = "question"
            elif quoted:
                kind = "quoted"
            elif first["doubt"] < far or first["maybe"] < s or first["unreal"] < s or after and after[0] == e:
                kind = "doubt"
            elif first["though"] < s:
                kind = "tell"
            elif carry["irony"]:
                kind = "irony"
        if out and out[-1].kind == kind:
            continue  # the same again in one breath
        if out:
            out[-1].end = s
        out.append(Clause(s if out else a, b, kind, "sense" if out else lead, (s, e), waits))
    if first["supposed"] < far:
        carry["supposed"] = True
    if first["quoted"] < far:
        carry["quoted"] = True
    if not out:
        asks = marked or min(first["asks"], first["asks_if"], first["asks_why"]) < far
        out.append(Clause(a, b, "dictates" if spot("dictates") else "supposed" if carry["supposed"] else "question" if asks else "tell", lead))
    return out


def _masked(rules: _Rules, t: str) -> str:
    """Words of trouble that only name a product, a paper or an exercise are taken out: "pain relief", "the complaint form"."""
    return rules.search["masks"].sub(lambda m: " x" * m[0].count(" "), t)


def _family(kind: str) -> str:
    return "good" if kind in GOOD else "bad" if kind in BAD else kind


def _half_up(x: float) -> int:
    return math.floor(x + .5)


class Line:
    """Of one person in one call. `at` is always a sample of his sound, counted from the start of the call. The same guesses with the same seed give the same reactions.
    It has no lock: one thread at a time."""

    def __init__(self, seed, languages=LANGUAGES, *, session_id: str = "", person: str = "caller", rate: int = RATE):
        self.luck, self.languages, self.session_id, self.person, self.rate = Luck(seed), tuple(languages), session_id or str(seed)[:64], person, rate
        self.line = self.turn_id = 0
        self.over = True
        # what goes on over the lines
        self.shown: list[tuple[str, float]] = []  # the last reactions and when they began, without `still`
        self.times: list[float] = []  # when, in the last minute
        self.small: list[float] = []  # the small signs of them
        self.moves = 0  # small signs since he was last still
        self.light = 0.0  # the last mood was only the light look after "but": so long it lasts
        self.free_at = self.large_until = self.mood_at = LONG_AGO
        self.grave = self.bad = 0  # so many lines are still calmer
        self.told: list[tuple[str, frozenset]] = []  # news that was told already
        self.kept = (0, 0, [])  # the three of them as they were before this line
        self._fresh()

    def _fresh(self) -> None:
        self.rev, self.clause_id, self.at, self.tone = 0, -1, 0, None
        self.parts: list[Clause] = []
        self.said: list[str] = []
        self.sure_to = self.ear_sure = 0  # so many of its words are sure: in all, and by what the ear said itself
        self.grew = 0  # the sample at which the words changed last
        self.signed = 0  # up to this word the small signs are dealt with
        self.seen: dict[str, int] = {}  # the news in the guess before, and since which sample it is there
        self.done: list[tuple[str, int, str]] = []  # what was answered: its family, its word and its kind
        self.last: dict | None = None  # the mood that is on the face because of this line
        self.settled = False  # the last ear has read it

    # ---------- what the call tells
    def begins(self, line: int, turn_id: int, at: int = 0) -> None:
        """He begins to speak. `line` from 1; `turn_id`: the number that the next answer will get."""
        self._remember()
        self.kept = (self.grave, self.bad, self.told)
        self._fresh()
        self.line, self.turn_id, self.at, self.over = line, turn_id, at, False

    def heard(self, text: str, stable: int | None, at: int, tone=None) -> list[dict]:
        """A new guess of everything he has said in this line, heard up to sample `at`. `stable`: so many characters at its beginning are sure; None: not known."""
        if self.over:
            self.begins(self.line + 1, self.turn_id + 1, at)
        return self._look(text, stable, at, tone, "")

    def pause(self, at: int) -> list[dict]:
        """He is silent for a moment. Perhaps he only thinks."""
        return [] if self.over else self._close(at, "pause")

    def goes_on(self, at: int) -> list[dict]:
        self.at = max(self.at, at)
        return []

    def settles(self, text: str, at: int, tone=None) -> list[dict]:
        """The last ear has read the line, so these words are sure. What was not answered yet is answered now. He may still go on with the same line, and it may have ended already."""
        if not self.line:
            self.begins(1, self.turn_id + 1, at)
        self.settled = True
        out = self._look(text, len(text), at, tone, "end")
        if self.over:
            self._remember()
        return out

    def ends(self, at: int, text: str | None = None) -> list[dict]:
        if self.over:
            return []
        out = self.settles(text, at) if text is not None else self._close(at, "end")
        self._remember()
        self.over = True
        return out

    def dropped(self) -> list[dict]:
        """It was no line of his: noise, an echo. What he showed for it goes, and nothing of it is remembered."""
        last, self.last = self.last, None
        self.grave, self.bad, self.told = self.kept
        self.said, self.parts, self.over = [], [], True
        return [self._off(last["id"])] if last and self.at < last["until"] * self.rate else []

    # ---------- what it means
    def _look(self, text: str, stable: int | None, at: int, tone, why: str) -> list[dict]:
        before = self.said
        self.parts, self.said, ends = parse(text, self.languages, self.person)
        self.rev, self.at, self.tone = self.rev + 1, max(self.at, at), tone
        if self.said != before:
            self.grew = self.at
        same = 0
        while same < min(len(self.said), len(before)) and self.said[same] == before[same]:
            same += 1
        self.ear_sure = sum(1 for e in ends if e <= stable) if stable is not None else 0
        self.sure_to = max(same, self.ear_sure)
        return self._take_back() + self._answer(why)

    def _close(self, at: int, why: str) -> list[dict]:
        self.at, self.sure_to = max(self.at, at), len(self.said)
        return self._answer(why)

    def _take_back(self) -> list[dict]:
        """Does what is on his face still belong to what was said?"""
        last = self.last
        if not last or self.at >= last["until"] * self.rate or len(self.said) < last["hit"][1]:
            return []  # it is over, or the ear has only lost the end for a moment
        for c in self.parts:
            if c.hit and abs(c.hit[0] - last["hit"][0]) <= 3 and _family(c.kind) == last["family"]:
                last["hit"] = c.hit
                return []
            if last["family"] == "but" and c.lead == "but" and abs(c.start - last["hit"][0]) <= 3:
                return []
        return self._let_go()

    def _let_go(self) -> list[dict]:
        last, self.last = self.last, None
        self.free_at = LONG_AGO
        return [self._off(last["id"])]

    def _off(self, clause: int) -> dict:
        return {"type": "reaction_off", "session_id": self.session_id, "line": self.line, "from_clause": clause}

    def _answer(self, why: str) -> list[dict]:
        news, bad, before, self.seen = None, False, self.seen, {}
        for i, c in enumerate(self.parts):
            if c.kind in NEWS:
                name = c.kind + ":" + " ".join(self.said[c.hit[0]:c.hit[1]])
                self.seen[name] = before.get(name, self.at)
                if not self._answered(_family(c.kind), c.hit[0], c.kind) and self._clear(i, c, name in before or c.hit[1] <= self.sure_to, self.at - self.seen[name], why):
                    news = (c, bad)  # the newest one counts: for the others it is too late
            bad = bad or c.kind in BAD
        if news:
            return self._news(*news)
        c, t = self.parts[-1] if self.parts else None, self.at / self.rate
        if (c and c.lead == "but" and not c.hit and len(self.said) - c.start >= 2 and len(self.parts) > 1 and self.parts[-2].kind in ("good", "warm") and not self._answered("but", c.start)
                and self._may("focused", t, light=True) and not self._enough("focused", t)):
            # After good news "but" says already that something follows that needs an ear. What it is, nobody knows yet: only an attentive look
            return self._show(c, "but", (c.start, c.start + 1), "focused", RULES["much"]["but"], "words")
        return self._sign(why)

    def _answered(self, family: str, word: int, kind: str = "") -> bool:
        return any(f == family and abs(w - word) <= 3 and (kind != "grave" or k == "grave") for f, w, k in self.done)  # "I could not come, my mother is ill": that is more

    def _clear(self, i: int, c: Clause, agreed: bool, stood: int, why: str) -> bool:
        """Is the sense clear, or can the next word still turn it round? A trouble is taken with the guess that brings it: a look that listens is never far wrong. A smile can be."""
        rules, beyond = _rules(self.languages), len(self.said) - c.hit[1]
        if c.kind in BAD:  # only "no llegó ..." waits a moment: "... tarde" makes it good
            return bool(why) or beyond > 0 or self.said[-1] not in rules.sets["opens"] or c.hit[1] <= self.ear_sure or stood >= RULES["limits"]["open_end_s"] * self.rate
        if c.kind in GOOD and any(x.kind in BAD or x.kind == "irony" for x in self.parts[i + 1:]):
            return False  # after the trouble a smile comes too late, also when the line is over
        if c.waits and any(x.lead == "but" for x in self.parts[i + 1:]):
            return False  # praise that has a "but" is no praise
        if why == "end":
            return True
        if c.kind == "insult":
            return agreed or beyond >= 1 or why == "pause"
        rises = self.tone is not None and self.tone.rising is not None and self.tone.rising > .5  # "order mil gaya ...": perhaps he asks
        if c.waits:  # only when the thought is over and no "but" follows: another sentence has begun, or nothing more has come for a moment
            after = self.parts[i + 1] if i + 1 < len(self.parts) else None
            return not rises and (after.lead in ("mark", "so", "because") and len(self.said) - after.start >= 2 if after else self.at - self.grew >= RULES["limits"]["praise_s"] * self.rate)
        if not beyond:
            return (why == "pause" or c.hit[1] <= self.ear_sure or stood >= RULES["limits"]["open_end_s"] * self.rate) and not rises  # the next word may be on its way: "we got the order ... late"
        return why == "pause" or beyond >= 2 or self.said[c.hit[1]] in rules.sets["links"] or c.hit[1] < self.sure_to

    def _news(self, c: Clause, bad: bool) -> list[dict]:
        kind, family, much, t = c.kind, _family(c.kind), RULES["much"].get(c.kind, .3), self.at / self.rate
        core = self._core(c)
        again = len(core) >= 2 and any(f == family and len(w) >= 2 and len(core & w) >= .75 * min(len(core), len(w)) for f, w in self.told)
        if kind in GOOD:
            if bad or self.grave or self.bad and kind != "good":
                kind = "calm" if kind == "warm" else "eased"  # no smile while the trouble is still in the air
            elif again or self.tone and self.tone.pitch < -.5 and self.tone.loud < -.2:
                kind = "good_again"  # old news, or he says it without joy
            elif self.bad:
                much *= .6
            if kind == "warm" and c.waits:
                kind = "praise"  # it has waited for its smile, so it gets one
        elif kind == "surprise" and (self.grave or self.bad or bad):
            kind = "calm"
        elif kind in BAD and again:
            kind += "_again"
        off = self._let_go() if family == "good" and self.last and self.last["family"] in ("bad", "but") and self.at < self.last["until"] * self.rate else []  # it is solved: the brows come down
        reaction = self._pick(kind, t) or (self._pick(kind + "_again", t) if kind + "_again" in RULES["plans"] else "")
        if not reaction or not (kind == "grave" and reaction in MOODS) and self._enough(reaction, t):  # an illness or a death is never one too many
            self.done.append((family, c.hit[0], c.kind))
            return off
        return off + self._show(c, family, c.hit, reaction, much if reaction in MOODS else RULES["much"]["sign"], "words")

    def _enough(self, reaction: str, t: float) -> bool:
        """So many in the last minute that one more would look busy?"""
        self.small, self.times = [x for x in self.small if x > t - 60], [x for x in self.times if x > t - 60]
        return reaction != "still" and len(self.times) >= RULES["limits"]["all_a_minute"] or reaction not in (*MOODS, "still") and len(self.small) >= RULES["limits"]["signs_a_minute"]

    def _pick(self, kind: str, t: float) -> str:
        """Something that fits and was not the last one. "": nothing is left."""
        ways = [(r, w) for r, w in RULES["plans"][kind].items() if self._may(r, t)]
        return self.luck.choose(ways) if ways else ""

    def _may(self, reaction: str, t: float, light: bool = False) -> bool:
        """No large movement into another one, and nothing twice in a row; a mood again after a while, and a full look after the light one of "but" as soon as that has gone."""
        last, when = self.shown[-1] if self.shown else ("", LONG_AGO)
        return not (reaction in LARGE and t < self.large_until) and not (reaction == last and (reaction not in MOODS or t - when < (not light and self.light or RULES["limits"]["same_mood_s"])))

    def _sign(self, why: str) -> list[dict]:
        """The small signs of somebody who listens, at the end of a thought. Often it is `still`, and that is a choice too."""
        limits, n, t = RULES["limits"], len(self.said), self.at / self.rate
        if not self.parts:
            return []
        c = self.parts[-1]
        if why or n - self.signed >= limits["long_thought"]:
            upto, of = n, c
        elif len(self.parts) > 1 and n - c.start >= 2 and c.lead not in ("comma", "sense"):
            upto, of = c.start, self.parts[-2]
        else:
            return []
        if upto - self.signed < (1 if why else limits["thought"]):
            return []
        self.signed = upto
        kind = "unfinished" if why and self.said[-1] in _rules(self.languages).sets["hangs"] else "tell" if of.waits and not self._answered("good", of.hit[0]) else of.kind  # praise gets its nod at once, the smile comes later
        if kind in NEWS or t < self.free_at or self._enough("nod", t):
            return []  # it has had its answer, or he has just moved
        if (self.grave or self.bad or any(x.kind in BAD for x in self.parts)) and kind in ("tell", "question", "denied", "against"):
            kind = "calm"
        reaction = "still" if self.moves >= limits["signs_in_a_row"] else self._pick(kind, t) or "still"
        self.moves = 0 if reaction == "still" else self.moves + 1
        return self._show(of, "sign", (of.start, of.end), reaction, RULES["much"]["sign"], "pause" if why == "pause" else "words")

    def _show(self, c: Clause, family: str, hit: tuple[int, int], reaction: str, much: float, source: str) -> list[dict]:
        limits, mood = RULES["limits"], reaction in MOODS
        begin = self.at / self.rate + .03 + .05 * self.luck()
        if mood:
            begin = max(begin, self.mood_at + limits["mood_gap_s"])  # the smile before it is seen for a moment
        attack, hold, release = (_half_up(ms * (.9 + .2 * self.luck())) for ms in RULES["times"][reaction])
        much = min(1, max(.05, much * self._louder(reaction) * (.9 + .2 * self.luck())))
        self.clause_id = max(self.clause_id + 1, self.parts.index(c))
        self.done.append((family, hit[0], c.kind))
        took = (attack + hold + release) / 1000
        if mood:
            self.last, self.mood_at = {"id": self.clause_id, "hit": hit, "family": family, "until": begin + took}, begin
            self.free_at = begin + limits["rest_after_mood_s"]
            self.light = took if family == "but" else 0.0
        else:
            self.free_at = begin + (attack + release) / 1000 + limits["rest_s"] * (1 + self.luck())
        if reaction in LARGE:
            self.large_until = begin + took
        if reaction != "still":
            self.shown = [*self.shown[-5:], (reaction, begin)]
            self.times.append(begin)
            if not mood:
                self.small.append(begin)
        return [{"type": "reaction", "v": 1, "session_id": self.session_id, "turn_id": self.turn_id, "clause_id": self.clause_id, "phase": "listening", "reaction": reaction,
                 "emotion": RULES["manner"].get(reaction, "neutral"), "intensity": _half_up(much * 100) / 100, "attack_ms": attack, "hold_ms": hold, "release_ms": release,
                 "clock": "input", "offset_samples": _half_up(begin * self.rate), "sample_rate": self.rate, "expires_ms": 1500 if mood else 1000,
                 "confidence": .85 if hit[1] <= self.sure_to else .6, "source": source, "line": self.line, "rev": self.rev, "stable": self.at}]

    def _louder(self, reaction: str) -> float:
        """Tone makes a mood a little stronger or weaker. It never makes one."""
        tone = self.tone
        if not tone:
            return 1
        x = .2 * tone.pitch + .15 * tone.loud if reaction == "warm_smile" else -.15 * tone.pitch - .1 * tone.pace + .1 * abs(tone.loud) if reaction in MOODS else 0
        return min(1.3, max(.7, 1 + x))

    def _core(self, c: Clause) -> frozenset:
        return frozenset(w for w in self.said[c.start:c.end] if w not in _rules(self.languages).sets["little"])

    def _remember(self) -> None:
        """A line is over: what of it counts for the next ones."""
        if not self.said:
            return
        self.grave, self.bad, self.told = self.kept
        kinds, calm = {c.kind for c in self.parts}, RULES["limits"]["calm_lines"]
        self.grave = calm if kinds & {"grave", "feels"} else max(0, self.grave - 1)
        self.bad = calm if kinds & set(BAD) else max(0, self.bad - 1)
        self.told = [*self.told, *((_family(c.kind), self._core(c)) for c in self.parts if c.kind in ("good", *BAD))][-8:]
