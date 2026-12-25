"""A dynamic, non-repeating Sales conversation (owner, 2026-12-23: "tell me more" repeated the same
definition; "repetitive nhi lagna chahiye").

- "Tell me more", "what else", "how does it work", "give me an example" go one step deeper through the
  reviewed cards of the current topic, never back to a line already heard in this call.
- A reviewed line that was already heard is not read out again: an overview goes deeper instead, any
  other line is acknowledged ("As I mentioned, ...").
- "Can you repeat that?" repeats Nancy's last reply word for word.
- Greetings and small talk have several wordings; the same one is never used twice in a row.

About the products, only reviewed card text is spoken. Bridges ("Sure!") and questions add no claim.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from . import sales_grounded as g
from .sales_kb import DEMO, normalize_product_names
from .sales_pilot import QUICK_FACTS

A = g.Answer
M = g.MODULE_ANSWERS

# ---------------- small talk (several wordings each) ----------------
OPENINGS = (
    A("Hello, and welcome! I'm Nancy, UBOSS's AI sales avatar. How can I help you today?"),
    A("Hi, welcome! I'm Nancy, UBOSS's AI sales avatar. What can I help you with today?"),
    A("Hello! Thanks for stopping by. I'm Nancy, UBOSS's AI sales avatar. What would you like to know?"),
)
GREET_INTROS = (
    A("Hello, and welcome! I'm Nancy, UBOSS's AI sales avatar. What would you like to know today?"),
    A("Hi there! I'm Nancy, UBOSS's AI sales avatar. How can I help you today?"),
)
GREET_BACKS = (
    A("Hi there, it's lovely to hear from you! What would you like to know today?"),
    A("Hi! Great to have you here. What can I help you with?"),
    A("Hello! What would you like to explore today?"),
)
HOW_ARE_YOUS = (
    A("I'm doing great, thank you for asking! How can I help you today?"),
    A("I'm very well, thanks! How about you?"),
    A("Doing well, thanks for asking! What brings you here today?"),
)
FINES = (
    A("Glad to hear it! What would you like to know today?"),
    A("That's great to hear! How can I help you today?"),
)
THANKSES = (
    A("You're very welcome! Is there anything else you'd like to know?"),
    A("My pleasure! What else can I help with?"),
    A("Happy to help! Anything else on your mind?"),
)
NICE_TO_MEETS = (
    A("It's lovely to meet you too! What would you like to know today?"),
    A("Nice to meet you too! How can I help?"),
)
EXHAUSTED = (
    A("That's everything I can verify on that. Is there a specific workflow you'd like to talk through?"),
    A("That covers what I can confirm on that topic. What would you like to look at next?"),
)
NOTHING_TO_REPEAT = A("Sorry, I haven't said anything yet. What would you like to know?")

# ---------------- going deeper through the reviewed cards ----------------
BRIDGES = ("Sure!", "Of course.", "Happy to.", "Absolutely.", "Gladly.")
AGAIN = "As I mentioned,"
AGAINS = (AGAIN, "Like I said,", "Just to recap,")
OFFER_DEEPER = "Would you like me to go a bit deeper?"
OFFERS_DEEPER = (OFFER_DEEPER, "Want me to go into more detail?", "Shall I tell you a bit more?")
DEEPER_DEMO = A("For a deeper walkthrough, you can request a demo through the UBOSS contact page. "
                "I can't book one from this call.", DEMO)
SUFFIXES = {
    g.MODULE_OVERVIEW.text: ("Which of those matters most to your team?", "Which one sounds most useful for you?"),
    g.COMPANY_OVERVIEW.text: ("Which one would you like to hear about?", "Which would you like to start with?"),
    g.OFFERINGS.text: ("Which one interests you most?", "Which one should we talk about?"),
    g.OVERVIEW.text: ("Would you like to hear about its eight modules?", "Shall I walk you through its eight modules?"),
    g.AVATAR_OVERVIEW.text: ("What would you like to use it for?",),
    g.CUSTOM_SOLUTIONS.text: ("What would you want it to handle for your team?",),
}
# Other wordings of the reviewed lines: the same facts and limits, nothing added. The first is the reviewed text.
VARIANTS = {
    g.OVERVIEW.text: ("UCXO is for managing business workflows, from approvals and documents to forms and records.",
                      "In short, UCXO helps teams manage their business workflows: approvals, documents, forms and records."),
    g.MODULE_OVERVIEW.text: (
        "There are eight UCXO modules, covering objectives, workflow automation, chat, tasks, records, forms, "
        "approvals and dashboards.",
        "UCXO is made up of eight modules: objectives, workflow automation, team chat, tasks, records, forms, "
        "approvals and dashboards."),
    g.COMPANY_OVERVIEW.text: ("UBOSS is short for Universal Business Operating Software System. The company makes UCXO "
                              "for business workflows and UAvatar AI for digital conversations.",),
    g.AVATAR_OVERVIEW.text: ("UAvatar AI is a digital avatar designed for natural conversations between people and AI.",),
    g.OFFERINGS.text: ("UBOSS offers three things on its website: UCXO, UAvatar AI and Custom Solutions.",),
    g.CUSTOM_SOLUTIONS.text: ("Custom Solutions, as UBOSS describes them, are assistants and connected workflows shaped "
                              "around a customer's needs.",),
    g.GUIDED_PREVIEW.text: ("There's a guided preview on the UCXO page that walks through a sample objective. Just note "
                            "it's an example workflow, not a live system.",),
    g.DOCS.text: ("UCXO includes document control. One example would be looking at how your team manages a safety "
                  "procedure.",),
    g.APPROVALS.text: ("UCXO handles approval workflows. Which approval step slows your team down the most?",),
    g.DIGITAL_FORMS.text: ("UCXO has digital forms and records built in.",),
    M["uengine"].text: ("UEngine takes care of repetitive workflow steps by automating them.",),
    M["uapprove"].text: ("UApprove organizes approvals around who needs to sign off.",),
    M["uforms"].text: ("UForms is for replacing paperwork with digital forms.",),
    M["udashview"].text: ("UDashView gives you dashboards for tracking business performance.",),
    M["upingme"].text: ("UPingMe is the team chat module, for collaborating at work.",),
    M["udo"].text: ("UDo is where teams assign, prioritize and track their tasks.",),
    M["uobjective"].text: ("UObjective lets teams set business objectives and track progress on them.",),
    M["urecords"].text: ("URecords keeps business records and documents organized.",),
    DEEPER_DEMO.text: ("If you'd like to see more, you can request a demo through the UBOSS contact page. "
                       "I can't book it from this call.",),
    g.DEMO_LINK.text: ("The best next step for a demo is the UBOSS contact page. I can't book it from here, though.",),
    g.PRICE.text: ("I don't have confirmed pricing, so I won't guess a number.",
                   "Pricing isn't something I can confirm, so I'd rather not guess."),
    g.UNKNOWN.text: ("I don't have a verified answer on that feature, so I won't guess.",
                     "That's not something I can verify, so I'd rather not guess."),
    g.GOODBYE.text: ("It was lovely talking with you. Take care, and goodbye!",
                     "Thanks for stopping by today. Have a great day. Goodbye!"),
    g.NO_MEETING.text: ("That's completely fine, no meeting then.",),
    g.DEFER.text: ("No rush at all. Take your time.",),
    g.BUDGET.text: ("Budget is important, I understand. I just don't have confirmed pricing to share.",),
    g.COMPETITOR.text: ("If what you have works well, that's great. Is there any workflow you'd still like to improve?",),
    g.IDENTITY.text: ("I'm Nancy, an AI sales avatar for UBOSS, not a human employee. Happy to help with your questions!",),
    g.CONTEXT.text: ("That's helpful, thank you. Where in that process does your team lose the most time?",),
    g.START.text: ("It usually helps to start with one workflow your team repeats a lot. Which one takes up the most time?",),
    g.NOT_BOOKED.text: ("I'm not able to book anything from this call, sorry.",),
}
_LADDERS = {
    "ucxo": (g.OVERVIEW, g.MODULE_OVERVIEW, M["uengine"], M["uapprove"], M["uforms"], g.DOCS, M["udashview"],
             M["upingme"], M["udo"], M["uobjective"], M["urecords"], g.GUIDED_PREVIEW, DEEPER_DEMO),
    "uboss": (g.COMPANY_OVERVIEW, g.OFFERINGS, g.CUSTOM_SOLUTIONS, DEEPER_DEMO),
    "uavatar": (g.AVATAR_OVERVIEW, DEEPER_DEMO),
    "custom": (g.CUSTOM_SOLUTIONS, DEEPER_DEMO),
    # After the three offerings were named: UCXO first, then the others.
    "offerings": (g.OVERVIEW, g.MODULE_OVERVIEW, g.AVATAR_OVERVIEW, g.CUSTOM_SOLUTIONS, DEEPER_DEMO),
}
_RELATED = {"uapprove": g.APPROVALS, "uforms": g.DIGITAL_FORMS, "urecords": g.DOCS}
for _key, _ans in M.items():
    _LADDERS[_key] = tuple(a for a in (_ans, _RELATED.get(_key), g.MODULE_OVERVIEW, DEEPER_DEMO) if a is not None)
_TOPIC_OF: dict[str, str] = {}
for _topic in ("ucxo", "uboss", "uavatar"):
    for _ans in _LADDERS[_topic]:
        _TOPIC_OF.setdefault(_ans.text, _topic)
for _key, _ans in M.items():
    _TOPIC_OF[_ans.text] = _key  # "What is UApprove?" then "tell me more": more on UApprove
for _ans in (g.APPROVALS, g.DIGITAL_FORMS, g.BRAND_BRIDGE):
    _TOPIC_OF.setdefault(_ans.text, "ucxo")
# Different wording, same fact: hearing one counts as hearing the other.
_CANON = {QUICK_FACTS["overview"]: g.OVERVIEW.text, QUICK_FACTS["approvals"]: g.APPROVALS.text,
          g.DEMO_LINK.text: DEEPER_DEMO.text}
# Asked again in other words, an overview means "more", so go deeper instead of restating.
_OVERVIEWS = frozenset(a.text for a in (g.OVERVIEW, g.MODULE_OVERVIEW, g.COMPANY_OVERVIEW, g.AVATAR_OVERVIEW,
                                        g.OFFERINGS, g.BRAND_BRIDGE))
_EXAMPLES = frozenset(a.text for a in (g.DOCS, g.GUIDED_PREVIEW, g.APPROVALS))
_SOFT_START = re.compile(r"^(?:good question\.|sorry,|of course,|just so you know,|no problem at all,|"
                         r"that makes sense\.|i completely understand, budget matters\.|that's wonderful to hear!|"
                         r"that's great news!|honestly,)\s+", re.I)
_KEEP_CASE = re.compile(r"^(?:I\b|I'|U[A-Z])")  # "I ..." and product names keep their capital
# Said again, these social lines just get another wording; "As I mentioned" would sound odd.
_SOCIAL = frozenset(a.text for a in (g.GOODBYE, g.DEFER, g.NO_MEETING, g.NO_OUTREACH, g.CONTEXT))

# ---------------- what the visitor said ----------------
_TO_NANCY = r"(?:,?\s*(?:dear\s+)?nancy)?"
_SEP = r"[\s,.!?]*"
_HELLO = r"(?:hi|hello|hey|hiya|greetings|namaste|good (?:morning|afternoon|evening))(?: there)?"
_ST_GREETING = re.compile(rf"^(?:{_HELLO}{_TO_NANCY}{_SEP})+$", re.I)
_ST_HOW = re.compile(rf"^(?:{_HELLO}{_TO_NANCY}{_SEP})?(?:and\s+)?(?:how are you(?: doing)?(?: today)?|"
                     rf"how(?:'s| is) it going|how do you do|how have you been){_TO_NANCY}{_SEP}$", re.I)
_ST_THANKS = re.compile(rf"^(?:(?:ok(?:ay)?|great|perfect|alright){_SEP})?(?:thank you|thanks)"
                        rf"(?: so much| a lot| very much)?{_TO_NANCY}{_SEP}$", re.I)
_ST_NICE = re.compile(rf"^(?:{_HELLO}{_TO_NANCY}{_SEP})?(?:it(?:'s| is) )?(?:nice|great|good|lovely|pleased) to "
                      rf"(?:meet|talk to|speak (?:to|with)) you(?: too)?{_TO_NANCY}{_SEP}$", re.I)
_FINE_WORDS = r"(?:good|fine|great|well|very well|okay|ok|not bad|all good|doing (?:good|well|great|fine|ok(?:ay)?))"
_ST_FINE_SAID = re.compile(rf"^(?:i'?m|i am|we'?re|we are) (?:also |too )?{_FINE_WORDS}(?: too)?"
                           rf"(?:,? (?:thanks|thank you)(?: for asking)?)?{_TO_NANCY}{_SEP}$", re.I)
_ST_FINE_BARE = re.compile(rf"^{_FINE_WORDS}(?: too)?(?:,? (?:thanks|thank you)(?: for asking)?)?{_TO_NANCY}{_SEP}$", re.I)
_REPEAT = re.compile(
    r"^(?:sorry[\s,.!?]*)?(?:(?:can|could|would) you (?:please )?)?(?:please )?"
    r"(?:repeat(?: (?:that|it|yourself|the (?:last )?(?:answer|part)))?(?: again)?|say (?:that|it) again|"
    r"come again|pardon(?: me)?|what did you (?:just )?say|i didn'?t (?:catch|get|hear) (?:that|you|it))"
    r"(?:,?\s*(?:please|nancy))*[\s?.!]*$|^(?:sorry|what)\s*\?+$", re.I)
_ACK = r"(?:(?:ok(?:ay)?|right|great|nice|cool|interesting|i see|sure|alright|yes|yeah|got it|hmm+|wow)[\s,.!]+)*"
_MORE = re.compile(
    rf"^{_ACK}(?:(?:can|could|would|will) you (?:please )?|please )?"
    r"(?P<ask>tell me (?:a (?:bit|little) |some(?:thing)? )?more|"
    r"(?:explain|describe)(?: (?:it|this|that))? (?:a (?:bit|little) )?(?:more|further|in (?:more |a bit more )?detail)|"
    r"elaborate|go on|continue|keep going|go deeper|more (?:details?|info(?:rmation)?)|what else|anything else|"
    r"and what else|what more|(?:give me |share |tell me )?(?:an |one |another )?example|for (?:example|instance)|"
    r"like what|such as|how does (?:it|that|this) work|what (?:else )?can (?:it|this|that) do|"
    r"i(?:'d| would) like to (?:know|hear) more|i want to (?:know|hear) more|and)"
    r"(?:\s+(?:about|on|of|regarding)\s+(?P<subject>[\w' .-]{1,40}?))?"
    r"(?:,?\s*(?:please|nancy|then))*[\s?.!]*$", re.I)
_YES = re.compile(r"^(?:yes|yeah|yep|yup|sure|okay|ok|please|please do|go ahead|of course|why not|definitely|"
                  r"absolutely|yes please|sure thing|that would be great|i would|i'd like that)"
                  rf"(?:[\s,.!]+(?:please|nancy|go ahead|sure|tell me|why not))*{_SEP}$", re.I)
_PRONOUN = re.compile(r"^(?:it|this|that|them|those|these|this one|that one|the product|this product|"
                      r"that product|the same|the topic|this topic|that topic)$")


@dataclass
class Memory:
    """What this call has heard from Nancy. In memory only, one per call."""
    said: set = field(default_factory=set)
    topic: str = ""
    last: str = ""  # Nancy's last reply, word for word
    bridge: int = 0
    vary: bool = False  # SALES_VARIATION=1: other wordings of the same reviewed lines (the site)
    recent: dict = field(default_factory=dict)
    rng: random.Random = field(default_factory=random.Random)
    needs: list = field(default_factory=list)  # modules matching what the caller said is hard, latest last
    industry: str = ""  # the kind of business the caller said they are

    def heard(self, core: str, topic: str | None = None) -> None:
        """The visitor heard this line. While going deeper, the topic stays the one being walked."""
        core = _CANON.get(core, core)
        if core:
            self.said.add(core)
        self.topic = topic or _TOPIC_OF.get(core) or self.topic

    def choose(self, options, key: str) -> str:
        """The first option, unless variation is on: then any option but the one used last time."""
        options = tuple(options)
        if not self.vary or len(options) == 1:
            return options[0]
        pool = [o for o in options if o != self.recent.get(key)] or list(options)
        choice = self.rng.choice(pool)
        self.recent[key] = choice
        return choice

    def wording(self, core: str) -> str:
        """How to say a reviewed line this time. Without variation: exactly as given."""
        canon = _CANON.get(core, core)
        if not self.vary or canon not in VARIANTS:
            return core
        return self.choose((canon, *VARIANTS[canon]), "w:" + canon)

    def pick(self, variants: tuple) -> str:
        """A different wording from last time."""
        options = [v.text for v in variants if v.text != self.recent.get(id(variants))] or [v.text for v in variants]
        choice = self.rng.choice(options)
        self.recent[id(variants)] = choice
        return choice


def _lower_first(text: str) -> str:
    return text if not text or _KEEP_CASE.match(text) else text[0].lower() + text[1:]


def _step(mem: Memory, answer: g.Answer, topic: str, bridge: str | None = None) -> tuple[str, str, str]:
    if bridge:
        pass
    elif mem.vary:
        bridge = mem.choose(BRIDGES, "bridge")
    else:
        bridge = BRIDGES[mem.bridge % len(BRIDGES)]
        mem.bridge += 1
    said = mem.wording(answer.text)
    parts = [bridge, said]
    if "?" not in said and answer.text in SUFFIXES:
        parts.append(mem.choose(SUFFIXES[answer.text], "q:" + answer.text))
    return " ".join(parts), answer.text, topic


def deeper(mem: Memory, topic: str, *, stage: str = "open", example: bool = False,
           skip: frozenset = frozenset(), bridge: str | None = None) -> tuple[str, str, str]:
    """The next reviewed line on this topic that the visitor has not heard yet."""
    steps = [a for a in _LADDERS.get(topic, ()) if a.text not in skip]
    if stage != "open":
        steps = [a for a in steps if a is not DEEPER_DEMO]  # after a refusal, no new invitation
    if example:
        steps.sort(key=lambda a: a.text not in _EXAMPLES)
    for answer in steps:
        if answer.text not in mem.said:
            return _step(mem, answer, topic, bridge)
    text = mem.pick(EXHAUSTED)
    return text, text, topic


def fresh(mem: Memory, core: str, *, stage: str = "open") -> tuple[str, str, str]:
    """(reply, fact heard, topic): a reviewed line, unless the visitor already heard it in this call."""
    canon = _CANON.get(core, core)
    if canon not in mem.said:
        return mem.wording(core), canon, ""
    if canon in _SOCIAL:
        return mem.wording(core), canon, ""
    topic = _TOPIC_OF.get(canon)
    again = f"{mem.choose(AGAINS, 'again')} {_lower_first(_SOFT_START.sub('', mem.wording(core)))}"
    if canon in _OVERVIEWS and topic and any(
            a.text not in mem.said and (stage == "open" or a is not DEEPER_DEMO) for a in _LADDERS.get(topic, ())):
        return f"{again} {mem.choose(OFFERS_DEEPER, 'offer')}", canon, topic  # asked again: restate, offer more
    return again, canon, ""


def _topic_for(subject: str | None, current: str) -> tuple[str | None, bool]:
    """(topic, modules asked). None: not a topic Nancy can go deeper on (e.g. "more about pricing")."""
    if not subject:
        return (current or None), False
    s = " ".join(normalize_product_names(subject).casefold().strip(" .?!").split())
    s = re.sub(r"^(?:the|your|its|their)\s+", "", s)
    if _PRONOUN.match(s):
        return (current or None), False
    if re.fullmatch(r"(?:(?:ucxo|its|the|these|those|this|that) )?modules?", s):
        return "ucxo", True
    flat = re.sub(r"[\s.-]+", "", s)
    for key in M:
        if key in flat:
            return key, False
    if "ucxo" in flat:
        return "ucxo", False
    if "uboss" in flat or s in ("company", "your company", "the company"):
        return "uboss", False
    if "custom" in flat:
        return "custom", False
    if "avatar" in flat:
        return "uavatar", False
    return None, False


def local_turn(text: str, mem: Memory, *, introduced: bool,
               stage: str = "open") -> tuple[str, str, str, str] | None:
    """(reply, fact heard, kind, topic) for small talk, a repeat request or a follow-up; None: normal path."""
    t = " ".join((text or "").split())
    if not t or len(t) > 90:
        return None
    if _REPEAT.match(t):
        return (mem.last or NOTHING_TO_REPEAT.text), "", "repeat", ""
    if _ST_HOW.match(t):
        return mem.pick(HOW_ARE_YOUS), "", "small_talk", ""
    if _ST_NICE.match(t):
        return mem.pick(NICE_TO_MEETS), "", "small_talk", ""
    if _ST_GREETING.match(t):
        return mem.pick(GREET_BACKS if introduced else GREET_INTROS), "", "small_talk", ""
    if _ST_THANKS.match(t) and stage != "closed":
        return mem.pick(THANKSES), "", "small_talk", ""
    if _ST_FINE_SAID.match(t) or (_ST_FINE_BARE.match(t) and mem.last.endswith("How about you?")):
        return mem.pick(FINES), "", "small_talk", ""
    if mem.topic and mem.last.endswith(_INVITES) and _YES.match(t):
        reply, core, topic = deeper(mem, mem.topic, stage=stage)
        return reply, core, "follow_up", topic
    hit = _MORE.match(t)
    if hit:
        topic, modules = _topic_for(hit.group("subject"), mem.topic)
        if topic:
            example = bool(re.search(r"example|instance|like what|such as", hit.group("ask"), re.I))
            skip = frozenset({g.OVERVIEW.text}) if modules else frozenset()
            reply, core, topic = deeper(mem, topic, stage=stage, example=example, skip=skip)
            return reply, core, "follow_up", topic
    return _sales_turn(t, mem, stage)


# ---------------- everyday sales questions, from the reviewed cards ----------------
# Owner, 2026-12-23: "Is there any product you can sell me?" got only a question back. A salesperson names the
# offerings, helps the visitor pick one, and goes on from there. Every product fact below is reviewed card text,
# shortened or combined; the openers and questions add no claim.
YES_OPENERS = ("Yes, absolutely!", "Yes, of course!")
WH_OPENERS = ("Happy to tell you!", "Great question!")
PICK_OPENERS = ("Great choice!", "Good pick!")
GOT_IT = ("Got it.", "Great.")
INTEREST_OPENERS = ("That's great to hear!", "Wonderful!")
GLAD_OPENERS = ("Glad you think so!", "I'm glad to hear that!")
ANYTHING_ELSE = ("What else would you like to know?", "Is there anything else I can tell you?")
PITCHES = ("UBOSS has three offerings: UCXO for business workflows, UAvatar AI for digital conversations, "
           "and Custom Solutions built around a customer's needs.",
           "There are three: UCXO, for managing business workflows; UAvatar AI, a digital avatar for "
           "conversations; and Custom Solutions, shaped around your needs.")
BUY = A("That's wonderful to hear! I can't take orders from this call, but the best next step is to request a "
        "demo through the UBOSS contact page.", DEMO)
RECOMMEND = A("It depends on what you need. For business workflows like approvals, documents and forms, UCXO is "
              "the one to look at. For digital conversations, there's UAvatar AI. What would you most like to "
              "improve?", g.OFFERINGS.card)
WHY = A("I won't make comparisons I can't verify. What I can tell you is that UCXO has eight modules, from "
        "objectives and tasks to approvals and dashboards. Which workflow matters most to you?",
        g.MODULE_OVERVIEW.card)
WHO_USES = A("I don't have verified details about specific customers or industries, so I won't guess. "
             "What kind of work does your team do?")
BENEFIT = A("UCXO helps teams manage business workflows like approvals, documents, forms and records. "
            "Which of those takes your team the most time?", g.OVERVIEW.card)
# "How can it help?" once the overview was heard: ask where it would help, like a salesperson would.
BENEFIT_AGAIN = A("That depends on where your team loses the most time. Is it approvals, documents, forms or "
                  "records?", g.OVERVIEW.card)
SIMPLE = A("In simple words, UCXO helps teams manage their business workflows, like approvals, documents, forms "
           "and records.", g.OVERVIEW.card)
HELP = A("I'd be glad to help! I can answer your questions about UBOSS, UCXO and UAvatar AI, and point you to the "
         "right next step. What are you looking for?")
NO_MORE = (A("No problem! Is there anything else you'd like to know?"),
           A("Sure, no worries. What else can I help with?"))
VARIANTS.update({
    BUY.text: ("That's great news! I can't take an order on this call, but you can request a demo through the "
               "UBOSS contact page. That's the best next step.",),
    RECOMMEND.text: ("That depends on your goals. If you want to manage workflows like approvals, documents and "
                     "forms, look at UCXO. For digital conversations, there's UAvatar AI. What would you like to "
                     "improve most?",),
    WHY.text: ("Honestly, I'd rather not claim it's better than anything I haven't verified. UCXO has eight "
               "modules, from objectives and tasks to approvals and dashboards. What matters most for your team?",),
    WHO_USES.text: ("That's not something I can verify, so I'd rather not guess. Tell me a bit about your team. "
                    "Which workflow takes the most time?",),
    BENEFIT.text: ("It helps teams manage business workflows such as approvals, documents, forms and records. "
                   "Where does your team lose the most time today?",),
    BENEFIT_AGAIN.text: ("It really depends on your workflows. Which takes your team the most time: approvals, "
                         "documents, forms or records?",),
    SIMPLE.text: ("Put simply, UCXO helps teams run their business workflows, like approvals, documents, forms "
                  "and records.",),
    HELP.text: ("Of course! Ask me anything about UBOSS, UCXO or UAvatar AI, and I'll tell you what I can verify. "
                "What would you like to know?",),
})
_SOCIAL = _SOCIAL | {HELP.text}
_HEADS = (*BRIDGES, *YES_OPENERS, *WH_OPENERS, *PICK_OPENERS, *GOT_IT, *INTEREST_OPENERS, *GLAD_OPENERS,
          "That sounds frustrating.", "I hear you.")
_INVITES = (*OFFERS_DEEPER, *SUFFIXES[g.OVERVIEW.text])
_ASKS_PRODUCT = (*SUFFIXES[g.OFFERINGS.text], *SUFFIXES[g.COMPANY_OVERVIEW.text])
_ASKS_MODULE = (*SUFFIXES[g.MODULE_OVERVIEW.text], "Which workflow matters most to you?",
                "What matters most for your team?", "Which of those takes your team the most time?",
                "Where does your team lose the most time today?", "What would you most like to improve?",
                "What would you like to improve most?", "Is it approvals, documents, forms or records?",
                "Which takes your team the most time: approvals, documents, forms or records?",
                "which workflow takes the most time: approvals, documents, forms or records?")
_QUESTION = re.compile(rf"^{_ACK}(?:how|what|why|which|who|when|where|can|could|is|are|do|does|will|would|should)\b", re.I)

_P_NOUN = r"(?:products?|services?|solutions?|offerings?)"
_PRODUCTS = re.compile(
    rf"\bany(?:thing| {_P_NOUN})\b.{{0,40}}\b(?:sell|offer|buy|recommend|have)\b|"
    rf"^{_ACK}(?:(?:and|so)[\s,]+)?(?:are there |do you have )?any (?:other |more )?{_P_NOUN}\b|"
    rf"\b(?:do|does) (?:you|uboss|your company)(?: guys)? (?:have|offer|sell|make) (?:any |some |other )?{_P_NOUN}\b|"
    rf"\b(?:what|which)(?: other| else| kind of| kinds of| type of| types of| all)? {_P_NOUN}\b|"
    r"\bwhat (?:else )?(?:do|can|does|could) (?:you|uboss|your company|they)(?: guys)? (?:sell|offer|provide)\b|"
    r"\bwhat (?:are|is) (?:you|uboss|your company) (?:selling|offering)\b|"
    r"\b(?:can|could) you sell\b|\bsell (?:me|us) (?:something|anything)\b|"
    rf"\b(?:your|uboss'?s?) {_P_NOUN}\b|\bwhat (?:do|does) (?:uboss|your company) (?:make|build)\b", re.I)
_YES_FORM = re.compile(rf"^{_ACK}(?:(?:and|so)[\s,]+)?(?:is|are|do|does|can|could|would|will|have|has|any)\b", re.I)
_NEG = re.compile(r"\b(?:not|don'?t|do not|never|won'?t|no longer|can'?t|cannot|didn'?t)\b", re.I)
_BUY = re.compile(
    r"\b(?:i|we)(?:'d| would)? (?:like|want|wanna|need|plan|(?:am|'m|are|'re) ready|would love|love) to "
    r"(?:buy|purchase|order|subscribe|sign up|get started with|start using)\b|"
    r"\b(?:i|we) want (?:to buy |to get )?(?:it|this|that|ucxo|uavatar(?: ai)?|one)\b(?! to)|"
    r"\bhow (?:can|do|could|would|should) (?:i|we) (?:buy|purchase|order|subscribe|sign up)\b|"
    r"\bwhere (?:can|do|could) (?:i|we) (?:buy|purchase|order|sign up|subscribe)\b|"
    r"\b(?:can|could|may) (?:i|we) (?:buy|purchase|order|subscribe)\b|"
    r"\b(?:i|we)(?:'ll| will) (?:take|buy) (?:it|one|this|that)\b|\bsign (?:me|us) up\b", re.I)
_RECOMMEND = re.compile(
    r"\bwhich (?:one|product|solution|offering|option)s? (?:should|would|do|can) (?:i|we|you)\b|"
    r"\bwhat (?:should|would) (?:i|we) (?:buy|choose|pick|get|go (?:for|with)|use)\b|"
    r"\bwhat (?:do|would) you (?:recommend|suggest)\b|\b(?:recommend|suggest) (?:me |us )?(?:something|a product|one)\b|"
    r"\bwhich (?:one )?is (?:right|best|better|good|suitable) for (?:me|us|my|our)\b|"
    r"\bwhat(?:'s| is) (?:best|right) for (?:me|us|my|our)\b", re.I)
_WHY = re.compile(
    r"\bwhy (?:should|would|do|must) (?:i|we) (?:choose|pick|buy|use|go with|trust|select|prefer|consider) "
    r"(?:ucxo|uboss|it|this|that|you|your (?:product|company))\b|"
    r"\bwhat makes (?:ucxo|uboss|it|this|you|your (?:product|company)) (?:different|special|unique|better|stand out)\b|"
    r"\bhow is (?:ucxo|it|this) (?:different|unique|special)\b|"
    r"\bwhat(?:'s| is) (?:so )?(?:special|unique|different) about (?:ucxo|uboss|it|this|you)\b|\bwhy (?:ucxo|uboss)\b",
    re.I)
_COMPARE = re.compile(r"\b(?:than|vs\.?|versus|compared?|comparison|competitors?)\b", re.I)
_WHO_USES = re.compile(
    r"\bwho (?:uses|is using|are (?:your|the) (?:customers|clients|users)|(?:is|are) (?:it|ucxo|this) (?:for|meant for))\b|"
    r"\b(?:which|what) (?:companies|industries|industry|businesses|customers|clients|sectors?|"
    r"kinds? of (?:companies|businesses|clients|customers))\b|"
    r"\bdo you have (?:any )?(?:customers|clients|case stud(?:y|ies)|references)\b|"
    r"\byour (?:customers|clients|case stud(?:y|ies)|references|success stories)\b|"
    r"\b(?:is|would) (?:it|ucxo|this) (?:be )?(?:good|suitable|right|ideal|useful|meant|a (?:good )?fit) for "
    r"(?:a |an |my |our )?(?:small|medium|large|big|startups?|enterprises?|business(?:es)?|compan(?:y|ies)|"
    r"hospitals?|schools?|manufactur\w+|retail\w*|bank\w*|\w+ (?:business|company|industry))\b", re.I)
_BENEFIT = re.compile(
    r"\bhow (?:can|will|could|does|would|might) (?:ucxo|it|this|that|uboss|you|your product) help\b|"
    r"\bwhat (?:are )?(?:the )?(?:main |key )?benefits?\b|\bwhy (?:do|would|should) (?:i|we) need (?:ucxo|it|this)\b|"
    r"\bhow (?:is|would|will) (?:ucxo|it|this) (?:be )?(?:useful|helpful|valuable)\b|\bwhat(?:'s| is) in it for (?:me|us)\b|"
    r"\bwhat (?:value|difference) (?:does|will|would|can) (?:ucxo|it|this) (?:bring|make|add)\b", re.I)
_SIMPLE = re.compile(r"\b(?:in (?:simple|simpler|plain|easy|layman'?s?|basic) (?:words|terms|english|language)|simply|"
                     r"in short|in a nutshell|in one (?:line|sentence)|eli5|like i'?m (?:five|5|a beginner))\b", re.I)
_FEATURES = re.compile(
    r"\b(?:what|which|tell me|list|show me|explain|describe)\b.{0,25}\b(?:features?|capabilit(?:y|ies)|"
    r"functionalit(?:y|ies))\b(?!\s+(?:for|to|that|which|like|where)\b)|"
    r"^(?:the |its |main |key )*features?\b|\bwhat (?:all |else )?can (?:ucxo|uboss) do\b", re.I)
_HELP = re.compile(rf"^{_ACK}(?:so[\s,]+)?(?:what can you do(?: for (?:me|us))?|(?:can|could|will) you help(?: me| us)?"
                   r"|how can you help(?: me| us)?|what can you help (?:me |us )?with|what do you do(?: here)?"
                   r"|i need (?:some )?help|help me|what are you (?:here )?for)(?:,?\s*(?:please|nancy))*[\s?.!]*$", re.I)
_WHO = re.compile(rf"^{_ACK}(?:(?:and|so)[\s,]+)?(?:who (?:are|r) you|what(?:'s| is) your name|"
                  r"who am i (?:talking|speaking) (?:to|with)|introduce yourself|tell me about yourself|"
                  r"may i know your name|your name)(?:,?\s*(?:please|nancy|again))*[\s?.!]*$", re.I)
_START = re.compile(r"\bhow (?:do|can|should|could) (?:i|we) (?:get started|start|begin)\b|"
                    r"\bwhere (?:do|should|can) (?:i|we) (?:start|begin)\b|"
                    r"\bwhat(?:'s| is| are) (?:the |my |our )?next steps?\b", re.I)
_NEXT_STEP = re.compile(r"\bnext steps?\b", re.I)
_DEMO_ASK = re.compile(
    rf"^{_ACK}(?:(?:can|could|may) (?:i|we) (?:get|have|see|watch|try|request) (?:a |the )?demo|"
    r"(?:i|we)(?:'d| would)? (?:like|want|wanna|love) (?:to (?:see|get|have|watch) )?(?:a |the )?demo|"
    r"(?:show|give) (?:me|us) (?:a |the )?demo|demo|is (?:there )?a demo(?: available)?|do you (?:have|offer) (?:a )?demos?)"
    r"(?:\s+(?:of|for) (?:it|ucxo|uavatar(?: ai)?|this|that))?(?:,?\s*(?:please|nancy))*[\s?.!]*$", re.I)
_TRY = re.compile(r"\b(?:try|test) (?:it|ucxo|this|uavatar(?: ai)?)(?: out)?(?: for free| first)\b|"
                  r"\bfree (?:version|plan|account|tier)\b|\btry (?:it|ucxo|this) for free\b", re.I)
_INTEREST = re.compile(rf"^{_ACK}(?:i(?:'m| am) (?:really |very |quite |so )?interested(?: in (?:it|this|that|ucxo|"
                       r"uavatar(?: ai)?|them))?|i (?:really )?like (?:it|that|this)|"
                       rf"i(?:'d| would) love to (?:know|hear|learn) more)(?:,?\s*(?:nancy|please))*{_SEP}$", re.I)
_GLAD = re.compile(rf"^{_ACK}(?:(?:that(?:'s| is| sounds)|it (?:sounds|seems)|sounds|seems) )?(?:really |very |quite |so )?"
                   r"(?:interesting|great|good|nice|cool|useful|helpful|amazing|awesome|impressive|wonderful|fantastic|"
                   rf"excellent)(?:,?\s*nancy)*{_SEP}$", re.I)
_PLAIN_ACK = re.compile(r"^(?:ok(?:ay)?|alright|all right|i see|got it|understood|makes sense|right|fine|hmm+|oh|ah|"
                        r"fair enough|okay then)(?:[\s,.!]+(?:ok(?:ay)?|i see|got it|right|nancy))*[\s,.!?]*$", re.I)
_NO_THANKS = re.compile(r"^(?:no|nope|nah|not really|not now|no thanks|no thank you|i'?m good|that'?s (?:all|enough|fine)"
                        r"|maybe later|not at the moment)(?:[\s,.!]+(?:thanks|thank you|nancy|that's all|for now))*"
                        r"[\s,.!?]*$", re.I)
_ABOUT = re.compile(
    rf"^{_ACK}(?:(?:and|so|now|then)[\s,]+)?(?:(?:can|could|would) you (?:please )?|please )?"
    r"(?:(?:tell me|tell us|talk|explain|describe|share)(?: (?:a (?:bit|little) |something |more ))?(?: about| on)?|"
    r"what about|how about|and|i(?:'d| would) like to (?:know|hear|learn) about|i want to (?:know|hear|learn) about|"
    r"let'?s (?:talk|hear) about)?\s*(?P<subject>[\w' .-]{2,40}?)(?:,?\s*(?:please|nancy|then|too|as well))*[\s?.!]*$",
    re.I)
_LEAVE = re.compile(r"\b(?:book\w*|schedul\w*|meetings?|calendar|call me|call back|e-?mail\w*|send|contact me|"
                    r"reach (?:me|out)|follow[ -]?up|discount|quote)\b", re.I)
_NAMES = {"ucxo": "ucxo", "ucxoplatform": "ucxo", "ucxoproduct": "ucxo", "ucxomodules": "modules",
          "ucxomodule": "modules", "modules": "modules", "module": "modules", "uboss": "uboss", "uavatar": "uavatar",
          "uavatarai": "uavatar", "customsolutions": "custom", "customsolution": "custom", **{k: k for k in M}}
_MOD_NAME = {k: re.compile(r"\bu[\s.-]*" + r"[\s.-]*".join(map(re.escape, k[1:])) + r"\b", re.I) for k in M}
_MODULE_HINTS = (("uobjective", r"objectives?|goals?"), ("uengine", r"automat\w*|engine"),
                 ("upingme", r"chat|messag\w*|collaborat\w*"), ("udo", r"tasks?|to-?dos?"),
                 ("urecords", r"records?|documents?"), ("uforms", r"forms?|paperwork"),
                 ("uapprove", r"approv\w*|sign[- ]?offs?"),
                 ("udashview", r"dashboards?|reports?|reporting|analytics|kpis?"))


def _risky(n: str) -> bool:
    """Price, fit, security and meeting questions keep their reviewed rules."""
    return bool(g._PRICE.search(n) or g._FIT.search(n) or g._RISK.search(n) or _LEAVE.search(n))


def _has_more(mem: Memory, topic: str, stage: str) -> bool:
    return any(a.text not in mem.said and (stage == "open" or a is not DEEPER_DEMO) for a in _LADDERS.get(topic, ()))


def _named_module(n: str) -> str | None:
    hits = [k for k, rx in _MOD_NAME.items() if rx.search(n)]
    return hits[0] if len(hits) == 1 else None


def _subject(n: str, mem: Memory) -> str:
    """The product a question is about: one it names, else the one being discussed (UCXO by default)."""
    key = _named_module(n)
    if key:
        return key
    for topic, rx in (("ucxo", r"\bucxo\b"), ("uavatar", r"\buavatar\b"), ("custom", r"\bcustom\b"),
                      ("uboss", r"\buboss\b")):
        if re.search(rx, n, re.I):
            return topic
    return "ucxo" if mem.topic in ("", "offerings", "ucxo") else mem.topic


def _names_product(n: str) -> bool:
    return bool(_named_module(n) or re.search(r"\b(?:ucxo|uavatar|custom solutions?)\b", n, re.I))


def _product_pick(n: str, last: str) -> str | None:
    hits = set()
    if re.search(r"\b(?:ucxo|first)\b", n, re.I):
        hits.add("ucxo")
    if re.search(r"\b(?:uavatar|avatar|second)\b", n, re.I):
        hits.add("uavatar")
    if re.search(r"\b(?:custom|third)\b", n, re.I):
        hits.add("custom")
    if re.search(r"\blast\b", n, re.I):
        hits.add("custom" if "Custom Solutions" in last else "uavatar")
    return hits.pop() if len(hits) == 1 else None


def _module_pick(n: str) -> str | None:
    key = _named_module(n)
    if key:
        return key
    hits = [k for k, pat in _MODULE_HINTS if re.search(rf"\b(?:{pat})\b", n, re.I)]
    return hits[0] if len(hits) == 1 else None


def _name_topic(subject: str | None) -> str | None:
    s = normalize_product_names(subject or "").casefold().strip(" .?!,")
    s = re.sub(r"^(?:the|your|its|their|about)\s+", "", s)
    return _NAMES.get(re.sub(r"[\s.'-]+", "", s))


def _pitch(mem: Memory, n: str, *, opener: str | None = None) -> tuple[str, str, str]:
    """The three offerings, named the way a salesperson would, then which one interests them."""
    body = mem.choose(PITCHES, "pitch")
    question = mem.choose(SUFFIXES[g.OFFERINGS.text], "q:" + g.OFFERINGS.text)
    if g.OFFERINGS.text in mem.said:
        return f"{mem.choose(AGAINS, 'again')} {_lower_first(body)} {question}", g.OFFERINGS.text, "offerings"
    if opener is None:
        opener = mem.choose(YES_OPENERS if _YES_FORM.match(n) else WH_OPENERS, "pitch-open")
    return f"{opener} {body} {question}", g.OFFERINGS.text, "offerings"


def _modules(mem: Memory, stage: str) -> tuple[str, str, str]:
    if g.MODULE_OVERVIEW.text not in mem.said:
        return _step(mem, g.MODULE_OVERVIEW, "ucxo")
    return deeper(mem, "ucxo", stage=stage, skip=frozenset({g.OVERVIEW.text}))



# ---------------- what the caller says about their work ----------------
# "Our approvals are slow" or "We're a hospital": Nancy remembers it for this call and answers with it in mind.
# Only the caller's own words are echoed; the product facts stay the reviewed cards.
EMPATHY = ("That sounds frustrating.", "I hear you.")
_PAIN = re.compile(r"\b(?:slow\w*|delay\w*|takes? (?:too |so |very )?(?:long|much time|forever|ages)|too long|hard|"
                   r"difficult|messy|mess|problem\w*|issues?|struggl\w*|pain\w*|wast\w*|manual\w*|lost|chao\w*|"
                   r"confus\w*|stuck|bottleneck\w*|too many|a lot of|time[- ]consuming|inefficien\w*|headache\w*|"
                   r"frustrat\w*|not working|broken|behind)\b", re.I)
_INDUSTRY_WORDS = ("hospital", "clinic", "school", "college", "university", "bank", "factory", "manufacturing company",
                   "manufacturer", "retail store", "retail business", "shop", "store", "startup", "start-up", "agency",
                   "ngo", "hotel", "restaurant", "logistics company", "construction company", "it company",
                   "software company", "pharma company", "pharmaceutical company", "law firm", "real estate company",
                   "consulting firm", "consultancy", "insurance company", "e-commerce company", "ecommerce company",
                   "trading company", "distributor", "medical device company", "healthcare company", "small business",
                   "family business", "business", "company", "firm", "team")
_INDUSTRY = re.compile(
    r"\b(?:we(?:'re| are)|i(?:'m| am) (?:from|with)|i (?:run|own|manage|have|work (?:at|in|for))|we (?:run|own|have)|"
    r"our (?:company|business|organi[sz]ation) is)\s+(?:a |an |the )?(?:small |big |large |local |growing )?"
    rf"(?P<kind>{'|'.join(sorted(map(re.escape, _INDUSTRY_WORDS), key=len, reverse=True))})\b", re.I)
_AREA = {"uobjective": "objectives", "uengine": "repetitive steps", "upingme": "team communication", "udo": "tasks",
         "urecords": "documents and records", "uforms": "forms and paperwork", "uapprove": "approvals",
         "udashview": "reporting"}
_MODULE_NAME = {k: M[k].text.split()[0] for k in M}
_ASK_WORKFLOW = "which workflow takes the most time: approvals, documents, forms or records?"


def note_caller(mem: Memory, n: str) -> tuple[str | None, str | None]:
    """(need, kind of business) the caller just stated, remembered for this call. Questions state nothing."""
    if _QUESTION.match(n) or n.rstrip().endswith("?"):
        return None, None
    need = None
    if _PAIN.search(n):
        need = _module_pick(n)
        if need:
            mem.needs = [k for k in mem.needs if k != need] + [need]
    hit = _INDUSTRY.search(n) if len(n.split()) <= 16 else None
    kind = None
    if hit:
        kind = hit.group("kind").lower().replace("it company", "IT company").replace("ngo", "NGO")
        mem.industry = kind
    return need, kind


def _need_reply(mem: Memory, key: str, bridge: str, stage: str) -> tuple[str, str, str]:
    reply, core, topic = deeper(mem, key, stage=stage, bridge=bridge)
    if not reply.endswith("?") and _has_more(mem, key, stage):
        reply = f"{reply} {mem.choose(OFFERS_DEEPER, 'offer')}"
    return reply, core, topic


def _sales_turn(t: str, mem: Memory, stage: str) -> tuple[str, str, str, str] | None:
    """Everyday sales questions and reactions, answered locally from the reviewed cards."""
    n = normalize_product_names(t)
    words = len(n.split())
    need, kind = note_caller(mem, n)
    if mem.last.endswith(_INVITES) and _NO_THANKS.match(n):
        return mem.pick(NO_MORE), "", "ack", ""
    glad = bool(_GLAD.match(n))
    if glad or _PLAIN_ACK.match(n):
        if not mem.last or mem.last.endswith("?"):
            return None  # an answer to Nancy's question: the normal path
        opener = mem.choose(GLAD_OPENERS, "glad") + " " if glad else ""
        more = mem.topic and _has_more(mem, mem.topic, stage)
        return f"{opener}{mem.choose(OFFERS_DEEPER if more else ANYTHING_ELSE, 'ack')}", "", "ack", ""
    if _INTEREST.match(n):
        opener = mem.choose(INTEREST_OPENERS, "interest")
        if mem.topic and _has_more(mem, mem.topic, stage):
            reply, core, topic = deeper(mem, mem.topic, stage=stage, bridge=opener)
        elif g.OFFERINGS.text not in mem.said:
            reply, core, topic = _pitch(mem, n, opener=opener)
        else:
            reply, core, topic = f"{opener} {mem.choose(ANYTHING_ELSE, 'ack')}", "", ""
        return reply, core, "interest", topic
    if _TRY.search(n) and not g._PRICE.search(n):
        reply, core, _ = fresh(mem, g.TRIAL_TERMS.text, stage=stage)
        return reply, core, "trial", ""
    if _risky(n):
        return None
    if words <= 8 and mem.last.endswith(_ASKS_PRODUCT) and not _QUESTION.match(n):
        topic = _product_pick(n, mem.last)
        if topic:
            reply, core, topic = deeper(mem, topic, stage=stage, bridge=mem.choose(PICK_OPENERS, "pick"))
            return reply, core, "pick", topic
    if words <= 8 and mem.last.endswith(_ASKS_MODULE) and not _QUESTION.match(n):
        key = _module_pick(n)
        if key:
            bridge = mem.choose(EMPATHY, "empathy") if need == key else mem.choose(GOT_IT, "got")
            reply, core, topic = _need_reply(mem, key, bridge, stage)
            return reply, core, "pick", topic
    if need:  # "Our approvals are so slow": empathy, then what helps with exactly that
        reply, core, topic = _need_reply(mem, need, mem.choose(EMPATHY, "empathy"), stage)
        return reply, core, "need", topic
    if kind:
        return f"Thanks for sharing! For your {kind}, {_ASK_WORKFLOW}", "", "need", ""
    hit = _ABOUT.match(n)
    topic = _name_topic(hit.group("subject")) if hit else None
    if topic:
        reply, core, topic = _modules(mem, stage) if topic == "modules" else deeper(mem, topic, stage=stage)
        return reply, core, "about", topic
    if _WHO.match(n):
        reply, core, _ = fresh(mem, g.IDENTITY.text, stage=stage)
        return reply, core, "identity", ""
    if _HELP.match(n):
        reply, core, _ = fresh(mem, HELP.text, stage=stage)
        return reply, core, "help", ""
    if _RECOMMEND.search(n) and not _COMPARE.search(n):
        if mem.needs:  # they told Nancy what is hard: recommend for exactly that
            key = mem.needs[-1]
            lead = f"Since you mentioned {_AREA[key]}, I'd start with UCXO."
            if M[key].text not in mem.said:
                return f"{lead} {M[key].text} {mem.choose(OFFERS_DEEPER, 'offer')}", M[key].text, "recommend", key
            return (f"{lead} Its {_MODULE_NAME[key]} module is the place to look. {mem.choose(OFFERS_DEEPER, 'offer')}",
                    "", "recommend", key)
        reply, core, _ = fresh(mem, RECOMMEND.text, stage=stage)
        return reply, core, "recommend", "offerings"
    if _BUY.search(n) and not _NEG.search(n):
        reply, core, _ = fresh(mem, BUY.text, stage=stage)
        return reply, core, "buy", ""
    if _DEMO_ASK.match(n):
        reply, core, _ = fresh(mem, g.DEMO_LINK.text, stage=stage)
        return reply, core, "demo", ""
    if _PRODUCTS.search(n) and not _names_product(n):
        reply, core, topic = _pitch(mem, n)
        return reply, core, "products", topic
    subject = _subject(n, mem)
    if _WHY.search(n) and not _COMPARE.search(n) and subject in ("ucxo", "uboss"):
        reply, core, _ = fresh(mem, WHY.text, stage=stage)
        return reply, core, "why", "ucxo"
    if _WHO_USES.search(n):
        reply, core, _ = fresh(mem, WHO_USES.text, stage=stage)
        return reply, core, "who_uses", ""
    if _BENEFIT.search(n) and subject == "ucxo":
        if g.OVERVIEW.text not in mem.said:
            return mem.wording(BENEFIT.text), g.OVERVIEW.text, "benefit", "ucxo"
        reply, core, _ = fresh(mem, BENEFIT_AGAIN.text, stage=stage)
        return reply, core, "benefit", "ucxo"
    if _SIMPLE.search(n) and words <= 12 and subject == "ucxo":
        return mem.wording(SIMPLE.text), g.OVERVIEW.text, "simple", "ucxo"
    if _FEATURES.search(n):
        if subject == "ucxo":
            reply, core, topic = _modules(mem, stage)
        elif subject == "uboss":
            reply, core, topic = _pitch(mem, n)
        else:
            reply, core, topic = deeper(mem, subject, stage=stage)
        return reply, core, "features", topic
    if _START.search(n):
        core = g.DEMO_LINK.text if stage == "open" and _NEXT_STEP.search(n) else g.START.text
        reply, core, _ = fresh(mem, core, stage=stage)
        return reply, core, "start", ""
    return None


_SPLIT_TAILS = (*(q for qs in SUFFIXES.values() for q in qs), *OFFERS_DEEPER, *ANYTHING_ELSE)
_BY_TEXT = {a.text: a for steps in (*_LADDERS.values(), (BUY, RECOMMEND, WHY, BENEFIT, BENEFIT_AGAIN, SIMPLE)) for a in steps}


def citation(core: str):
    """The reviewed card behind a line spoken from the ladders, for the caption's source."""
    answer = _BY_TEXT.get(core)
    return answer.citation if answer else None


def speech_parts(text: str) -> list[str]:
    """Bridge, reviewed line and question are synthesized apart, so each comes from the prewarmed cache."""
    parts = []
    for bridge in _HEADS:
        if text.startswith(bridge + " "):
            parts.append(bridge)
            text = text[len(bridge) + 1:]
            break
    tail = next((s for s in _SPLIT_TAILS if text.endswith(" " + s)), None)
    if tail:
        text = text[: -len(tail) - 1]
    parts.append(text)
    if tail:
        parts.append(tail)
    return parts


PREWARM_TEXTS = tuple(dict.fromkeys(
    [a.text for group in (OPENINGS, GREET_INTROS, GREET_BACKS, HOW_ARE_YOUS, FINES, THANKSES, NICE_TO_MEETS,
                          EXHAUSTED, (NOTHING_TO_REPEAT, DEEPER_DEMO)) for a in group]
    + list(_HEADS) + list(_SPLIT_TAILS) + list(PITCHES)
    + [a.text for a in (BUY, RECOMMEND, WHY, WHO_USES, BENEFIT, BENEFIT_AGAIN, SIMPLE, HELP, *NO_MORE)]
    + [v for vs in VARIANTS.values() for v in vs]))
