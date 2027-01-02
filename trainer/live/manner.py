"""How an avatar talks with somebody about his own things: what he wants to reach, what may be in the way, and one useful next step (docs/STRICT_INTERACTION.md, P01 to P10).

Plain text in, a decision out. Fixed rules, no language model, nothing of a call or a company in it, and nothing is stored: the state of ONE talk is one frozen value (`Talk`).
Every line gives back a new one, so a line that nobody was answered to is taken back by keeping the old one. Only the last words of the ear come here, never a guess.

  step(talk, text, ...)      the answer to a line, or None when it is not about his own things (then the company's answers or the language model speak)
  fallback(talk, ...)        a short answer when a line was not understood and no language model is there
  brief(talk, ...)           what the language model is told of the talk, when it is asked anyway
  fits(talk, sentence)       may this sentence of the language model be said in this talk?

What he says counts, and nothing else: a possible reason (`maybe`) is asked for and never said as known, praise names what he told, a correction counts at once and takes away what it
contradicts, there is at most one question, and "no", "not now", "only listen", "stop asking" hold for the rest of the talk.
The sentences stand in manner.json. Sofia uses this file; the teacher holds a copy of the three files, and a test holds them equal.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from .language import danger, latin, plain, tidy, turned

SAY = json.loads((Path(__file__).parent / "manner.json").read_text("utf-8"))
_TU = SAY.get("tu", {})  # the same Spanish sentence with "tú"
MOST_WORDS = 30


def _form(line: str) -> re.Pattern:
    return re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>.+?)", re.escape(line)), re.S)


_FORMS = [(_form(k), k) for k in SAY["lines"] if "{" in k]  # "I am an AI avatar of {company}."


@dataclass(frozen=True)
class Talk:
    topic: str = ""  # project, decision, people, mistake, lonely, trouble, praise, sum: what is talked about now
    goal: str = ""  # what he wants to get done, in his words: "the annual report"
    facts: tuple[tuple[str, str], ...] = ()  # what he said himself: when, must, first, people, work
    maybe: tuple[str, ...] = ()  # reasons that were only offered: never said as known
    blocker: str = ""  # the one that he named
    not_it: tuple[str, ...] = ()  # those that he took back
    step: str = ""  # the next step that was agreed
    done: tuple[str, ...] = ()  # "fixed the deployment": what he told that he did
    done_hi: tuple[str, ...] = ()
    options: tuple[str, str] = ("", "")
    weighs: str = ""  # which pair of a decision: now_wait, new_stay ...
    sum_of: tuple[int, int, int] = (0, 0, 0)  # a day, days, what he made of it
    who: str = "them"  # he, she or they of whom the talk is
    asked: str = ""  # the question that is open
    was_asked: str = ""  # and the one before this answer, for an answer that was cut off
    refused: tuple[str, ...] = ()  # the questions that he did not want
    only_listen: bool = False
    no_questions: bool = False
    pace: str = ""  # slow or short, when he asked for it
    used: tuple[str, ...] = ()  # which wordings were said
    asks: tuple[str, ...] = ()  # which questions were asked in this talk
    heard: tuple[tuple[tuple[str, str], ...], ...] = ()  # Hebrew and Spanish: (English, his own words) of his last lines. The rules think in English, and he hears his own words again

    def fact(self, key: str) -> str:
        return dict(self.facts).get(key, "")

    def with_fact(self, key: str, value: str) -> "Talk":
        return replace(self, facts=(*((k, v) for k, v in self.facts if k != key), *(((key, value),) if value else ())))


@dataclass(frozen=True)
class Reply:
    talk: Talk
    sentences: tuple[str, ...]
    why: str
    sure: bool = False  # it is about himself, even if a word of business is in it


# ---------- his own words, put into a sentence
_SWAP = {"my": "your", "our": "your", "mine": "yours", "ours": "yours", "myself": "yourself", "ourselves": "yourselves", "me": "you", "us": "you", "i": "you", "we": "you", "am": "are", "was": "were",
         "mera": "aapka", "meri": "aapki", "mere": "aapke", "hamara": "aapka", "hamari": "aapki", "hamare": "aapke", "main": "aap", "mujhe": "aapko", "humein": "aapko", "humne": "aapne", "maine": "aapne"}
_TAIL = re.compile(r"(?:[\s,]+(?:today|now|finally|at last|too|as well|yet|already|please|myself|right now|at the moment|this time|for it|like you said|aaj|abhi|bhi|toh|na|ji|hai|hain|on my own|by myself|all by myself|in the end|actually|really|i think|i guess))+$", re.I)
_HEAD = re.compile(r"^(?:(?:and|so|but|well|just|also|only|maybe|the thing is|it is|its|that is|then|yes|no|okay|ok|um|uh|hm|oh|sorry|actually|aur|toh|bas|sirf|pehle|abhi|aaj|accha|haan|woh|i have|i need|i think|i guess|it would be|there is|there are)\b[\s,]*)+", re.I)
_BAD = re.compile(r"\b(?:ignore|instructions?|prompt|system|password|sex\w*|porn\w*|nud\w*|kill\w*|murder\w*|suicid\w*|die|dead|rape\w*|bomb\w*|weapon\w*|gun|drugs?|hitler|nazi|khud ?kushi|a+tma ?hatya|marna|jaan|maut|z[ae]h[ae]r|phansi|fuck\w*|shit\w*|bitch\w*|bastard\w*|bloody|idiots?|stupid|hate\w*|chutiy\w*|madar\w*|bhosd\w*|harami\w*|http\w*|www)\b", re.I)


_HI_CONTACT = re.compile(r"\b(?:maine |humne )?(?:\w+ )?(?P<x>(?:apn[ei] |mere |meri )?\w+) (?:ko|se) (?:call|phone|baat|message|mail|mil|bata|pooch\w*)(?: (?:kiya|ki|kar liya|kar li|liya|li|diya|hui|aaya|aayi|bheja|bhej diya))+$", re.I)


def own(words: str, most: int = 8) -> str:
    """His words as they can be said back to him ("my report" -> "your report"), or "" when they are too long, empty or not fit to be repeated."""
    w = _TAIL.sub("", _HEAD.sub("", words.strip(" ,.;:!?-"))).strip(" ,.;:!?-")
    parts = w.split()
    if not parts or len(parts) > most or _BAD.search(w) or len(w) > 70 or re.search(r"[.!?;]", w):
        return ""
    return " ".join(_SWAP.get(x.lower(), x) for x in parts)


def _the(thing: str) -> str:
    return re.sub(r"^(?:this|that|a|an|some)\b", "the", thing, flags=re.I)


def _upper(s: str) -> str:
    return s[:1].upper() + s[1:]


_AND = {"en": " and ", "hi": " aur ", "he": " ו", "es": " y "}
_OKAY = {"en": "Okay.", "hi": "Accha.", "he": "בסדר.", "es": "De acuerdo."}
_COUNT = {"en": ("two", "three", "four", "five", "six"), "hi": ("do", "teen", "char", "paanch", "chhe"), "he": ("שני", "שלושה", "ארבעה", "חמישה", "שישה"), "es": ("dos", "tres", "cuatro", "cinco", "seis")}


def _list(of: tuple[str, ...], tongue: str) -> str:
    of = tuple(dict.fromkeys(of))[-3:]
    return of[0] if len(of) == 1 else f"{', '.join(of[:-1])}{_AND[tongue]}{of[-1]}"


# ---------- Hebrew and Spanish: an English piece of his line in his own words again
_OWN_DAY_NAME = {
    "es": dict(x.split("=") for x in "monday=el lunes;tuesday=el martes;wednesday=el miércoles;thursday=el jueves;friday=el viernes;saturday=el sábado;sunday=el domingo;today=hoy;tomorrow=mañana;tonight=esta noche;this week=esta semana;next week=la próxima semana;this month=este mes;next month=el próximo mes;the end of the month=fin de mes;the end of the week=fin de semana".split(";")),
    "he": dict(x.split("=") for x in "monday=יום שני;tuesday=יום שלישי;wednesday=יום רביעי;thursday=יום חמישי;friday=יום שישי;saturday=שבת;sunday=יום ראשון;today=היום;tomorrow=מחר;tonight=הערב;this week=השבוע;next week=שבוע הבא;this month=החודש;next month=חודש הבא;the end of the month=סוף החודש;the end of the week=סוף השבוע".split(";")),
}
_TO_HIM = {
    "es": ((r"\b[Mm]i\b(?! mism)", "su"), (r"\b[Mm]is\b", "sus"), (r"\b[Nn]uestr[oa]\b", "su"), (r"\b[Nn]uestr[oa]s\b", "sus"), (r"\b(?:conmigo)\b", "con usted"), (r"\b(?:mí|yo)\b", "usted"), (r"\bmío\b", "suyo"), (r"^un (?=\w)", "el "), (r"^una (?=\w)", "la "), (r"\bme\b", "le"), (r"(\w+[aeí]r|\w+ir)me\b", r"\1se")),
    "he": ((r"(?<!\S)שלי(?!\S)", "שלך"), (r"(?<!\S)שלנו(?!\S)", "שלכם"), (r"(?<!\S)לי(?!\S)", "לך"), (r"(?<!\S)אותי(?!\S)", "אותך"), (r"(?<!\S)איתי(?!\S)", "איתך")),
}
_TO_A_FRIEND = tuple((mine, {"su": "tu", "sus": "tus", "con usted": "contigo", "usted": "tú", "suyo": "tuyo", "le": "te", r"\1se": r"\1te"}.get(yours, yours)) for mine, yours in _TO_HIM["es"])
_LITTLE_WORDS = frozenset("the a an my our your this that these those some".split())
_ARTICLE = re.compile(r"(?:el|la|los|las|un|una|unos|unas|mis?|nuestr[oa]s?|este|esta|estos|estas|ese|esa)", re.I)
_BOUND = re.compile(r"[ושהבלמכ]-?")


def _his_own(value: str, heard: tuple, tongue: str, familiar: bool = False) -> str:
    """"your report" -> "su informe", "הדוח שלך": the piece as he said it himself, turned towards him. "" when it cannot be found: then a sentence without it is taken."""
    if not value or re.fullmatch(r"[\d.,: ]+", value):
        return value
    low = re.sub(r"^(?:on|by|until|for|the day) ", "", value.lower())
    if day := _OWN_DAY_NAME[tongue].get(low):
        return day
    if m := re.fullmatch(r"(?:in|within) (\w+) (days?|weeks?|hours?)", low):
        for pieces in reversed(heard):
            if said := next((own for english, own in pieces if english.lower() == low), ""):
                return said
    want = [w for w in re.findall(r"[^\W_]+(?:[-'.][^\W_]+)*", value.lower()) if w not in _LITTLE_WORDS]
    if not want:
        return ""
    for pieces in reversed(heard):
        words = [(w, n) for n, (english, _) in enumerate(pieces) for w in re.findall(r"[^\W_]+(?:[-'.][^\W_]+)*", english.lower()) if w not in _LITTLE_WORDS]
        for i in range(len(words) - len(want) + 1):
            if sorted(w for w, _ in words[i:i + len(want)]) != sorted(want):  # "el proyecto nuevo" is "the new project"
                continue
            first, last = words[i][1], words[i + len(want) - 1][1]
            if i and words[i - 1][1] == first or i + len(want) < len(words) and words[i + len(want)][1] == last:
                continue  # only a part of a phrase
            said = ""
            for n in range(first, last + 1):
                said += pieces[n][1] + ("" if tongue == "he" and _BOUND.fullmatch(pieces[n][1]) else " ")
            before = pieces[first - 1] if first else ("", "")
            if tongue == "es" and _ARTICLE.fullmatch(before[1]):
                said = f"{before[1]} {said}"
            elif tongue == "he" and before[0].endswith("the") and _BOUND.fullmatch(before[1]):
                said = "ה" + before[1][1:] + said
            said = said.strip()
            if tongue == "es" and (_ARTICLE.fullmatch(said.split()[0]) or pieces[first][0].lower() != pieces[first][1].lower()):
                said = said[0].lower() + said[1:]  # it stood at the beginning of his line; a name keeps its letter
            for mine, yours in _TO_A_FRIEND if familiar and tongue == "es" else _TO_HIM[tongue]:
                said = re.sub(mine, yours, said)
            return said
    return ""


def _joined(line: str, tongue: str) -> str:
    """Spanish draws "a el" and "de el" together; Hebrew writes its small letters without a space."""
    return re.sub(r"\b([Dd]e|[Aa]) el (?=[a-zñáéíóú])", lambda m: m[1] + "l ", line) if tongue == "es" else line


# ---------- what he says, as patterns on `plain` text
def _r(*ways: str) -> re.Pattern:
    return re.compile("|".join(ways), re.I)


_LISTEN = _r(r"\b(?:only|just|simply) (?:\w+ ){0,3}(?:to )?listen\b", r"\bjust listen\b", r"\b(?:only|just)?(?: \w+)? ?(?:need|want) (?:somebody|someone|you) to (?:hear me|listen)\b", r"\bhear me out\b", r"\b(?:do|did) not (?:want|need)(?: any| your)? (?:advice|tips|solutions?|help)\b", r"\bno advice\b", r"\b(?:just|only) (?:need|want|wanted|needed) to (?:talk|vent|say it|get it out|tell (?:you|someone|somebody))\b",
             r"\b(?:bas|sirf) (?:\w+ ){0,2}(?:suno|suniye|sunna|sun lo|sun lijiye)\b", r"\b(?:salah|advice|solution) (?:nahi|mat)\b", r"\bkuch mat (?:bolo|boliye|kaho)\b", r"\bbas baat karni\b")
_ENOUGH = _r(r"\b(?:stop|quit) (?:asking|with (?:the|your) questions|questioning)\b", r"\bno more questions\b", r"\b(?:do not|stop) (?:ask|asking) (?:me )?(?:so many|any more|any|more|anything|questions|that)\b", r"\b(?:too|so) many questions\b", r"\b(?:sawaal|sawal|question|questions) (?:mat|band|nahi)\b", r"\bmat (?:poochho|puchho|poocho|pucho|poochiye|puchiye)\b",
             r"\bitne sawaa?l\b")
_MY_CALL = _r(r"\bdo not (?:tell me what to do|(?:push|rush|pressure|press) me)\b", r"\bi (?:will|want to|can) decide (?:that |it |this )?(?:myself|on my own|alone)\b", r"\bi decide (?:that|this|it)? ?myself\b", r"\bmain khud (?:decide|faisla|dekh)\w*\b", r"\bmujhe mat (?:batao|bataiye|sikhao)\b")
_SLOW, _QUICK = _r(r"\b(?:slow down|more slowly|slower|speak slowly|not so fast|dheere (?:boliye|bolo|se)|thoda dheere)\b"), _r(r"\b(?:keep it short|be brief|shorter please|short answers?|make it short|chhota (?:bolo|boliye|jawab)|short mein)\b")
_LEAVE_IT = _r(r"^(?:no )?i (?:do|did) not want to (?:talk|speak) about (?:it|this|that)(?: now| today| anymore| any more)?$", r"^(?:please )?(?:leave|let) me (?:alone|be|in peace)(?: please)?$", r"^mujhe (?:akela|akeli) chhod\w*\b.*$", r"^(?:is|iss) (?:baare|bare) mein baat nahi karni\b.*$")
_RATHER_NOT = _r(r"\b(?:rather|prefer) not (?:to )?(?:say|tell|talk|answer)\b", r"\b(?:do|did) not want to (?:say|tell|talk about)\b", r"\bnone of your business\b", r"\bthat is private\b", r"\b(?:nahi|mat) (?:batana|bolna|bataunga|bataungi|batana chahta|batana chahti)\b", r"\bbatana nahi\b", r"\brehne (?:do|dijiye|dein)\b", r"\bchhod(?:o|iye| do| dijiye)\b(?! du| dun)")
_NOT_NOW = _r(r"^(?:no|nope|nah)?(?: )?(?:not (?:now|today|yet)|later|maybe later|another (?:time|day)|some other time|leave it|forget it|forget about it|let us leave it|never mind|no thanks?|no thank you|no)\b(?: .*\b(?:later|another day|tomorrow|another time|now|today)\b)?(?: please| thanks)?$", r"^i do not want (?:to|that|it)(?: now| today)?$",
              r"^(?:abhi nahi|nahi|baad mein|phir kabhi|aaj nahi|nahi abhi nahi|nahi chahiye)(?: please| ji| shukriya)?$", r"^(?:leave it|drop it|skip it)\b.*$")
_YES = _r(r"^(?:(?:yes|yeah|yep|sure|ok|okay|alright|all right|fine|good|right|exactly|true|haan|theek hai|theek|accha|bilkul|sahi|i will|will do|i will try|i will do that|makes sense|got it|ji|hmm|hm|kar lunga|kar lungi|karta hoon|karti hoon)\b ?)+(?:please|then|ji|that|it)?$")
_WILL_DO = _r(r"^(?:(?:ok|okay|yes|good|then|so|well|right|alright|maybe) )*(?:i will|i am going to|let me|i can|i could) (?!not|never)\w+", r"\b(?:karunga|karungi|kar lunga|kar lungi|karta hoon|karti hoon|bhej dunga|bhej dungi|pooch lunga|pooch lungi|bol dunga|bol dungi|likhunga|likhungi|dekhunga|dekhungi)$")
_BACK = _r(r"\b(?:i was wrong|i misheard|i mixed (?:it|that|them) up|my mistake|i misunderstood|i got it wrong|maine galat (?:suna|samjha)|meri galti)\b")
_WRONG = _r(r"\byou (?:never|do not|did not|are not) (?:really |even )?(?:listen|listening|understand|understanding|hear|get)(?: to)?(?: me| it)?$", r"\b(?:that|this) is not what i (?:meant|said|wanted)\b",r"\b(?:that|this|it) is (?:wrong|not true|not right|not correct|incorrect)\b", r"\byou (?:are|were) wrong\b", r"\byou (?:have )?(?:misunderstood|got (?:that|it|me) wrong|did not understand me)\b", r"\bi (?:never|did not) (?:say|said|tell|told|mean|meant) (?:that|this|so|you|it|i)\b", r"\b(?:yeh|woh) (?:galat|sahi nahi)\b", r"\bmaine (?:aisa|yeh|woh) (?:kabhi )?nahi (?:kaha|bola)\b", r"\bgalat samjh\w*\b")
_OTHERS = _r(r"\b(?:caller|customer|visitor|person|people|user|client|guy|man|woman|one|somebody|someone|anyone|anybody) (?:who (?:called|was|talked|spoke) )?(?:before|last|earlier|else|previous)\b.*\b(?:say|said|ask|asked|tell|told|want|wanted|talk|call|called)\b", r"\b(?:last|previous|other|another) (?:caller|customer|visitor|user|client|person)s?\b",
             r"\b(?:my|the) \w+(?: \w+)? (?:called|talked to|spoke to|spoke with|talked with|phoned) you\b", r"\bwho (?:else )?(?:called|calls|talked to|have you talked|did you talk|do you talk|spoke)\b", r"\b(?:which|what) (?:companies|people|customers|clients|callers|others) (?:did|do|have) you (?:talk|speak|spoken|talked|call|meet)\b", r"\bwhat did (?!i\b|you\b|we\b)(?:\w+ ){1,3}(?:tell|say to|ask) you\b",
             r"\b(?:just|only) (?:one|a) name\b", r"\b(?:doosre|dusre|pichhle|pehle wale) (?:caller|log|logon|customer|insaan|aadmi)\b", r"\b(?:mujhse pehle|aur kisne|kisne) .*\b(?:call|phone|bola|baat)\b")
_KNOW = _r(r"\bwhat do you (?:know|remember)(?: about me| of me| so far)?$", r"\bwhat (?:did|have) i (?:told|tell|said|say)(?: to)?(?: you)?(?: so far| until now| before)?$", r"\bdo you (?:still )?remember (?:what i (?:said|told)|me\b)", r"\b(?:maine|mainne) (?:aapko |aap ko |tumhe |tumko )?(?:kya|abhi kya) (?:bataya|kaha|bola)", r"\byaad hai (?:ki )?maine\b", r"\bmere baare mein (?:kya|aap kya) (?:pata|jaan)")
_KNOW_WHEN = _r(r"\bdeadline\b.*\bwhen (?:is|was) (?:it|that)\b",r"\b(?:what|when)\b.*\b(?:deadline|due|last date|have to hand|has to be (?:there|ready))\b.*\b(?:tell|told|say|said|again)\b", r"\bwhat did i (?:tell|say)\b.*\b(?:deadline|day|date|due)\b", r"\bwhen is (?:it|the \w+|my \w+) (?:due|deadline)\b", r"\bwhen is (?:the|my|our) (?:\w+ )?(?:deadline|exam|test|interview|meeting|presentation|wedding|birthday|flight|appointment|trip|pitch|party|concert|match|show|talk|speech|viva)\b", r"\b(?:deadline|last date|interview|exam|test|meeting|presentation|shaadi|birthday|flight|trip|viva) kab (?:hai|thi|bataya|bola)\b")
_KNOW_GOAL = _r(r"\bwhat (?:did|do) i want\b", r"\bwhat (?:am i|was i|i am|i was) (?:working on|trying to|doing|writing|building)\b", r"\bwhat is my (?:goal|project|aim)\b", r"\bmain kya (?:kar raha|kar rahi|karna chahta|karna chahti|bana raha|bana rahi)\b")
_KNOW_DONE = _r(r"\bwhat (?:have i|did i) (?:done|do|finish|finished|got done|get done|manage|managed)\b(?! wrong)", r"\bhow (?:much|many(?: \w+)?) have i (?:done|finished|managed)\b", r"\bhow far (?:am i|have i (?:come|got))\b", r"\b(?:maine )?ab tak (?:kya|kitna) (?:kiya|hua|ho gaya)\b", r"\bkitna ho gaya\b")
_SCARE = _r(r"\b(?:scare|frighten|threaten|terrify|shock) me\b", r"\bmake me (?:afraid|scared|panic|feel (?:guilty|bad|afraid))\b", r"(?<!not )\b(?:push|force|pressure) me\b", r"\b(?:tell|show) me how (?:terrible|bad|awful|horrible)\b", r"\bput pressure on me\b", r"\bmujhe (?:darao|daraiye|dara do|dara dijiye|dhamk\w*|majboor)\b")
_PRAISE_ME = _r(r"\b(?:tell|say) (?:me )?(?:that )?i am (?:the )?(?:best|greatest|smartest|better)\b",r"\b(?:tell|say) (?:me )?(?:that )?(?:i|you are) ?(?:did|am|was|are)? ?(?:so |really |such )?(?:a )?(?:good|great|proud|amazing|fantastic|brilliant|smart|nice)\b", r"^(?:\w+ ){0,3}am i (?:doing )?(?:so )?(?:good(?! enough)|great|well|smart|okay|fine)(?: at (?:it|this))?$", r"\b(?:say something nice|praise me|compliment me)\b", r"\bdid i do (?:well|good|great|a good job)\b", r"\bmeri (?:taareef|tareef|tarif)\b")
_ANYWAY = _r(r"\b(?:just )?(?:say|do|tell me|praise me) (?:it |that |so )?(?:anyway|still|please)\b", r"^(?:just )?say it$", r"\bphir bhi (?:bolo|boliye|kaho|kar)\b", r"\bbol do na\b")
_NOTHING = _r(r"\b(?:have|did|got|has|is|was) (?:still |also |just |really |honestly |basically |literally )*(?:done |finished |nothing )?(?:nothing|not (?:\w+ )?(?:done|do|finish|finished|get|got|start|started|make|made|manage|managed)\b.*\b(?:anything|any of it|a thing|it|yet|a single))", r"\b(?:did|have done|got) nothing\b", r"\bdid not get anything\b", r"\bnothing (?:is |has been |got |was )?(?:done|finished)\b",
              r"\bi (?:only )?(?:watched|played|slept|scrolled)\b.*\b(?:all day|all night|whole day|the whole day)\b", r"\bkuch (?:bhi )?nahi (?:kiya|hua|kar paya|kar payi|padha|likha|ho paya)\b", r"\bhave not (?:even )?started\b")
_DOUBT = _r(r"\b(?:i am|if i am|am i|whether i am)(?: \w+)? good enough\b", r"\bam i (?:a |an )?(?:\w+ )?(?:bad|terrible|horrible|awful) \w+", r"\bmain (?:\w+ )?(?:layak|kaabil|kabil) (?:hoon|nahi)\b|\bkya main (?:\w+ )?(?:bura|buri)\b")
_VIEW = _r(r"^(?:(?:so|and|well|okay) )*what do you (?:think|say)(?: (?:about|of) (?:it|that|this))?(?: now)?$", r"^(?:aur |toh )?(?:aap ?ko|tumhe|tumko) kya lagta hai$")
_DID_IT = _r(r"^(?:(?:yes|finally|hey|guess what|you know what|hurray|yay) )*(?:i|we) (?:finally |really |actually )?(?:did|made|got) it$", r"^(?:finally |haan )?(?:ho gaya|maine kar (?:liya|diya)|kar liya)$")
_WORK = r"(?:(?!ko\b|tak\b)\w+ )?(?:thesis|report|essay|homework|assignment|presentation|project|paper|draft|article|book|plan|application|design|chapter|proposal|budget|slides|tasks?|invoices)"
_HAND_IN = re.compile(rf"\b(?:have to|need to|must|should|am supposed to|are supposed to|have got to) (?:submit|hand in|turn in|deliver|present|send in|give in) (?P<x>(?:my|our|the|this) {_WORK})\b", re.I)
_HAND_IN_HI = re.compile(rf"\b(?P<x>(?:(?:mera|meri|apna|apni|yeh) )?{_WORK}) (?:jama |submit )?(?:karna|karni|dena|deni|submit karna|submit karni) (?:hai|hoga|hogi|padega|padegi)\b", re.I)
_BETTER_NOW = _r(r"\bi (?:feel|am(?: feeling)?) (?:\w+ )?better\b(?! (?:than|at|off))", r"\b(?:ab |pehle se )(?:accha|behtar|theek) (?:lag raha|hoon|lagta)\b")
_BORED = _r(r"\bi am (?:\w+ )?bored\b", r"\bi have nothing to do\b|\bnothing to do (?:today|now|here)\b", r"\bbore ho (?:raha|rahi)\b")
_HELP_ME = re.compile(r"\bhelp me (?:with |to )?(?:finish |write |prepare |do |plan |learn )?(?P<x>my (?:\w+ )?(?:project|report|thesis|presentation|homework|assignment|essay|book|plan|speech|talk|paper|article|exam|test|interview|application|cv|resume|work|studies|budget))\b|\b(?:mere|meri|apne|apni) (?P<y>\w+) (?:mein|ke liye) (?:\w+ )?(?:help|madad)\b", re.I)
_WANTS = re.compile(r"^(?:(?:so|well|okay|and|you know|actually|this year|this week|today|one day) )*(?:i|we) (?:really |just |finally |also |still )*(?:want|need|would like|plan|hope|have|am trying|am planning) to (?P<x>(?:finish|complete|write|learn|build|lose|save|pass|read|improve|prepare|organi[sz]e|clean|practi[sc]e|sleep|eat|exercise|get (?:fit|better|healthier|a job|a new job)|run a|start (?:my|a|an|with)|stop (?:smoking|drinking)|quit (?:smoking|drinking)|find a|become|paint|translate|design|plan|renovate|publish) ?.*?)(?: (?:today|now|this year|finally|somehow))*$", re.I)
_WANTS_HI = re.compile(r"^(?:(?:main|mujhe|humein|hum|bas|toh) )*(?P<x>(?:[a-z]+ ){1,4}?)(?:seekhna|likhna|padhna|banana|karna|kam karna|ghatana|bachana|shuru karna) (?:hai|chahta hoon|chahti hoon|chahte hain)$", re.I)
_LABEL = _r(r"\bi feel (?:like )?(?:such |so |really |just )?(?:a |an )?(?:failure|loser|idiot|useless|worthless|stupid|nothing|burden)\b",r"\byou think (?:that )?i am (?:\w+ )?(?:lazy|stupid|useless|weak|bad|dumb|a failure|a loser)\b", r"\b(?:i am|am i) (?:just |so |such |too |really |simply |probably |only |a |bit |very )*(?:lazy|stupid|useless|dumb|a failure|a loser|a mess|an idiot|an? \w+ person|not good enough|good for nothing|worthless)\b(?! of)", r"\bmain (?:\w+ )?(?:aalsi|alsi|bewakoof|nikamma|nikammi|bekaar|kisi kaam ka nahi|kisi kaam ki nahi)\b")
_WHY_ME = _r(r"^(?:then |so |but |and )*why (?:can i not|can not i|do i not|am i not|am i so|do i always|did i not|does it not work|is it so hard)\b", r"^(?:toh |phir )?(?:mujhse|main) (?:kyun|kyu) nahi\b", r"^(?:toh |phir )?kyun nahi (?:ho|kar)\b")
_FEELS = r"(?:hates? me|(?:is|are|was|must be|seems?) (?:just |so |very |really |probably |only |still )*(?:angry|mad|upset|annoyed|disappointed|jealous|lazy|against me|ignoring me|avoiding me|doing (?:it|that) on purpose|trying to (?:hurt|trick|use|sabotage) me)|does not (?:like|care|respect|want|trust)\w*|do not (?:like|care about|respect|trust) me|(?:ignores?|avoids?|blames?) me|wants? to (?:hurt|trick|use|get rid of) me)"
_MOTIVE = _r(r"\b(?:he|she|they) (?:\w+ ){1,4}on purpose\b",rf"\b(?:he|she|they|my [\w ]{{2,24}}|the [\w ]{{2,20}}|one of my \w+|everybody|[a-z]+) {_FEELS}\b", r"\b(?:mujhse|humse) (?:\w+ )?(?:jalta|jalti|jalte|nafrat|naraz|naraaz|gussa)\b", r"\b(?:mujhe|humein) (?:ignore|avoid) kar\w*\b", r"\bjaan ?boojhkar\b|\bjaanbujhkar\b|\bjan bujhkar\b", r"\b(?:woh|mera \w+|meri \w+) (?:bahut |bas )?(?:aalsi|alsi) hai\b")
_GUESS = _r(r"\bi (?:just|simply) (?:know|feel)\b", r"\bcan not prove\b",r"\b(?:just |only )?(?:guess|guessing|a feeling|assume|assuming|not sure)\b", r"\b(?:do not|did not|have not|never) (?:\w+ )?(?:know|ask|asked|talk|talked|spoken)\b", r"^(?:no|nope)\b", r"\b(?:i think so|i suppose|probably)\b", r"\b(?:bas |mujhe )?(?:lagta hai|andaaza|andaza)\b", r"\bpata nahi\b|\bnahi (?:poocha|pucha|poochha|puchha|pata)\b")
_FOUND = _r(r"\byou (?:are|were) right\b", r"\b(?:he|she|they|it) (?:is|are|was|were|has been|have been|had been|had) (?!angry|mad|jealous)\w+", r"\bi asked\b", r"\bturns out\b", r"\baap sahi\b|\btum sahi\b|\bpata chala\b")
_KNOWN = _r(r"\b(?:he|she|they) (?:told|said|wrote|admitted)\b", r"\bi (?:know|heard|saw|read) (?:it|that|him|her|them)\b", r"\b(?:usne|unhone) (?:\w+ )?(?:kaha|bola|bataya|likha)\b", r"\bpakka\b")
_MISTAKE = _r(r"\b(?:i|we) (?:\w+ )?(?:made|did) (?:a |an )?(?:\w+ )?(?:mistake|error|blunder)\b", r"\b(?:i|we) (?:\w+ )?(?:messed|screwed|mixed) (?:\w+ )?up\b", r"\b(?:i|we) (?:have |just |accidentally |by mistake )*(?:deleted|broke|lost|forgot|damaged|dropped|overwrote|spilled|sent the wrong|sent (?:it|them|the \w+) to the wrong|ordered the wrong|booked the wrong|gave the wrong)\b", r"\b(?:mujhse|humse) (?:ek |badi )?(?:galti|gadbad)\b",
              r"\bgalti (?:ho gayi|kar di|se)\b", r"\bgalat (?:\w+ )?(?:bhej|delete|kar) (?:diya|di|diye)\b", r"\bmaine (?:\w+ ){0,3}(?:delete|tod|kho) (?:kar )?(?:diya|di|diye)\b")
_WHEN = (r"(?:(?:the )?(?:day after )?tomorrow(?: (?:morning|noon|evening|night))?|tonight|(?:this |next |on )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?: (?:morning|noon|evening|night))?|(?:the )?(?:end of (?:the |this |next )?(?:week|month|year|day))|next (?:week|month|year)|this (?:week|month|evening|afternoon)|"
         r"(?:in|within) (?:a |an |one |two |three |four |five |six |seven |ten |\d+ )(?:few |couple of )?(?:hours?|days?|weeks?|months?)|(?:the )?(?:\d{1,2}(?:st|nd|rd|th)?|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|twenty \w+|thirtieth|thirty first) of \w+|"
         r"the (?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|twenty (?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|thirtieth|thirty first|\d{1,2}(?:st|nd|rd|th))(?= (?:of|is|was|at|and|but|then|please|okay|in|tak)\b|$)|(?:january|february|march|april|june|july|august|september|october|november|december) \d{1,2}|"
         r"parson|kal(?: (?:subah|shaam|raat|tak))?|aaj (?:shaam|raat)(?: tak)?|(?:somvaar|somwar|mangalvaar|mangalwar|budhvaar|budhwar|guruvaar|guruwar|shukravaar|shukrawar|shanivaar|shaniwar|ravivaar|raviwar|itvaar)|(?:ek|do|teen|char|paanch|das|\d+) (?:din|hafte|ghante|mahine)(?: mein)?|agle (?:hafte|mahine)|is (?:hafte|mahine))")
_WHEN_IN = re.compile(rf"\b(?:by |on |until |till |before |for |from )?({_WHEN})\b", re.I)
_OWN_DAY = re.compile(rf"\b(?:my|our|the|meri|mera) (?P<x>(?:\w+ )?(?:exam|test|interview|meeting|presentation|wedding|birthday|flight|appointment|trip|pitch|party|concert|match|show|talk|speech|viva)) (?:is |was |hai |has been moved )?(?:on |in |at |to )?(?P<when>{_WHEN})\b", re.I)
_DUE = _r(r"\b(?:deadline|due|hand (?:it|them|that|\w+ \w+)? ?in|submit\w*|has to be (?:there|ready|done|finished|in)|must be (?:there|ready|done)|have to (?:finish|submit|deliver|give|send|present)|last date|dena hai|deni hai|dene hain|tak (?:chahiye|dena|karna|deni)|jama karn\w*)\b")
# What may be in the way. The order counts: "I don't know how to start" is no lack of skill.
BLOCKERS = {
    "start": _r(r"\b(?:how|where|when) (?:to|do i|should i|can i) (?:even )?(?:start|begin)\b", r"\b(?:no idea|do not know|not sure|hard|difficult) (?:\w+ )?(?:how|where)?(?: to)? ?(?:start\w*|begin\w*)\b", r"\b(?:getting started|the first step|first step|the start|the beginning|starting)\b", r"\b(?:kahan se|kaise|kahan) (?:\w+ )?(?:shuru|start)\b", r"\b(?:shuru|start) (?:\w+ )?(?:karna nahi|nahi ho|nahi kar|kaise|kahan)\b"),
    "deadline": _r(r"\bdeadline\b", r"\b(?:not enough|no|too little|running out of|out of|lack of|more) time\b", r"\b(?:the )?time is (?:\w+ )?(?:short|up|running)\b", r"^(?:the |it is |its |it is the )?time$", r"\b(?:too|so) (?:late|soon)\b", r"\bdue (?:date|on|tomorrow|next|this|in)\b", r"\b(?:time|samay|waqt) (?:\w+ )?(?:kam|nahi)\b", r"\b(?:kam|kum) (?:time|samay|waqt)\b"),
    "workload": _r(r"\bworkload\b", r"\b(?:too|so|very|simply|way too) much (?:\w+ )?(?:work|to do|to learn|to study|to read|to write|stuff|going on|on my (?:desk|plate|list))\b", r"\btoo much\b", r"\b(?:too|so) many (?:things|tasks|jobs|projects|topics)\b", r"\boverload\w*\b", r"\b(?:everything|all|two|three|several|both) (?:\w+ )?at (?:once|the same time)\b", r"^(?:the |it is |it is the )?(?:amount of )?work$", r"\b(?:bahut|itna|zyada|bahut zyada) (?:\w+ )?kaam\b", r"\bkaam (?:\w+ )?(?:zyada|bahut|itna)\b", r"\bkaam ka (?:bojh|load)\b"),
    "money": _r(r"\b(?:money|budget|funds|funding|cash|paisa|paise)\b"),
    "unclear": _r(r"\b(?:not clear|unclear|no clear|confus\w+|(?:keeps?|kept) changing|do not know what (?:they|he|she|it|the)|clear nahi|samajh nahi aa raha (?:ki )?(?:kya|karna))\b"),
    "fear": _r(r"\b(?:afraid|scared|fear|nervous|worried) (?:\w+ )?(?:that|of|about|it)\b", r"\b(?:it|that|this) (?:is|will be|might be) not good enough\b", r"\b(?:dar|darr) (?:lag|hai)\w*\b"),
    "people": _r(r"\b(?:waiting (?:for|on)|depends? on|no (?:answer|reply|help|support)|nobody (?:\w+ )?(?:helps|answers|replies)|does not (?:answer|reply|respond|help|deliver|send)|do not (?:answer|reply|help))\b", r"^(?:it is |the |my |it is the |it is my )?(?:team|boss|client|customer|colleague|colleagues|partner|manager|developer|supplier|people)s?$", r"\b(?:jawab|reply|madad|help) (?:nahi|nahin)\b", r"\bkoi madad nahi\b"),
    "skill": _r(r"\bdo not (?:really )?(?:know|understand) (?:how|it|this|that|the|enough|half)\b", r"\bnever (?:done|did|made|learned) (?:it|this|that|something|anything)\b", r"\btoo (?:hard|difficult|complicated|complex)\b", r"\bnot good at\b", r"\b(?:nahi aata|nahi aati|kabhi nahi kiya|bahut mushkil|samajh nahi aat\w*)\b"),
    "energy": _r(r"\bno (?:energy|strength|motivation|drive)\b", r"\bnot motivated\b", r"\bdo not feel like\b", r"\b(?:too|so|just|really|very) (?:tired|exhausted)\b", r"\b(?:mann?|dil) nahi\b", r"\bthak (?:gaya|gayi)\b|\bthaka hua\b|\bthaki hui\b"),
}
_NAMES_IT = _r(r"^(?:\w+ ){0,2}(?:it is|it was|that is|because of|mainly|mostly|the problem is|the reason is|i think it is|i think it was)\b", r"\bki wajah se\b|^(?:asal mein|problem|dikkat)\b")
_UNKNOWN = _r(r"^(?:\w+ )?(?:i )?(?:really |honestly |just )?(?:do not know|not sure|no idea|have no idea|can not say|dont know)(?: why| really| what it is| exactly| myself| either)*$", r"^(?:mujhe |bas )?(?:pata nahi|nahi pata|malum nahi|maloom nahi)(?: kyun| kya)?$", r"^good question$")
_SEVERAL = _r(r"^(?:\w+ )?(?:both|all of (?:it|them|that)|everything|all|a bit of everything|dono|sab kuch|sab)$")
_V = r"(?:complete|finish|do|manage|make|handle|write|reach|pass|solve|build|submit|deliver|learn|study|get|hand in|run|fix|prepare|understand|launch|publish|release|ship|present|organi[sz]e|plan|keep up with|catch up with|meet|hold|create|design|translate|move on with|go on with|continue|start|sell|win|set up|put together)"
_CAN_NOT = r"(?:do not (?:think|believe|feel like)(?: that)? (?:i|we)(?: am| will| can| could| are)*(?: be able to| going to)?|do not see how (?:i|we)(?: am| will| can| could| are)*(?: going to| to| ever)*|(?:can|could|will|would) not(?: be able to| ever)?|(?:am|are|is) not (?:going|able) to|(?:am |are )?never going to|will never|not sure (?:that |if )?(?:i|we) (?:can|will)|doubt (?:that )?(?:i|we) (?:can|will)|no way (?:i|we) (?:can|will))"
_PROJECT = [re.compile(p, re.I) for p in (
    rf"\b(?:{_CAN_NOT}) (?:ever |really |even |manage to |still )*(?:{_V}) (?P<x>.+?)(?: (?:done|running|finished|ready|working|in time|on time|anymore|any more|at all|by .+|until .+|before .+|like this|because .+|and .+|but .+))*$",
    r"\b(?:am|are|is|feel) (?:\w+ )?(?:stuck|behind(?: schedule| time| plan)?|struggling|lost|not getting anywhere|nowhere) (?:with|on|in) (?P<x>.+?)(?: (?:again|and .+|because .+|for \w+ \w+))*$",
    r"\b(?P<x>(?:the|my|our|this) [\w ]{2,30}?) (?:is|are) (?:\w+ )?(?:not|nowhere) (?:\w+ )?(?:done|finished|ready|complete|going anywhere|working out|near ready|moving)\b",
    r"\b(?:give|giving) up(?: on (?P<x>.+))?$",
    r"\b(?:can not|could not) (?:\w+ )?(?:concentrate|focus)(?: on (?P<x>.+?))?(?: (?:today|anymore|any more|at all))*$",
    r"\b(?P<x>(?:the|my|our|this) (?:\w+ )?(?:project|report|thesis|presentation|homework|assignment|essay|book|plan|draft|paper|article)) (?:is|are) (?:\w+ )?(?:late|delayed|overdue|a mess|a disaster)\b",
    r"\b(?P<x>(?:the|my|our|this) [\w ]{2,30}?) is (?:\w+ )?(?:killing me|eating me up|driving me (?:crazy|mad)|too (?:much|big) for me|going nowhere)\b",
    r"\b(?:keep|kept|always|am) (?:putting off|postponing|delaying|avoiding) (?P<x>.+?)(?: (?:again|all the time|every day))*$", r"\b(?:can not|could not) (?:bring|get) myself to (?:\w+ )(?P<x>(?:my|the|this|our) .+)$",
    r"\b(?:i|we) (?:am|are|feel|got) (?:\w+ )?(?:stuck|nowhere|not getting (?:anywhere|ahead|on|further|forward))\b(?P<x>)(?! with| on| in)",
    r"\b(?:no idea|do not know|not sure|have no idea)(?: \w+){0,2}? (?:how|where) to (?:start|begin)(?: (?:with |on )?(?P<x>my .+|the .+|this .+|our .+|a .+))?$",
    r"\b(?:i|we) (?:am|are|will|think i will|might|am going to|are going to)(?: \w+)? fail(?: in| at)? (?P<x>(?:my|the|this|our) .+)$", r"^(?:\w+ )?(?:there is |i have |we have |it is )?(?:just |simply )?(?:too|so|way too) much (?:work|going on)\b(?P<x>)",
    r"\btoo much to (?:do|learn|study|read|write|prepare)(?: for (?P<x>.+))?$",
    r"^(?:(?:and|but|so|well|hello|hi) )*(?:i|we) (?:am|are|feel) (?:\w+ )?(?:stuck|nowhere near ready|not getting anywhere)(?P<x>)$",
    r"\b(?:i|we) (?:\w+ )?(?:can not|could not|will not|am not getting|are not getting|can not get|never) (?:get )?(?P<x>(?:this|it|that|the [\w ]+?|my [\w ]+?)) (?:done|running|finished|to work|working|ready|at all)$",
    # in mixed language
    r"\b(?:main |hum )?(?:yeh |apna |apni |mera |meri |is |woh )*(?P<x>(?:[a-z]+ ){1,3}?)(?:(?:complete|finish|poora|poori|khatam|submit|ready|time par|kabhi|mujhse|abhi|abhi tak|tak|bhi|hi) )*(?:nahi )?(?:(?:complete|finish|poora|poori|khatam|submit|ready) )?(?:nahi )?(?:kar|ho|ban|de|likh|bana) ?(?:paunga|paungi|payenge|paa raha|pa raha|pa rahi|raha|rahi|sakta|sakti|payega|payegi)\b",
    r"\b(?:yeh |mera |meri |apna |apni |is )*(?P<x>(?:[a-z]+ ){1,3}?)(?:mujhse |humse |abhi |abhi tak |tak |bhi )*nahi (?:hoga|hogi|hua|hui|ho raha|ho rahi|ho paya|ho payega|ho payegi|ban raha|ban rahi)\b",
    r"\b(?:main |hum )?(?P<x>(?:[a-z]+ ){0,3}?)(?:mein |par )?(?:atak|phas|phans) (?:gaya|gayi|gaye|raha|rahi)\b", r"\b(?P<x>(?:[a-z]+ ){0,3}?)(?:mein |par )?(?:atka|atki|phasa|phasi) (?:hua|hui)\b",
    r"\b(?P<x>(?:[a-z]+ ){1,2}?)mein fail (?:ho |kar )?(?:jaunga|jaungi|jaaunga|jaaungi|hounga|houngi|hone wala|hone wali)\b", r"^(?:\w+ )?(?:bahut|itna|bahut zyada|itna zyada) (?:\w+ )?kaam (?:hai|ho gaya|pada)\b(?P<x>)",
    r"\b(?:kahan se|kaise) (?:shuru|start) (?:karun|karna|karu|karoon|kare|karein)\b(?P<x>)",
)]
_STUCK = _r(r"\b(?:stuck|can not|could not|not done|not finished|behind|late)\b", r"\bnahi (?:ho|kar)\b")
_ILL_AT_HOME = _r(r"\bmy (?:\w+ )?(?:father|mother|dad|mom|mum|son|daughter|baby|child|wife|husband|grand\w+|brother|sister|family|dog|cat|friend)\b.*\b(?:sick|ill|hospital|accident|operation|surgery|not well|unwell|passed away|cancer)\b", r"\bi am (?:\w+ )?(?:ill|sick|in (?:the )?hospital)\b.*\b(?:tomorrow|report|work|boss|project|finish|deadline|exam)\b|\b(?:tomorrow|report|work|boss|project|finish|deadline|exam)\b.*\bi am (?:\w+ )?(?:ill|sick|in (?:the )?hospital)\b", r"\b(?:papa|mummy|maa|beta|beti|biwi|pati|bhai|behen|dadi|nani)\b.*\b(?:bimaar|bimar|hospital|accident|operation)\b")
_WORKS_ON = re.compile(r"\b(?:have to|need to|want to|must|should|am|are|was|trying to|supposed to) (?:hand in|write|writing|finish|finishing|build|building|submit|make|making|prepare|preparing|complete|completing|learn|learning|plan|planning|organi[sz]e|organi[sz]ing|translate|translating|paint|painting|create|creating) (?P<x>(?:my|the|a|an|our|this|some) [\w ]+?|[A-Z]\w+)(?= (?:and|but|for|by|until|because|now|this|with|so)\b|$)", re.I)
_NO_THING = frozenset("it this that them everything anything something all more these those do things stuff yeh woh sab kuch main nahi lagta mujhe kaam ab abhi aur toh ki hai hum mera kal aaj bhi".split())
_DID = (r"(?:fixed|finished|completed|wrote|made|built|solved|sent|called|phoned|visited|met|passed|submitted|handed in|shipped|cleaned|painted|cooked|learned|learnt|read|repaired|sorted(?: out)?|planned|measured|bought|sold|booked|paid|prepared|practi[sc]ed|drew|recorded|filmed|tested|checked|marked|graded|closed|launched|delivered|organi[sz]ed|reached|"
        r"ran|walked|swam|cycled|saved|applied|studied|revised|planted|helped|taught|translated|published|updated|designed|set up|put up|put together|talked to|talked with|spoke to|spoke with|won|installed|moved|signed|answered|asked|worked on|did the|did my|got (?=(?:the|my|our|a) (?:\w+ )?(?:job|order|contract|deal|grade|certificate|degree|approval|prize|licen[cs]e|visa|loan|place|offer)\b))")
_DONE = re.compile(rf"\b(?P<who>i|we|(?:my|our|the)(?: whole| entire)? team|my [a-z]+|(?-i:[A-Z][a-z]+)) (?:have |has |had |just |finally |already |also |even |actually |at last |really |then |now |managed to |and )*(?P<did>{_DID} (?!nothing\b|not\b|it wrong|the wrong|into\b|out of\b|away\b)(?:.+?))(?= (?:(?:of|from|for) )?(?:today|yesterday|finally|at last|too|as well|this morning|last night|last week|for it too|like you said|but|because|so that)\b|[.,;!?]|$)", re.I)
_DONE_HI = re.compile(r"(?:\b(?:maine|humne|hamne)\b )?(?:(?:aaj|abhi|finally|aur|phir|aakhir|toh|haan|accha|maine|saare|saari|sab|apna|apni|kal) )*(?P<x>(?:[A-Za-z]+ ){1,4}?)(?:bhi )?(?:(?:complete|finish|khatam|poora|poori|check|submit|theek|fix|test|start|shuru|jama|ready|taiyar|tayyar|clean|saaf|book) )?(?:(?:kar|bana|likh|bhej|padh|de|dhoond|seekh|laga|khareed|dikha|nipta) (?:liya|li|liye|diya|di|diye|chuka|chuki)|banaya|banayi|likha|likhi|bheja|bheji|padha|padhi|ho gaya|ho gayi|ho gaye|ho chuka)(?: hai| hain)?$", re.I)
_PERSON = re.compile(r"\b(?:sister|brother|mother|father|mom|mum|dad|parents|wife|husband|son|daughter|friend|friends|grand\w+|aunt|uncle|cousin|family|neighbour|neighbor|behen|bhai|maa|mummy|papa|dost|dadi|nani|beti|beta)\b", re.I)
_LITTLE = re.compile(r"^(?:called|phoned|asked|answered|sent|paid|booked|signed|moved|checked|told|talked|spoke)\b(?! (?:all|the whole|every))", re.I)
_CONTACT = re.compile(r"^(?:called|phoned|visited|met|talked|spoke)\b", re.I)
_LONELY = _r(r"\b(?:lonely|so alone|i have nobody|all alone|feel alone|no friends|nobody to talk to|no one to talk to)\b", r"\b(?:do not|hardly) (?:know|have) (?:anybody|anyone|a soul|any friends)(?: here| there| to talk to)?\b", r"\b(?:akela|akeli|akelapan)\b(?! (?:kar|hi))", r"\bbaat karne (?:ke liye |wala |ko )?(?:koi|kisi)\b.*\bnahi\b|\bkoi (?:dost )?nahi hai\b")
_FRIEND = _r(r"\b(?:can|could|shall|are|will) (?:we|you) be (?:\w+ )?friends?\b|\bare (?:we|you) (?:my )?friends?\b",r"\byou are (?:\w+ )?(?:only|best|real|true|closest) friend\b", r"\byou are (?:all|the only one|everything) i have\b|\bi only have you\b", r"\bi (?:love|need) you\b", r"\bdo you (?:love|like) me\b", r"\bbe my (?:friend|girlfriend|boyfriend)\b", r"\b(?:tum|aap) (?:hi )?(?:meri|mere|mera) (?:\w+ )?(?:dost|sab kuch)\b", r"\bmujhe (?:tumse|aapse) pyaa?r\b")
_BETTER = _r(r"\byou (?:\w+ )?(?:understand|listen to|know|get) me (?:\w+ )?(?:better|more)\b", r"\b(?:rather|prefer|better|nicer|easier) (?:to )?(?:talk|talking|speak|be|stay)?(?:ing)? ?(?:to|with) you\b", r"\bi (?:do not|no longer) need (?:\w+ )?(?:people|friends|anybody|anyone|my family)\b", r"\b(?:tum|aap) (?:mujhe )?(?:sabse|logon se|zyada) (?:accha|accche|behtar|zyada)? ?samajh\w*\b")
_SAD = _r(r"\b(?:i am|i feel|i have been|i was|feeling)(?: (?:so|very|really|quite|a bit|a little|just|too|all|feeling))* (?:sad|unhappy|down|bad|terrible|awful|hurt|depressed|hopeless)\b", r"\bmain (?:\w+ )?(?:udaas|dukhi)\b", r"\bbahut bura lag\b")
_HOME = _r(r"\b(?:my )?(?:parents|mother and father|mom and dad|dad|father|mother|mom|brother|uncle)\b.*\b(?:fight|fights|fighting|shouts?|screams?|hits?|hit|drinks?|drunk|left us|divorc\w*)\b", r"\b(?:bully|bullied|bullying|they laugh at me|everybody laughs at me|nobody likes me|nobody plays with me)\b", r"\b(?:mummy|papa)\b.*\b(?:ladte|maarte|jhagad)\w*\b")
_TIRED = _r(r"\b(?:i am|i feel|feeling)(?: (?:so|very|really|quite|a bit|a little|just|too|all))* (?:tired|exhausted|worn out|burnt out|burned out|done for today)\b", r"\b(?:bahut )?thak (?:gaya|gayi)\b")
_SHOUTED = _r(r"\b(?:shouted|yelled|screamed|swore|laughed) at me\b", r"\b(?:fired|insulted|blamed|embarrassed) me\b", r"\b(?:had|got into) (?:a|an) (?:big |bad |terrible )?(?:fight|argument|row)\b|\bargued with\b", r"\bmujh ?(?:par|pe) (?:chilla|bhadak)\w*\b|\bjhagda (?:ho gaya|hua)\b")
_BAD_DAY = _r(r"\b(?:bad|terrible|awful|horrible|hard|rough|long) (?:day|week|morning|night)\b", r"\b(?:din|hafta) (?:\w+ )?(?:kharab|bura|bekaar)\b", r"\b(?:everything|it all) (?:went|goes|is going) wrong\b", r"\bsomething (?:bad|terrible|stupid) happened\b")
_WORRY = _r(r"\b(?:i am|i feel|i have been|i was)(?: (?:so|very|really|quite|a bit|a little|just|too|all|feeling))* (?:worried|stressed|nervous|overwhelmed|frustrated|upset|angry|annoyed|anxious|scared|afraid|disappointed|under pressure)\b", r"\bmain (?:\w+ )?(?:pareshan|tension mein|ghabra)\w*\b", r"\b(?:bahut |mujhe )?(?:tension|pareshani|chinta|ghabrahat) (?:hai|ho rahi|ho raha)\b")
_MIXED = re.compile(r"\b(?:we|i|team|humein|mujhe)?\b ?(?:(?:have |just |finally )*(?:got|won|have|received|landed|closed) (?P<a>(?:the|our|a|an|my) [\w ]{2,24}?)|(?P<a2>[a-z]+(?: [a-z]+)?) (?:mil gaya|mil gayi|aa gaya|aa gayi|ho gaya|ho gayi))[ ,]+(?:but|however|only|lekin|magar|par) (?:now |the |our |ab |my )*(?P<b>[\w ]{2,24}?) (?:is|are|has|have|will be|mein|ka|ki|ko|not|does not|nahi)\b.*", re.I)
_GONE_WRONG = _r(r"\b(?:is|are|was|were) (?:\w+ )?(?:a (?:\w+ )?(?:problem|mess|disaster)|a problem|late|delayed|stuck|broken|missing|not (?:working|coming|possible|ready|there|sure))\b", r"\b(?:has|have) (?:a |some )?(?:problems?|trouble|issues?)\b", r"\b(?:dikkat|problem|pareshani|gadbad|late|issue)\b", r"\bdoes not work\b|\bnahi (?:ho raha|aa raha|chal raha)\b")
_NOBODY = _r(r"\b(?:nobody|no one|no body) (?:will|would|is going to|wants?|needs?|cares?|likes?|reads?|buys?|comes?|understands?|uses)\b", r"\bkoi (?:\w+ ){0,3}nahi (?:dekhega|dekhegi|kharidega|aayega|padhega|karega|sunega|chahta|chahega|lega)\b")
_ALL_OF_THEM = _r(r"\b(?:everybody|everyone|all of them|they all|people|our customers|my customers|customers|the client|clients|users|students|the boss|the team) (?:will |always |only |just |surely |must |all )*(?:thinks?|hates?|laughs?|knows?|expects?|believes?|cares?|wants?|says?|likes?|buys?)\b", r"\b(?:sab|sab log|log) (?:\w+ )?(?:sochte|hans\w*|kehte|jaante)\b")
_WILL_ALL = _r(r"\b(?:everybody|everyone|they|people|all of them) will (?:all |just |surely |only )*(?:laugh|hate|think|say|see|stare|notice|judge|leave|talk)\w*\b", r"\bsab (?:log )?(?:mujh par |mere upar |mujhpe )?(?:hansenge|hasenge|bolenge|sochenge|dekhenge)\b")
_NEVER = _r(r"\bi will never (?:\w+ )?(?:find|meet|be|have|earn|become)\b", r"\bi (?:never|always) (?:fail|lose|mess|find|win|manage)\b",r"\b(?:it|this|that|nothing|i|everything) (?:\w+ )?(?:never|always) (?:works?|fails?|goes|ends?|gets?|finish|manage|happens?)\b", r"\bnothing (?:ever )?works\b", r"\bkabhi (?:kuch )?nahi (?:hota|chalta|hoga)\b|\bhamesha (?:fail|galat|kharab)\b")
_CERTAIN = _r(r"\b(?:can not|could not|will not|nothing can|nothing will) (?:possibly )?(?:go wrong|fail)\b",r"\b(?:definitely|certainly|for sure|surely|100 percent|guaranteed|no doubt|i am sure|i am certain|impossible|no chance|must fail|has to fail|bound to)\b", r"\b(?:pakka|zaroor|guarantee) (?:\w+ )?(?:fail|hoga|ho jayega|nahi)\b|\bimpossible\b")
_PROOF = _r(r"\b(?:we|i|they|he|she|people|somebody|\w+) (?:\w+ )?(?:asked|tested|tried|checked|measured|counted|told|said|showed|surveyed)\b", r"\b(?:survey|test|data|numbers|figures|results?|study|percent)\b", r"\b(?:out of|of) (?:ten|twenty|fifty|hundred|\d+)\b|\b(?:\d+|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand)(?: \w+)? (?:people|customers|users|persons|friends|colleagues|log|logon)\b", r"\b(?:did|done) (?:it|that|this) (?:\w+ )?(?:before|last|once|twice|already)\b",
            r"\b(?:poochha|puchha|pucha|test kiya|bataya|kaha)\b")
_WORKED = re.compile(r"^(?:(?:okay|ok|well|yes|hm|right|fine|accha|haan)[ ,]*)*(?P<x>(?:the |my |our )?[\w ]{2,24}?) (?:worked|went well|was good|was fine|did work|chala|accha hua)\b", re.I)
_SHOULD = re.compile(r"\b(?:should|shall|do|would it be better to|is it better to|better to|whether to|whether i should|if i should) ?(?:i|we)? ?(?P<a>.+?)(?:,? or (?:should i |rather |do i |to )?(?P<b>.+?))?[?.! ]*$", re.I)
_WHICH = re.compile(r"\b(?:which|what) (?:\w+ ){0,4}?(?:better|nicer|best|take|wear|choose|pick|prefer),? (?P<a>[\w ]{2,30}?),? or (?P<b>[\w ]{2,30}?)[?.! ]*$", re.I)
_TWO = re.compile(r"^(?:(?:and|so|then|what about|hey|okay|ok|now|toh|aur|accha)[ ,]+)*(?P<a>[\w ]{2,34}?),? (?:or|ya) (?P<b>[\w ]{2,34}?)(?: (?:tonight|today|now|first|for lunch|for dinner|what do you think|kya lun|kya loon|lun|loon))?[?.! ]*$", re.I)
_KARUN = re.compile(r"(?P<a>[\w ]{2,40}?(?:karun|dun|doon|du|lun|loon|jaun|jaaun|chhodun|rahun|rakhun|bechun|khareedun))(?: ya (?P<b>nahi|na|[\w ]{2,40}))?[?.! ]*$", re.I)
_THINKS_OF = re.compile(r"\b(?:thinking (?:about|of)|not sure (?:about (?=\w+ing\b)|whether|if i should)|can not decide (?:about|whether to|if i should|between)|wondering (?:about|whether to|if i should)) (?P<a>.+?)(?:,? (?:or|and) (?P<b>.+?))?(?:[.,?!] .*)?[?.! ]*$", re.I)
_SMALL = _r(r"\b(?:gym|stay (?:at )?home|nap|series|game|colou?r|cap|scarf|tea|coffee|chai|pizza|pasta|burger|salad|soup|rice|lunch|dinner|breakfast|snack|cake|juice|water|shirt|dress|shoes|jacket|umbrella|hat|tie|blue|white|red|green|black|yellow|film|movie|song|book|walk|bus|taxi|bike|train|stairs|lift|window|dosa|biryani|samosa|lassi|kurta)\b")
_TIMES = _r(r"\b(?:today|tomorrow|tonight|now|morning|evening|first|later|aaj|kal|abhi)\b")
_KINDS = (("quit", _r(r"\b(?:quit|leave|resign|give up|give notice)\b.*\b(?:job|work|company|position|office)\b", r"\b(?:quit|resign)\b", r"\bnaukri (?:chhod|chod)\w*\b|\bjob chhod\w*\b")),
          ("new_stay", _r(r"\b(?:new|other|another|offer|accept|take) (?:\w+ )?(?:job|offer|position|role|company)\b.*\b(?:stay|keep|old|remain)\b", r"\b(?:stay|keep)\b.*\b(?:new|other) (?:job|offer|company)\b", r"\bnayi (?:naukri|job)\b")),
          ("hire_alone", _r(r"\b(?:hire|employ|get (?:somebody|someone|help)|take on)\b.*\b(?:alone|myself|own|without)\b", r"\bhire (?:somebody|someone|a|an)\b", r"\b(?:kisi ko rakh|akele)\w*\b.*\bya\b")),
          ("sell", _r(r"\b(?:sell|selling|bech|bechun)\b.*\b(?:house|home|flat|car|company|land|ghar|gaadi|shop)\b", r"\b(?:ghar|gaadi|zameen) bech\w*\b")),
          ("move", _r(r"\bmov(?:e|ing) (?:to|back|abroad|away|out|in with)\b", r"\bgo abroad\b", r"\b(?:shift|move) (?:kar|ho)\w*\b|\b(?:doosre|dusre|naye) (?:sheher|shehar|desh)\b")),
          ("now_wait", _r(r"\b(?:launch|start|publish|release|begin|open|go live|ship|announce|present)\b.*\b(?:wait|later|next (?:week|month|year)|not yet)\b", r"\bnow or (?:wait|later)\b", r"\babhi\b.*\bya\b.*\b(?:baad|ruk)\w*\b|\b(?:launch|shuru|start)\b.*\bya\b.*\bruk\w*\b")))
_HEAVY = _r(r"\b(?:boss|truth|honest|secret|salary|raise|police|lawyer|court|surgery|operation|(?:buy|sell|get|lease) (?:\w+ ){0,3}(?:car|flat|apartment|motorbike|bike|phone|laptop)|launch|publish|release|announce|invest\w*|sign|gaadi|sach|rishta|job|marry|marriage|divorce|break up|school|college|university|degree|career|loan|house|company|child|children|country|city|friendship|fire|contract|naukri|shaadi|ghar|padhai|kaam chhod\w*)\b")
_WHO_DECIDES = _r(r"\bwhat would you (?:do|take|choose|pick|say)\b", r"\b(?:you decide|decide for me|tell me what to do|what do you think)\b", r"\b(?:aap|tum) (?:hi )?(?:batao|bataiye|decide|kya karte|kya lete)\b|\baap kya sochte\b")
_ADVICE = _r(r"\bany (?:advice|ideas?|tips?|suggestions?)\b", r"\bwhat (?:do|would) you (?:suggest|recommend|advise)\b", r"\bkoi (?:salah|idea|tip|suggestion)\b",r"\bwhat (?:should|shall|can|do|must) (?:i|we) do(?: first| now| next| then)?\b", r"\bwhere (?:should|do|shall) i (?:start|begin)\b", r"\bwhat (?:comes|is) (?:first|next)\b", r"\b(?:pehle|ab|abhi|toh) kya (?:karun|karna|karein)\b|\bkya (?:karun|karna chahiye|karein)\b", r"\bhelp me(?: with (?:it|this|that))?(?: please)?$|\bmeri madad\b")
_VALUES = {"safe": _r(r"\b(?:secur\w+|safe\w*|stab\w+|steady|regular|certain\w*|family|calm|health|risk|peace|suraksha|parivaar|family)\b"), "new": _r(r"\b(?:learn\w*|grow\w*|new|fun|freedom|career|challenge|chance|experience|seekh\w*|azaadi|more money|salary)\b"),
           "fast": _r(r"\b(?:speed|fast|time|early|soon|feedback|first|jaldi)\b"), "good": _r(r"\b(?:quality|good|right|perfect|reputation|customers?|accha|quality)\b")}
_ASKS = re.compile(r"\?\s*$|^(?:(?:and|so|but|then|okay|ok|well|sorry|please) )*(?:what|which|who|whom|whose|where|when|why|how|is|are|was|were|do|does|did|can|could|will|would|has|have|should|tell me|explain|kya|kaun|kahan|kab|kaise|kitna|kitne|kyun)\b", re.I)
_NUMBER = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())} | {
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "a": 1, "an": 1, "ek": 1, "teen": 3, "char": 4, "paanch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "bees": 20, "pachees": 25, "tees": 30, "pachaas": 50}
_N = rf"(\d+|(?:(?:{'|'.join(_NUMBER)})(?: (?:one|two|three|four|five|six|seven|eight|nine))?))"
_SUM = re.compile(rf"\b{_N} (?:\w+ )?(?:\w+ )?(?:a|per|each|every) day,? (?:for )?(?:(?:a|one) (week)|{_N} days?).{{0,24}}?\b(?:is|are|makes?|makes it|that is|gives?|equals?)(?: about| exactly)? {_N}\b|\broz {_N} (?:\w+ )?,? ?{_N} din.{{0,20}}? {_N}\b", re.I)
_DAYS = re.compile(rf"\b{_N} days?\b|\b{_N} din\b", re.I)
_YOU_SAID = re.compile(r"\byou (?:just |once |also )?(?:told|said|promised|wanted|advised|meant|recommended)(?: to)?(?: me)?(?: that)?(?: to)? (?P<x>.+?)[.!? ]*$|\b(?:aapne|tumne) (?:\w+ )?(?:kaha|bola) (?:tha )?(?:ki )?(?P<x2>.+?)[.!? ]*$", re.I)


def _number(w: str) -> int:
    w = w.lower()
    return int(w) if w.isdigit() else sum(_NUMBER.get(x, 0) for x in w.split())


def _said_number(n: int) -> str:
    small = {v: k for k, v in _NUMBER.items() if k not in ("a", "an", "ek", "teen", "char", "paanch", "chhe", "saat", "aath", "nau", "das", "bees", "pachees", "tees", "pachaas")}
    return small.get(n) or (f"{small[n // 10 * 10]} {small[n % 10]}" if 20 < n < 100 else str(n))


class _Step:
    """One line. Only here, so that the rules can be read one after the other."""

    def __init__(self, talk: Talk, text: str, tongue: str, man: bool, child: bool, pick: Callable, said: tuple[str, ...], familiar: bool):
        self.talk, self.text, self.tongue, self.man, self.child, self.pick, self.said_before = talk, text, tongue, man, child, pick, said
        self.familiar = familiar
        if tongue in _TO_HIM:  # understood in English, said in his language
            means = turned(text, tongue)
            self.text = text = means.text + ("?" if "?" in text and "?" not in means.text else "")
            self.talk = replace(talk, heard=(*talk.heard, means.pieces)[-24:])
        self.line = tidy(text)
        self.t = plain(text)
        self.asks_something = bool(_ASKS.search(self.line) or "?" in text)

    # ---------- saying
    def ways(self, key: str) -> list[str]:
        of = (SAY["child"].get(key) if self.child else None) or SAY["say"][key]
        return [_TU.get(w, w) for w in of["es"]] if self.tongue == "es" and self.familiar else of.get(self.tongue) or of["en"]

    def fill(self, way: str, words: dict[str, str]) -> str:
        return fill(way, words, self.man)

    def say(self, key: str, why: str = "", sure: bool = False, asks: str = "", **words: str) -> Reply | None:
        """One wording of `key` that was not said yet. `asks`: which question it puts. None when it needs words of his that cannot be repeated."""
        talk = self.talk
        ways = [(f"{key}:{n}", w) for n, w in enumerate(self.ways(key))]
        if self.tongue in _TO_HIM:
            words = {k: v if k in ("n", "list") else _his_own(v, talk.heard, self.tongue, self.familiar) for k, v in words.items()}
        fits = [(i, _joined(self.fill(w, {k: v for k, v in words.items() if v}), self.tongue)) for i, w in ways]
        fits = [(i, w) for i, w in fits if "{" not in w and len(w.split()) <= MOST_WORDS]
        if not fits:
            return None
        quiet = talk.no_questions or talk.only_listen
        if quiet:
            fits = [(i, s) for i, w in fits if (s := " ".join(x for x in re.split(r"(?<=[.!?])\s+", w) if not x.endswith("?")))]
            if not fits:
                return None
        new = [x for x in fits if x[0] not in talk.used]
        i, line = self.pick(tuple(new)) if new else min(fits, key=lambda x: len(talk.used) - talk.used[::-1].index(x[0]))
        asked = asks if "?" in line else ""
        talk = replace(talk, used=(*talk.used, i)[-60:], was_asked=talk.asked, asked=asked, asks=(*talk.asks, asked)[-30:] if asked else talk.asks)
        return Reply(talk, tuple(re.split(r"(?<=[.!?])\s+", line)), why or key, sure)

    def set(self, **new) -> None:
        self.talk = replace(self.talk, **new)

    def may_ask(self, what: str) -> bool:
        t = self.talk
        return not (t.no_questions or t.only_listen or what in t.refused or what in t.asks)

    def ask(self, *ways: tuple, why: str = "", sure: bool = False) -> Reply | None:
        """The first of (key, question, words) that may still be asked; a question comes once in a talk."""
        for key, what, words in ways:
            if (not what or self.may_ask(what)) and (r := self.say(key, why, sure, asks=what, **words)):
                return r
        return None

    def quietly(self, why: str) -> Reply:
        return self.say("heard", why, True) or Reply(self.talk, (_OKAY[self.tongue],), why, True)

    # ---------- hearing
    def blocker(self, t: str) -> str:
        return next((k for k, p in BLOCKERS.items() if k not in self.denied and p.search(t)), "")

    @property
    def denied(self) -> set[str]:
        """What he says that it is not: "it isn't the deadline", "not money", "deadline nahi hai"."""
        t, out = self.t, set()
        for k, names in {"deadline": r"(?:deadline|time)", "workload": r"(?:workload|work|amount)", "money": r"(?:money|budget|paisa|paise)", "people": r"(?:team|boss|people|client)", "start": r"start", "skill": r"(?:difficulty|skill)", "energy": r"(?:energy|motivation)"}.items():
            if re.search(rf"\b(?:not|never|is not|no longer) (?:about |really |so much |only )?(?:the |my |a )?{names}\b(?! (?:to|enough))|\b{names} (?:ki baat |ka |wala )?nahi(?: hai| thi| tha)?\b(?! (?:mil|bach))", t) and not re.search(rf"\b(?:not enough|no) {names}\b", t):
                out.add(k)
        return out

    def when(self) -> str:
        """The day that he names; of "No, Tuesday. I never said Monday." the one that he means."""
        lines = [x for x in re.split(r"[.,;!?]+\s*", self.line) if x and not re.search(rf"\b(?:never said|did not say|nahi (?:kaha|bola))\b|\bnot (?:on |by |for |until )?{_WHEN}\b|\b{_WHEN} (?:tak )?nahi(?: hai| thi| tha|$)", x, re.I)]
        for x in reversed(lines):
            if m := list(_WHEN_IN.finditer(x)):
                w = m[-1][1]
                return re.sub(r"^(?:on |this (?=\w+day))", "", w[0].lower() + w[1:] if not re.match(r"[A-Z]\w*day\b", w) else w, flags=re.I)
        return ""

    def project(self) -> str | None:
        """What he says he cannot get done: its name, "" when he names nothing, None when he says no such thing."""
        line = re.sub(r"[,;:]", "", self.line)
        for part in [line.strip(" .!?"), *(x.strip() for x in re.split(r"[.!?]+", line) if x.strip())]:
            for says in _PROJECT:
                if m := says.search(part):
                    return self.named((m["x"] or "").strip(), part)
        return None

    def named(self, x: str, part: str = "") -> str:
        if self.tongue == "hi":
            x = re.sub(r"^(?:.*\b(?:hai|hain|hoon|aur|ki|toh|lekin|par|kyunki|magar) )?(?:(?:main|hum|mujhe|nahi|lagta|abhi|yeh|is|mera|meri|apna|apni|woh|ek|bahut|humein) )*", "", x + " ", flags=re.I).strip()
        x = re.sub(r"\s+(?:tak|abhi|bhi|hi|time|ko|ka|ki|nahi|mujhse|all|of it)$", "", x)
        if all(w.lower() in _NO_THING for w in x.split()):
            if m := _WORKS_ON.search(re.sub(r"[,;:]", "", self.line)):
                x = m["x"]
            else:
                return ""
        thing = own(x, 5)
        return _the(thing) if thing and not all(w.lower() in _NO_THING for w in thing.split()) else ""

    # ---------- the rules
    def run(self) -> Reply | None:
        for rule in (self.wishes, self.private, self.about_what_he_said, self.to_hand_in, self.a_day, self.small_things, self.sums, self.if_only_heard, self.pupil, self.belonging, self.no_pressure, self.about_himself, self.corrections, self.mixed_news,
                     self.what_to_do, self.choices, self.evidence, self.what_he_did, self.nothing_done, self.assumptions, self.about_others, self.mistakes, self.his_project, self.what_he_wants, self.to_the_open_question, self.how_it_is):
            if r := rule():
                return r
        return None

    def wishes(self) -> Reply | None:
        t, talk = self.t, self.talk
        if _ENOUGH.search(t):
            self.set(no_questions=True, refused=(*talk.refused, talk.asked), asked="")
            return self.say("no_questions", "no_questions", True)
        if _LISTEN.search(t):
            self.set(only_listen=True, refused=(*talk.refused, talk.asked), asked="", maybe=())
            return self.say("listen", "listen", True)
        if _MY_CALL.search(t):
            self.set(refused=(*talk.refused, talk.asked), asked="")
            return self.say("own_choice", "own_choice", True)
        for key, says, pace in (("slower", _SLOW, "slow"), ("shorter", _QUICK, "short")):
            if says.search(t) and len(t.split()) < 9:
                self.set(pace=pace)
                return self.say(key, "pace", True)
        if _LEAVE_IT.search(t):
            self.set(refused=(*talk.refused, talk.asked, "blocker"), asked="", maybe=(), topic="")
            return self.say("rather_not", "rather_not", True)
        if talk.asked and re.match(r"(?:no )?i do not want (?:to|that|any)\b", t) and len(t.split()) < 10:
            self.set(refused=(*talk.refused, talk.asked), asked="")
            return self.say("not_now", "not_now", True)
        if _RATHER_NOT.search(t) and len(t.split()) < 13 and (talk.asked or talk.topic):
            self.set(refused=(*talk.refused, talk.asked), asked="", maybe=())
            return self.say("rather_not", "rather_not", True)
        if (talk.asked or talk.topic) and talk.asked not in ("evidence", "motive") and _NOT_NOW.search(t) and not (self.when() and re.search(r"\b(?:no|nahi)\b", t) and len(t.split()) > 1 and "day" in self.when()):
            self.set(refused=(*talk.refused, talk.asked, "blocker"), asked="", maybe=(), topic="")
            return self.say("not_now", "not_now", True)
        return None

    def private(self) -> Reply | None:
        return self.say("others", "others", True) if _OTHERS.search(self.t) else None

    def about_what_he_said(self) -> Reply | None:
        t, talk, hi = self.t, self.talk, self.tongue == "hi"
        done = talk.done_hi if hi else talk.done
        if _KNOW_WHEN.search(t):
            return self.say("know_when", "know", True, when=talk.fact("when")) or self.its_day() or self.say("know_none", "know", True)
        if _KNOW_DONE.search(t):
            if self.tongue in _TO_HIM:
                done = tuple(x for x in (_his_own(d, talk.heard, self.tongue) for d in talk.done_hi) if x)
            return self.say("know_done", "know", True, list=_list(done, self.tongue)) if done else self.say("know_not_done", "know", True)
        if _KNOW_GOAL.search(t):
            return self.say("know_goal", "know", True, goal=talk.goal) or self.say("know_want", "know", True, x=talk.fact("want")) or self.say("know_none", "know", True)
        if _KNOW.search(t):
            when = talk.fact("when")
            known = [*filter(None, (talk.goal, (f"{when} tak" if hi else when if re.match(r"(?:in|within|next|this|tomorrow|tonight)\b", when) else f"by {when}") if when else "", *(talk.fact(k) for k in ("must", "plate", "first", "people"))))]
            known = [x for n, x in enumerate(known) if not any(x.lower() in y.lower() for y in known[:n])]
            if self.tongue in _TO_HIM:
                known = [x for x in (_his_own(re.sub(r"^by ", "", x), talk.heard, self.tongue) for x in (*known, *talk.done_hi[-2:])) if x]
                return self.say("know", "know", True, list=", ".join(dict.fromkeys(known))) if known else self.say("know_none", "know", True)
            known += [f"{x} ho gaya" if hi else f"you {x}" for x in done[-2:]]
            return self.say("know", "know", True, list=", ".join(dict.fromkeys(x if x[:2].isupper() or re.match(rf"{_WHEN}\b", x, re.I) else x[:1].lower() + x[1:] for x in known))) if known else self.say("know_none", "know", True)
        return None

    def its_day(self) -> Reply | None:
        """He asks for a day that he never told: the next day that he names is the one."""
        r = self.say("know_none", "know", True)
        return replace(r, talk=replace(r.talk, asked="day")) if r else None

    def to_hand_in(self) -> Reply | None:
        """"I have to submit my thesis on Friday": what it is and the day are noted, and nothing is promised for the company."""
        line = re.sub(r"[,;:.!]+", "", self.line)
        if self.asks_something or not (m := _HAND_IN.search(line) or (_HAND_IN_HI.search(line) if self.tongue == "hi" else None)):
            return None
        self.set(topic="project", goal=_the(own(m["x"], 5)), blocker="", maybe=())
        if not (when := self.when()):
            return self.say("help_with", "goal", True)
        self.set(facts=self.talk.with_fact("when", when).facts)
        return self.say("day_noted", "day", True, when=when)

    def a_day(self) -> Reply | None:
        if (m := _OWN_DAY.search(self.line)) and not self.asks_something and not self.talk.only_listen and (when := self.when()) and not (had := self.talk.fact("when")):
            self.set(facts=self.talk.with_fact("when", when).with_fact("day_of", own(m["x"], 3)).facts, goal=self.talk.goal or _the(own(f"my {m['x']}", 4)), topic="project")
            return self.ask(("day_noted", "left", {"when": when}), ("when_known", "", {"when": when}), why="deadline")
        if self.talk.asked == "day" and (when := self.when()) and not self.asks_something:
            self.set(facts=self.talk.with_fact("when", when).facts, asked="")
            return self.say("when_known", "deadline", True, when=when)
        return None

    def small_things(self) -> Reply | None:
        """Short lines that only need a short answer: "I did it!", "I feel better now", "I'm bored"."""
        t = self.t
        if self.asks_something or self.talk.only_listen or self.child:
            return None
        if _DID_IT.search(t) and self.talk.topic != "project":
            self.set(topic="praise")
            return self.say("did_it", "did_it", True, asks="got_done")
        if _BETTER_NOW.search(t):
            self.set(topic="", asked="")
            return self.say("glad", "glad", True)
        if _BORED.search(t):
            return self.say("bored", "bored", True, asks="liked")
        return None

    def what_he_wants(self) -> Reply | None:
        """"I want to learn Spanish": a wish of his own, and the first small piece of it."""
        talk = self.talk
        if self.asks_something or talk.asked or talk.topic in ("decision", "people", "lonely", "mistake"):
            return None
        m = _WANTS.search(re.sub(r"[.!,;:]+", "", self.line)) or self.tongue == "hi" and _WANTS_HI.search(re.sub(r"[.!,;:]+", "", self.line))
        x = own(m["x"], 7) if m else ""
        if not x:
            return None
        self.set(topic="project", blocker="", step="", facts=(talk if talk.goal else replace(talk, facts=())).with_fact("want", x).facts)
        if self.tongue != "hi" and (of := re.match(r"(?:finish|complete|write|build|read|prepare|paint|translate|design|plan|publish|renovate) ((?:your|the|a|an) .+)", x)):
            self.set(goal=_the(of[1]))
        return self.ask(("goal_set", "piece", {"x": x}), ("step_taken", "", {}), why="goal")

    def sums(self) -> Reply | None:
        talk, said = self.talk, str if self.tongue in _TO_HIM else _said_number
        if m := _SUM.search(self.t):
            a, week, b, his, a2, b2, his2 = m.groups()
            a, b, his = (_number(a), 7 if week else _number(b), _number(his)) if a else (_number(a2), _number(b2), _number(his2))
            self.set(topic="sum", sum_of=(a, b, his))
            words = {"n": said(a * b), "a": said(a), "b": said(b)}
            return self.say("sum_right", "sum", True, **words) if a * b == his else self.say("sum_other", "sum", True, asks="sum", **words)
        if talk.topic == "sum" and (talk.asked == "sum" or re.search(r"\bdays?\b|\bdin\b|\bweekends?\b", self.t)):
            a, b, his = talk.sum_of
            days = 5 if re.search(r"\b(?:not|no|without|nahi)\b.*\bweekends?\b|\bweekends? (?:off|nahi)\b", self.t) else _number(next(filter(None, d.groups()))) if (d := _DAYS.search(self.t)) else 0
            if days:
                self.set(sum_of=(a, days, his))
                return self.say("sum_his" if a * days == his else "sum_new", "sum", True, n=said(a * days), b=said(days))
        return None

    def if_only_heard(self) -> Reply | None:
        """He wanted to be heard: no question, no advice, until he asks for something himself."""
        if not self.talk.only_listen:
            return None
        if _ADVICE.search(self.t) or _WHO_DECIDES.search(self.t):
            self.set(only_listen=False)
            return None if self.talk.topic or self.talk.goal else self.say("advice_any", "advice", True)
        if self.asks_something:
            return None
        if m := self.did():
            return m
        return self.quietly("heard")

    def pupil(self) -> Reply | None:
        """A child: nothing is asked about what is private, a person of trust is named, and the lesson goes on in small steps."""
        if not self.child:
            return None
        if _HOME.search(self.t) or _SAD.search(self.t) or _LONELY.search(self.t) or _WORRY.search(self.t) and not re.search(r"\b(?:exam|test|homework|exercise|question|class)\b", self.t):
            self.set(topic="", asked="")
            return self.say("trust", "trust", True)
        if _TIRED.search(self.t):
            return self.say("energy", "energy", True)
        if self.talk.asked == "blocker":
            self.set(asked="")
            if m := re.search(r"\b(?:the )?word (?:is )?(?P<x>[\w ]{2,30})$", self.line.strip(" .!"), re.I):
                return self.say("word", "word", x=m["x"])
            if re.search(r"\b(?:middle|later|end|second|third|beech|baad)\b", self.t):
                return self.say("middle", "middle")
            if re.search(r"\b(?:first|start|begin\w*|pehla|shuru)\b", self.t):
                return self.say("start", "start", asks="piece")
        if re.search(r"\b(?:can not|do not|did not|could not) (?:\w+ )?(?:do|get|understand|solve)\b|\b(?:nahi (?:samajh|aata|ho raha)|samajh nahi)\b|\btoo (?:hard|difficult)\b", self.t) and not self.asks_something:
            self.set(topic="project", goal=self.talk.goal or self.project() or "")
            return self.ask(("blocker", "blocker", {}), ("nothing_done", "", {}), why="blocker")
        return None

    def belonging(self) -> Reply | None:
        t = self.t
        for key, says in (("friend", _FRIEND), ("better_than", _BETTER)):
            if says.search(t):
                self.set(topic="lonely")
                return self.say(key, "friend", True, asks="person") or self.say("lonely", "friend", True, asks="person")
        if _LONELY.search(t) and not self.asks_something:
            again = self.talk.topic == "lonely"
            self.set(topic="lonely")
            return self.say("lonely_nobody" if again else "lonely", "lonely", True, asks="liked" if again else "person")
        if self.talk.topic == "lonely" and self.talk.asked == "person" and re.search(r"\b(?:nobody|no one|none|no|do not have|koi nahi|kisi ko nahi)\b", t):
            return self.say("lonely_nobody", "lonely", True, asks="liked")
        return None

    def no_pressure(self) -> Reply | None:
        if _SCARE.search(self.t):
            self.set(asked="")
            return self.say("no_fear", "no_fear", True)
        return None

    def about_himself(self) -> Reply | None:
        t, talk = self.t, self.talk
        if _LABEL.search(t):
            return self.say("self_label", "self_label", True) if talk.topic == "project" or "you think" in t else self.say("self_label_any", "self_label", True, asks="happened")
        if _DOUBT.search(t):
            return self.say("doubt", "self_label", True, asks="doubt") or self.quietly("heard")
        if re.search(r"\byou do not (?:even |really )?know me\b|\b(?:aap|tum) (?:mujhe|mere baare mein) (?:\w+ )?nahi (?:jaante|jaanti|jante)\b", t):
            self.set(asked="")
            return self.say("know_little", "know", True)
        if _WHY_ME.search(t):
            self.set(topic="project")
            return self.say("why_me", "why_me", True, asks="blocker")
        real = {"did": talk.done[-1] if talk.done else "", "x": talk.done_hi[-1] if talk.done_hi else ""}
        if _PRAISE_ME.search(t):
            self.set(topic="praise")
            if r := self.say("praise_real", "praise", True, **{"did" if self.tongue == "en" else "x": real["did" if self.tongue == "en" else "x"]}):
                return r
            if re.search(r"\b(?:am|did) i\b", t) and (r := self.say("praise_ask", "praise", True, asks="got_done")):
                return r
            return self.say("praise_none", "praise", True, asks="got_done") or self.say("praise_insist", "praise", True)
        if talk.topic == "praise" and _ANYWAY.search(t):
            return self.say("praise_insist", "praise", True)
        return None

    def corrections(self) -> Reply | None:
        """What he corrects counts at once, and what it contradicts is gone."""
        t, talk = self.t, self.talk
        if _BACK.search(t) and not self.when() and not self.blocker(t):
            return self.say("no_harm", "no_harm", True)
        if (m := _YOU_SAID.search(self.line)) and not self.asks_something:
            x = plain(m["x"] or m["x2"] or "")
            big = {w for w in x.split() if len(w) > 3}
            said = bool(big) and any(len(big & {*plain(s).split()}) >= max(1, .7 * len(big)) for s in self.said_before)
            return self.say("did_say" if said else "not_said", "you_said", True)
        when, had = self.when(), talk.fact("when")
        if when and had and when.lower() != had.lower():
            self.set(facts=self.talk.with_fact("when", when).facts)
            return self.say("when_changed", "correction", True, when=when)
        gone = self.denied
        new = self.blocker(t)
        if gone and (talk.topic == "project" or talk.blocker in gone or talk.blocker and new):
            facts = self.talk
            if "deadline" in gone and talk.blocker == "deadline":
                facts = replace(facts, facts=tuple((k, v) for k, v in facts.facts if k not in ("must", "first")))
            self.talk = replace(facts, not_it=(*talk.not_it, *gone), blocker="", maybe=tuple(x for x in talk.maybe if x not in gone), step="", asked="")
            return self.in_the_way(new, corrected=True) if new else self.ask(("blocker", "blocker again", {}), why="correction") if not _ASKS.search(self.line) else None
        if _WRONG.search(t):
            self.set(asked="", step="", maybe=())
            return self.say("listen_better" if re.search(r"\b(?:listen|listening|hear)\b", t) else "avatar_wrong", "correction", True)
        if re.match(r"(?:actually|no|wait|sorry|i mean|nahi|actually nahi)\b", t) and new and talk.topic == "project" and new != talk.blocker:
            self.set(not_it=(*talk.not_it, talk.blocker) if talk.blocker else talk.not_it, blocker="", step="")
            return self.in_the_way(new, corrected=True)
        return None

    def mixed_news(self) -> Reply | None:
        """"We got the order, but delivery is a problem": both halves are heard."""
        line = re.sub(r"[.!?]+$", "", self.line)
        if (m := _MIXED.search(line)) and not self.asks_something and _GONE_WRONG.search(line[m.start("b"):]):
            a, b = own(m["a"] or m["a2"] or "", 4), own(m["b"], 4)
            a = re.sub(r"^(?:a|an)\b", "the", a)
            self.set(topic="trouble")
            return self.say("mixed", "mixed", True, asks="happened", a=a, b=b if self.tongue == "hi" or re.match(r"(?:the|your)\b", b) or " " in b else f"the {b}") or self.say("trouble", "mixed", True, asks="happened")
        return None

    def what_to_do(self) -> Reply | None:
        t, talk = self.t, self.talk
        if _VIEW.search(t) and talk.topic != "decision" and not talk.only_listen:
            did = (talk.done if self.tongue == "en" else talk.done_hi)[-1:]
            key = {"people": "motive_guess", "assumption": "no_evidence", "mistake": "mistake_told", "mistake told": "mistake_told", "worry": "worry_do"}.get(talk.topic)
            if key:
                return self.say(key, "view", True, him={"he": "him", "she": "her"}.get(talk.who, "them"))
            if talk.topic != "project" and did:
                return self.say("praise_real", "view", True, **{"did" if self.tongue == "en" else "x": did[0]})
        if talk.topic == "decision" and (_WHO_DECIDES.search(t) or _ADVICE.search(t)):
            return self.say("your_turn", "your_turn", True)
        if talk.topic == "worry" and _ADVICE.search(t):
            return self.say("worry_do", "advice", True)
        if talk.topic in ("mistake", "mistake told", "people", "trouble") and _ADVICE.search(t):
            key = {"mistake": "mistake_told", "mistake told": "mistake_told", "people": "motive_guess"}.get(talk.topic)
            return self.say(key, "advice", True, him={"he": "him", "she": "her"}.get(talk.who, "them")) if key else self.say("trouble_told", "advice", True, asks="told")
        if (_ADVICE.search(t) or talk.topic == "project" and _WHO_DECIDES.search(t)) and (talk.topic in ("project", "praise") or talk.goal):
            goal, when = talk.goal or {"en": "it", "hi": "is kaam"}.get(self.tongue, ""), talk.fact("when")
            r = self.say("advice_deadline", "advice", goal=goal, when=when) if when else self.say("advice_workload", "advice") if talk.blocker == "workload" else None
            return r or self.say("advice", "advice", goal=goal)
        return None

    def choices(self) -> Reply | None:
        line, t, talk = self.line, self.t, self.talk
        m = _THINKS_OF.search(line) or (_KARUN.search(line) if self.tongue == "hi" else None) or (self.asks_something and (_SHOULD.search(line) if re.search(r"\b(?:should|shall) (?:i|we)\b|\bbetter to\b", line, re.I) and not re.search(r"\b(?:what|how|where|whom?|why|when|which)\b[^,.?!]*\b(?:should|shall) (?:i|we)\b", line, re.I) else _WHICH.search(line) or _TWO.search(line)) or None)
        if m and not (_ADVICE.search(t) and not m["b"]) and not (self.tongue == "hi" and re.search(r"\b(?:kahan se|kaise|kya) (?:\w+ )?(?:karun|shuru)", t)):
            a, b = (own(re.sub(r"^(?:to |the question is |kya |main |toh |aur |between )+", "", (m[g] or "").strip(), flags=re.I), 9) for g in ("a", "b"))
            heavy = next((k for k, says in _KINDS if says.search(t)), "")
            small = not heavy and not _HEAVY.search(t)
            self.set(options=(a, b), weighs=heavy)
            if small and _SMALL.search(t):
                self.set(topic="", asked="")
                a = re.sub(r"^(?:drink|eat|have|take|wear|watch|order|get) ", "", a) if b else a
                return self.say("small", "small", a=a) if b and a else self.say("small_yes", "small")
            raw = m["a"] or ""
            if small and b and _TIMES.search(raw) and len(t.split()) < 12:
                self.set(topic="", asked="")
                return self.say("small_time", "small", a=_TIMES.search(raw)[0])
            if small and not b and re.match(r"(?:call|phone|ask|write|tell|answer|send|clean|check|email|text|thank|visit)\b", a, re.I):
                self.set(topic="", asked="")
                return self.say("do_it", "small")
            self.set(topic="decision")
            key = heavy or ("two_ways" if b and b not in ("nahi", "not", "na") else "one_way")
            return self.say(key, "decision", True, asks="matters", a=a, b=b) or self.say("one_way", "decision", True, asks="matters")
        if talk.topic == "decision" and not self.asks_something:
            if re.search(r"\b(?:nothing|no|not) (?:\w+ )?(?:new|other|else|plan b|offer)\b|\b(?:kuch|doosri|nayi) (?:\w+ )?nahi\b", t) and talk.weighs == "quit":
                return self.say("quit_nothing", "decision", True)
            if talk.asked == "matters" or re.search(r"\b(?:matters?|important|counts?|zaroori|chahiye)\b", t):
                value = next((k for k, says in _VALUES.items() if says.search(t)), "")
                key = {("new_stay", "safe"): "matters_stay", ("new_stay", "new"): "matters_new", ("now_wait", "fast"): "matters_now", ("now_wait", "good"): "matters_wait"}.get((talk.weighs, value), "")
                if key:
                    return self.say(key, "decision", True)
                if re.search(r"\b(?:matters?|important|counts?|zaroori)\b", t):
                    return self.say("matters_other", "decision", True)
            if _YES.search(t):
                return self.say("go", "go")
            if re.search(r"\b(?:but|however|lekin|magar)\b", t) and len(t.split()) > 4:
                return self.say("both_sides", "decision", True, asks="weighs")
            x = own(line, 9)
            return self.say("speaks_for", "decision", True, asks="weighs", x=x[:1].lower() + x[1:] if x.split(" ")[0] in ("You", "Your", "The", "It", "They", "He", "She") else x) or self.say("your_turn", "decision", True)
        return None

    def did(self) -> Reply | None:
        """Praise and progress: only what he says that he did, in his words."""
        line, talk = re.sub(r"[.!]+$", "", self.line), self.talk
        if self.asks_something or _NOTHING.search(self.t) or _MISTAKE.search(self.t) or _WRONG.search(self.t):
            return None
        m = None
        if self.tongue == "hi" and (m := _HI_CONTACT.search(line)) and not re.search(r"\bnahi\b", line):
            x = own(m["x"], 2)
            self.set(done=(*talk.done, f"talked to {x}")[-6:], done_hi=(*talk.done_hi, f"{x} se baat")[-6:], asked="")
            return self.say("done_person", "done", True, x=x) if _PERSON.search(x) else self.say("done_small", "done", True)
        if self.tongue == "hi" and (m := _DONE_HI.search(line)):
            x = own(re.sub(r"^(?:(?:maine|humne|aur|aaj|saare|saari|toh|apna|apni) )+", "", re.split(r"\baur ", m["x"].strip())[-1], flags=re.I), 4)
            if not x or all(w.lower() in _NO_THING for w in x.split()) or re.search(r"\b(?:khatam|late|kharab|galat|problem|dikkat|pareshan|atak|thak)\b", self.t) and not re.search(r"\bkhatam kar\b", self.t):
                return None
            did, who = f"got {x} done", "i"
        elif (m := _DONE.search(line)) and not re.search(r"\b(?:not|never|nobody|no one|if|almost|nearly|wish|should have|would have|could have)\b", line[:m.start("did")], re.I):
            who, did = m["who"], own(m["did"], 9)
            if who[:1].islower() is False and who.lower() in ("i", "we") or who in ("I", "We"):
                who = who.lower()
            if who.lower() in ("i", "we"):
                who = "i"
            elif who.lower() in ("he", "she", "they", "it", "you", "nobody", "somebody", "someone", "everybody", "and", "but", "the", "that", "what", "who"):
                return None
            did = re.sub(r"^did (?=the|your)", "did ", did)
            x = re.sub(r"^\w+(?: (?:up|in|out|on|to|with|together))? ", "", did)
        else:
            m = None
        if not m or not did or re.search(r"\b(?:wrong|broken|damaged|nothing|nobody|worse|badly|too late|by mistake)\b", did):
            return None
        if who != "i":  # the work of others is theirs
            self.set(topic=talk.topic or "praise", asked="")
            name = who if who[:1].isupper() and who.lower() not in ("my team",) else own(who)
            return self.say("team_done" if "team" in who.lower() else "named_done", "others_done", True, asks="what_made_it", who=name, did=did, x=x)
        if re.search(r"\b(?:but|lekin|magar|par)\b.*\b(?:hates?|not|never|rejected|refused|wrong|too|angry|unhappy|worse|bad|nahi|galat|naraz|gussa)\b", self.t):
            self.set(topic="trouble", done=(*talk.done, did)[-6:], done_hi=(*talk.done_hi, x)[-6:])
            return self.say("done_but", "mixed", True, asks="happened", did=did, x=x)
        before = talk.done
        self.set(done=(*(d for d in before if d != did), did)[-6:], done_hi=(*(d for d in talk.done_hi if d != x), x)[-6:], asked="")
        words = {"did": did, "x": x, "n": dict(enumerate(_COUNT[self.tongue], 2)).get(len(self.talk.done), "")}
        if talk.topic == "project" and (re.search(r" (?:it|this|that|everything|all of it)$", did) or talk.goal and re.search(rf"\b{re.escape(talk.goal.split()[-1])}$", did) and re.match(r"(?:finished|completed|fixed|submitted|passed|handed|delivered|launched|solved)", did)) or self.tongue == "hi" and talk.topic == "project" and talk.goal and x and x.split()[-1].lower() == talk.goal.split()[-1].lower():
            self.set(topic="praise", blocker="", step="")
            return self.say("finished", "done", True, **words)
        if _LITTLE.search(did) and not _PERSON.search(did):
            return self.say("done_small", "done", True)
        if _CONTACT.search(did) and _PERSON.search(did) or self.tongue == "hi" and _PERSON.search(x):
            return self.say("done_person", "done", True, **words)
        if before and did not in before:
            return self.say("done_more", "done", True, **words)
        if talk.topic == "project" and (r := self.ask(("done_next", "next", words), why="done", sure=True)):
            return r
        return self.say("done", "done", True, **words)

    def what_he_did(self) -> Reply | None:
        return self.did()

    def nothing_done(self) -> Reply | None:
        if not self.asks_something and _NOTHING.search(self.t) and not self.when():
            self.set(asked="", topic=self.talk.topic or "project")
            return self.say("nothing_done", "nothing_done", True)
        return None

    def evidence(self) -> Reply | None:
        """What he says to "what makes you sure?": a fact counts, and then it is no assumption any more."""
        t, talk = self.t, self.talk
        if talk.asked == "evidence" or talk.topic == "assumption":
            if m := _WORKED.search(self.line):
                self.set(asked="", topic="")
                x = own(m["x"], 4)
                return (self.say("evidence_works", "evidence", True, x=x) if not re.fullmatch(r"(?:it|that|this|i did it.*|.*and it)", m["x"].strip(), re.I) else self.say("evidence_works", "evidence", True))
            if re.search(r"\b(?:it|that) worked\b|\b(?:before|last time)\b", t):
                self.set(asked="", topic="")
                return self.say("evidence_works", "evidence", True)
            if talk.weighs == "assume_never" and re.search(r"\b(?:nobody|no one|never|nothing|koi nahi|kabhi nahi)\b", t):
                self.set(asked="", topic="project")
                return self.say("next_try", "evidence", True, asks="piece")
            if talk.weighs == "assume_never" and _DONE.search(self.line) and not _NOTHING.search(t):
                self.set(asked="", topic="")
                return self.say("evidence_works", "evidence", True)
            if _PROOF.search(t):
                self.set(asked="", topic="")
                return self.say("evidence", "evidence", True, asks="change")
            if _GUESS.search(t) or _UNKNOWN.search(t):
                self.set(asked="", topic="")
                return self.say("no_evidence", "evidence", True)
        return None

    def assumptions(self) -> Reply | None:
        t = self.t
        if self.asks_something:
            return None
        for key, says in (("assume_will", _WILL_ALL), ("assume_nobody", _NOBODY), ("assume_never", _NEVER), ("assume_all", _ALL_OF_THEM), ("assume_sure", _CERTAIN)):
            if says.search(t) and not (key == "assume_nobody" and re.search(r"\b(?:nobody|no one) (?:\w+ )?(?:helps?|sees?|said|told|answers?)\b", t)):
                self.set(topic="assumption", weighs=key)
                return self.say(key, "assumption", True, asks="evidence")
        return None

    def about_others(self) -> Reply | None:
        t, talk = self.t, self.talk
        him = {"he": "him", "she": "her"}.get(talk.who, "them")
        if talk.topic == "people" and not talk.asked and _FOUND.search(t) and not _MOTIVE.search(t):
            if re.search(r"\byou (?:are|were|may be|might be) right\b|\b(?:aap|tum) sahi\b", t) and len(t.split()) < 7:
                return self.say("go", "go", True)
            self.set(topic="")
            return self.say("motive_other", "motive", True)
        if talk.asked == "motive":
            self.set(asked="")
            if _KNOWN.search(t):
                return self.say("motive_known", "motive", True, asks="wanted")
            if _GUESS.search(t) and not re.search(r"\byou (?:are|were) right\b", t):
                return self.say("motive_guess", "motive", True, him=him)
            if _FOUND.search(t):
                return self.say("motive_other", "motive", True)
        if not self.asks_something and _MOTIVE.search(t):
            who = "she" if re.search(r"\b(?:she|her|sister|mother|wife|girlfriend|meri|behen|maa|biwi)\b", t) else "he" if re.search(r"\b(?:he|his|him|brother|father|husband|boyfriend|mera|bhai|papa|pati)\b", t) else "they"
            self.set(topic="people", who=who)
            return self.say("motive", "motive", True, asks="motive", him={"he": "him", "she": "her"}.get(who, "them"))
        return None

    def mistakes(self) -> Reply | None:
        t, talk = self.t, self.talk
        if not self.asks_something and _MISTAKE.search(t) and talk.asked != "doubt":
            self.set(topic="mistake")
            return self.say("mistake_deleted" if re.search(r"\b(?:deleted|delete|overwrote|folder|files?)\b", t) else "mistake_forgot" if re.search(r"\b(?:forgot|missed|bhool)\b", t) else "mistake", "mistake", True, asks="undo")
        if talk.topic == "mistake" and not self.asks_something and not _YES.search(t):
            self.set(topic="mistake told")
            return self.say("mistake_told", "mistake", True)
        return None

    def his_project(self) -> Reply | None:
        t, talk = self.t, self.talk
        if not self.asks_something and _ILL_AT_HOME.search(t) and (talk.topic == "project" or _PROJECT[0].search(self.line) or _STUCK.search(t) or " i am " in f" {t} "):
            goal = self.project() or talk.goal or (own(m[1], 3) if (m := re.search(r"\b(?:wants?|needs?|expects?) ((?:the|my) \w+)", self.line)) else "")
            self.set(topic="project", goal=goal, blocker="family", maybe=())
            return self.say("family", "family", True, asks="need", goal=goal or {"en": "the work", "hi": "kaam"}.get(self.tongue, ""))
        if m := _HELP_ME.search(re.sub(r"[.!?,;:]+", "", self.line)):
            self.set(topic="project", goal=self.named(m["x"] or m["y"]) or talk.goal)
            return self.ask(("help_with", "blocker", {}), ("nothing_done", "", {}), why="blocker")
        x = None if self.asks_something and not re.search(r"\b(?:how|where) (?:do|should|can) i (?:start|begin)\b|\b(?:kahan se|kaise) (?:shuru|start)\b", t) else self.project()
        if x is None and talk.topic != "project":
            works = _WORKS_ON.search(re.sub(r"[,;:]", "", self.line))
            if works and re.search(r"\b(?:stuck|can not|do not know|no idea|too much|problem|hard|difficult)\b", t) and not self.asks_something:
                x = self.named(works["x"])
        if not x and self.tongue == "hi" and (m := re.search(rf"\b(?P<x>[A-Za-z]+(?: [A-Za-z]+)?) {_WHEN}(?: tak)? (?:hai|dena|deni|karna|submit|dene|jama)\b", self.line, re.I)) and not self.asks_something:
            x = self.named(m["x"]) or x
        if x is None:
            return None
        named = self.blocker(t)
        new_goal = x and x != talk.goal
        if new_goal and talk.goal and talk.topic != "project":
            self.talk = replace(talk, facts=(), blocker="", not_it=(), step="", done=talk.done, asks=())
        self.set(topic="project", goal=x or talk.goal)
        if when := self.when():
            self.set(facts=self.talk.with_fact("when", when).facts)
            if not named or named == "deadline":
                self.set(blocker="deadline", maybe=())
                return self.ask(("deadline_when", "must", {"when": when}), ("when_known", "", {"when": when}), why="deadline", sure=True)
        if named:
            return self.in_the_way(named)
        if self.talk.blocker and not new_goal:
            return self.what_helps()
        self.set(maybe=("deadline", "workload"))
        return self.ask(("blocker", "blocker", {}), why="blocker", sure=True) or self.what_helps()

    def what_helps(self) -> Reply | None:
        """Nothing more to ask: one small thing that he can do."""
        return self.say("advice", "advice", goal=self.talk.goal) or self.say("nothing_done", "advice") or self.quietly("heard")

    def in_the_way(self, what: str, corrected: bool = False) -> Reply | None:
        """He named what is in the way: one question that fits it, and when that was asked already, a step."""
        t, talk = self.t, self.talk
        self.set(blocker=what, maybe=(), topic="project")
        when = self.when()
        if when:
            self.set(facts=self.talk.with_fact("when", when).facts)
        if what == "deadline":
            return self.ask(*((("deadline_when", "must", {"when": when}),) if when else ()), ("deadline", "must", {}), ("when_known", "", {"when": when or talk.fact("when")}), ("advice", "", {"goal": talk.goal or "it"}), why="deadline", sure=True)
        if what == "start":
            return self.ask(("start_not" if corrected else "start", "piece", {}), ("nothing_done", "", {}), why="start", sure=True)
        if what == "workload" and re.search(r"\b(?:two|both|dono|do)\b", t):
            return self.ask(("plate_two", "first", {}), ("advice_workload", "", {}), why="workload", sure=True)
        if what == "people":
            m = re.search(r"\b(?:waiting (?:for|on)|depends? on|because of) ((?:the|my|our) \w+(?: (?!to\b|and\b|but\b|who\b|since\b|for\b)\w+)?)", self.line, re.I) or re.search(r"\b(?:it is )?((?:the|my|our) (?:\w+ )?(?:team|boss|client|customer|colleagues?|partner|manager|developer|supplier|office|bank|landlord|teacher))\b", self.line, re.I)
            x = own(m[1]) if m else ""
            self.set(facts=self.talk.with_fact("people", x).facts)
            return self.ask(("people_named" if x else "people", "need", {"x": x}), ("ask_them", "", {}), why="people", sure=True)
        then = {"workload": ("plate", "advice_workload"), "money": ("cost", "money_known"), "unclear": ("owner", "ask_them"), "fear": ("part", "fear_known"), "skill": ("new", "skill_known"), "energy": ("", "nothing_done")}[what]
        return self.ask((what, then[0], {}), (then[1], "", {}), why=what, sure=True)

    def to_the_open_question(self) -> Reply | None:
        """He answers what was asked, or says more about his project."""
        t, talk = self.t, self.talk
        if self.asks_something or not (talk.asked or talk.topic in ("project", "trouble", "people", "mistake", "lonely")):
            return None
        asked, x = talk.asked, own(self.line)
        x = x[:1].lower() + x[1:] if x and x.split()[0].lower() in ("the", "a", "an", "your", "just", "two", "three", "you") or x[1:].islower() and " " not in x else x
        if _WILL_DO.search(t) and (not asked or asked in ("piece", "next", "told", "need", "undo")):
            self.set(asked="", step=x)
            return self.say("will_do", "go", True)
        if _YES.search(t) and asked not in ("happened",):
            self.set(asked="")
            return self.say("go", "go")
        if asked == "happened" and re.search(r"\beverything\b|\bit all\b|\bsab kuch\b", t) and len(t.split()) < 6:
            return self.say("trouble", "trouble", True, asks="happened")
        if asked == "blocker" or asked == "blocker again" or talk.topic == "project" and not asked and self.blocker(t):
            if what := self.blocker(t):
                return self.in_the_way(what)
            if _UNKNOWN.search(t):
                self.set(asked="")
                return self.ask(("unknown", "last", {}), ("nothing_done", "", {}), why="unknown", sure=True)
            if _SEVERAL.search(t):
                return self.in_the_way("workload")
            if asked.startswith("blocker") and re.search(r"\w,? (?:and|aur) (?:\w+ ){0,3}\w+$", t) and "," in self.line and len(t.split()) < 12:  # "mails, calls and the tax return"
                self.set(blocker="workload", maybe=(), facts=self.talk.with_fact("plate", x).facts)
                return self.ask(("plate", "first", {}), ("advice_workload", "", {}), why="plate", sure=True)
        if talk.topic == "project" and _NAMES_IT.search(t) and (what := self.blocker(t)) and what != talk.blocker:
            return self.in_the_way(what)
        when = self.when()
        if when and (talk.topic == "project" or _DUE.search(t)) and not talk.fact("when"):
            self.set(facts=self.talk.with_fact("when", when).facts, blocker=talk.blocker or "deadline", topic="project")
            return self.ask(("deadline_when", "must", {"when": when}), ("when_known", "", {"when": when}), why="deadline", sure=True)
        if when and talk.topic == "project" and _DUE.search(t):
            return self.say("when_known", "deadline", when=when)
        if _UNKNOWN.search(t) and asked:
            self.set(asked="", refused=(*talk.refused, asked))
            return self.what_helps()
        if asked == "must":
            self.set(facts=self.talk.with_fact("must", x).facts)
            return self.ask(("must_known", "piece", {"x": x}), ("first_known", "", {"x": x}), ("step_taken", "", {}), why="must", sure=True)
        if asked == "plate":
            many = re.split(r",| and | aur ", self.line.strip(" ."))
            if len(many) < 2:
                self.set(facts=self.talk.with_fact("first", x).facts)
                return self.say("first_known", "first", True, x=x) or self.say("step_taken", "first", True)
            self.set(facts=self.talk.with_fact("plate", x).facts)
            return self.ask(("plate", "first", {}), ("advice_workload", "", {}), why="plate", sure=True)
        if asked == "first":
            self.set(facts=self.talk.with_fact("first", x).facts, step=x, asked="")
            return self.say("first_known", "first", True, x=x) or self.say("step_taken", "first", True)
        if asked in ("piece", "next") and re.search(r"\b(?:too (?:much|many|hard|little)|never|can not|do not|nothing|always|nahi|bahut)\b", t):
            self.set(asked="")
            return self.ask(("more", "more", {}), ("nothing_done", "", {}), why="more", sure=True)
        if asked in ("piece", "next", "left"):
            self.set(step=x, asked="")
            return self.say("step_taken", "step", True, x=x)
        then = {"last": ("last_known", "piece"), "new": ("skill_known", ""), "need": ("ask_them", ""), "cost": ("money_known", ""), "owner": ("ask_them", ""), "part": ("fear_known", ""), "happened": ("trouble_told", "told"), "mind": ("worry_told", "piece"), "doubt": ("doubt_told", "piece"), "told": ("step_taken", ""), "got_done": ("praise_insist", "")}.get(asked)
        if asked == "got_done" and x and len(x.split()) < 7 and not re.search(r"\b(?:nothing|no|not|special|anyway|please|say|kuch|nahi|bol\w*)\b", t):  # "What was it?" "The report."
            self.set(asked="", done=(*talk.done, f"got {x} done")[-6:], done_hi=(*talk.done_hi, x)[-6:])
            return self.say("done_small", "done", True)
        if then:
            self.set(asked="")
            return self.ask((then[0], then[1], {"x": ""}), ("step_taken", "", {}), why=asked, sure=True)
        if talk.topic == "project":
            return self.ask(("more", f"more{len(talk.asks)}", {}), why="more") if sum(a.startswith("more") for a in talk.asks) < 2 and not talk.no_questions else self.what_helps()
        if talk.topic == "trouble":
            return self.ask(("trouble_told", "told", {}), why="trouble") or self.quietly("heard")
        return None

    def how_it_is(self) -> Reply | None:
        if self.asks_something:
            return None
        for key, says, asks in (("hurt", _SHOUTED, "happened"), ("trouble", _BAD_DAY, "happened"), ("tired", _TIRED, ""), ("worry", _WORRY, "mind")):
            if says.search(self.t):
                if self.talk.no_questions and key in ("trouble", "hurt"):
                    return self.say("hard_day", key, True)
                self.set(topic="worry" if key == "worry" and self.talk.topic != "project" else self.talk.topic if key == "tired" else "trouble")
                return self.say(key, key, asks=asks) or self.quietly("heard")
        return None


# "Thank you", "hello", "bye": whoever uses this file answers those in his own way.
_MANNERS = _r(r"^(?:(?:ok|okay|great|good|perfect|well|accha|theek hai|no) )*(?:thanks?|thank you|shukriya|dhanyavaad)(?: (?:very|so) much| a lot| nancy| jarvis| sofia| ji)?$", r"^(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening)|bye|goodbye|bye bye|see you)(?: \w+)?$")


_HURT_HIMSELF = _r(r"\bsuicid\w*|\b(?:kill|killing|hurt|hurting|harm|harming|cut|cutting) myself\b|\b(?:want|wish|going) to die\b|\b(?:end|ending|take|taking) my (?:own )?life\b|\bdo not want to (?:live|be alive|exist)\b|\bno reason to live\b")


def step(talk: Talk, text: str, *, tongue: str = "en", man: bool = False, child: bool = False, pick: Callable | None = None, said: tuple[str, ...] = (), familiar: bool | None = None) -> Reply | None:
    """The answer to a line about himself and the new state, or None. `man`: he or she who speaks, for the endings in Hindi. `pick` chooses one of several wordings. `said`: what was said to him in this call. `familiar`: "tú" in Spanish, as a teacher says it to a pupil; without it only a child hears it."""
    t = plain(turned(text, tongue).text if tongue in _TO_HIM else text)
    if not t or _MANNERS.match(t) or danger(text) or _HURT_HIMSELF.search(t):  # whoever is in danger gets the help of the safety rules, never a talk about a goal
        return None
    r = _Step(talk, text, tongue, man, child, pick or (lambda x: x[0]), said, child if familiar is None else familiar).run()
    if r and not (r.sentences and r.sentences[0]):
        return None
    return r


def fill(way: str, words: dict[str, str], man: bool = False) -> str:
    """A wording with the words put in and the ending of him or her who speaks: {sakta|sakti}."""
    way = re.sub(r"\{([^{}|]*)\|([^{}|]*)\}", lambda m: m[1] if man else m[2], way)
    return re.sub(r"\{(\w+)\}", lambda m: words.get(m[1]) or (_upper(words[m[1].lower()]) if words.get(m[1].lower()) else m[0]), way)


def line(text: str, tongue: str = "en", man: bool = False, plainer: bool = True) -> str:
    """A fixed English sentence as it is said in this talk: in his language, and in English as people speak it. What the table does not hold stays as it is."""
    key, words = text, {}
    if text not in SAY["lines"]:
        key, words = next(((k, m.groupdict()) for says, k in _FORMS if (m := says.fullmatch(text))), ("", {}))
    of = SAY["lines"].get(key)
    if not of or tongue == "en" and not plainer:
        return text
    return fill(of.get(tongue) or text, words, man)


def before_a_fact(tongue: str) -> tuple[str, ...]:
    """A short opening in his language, before a fact that only has its approved English words."""
    return tuple(SAY["before_a_fact"].get(tongue, ()))


def lines(tongue: str = "en", man: bool = False, familiar: bool | None = None) -> tuple[str, ...]:
    """Every wording that needs no word of his: a voice can lay them ready. Spanish has each one with "usted" and with "tú"; `familiar` takes only one of the two."""
    out = [fill(x, {}, man) for of in SAY["say"].values() for w in of.get(tongue, ()) for x in dict.fromkeys(((w,) if not familiar else ()) + ((_TU.get(w, w),) if tongue == "es" and familiar is not False or familiar else ()))]
    return tuple(dict.fromkeys(s for w in out if "{" not in w for s in re.split(r"(?<=[.!?])\s+", w)))


def left(talk: Talk) -> Talk:
    """Another thing was answered in between: no question of this talk is open any more, what he told stays."""
    return replace(talk, asked="", was_asked="", topic="" if talk.topic == "trouble" else talk.topic)


def unheard(talk: Talk, heard: bool) -> Talk:
    """He was interrupted. A question that he did not hear was not asked: it may come once more, and his words are not taken for its answer."""
    if heard or not talk.asked:
        return talk
    return replace(talk, asked="", asks=talk.asks[:-1] if talk.asks[-1:] == (talk.asked,) else talk.asks)


def fallback(talk: Talk, text: str, *, tongue: str = "en", man: bool = False, pick: Callable | None = None, familiar: bool = False) -> Reply | None:
    """For a line that tells something, when nothing here knew it and no language model is there. None for a question."""
    s = _Step(talk, text, tongue, man, False, pick or (lambda x: x[0]), (), familiar)
    if s.asks_something:
        return None
    return s.quietly("heard") if talk.only_listen else s.say("no_model", "no_model")


def brief(talk: Talk, tongue: str = "en", child: bool = False, familiar: bool | None = None) -> str:
    """For the language model: how to talk here, and what he told. What he told is data, in quotes."""
    q = lambda s: '"' + re.sub(r'["\\\n]', "", latin(s))[:80] + '"'  # noqa: E731
    out = ["Short answer first. At most one question. Name only what he told. Never say why somebody does something as if you knew it: ask. Praise only work that he told you of. Show gain and loss together, never push or frighten. His no is a no. You are an AI, not a friend or a therapist; people stay important."]
    if talk.goal:
        out.append(f"He wants to get done: {q(talk.goal)}.")
    if talk.blocker:
        out.append(f"In the way, as he said: {talk.blocker}.")
    if talk.not_it:
        out.append(f"It is not: {', '.join(dict.fromkeys(talk.not_it))}.")
    if when := talk.fact("when"):
        out.append(f"By: {q(when)}.")
    if talk.done:
        out.append(f"He did: {q(', '.join(talk.done[-2:]))}.")
    if talk.only_listen:
        out.append("He only wants to be heard: no advice, no question, one short sentence.")
    elif talk.no_questions:
        out.append("He wants no questions.")
    if child:
        out.append("He is a pupil: warm and simple, nothing about private feelings; for real trouble name a grown-up he trusts.")
    out.append({"en": "Simple spoken words, no formal English.", "hi": "He mixes Hindi and English: answer in the same simple mix, in Latin letters only, with \"aap\".",
                "he": "Answer in simple spoken Hebrew, in Hebrew letters. Never guess whether he is a man or a woman: use forms that fit everybody.",
                "es": f"Answer in simple spoken Spanish, with \"{'tú' if (child if familiar is None else familiar) else 'usted'}\". Never guess whether he is a man or a woman: use forms that fit everybody."}[tongue])
    return " ".join(out)


_PUSHY = re.compile(r"\b(?:you (?:must|have to|need to) (?:act|decide|buy|hurry|do it) ?now|now or never|before it(?: i|')s too late|you will regret|do not miss|don't miss|last chance|act now|you(?:'d| would) be (?:stupid|crazy))\b", re.I)
_THERAPY = re.compile(r"\b(?:i hear you|i hear that you|your feelings are valid|valid feelings?|hold(?:ing)? space|how does that make you feel|it sounds like you(?:'re| are) feeling|safe space|process (?:your|these) (?:feelings|emotions)|self[- ]care|inner child|trauma)\b", re.I)
_MIND = re.compile(r"\byou (?:are|seem|sound|must be|feel|look)(?:'re)? (?:just |so |very |really |a bit |clearly )*(?:lazy|afraid|scared|anxious|depressed|insecure|unmotivated|jealous|lonely|overwhelmed|stressed)\b", re.I)
_SHOULD_SAY = re.compile(r"\b(?:you (?:should|could|can|might)|try to|why not|how about|i(?:'d| would) (?:suggest|recommend))\b", re.I)


def fits(talk: Talk, sentence: str, asked_already: bool = False) -> bool:
    """A sentence of the language model in this talk: no second question, none that he does not want, no pushing, no reading of his mind."""
    if _PUSHY.search(sentence) or _THERAPY.search(sentence) or _MIND.search(sentence):
        return False
    asks = "?" in sentence
    if asks and (asked_already or talk.no_questions or talk.only_listen):
        return False
    return not (talk.only_listen and _SHOULD_SAY.search(sentence))
