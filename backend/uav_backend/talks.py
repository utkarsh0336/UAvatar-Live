"""Prepared answers to whole questions (`talks.json` beside the cards.json of a pack): what the papers of a company explain, beyond single facts.

A talk: id, about (a product, "company", or several for "the difference between A and B"), asks (ways to ask it, with the name), follows (the same as a follow-up,
without the name), say (three wordings of one answer), more (steps deeper, each in two wordings), next (ids that fit after it), part_of (the product that it is
a part of: "the forms in A"), as (another wording for one avatar), status.
Only talks with the status "approved" are loaded, and every sentence is spoken as it stands. The talk is found by plain search over its questions: no language
model, so the answer is there at once, and also on a day when the free requests of the model are used up.
"""
from __future__ import annotations

import difflib
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .hinglish import english
from .knowledge import plain

ALMOST = 0.92  # the prepared question itself: also when a rule would refuse one of its words
STRONG = 0.80  # so near to a prepared question that nothing else can be meant: before every other rule
NEARLY = 0.55  # the last try, when the language model gave no topic: only about the product that he named
GOOD = 0.62  # near enough, when no rule before it had an answer
IN_TALK = 0.50  # a follow-up about the product that is being talked about
NAME = 1.5  # what the name of the product weighs, when it is missing in his question
CLEAR = 0.04  # so much nearer than the next one about another product, when he named none

_SMALL = frozenset("""a an the of to in on at for with by from and or is are was were be been being do does did can could will would shall should may might i we you me us my our your it its this that these those
 there here he she they them their his her one ones so ok okay well fine please kindly just really actually only also too both all then now tell explain describe say know want like about let give giving gives show something anything some any have has had having
 get gets getting got s t re am im than if as but very exactly mean word words simple simply short shortly brief briefly detail details bit little question sir madam mam maam ji yaar hello hi hey yes no na dont doesnt cant kind sort else other more thing things
 heard hear talked speaking come comes""".split())
_FOR_WHOM = re.compile(r"\bwho(?=(?: \w+){1,4} for$)|\bfor who\b")
_MADE_OF = re.compile(r"\bma(?:d|k)e(?:s)? (?:up )?(?:of|from|out of)\b|\bmaterials?\b")
STANDS = re.compile(r"\bstands? for\b|\bmean(?:s|ing)?(?: of)?\b|\bfull (?:form|name)\b|\b(?:long|short) form\b")
_YOURSELF = re.compile(r"\b(?:are|were|do|did|can|will|would|have|could) you (?!(?:please |also |kindly )?(?:tell|say|explain|give|show|help|have|sell|make|made|offer|repeat|provide|supply|do for|know about|people|guys|got|send|describe|manufacture|produce|deliver|ship|want|mean|think))|\byou(?: are|r?self| do| can| speak| see| hear)\b|\byour (?:self|voice|face|name|memory|languages?|answers?|knowledge|job|eyes|picture|appearance|look|looks|lips|mouth|brain|creator|maker|data)\b")
_UNKNOWN = re.compile(r"\b(?:do|does|did)(?: not|nt|n t| ?n't) know\b|\bnot know\b")
_BETWEEN = frozenset({"differ", "better"})
_ASKS = {"what": 0.2, "which": 0.25, "who": 0.7, "whom": 0.7, "where": 0.8, "when": 0.8, "why": 0.8, "how": 0.45, "not": 0.6, "without": 0.8, "many": 0.6, "much": 0.6}
# One word for what people say in several. Only used to find an answer, never to say something.
_ONE = {w: to for to, said in {
    "differ": "difference differences different differ differs versus vs compare compared comparison distinguish distinction", "benefit": "advantage advantages benefits value useful helpful gain gains worth",
    "start": "begin begins beginning starts starting launch", "found": "founded founder founders established started incorporated", "person": "human humans people persons somebody someone", "staff": "employee employees worker workers workforce personnel",
    "work": "works working function functions functioning", "make": "makes making made build builds building built create creates creating created", "limit": "limits limitation limitations restriction restrictions restricted weakness",
    "approve": "approval approvals approved approver approvers approves approving", "stop": "interrupt interrupts interrupting interruption stops", "remember": "memory remembers recall",
    "language": "languages hindi hinglish arabic", "secure": "security safe safety secured", "store": "storing stores storage kept stored record recording records recorded", "phone": "mobile smartphone",
    "connect": "integrate integrates integration integrations connection connections connects connected link links linked connector connectors", "purpose": "goal aim meant intended objective", "company": "firm organisation organization business businesses companies",
    "learn": "train trained training trains learning", "example": "examples instance scenario", "step": "steps stage stages phase phases", "kind": "kinds type types sort sorts", "problem": "problems issue issues challenge pain",
    "document": "documents paper papers sop sops file files", "voice": "voices speech speak speaks speaking talk talks talking spoken", "picture": "image images photo", "replace": "replaces replacing replacement substitute instead",
    "break": "breaks broken breakdown fails fail failed failure failing wrong", "absent": "away leave holiday vacation", "change": "changes changed changing revise revised revision revisions update updated updates edit"}.items() for w in said.split()}
# He wants to hear more of what was just said.
DEEPER = re.compile(r"(?:(?:and|ok|okay|yes|please|so|then|but|hm+|oh|interesting|nice|good|great|right|sure|well|can you|could you|will you|would you|i want to|i would like to) )*"
                    r"(?:(?:tell|give|say|explain|share|know|hear|show)(?: me| us)?(?: (?:it|this|that))? )?(?:(?:a |some |any )?(?:bit|little|lot|much|something|anything|few) )*"
                    r"(?:more(?: (?:about|on|of|details?|information|info)(?: (?:it|this|that|them))?)?|(?:in |into |with )?(?:more |some |full |further |greater |all )?(?:details?|depth)|deeper|further|what else(?: (?:can you (?:tell|say)\b.*|does (?:it|this|that) \w+|should i know\b.*|is there(?: to (?:know|say|tell))?))?|anything else(?: i should know)?"
                    r"|go on|go ahead|continue|carry on|keep going|elaborate(?: (?:on )?(?:it|this|that))?|go (?:a (?:bit|little) )?(?:deeper|further)(?: into (?:it|this|that))?|expand(?: on)?(?: (?:it|this|that))?|and then|then what|what (?:happens|comes) (?:next|then|after that)|next"
                    r"|explain(?: (?:it|this|that))?(?: to me)?(?: (?:better|properly|clearly|again|more|in (?:more )?(?:detail|depth)))?|how exactly|how (?:exactly )?(?:does|do|can|will|would) (?:it|that|this|they) (?:do|work|happen|handle)(?: (?:that|this|it))?(?: exactly)?|how so|how come|why not(?: now)?|why(?: is (?:that|it|this)(?: (?:so )?(?:useful|helpful|good|important|needed|necessary))?(?: so)?)?|how(?: is that)?|(?:an? |one |some )?(?:other |another )?examples?|for (?:example|instance)|(?:make|say) (?:it|that) (?:simpler|clearer|easier)|what do you mean(?: by that)?|meaning)"
                    r"(?: (?:please|about (?:it|this|that)|now|then|of (?:it|this|that)|for (?:me|us)))*")
DETAIL = re.compile(r"\bin (?:more |full |great |some )?(?:detail|details|depth)\b|\bdetailed\b|\bdeep(?:ly|er)?\b|\bcomplete(?:ly)?\b|\bthorough(?:ly)?\b|\beverything (?:about|on)\b|\bfully\b|\bstep by step\b|\belaborate\b", re.I)


def _stem(w: str) -> str:
    w = _ONE.get(w, w)
    if re.search(r"\d", w):
        return w
    w = re.sub(r"(?<=[a-z]{3})(?:ies|ied)$", "y", w)
    w = re.sub(r"(?<=[a-z]{4})(?:ings?|edly|ed|es|s|ly)$", "", w) if not w.endswith("ss") else w
    return w[:6]


def sentences(text: str) -> tuple[str, ...]:
    return tuple(s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s)


@dataclass(frozen=True)
class Talk:
    id: str
    about: tuple[str, ...]
    asks: tuple[str, ...]
    follows: tuple[str, ...]
    say: tuple[str, ...]
    more: tuple[tuple[str, ...], ...] = ()
    next: tuple[str, ...] = ()
    part_of: str = ""
    opens: bool = False  # what is told when nothing but the name of the product was said: "do you have A"
    own: dict = field(default_factory=dict, compare=False)  # avatar -> its own wordings: what Nancy says about Nancy

    def ways(self, avatar: str) -> tuple[str, ...]:
        return self.own.get(avatar) or self.say

    @classmethod
    def of(cls, t: dict) -> "Talk":
        about = t["about"]
        return cls(t["id"], (about,) if isinstance(about, str) else tuple(about), tuple(t["asks"]), tuple(t.get("follows", ())), tuple(t["say"]), tuple(tuple(x) for x in t.get("more", ())), tuple(t.get("next", ())), t.get("part_of", ""), bool(t.get("opens")),
                   {who: tuple(x["say"]) for who, x in t.get("as", {}).items()})


@dataclass(frozen=True)
class Hit:
    score: float
    talk: Talk
    named: bool  # he said the name of the product, or spoke to the avatar about itself
    whole: bool = False  # nothing that he asked is foreign to this answer


class Talks:
    """The talks of one pack. `names`: product -> how it is called, in plain words."""

    def __init__(self, talks: list[dict], names: dict[str, set[str]], company: set[str]):
        self.all = [Talk.of(t) for t in talks if str(t.get("status", "")).lower() == "approved"]
        self.ids = {t.id: t for t in self.all}
        self.word_for_word = {plain(a): t for t in reversed(self.all) for a in t.asks}  # each prepared question as a whole, word for word
        self.asked_so = {plain(a): t.id for t in reversed(self.all) for a in reversed(t.asks)}
        self.of: dict[str, list[Talk]] = {}
        for t in self.all:
            for p in t.about:
                self.of.setdefault(p, []).append(t)
        self._called: dict[str, set[str]] = {}
        for p, ns in (*names.items(), ("company", company)):
            for n in ns:
                self._called.setdefault(n, set()).add(p)
        self._name = re.compile(rf"\b(?:{'|'.join(map(re.escape, sorted(self._called, key=len, reverse=True)))})(?:s)?\b" if self._called else r"(?!)")
        self._name_ai = re.compile(rf"(?:{self._name.pattern})(?: ai\b)?")  # "UCXO AI" is the name; "is there AI in UCXO" asks for it
        self.whole_of = {p: t.part_of for t in self.all if t.part_of for p in t.about}
        # A name that only one or two of many talks about a product use is no other word for it, but a thing of its own: "AirPro on the blood gas syringe"
        used: dict[str, set[str]] = {}
        for t in self.all:
            for n in {n for a in t.asks for n, _ in self._names_in(a)}:
                used.setdefault(n, set()).add(t.id)
        usual = {n for n, on in used.items() if len(on) > 2}  # the short form of a usual name is no thing of its own: "UBOSS" beside "UBOSS AI"
        self.special = frozenset(n for n, on in used.items() if len(on) < 3 and not any(u.startswith(n + " ") and self._called[u] == self._called[n] for u in usual) and len(self._called[n]) == 1 and len(self.of.get(p := next(iter(self._called[n])), ())) > 3 and n != p.replace("-", " "))
        self.asked = {t.id: [self._bag(a) for a in t.asks] for t in self.all}
        self.follow = {t.id: [self._bag(a) for a in t.follows] for t in self.all}
        self.ask_names = {t.id: [self.named(a) for a in t.asks] for t in self.all}
        self.to_you = {t.id: [not on and bool(_YOURSELF.search(plain(a))) for a, on in zip(t.asks, self.ask_names[t.id])] for t in self.all}
        self.with_name = {t.id: [0.0 if y else 1.0 if on else 0.5 for on, y in zip(self.ask_names[t.id], self.to_you[t.id])] for t in self.all}  # how much of the question is its name
        self.own_words = {t.id: set().union(*self.asked[t.id], *self.follow[t.id], self._bag(" ".join(t.say))) for t in self.all}
        self.words = {t.id: self.own_words[t.id].union(self._bag(" ".join(w for m in t.more for w in m))) for t in self.all}
        self.df = Counter(w for t in self.all for w in set().union(*self.asked[t.id], *self.follow[t.id]))
        self.vocabulary = dict.fromkeys(sorted({w for ws in self.words.values() for w in ws if w[:1] != "="}))
        self._near: dict[str, str] = {}
        self._weights: dict[str, float] = {}
        self._found: dict[tuple, list[Hit]] = {}  # one question is looked up a few times on its way through the rules
        self.heavy = {t.id: ([self._sum(a) for a in self.asked[t.id]], [self._sum(a) for a in self.follow[t.id]]) for t in self.all}
        self.with_word: dict[str, set[str]] = {}  # word -> the talks that are asked for with it
        for t in self.all:
            for w in set().union(*self.asked[t.id], *self.follow[t.id]):
                self.with_word.setdefault(w, set()).add(t.id)
        self.bare = {t.id for t in self.all if any(not a for a in self.asked[t.id])}  # "what is A": nothing but the name

    def _names_in(self, text: str) -> list[tuple[str, set[str]]]:
        """The names in the words, in their order, each with the products that are called so."""
        return [(n, self._called[n]) for m in self._name.finditer(plain(text)) if (n := m[0] if m[0] in self._called else m[0].removesuffix("s"))]

    def named(self, text: str) -> set[str]:
        """The products (and "company") whose names stand in the words."""
        return set().union(*(on for _, on in self._names_in(text)))

    def unnamed(self, text: str) -> str:
        """The words without the names of products."""
        return " ".join(self._name.sub(" ", plain(text)).split())

    def in_order(self, text: str) -> list[str]:
        """The products that he names, as they come."""
        return list(dict.fromkeys(p for _, on in self._names_in(text) for p in sorted(on)[:1]))

    def _bag(self, text: str) -> frozenset[str]:
        """The words that say something, without the names; small words are left out, the words of asking stay."""
        text = english(text)
        own = {f"={n}" for n, _ in self._names_in(text) if n in getattr(self, "special", ())}
        t = STANDS.sub("meaning", _MADE_OF.sub("material", _FOR_WHOM.sub("whom", _UNKNOWN.sub("unknown", self._name_ai.sub(" ", plain(text))))))
        return frozenset(own | {w if w in _ASKS else _stem(w) for w in t.split() if w not in _SMALL})

    def _weight(self, w: str) -> float:
        if (had := self._weights.get(w)) is not None:
            return had
        n = len(self.all) or 1
        weight = _ASKS[w] if w in _ASKS else 1 + math.log(1 + n / (1 + self.df.get(w, 0))) / math.log(2 + n)
        if len(self._weights) < 50000:
            self._weights[w] = weight
        return weight

    def _sum(self, words) -> float:
        return sum(map(self._weight, words))

    def _known(self, w: str) -> str:
        """The word as the talks write it, when the ear or the fingers made a small mistake."""
        if w in self.vocabulary or w in _ASKS or len(w) < 5 or w[0] == "=" or re.search(r"\d", w):
            return w
        if w not in self._near:
            if len(self._near) > 5000:
                self._near.clear()
            self._near[w] = like = next(iter(difflib.get_close_matches(w, self.vocabulary, n=1, cutoff=0.83)), w)
            return like
        return self._near.get(w, w)  # another call may just have emptied it

    def _alike(self, q: frozenset[str], a: frozenset[str], heavy: float, missing: float = 0.0) -> float:
        """`heavy`: the weight of both together. `missing`: the name stands in the prepared question, and he neither said it nor talks about it."""
        if not q and not a:
            return 0.0 if missing else 1.0
        both = q & a
        return 2 * self._sum(both) / (heavy + missing) if both else 0.0

    def find(self, text: str, around: str = "", last: str = "") -> list[Hit]:
        """The talks that answer the question, the best first. `around`: the product that is talked about; `last`: the talk that was said before."""
        if not self.all:
            return []
        if (had := self._found.get((text, around, last))) is not None:
            return had
        out = self._find(text, around, last)
        if len(self._found) > 500:
            self._found.clear()
        self._found[text, around, last] = out
        return out

    def _find(self, text: str, around: str, last: str) -> list[Hit]:
        named, t = self.named(text), plain(text)
        named = named - {self.whole_of.get(p, "") for p in named}  # "the forms in A" is a question about the forms
        products = named - {"company"}  # "what does the company do about broken machines" may be told by a product
        q = frozenset(map(self._known, self._bag(text)))
        if not q and len(named) == 1 and (open := next((t for t in self.of.get(next(iter(named)), ()) if t.opens), None)):
            return [Hit(1.0, open, True, True)]
        weight = sum(map(self._weight, q))
        you, your, over = bool(_YOURSELF.search(t)), bool(re.search(r"\byou(?:r|rs)?\b", t)), self.whole_of.get(around, "")
        mine = you and not products and bool(re.search(r"\b(?:me|my|myself|this (?:call|talk|conversation))\b", t))
        between = bool(q & _BETWEEN)
        two = len(products) < 2 and between and len(named | ({around} if around else set())) > 1  # "how is that different from A"
        out: list[Hit] = []
        may = set().union(*(self.with_word.get(w, ()) for w in q)) if q else self.bare
        for t in self.all:
            if t.id not in may:
                continue
            about = set(t.about)
            of_it, near = bool(products & about) or named == {"company"} == about, bool(around) and around in about
            part = t.part_of in products and not of_it
            beside = near and bool(products) and not of_it  # in a talk about A he names B: "why the dry B" is a question about A
            if products and not (of_it or part or beside) or two and not {around} | named <= about:
                continue
            above = bool(over) and over in about and not products  # of the module we came to the whole: "is it safe"
            ours = your and about == {"company"} and not products
            down = not products and not near and bool(around and t.part_of) and (t.part_of == around or t.part_of == over and len(q - _ASKS.keys()) > 1)  # from the whole to one of its modules, or from one to another
            alone = you and weight < 0.5 and not products  # "what can you do": nothing in it but the avatar
            if weight < 0.5 and not (products or near or named or alone and any(self.to_you[t.id])):
                continue  # "what can you tell me about"
            known = of_it or near or above or ours
            asks_w, follows_w = self.heavy[t.id]
            best = max((self._alike(q, a, weight + h, NAME * (n * (not known and not (on and on <= named)) + (y and not you) + bool(products and len(on) > 1 and not on <= {*named, around}))) for a, h, n, y, on in zip(self.asked[t.id], asks_w, self.with_name[t.id], self.to_you[t.id], self.ask_names[t.id])
                        if (a or not self.follow[t.id] and not on or on & about and (on <= about or on & products)) and (not beside or products <= on) and (not part or products & on) and (y or not alone)), default=0.0)
            if ((near or above) and not products or of_it) and not alone:
                best = max(best, max((self._alike(q, a, weight + h) for a, h in zip(self.follow[t.id], follows_w) if a), default=0.0) * (0.97 if of_it else 1))
            if down and best < 0.9 and (once := max((self._alike(q, a, weight + h) for a, h in zip(self.follow[t.id], follows_w) if a), default=0.0)) > 0.9:
                best = once  # only when it is asked just so
            else:
                down = False
            if not best or best < 0.9 and not q - _ASKS.keys():
                continue  # "where is it" is not "where should I start with it"
            held = sum(map(self._weight, q & self.words[t.id])) / weight if weight else 1.0
            whole = q <= self.own_words[t.id]
            score = 0.8 * best + 0.2 * held
            if part:
                score -= 0.1
            elif beside:
                score -= 0.03
            elif products:
                score += 0.06 if len(products) > 1 and products <= about else -0.12 * (len(about - products) > 0) - 0.2 * (len(products - about) > 0)
            elif above or ours and not near:
                score -= 0.1 if above else 0.03
            elif down:
                score -= 0.05 if t.part_of == around else 0.15
            elif not near and not of_it:
                score -= 0.03 if not around or around == t.part_of else 0.2 if about == {"company"} else 0.3  # in the middle of a talk about something else
            elif near and len(about) > 1 and not between and "which" not in q:
                score -= 0.1  # he asks about the one, not about the two
            if "many" in q and t.id not in self.with_word.get("many", ()):
                score -= 0.2  # "how many people work there" wants a number
            if mine and not any(self.to_you[t.id]):
                score -= 0.25  # "are you recording me", in the middle of a talk about something that records
            if last and t.id == last and best < 0.95:
                score -= 0.12  # he goes on: rather the next thing than the same once more
            out.append(Hit(round(score, 4), t, of_it or part or you and any(self.to_you[t.id]), whole))
        just = self.asked_so.get(plain(text), "")  # "what is A" and "what is the filter on A" may leave the same words: then the one that was asked just so
        return sorted(out, key=lambda h: (-h.score, h.talk.id != just, len(set(h.talk.about) - named)))  # equally near: the one that tells of nothing else

    def best(self, text: str, around: str = "", last: str = "", least: float = GOOD) -> Hit | None:
        """The one talk that is meant, or None: too far from all, or two of different things equally near when he named nothing."""
        hits = self.find(text, around, last)
        if not hits:
            return None
        top = hits[0]
        near = bool(around) and around in top.talk.about
        if top.score < (min(least, IN_TALK) if near and not top.named and least < STRONG else least):
            return None
        if not top.named and not near and any(h.score > top.score - CLEAR and not set(h.talk.about) & set(top.talk.about) for h in hits[1:]):
            return None
        return top

    def first(self, product: str, told=()) -> Talk | None:
        """What is told first about a product, or next when that was said."""
        return next((t for t in self.of.get(product, ()) if t.id not in told and t.about[0] == product), None)

    def lines(self):
        """Every sentence that may be spoken."""
        for t in self.all:
            for way in (*t.say, *(w for x in t.own.values() for w in x), *(w for m in t.more for w in m)):
                yield from sentences(way)
