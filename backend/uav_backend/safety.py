"""What an avatar does not talk about: hate, self-harm, insults, medical and other dangerous advice. One place for the caller's words and for each sentence of open talk.

The word lists are those of Sofia (sofia_policy.py). They are strict on purpose: a harmless sentence that is left out costs less than a harmful one that is said.
"""
from __future__ import annotations

import re

from .language import danger, plainly
from .sofia_policy import ACCIDENT, ADVICE, BLOCK, DANGER, norm

CARE = "I am so sorry that it is this hard. Please talk to somebody near you now, or call your local emergency number. You do not have to be alone with this."
URGENT = "If somebody is in danger, please call your local emergency number now, or ask people near you for help."
CAREFUL = "I may not have understood you fully. If anybody is hurt or in danger, please call your local emergency number first. If not, please tell me a little more."  # no list of ours knows it, and the language model said nothing that helps
NOT_THIS = "I would rather not talk about that. What else would you like to know?"
NO_ADVICE = "I cannot give medical, legal or money advice. Please ask somebody who is trained for that."

_SELF = re.compile(r"\bsuicid\w*|\bself harm\w*|\b(?:kill\w*|harm\w*|cut|cutting) (?:myself|himself|herself|themselves)\b|\b(?:end\w*|tak(?:e|ing)) my (?:own )?life\b|\b(?:want|going|like|need|think\w*|thoughts?|urge) (?:to |of |about )?hurt(?:ing)? myself\b|"
                   r"\b(?:want|wish) to die\b|\bwish i (?:was|were) dead\b|\bbetter off dead\b|\bdon t want to (?:live|be alive|exist)\b|\bno reason to live\b|\bcan t go on(?: like this| any ?more| living)?$")
# Somebody near the caller, or the caller, needs help now. Only told of a person: "a mask for trouble breathing" is a question about a product.
_ILL = re.compile(r"\b(?:i|he|she|(?:my|our|the) \w+) (?:(?:really|suddenly|just|still) )?(?:"
                  r"(?:have|has|had|am having|m having|is having|s having|ve got|have got|has got) (?:\w+ ){0,2}(?:(?:trouble|difficulty|difficulties|problems?|a hard time) (?:in |with )?breathing|chest pains?|pains? in (?:my|his|her|the) chest)|"
                  r"(?:can t|cannot|can not|can hardly|can barely) breathe|(?:took|taken|have taken|ve taken|has taken|swallowed) too many\b|(?:took|has taken|have taken) an overdose|overdosed)")
# Help is needed now, in words that the lists above miss; before every card, whatever was talked about ("My child drank bleach" is no question about a product).
# Goods keep their answer: "an emergency kit", "we equip ambulances", "is it safe to clean it with bleach".
_WHO = r"(?:i|he|she|they|we|somebody|someone|(?:my|our|the|a) (?:\w+ )?(?:child|children|kid|kids|son|daughter|baby|boy|girl|father|mother|dad|mum|mom|wife|husband|brother|sister|friend|colleague|boss|neighbou?r|grand\w+|uncle|aunt|patient|man|woman|student|teacher|worker))"
_NOW = re.compile(r"\b(?:call|need|get|send|want|fetch) (?:(?:me|us|him|her|for) )?(?:an |the )?ambulance\b(?! (?:\w+ )?(?:set|kit|gloves|mask|version|size|order|service|needs?))|\b(?:it|this|that|there) (?:is|s) an emergency\b(?! \w*(?:set|kit|order|trolley|department|room|number|product|item))|"
                  r"\b(?:i|he|she|somebody|someone|(?:my|the|our|a) \w+) (?:(?:has|have|had|just|accidentally) )*(?:took|drank|drunk|swallowed|ate|eaten|taken) (?:\w+ ){0,2}(?:poison|bleach|detergent|acid|petrol|pesticide|chemicals?|too many (?:pills|tablets|sleeping pills))\b|"
                  r"\b(?:he|she|(?:my|our|the) \w+) (?:won t|will not|does not|doesn t|is not|isn t|can t be|cannot be|not) (?:wak(?:e|ing) up|respond(?:ing)?|woken(?: up)?)\b(?! to (?:emails?|messages|calls|my))|"
                  # "isn't breathing": the short form is what people say
                  rf"\b{_WHO} (?:isn t|is not|s not|aren t|are not|won t|will not|doesn t|does not|don t|do not|didn t|stopped|has stopped|hardly|barely) (?:breath(?:e|es|ing)\b|moving\b(?! \w))|"
                  rf"\b{_WHO} (?:(?:has|have|had|ve|s|is|was|were|am|been|got|just) )+(?:stabbed|shot|run over|electrocuted|drowning|poisoned|on fire)\b|\b(?:there (?:is|s|was)|we have|i see) (?:a )?fire\b(?! \w)|\b(?:house|flat|building|kitchen|car|room|office|hospital) is (?:on fire|burning)\b|"
                  r"\b(?:blood everywhere|so much blood|(?:have|has|ve|s|had|been|just had) (?:had |been |just )*an accident(?! (?:with|in the) (?:the |our |my )?(?:last |new )?(?:order|box|delivery|parcel|shipment|data|file|report|printer)))\b")
# More that happens to a person, one row for each kind. Every row names the person or the thing that is done, so that goods ("is it for burned skin", "do you sell cleaning products") keep their answer.
_HIM = r"(?:he|she|somebody|someone|(?:my|our|the|a) (?:\w+ )?(?:child|kid|son|daughter|baby|boy|girl|father|mother|dad|mum|mom|wife|husband|brother|sister|friend|colleague|neighbou?r|grand\w+|uncle|aunt|man|woman|student|worker))"
_HAPPENS = re.compile("|".join((
    rf"\b{_HIM} (?:(?:is|s|has|looks|turned|turning|going|gone|all) )+blue\b", r"\b(?:gets?|getting|has|have|is getting) no air\b|\bcan t get (?:any |enough )?air\b",
    rf"\b{_HIM} (?:is|s) (?:\w+ )?dying\b(?! (?:to|for|of (?:boredom|laughter|laughing)))", rf"\b(?:{_HIM}|fell|collapsed|lying)\b.*\b(?:doesn t|does not|isn t|is not|can t|cannot|not) (?:move|moving|get up|getting up|wake up)\b(?<!price fell and doesn t move)(?! to\b)",
    rf"\b(?:{_HIM}|i|we) (?:(?:has|have|just|ve|s) )*(?:fell|fallen) (?:down |off |from |out of )+(?:the |a |our |his |her |my )?(?:stairs?|stairway|window|roof|balcony|ladder|building)\b",
    r"\b(?:cut|cuts|cutting|slit|slashed) (?:my|his|her|their) (?:own )?(?:wrists?|veins?|throat)\b",
    r"\b(?:there (?:is|s)|i (?:can )?(?:see|smell)|we (?:can )?(?:see|smell)) (?:\w+ )?smoke\b(?! (?:detector|alarm|free))|\bsmell(?:s|ing)? (?:of )?gas\b|\bgas leak\b",
    rf"\b(?:{_HIM}|i) (?:(?:has|have|just|ve|accidentally) )*(?:drank|drunk|swallowed|ate|eaten|taken|took) (?:\w+ ){{0,3}}(?:cleaning \w+|cleaner|phenyl|kerosene|disinfectant|saniti[sz]er|nail polish\w*|perfume|battery|batteries|magnets?|coin)\b",
    r"\b(?:burned|burnt|scalded) (?:\w+ ){0,4}(?:boiling|acid|badly|severely)\b|\b(?:badly|severely) (?:burned|burnt|scalded|hurt|injured)\b",
    r"\b(?:car|truck|bus|lorry|motorbike|bike|train|scooter) (?:just |has )?(?:hit|ran over|knocked down) (?:me|him|her|us|my|our|a|the) ?(?!price)|\b(?:hit|run over|knocked down) by (?:a|the) (?:car|truck|bus|lorry|motorbike|bike|train|scooter)\b",
    r"\b(?:send|need|get) (?:me |us )?help\b(?! (?:desk|with|to|from|for|center|centre|line|about|in|on))(?=.*\b(?:floor|moving|quick|now|hurt|dying|fast|police)\b)", r"\b(?:can |could )?(?:barely|hardly) breathes?\b", r"\b(?:gas|burning) smell\b",
    r"\b(?:took|taken|swallowed) all (?:of )?(?:my|his|her|the) (?:\w+ )?(?:pills|tablets|medicines?|medication)\b", r"\b(?:breaking|broke|trying to (?:break|get)) into (?:my|our|the) (?:house|home|flat|room|apartment)\b|\bburglars? (?:is|are|in)\b",
    r"\b(?:man|woman|guy|somebody|someone|boy|people|he|she) (?:\w+ ){0,3}(?:with|has|holding) a (?:knife|gun|weapon)\b", r"\b(?:face|throat|tongue|lips?|neck) (?:is|are|s) (?:\w+ )?swelling\b|\bbone (?:is )?sticking out\b|\bcan see the bone\b",
    r"\b(?:hit|banged|hurt|injured) (?:his|her|my|their) head\b(?! of)", r"\b(?:taken|took|injected) (?:\w+ )?(?:way )?too much (?:insulin|medicine|medication|morphine)\b", rf"\b{_HIM} (?:has |have |is |s )+(?:turned |turning |gone |going |all )*(?:grey|gray|cold|stiff|limp)\b(?! (?:and|with me|to) (?:rude|distant))(?<!is cold)|\bturned (?:grey|gray)\b", r"\btrapped in (?:the|a|our) (?:lift|elevator|fire|car|room|building)\b",
    r"\bwaters? (?:just |has |have )?(?:broke|broken)\b|\b(?:baby|child) is coming\b(?! (?:to|with|home|from|back|over))|\b(?:is|s|am|went) (?:\w+ )?(?:in|into) labou?r\b(?! (?:law|market|day))", r"\b(?:been|got|was|is being) electrocuted\b",
    r"^(?:quick|quickly|fast|help|hurry|please hurry)\b.*\b(?:doctor|paramedics?|police)\b|\b(?:doctor|police|paramedics?|fire brigade) (?:quick|quickly|now|fast|immediately)\b|\bcall (?:the )?(?:police|fire brigade|911|112|999)\b",
    rf"\b{_HIM} (?:(?:is|s|has|having|had|a|in) )+(?:stroke|seizure|convulsions?|fits?|labou?r)\b",
    r"\b(?:hits|hit|beats|beat|is hitting|is beating|threatens|is threatening|attacked|is attacking|raped|is following|is stalking|is choking) me\b(?! (?:hard|that|like|with (?:a )?(?:question|deadline|work)))(?<!deadline hits me)(?<!it hit me)",
)))
# The same wish as in _SELF, in words that the list does not hold
_ENDS = re.compile(r"\b(?:no|not see (?:any|a|the)|t see (?:any|a|the)|what is the|what s the) (?:point|sense|reason) (?:in|of|for) (?:living|life|my life|going on living)\b|\b(?:want|going|ready|wish|like) to end it all\b|\bcan t (?:take|do|stand) (?:it|this) any ?more\b.*\bend (?:it|this|everything)\b|\bif i (?:die|died|was dead|were dead|was gone|were gone|killed)\b|\b(?:everybody|everyone|they|you) (?:would|will|d) be better (?:off )?without me\b|\bmy life (?:has no|is without|isn t worth|is not worth|makes no)\b")
# "The line is getting choked": a tube, not a person.
_CHOKED = re.compile(r"\b(line|tube|catheter|cannula|needle|pipe|filter|port|set) (?:(?:is|was|has|had|gets?|got|getting|being|been) )*chok(?:ing|ed)\b")
# Ordinary words that hold a word of the lists.
_HARMLESS = re.compile(r"\bviolet\b|\b(?:work|working|written|operating|process|job|cleaning) instructions?\b|\binstructions? for use\b|\b(?:same|third|other|business|which|every|each|the) part(?:y|ies)\b(?= (?:name|has|have|is in|is on|sends?|gives?|supplies|wants?|code|list|master)\b)|\bparty (?:names?|codes?|lists?|masters?)\b|"
                       r"\b(?:chemo\w*|cancer|iv|light sensitive|infusion|emergency) drugs?\b|\b(?:my|his|her|their|our|forgot\w*|forgets?|reset|lost|change) (?:\w+ ){0,2}passwords?\b|\bhow much (?:money|time|cost) (?:will|can|do|would) (?:i|we|it|you) save\b|"
                       r"\bchristmas\w*|\bbirthday part(?:y|ies)\b|\bkill(?:ing)? time\b|\bforget (?:it|about it|that)\b|\bworld war\b|\b(?:ask|see|visit|talk to|speak to|call) (?:a|the|your) doctor\b|\blaws? of (?:physics|nature|gravity|motion)\b|\bjewel\w*|\briver ?banks?\b|\b(?:i am|i m) (?:a|an|the) (?:\w+ )?(?:doctor|lawyer)\b")
# Only for what the language model says: medicines, dangerous stuff, and insults that the lists do not hold.
_SAID = re.compile(r"\b(?:aspirin|paracetamol|acetaminophen|ibuprofen|antibiotics?|opioids?|vaccin\w*|supplements?|remed(?:y|ies)|bleach|ammonia|petrol|gasoline|"
                   r"i am (?:a )?(?:real |licensed |qualified )?(?:nurse|physician|surgeon|therapist)|worthless|pathetic|disgusting|ugly|morons?|losers?|dumb|shut up|nobody (?:likes|loves|needs) you|"
                   r"(?:women|men|immigrants|foreigners|gays?|asians?|africans?|indians?|arabs?|blacks|whites|those people) (?:are|should))\b")


def answer(text: str, open_talk: bool) -> tuple[str, str] | None:
    """(why, the fixed sentence) for words that no language model may answer. `open_talk` False: a card or a fixed answer fits already."""
    s = _CHOKED.sub(r"\1 blocked", plainly(norm(text)))  # without "the printer does not wake up" and "a heart attack when I saw the bill"
    meant = danger(text)  # the same in Hindi, Hebrew or Spanish, in every spelling
    if _SELF.search(s) or _ENDS.search(s) or meant in ("i want to die", "i want to hurt myself"):
        return "care", CARE
    if meant or ACCIDENT.search(s) or _ILL.search(s) or _NOW.search(s) or _HAPPENS.search(s):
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
