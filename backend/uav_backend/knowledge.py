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

FIELDS = ("company", "contact", "certificate", "shelf_life", "storage", "sterile", "packing", "codes", "sizes", "intended_use", "feature")
_ASKS = [(f, re.compile(p)) for f, p in (
    ("shelf_life", r"\bshelf ?life\b|\bhow long (?:it|they|this|that) (?:will |can )?(?:remain|stay|last|be good)|\bexpir\w*|\bbest before\b|\bhow long\b.*\b(?:keep|last|lasts|good|usable|shelf)\b|\bhow old\b.*\bget\b"),
    ("storage", r"\bstor(?:e|ed|age|ing)\b|\btemperature\b|\bhumidity\b|\bfridge\b|\brefrigerat\w*|\bfreez\w*|\bfrozen\b"),
    ("sterile", r"\bsteril\w*|\bgamma\b|\bethylene\b|\beto\b"),
    ("certificate", r"\bcertif\w*|\bapprov\w*|\bregistered\b|\bfda\b|\bce\b|\biso\b|\btga\b|\bmdr\b|\bclearance\b|\blicen[cs]ed\b"),
    ("contact", r"\b(?:phone|telephone|toll free|customer care|e ?mail|mail address)\b|\b(?:web ?site|web page|whatsapp)\b|\b(?:reach|contact|call) (?:you|spm|the (?:company|team))\b|\bwhom? (?:should|do|can|must|to) (?:(?:i|we) )?(?:contact|call|ask|talk|speak|write)\b"),
    ("codes", r"(?<!source )\bcodes?\b|\b(?:reference|article|item|catalogue|catalog|order|ref) (?:number|no)\b|\bgtin\b"),
    ("packing", r"\bpack\w*|\b(?:per|a|one|each|in the|in a) (?:box|carton|case)\b|\bhow many (?:pieces|pcs|units)\b|\bcartons?\b|\bpouch\w*|\bblister\w*"),
    ("sizes", r"\bsizes?\b|\bvolumes?\b|\bgauges?\b|\bstrengths?\b|\blengths?\b|\bhow (?:big|large|long is|thick)\b|\bmodels?\b|\bwhich (?:french|needles?|ml)\b|\bhow long (?:is|are) (?:it|that|this|the)\b(?!.*\b(?:good|valid|usable)\b)|\b(?:xs|xl|xxl|small|medium)\b"),
    ("feature", r"\bmaterials?\b|\blatex\b|\bmade (?:of|from)\b|\bfeatures?\b|\bcolou?rs?\b|\bspecial\b|\badvantages?\b|\bbenefits?\b"),
    ("intended_use", r"\b(?:used?|good|meant|intended|need(?:ed)?|do you use \w+|is it|are they) for\b|\bwhat for\b|\bpurpose\b|\bindicat\w*|\bintended\b"),
)]
_COMPANY = re.compile(r"\bwho are you as\b|\bwhat (?:kind of |sort of )?(?:products?|things) (?:do|does)\b|\bwhat (?:do|does) (?:you|your company|the company|\w+ \w+|\w+) (?:make|do|produce|sell|manufacture|offer)\b|\bmanufactur\w*|\bfound(?:ed|er)\b|"
                      r"\bfactory\b|\bmade in\b|\bowners?\b|\bceo\b|\bmd\b|\bsituated\b|\bplants?\b|\bheadquarters?\b|\boffices?\b|\blocated\b|\baddress\b|\bdirector\b|\bcountries\b|\bexport\w*|\bclean ?rooms?\b|\babout (?:your|the) company\b|\bproduct range\b|\bwhich products\b")
_WHAT = re.compile(r"\bwhat(?: is| are|s)\b|\btell me (?:\w+ ){0,2}about\b|\bwhat$|\bexplain\b|\bdescribe\b|\b(?:do )?you (?:people )?(?:have|make|sell|offer|keep|are having|are making)\b|\bis there\b|\bthere (?:is|are|also)\b|\binformation (?:on|about)\b|\b(?:looking for|interested in|i need|we need)\b")
_MARKS = {"fda": "fda", "usa": "fda", "america": "fda", "us": "fda", "ce": "ce", "europe": "ce", "eu": "ce", "mdr": "mdr", "iso": "iso", "13485": "iso", "tga": "tga", "australia": "tga", "sedex": "sedex", "gmp": "gmp"}
_LANDS = set("japan china brazil canada mexico korea russia uk britain germany france israel dubai uae saudi arabia egypt nigeria kenya africa turkey vietnam indonesia thailand anvisa pmda health".split())
_STOP = set("""the a an of for to in on at is are was were be do does did can could would will i you your me my we us our it its this that these those what which how who when where why and or
 please tell about have has with from there any some know like need want give say so um uh as by one ones many much come comes made make get used use good shelf life store stored storage temperature sterile sterilized sterilised size sizes code codes packed intended purpose""".split())
# Words that carry a spoken question and say nothing about its subject.
_FILL = set("""not no na yes yaar mam madam sir ji just only really actually please okay kindly year years month months day days long time times thing things people kept keep be been being
 got getting having gives give giving come coming available also too both all right left large big whether until till anyway fine now then them they their his her again same other else more ok well leave after before
 something anything somebody make making product products put inside every sort kind types type yours mine""".split())
# How visitors say what the cards say in another word. Used to find a card, never to say something.
_SAME = {w: to for to, said in {"director": "owner owners boss md ceo", "located": "situated", "stick": "prick pricks", "diaper": "diper", "diapers": "dipers", "infant": "baby babies newborn", "task": "tasks", "form": "forms"}.items() for w in said.split()}
_COUNT = re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|hundred|single|both)\b", re.I)
_ANY = re.compile(r"\b(?:like|one|new|best|good|nice|cheap|my|our|shopping) (?:\w+ )?(?:phone|web ?site|web page|whatsapp)\b(?! number)")  # "the best phone to buy", "one shopping website": not how to reach us
_WEEK = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bweek\w*\b|\b(?:opening|office|working) (?:hours?|times?)\b|\b24\b")
_DATE = re.compile(r"\b(?:which|what) (?:date|day|month|year)\b|^(?:and |so |but )?when (?:is|was|were|did|does|will)\b|\bsince (?:when|how)\b")
_NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: n for n, w in zip(range(20, 100, 10), "twenty thirty forty fifty sixty seventy eighty ninety".split())}
_UNITS = [(r"(?:ml|mls|mil|mils|milli ?lit(?:re|er)s?|cc)", "ml"), (r"(?:mm|milli ?met(?:re|er)s?)", "mm"), (r"(?:cm|centi ?met(?:re|er)s?)", "cm"), (r"(?:g|gauge)", "g"), (r"(?:fg|fr|french)", "fg")]
_ORDINARY = set("safe safety flow soft easy quick light clear smart plus care pure fine long short".split())  # part of a name, but alone just a word: "is it safe to say"
GENERIC = set("syringe syringes catheter tube set needle cap kit prefilled pre filled device product products sterile iv medical new free line n a na".split())


def plain(text: str) -> str:
    """Lower case, words with one space: "I. V. canula, 10 ml" -> "iv canula 10ml"."""
    t = text.lower().replace("colour", "color").replace("’", "'").replace("'s ", " ").replace("'", "")
    t = re.sub(r"[^a-z0-9.+%]+", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    t = re.sub(r"\bi v\b", "iv", re.sub(r"\ba b g\b", "abg", re.sub(r"\bs p m\b", "spm", " ".join(t.split()))))
    t = re.sub(r"\b(?:[b-hj-z] )(?:[a-z] )*[a-z]\b|\bi (?:[b-hj-z] )+[b-hj-z]\b", lambda m: m.group().replace(" ", ""), t)  # letters said one by one: "c e", "k p i"
    words = []
    for w in t.split():
        if w in _TENS:
            words.append(str(_TENS[w]))
        elif w in _NUMBERS and w not in ("one", "zero"):
            if words and words[-1] in {str(n) for n in _TENS.values()} and int(_NUMBERS[w]) < 10:
                words[-1] = str(int(words[-1]) + int(_NUMBERS[w]))
            else:
                words.append(_NUMBERS[w])
        elif w == "hundred" and words and words[-1].isdigit():
            words[-1] += "00"
        elif w == "hundred":
            words.append("100")
        else:
            words.append(w)
    t = " ".join(words)
    for unit, short in _UNITS:
        t = re.sub(rf"\b(\d+(?:\.\d+)?) ?{unit}\b", rf"\1{short}", t)
    t = re.sub(r"\b(?:fg|fr|french) ?(\d+)\b", r"\1fg", re.sub(r"\bgauge (\d+)\b", r"\1g", t))  # "FG 14" and "14 french" are one size
    return re.sub(r"\bu (\d+)\b|\byou (40|100)\b", lambda m: "u" + (m.group(1) or m.group(2)), t)


def alike(words) -> set[str]:
    """The words, each also as the cards say it and without its ending: "owner" -> "director", "websites" -> "website"."""
    out = {_SAME.get(w, w) for w in words}
    out = {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in out}
    return {w if re.search(r"\d", w) else w[:5] for w in out}


def _key(code: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^fg/(?:u1/)?", "", code.strip().lower()))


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

    @property
    def code(self) -> str:
        return self.value.split(" | ")[0].strip() if self.field == "codes" else ""


class Pack:
    """The approved cards of one company."""

    def __init__(self, name: str, cards: list[dict]):
        self.name = name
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
                if len(p) > 2 and not set(p.split()) <= GENERIC:
                    uses[p][c.product] += 1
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
            if len(w) > 3 and w not in self.phrases and w not in _ORDINARY:
                self.phrases[w] = {p for p in on if len(p.split("-")) == short}
        self.joined = {p.replace(" ", ""): p for p in self.phrases if " " in p}
        self.stems = {i: alike(w) for i, w in self.text.items()}
        self.told = Counter(c.product for c in self.cards if c.field in ("intended_use", "feature"))
        self.on_products: dict[str, Counter] = defaultdict(Counter)  # word of the cards that tell what a product is or does -> products
        for c in self.cards:
            if c.product != "company" and c.field in ("intended_use", "feature"):
                for w in self.stems[c.id]:
                    self.on_products[w][c.product] += 1
        self.words = {p: {w for w in p.split() if w not in GENERIC and w not in _STOP} for p in self.phrases}
        self.company = {p for c in self.by["company"].get("company", []) + self.by["company"].get("contact", []) for n in c.names if len(p := plain(n)) > 2}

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
        return cls(name, json.loads(file.read_text("utf-8")))

    @staticmethod
    def title(product: str) -> str:
        return product.removeprefix("new-").replace("-", " ")

    # ---- what is asked
    def products(self, text: str, sure: bool = False) -> list[str]:
        """The product that the words name. Several when a name belongs to several. The longest name wins; close spellings count a little less, and not when it has to be `sure`."""
        words, best = [w if w not in _SAME or w in self.phrases else _SAME[w] for w in plain(text).split()], defaultdict(float)
        for n in range(min(8, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                gram = " ".join(words[i:i + n])
                for form in {gram, gram.removesuffix("s"), gram + "s"}:
                    for p in self.phrases.get(form, ()):
                        best[p] = max(best[p], n + i / 1000)
                if not sure and n <= 5 and len(gram) >= 7 and gram not in self.phrases and words[i] not in _STOP and words[i + n - 1] not in _STOP:
                    for near in difflib.get_close_matches(gram, self._like(len(gram)), n=2, cutoff=0.86):
                        for p in self.phrases[near]:
                            best[p] = max(best[p], len(near.split()) - 0.3 + i / 1000)
                joined = gram.replace(" ", "")
                if not sure and 2 <= n <= 5 and len(joined) >= 9 and gram not in self.phrases and words[i] not in _STOP:  # a strange name in pieces: "till ya safe"
                    alike = [j for j in self.joined if j[0] == joined[0] and abs(len(j) - len(joined)) <= 2]
                    for near in difflib.get_close_matches(joined, alike, n=2, cutoff=0.84):
                        for p in self.phrases[self.joined[near]]:
                            best[p] = max(best[p], len(self.joined[near].split()) - 0.4 + i / 1000)
        if not sure and max(best.values(), default=0) < 1.7:  # a name in other words: two words of it that say something ("arterial blood syringe")
            for p, own in self.words.items():
                if len(own & set(words)) >= 2:
                    for x in self.phrases[p]:
                        best[x] = max(best[x], len(own & set(words)) + len(own & set(words)) / len(own) / 10 + 0.05 * len(set(x.split("-")) & set(words) & GENERIC))
        if not best:
            return []
        top = max(best.values())
        return sorted(p for p, s in best.items() if s >= top - 1e-9)

    def _like(self, n: int) -> list[str]:
        return [p for p in self.phrases if abs(len(p) - n) <= 2]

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
        asked = [w for w in plain(text).split() if w not in _STOP]
        numbers = {w for w in asked if re.search(r"\d", w)}
        own = {w for n in (*(x for c in cards for x in c.names), product.replace("-", " ")) for w in plain(n).split()}
        # A number inside a product's own name ("u100") still chooses the card.
        rest = [w for w in asked if w not in own or re.search(r"\d", w)]
        if numbers:
            cards = [c for c in cards if (any if " or " in text else all)(self.on(c, n) for n in numbers)]
        fits = lambda c: sum(1 for w in rest if self.on(c, w) or w.removesuffix("s") in self.text[c.id])  # noqa: E731
        if field == "feature":  # nothing near the question is said instead of an answer
            cards = [c for c in cards if fits(c)]
        if field == "packing" and re.search(r"\bhow many\b", plain(text)):
            cards = [c for c in cards if re.search(r"\d", c.say)]
        plainly = {"intended_use": r"\b(?:is|are) (?:intended|used|an?|for)\b", "sizes": r"\bcomes? in\b|\bsizes?\b"}.get(field, "$^")
        score = lambda c: (fits(c), bool(re.search(plainly, c.say)), c.source.count(";"), -len(c.say))  # noqa: E731
        return sorted(cards, key=score, reverse=True)

    def certificate(self, product: str, text: str) -> list[Card] | None:
        """None: a mark or a country was named that no card names."""
        words = plain(text).split()
        marks = {_MARKS[w] for w in words if w in _MARKS and not (w == "us" and "US" not in text)}
        cards = self.best(product, "certificate", re.sub(r"\d+", "", text))
        if set(words) & _LANDS:
            cards = [c for c in cards if set(words) & _LANDS & self.text[c.id]]
        elif marks:
            cards = [c for c in cards if marks & self.text[c.id]]
        if re.search(r"\b(?:until|till|valid|expire\w*|how long)\b", " ".join(words)):
            cards.sort(key=lambda c: not re.search(r"\buntil\b|\bvalid\b", c.say))
        return cards or None

    def strange(self, text: str) -> set[str]:
        """Words that say something and belong neither to a product nor to a field: the talk went somewhere else."""
        known = {w for p in self.phrases for w in p.split()} - _ORDINARY
        t = plain(text)
        for _, p in _ASKS:
            t = p.sub(" ", t)
        return {w for w in t.split() if w not in _STOP and w not in GENERIC and w not in known and not re.search(r"\d", w) and w not in _FILL}

    def subject(self, text: str, product: str = "") -> set[str]:
        """The words of a question that say what it is about, as the cards write them; without the names of the product."""
        t = plain(text)
        for _, p in _ASKS:
            t = p.sub(" ", t)
        own = {w for c in next(iter(self.by[product].values()), []) for n in c.names for w in plain(n).split()} if product else set()
        return alike(w for w in t.split() if len(w) > 2 and w not in _STOP and w not in _FILL and w not in GENERIC and w not in own and not w[0].isdigit())

    def by_use(self, text: str, all_words: bool = False) -> str:
        """The product that is asked for by what it does ("something for the bed"). A word counts the more, the fewer products have it and the more of their cards speak of it.
        At least half of the words must be its own, or `all_words` of them."""
        score, held, asked = Counter(), Counter(), self.subject(text)
        for w in asked:
            on = self.on_products.get(w, {})
            held.update(on.keys())
            if len(on) <= 3:
                for p, n in on.items():
                    score[p] += (0.2 + n / self.told[p]) / len(on)
        top = score.most_common(2)
        clear = top and (len(top) == 1 or top[0][1] >= 1.5 * top[1][1]) and held[top[0][0]] * (1 if all_words else 2) >= len(asked)
        return top[0][0] if clear else ""

    def telling(self, product: str, text: str) -> list[Card]:
        """The cards of a product that hold most of the words that say something: only these answer a question without a known field."""
        asked = self.subject(text, product)
        fit = lambda c: len(asked & self.stems[c.id])  # noqa: E731
        cards = [c for f in ("feature", "intended_use") for c in self.by.get(product, {}).get(f, []) if 2 * fit(c) > len(asked)]
        return sorted(cards, key=lambda c: (-fit(c), len(c.say)))

    @staticmethod
    def answers(text: str, card: Card) -> bool:
        """Is it the kind of answer that was asked for? A date, a number or a day of the week must stand on the card."""
        t = plain(text)
        if _WEEK.search(t) and not _WEEK.search(plain(card.say)):
            return False
        if _DATE.search(t) and not re.search(r"\b(?:19|20)\d\d\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", card.say, re.I):
            return False
        return not re.search(r"\bhow many\b", t) or bool(_COUNT.search(card.say))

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
