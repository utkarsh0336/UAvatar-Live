"""Hindi question words in Roman letters, as they are said in the middle of an English question. Only used to understand, never spoken."""
from __future__ import annotations

import re

# Callers mix Hindi words into an English sentence. Only the small words that make the question; the ambiguous ones count when a clear one is there.
_HINDI = {w: to for to, said in {"what": "kya", "who": "kaun kon", "which": "kaunsa kaunsi kaunse konsa konsi", "where": "kahan kahaan kidhar", "when": "kab", "how": "kaise kaisa kaisi kese", "why": "kyun kyon kyu", "how many": "kitne kitni",
                                 "how much": "kitna", "need": "chahiye chahie", "available": "milega milegi milta milti milenge", "and": "aur", "also": "bhi", "one": "wala wale wali", "not": "nahi nahin", "you": "aap", "your": "aapka aapke aapki apka apke apki",
                                 "its": "iska iski iske uska uski uske isme ismein", "make": "banate banta bante banata banati banaate", "sell": "bechte", "keep": "rakhna rakhte rakhe rakhein rakhen rakho rakhni", "years": "saal", "price": "daam kimat keemat bhav paisa paise padega padegi", "medicine": "dawai dawa",
                                 "tell me": "batao bataiye bataye bata", "cheap": "sasta saste sasti", "expensive": "mehnga mehenga", "better": "behtar", "good": "accha acha achha", "people": "log", "use": "istemal"}.items() for w in said.split()}
_HINDI_TOO = {w: to for to, said in {"this": "ye yeh is", "that": "wo woh us", "in": "mein me andar", "for": "liye", "from": "se", "days": "din", "months": "mahine mahina", "one": "ek", "come": "aate aati aata aayenge", "": "hai hain ho hota hoti hote ka ki ke ko na ji toh to kar karta karti karte sakte sakta raha rahe hum paas ban bana banna chalta chalti chalega lagta lagega rehta bahut",
                                     "something": "kuch", "any": "koi", "all": "sab", "more": "zyada jyada", "less": "kam",
                                     "box": "dabba dabbe peti", "child": "bachcha baccha bachche bacche", "mean": "matlab", "difference": "farak fark antar", "father": "papa", "mother": "maa mummy"}.items() for w in said.split()}
_HINDI["insaan"] = _HINDI["insan"] = "human"
_HINDI_SURE = re.compile(rf"\b(?:hai|hain|kis|{'|'.join(w for w in _HINDI if w != 'log')})\b|(?<!\ba )(?<!\bthe )(?<!\baudit )(?<!\bissue )(?<!\bshift )\blog\b(?! (?:of|in|out|on|off|into|book|file)\b)", re.I)  # "a log of each run" is English


def english(text: str) -> str:
    """Hindi question words in English, the rest as it is: "iska shelf life kitna hai" -> "its shelf life how much"."""
    text = re.sub(r"^\W*(.+?)(?: k[aie])? (?:matlab|full form)(?: kya)?(?: hai| hota hai| hoti hai)?\W*$", r"what does \1 stand for", text, flags=re.I)  # "X ka matlab kya hai"
    if not _HINDI_SURE.search(text):
        return text
    text = re.sub(r"^(.*?)\s*\bke baa?re (?:mein|me|main)\b(?: (?:batao|bataiye|bataye|bata|kuch))*", r"tell me about \1", text, flags=re.I)
    text = re.sub(r"^\W*(?:kya )?aap (.+?) (?:sakte|sakti) (?:ho|hai|hain)\W*$", r"can you \1", text, flags=re.I)
    text = re.sub(r"^\W*(?:kya )?aap ((?!kya\b|kaun\b|kahan\b|kaise\b|kis).+?) (?:ho|hai|hain)\W*$", r"do you \1", text, flags=re.I)
    text = re.sub(r"\bbol(?:te|ti|na)?\b", "speak", text, flags=re.I)
    text = re.sub(r"\bkitne (?:ka|ki|ke|mein|me)\b|\bkya rate\b", "price", text, flags=re.I)
    text = re.sub(r"\bkab (?:tak|takk)\b|\bkitn[aei] (?:time|samay|din) (?:tak )?(?=chal|tik|rakh|rah)", "how long last", text, flags=re.I)
    text = re.sub(r"\bkis (?:kaam|cheez|liye)(?: (?:ka|ki|ke|me|mein|liye))?\b", "what for", text, flags=re.I)
    text = re.sub(r"\b(hai|hain|ho|sakte hai) kya\b|^kya (?=aap|ye|yeh|isme|iska|ismein)", r"\1 ", text, flags=re.I)  # there it only makes a question
    return " ".join(re.sub(r"\blog (?=in\b|out\b|on\b|off\b|into\b)|[A-Za-z]+", lambda m: m[0] if m[0].lower() == "log " else _HINDI.get(m[0].lower(), _HINDI_TOO.get(m[0].lower(), m[0])), text).split())
