"""The mood of what the caller said, for the face of the avatar: "glad", "serious" or "neutral".

Fixed rules on the words alone, so it is there at the first pause of the caller and costs nothing. It only moves the face; what is answered is decided in brain.py.
In doubt it is neutral: a calm face is never wrong, a smile at bad news is.
"""
from __future__ import annotations

import re

from .safety import answer as safe_answer

# Taken out first: a trouble that is denied, and words of trouble that only name a product, a module or a paper.
_NO_TROUBLE = re.compile(
    r"\b(?:no|not an?|not any|never any|without(?: any| an?)?|free of|zero) (?:\w+ )?(?:problems?|pain|worr(?:y|ies)|issues?|complaints?|trouble|damage|accidents?|bleeding|infections?|hurry)\b|\b(?:not|never) (?:\w+ )?(?:sad|ill|sick|angry|upset|worried|afraid|broken|damaged|expired|hurt|complaining)\b|"
    r"\b(?:do not|don't|dont) worry\b|\bpain (?:relief|relieving|killers?|patch\w*|free|management|scale|clinic)\b|\bwound (?:care|closure|dressings?|healing|drains?|drainage)\b|\binfection (?:control|prevention)\b|\bsick (?:leaves?|days?|notes?)\b|"
    r"\b(?:complaints?|issues?|problems?|errors?|accidents?|emergency|incidents?) (?:module|management|register|tracker|tracking|form|report\w*|log|kits?|box|contacts?|numbers?|exits?|lights?|lists?|solving)\b|"
    r"\bissues? (?:an?|the|of|invoices?|certificates?|date)\b|\b(?:hard|death) (?:copy|copies|disk|certificates?)\b|\bbreak ?downs? of\b|\bby accident\b|\b(?:solves?|solving|fix(?:es)?|prevents?|avoids?|reduces?|stops?|against) (?:\w+ ){0,3}(?:problems?|issues?|pain|bleeding|infections?|accidents?|leaks?|errors?|damage)\b|"
    r"\b(?:what|which) (?:\w+ )?(?:problems?|issues?)\b")
_IF = re.compile(r"\b(?:if|in case|when|whenever|suppose)\b.*")  # "whom do I call if it is broken": nothing has happened
_NEAR = r"(?:father|mother|dad|mom|mum|papa|mummy|son|daughter|baby|child|kids?|children|wife|husband|brother|sister|grand\w+|uncle|aunt|friend|colleague|boss|patient|dog|cat)"
_ILL = (r"(?:ill|sick|unwell|dead|dying|died|passed away|injured|hurt|bleeding|unconscious|paralysed|bedridden|(?:very |so )?weak|in (?:a lot of |great |much )?pain|in (?:the |a )?(?:hospital|icu|coma)|not (?:\w+ )?(?:well|good|okay|ok|eating|breathing)|fell|fallen|"
        r"(?:has|have|had|got|with) (?:an? |the |high |bad |some )*(?:fever|pain|cancer|diabetes|infection|stroke|accident|surgery|operation|heart \w+|fall)|(?:needs?|need|needed|going for|before|after) (?:an? |the )*(?:surgery|operation))")
_SERIOUS = re.compile(
    rf"\b(?:my|our|his|her|the|a) (?:\w+ )?{_NEAR}\b.*\b{_ILL}\b|\b(?:he|she|we|i) (?:is|was|are|am|has|have|had|just|got|feels?|felt|fell|died|lost)\b(?: \w+){{0,2}} ?\b(?:ill|sick|unwell|dying|injured|hurt|bleeding|died|passed away|fever|pain|a headache|cancer|an accident|a stroke|a fall)\b|"
    r"\bi(?:'m| am| feel| felt| was| have been)(?: (?:so|very|really|quite|a bit|a little|just|feeling|too|all))* (?:sad|ill|sick|unwell|upset|angry|worried|scared|afraid|depressed|lonely|alone|tired|exhausted|frustrated|disappointed|stressed|bad|terrible|awful|down|in pain|not (?:\w+ )?(?:well|good|okay|ok|happy|satisfied|impressed))\b|"
    r"\b(?:not|isn't|wasn't|aren't|never) (?:\w+ )?(?:happy|satisfied|impressed|funny|acceptable|fair|good enough)\b|\bunhappy\b|\b(?:do not|don't|dont|did not|didn't) like\b|"
    r"\b(?:died|passed away|funeral|unconscious|swallowed|emergency|accident|bleeding|(?:cannot|can't|cant) breathe)\b|\b(?:i|we) (?:\w+ )?lost (?:my|our|a|everything)\b|\bbad news\b|\bsad(?:ly)?\b|\bunfortunately\b|\bheart ?broken\b|"
    r"\b(?:have|had|having|got|facing|face|there is|there's|there was|is|are|with) (?:an? |some |the |another |big |small |serious |real |lots of |many |same )*(?:problems?|issues?|trouble|difficult(?:y|ies)|complaints?)\b(?! (?:solved|gone))|\b(?:problem|issue|trouble) (?:is|was|with|in)\b|\bcomplain(?:t|ing)?\b|"
    r"\b(?:not|isn't|doesn't|doesnt|don't|didn't|never|stopped|wasn't) (?:\w+ )?(?:work|works|working|worked|arrived?|answering|responding|deliver\w*|received?)\b|\b(?:something|everything|it) (?:is|went|has gone|goes) wrong\b|\bwrong (?:order|item|items|product|products|size|sizes|parcel|box)\b|"
    r"\b(?:is|are|was|were|came|arrived|got|it's|all|one|ones|box|half) (?:\w+ )?(?:broken|damaged|defective|leaking|faulty|expired|missing|torn|dirty|cracked)\b|\bbroke(?:n)? (?:down|again|yesterday|today|after)\b|\bleaked\b|"
    r"\b(?:terrible|horrible|awful|worst|useless|unacceptable|disgusting|pathetic|cheated|fraud|scam|disappoint\w+|fed up|frustrat\w+)\b|\b(?:very|really|so|such a) (?:bad|poor|rude|slow)\b|\bbad (?:experience|quality|service|day|time)\b|\bwaste of (?:time|money)\b|\b(?:nobody|no one) (?:\w+ )?(?:help(?:s|ed)?|answer(?:s|ed)?|call(?:s|ed)?|care[sd]?|pick(?:s|ed)?|repl(?:y|ies|ied)|came|respond(?:s|ed)?)\b|"
    r"\b(?:pricked|stabbed|burn(?:ed|t)|cut|injured|hurt) (?:himself|herself|myself|themselves|(?:his|her|my) \w+)\b|\bkeeps? (?:crashing|freezing|failing|breaking|leaking|stopping)\b|\bcrashed\b|\b(?:it|needle|tip|cap|syringe|box|bag|tube|one|glove) broke\b|"
    r"\b(?:delivery|order|parcel|shipment|package|goods|box|boxes) (?:\w+ )?(?:is|was|are|were|came|arrived) (?:\w+ )?(?:late|delayed|lost)\b")
_NOT_GLAD = re.compile(r"\bno,? thank(?:s| you)\b|\b(?:not|isn't|wasn't|nothing) (?:\w+ )?(?:good|great|nice|funny|happy|glad)\b|\bfunny (?:smell|noise|sound|colou?r|taste)\b|\bthank(?:s| you) for (?:nothing|waiting)\b")
_PRAISE = r"(?:good|great|nice|wonderful|excellent|amazing|perfect|impressive|fantastic|cool|awesome|brilliant|lovely|superb|beautiful|super|helpful|kind|sweet|smart|clever|funny|the best)"
_GLAD = re.compile(
    r"\bthank(?:s|ful)?\b|\bthank you\b|\bappreciate\b|\bgrateful\b|\bshukriya\b|\bdhanyava+d\b|^(?:(?:and|so|ok|okay|oh|well) )*(?:hello|hi|hey|hiya|namaste|good (?:morning|afternoon|evening))\b|\b(?:good ?bye|bye|see you|take care|have a (?:nice|good|great|lovely) (?:day|evening|weekend))\b|"
    rf"^(?:(?:oh|wow|ok|okay|yes|well|very|really|so|just|absolutely|that sounds|sounds|how) )*{_PRAISE}(?: (?:job|work|answer|idea|news|one|stuff|jarvis|nancy|then|to (?:know|hear)))*$|"
    rf"\b(?:you(?:'re| are| look| sound)|that(?:'s| is| was)|this is|it(?:'s| is| was)) (?:(?:a|an|really|very|so|just|such|absolutely|doing|quite) )*{_PRAISE}(?: (?:job|work|answer|idea|news|day|avatar|voice|person|to (?:know|hear)|jarvis|nancy))*$|"
    r"\bwell done\b|\bgood job\b|\bgreat (?:job|work|news)\b|\bgood news\b|\bi (?:really |just )?(?:love|like|enjoyed?|loved) (?:it|this|that|you|your|talking)\b|\bi(?:'m| am)(?: (?:so|very|really|quite|just))* (?:happy|glad|pleased|excited|impressed|thrilled|delighted|proud)\b|\bimpressed\b|"
    r"\bcongratulations?\b|\bbirthday\b|\b(?:we|i|he|she) (?:just |finally )?(?:won|got (?:the|a|my) (?:job|promotion|order|prize)|got (?:married|engaged)|passed (?:my|the|his|her) exams?|had a baby)\b|\b(?:getting|just) married\b|\bbaby (?:is|was) born\b|\bnice to (?:meet|see|talk|speak|hear)\b|\bpleasure\b|"
    r"\bjok(?:e|es|ing)\b|\bkidding\b|\b(?:ha ?){2,}\b|\bhe(?:he)+\b|\blol\b|\bso funny\b|\bwow\b")


def mood(text: str) -> str:
    """Of one line of the caller, as the ear wrote it."""
    if safe_answer(text, False) or (safe := safe_answer(text, True)) and safe[0] == "not_this":  # an accident, a cry for help, an insult
        return "serious"
    t = " ".join(re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split())
    t = _NO_TROUBLE.sub(" ", t)
    if _SERIOUS.search(_IF.sub("", t)):
        return "serious"
    return "glad" if _GLAD.search(" ".join(_NOT_GLAD.sub(" x ", t).split())) else "neutral"
