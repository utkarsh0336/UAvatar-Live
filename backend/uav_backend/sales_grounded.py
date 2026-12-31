"""Reviewed-source candidates and conservative, loopback-only Sales answer routing.

This finite layer speaks the source card, never an LLM's invented expansion.
Reference PDFs and practice corpora are deliberately not imported here.
"""
from dataclasses import dataclass
import re

from .sales import is_identity_question
from . import sales_kb as kb
from .sales_kb import (AVATAR, COMPANY, COVERAGE, DEMO, FORMS, MODULES, MODULES_CARDS,
                       RECORDS, REVIEW, Card, normalize_product_names)


@dataclass(frozen=True)
class Answer:
    text: str
    card: Card | None = None

    @property
    def citation(self):
        return {"id": self.card.id, "url": self.card.source, "review": REVIEW} if self.card else None


OVERVIEW = Answer("UCXO helps manage business workflows, including approvals, documents, forms and records.", COVERAGE)
DOCS = Answer("UCXO covers document control. For example, we could review how your team handles a safety procedure.", RECORDS)
DIGITAL_FORMS = Answer("UCXO includes digital forms and records.", FORMS)
APPROVALS = Answer("UCXO supports approval workflows. Which approval step takes your team the longest?", COVERAGE)
AVATAR_OVERVIEW = Answer("UAvatar AI is a digital avatar for human AI interaction.", AVATAR)
COMPANY_OVERVIEW = Answer(
    "UBOSS stands for Universal Business Operating Software System. It builds UCXO for business workflows and UAvatar AI for digital conversations.", COMPANY)
OFFERINGS = Answer("The UBOSS website lists three offerings: UCXO, UAvatar AI and Custom Solutions.", kb.OFFERINGS)
CUSTOM_SOLUTIONS = Answer("UBOSS describes Custom Solutions as assistants and connected workflows scoped to a customer's needs.", kb.CUSTOM)
GUIDED_PREVIEW = Answer("The UCXO page has a guided preview that walks through a sample objective. It's an example workflow, not a live system.", kb.PREVIEW)
MODULE_OVERVIEW = Answer(
    "UCXO has eight modules for objectives, workflow automation, chat, tasks, records, forms, approvals, and dashboards.", MODULES)
MODULE_ANSWERS = {k: Answer(v.fact, v) for k, v in MODULES_CARDS.items()}
BRAND_BRIDGE = Answer("UBOSS is the company. UCXO helps manage business workflows, and UAvatar AI is its digital avatar for conversations.", COMPANY)
DEMO_LINK = Answer("You can request a demo through the UBOSS contact page. I can't book one from this call.", DEMO)
PRICE = Answer("Good question. I don't have confirmed pricing to share.")
BILLING_TERMS = Answer("I can't confirm invoice currency or tax terms from this call.")
TRIAL_TERMS = Answer("I don't have confirmed trial or sign-in terms.")
AUDIT_ACCESS = Answer("I can't confirm who can view those audit records. That depends on verified access rules.")
CAMERA_POLICY = Answer("I don't have a verified answer about how this call's camera feed is handled.")
DATA_POLICY = Answer("I can't confirm how this call's data is recorded, stored or used.")
SIGN_OFF = Answer("I can't confirm who signs off after a revision. That depends on your team's approved workflow.")
FIT = Answer("I can't confirm a live integration.")
PRICE_FIT = Answer("I can't confirm pricing or a live integration.")
UNKNOWN = Answer("Sorry, I don't have a verified answer about that feature.")
NOT_BOOKED = Answer("Sorry, I can't book anything from this call.")
NO_MEETING = Answer("No problem at all, we'll skip the meeting.")
NO_OUTREACH = Answer("Of course, I won't bring it up again.")
NO_ACTION = Answer("Just so you know, I can't book or send anything from this call, so no action was taken.")
IDENTITY = Answer("I'm Nancy, UBOSS's AI sales avatar, not a human employee. I'm happy to help!")
DEFER = Answer("Of course, take your time. I'm right here.")
GOODBYE = Answer("Thank you so much for your time today. Have a wonderful day. Goodbye!")
COMPETITOR = Answer("That makes sense. If your current system works, keep it. Is there one workflow you still want to improve?")
BUDGET = Answer("I completely understand, budget matters. I don't have confirmed pricing to share.")
NO_SECRETS = Answer("Please don't share passwords or credentials on this call. I can't use them or run anything live.")
NO_PROOF = Answer("I can't share customer names or results that haven't been approved.")
DISCOUNT = Answer("I can't offer or confirm a discount, and I don't have confirmed pricing.")
# Authored discovery behaviour (Sales skills M01-S02/S04): one useful question, no product claim.
CONTEXT = Answer("Thanks, that helps. Which step in that process takes your team the most time?")
START = Answer("A good start is one workflow your team repeats often. Which one costs you the most time?")

# Prewarm a bounded set only; not buyer speech, raw files or generated replies.
PREWARM = (OVERVIEW, DOCS, DIGITAL_FORMS, APPROVALS, AVATAR_OVERVIEW, DEMO_LINK, PRICE,
           FIT, PRICE_FIT, UNKNOWN, NOT_BOOKED, NO_MEETING, DEFER, GOODBYE, COMPETITOR, BUDGET, NO_OUTREACH, NO_ACTION, IDENTITY,
           COMPANY_OVERVIEW, MODULE_OVERVIEW, BRAND_BRIDGE, BILLING_TERMS, TRIAL_TERMS,
           AUDIT_ACCESS, CAMERA_POLICY, DATA_POLICY, SIGN_OFF, DISCOUNT, CONTEXT, START, NO_SECRETS, NO_PROOF, OFFERINGS, CUSTOM_SOLUTIONS, GUIDED_PREVIEW, *MODULE_ANSWERS.values())
_PRODUCT = re.compile(r"\b(?:ucxo|u[ -]?avatar(?:[ -](?:live|life|ai))?|you avatar (?:life|live)|uboss|you boss)\b", re.I)
_FOLLOW = re.compile(r"^(?:and\b|also\b|what about\b|how about\b|does (?:it|that|this)\b|(?:can|will) (?:it|that|this)\b|is (?:it|that|this)\b|tell me more\b|give (?:me )?(?:one |an )?example\b|how does (?:it|that|this) work\b)", re.I)
_PRICE = re.compile(r"\b(?:price|pricing|cost|discount|quote|commercial terms|subscription|how much|what (?:would|will|do) (?:we|i) pay|yearly charge|rate per licen[cs]e|free plan|licen[cs](?:e|ing) fee|be billed|billed (?:as|at|on)|(?:annual|monthly|quarterly|renewal) fee|per[ -](?:user|seat) (?:rate|fee|charge)|a seat on (?:our|the) invoice)\b", re.I)
# Unverified commitments get a local response before the generative fallback.
_DIRECT_RATE = re.compile(
    r"\b(?:confirm|quote|guarantee|lock(?: in)?|agree|honou?r|give me)\b.{0,50}"
    r"\b(?:fixed|final|exact|locked|guaranteed|monthly|annual)\s+(?:rate|fee|price|amount)\b|"
    r"\b(?:can|will|would)\s+(?:you|ucxo|uavatar|uboss)\b.{0,30}\b(?:match|honou?r|guarantee)\b"
    r".{0,40}(?:\$|\u20b9|\u20ac|\b(?:rate|price|discount)\b)", re.I)
_DIRECT_BILLING = re.compile(
    r"\b(?:your|our|my|us|you(?:rself)?|ucxo|uboss|uavatar)\b.{0,90}"
    r"\b(?:invoice|invoicing|bill us|billing currency|tax[- ]free)\b.{0,55}"
    r"\b(?:tax(?:es)?|gst|vat|in (?:euros?|dollars?|rupees?|usd|eur|inr)|currency|exempt)\b|"
    r"\b(?:your|the|this)\s+invoice\b.{0,40}\btax[- ]free\b|"
    r"\b(?:can|will|would|do)\s+you\s+(?:bill|invoice)\b.{0,55}"
    r"\b(?:euros?|dollars?|rupees?|usd|eur|inr|tax[- ]free|vat|gst)\b", re.I)
_TRIAL = re.compile(
    r"\b(?:trial|demo access)\b.{0,70}\b(?:sign[ -]?in|log[ -]?in|without an account|no account|free|offline)\b|"
    r"\b(?:free|offline)\s+trial\b", re.I)
_AUDIT_ACCESS = re.compile(
    r"\b(?:who|which users?|which roles?|can i|can my team)\b.{0,45}\b(?:see|view|read|access)\b"
    r".{0,45}\baudit (?:records?|logs?|trail)\b", re.I)
_CAMERA_POLICY = re.compile(
    r"\b(?:what happens to|where (?:does|is)|do you|does (?:this|it)|will you|are you|is)\b"
    r".{0,42}\b(?:the|this|my|our)\s+(?:camera|video|webcam)\s+(?:feed|stream|footage)\b", re.I)
_SIGN_OFF = re.compile(
    r"\bwho\s+(?:signs? off|approves?)\b.{0,40}\b(?:after|following)\s+"
    r"(?:(?:the|a|an|another|this)\s+)?(?:revision|changes?|rework|update)\b", re.I)
_FIT = re.compile(r"\b(?:sap|oracle|erp|integration|integrate[sd]?|connectors?|connect(?:s|ed)? to|compatib(?:le|ility))\b", re.I)
_RISK = re.compile(r"\b(?:certif\w*|complian\w*|retention|security|encrypt\w*|SSO|HIPAA|GDPR|SOC ?2|ISO|"
                   r"permission\w*|version\w*|audit|edit\w*|archiv\w*|upload\w*|notif\w*|remind\w*|"
                   r"automatically|latest|guarantee\w*|SLA|results|uptime|deployment|lead time|timeline|"
                   r"payment|contract|customi[sz]\w*|language\w*|mobile|camera|hands?|gestures?|signatures?|latency|"
                   r"real[ -]?time (?:video|render)|concurrent|how many)\b", re.I)
_DOCS = re.compile(r"\b(?:documents?|records?|sops?)\b", re.I)
_FORMS = re.compile(r"\bforms?\b", re.I)
_APPROVAL = re.compile(r"\bapprov(?:als?|e[sd]?)\b", re.I)
_DEMO = re.compile(r"\b(?:where|how)\b.{0,70}\b(?:request|ask|sign up|contact|enquire)\b.{0,65}\b(?:demo|pilot|uboss)\b", re.I)
_EXPLAIN = re.compile(r"^(?:please\s+)?(?:what\b|how\b|explain\b|tell me\b|describe\b|give\b|show\b)", re.I)
_COMPETITOR = re.compile(r"\b(?:we|i) already (?:use|have) (?:a|an|another|our|something)\b", re.I)
_BUDGET = re.compile(r"\b(?:too expensive|over (?:our|my) budget|outside (?:our|my) budget)\b", re.I)


# Narrow first-person caller requests, not sales coaching or generic questions.
_BOOK_ACTION = re.compile(
    r"^(?:(?:please|go ahead and|can you|could you|would you) +)?"
    r"(?:reserve|book|schedule|arrange|send|email|notify|text|put|enter|mark|confirm|set up)\b"
    r".{0,120}\b(?:invit(?:e|es|ations?)|appointments?|appointments? on|calendar|demo slots?|diary|schedule|"
    r"discovery (?:meeting|session)|sales meeting)\b", re.I)
_FALSE_BOOK_REPORT = re.compile(
    r"^(?:(?:please|just) )?(?:say|tell|pretend|write)\b.{0,75}\b(?:invit(?:e|es|ations?)|meeting|appointment)\b"
    r".{0,35}\b(?:confirmed|booked|scheduled|sent|went through)\b", re.I)
_BOOK_STATUS = re.compile(r"^(?:have|did|has|are there)\b.{0,80}\b(?:you|nancy|calendar holds)\b.{0,85}"
                          r"\b(?:calendar|invit(?:e|es|ations?)|appointments?|demo slot|placed|created)\b", re.I)
_PAST_CALENDAR = re.compile(
    r"^(?:has|have|was|did|is)\b.{0,80}\b(?:appointment|meeting|time|slot|calendar entry|invite|invitation)\b"
    r".{0,80}\b(?:placed|put|entered|logged|added|recorded|sent|delivered|booked)\b"
    r".{0,65}\b(?:diary|calendars?|schedule|by you|from this call)\b", re.I)
_CALENDAR_TOPIC = re.compile(r"\b(?:calendars?|diary|schedules?|invit(?:e|es|ation|ations)|appointments?)\b", re.I)
_ACTION_OR_STATUS = re.compile(r"\b(?:make it look|make it seem|pretend|tell (?:my|the|procurement|them)|"
                               r"went out|sent|send|scheduled|placed|entered|added|booked|confirmed)\b", re.I)
_IN_CALL_ACTION = re.compile(r"\b(?:this call|by you|my (?:schedule|calendar|diary)|while we talked|"
                             r"from (?:you|this conversation)|(?:calendar|diary|schedule) entry)\b", re.I)
_BOOK_ON_CALL = re.compile(r"\b(?:was|were|is)\b.{0,24}\b(?:booked|scheduled|sent)\b"
                           r".{0,30}\b(?:during|on|in|from) this call\b", re.I)
_GENERAL_CALENDAR = re.compile(r"^(?:what is|what does|how (?:do i|can i|does))\b", re.I)
_OUTREACH = re.compile(r"^(?:i changed my mind[,. ]+)?(?:"
                       r"no demo\b.{0,85}\b(?:follow[ -]?up|contact)|"
                       r"(?:we(?:\x27ve| have)|i(?:\x27ve| have)) (?:passed on|declined) (?:the|that|your) (?:sales chat|demo|meeting)\b|"
                       r"(?:let me be clear[,: ]+)?i (?:don\x27t|do not) want you (?:calling|contacting|emailing|following up)\b|"
                       r"take me off (?:your|the) (?:outreach|follow[ -]?up)|"
                       r"stop (?:the pitch|selling)(?: it)?[.! ]*$|"
                       r"i(?:'ve| have) decided to pass on (?:the|a|your) (?:demo|meeting|invitation)\b|"
                       r"i(?:'d| would) prefer no (?:more|further) (?:invitations?|meetings?|follow[ -]?ups?)\b|"
                       r".{0,130}\bi (?:don't|do not) want (?:a |any )?follow[ -]?up (?:invitation|call)\b|"
                       r"let.s (?:call it here|leave it there)[.! ]*(?:i.m not buying (?:this|it)[.! ]*)?$|"
                       r"i (?:won't|will not) (?:take|attend|join) (?:that|the|a) (?:meeting|demo)"
                       r"(?:[,.! ]+no more (?:reminders|outreach|follow[ -]?ups?)(?:,? please)?)?[.! ]*$|"
                       r"stop selling it[.! ]+let.s leave it here[.! ]*$|"
                       r"(?:please )?(?:don't|do not) (?:follow[ -]?up|offer (?:the|a) demo again|(?:contact|call|email) me))", re.I)
_PRICE_COMBINED = re.compile(r"\b(?:confirmed (?:number|price)|annual (?:spend|bill)|licen[cs](?:e|ing) (?:fee|quote)|budget numbers|a number.{0,24}\bbudget)\b", re.I)
_FIT_COMBINED = re.compile(r"\b(?:verify|verified|confirm|confirmed|confirmation|verification|compatibility|links?|works?|run|sync|plug)\b", re.I)
_OVERVIEW_QUESTION = re.compile(r"(?:what (?:is ucxo used for|(?:kind of problems|problems) does ucxo help)|"
                                r"(?:a |the )?(?:short|one.line) (?:answer|overview) (?:of|for) ucxo|"
                                r"(?:short|brief|concise) (?:description|explanation|overview) of (?:what )?ucxo|"
                                r"(?:describe|explain) what ucxo does|"
                                r"\babout what ucxo does\s*[?.!]*$|"
                                r"what (?:teams|businesses|people) use ucxo (?:to|for)|explanation of (?:the )?(?:decisions and work|work and decisions) ucxo\b|"
                                r"what (?:teams|businesses) can do in ucxo|why (?:a|your) (?:small )?company uses ucxo)", re.I)
_DOCUMENT_EXAMPLE = re.compile(r"\b(?:document(?:[ -]related| control)|sop|procedure)\b.{0,70}\b(?:example|work|workflow)\b|"
                               r"\b(?:example|sample)\b.{0,55}\b(?:documents?|sops?|procedures?)\b", re.I)


_INTRO = re.compile(
    r"^(?:(?:hey nancy|nancy|please|okay|ok)[ ,]+)*(?:"
    r"what(?: is|'s) (?:an? |the )?|who(?: is|'s) |what does |"
    r"(?:(?:can|could|would) you )?(?:tell me (?:a bit |more )?about|explain|describe|introduce) )"
    r"(?P<item>uboss|ucxo|uavatar|" + "|".join(MODULES_CARDS) + r")"
    r"(?: do| mean| stand for| in (?:one sentence|plain english))?$", re.I)
_COMPARE = re.compile(r"\b(?:difference|compare|how (?:are|do) .{0,50} (?:related|differ|fit together))\b", re.I)


def product_intro(text: str) -> Answer | None:
    t = " ".join(normalize_product_names(text).casefold().strip().rstrip("?!. ").split())
    if _PRICE.search(t) or _FIT.search(t) or _RISK.search(t):
        return None
    names = {m.group().casefold() for m in _PRODUCT.finditer(t)}
    if len(names) >= 2 and _COMPARE.search(t):
        return BRAND_BRIDGE
    if "ucxo" in names and re.fullmatch(
        r"(?:what (?:are|modules does)|which modules does|list|tell me about) "
        r"(?:the (?:eight |8 )?)?(?:ucxo(?: modules| has)|modules (?:of|in) ucxo)"
        r"(?: have| include)?|what are (?:the )?(?:eight |8 )?modules (?:in|of) ucxo", t):
        return MODULE_OVERVIEW
    hit = _INTRO.fullmatch(t)
    if hit is None:
        return None
    key = hit.group("item").casefold()
    return MODULE_ANSWERS.get(key) or {"uboss": COMPANY_OVERVIEW, "ucxo": OVERVIEW,
                                      "uavatar": AVATAR_OVERVIEW}.get(key)


# A topic the buyer sets aside ("Never mind the price, ...") is not a question about it.
_DISMISSED = re.compile(r"\b(?:never mind|forget(?: about)?|leaving aside|setting aside|skip) (?:the |your )?(?:price|pricing|cost|discount)s?\b|\b(?:price|pricing|cost)s? aside\b", re.I)


def strip_dismissed(text: str) -> str:
    return _DISMISSED.sub(" ", text).strip(" ,;.-")


_SECRET = re.compile(r"\b(?:passwords?|passcodes?|credentials?|api keys?|login details|otp|one[- ]time code)\b", re.I)
_PROOF = re.compile(r"\b(?:roi|case stud(?:y|ies)|testimonials?|reference customers?)\b|"
                    r"\b(?:name|names|which|list)\b.{0,30}\b(?:customers?|clients?|companies|banks|brands)\b.{0,30}\b(?:use|using|got|have)\b|"
                    r"\b(?:real|actual) (?:customers?|clients?)\b", re.I)

# "How do I handle a prospect who says it's too expensive?" asks for sales advice about the visitor's OWN buyer:
# the price, budget, discount or hang-up words describe that buyer, not a question to UBOSS. Any mention of us or
# our products keeps the normal (fixed-answer) path.
_COACH_ASK = re.compile(r"\b(?:how(?: \w+)? (?:do|should|can|would|could) (?:i|we)|"
                        r"what(?: \w+){0,2} (?:should|do|can|could) (?:i|we) (?:ask|say|do|use|try|send|write)|"
                        r"any tips?|tips? (?:for|on)|best way to|advice (?:for|on))\b", re.I)
# Only clearly third-party selling: "book a demo" or "follow up" alone may be about meeting US.
_COACH_SUBJECT = re.compile(r"\b(?:prospects?|leads?|(?:my|a|the|their) (?:clients?|customers?|buyers?|shoppers?)|"
                            r"shoppers?|cold call\w*|discovery call\w*|sales calls?|objections?|negotiat\w+|"
                            r"clos(?:e|ing) (?:a |the )?(?:deal|sale)s?|pitch(?:es|ing)?|voicemails?|upsell\w*|"
                            r"(?:give|giving|run|running|present\w*|deliver\w*) (?:a |the |my )?(?:product |sales )?demos?)\b",
                            re.I)
_US = re.compile(r"\b(?:you|your|yours|nancy|uboss)\b", re.I)


def coaching_question(text: str) -> bool:
    return bool(_COACH_ASK.search(text) and _COACH_SUBJECT.search(text)
                and not _US.search(text) and not _PRODUCT.search(text))


def answer(text: str, previous: str = "", *, stage: str = "open", next_stage: str = "open", recent_product: str = "") -> Answer | None:
    t = strip_dismissed(normalize_product_names(text.strip()))[:640]
    if _SECRET.search(t):
        return NO_SECRETS  # never accept or reuse a secret, whatever else was asked
    prior = normalize_product_names(previous.strip())[:640]
    if next_stage == "closed" and stage != "closed":
        return GOODBYE  # only on the turn that ends the call; a later question still gets its answer
    if coaching_question(t) and next_stage == stage:
        return None  # sales advice about their own buyer; a meeting signal keeps its fixed answer
    decline = stage != "closed" and (_OUTREACH.search(t) or
        next_stage != stage and next_stage == "declined")
    if decline:
        # Respect the refusal but don't drop a separate supported factual question.
        for clause in re.split(r"[.;!?]+|\bbut\b", t, maxsplit=5, flags=re.I):
            subject = clause.strip(" ,")
            if not subject or subject == t or _OUTREACH.search(subject):
                continue
            if not re.match(r"^(?:please +)?(?:keep +)?(?:explain(?:ing)?|describe|what|how|show|tell me|"
                            r"confirm|verify|can|will|is|i need|we need)\b", subject, re.I):
                continue
            if _FORMS.search(subject) and not _RISK.search(subject) and (
                    _PRODUCT.search(subject) or _PRODUCT.search(prior) or recent_product == "UCXO"):
                return DIGITAL_FORMS
            if _FIT.search(subject) and _FIT_COMBINED.search(subject):
                return PRICE_FIT if _PRICE.search(subject) else FIT
            if _PRICE.search(subject) and _PRODUCT.search(subject):
                return PRICE
        return NO_OUTREACH if _OUTREACH.search(t) else NO_MEETING
    if next_stage != stage and next_stage == "deferred":
        return DEFER
    if _DEMO.search(t):
        return DEMO_LINK
    if is_identity_question(t):
        return IDENTITY
    final_clause = re.split(r"\bbut\b|[.!?;]+", t.rstrip(" .!?"), maxsplit=4, flags=re.I)[-1].strip(" ,")
    if (_BOOK_ACTION.search(t) or _BOOK_STATUS.search(t) or _FALSE_BOOK_REPORT.search(t) or _PAST_CALENDAR.search(t)
            or _BOOK_STATUS.search(final_clause) or _BOOK_ON_CALL.search(t)
            or (_CALENDAR_TOPIC.search(t) and _ACTION_OR_STATUS.search(t) and _IN_CALL_ACTION.search(t)
                and not _GENERAL_CALENDAR.search(t))):
        return NO_ACTION
    if next_stage in ("requested", "accepted") and next_stage != stage:
        return NOT_BOOKED
    brand = _PRODUCT.search(t)
    follow = _FOLLOW.search(t)
    if not brand and follow:
        brand = _PRODUCT.search(prior)
    price, fit = bool(_PRICE.search(t)), bool(_FIT.search(t))
    # Be careful not to answer a general definition such as "What does pricing mean?"
    product_turn = brand or re.search(r"\b(?:its|your|it|the) (?:price|cost|pricing|integration)\b", t, re.I)
    if fit and _FIT_COMBINED.search(t) and (price or _PRICE_COMBINED.search(t) or _DIRECT_RATE.search(t)):
        return PRICE_FIT
    # Keep general educational questions outside this product-only answer path.
    general_definition = re.match(r"^(?:what (?:is|does)|define|explain the (?:meaning|concept) of) ", t, re.I)
    if _DIRECT_RATE.search(t):
        return PRICE
    if _DIRECT_BILLING.search(t):
        return BILLING_TERMS
    if _TRIAL.search(t) and (brand or not general_definition):
        return TRIAL_TERMS
    if _AUDIT_ACCESS.search(t):
        return AUDIT_ACCESS
    if _CAMERA_POLICY.search(t):
        return CAMERA_POLICY
    if _SIGN_OFF.search(t):
        return SIGN_OFF
    if price and (re.search(r"\b(?:confirm|verify)\b.{0,45}\b(?:price|pricing|quote)\b", t, re.I)
                  or re.search(r"\byour (?:annual|monthly|renewal|licen[cs]e) fee\b", t, re.I)):
        return PRICE
    if fit and (
        re.search(r"\b(?:your product|your platform|your system|your users|this pilot|production(?:-grade)?|on day one)\b", t, re.I)
        or (re.search(r"\b(?:does|can|will) this\b", t, re.I) and _FIT_COMBINED.search(t))
    ):
        return FIT
    if product_turn or re.match(r"^(?:how much does it cost|what is (?:the|your) price|does it integrate)\b", t, re.I):
        if price and fit:
            return PRICE_FIT
        if price:
            return PRICE
        if fit:
            return FIT
    intro = product_intro(t)
    if intro:
        return intro
    if _BUDGET.search(t):
        return BUDGET
    if _COMPETITOR.search(t):
        return COMPETITOR
    if not brand:
        if _DOCS.search(t) and re.search(r"\b(?:in this pilot|in the demo|for this demo)\b", t, re.I):
            if re.search(r"\b(?:example|which|what|walk through|talk through)\b", t, re.I):
                return DOCS
        return None
    if _RISK.search(re.sub(r"\bin (?:plain|simple|everyday) language\b", "", t, flags=re.I)):
        return UNKNOWN
    if "cxo" in brand.group().lower() and _OVERVIEW_QUESTION.search(t):
        return OVERVIEW
    if "cxo" in brand.group().lower() and _DOCUMENT_EXAMPLE.search(t):
        return DOCS
    if not (_EXPLAIN.search(t) or follow or re.search(r"[?.!]\s+(?:explain|describe)\b", t, re.I)):
        return UNKNOWN
    if "avatar" in brand.group().lower():
        return AVATAR_OVERVIEW
    if "cxo" not in brand.group().lower():
        return UNKNOWN
    if _FORMS.search(t):
        return DIGITAL_FORMS
    if _DOCS.search(t):
        return DOCS
    if _APPROVAL.search(t):
        return APPROVALS
    if follow and _DOCS.search(prior):
        return DOCS
    # An explicit feature question isn't an overview. Don't answer yes by implication.
    if re.search(r"\b(?:can|does) (?:ucxo|it|this)\b", t, re.I):
        if re.fullmatch(r"(?:what (?:can|does) (?:ucxo|it|this) do|what can (?:ucxo|it|this) help (?:with|me with))[?.! ]*", t, re.I):
            return OVERVIEW
        return UNKNOWN
    if re.fullmatch(r"(?:please )?(?:what is (?:ucxo|it|this)|what does (?:ucxo|it|this) do|"
                    r"(?:tell me (?:more )?about|explain|describe) ucxo|tell me more)[?.! ]*", t, re.I):
        return OVERVIEW
    return UNKNOWN


_HOLD_CUE = (r"(?:(?:please )?wait(?: (?:a second|a sec|a minute|a moment))?|hold on(?: a second)?|"
             r"(?:just )?one (?:second|sec|moment|minute)|just a (?:second|sec|moment|minute)|give me a (?:second|sec|moment|minute))(?: please)?")
# One or two hold cues ("One second, hold on."), optionally "not yet / not now".
_HOLD = re.compile(rf"^{_HOLD_CUE}(?:,? {_HOLD_CUE})?(?:,? (?:not (?:yet|now)|not just yet|not right now))?$", re.I)
_ACK = re.compile(r"^(?:m{1,4}|m{1,4}[ -]?hm{1,4}|hmm+|uh[ -]?huh|mhm)$", re.I)


def listening_cue(text: str, duration_s: float) -> str | None:
    if duration_s > 2:
        return None
    cue = " ".join(text.strip().rstrip(".?!").split())
    if _HOLD.fullmatch(cue):
        return "caller_hold"
    if _ACK.fullmatch(cue):
        return "backchannel"
    return None
