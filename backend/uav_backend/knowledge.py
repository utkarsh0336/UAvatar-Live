"""Knowledge packs: approved fact cards (cards.json) that an avatar may say. A pack lies in a private folder, never in the repository.

A card: id, product, names, field, variant, value, say, source, status. Only cards with the status "approved" are loaded. The sentence `say` is spoken
as it stands; numbers and codes come from the card and from nowhere else. Finding the card is plain search, no language model.
"""
from __future__ import annotations

import difflib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .language import same_facts

FIELDS = ("company", "contact", "certificate", "shelf_life", "storage", "sterile", "packing", "codes", "sizes", "intended_use", "feature")
_ASKS = [(f, re.compile(p)) for f, p in (
    ("shelf_life", r"\bshelf ?life\b|\bhow long (?:it|they|this|that) (?:will |can )?(?:remain|stay|last|be good)|\bexpir\w*|\bbest before\b|\bhow long\b.*\b(?:keep|last|lasts|good|usable|shelf)\b|\bhow old\b.*\bget\b|(?<!since )(?<!last )\bhow many (?:years|months)\b(?!.*\b(?:business|company|working|experience|market)\b)|\bhow long\b.*\bvalid\b|\b(?:last|lasts|good|keep|keeps|valid|usable|stay|stays) (?:for |up to |about |more than |only )?\d+ (?:years?|months?)\b"),
    ("storage", r"(?<!medical )(?<!drug )\bstor(?:e|ed|age|ing)\b(?! data)|\b(?:where|how) (?:(?:to|do i|do we|should i|should we|can i) )?keep (?:it|them|this|these|the)\b|\bhow (?:to )?keep(?: in)?$|\b(?:cool|cold|dry) place\b|\btemperature\b|\bhumidity\b|\bfridge\b|\brefrigerat\w*|\bfreez\w*|\bfrozen\b"),
    ("sterile", r"\bsteril\w*|\bgamma\b|\bethylene\b|\beto\b"),
    ("certificate", r"\bcertif\w*|\bapprov\w*|\bregistered\b|\bfda\b|\bce\b|\biso\b|\btga\b|\bmdr\b|\bclearance\b|\blicen[cs]ed\b"),
    ("contact", r"\bon the (?:internet|web|net)\b|\b(?:phone|telephone|toll free|customer care|e ?mail|mail address)\b|\b(?:web ?site|web page|whatsapp)\b|\b(?:reach|contact|call) (?:you|spm|the (?:company|team))\b|\bhow (?:(?:do|can|should|to) )?(?:(?:i|we) )?contact\b|\b(?:call|contact) how\b|\bnumber of the company\b|\bwhom? (?:should|do|can|must|to) (?:(?:i|we) )?(?:contact|call|ask|talk|speak|write)\b"),
    ("codes", r"(?<!source )\bcodes?\b|\b(?:reference|article|item|catalogue|catalog|order|ref) (?:number|no)\b|\bgtin\b"),
    ("packing", r"\bpack\w*|\b(?:per|a|one|each|in the|in a) (?:box|carton|case)\b|\bhow many (?:pieces?|pcs)\b|\bhow many\b.*\bin (?:a|an|one|each|1|the) (?:\w+ )?(?:box|carton|case|pack|packet|tray|bag|roll|strip)\b|\bbox quantity\b|\bcartons?\b|\bpouch\w*|\bblister\w*"),
    ("sizes", r"\bsizes?\b|\bhow many (?:ml|mls|gauges|litres?)\b|(?<!priming )(?<!measured )\bvolumes?\b|\bdimensions?\b|\bdiameters?\b|\bgauges?\b|\bstrengths?\b|\blengths?\b|\bhow (?:big|large|long is|thick)\b|\bmodels?\b|\bwhich (?:french|needles?|ml)\b|\bhow long (?:is|are) (?:it|that|this|the)\b(?!.*\b(?:good|valid|usable)\b)|\b(?:xs|xl|xxl|small|medium)\b"),
    ("feature", r"\bmaterials?\b|\blatex\b|\bmade (?:up |out )?(?:of|from)\b|\bfeatures?\b|\bcolou?rs?\b|\bspecial\b|\badvantages?\b|\bbenefits?\b"),
    ("intended_use", r"\b(?:used?|good|meant|intended|need(?:ed)?|do you use \w+|is it|are they) for\b|\bwhat for\b|\bpurpose\b|\bindicat\w*|\bintended\b|\b(?:the|its|main|what) use\b(?! by)|\bused (?:in|by)\b"),
)]
_COMPANY = re.compile(r"\bhow many (?:products|items|categories)\b|\b(?:product )?categories\b|\bwho are you as\b|\bwhat (?:kind of |sort of )?(?:products?|things) (?:do|does)\b|\bwhat (?:do|does) (?:you|your company|the company|\w+ \w+|\w+) (?:make|do|produce|sell|manufacture|offer)\b|\bmanufactur\w*|\bfound(?:ed|er)\b|"
                      r"\bwhere (?:are|is) (?:\w+ ){1,3}based\b|\bfactory\b|\bmade in\b|\bowners?\b|\bceo\b|\bmd\b|\bsituated\b|\bplants?\b|\bheadquarters?\b|\boffices?\b|\blocated\b|\baddress\b|\bdirector\b|\bcountries\b|\bexport\w*|\bclean ?rooms?\b|\babout (?:your|the) company\b|\bwho (?:runs?|heads?|leads?|is (?:in charge|behind|the (?:head|boss)))\b|\bnations\b|\babroad\b|\boverseas\b|\bwhere\b.*\b(?:produced|manufactured|made)\b|\bstands? for\b|\bfull form\b|\b(?:core values|your values|vision|mission|motto)\b|\bproduct range\b|\bwhich products\b")
_WHAT = re.compile(r"\bwhat(?: is| are|s)\b|\btell me (?:\w+ ){0,2}about\b|\bwhat$|\bexplain\b|\bdescribe\b|\b(?:do )?you (?:people )?(?:have|make|sell|offer|keep|are having|are making)\b|\bis there\b|\bthere (?:is|are|also)\b|\binformation (?:on|about)\b|\b(?:looking for|interested in|i need|we need)\b")
_MARKS = {"fda": "fda", "usa": "fda", "america": "fda", "us": "fda", "ce": "ce", "europe": "ce", "eu": "ce", "mdr": "mdr", "iso": "iso", "13485": "iso", "tga": "tga", "australia": "tga", "sedex": "sedex", "gmp": "gmp", "whogmp": "whogmp", "who": "whogmp", "cdsco": "cdsco", "bis": "bis", "isi": "isi", "nabl": "nabl"}
_LANDS = set("japan china brazil canada mexico korea russia uk britain germany france israel dubai uae saudi arabia egypt nigeria kenya africa turkey vietnam indonesia thailand anvisa pmda health".split())
_STOP = set("""the a an of for to in on at is are was were be do does did can could would will i you your me my we us our it its this that these those what which how who when where why and or
 please tell about have has with from there any some know like need want give say so um uh as by one ones many much come comes made make get used use uses good shelf life store stored storage temperature sterile sterilized sterilised size sizes code codes packed intended purpose""".split())
# Words that carry a spoken question and say nothing about its subject.
_FILL = set("""not no na yes yaar mam madam sir ji just only really actually please okay kindly year years month months day days long time times thing things people kept keep be been being
 got getting having gives give giving come coming available also too both all right left large big whether until till anyway fine now then them they their his her again same other else more ok well leave after before
 father mother dad mom mum son daughter wife husband brother sister friend nurse nurses doctor doctors staff cant dont doesnt out off without help helps buy buying pay paying bring
 something anything somebody make making product products put inside every sort kind types type yours mine""".split())
# How visitors say what the cards say in another word. Used to find a card, never to say something.
_SAME = {w: to for to, said in {"director": "owner owners boss md ceo", "located": "situated", "stick": "prick pricks", "diaper": "diper", "diapers": "dipers", "infant": "baby babies newborn", "task": "tasks", "form": "forms",
                                  "pediatric": "kid kids child children paediatric", "secretions": "phlegm mucus sputum", "lavender": "purple", "bed": "mattress bedding", "prevent": "prevents prevention protect protects protected protection avoid avoids", "demo": "try trial",
                                  "surgical": "surgeon surgeons surgery", "proof": "waterproof", "fitting": "compatible compatibility", "clear": "transparent",  # else "water" and "company" are found in them
                                  "usa": "america american", "students": "student study studying college", "buyers": "customer customers buyer", "drugs": "medicine medicines medication medications", "agreement": "contract contracts"}.items() for w in said.split()}
_WHO_IS = re.compile(r"\bwho (?:is|are|was) (?:the|your|its|their) (?!.*\b(?:for|behind)$)\w+|\bwho (?:made|makes|built|builds|founded|owns|invented|developed|manages|created)\b")
_SOMEBODY = re.compile(r"\bM(?:r|s|rs)\b|\b(?:has|is) [A-Z]\w+ [A-Z]\w+ as\b|\bcompany of\b|\bpart of\b|\b[Mm]anufactur|\bmade by\b|\bteam\b|\bby [A-Z]")
_WHO_WHERE = re.compile(r"\b(?:is|are|be) (?:intended |used |intended to be used |intended for use |indicated )?(?:for|in|by) (?:use in |use by )?(?:a |the |all )?(?:trained|healthcare professionals|hospitals?|clinics?|home|patients|diabetic patients|neonatal patients|healthcare environments)\b(?! (?:during|who need|with))|\birrespective of age\b|\bof all age")
_ASKS_WHO_WHERE = re.compile(r"\bwho\b|\bwhere\b|\bwhom\b|\bhospitals?\b|\bclinics?\b|\bhome\b|\badults?\b|\bchild\w*\b|\bages?\b|\bpatients?\b|\bnurses?\b|\bstaff\b|\bdoctors?\b|\bmen\b|\bwomen\b|\bbab(?:y|ies)\b|\bprofessionals?\b")
_MEASURE = re.compile(r"\b(?:what|which|how much) (?:is the |are the )?(?:pressure|weight|volume|thickness|percent\w*|speed|force|diameter|width)\b|\b(?:small|bigg|long|short|larg|thinn|thick|wid|tall|heavi|light)est\b")
_PART_OF_IT = re.compile(r"\b(waist|hip|chest|palm|finger|pore|thick|thickness|weight|heavy|weigh)\b")
_COUNT = re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|hundred|single|both)\b", re.I)
_ANY = re.compile(r"\b(?:on|for|in) (?:the|my|our|a|any) (?:mobile |smart ?)?phone\b(?! number)|\bphone (?:app|version)\b|\b(?:make|build|create|design|develop|need|want) (?:(?:me|us|my|our|a|an|one|new|the) )*(?:\w+ ){0,3}(?:web ?site|web page)\b(?<!your website)(?<!your web site)|\b(?:like|one|new|best|good|nice|cheap|my|our|shopping) (?:\w+ )?(?:phone|web ?site|web page|whatsapp)\b(?! number)")  # "the best phone to buy", "one shopping website", "is it on the phone": not how to reach us
_WEEK = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bweek\w*\b|\b(?:opening|office|working) (?:hours?|times?)\b|\b24\b")
# What speech recognition and quick typing make of "shelf life".
_SHELF = re.compile(r"\b(?:self|shelf|sell|shell|shelve|chef|selfs|shelfs|shelves|sheff|celf|slef|shef) ?(?:life|lives|live|lifes|lief|lyf|lie)\b|\b(?:self|shelf|sell) (?:light|flight|like)\b")
_DATE = re.compile(r"\b(?:which|what) (?:date|day|month|year)\b|^(?:and |so |but )?when (?:is|was|were|did|does|will)\b|\bsince (?:when|how)\b")
_NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: n for n, w in zip(range(20, 100, 10), "twenty thirty forty fifty sixty seventy eighty ninety".split())}
_UNITS = [(r"(?:ml|mls|mil|mils|milli ?lit(?:re|er)s?|cc)", "ml"), (r"(?:mm|milli ?met(?:re|er)s?)", "mm"), (r"(?:cm|centi ?met(?:re|er)s?)", "cm"), (r"(?:g|gauge)", "g"), (r"(?:fg|fr|french)", "fg")]
_COLOR = re.compile(r"\b(?:red|blue|green|yellow|orange|violet|purple|lavender|pink|gr[ae]y|white|black)\b")
_ORDINARY = set("safe safety flow soft easy quick light clear smart plus care pure fine long short volume blood adult pressure line custom solution solutions collector work machine engine agent forms document control delegation settings master planner builder boards mart hr measured wound volume support supports".split())  # part of a name, but alone just a word: "is it safe to say"
GENERIC = set("syringe syringes catheter tube set needle cap kit prefilled pre filled device product products sterile iv medical new free line n a na".split())


_BEFORE_YOU = set("do did can could will would should shall if when have are were may might how why".split())
_OF_LIFE = {"partner", "partners", "education"}
_UNIT_WORDS = set("ml mls mil mils cc mm cm inch inches g gauge fr french litre liter millilitre milliliter millilitres milliliters".split())


def _digits(words: list[str]) -> list[str]:
    """Numbers said in words as digits: "twenty two" -> 22, "hundred fifty" -> 150, "zero point five" and "half ml" -> 0.5. A lone "one" or "zero" stays a word, "one ml" does not."""
    out, i, n = [], 0, len(words)
    below = lambda w: int(_NUMBERS[w]) if w in _NUMBERS else None  # noqa: E731

    def small(i: int) -> tuple[int | None, int]:
        if i < n and words[i] in _TENS:
            more = below(words[i + 1]) if i + 1 < n else None
            return (_TENS[words[i]] + more, i + 2) if more and more < 10 else (_TENS[words[i]], i + 1)
        return (below(words[i]), i + 1) if i < n and words[i] in _NUMBERS else (None, i)

    while i < n:
        w = words[i]
        value, end = (int(w), i + 1) if w.isdigit() else (1, i) if w == "hundred" else small(i)
        if w == "half" and i + 1 < n and words[i + 1] in _UNIT_WORDS:
            out.append("0.5")
            i += 1
            continue
        if value is not None and end < n and words[end] == "hundred":
            more, after = small(end + 1 + (end + 2 < n and words[end + 1] == "and"))
            value, end = value * 100 + (more or 0), after if more else end + 1
        point = end if value is not None else i
        if point + 1 < n and words[point] == "point" and (words[point + 1] in _NUMBERS or words[point + 1].isdigit()):
            tail, end = "", point + 1
            while end < n and (words[end] in _NUMBERS or words[end].isdigit()):
                tail, end = tail + _NUMBERS.get(words[end], words[end]), end + 1
            out.append(f"{value or 0}.{tail}")
        elif value is None or (w in ("one", "zero") and end == i + 1 and not (end < n and words[end] in _UNIT_WORDS)):
            out.append(w)
            end = i + 1
        else:
            out.append(str(value))
        i = end
    return out


_DONE: dict[str, str] = {}  # what stands on the cards, made plain once; never a word of a caller


def plain(text: str) -> str:
    """Lower case, words with one space: "I. V. canula, 10 ml" -> "iv canula 10ml"."""
    if text in _DONE:
        return _DONE[text]
    t = text.lower().replace("colour", "color").replace("’", "'").replace("'s ", " ").replace("'", "")
    t = re.sub(r"[^a-z0-9.+%]+", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    t = re.sub(r"\bi v\b", "iv", re.sub(r"\ba b g\b", "abg", re.sub(r"\bs p m\b", "spm", " ".join(t.split()))))
    t = re.sub(r"\b(?:[b-hj-z] )(?:[a-z] )*[a-z]\b|\bi (?:[b-hj-z] )+[b-hj-z]\b", lambda m: m.group().replace(" ", ""), t)  # letters said one by one: "c e", "k p i"
    t = _SHELF.sub("shelf life", " ".join(_digits(t.split())))
    t = re.sub(r"(?<=\d) ?per ?cent\b", "%", t)
    for unit, short in _UNITS:
        t = re.sub(rf"\b(\d+(?:\.\d+)?) ?{unit}\b", rf"\1{short}", t)
    t = re.sub(r"\b(?:fg|fr|french) ?(\d+)\b", r"\1fg", re.sub(r"\bgauge (\d+)\b", r"\1g", t))  # "FG 14" and "14 french" are one size
    return re.sub(r"\bu (\d+)\b|\byou (40|100)\b", lambda m: "u" + (m.group(1) or m.group(2)), t)


def alike(words) -> set[str]:
    """The words, each also as the cards say it and without its ending: "owner" -> "director", "websites" -> "website"."""
    out = {_SAME.get(w, w) for w in words}
    out = {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in out}
    return {w if re.search(r"\d", w) else w[:5] for w in out}


def _sound(word: str) -> str:
    """The first letter and the consonants, as they are heard: "accuvane" is "accuvein"."""
    w = re.sub(r"c(?=[eiy])|z", "s", word.replace("ph", "f"))
    w = re.sub(r"[ckq]+", "k", w)
    return re.sub(r"(.)\1+", r"\1", w[:1] + re.sub(r"[aeiouyhw]", "", w[1:]))


def _key(code: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^fg/(?:u1/)?", "", code.strip().lower()))


# A word of a title that alone means other things too: "in how much water", "surgical scissors"
_NO_NAME = frozenset("infant adult patient water surgical examination finger central venous ultra rapid oral feeding aids".split())

@dataclass(frozen=True)
class Card:
    id: str
    product: str
    field: str
    value: str
    say: str
    source: str
    variant: str = ""
    names: tuple[str, ...] = ()
    only_by_name: str = ""  # set: not to be found by what it does ("something for the bed"), its prepared questions (talks.py) do that better
    also: str = ""  # the same fact in other words: for the second time it is asked
    say_hi: str = ""  # the same fact for somebody who mixes Hindi and English, in Latin letters: only when `say_hi_status` is "approved" and no number, name or unit of it differs
    say_he: str = ""  # in Hebrew, in the same way (`say_he_status`)
    say_es: str = ""  # in Spanish (`say_es_status`)

    @property
    def code(self) -> str:
        return self.value.split(" | ")[0].strip() if self.field == "codes" else ""


class Pack:
    """The approved cards of one company."""

    def __init__(self, name: str, cards: list[dict], talks: list[dict] = ()):
        from .talks import Talks
        self.name = name
        cards = [{**c, **{k: c[k] if str(c.get(f"{k}_status", "")).lower() == "approved" and same_facts(str(c.get("say", "")), c[k]) else "" for k in ("say_hi", "say_he", "say_es") if c.get(k)}} for c in cards]
        self.cards = [Card(**{k: tuple(c["names"]) if k == "names" else str(c.get(k, "") or "") for k in Card.__dataclass_fields__})
                      for c in cards if str(c.get("status", "")).lower() == "approved"]
        self.by: dict[str, dict[str, list[Card]]] = defaultdict(lambda: defaultdict(list))
        self.codes: dict[str, list[Card]] = defaultdict(list)
        self.phrases: dict[str, set[str]] = defaultdict(set)
        self.text = {c.id: set(plain(f"{c.variant} {c.value} {c.say}").split()) for c in self.cards}
        uses: dict[str, Counter] = defaultdict(Counter)
        for c in self.cards:
            self.by[c.product][c.field].append(c)
            if c.code:
                for part in re.split(r"\s+/\s+", c.code):
                    if len(_key(part)) >= 4:
                        self.codes[_key(part)].append(c)
            if c.product == "company":
                continue
            for p in {plain(n) for n in c.names}:
                if len(p) > 2 and (" " in p or p not in GENERIC):
                    uses[p][c.product] += 1
        _DONE.update({x: plain(x) for c in self.cards for x in (c.say, *c.names, c.product.replace("-", " "))})
        titles = {plain(self.title(p)): p for p in self.by if p != "company"}
        for p, on in uses.items():
            self.phrases[p] |= {titles[p]} if p in titles else self._owners(on)
        for p, product in titles.items():
            self.phrases[p] = {product}
        heads: dict[str, list[str]] = defaultdict(list)
        for p in titles.values():
            for w in set(p.removeprefix("new-").split("-")) - GENERIC:
                heads[w].append(p)
        for w, on in heads.items():  # one word of the title: "insulin"; "cannula" is the plain one of three
            short = min(len(p.split("-")) for p in on)
            if w not in self.phrases and w not in _ORDINARY and w not in _STOP and w not in _NO_NAME:  # for whom it is, is no name: "diapers for babies"
                self.phrases[w] = {p for p in on if len(p.split("-")) == short}
        for name, p in titles.items():  # its last word with one of the others: "blood tube", "safety cannula"
            *first, last = name.split()
            for w in first if (last in GENERIC or len(heads.get(last, ())) > 1) and len(first) > 1 else ():
                if w not in GENERIC and f"{w} {last}" not in self.phrases and sum(w in n.split() and n.endswith(last) for n in titles) == 1:
                    self.phrases[f"{w} {last}"] = {p}
        self.whole = {p: set(p.split()) for p in self.phrases if len(set(p.split())) > 2 and len(set(p.split()) - _STOP) > 1}  # "you do module" is no name in another order
        self.joined = {p.replace(" ", ""): p for p in self.phrases if " " in p}
        self.long = {n: [p for p in self.phrases if abs(len(p) - n) <= 2] for n in range(7, max(map(len, self.phrases), default=0) + 3)}
        self.naming = {w for p in self.phrases if len(p.split()) <= 4 for w in p.split()} - _ORDINARY
        self.stems = {i: alike(w) for i, w in self.text.items()}
        self.called = {p: {plain(self.title(p))} | {x for x in {plain(n) for cards in fields.values() for c in cards for n in c.names} if len(x.split()) <= 4} for p, fields in self.by.items() if p != "company"}
        self.said = {c.id: alike(plain(c.say).split()) for c in self.cards}  # only what the caller will hear
        self.tells = {p: set().union(*(self.said[c.id] for f in ("intended_use", "feature", "sizes") for c in fields.get(f, ()))) for p, fields in self.by.items() if p != "company"}
        self.known = set().union(*self.stems.values()) if self.stems else set()
        self.quiet = {p for p, fields in self.by.items() if all(c.only_by_name for cards in fields.values() for c in cards)}
        self.told = Counter(c.product for c in self.cards if c.field in ("intended_use", "feature") and not c.only_by_name)
        self.on_products: dict[str, Counter] = defaultdict(Counter)  # word of the cards that tell what a product is or does -> products
        for c in self.cards:
            if c.product != "company" and c.field in ("intended_use", "feature") and not c.only_by_name:
                for w in self.stems[c.id]:
                    self.on_products[w][c.product] += 1
        self.words = {p: {w for w in p.split() if w not in GENERIC and w not in _STOP} for p in self.phrases}
        self.company = {p for c in self.by["company"].get("company", []) + self.by["company"].get("contact", []) for n in c.names if len(p := plain(n)) > 2}
        whole = lambda names: re.compile(rf"\b(?:{'|'.join(map(re.escape, sorted(names, key=len, reverse=True)))})\b" if names else r"(?!)")  # noqa: E731
        self._own = whole(self.company)
        # A name of the company that no card writes is one that was misheard: "you boss" for UBOSS.
        told = " ".join(f" {plain(c.say)} " for c in self.cards)
        real, self.proper = [n for n in self.company if f" {n} " in told], plain(self.company_title())
        self._misheard = whole({n for n in self.company if self.proper and not any(f" {r} " in f" {n} " for r in real)
                                and max(difflib.SequenceMatcher(None, n.replace(" ", ""), x).ratio() for x in (self.proper.replace(" ", ""), self.proper.split()[0])) >= 0.6})
        # The made-up names of the goods, two parts with a hyphen or run together, as one word: so the speech recognition writes them, with other vowels
        self.brands = {plain(b).replace(" ", ""): plain(b) for c in self.cards for b in re.findall(r"\b(?:[A-Z][a-z]+-[A-Z][a-z]+|[A-Z][a-z]+[A-Z][a-z]+)\b", " ".join((c.say, *c.names)))}
        self.brands = {b: said for b, said in self.brands.items() if len(b) >= 6}
        self.written = self.naming.union(*self.text.values())
        # "DHP" for DEHP: a short form of the cards without its only vowel
        self.shorts = {s: a.lower() for c in self.cards for a in re.findall(r"\b[A-Z]{4,5}\b", c.say) if len(s := re.sub(r"[AEIOU]", "", a).lower()) == len(a) - 1}
        self.talks = Talks(list(talks), {p: {n for n in self.called[p] if p in self.phrases.get(n, {p})} | {f for f, on in self.phrases.items() if on == {p} and f not in _ORDINARY} for p in self.called}, self.company)  # prepared answers to whole questions
        # "medical" says nothing among medical devices; among other goods it does.
        self.common = GENERIC if any(set(p.split()) & GENERIC for p in titles) else frozenset("a na n product products new".split())

    def _owners(self, on: Counter) -> set[str]:
        """Whose name is this? Of kindred products ("iv-cannula", "safety-iv-cannula") the one that uses it most: the other is asked for by its own words."""
        kept: list[str] = []
        for product, _ in on.most_common():
            if not any(set(product.split("-")) & set(k.split("-")) - GENERIC for k in kept):
                kept.append(product)
        return set(kept)

    @classmethod
    def load(cls, name: str, folder: Path) -> "Pack":
        file = Path(folder) / name / "cards.json"
        if not file.is_file():
            raise ValueError(f"The knowledge pack '{name}' has no cards.json in the private folder (KNOWLEDGE_DIR)")
        talks = file.with_name("talks.json")
        return cls(name, json.loads(file.read_text("utf-8")), json.loads(talks.read_text("utf-8")) if talks.is_file() else [])

    def lines(self) -> set[str]:
        """Every sentence of the pack that may be spoken: only these are kept in a voice."""
        return {s for c in self.cards for s in (c.say, c.also) if s} | set(self.talks.lines())

    @staticmethod
    def title(product: str) -> str:
        return product.removeprefix("new-").replace("-", " ")

    @staticmethod
    def aloud(product: str) -> str:
        """The title as it is said and shown: "IV cannula", not "iv cannula"."""
        return re.sub(r"\b(?:iv|abg|uv)\b", lambda m: m[0].upper(), Pack.title(product)).replace("enfit", "ENFit").replace("foley", "Foley").replace("ryles", "Ryles")

    # ---- what is asked
    def heard(self, t: str) -> str:
        """The company, the made-up names of its goods and its short forms as the cards write them, also where the speech recognition wrote them in another way."""
        return " ".join(self._meant(w) for w in self._misheard.sub(self.proper, t).split())

    def _meant(self, w: str) -> str:
        if len(w) < 3 or w in self.written or w in _ORDINARY:
            return w
        if w in self.brands or w in self.shorts:
            return self.brands.get(w) or self.shorts[w]
        near = [b for b in self.brands if len(w) >= 6 and _sound(b) == _sound(w) and difflib.SequenceMatcher(None, w, b).ratio() >= 0.75]
        return self.brands[near[0]] if len(near) == 1 else w

    def nameless(self, t: str, instead: str = " ") -> str:
        """The words without the name of the company."""
        return " ".join(self._own.sub(instead, t).split())

    def products(self, text: str, sure: bool = False) -> list[str]:
        """The product that the words name. Several when a name belongs to several. The longest name wins; close spellings count a little less, and not when it has to be `sure`."""
        return self.scored(text, sure)[1]

    def scored(self, text: str, sure: bool = False) -> tuple[float, list[str]]:
        """How well the words name a product, and which: two companies are weighed with it."""
        words, best = [w if w not in _SAME or w in self.phrases else _SAME[w] for w in plain(text).split()], defaultdict(float)
        for n in range(min(8, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                gram = " ".join(words[i:i + n])
                if i and (words[i] == "you" and words[i - 1] in _BEFORE_YOU or gram in _OF_LIFE and words[i - 1] in ("my", "his", "her", "their")):
                    continue  # "do you invoice me" does not name UInvoice, "my partner" no partner programme
                for form in {gram, gram.removesuffix("s"), gram + "s"}:
                    for p in self.phrases.get(form, ()):
                        best[p] = max(best[p], (0.4 if set(form.split()) <= GENERIC else 1) * n + i / 1000)  # "iv set" says less than "uv"
                if not sure and n <= 5 and len(gram) >= 7 and gram not in self.phrases and words[i] not in _STOP and words[i + n - 1] not in _STOP:
                    for near in difflib.get_close_matches(gram, self.long.get(len(gram), ()), n=2, cutoff=0.86):
                        plainly = re.sub(r"^(?:you|u) ?", "", near)  # "invoiced" is an ordinary word, not UInvoice misheard
                        for p in self.phrases[near] if plainly == near or not gram.startswith(plainly[:4]) else ():
                            best[p] = max(best[p], len(near.split()) - 0.3 + i / 1000)
                joined = gram.replace(" ", "")
                if not sure and 2 <= n <= 5 and len(joined) >= 9 and gram not in self.phrases and words[i] not in _STOP:  # a strange name in pieces: "till ya safe"
                    alike = [j for j in self.joined if j[0] == joined[0] and abs(len(j) - len(joined)) <= 2]
                    for near in difflib.get_close_matches(joined, alike, n=2, cutoff=0.84):
                        for p in self.phrases[self.joined[near]]:
                            best[p] = max(best[p], len(self.joined[near].split()) - 0.4 + i / 1000)
        said = set(words)
        for p, own in self.whole.items():  # all words of a long name, in another order: "a feeding tube for the baby"
            if own <= said:
                for x in self.phrases[p]:
                    best[x] = max(best[x], len(own) - 0.2)
        if not sure and max(best.values(), default=0) < 1.7:  # a name in other words: two words of it that say something ("arterial blood syringe")
            for p, own in self.words.items():
                if len(own & set(words)) >= 2:
                    for x in self.phrases[p]:
                        best[x] = max(best[x], len(own & set(words)) + len(own & set(words)) / len(own) / 10 + 0.05 * len(set(x.split("-")) & set(words) & GENERIC))
        if not best:
            return 0, []
        top = max(best.values())
        first = sorted(p for p, s in best.items() if s >= top - 1e-9)
        if len(first) > 1 and len(own := [p for p in first if (kind := p.removeprefix("new-").replace("-", " ")) in " ".join(words) and len(kind.split()) > 1]) == 1:
            return top, own  # "the iv infusion set": another one lists that name too, but this one is called so
        if len(first) > 1:
            fits = sorted(((len(set(p.split("-")) & said), p) for p in first), reverse=True)
            if fits[0][0] > fits[1][0]:
                return top, [fits[0][1]]  # "the heparin flush": two are a flush, one of them says heparin
        return top, first

    def code_in(self, text: str) -> list[Card]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        for n in range(min(12, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                k = "".join(words[i:i + n])
                if len(k) >= 4 and re.search(r"\d", k) and re.search(r"[a-z]", k):
                    if hit := self.codes.get(k) or self.codes.get(re.sub(r"^fg(?:u1)?", "", k)):
                        return hit
        return []

    @staticmethod
    def field(text: str) -> str:
        t = _ANY.sub(" ", plain(text))
        return next((f for f, p in _ASKS if p.search(t)), "")

    @staticmethod
    def about_company(text: str) -> bool:
        return bool(_COMPANY.search(plain(text)))

    @staticmethod
    def asks_what(text: str) -> bool:
        return bool(_WHAT.search(plain(text)))

    # ---- the card
    def on(self, card: Card, word: str) -> bool:
        """Does the word stand on the card? A number that was said without its unit ("size fourteen") fits the size with it."""
        words = self.text[card.id]
        return word in words or (word.isdigit() and any(word + short in words for _, short in _UNITS))

    def best(self, product: str, field: str, text: str) -> list[Card]:
        """The cards of this field that fit the words, the best first. Every number that was said must stand on the card."""
        cards = self.by.get(product, {}).get(field, []) if product in self.by else []
        mine = self.branded(text)
        if mine:  # one entry for two makes with half of the name in common: what is told of the one is no answer about the other
            cards = [c for c in cards if not (on := self.branded(c.say)) or on & mine]
        asked = [w for w in plain(text).split() if w not in _STOP]
        numbers = {w for w in asked if re.search(r"\d", w)}
        if field == "shelf_life":  # "does it last 5 years": the card says how many it are
            numbers -= set(re.findall(r"\b(\d+) (?:years?|months?)\b", plain(text)))
        own = {w for n in (*(x for c in cards for x in c.names if field != "feature"), product.replace("-", " ")) for w in plain(n).split()}
        # A number inside a product's own name ("u100") still chooses the card.
        rest = [w for w in asked if w not in own or re.search(r"\d", w)]
        kinds = [w[:-1] for w in product.split("-") if w.endswith("s")]
        if len(kinds) > 1:  # one entry for two things, "caps-aprons": the size of one is not the size of the other
            named = lambda x: {w for w in kinds if {w, w + "s"} & set(plain(x).split())}  # noqa: E731
            cards = [c for c in cards if not named(text) or not named(c.say) or named(text) & named(c.say)]
        if numbers:
            cards = [c for c in cards if (any if " or " in text else all)(self.on(c, n) for n in numbers)]
        fits = lambda c: sum(1 for w in rest if self.on(c, w) or w.removesuffix("s") in self.text[c.id])  # noqa: E731
        if field == "feature":  # nothing near the question is said instead of an answer
            cards = [c for c in cards if alike(w for w in rest if w not in _FILL) & self.said[c.id]]
        if field == "packing" and re.search(r"\bhow many\b", plain(text)):
            cards = [c for c in cards if re.search(r"\d", c.say)]
            box = re.search(r"\b(box|carton|case|pack|pouch|bag)(?:es|s)?\b", plain(text))  # "in one box": the card of the box before that of the pack
            cards.sort(key=lambda c: not (box and re.search(rf"\b{box[1]}(?:es|s)?\b", c.say)))
            if box and cards and re.search(rf"\b{box[1]}(?:es|s)?\b", cards[0].say):
                return cards
        if field == "packing" and not re.search(r"\bstack", plain(text)):
            cards = [c for c in cards if "stacking" not in c.say]  # a sign on the carton
        plainly = {"intended_use": r"\b(?:is|are) (?:intended|used|an?|for)\b", "sizes": r"\bcomes? in\b|\bsizes?\b"}.get(field, "$^")
        sister = lambda c: field == "contact" and bool(re.search(r"\bits (?:\w+ ){1,2}office\b", c.say)) or field == "intended_use" and bool(re.search(r"\btypes? [A-Z]", c.say))  # noqa: E731  the office of a sister company, one kind among many
        # "for trained staff", "for use in hospitals" tells who and where, not what it is for
        aside = lambda c: field == "intended_use" and bool(_WHO_WHERE.search(c.say)) and not _ASKS_WHO_WHERE.search(plain(text))  # noqa: E731
        score = lambda c: (bool(mine and self.branded(c.say)), fits(c), not c.only_by_name, not sister(c), not aside(c), bool(re.search(plainly, c.say)), c.source.count(";"), -len(c.say))  # noqa: E731
        return sorted(cards, key=score, reverse=True)

    def branded(self, text: str) -> set[str]:
        """The made-up names of the goods that stand in the words."""
        t = f" {plain(text)} "
        return {b for b in self.brands.values() if f" {b} " in t}

    def certificate(self, product: str, text: str) -> list[Card] | None:
        """None: a mark or a country was named that no card names."""
        words = plain(text).split()
        marks = {_MARKS[w] for w in words if w in _MARKS and not (w == "us" and "US" not in text)}
        cards = self.best(product, "certificate", re.sub(r"\d+", "", text))
        if set(words) & _LANDS:
            cards = [c for c in cards if set(words) & _LANDS & self.text[c.id]]
        elif marks:
            cards = [c for c in cards if marks & self.text[c.id]]
        if named := re.findall(r"\b(?:iso|en|astm|bs|din) (\d{4,5})\b", " ".join(words)):  # the standard that was named, and no other one
            cards = [c for c in cards if all(re.search(rf"\b{n}\b", c.say) for n in named)]
        if re.search(r"\b(?:until|till|valid|expire\w*|how long)\b", " ".join(words)):
            cards.sort(key=lambda c: not re.search(r"\buntil\b|\bvalid\b", c.say))
        else:
            cards.sort(key=lambda c: bool(re.search(r"\bran until\b|\bexpired\b", c.say)))  # one that has ended comes last
        return cards or None

    def strange(self, text: str) -> set[str]:
        """Words that say something and belong neither to a product nor to a field: the talk went somewhere else."""
        t = self.nameless(plain(text))
        for _, p in _ASKS:
            t = p.sub(" ", t)
        return {w for w in t.split() if w not in _STOP and w not in GENERIC and w not in self.naming and not re.search(r"\d", w) and w not in _FILL}

    def subject(self, text: str, product: str = "") -> set[str]:
        """The words of a question that say what it is about, as the cards write them; without the names of the product."""
        t = re.sub(r"\bworks? with\b", " ", self.nameless(plain(text)))
        for f, p in _ASKS:
            t = t if f == "contact" and "web" in t and _ANY.search(t) else p.sub(" ", t)  # "build a website for us": there it is the thing itself
        own = {w for n in self.names(product) for w in n.split()} if product else set()
        own |= {w.removesuffix("s") for w in own}
        return alike(w for w in t.split() if len(w) > 2 and w not in _STOP and w not in _FILL and w not in self.common and w not in own and not w[0].isdigit())

    def names(self, product: str) -> set[str]:
        """How a product is called: its title and the names on its cards that are no longer than four words."""
        return self.called.get(product, set())

    def holds(self, product: str, words: set[str]) -> int:
        """How many of the words stand in what the cards tell about the product."""
        return len(words & self.tells.get(product, set()))

    @staticmethod
    def near(said: str, name: str) -> bool:
        return difflib.SequenceMatcher(None, said, name).ratio() >= 0.75

    def speaks_of(self, word: str) -> bool:
        return any({word, word + "s"} & self.text[c.id] for c in self.cards if c.product != "company" and c.field in ("intended_use", "feature"))

    def by_use(self, text: str, all_words: bool = False, words: set[str] | None = None) -> str:
        """The product that is asked for by what it does ("something for the bed"). A word counts the more, the fewer products have it and the more of their cards speak of it.
        At least half of the words must be its own, or `all_words` of them."""
        score, held, asked = Counter(), Counter(), words or self.subject(text)
        for w in asked:
            on = self.on_products.get(w, {})
            held.update(on.keys())
            if len(on) <= 3:
                for p, n in on.items():
                    score[p] += (0.2 + n / max(4, self.told[p])) / len(on)  # one card in all says little
        top = score.most_common(2)
        clear = top and (len(top) == 1 or top[0][1] >= 1.5 * top[1][1]) and held[top[0][0]] * (1 if all_words else 2) >= len(asked)
        return top[0][0] if clear else ""

    def telling(self, product: str, text: str) -> list[Card]:
        """The cards of a product whose sentence holds most of the words that say something: only these answer a question without a known field."""
        asked = self.subject(text, product)
        numbers = {w for w in plain(text).split() if re.search(r"\d", w)}
        fit = lambda c: len(asked & self.said[c.id])  # noqa: E731
        words = plain(text).split()  # as they were said
        pairs = lambda c: sum(f" {a} {b} " in f" {plain(c.say)} " for a, b in zip(words, words[1:]) if b not in _STOP)  # noqa: E731  "manufacturing teams" before "the team for manufacturing"
        for fields in (("company",), ("contact",)) if product == "company" else (("feature", "intended_use"), ("sizes", "sterile", "storage")):
            cards = [c for f in fields for c in self.by.get(product, {}).get(f, []) if 2 * fit(c) > len(asked) and self.answers(text, c) and all(self.on(c, n) for n in numbers)]
            if asked and cards:
                return sorted(cards, key=lambda c: (-fit(c), bool(c.only_by_name), -pairs(c), len(c.say)))
        return []

    def itself(self, product: str) -> list[Card]:
        """What says that the product is there, when no card tells what it is for."""
        cards = [c for f in ("intended_use", "feature", "sizes", "packing", "sterile") for c in self.by.get(product, {}).get(f, []) if any(n in plain(c.say) for n in self.names(product))]
        return sorted(cards, key=lambda c: (bool(c.only_by_name), c.field not in ("intended_use", "feature"), not re.search(r"\b(?:is|are) (?:an? |for )|\b(?:protects?|prevents?|helps?|allows?)\b", c.say), len(c.say)))

    @staticmethod
    def answers(text: str, card: Card) -> bool:
        """Is it the kind of answer that was asked for? A date, a number or a day of the week must stand on the card, and it may not say the opposite."""
        t, said = plain(text), plain(card.say)
        if not alike(_COLOR.findall(t)) <= alike(said.split()):
            return False  # "the one with the blue cap" is another one, or nobody knows
        if _WEEK.search(t) and not _WEEK.search(plain(card.say)):
            return False
        if (_DATE.search(t) or card.product == "company" and re.search(r"\bhow old\b|\bhow many years\b", t)) and card.field != "shelf_life" and not re.search(r"\b(?:19|20)\d\d\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", card.say, re.I):
            return False
        if _WHO_IS.search(t) and card.field not in ("codes", "certificate") and not _SOMEBODY.search(card.say):
            return False  # "who is the sales manager" wants a name
        if (re.search(r"\bhow (?:big|large|wide|thick|heavy|tall)\b", t) or card.field != "codes" and _MEASURE.search(t)) and not re.search(r"\d", card.say):
            return False  # "what pressure can it take", "the smallest one"
        if re.search(r"\b(?:waist|hip|chest|palm|finger|pore) (?:sizes?|width|diameter)\b", t) and not re.search(r"\d", card.say):
            return False  # "the waist size of large": that it has a waist band is no answer
        if re.search(r"\bhow long (?:does|do|can|will|is|are) (?:it|they|this|that|the \w+)\b.*\b(?:protects?|works?|last|stays?|effective|active|keep|left|used)\b", t) and not re.search(r"\d|\b(?:one|two|three|four|five|six|seven|eight|ten|twelve) (?:years?|months?|days?|hours?|weeks?|minutes?)\b", card.say):
            return False
        if any(w[:5] not in said for w in _PART_OF_IT.findall(t)):
            return False  # "how thick", "the waist size": the sizes as such are no answer
        for word in alike(re.findall(r"\bwithout (?:a |an |any |the )?(\w+)", t)):  # "without stopcock" is not answered by the one with it
            if word in alike(said.split()) and not re.search(r"\b(?:without|no|non|not|free)\b", said):
                return False
        return not re.search(r"\bhow many\b|\bhow much \w+ (?:is|are) (?:there )?in\b", t) or bool(_COUNT.search(card.say))

    def company_title(self) -> str:
        """How the company is called on its own cards: the longest name that at least half of the cards with a name use."""
        cards = [c for f in ("company", "contact") for c in self.by["company"][f]] if "company" in self.by else []
        names = {n for c in cards for n in c.names}
        having = [c.say for c in cards if any(n in c.say for n in names)]
        return max((n for n in names if having and 2 * sum(n in s for s in having) >= len(having)), key=len, default="")

    def names_company(self, text: str) -> bool:
        t = f" {plain(text)} "
        joined = t.replace(" ", "")  # speech recognition cuts a strange name into pieces
        return any(f" {n} " in t or (len(n) >= 6 and n.replace(" ", "") in joined) for n in self.company)
