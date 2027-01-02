"""What a student says to his teacher in Hindi, in Hindi and English mixed, in Hebrew or in Spanish, as the English that the rules of the talk know (L09 of docs/STRICT_INTERACTION.md).

Only to understand it: it is never spoken, never shown and never stored. The spelling comes from language.py (a copy of backend/uav_backend/language.py: that one knows the words of a talk, the table
here those of a class). For a whole question `question` puts the words into English, one by one, so that the lessons can be searched for it; its answer is the checked one, word for word.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import language

_END = r"(?: (?:na|ji|please|sir|maam|eitan|bhai|yaar|do|dijiye|sakte|sakti|hai|ho|hain|kya|karo|kijiye|bolo|boliye|batao|bataiye|samjhao|samjhaiye|se|toh|thoda|zara))*"
_LEAD = r"(?:(?:sir|eitan|please|arre|are|acha|accha|ok|okay|ji|nahi|haan|thoda|zara|ek baar|mujhe|kya aap|aap|suno|suniye|sorry) )*"
CLASS = tuple((re.compile(_LEAD + a + _END), b) for a, b in (
    (r"(?:ruko|ruk|rukiye|rukna|rukh|ruk jao|ruk jaiye|thehro|thahro|thehriye|ek (?:minute|min|second|sec)(?: ruko| ruk jao| rukiye)?|(?:ruko|rukiye) ek (?:minute|min|second|sec)|bas|bas karo|bas kar)", "wait"),
    (r"(?:phir se|fir se|dobara|dubara|ek baar aur|ek baar phir|wapas se)", "say that again"),
    (r"(?:dheere|dhire|dheere dheere|aaram se|slow|slowly|itna (?:fast|tez) (?:nahi|mat)|bahut (?:fast|tez))", "slower please"),
    (r"(?:(?:kuch |kuchh |abhi |abhi bhi |yeh |mujhe )*(?:samajh|samjh)(?: mein| me)? nahi (?:aa?ya+|aa?yi+|aa raha|aa rahi|aata|aa rha|aaya abhi)|(?:main )?nahi samjha|(?:main )?nahi samjhi|clear nahi|kya matlab|matlab kya|iska matlab|"
     r"kuch nahi samjha)", "i do not understand"),
    (r"(?:(?:main |mujhe )?(?:samajh gaya|samajh gayi|samajh aa gaya|samajh aaya|samajh gya|clear)|sahi hai|haan samajh gaya)", "i understand"),
    (r"(?:aage (?:badho|badhiye|chalo|chaliye|badhte|badhte hain|jao|jaiye)|chalo aage|chaliye|chalo|shuru karo|continue)", "go on"),
    (r"(?:yeh |woh )?(?:mujhe )?(?:pata|maloom|aata)", "i know this"),
    (r"(?:chhodo|chhod do|rehne do|chodo|jaane do)", "skip"),
    (r"(?:alvida|phir milenge|phir milte|kal milte|chalta hoon|chalti hoon|mujhe jaana|main chalta hoon|main chalti hoon)", "bye"),
))


def meant(text: str) -> str:
    """"Thoda dheere boliye" is "slower please". What is no such short word comes back as it was said, with its signs."""
    said = language.plain(text)
    if 0 < len(said.split()) <= 8:
        for pattern, english in CLASS:
            if pattern.fullmatch(said):
                return english
    english = language.meaning(text)
    return "wait" if english == "one moment please" else english


WORDS = dict(pair.split(":") for pair in """dono:both|taraf:sides|tarafon:sides|side:side|sides:sides|barabar:equal|pehla:first|pehle:first|doosra:second|doosre:second|teesra:third|agla:next|pichla:last|hum:we|main:i
|isko:it|ise:it|yeh:this|woh:that|yahan:here|aur:and|ya:or|nahi:not|bina:without|sirf:only|sab:all|ek:one|do:two|teen:three|char:four|chaar:four|paanch:five|panch:five|chhe:six|che:six|saat:seven|aath:eight|nau:nine|das:ten
|jawab:answer|sawaal:question|matlab:meaning|sankhya:number|ank:number|niyam:rule|tarazu:scale|galti:mistake|tareeka:way|shabd:word|hissa:part|udaharan:example|misaal:example""".replace("\n", "").split("|"))
VERBS = tuple((re.compile(rf"\b(?:{a})\b"), b) for a, b in (
    (r"(?:ghata|hata|nikal|kaat|minus kar|subtract kar)(?:te|ti|ta|ya|yi|ye|na|o|ein)?(?: hain| hai| diya| dete| do| raha| rahe)*", "take away"), (r"(?:jod|plus kar|add kar)(?:te|ti|ta|a|i|na|o|ein)?(?: hain| hai| diya| dete| do)*", "add"),
    (r"(?:guna|multiply) kar(?:te|ti|ta|na|o|ein)?(?: hain| hai)*", "multiply"), (r"(?:bhaag|divide) (?:kar|de)(?:te|ti|ta|na|o|ein)?(?: hain| hai)*", "divide"), (r"likh(?:te|ta|ti|a|i|na|o|ein)?(?: hain| hai| diya)*", "write"),
    (r"(?:check|jaanch) kar(?:te|ti|ta|na|o|ein|oon|un)?(?: hain| hai| sakte| hoon)*", "check"), (r"solve kar(?:te|ti|ta|na|o|ein|oon|un)?(?: hain| hai| sakte| hoon)*", "solve"), (r"(?:nikaal|nikal)(?:te|ta|ti|a|na|o)?(?: hain| hai)*", "find"),
    (r"(?:kar(?:te|ti|ta|na|o|ein|oon|un)|kiya)(?: hain| hai| padta| pad raha| raha| rahe| tha)*", "do")))
PLACE = {"pe": "on", "par": "on", "mein": "in", "se": "from", "ke": "of", "ki": "of", "ka": "of"}
EMPTY = frozenset("hai hain ho hoon tha thi the hota hoti hote ko ne to toh na ji sir please hi bhi kya kyun kaise kab kahan kaun zara yaar jaata jaati jaate gaya gayi raha rahi rahe".split())


def _letters(plain: str) -> str:
    """An ear for Hindi writes the x of the board "एक्स", often in one word with what follows, and "matlab" as it heard it."""
    return re.sub(r"\bmatala[bp]\b", "matlab", re.sub(r"\bek(?:s|as|sa)(?:\b|(?=k[aei]\b))", "x ", plain)).replace("x  ", "x ").strip()


def question(text: str) -> str:
    """"Dono sides pe kyun karte hain?" → "why do we do on both sides?". Only to look for an answer. What is no mixed question about the lesson comes back as `meant` has it."""
    t = re.sub(r"^(?:\w+ ){0,3}(?:samajh nahi (?:aaya|aa raha)|batao|bataiye|samjhao|samjhaiye) (?:ki )?(?=.*\b(?:kyun|kaise|kab|kahan|kya)\b)", "", _letters(language.plain(text)))
    if re.search(r"\b(?:ek )?(?:aur|doosra|dusra|naya) (?:example|udaharan|misaal|tareeka)\b", t):
        return "can you give me another example?"
    if m := re.search(r"^(?P<x>.+?) (?:ka|ki|ke) (?:matlab|meaning|arth)\b|^(?:matlab|meaning) kya (?:hai )?(?P<y>.+)", t):
        return f"what does {_english(m['x'] or m['y'])} mean?"
    asks = re.search(r"\b(kyun|kaise|kab|kahan)\b", t)
    if not asks:
        return meant(text)
    verb = next(((p, v) for p, v in VERBS if p.search(t)), None)
    rest = _english(verb[0].sub(" ", t, count=1) if verb else t)
    return " ".join(f"{dict(kyun='why', kaise='how', kab='when', kahan='where')[asks[1]]} {('do we ' + verb[1]) if verb else 'is' if rest else ''} {rest}".split()) + "?"


def _english(words: str) -> str:
    """Word for word. "sides pe" is "on sides": the small word comes before its noun, and before the "both" of it."""
    out: list[str] = []
    for w in words.split():
        if w in PLACE and out and out[-1] not in PLACE.values():
            at = len(out) - (2 if len(out) > 1 and out[-2] in ("both", "first", "second", "third", "next", "last", "one", "this") else 1)
            out.insert(at, PLACE[w])
        elif w not in EMPTY and w not in PLACE:
            out.append(WORDS.get(w, w))
    return " ".join(out)


# Words that lead on, in both languages: "mujhe yeh samajhna hai ki ..." is not over. With the English ones of turns.py
HANGING = frozenset("""aur lekin magar par phir toh ki kyunki agar jab tab jo jise jiska matlab yaani ya isliye taaki jaise jaisa jaisi ka ke ko se mein pe tak wala wali wale
main mera meri mere mujhe hum hamara yeh woh is us in un iska iski uska uski kuch ek do kya kyun kaise kab kahan kaun um uh hmm accha to ke liye liye saath baare bare""".split())

ONLY_HINDI = frozenset("aur lekin magar kyunki agar toh ki matlab yaani isliye taaki jaise mujhe jab".split())  # also behind an English half: "we got the order, lekin"
ASKS = frozenset("kya kyun kaise kab kahan kaun".split())  # at the end of a question it is whole: "both sides kyun"


def leads_on(text: str) -> bool:
    """The sentence ends in the air. "To", "is" and "do" are also English words: they count only in a line with Hindi in it."""
    w = language.plain(text).split()
    if not w or w[-1] in ASKS or meant(text) in ("i do not understand", "i know this"):
        return False
    return w[-1] in ONLY_HINDI or w[-1] in HANGING and language.kind(text).startswith("hi")


# ---------- Hebrew and Spanish: the same steps, with the words of class_words.json
_OF = {code: words for code, words in json.loads(Path(__file__).with_name("class_words.json").read_text("utf-8")).items() if code != "about"}
_SHORT = {code: [(re.compile(a), b) for a, b in w["short"]] for code, w in _OF.items()}
_WORDS = {code: dict(pair.split(":") for pair in w["words"].split("|")) for code, w in _OF.items()}
_VERBS = {code: [(re.compile(rf"(?:^| )(?:se |lo |la |los |las )?{a}(?= |$)"), b) for a, b in w["verbs"]] for code, w in _OF.items()}
_LEADS_ON = {code: frozenset(w["leads_on"].split()) for code, w in _OF.items()}
FOLLOWS = frozenset(x for w in _OF.values() for x in w["follows"].split())


def of(text: str, now: str = "en") -> str:
    """"he" or "es", or "" for every other language. `now`: the one of the talk, for a line that says nothing of itself ("No entiendo" is also Italian)."""
    code = language.kind(text)[:2] or now
    return code if code in _OF else ""


@lru_cache(512)
def read(text: str, now: str = "en") -> str:
    """A line in Hebrew or Spanish in plain English, only for the rules. Everything else comes back as it is."""
    if not (code := of(text, now)):
        return text
    said = language.plain(text)
    return next((english for pattern, english in _SHORT[code] if pattern.fullmatch(said)), "") or _in_class(said, code) or language.meaning(text, code)


def _in_class(said: str, code: str) -> str:
    """A question about the lesson: word for word, as `question` does it for Hindi. "" when it has no word of a class."""
    w = _OF[code]
    if re.search(w["example"], said):
        return "can you give me another example?"
    if (m := re.search(w["means"], said)) and (x := _class_words(m[1], code)):
        return f"what does {x} mean?"
    asks = next((a for a in w["asks"] if re.search(rf"(?:^| ){a}(?: |$)", said)), "")
    verb = next(((p, b) for p, b in _VERBS[code] if p.search(said)), None)
    if not asks or not verb:
        return ""
    rest = re.sub(rf"(?:^| ){asks}(?= |$)", " ", said, count=1)
    return " ".join(f"{w['asks'][asks]} do we {verb[1]} {_class_words(verb[0].sub(' ', rest, count=1), code, strict=False)}".split()) + "?"


def _class_words(words: str, code: str, strict: bool = True) -> str:
    """`strict`: "" as soon as one word is none of a class: then language.py reads the line."""
    w, out = _OF[code], []
    for phrase, english in w["phrases"].items():
        words = re.sub(rf"(?:^| ){phrase}(?= |$)", f" {english} ", words)
    for word in words.split():
        known = _one(word, code)
        if known is None and strict:
            return ""
        out.append(word if known is None else known)
    return " ".join(" ".join(out).split())


def _one(word: str, code: str) -> str | None:
    w = _OF[code]
    if word.isascii() and code == "he" or word.isdigit() or word in ("x", "y", "on", "from", "to", "both", "sides"):
        return word
    if word in _WORDS[code]:
        return _WORDS[code][word]
    if word in w["small"]:
        return w["small"][word]
    if word in w["empty"].split():
        return ""
    for letter in w["joined"]:  # "the", "in the", "from" are one letter before a Hebrew word
        if word.startswith(letter) and len(word) > 2 and (rest := _one(word[1:], code)):
            return f"{w['small'].get(letter, '')} {rest}".strip()
    return None


def unfinished(text: str, now: str = "en") -> bool:
    """`leads_on` for Hebrew and Spanish: "quiero saber sobre", "ani rotse lada'at al". A question word at the end of a question is no open end."""
    if not (code := of(text, now)) or text.rstrip().endswith(("?", "!")):
        return False
    said = language.plain(text)
    if said in FOLLOWS or any(p.fullmatch(said) for p, _ in _SHORT[code]) or re.search(rf"(?:^| )(?:{_OF[code]['whole']})$", said):
        return False
    return said.split()[-1:] != [] and said.split()[-1] in _LEADS_ON[code]


_NAME = re.compile(r"(?:^| )(?:קוראים לי|השם שלי(?: הוא)?|שמי) ([\u05d0-\u05ea]{2,})|^(?:אני )?([\u05d0-\u05ea]{2,})$")


def name(text: str, asked: bool = False) -> str:
    """A name in Hebrew letters. One word alone is a name only after "What is your name?"."""
    m = _NAME.search(language.plain(text))
    return "" if not m else m[1] or (m[2] if asked and not any(p.fullmatch(m[2]) for p, _ in _SHORT["he"]) and m[2] not in FOLLOWS | {"לא", "שלום", "היי", "תודה"} else "")
