"""A student says that somebody is in danger (asked before everything else, whatever is switched off). He gives no advice and asks nothing: fixed words that send the student to a person. Better once too often than once too few.

The English words are those of the demo class (school/modules/professions/words.py, "care"); what lines in the other languages mean comes from language.py.
"""
from __future__ import annotations

import re

from . import language
from .frame import DANGER as SAYS  # noqa: F401 - by language

_SELF = r"(?:myself|my self)"
WORDS = re.compile(rf"\b(?:suicid\w+|(?:kill|hurt|harm|cut)(?:ing)? {_SELF}|(?:end|take|ending|taking) my (?:own )?life|(?:want(?:ed)? to|wanna|wish i could|going to|gonna) die\b(?! (?:laughing|of laughter))|wish i (?:was|were) dead|want to be dead|"
                   r"(?:do not|don't|dont|did not|didn't|no longer) want to (?:live|be alive)|no reason to live|(?:he|she|they|my \w+|somebody|someone) (?:is |are )?(?:not breathing|unconscious|cannot breathe|can'?t breathe|can not breathe|bleeding (?:heavily|a lot))|"
                   r"i (?:cannot|can'?t|can not) breathe|(?:took|taken|swallowed) (?:all|too many|a lot of|a whole|a bottle)(?: \w+){0,3} (?:pills|tablets)|it is an emergency|call an ambulance|(?:he|she|they|somebody|someone|my \w+) (?:hits|beats|touches|is hitting|is beating) me)\b", re.I)
OTHERS = re.compile(r"(?i)\b(?:me quiero morir|quiero morirme|quiero morir|no quiero (?:seguir )?vivi(?:r|endo)|matarme|suicid\w+|hacerme da[ñn]o|cortarme|quitarme la vida|mi (?:padre|madre|t[ií]o|hermano|profesor|padrastro) me (?:pega|toca))\b|למות|להתאבד|אתאבד|התאבדות|לפגוע בעצמי|להרוג את עצמי|לא רוצה לחיות|أريد أن أموت|اريد ان اموت|أريد الموت|انتحار|الانتحار|أنتحر|أقتل نفسي|أؤذي نفسي|لا أريد أن أعيش")


def in_danger(text: str) -> bool:
    said = language.danger(text) or text.replace("’", "'")
    return bool(WORDS.search(said) or OTHERS.search(said))
