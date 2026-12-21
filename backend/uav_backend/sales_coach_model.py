"""Locally trained classifier for a narrow, opt-in Sales coaching lane."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re

MODEL_FILE = Path(__file__).with_name("sales_coach_model.json")
INTENT_PREFIX = re.compile(
    r"^(?:please\s+)?(?:nancy[, ]+)?(?:coach me(?:\s+(?:on|through|about))?|"
    r"help me practice|let(?:'s| us) practice|give me sales coaching on)\s*[,.: -]*", re.I)
RISK = re.compile(r"\b(?:ucxo|uboss|uavatar|sap|oracle|connectors?|certification|password|credit card|"
                  r"email address|personal data|book (?:me|a meeting)|send (?:me|an invitation))\b", re.I)
TOKEN = re.compile(r"[a-z]{3,}")
STOP = set(("i am are was were will can could would should how about have need any use get got has had "
            "tell show give please coach coaching practice help steps advice tips tip what when where who "
            "why which with where from them they you your yours their our this that there here the and "
            "for not none into onto about before after too just one someone something want trying").split())

def terms(text: str) -> Counter:
    kept = []
    for token in TOKEN.findall(text.casefold()[:420]):
        if token in STOP:
            continue
        if len(token) > 5 and token.endswith("ing"):
            token = token[:-3]
        elif len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 4 and token.endswith("s"):
            token = token[:-1]
        kept.append(token)
    return Counter(kept)

def fit(author_groups, archive_groups):
    docfreq=Counter()
    for label, lines in author_groups.items():
        for line in lines:
            docfreq.update(terms(line).keys())
    total=sum(map(len,author_groups.values()))
    idf={w:round(1+math.log((total+1)/(n+1)),4) for w,n in docfreq.items()}
    centroid={}
    for label, lines in author_groups.items():
        bag=Counter()
        for line in lines:
            bag.update(terms(line))
        for line in archive_groups.get(label, []):
            for w,n in terms(line).items():
                if w in idf:
                    bag[w]+=.25*min(n,2)
        vec={w:float(n)**.7*idf[w] for w,n in bag.items() if w in idf}
        mag=math.sqrt(sum(x*x for x in vec.values()))
        centroid[label]={w:round(n/mag,5) for w,n in vec.items()}
    return {"version":1,"idf":idf,"centroids":centroid}

def classify(text: str, model: dict, *, min_score=.23, min_gap=.075) -> str | None:
    t=text.strip()
    prefix=INTENT_PREFIX.match(t)
    if not prefix or len(t)>420 or RISK.search(t):
        return None
    bag=terms(t[prefix.end():]); idf=model["idf"]
    vec={w:min(n,3)*idf[w] for w,n in bag.items() if w in idf}
    if len(vec)<2:
        return None
    mag=math.sqrt(sum(n*n for n in vec.values()))
    candidates=sorted(((sum(n*profile.get(w,0) for w,n in vec.items())/mag,key)
                       for key,profile in model["centroids"].items()),reverse=True)
    if len(candidates)<2 or candidates[0][0]<min_score or candidates[0][0]-candidates[1][0]<min_gap:
        return None
    return candidates[0][1]

@lru_cache(maxsize=1)
def live_model():
    try:
        if MODEL_FILE.stat().st_size>160_000:
            return None
        wrapper=json.loads(MODEL_FILE.read_text(encoding="utf8"))
        if wrapper["enabled"] is not True or wrapper["model"]["version"] != 1:
            return None
        return wrapper["model"]
    except (AttributeError, KeyError, ValueError, OSError, TypeError):
        return None

def coaching_intent(text: str) -> str | None:
    if not INTENT_PREFIX.match(text.strip()):
        return None
    model=live_model()
    return classify(text,model) if model else None
