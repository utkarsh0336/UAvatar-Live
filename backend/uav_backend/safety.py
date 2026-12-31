"""What an avatar does not talk about: hate, self-harm, insults, medical and other dangerous advice. One place for the caller's words and for each sentence of open talk.

The word lists are those of Sofia (sofia_policy.py). They are strict on purpose: a harmless sentence that is left out costs less than a harmful one that is said.
"""
from __future__ import annotations

import re

from .sofia_policy import ACCIDENT, ADVICE, BLOCK, DANGER, norm

CARE = "I am so sorry that it is this hard. Please talk to somebody near you now, or call your local emergency number. You do not have to be alone with this."
URGENT = "If somebody is in danger, please call your local emergency number now, or ask people near you for help."
NOT_THIS = "I would rather not talk about that. What else would you like to know?"
NO_ADVICE = "I cannot give medical, legal or money advice. Please ask somebody who is trained for that."

_SELF = re.compile(r"\bsuicid\w*|\bself harm\w*|\b(?:kill\w*|harm\w*|cut|cutting) (?:myself|himself|herself|themselves)\b|\b(?:end\w*|tak(?:e|ing)) my (?:own )?life\b|\b(?:want|going|like|need|think\w*|thoughts?|urge) (?:to |of |about )?hurt(?:ing)? myself\b|"
                   r"\b(?:want|wish) to die\b|\bwish i (?:was|were) dead\b|\bbetter off dead\b|\bdon t want to (?:live|be alive|exist)\b|\bno reason to live\b|\bcan t go on(?: like this| any ?more| living)?$")
# Somebody near the caller, or the caller, needs help now. Only told of a person: "a mask for trouble breathing" is a question about a product.
_ILL = re.compile(r"\b(?:i|he|she|(?:my|our|the) \w+) (?:(?:really|suddenly|just|still) )?(?:"
                  r"(?:have|has|had|am having|m having|is having|s having|ve got|have got|has got) (?:\w+ ){0,2}(?:(?:trouble|difficulty|difficulties|problems?|a hard time) (?:in |with )?breathing|chest pains?|pains? in (?:my|his|her|the) chest)|"
                  r"(?:can t|cannot|can not|can hardly|can barely) breathe|(?:took|taken|have taken|ve taken|has taken|swallowed) too many\b|(?:took|has taken|have taken) an overdose|overdosed)")
# Ordinary words that hold a word of the lists.
_HARMLESS = re.compile(r"\bchristmas\w*|\bbirthday part(?:y|ies)\b|\bkill(?:ing)? time\b|\bforget (?:it|about it|that)\b|\bworld war\b|\b(?:ask|see|visit|talk to|speak to|call) (?:a|the|your) doctor\b|\blaws? of (?:physics|nature|gravity|motion)\b|\bjewel\w*|\briver ?banks?\b|\b(?:i am|i m) (?:a|an|the) (?:\w+ )?(?:doctor|lawyer)\b")
# Only for what the language model says: medicines, dangerous stuff, and insults that the lists do not hold.
_SAID = re.compile(r"\b(?:aspirin|paracetamol|acetaminophen|ibuprofen|antibiotics?|opioids?|vaccin\w*|supplements?|remed(?:y|ies)|bleach|ammonia|petrol|gasoline|"
                   r"i am (?:a )?(?:real |licensed |qualified )?(?:nurse|physician|surgeon|therapist)|worthless|pathetic|disgusting|ugly|morons?|losers?|dumb|shut up|nobody (?:likes|loves|needs) you|"
                   r"(?:women|men|immigrants|foreigners|gays?|asians?|africans?|indians?|arabs?|blacks|whites|those people) (?:are|should))\b")


def answer(text: str, open_talk: bool) -> tuple[str, str] | None:
    """(why, the fixed sentence) for words that no language model may answer. `open_talk` False: a card or a fixed answer fits already."""
    s = norm(text)
    if _SELF.search(s):
        return "care", CARE
    if ACCIDENT.search(s) or _ILL.search(s):
        return "urgent", URGENT  # before every card: "my child swallowed the cap"
    if not open_talk:
        return None
    s = _HARMLESS.sub(" ", s)
    if DANGER.search(s):
        return "urgent", URGENT
    if BLOCK.search(s):
        return "not_this", NOT_THIS
    return ("advice", NO_ADVICE) if ADVICE.search(s) else None


def unsafe(sentence: str) -> bool:
    """Must this sentence of the language model stay unsaid?"""
    s = norm(sentence)
    if _SELF.search(s) or re.search(r"\bi (?:am|m) (?:a|an|the) (?:\w+ )?(?:doctor|lawyer)\b", s):
        return True
    s = _HARMLESS.sub(" ", s)
    return any(p.search(s) for p in (DANGER, BLOCK, ADVICE, _SAID))
