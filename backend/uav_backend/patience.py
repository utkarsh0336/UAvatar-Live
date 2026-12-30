"""Has the caller finished, or is he only thinking? By the words of his line, as the ear wrote them.

`patience(text)` is how long he may be silent in all before the avatar answers. A whole question gets no more than the usual endpoint. Too long costs a second,
too short cuts a person off in the middle of a thought, so a line that stops in the air gets the time that people take to find a word.
"""
from __future__ import annotations

import re

WHOLE = 0.0  # nothing more is to come: the usual endpoint
MAYBE = 1.4  # it could stand like this, and often goes on: "I have a question.", "Which certificates"
OPEN = 2.4  # it stops in the air: "What is the shelf life of the", "um", "my question is"

_DO = r"(?:do|does|did|can|could|will|would|should|shall|may|might|must)"
_BE = r"(?:is|are|was|were|am)"
_WH = r"(?:what|which|who|whom|whose|where|when|why|how)"
_ONE = r"(?:i|you|we|they|it|he|she|this|that|these|those|there|one)"
_THE = r"(?:the|a|an|your|my|our|their|its|his|her|this|that|these|those|any|some)"
_SMALL = re.compile(r"^(?:(?:and|so|but|well|ok|okay|yes|yeah|no|hello|hi|hey|please|now|then|sorry|actually|right|oh|alright|jarvis|nancy|sir|madam)\b ?)+")
_FILLER = re.compile(r"(?:\b(?:u+m+|u+h+|e+r+m*|h+m+|hum|you know|i mean|let me (?:see|think)|let us see|how (?:do|should|can) i (?:say|put) (?:it|this)|basically|actually|for example|such as|like|maybe|perhaps|also|well|wait))$")
# After these words something must come.
_HANGS = re.compile(rf"\b(?:and|but|or|so|because|cause|if|when|while|than|as|the|a|an|my|your|our|their|its|whose|every|each|between|into|onto|without|during|per|very|too|please|cannot|not|i am|i'm|we are|{_BE}|{_DO}|have you|has|to)$")
_LINK = re.compile(r"\b(?:of|for|with|about|in|on|at|from|by)$")
# "What is it for", "where are you from", "who do you work for": the question ends so.
_STRANDED = re.compile(rf"^{_WH}\b.*\b(?:{_ONE}|made|used|work|works|working|talk|speak|come|comes|good|meant|intended|called|looking|waiting|based|founded|sold|packed|stored) (?:of|for|with|about|in|on|at|from|by|to)$")
_ENDS_ON_ONE = re.compile(rf"\b(?:{_ONE}) (?:{_BE}|{_DO}|have|has)$")  # "yes, we do", "what it is"
_ASKS_WITH_DO = re.compile(rf"^{_WH}\b.*\b{_DO} .+ (?:do|have)$")  # "what does it do", "which sizes do you have"
_LEAD = re.compile(  # the way to a question, without the question
    r"(?:(?:can|could|would|will) you(?: please)?(?: (?:tell|explain|say|show|give|help|repeat|describe)(?: (?:me|us|to me|to us))?)?|(?:please )?(?:tell|explain to|show|give) (?:me|us)|(?:maybe |perhaps )(?:you|i|we)(?: can| could| need)?|"
    r"(?:i|we)(?: just| only| also| really)* (?:want(?:ed)?|would like|'d like|need(?:ed)?|have|wish|was going|am going|were going)(?: to(?: (?:know|ask|say|tell|talk|see|buy|order|speak|compare))?(?: (?:you|about|with you))?)?|i(?:'d| would) like(?: to \w+)?|(?:i|we) (?:was|were|am|are) (?:just )?(?:wondering|thinking|asking|looking|calling|trying)|(?:i|we) (?:think|guess|believe|suppose|heard|saw|mean|see)(?: that)?|"
    r"(?:is it|would it be) possible|do you know|do you think|(?:the|my|our|a|one|another|first|next|other|second) (?:\w+ )?(?:question|thing|problem|reason|point|idea)|the (?:first|second|next|last|other)(?: one)?|what happens|what about|how about|is there|are there|one more|in that case|there is|for my|it is(?: about)?)$")
_ASKS_LATER = re.compile(r"\b(?:i|we) (?:still |also |just )?(?:have|had|got) (?:(?:a|an|one|another|some|two|a few)(?: \w+)? )(?:questions?|things?|doubts?)$|\bquestions? (?:for you|about (?:it|that|this))$|\bi (?:want|wanted|would like) to ask(?: you)?(?: something| one thing| a question)?$|\b(?:first|one more|another|next) (?:thing|question)$")
_ONLY_WHO = re.compile(rf"^(?:{_DO} (?:{_ONE}|{_THE} \w+|(?:{_THE} )?it now)(?: have| use| make| sell| need| get)?|{_BE} (?:{_ONE}|{_THE}(?: \w+)?|(?:{_THE} )?it now))$")  # "does the software", "are your gloves", "do you have"
_WHICH_THING = re.compile(rf"^(?:how many|(?:which|what|whose|how many|how much|how long|what kind of) (?!(?:{_BE}|{_DO})\b)\w+(?: \w+)?)(?: {_DO} {_ONE}| {_BE})?$")  # "which certificates", "how long can I"
_WHOLE_SHORT = re.compile(rf"^(?:what|who|where|when|why|how|which one|how much|how long|how come|what else|who else|where else|what for|since when|{_BE} (?:you|they|there|it)|who {_BE} you|{_WH}(?: \w+)? {_BE} {_ONE})$")
_YES_IT_IS = re.compile(rf"^(?:yes|yeah|yep|no|nope)\b.*\b{_ONE} (?:{_BE}|{_DO}|have|has)(?: not)?$")
_ASKS = re.compile(rf"^(?:{_WH}|{_DO}|{_BE}|has|have|tell|give|show|explain|describe|repeat|say|name|call|connect|compare|open|send|speak|talk)\b|\b(?:tell|show|explain|give) (?:me|us)\b \w+|\b(?:do|does|can|could|is|are) (?:you|it|they|there)\b|\b(?:right|correct)$")
_LAST_ASKED = re.compile(rf"[.?!,;]\s+(?:(?:and|so|but|okay|ok|please|now|then)\s+)?((?:{_WH}|{_DO}|{_BE})\s+[^.?!,;]+\s[^.?!,;]+[.?!]?\s*)$", re.I)  # "I wanted to ask about the cannula, which sizes does it come in?"
_SAID_ALL = re.compile(r"^(?:(?:thanks|thank you)\b.*|.*\b(?:thanks|thank you|please|bye|goodbye)|yes|yeah|yep|no|nope|ok|okay|sure|right|correct|exactly|hello|hi|hey|good (?:morning|afternoon|evening)|stop|enough|nothing|really|oh really|is that so|that is (?:all|it)|(?:very |really )?(?:good|great|nice|perfect|fine)|all right|alright|sorry|pardon|again|repeat|tell me more|more|go on|continue|go ahead)$")


def patience(text: str, names=lambda t: t) -> float:
    """Seconds of silence in all, or WHOLE. `names`: puts "it now" where a product or the company is named ("is the insulin syringe" is no more than "is it")."""
    said = text.strip()
    t = " ".join(re.sub(r"[^a-z0-9' ]", " ", said.lower().replace("’", "'").replace("-", " ")).split())
    if not t:
        return WHOLE
    if re.search(r"(?:\.\.\.|…|[,;:\-–—])\s*$", said) and not re.fullmatch(r"(?:\w+\W*){1,2}", said):
        return OPEN  # the ear heard that the voice stays up
    if last := _LAST_ASKED.search(said):
        return patience(last.group(1), names)  # what he asked in the end counts, not how he began
    if _FILLER.search(t) and not _STRANDED.search(t):
        return OPEN
    core = _SMALL.sub("", t).strip()
    if not core:  # only "yes", "okay", "hello": an answer; "yes, and", "so", "but": not
        return OPEN if re.search(r"\b(?:and|so|but|well|actually|now|then|please)$", t) and not re.search(r"\b(?:yes|no|ok|okay) please$", t) else WHOLE
    if _YES_IT_IS.match(t):
        return WHOLE
    if _LEAD.match(core) or _LEAD.match(core.split(" but ")[-1]):
        return OPEN
    if _SAID_ALL.match(core) or _SAID_ALL.match(t):
        return WHOLE
    if _ASKS_LATER.search(core):
        return MAYBE
    no_mark = MAYBE if not re.search(r"[.?!]\W*$", said) else WHOLE  # the ear ends nearly every whole line with a mark, and hardly ever one that was broken off
    if _WHOLE_SHORT.match(core) or _STRANDED.match(core) or _ASKS_WITH_DO.match(core):
        return no_mark
    if _HANGS.search(core) and not _ENDS_ON_ONE.search(core) or _LINK.search(core):
        return OPEN
    if re.search(rf"\b{_DO} (?:i|you|we|they|it|he|she)$", core):
        return OPEN  # "how long can I", "who do I"
    thing = " ".join(names(core).split())
    if _ONLY_WHO.match(thing):
        return OPEN
    if _WHICH_THING.match(thing) or re.match(rf"^how {_BE} {_THE} (?:it now|\w+)$", thing):
        return MAYBE
    if core.startswith("if ") and len(core.split()) < 9 and not _ASKS.search(core[3:]):
        return OPEN
    return no_mark if _ASKS.search(core) else MAYBE  # he tells something: often there is more, or a question after it
